#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Validated, persistent IPv4 profiles and the owned Wi-Fi DHCP hook."""
import ipaddress
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

CONFIG = Path('/etc/hisielec/network.json')
RESOLV = Path('/etc/resolv.conf')
ENV = {k: v for k, v in os.environ.items() if k not in {'LD_LIBRARY_PATH', 'PYTHONHOME'}}


def command(*args, check=True):
    return subprocess.run(args, env=ENV, check=check, text=True,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=15)


def atomic(path, text, mode=0o600):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix='.hisielec-', dir=path.parent)
    try:
        os.fchmod(fd, mode)
        with os.fdopen(fd, 'w') as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def validate(data):
    if not isinstance(data, dict) or data.get('method') not in ('dhcp', 'static'):
        raise ValueError('Invalid IPv4 configuration')
    result = dict(method=data['method'], address='', prefix=24, gateway='', dns=[])
    dns = data.get('dns', [])
    if not isinstance(dns, list) or len(dns) > 3:
        raise ValueError('Invalid DNS servers')
    for value in dns:
        ip = ipaddress.ip_address(value)
        if not isinstance(ip, ipaddress.IPv4Address) or ip.is_unspecified or ip.is_multicast:
            raise ValueError('Invalid DNS servers')
        if str(ip) not in result['dns']:
            result['dns'].append(str(ip))
    if result['method'] == 'static':
        address = ipaddress.IPv4Address(data.get('address', ''))
        mask = data.get('netmask', data.get('prefix', 24))
        net = ipaddress.IPv4Network('{}/{}'.format(address, mask), strict=False)
        if not 1 <= net.prefixlen <= 30 or address in (net.network_address, net.broadcast_address) or address.is_loopback or address.is_multicast or address.is_unspecified:
            raise ValueError('Invalid IPv4 address or netmask')
        gateway = data.get('gateway', '')
        if gateway:
            gw = ipaddress.IPv4Address(gateway)
            if gw not in net or gw in (address, net.network_address, net.broadcast_address):
                raise ValueError('Gateway must be a different host in the same subnet')
            gateway = str(gw)
        result.update(address=str(address), prefix=net.prefixlen, gateway=gateway)
    return result


def profiles():
    try:
        data = json.loads(CONFIG.read_text())
        if not isinstance(data, dict):
            raise ValueError('Invalid network profile store')
        return data
    except FileNotFoundError:
        return {}


def profile(iface, ssid):
    return validate(profiles().get(iface, {}).get(ssid, {'method': 'dhcp'}))


def save(iface, ssid, data):
    data = validate(data)
    values = profiles()
    values.setdefault(iface, {})[ssid] = data
    atomic(CONFIG, json.dumps(values, ensure_ascii=False, indent=2) + '\n')
    return data


def remove(iface, ssid):
    values = profiles()
    values.get(iface, {}).pop(ssid, None)
    atomic(CONFIG, json.dumps(values, ensure_ascii=False, indent=2) + '\n')


def current_ssid(iface):
    output = command('wpa_cli', '-i', iface, 'status', check=False).stdout
    return next((line[5:] for line in output.splitlines() if line.startswith('ssid=')), '')


def dns(iface, servers):
    # Never replace other interfaces' DNS. resolvconf owns its file if installed.
    if Path('/sbin/resolvconf').exists() or Path('/usr/sbin/resolvconf').exists():
        if servers:
            subprocess.run(['resolvconf', '-a', iface + '.hisielec'], input=''.join('nameserver ' + x + '\n' for x in servers),
                           text=True, env=ENV, check=True, timeout=10, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        else:
            command('resolvconf', '-d', iface + '.hisielec', check=False)
        return
    if RESOLV.is_symlink():
        raise RuntimeError('DNS file belongs to another network manager')
    import fcntl
    with open('/run/hisielec-dns.lock', 'w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        lines = RESOLV.read_text().splitlines() if RESOLV.exists() else []
        marker = '# HisiELEC ' + iface
        lines = [line for line in lines if not line.endswith(marker)]
        # Explicit servers lead, while Ethernet/DHCP nameservers remain available.
        lines = ['nameserver {} {}'.format(server, marker) for server in servers] + lines
        atomic(RESOLV, '\n'.join(lines) + '\n', 0o644)


def static(iface, data, metric=600):
    command('ip', '-4', 'route', 'flush', 'dev', iface)
    command('ip', '-4', 'address', 'flush', 'dev', iface)
    command('ip', 'address', 'add', '{}/{}'.format(data['address'], data['prefix']), 'dev', iface, 'metric', str(metric))
    if data['gateway']:
        command('ip', 'route', 'add', 'default', 'via', data['gateway'], 'dev', iface, 'metric', str(metric))
    dns(iface, data['dns'])


def dhcp_hook():
    iface = os.environ['interface']
    if not (Path('/sys/class/net') / iface / 'wireless').is_dir():
        raise RuntimeError('Refusing non-wireless DHCP hook')
    reason = os.environ.get('reason')
    if reason in ('BOUND', 'RENEW', 'REBIND', 'REBOOT'):
        data = validate(dict(method='static', address=os.environ['new_ip_address'],
                             netmask=os.environ['new_subnet_mask'],
                             gateway=os.environ.get('new_routers', '').split(' ')[0],
                             dns=os.environ.get('new_domain_name_servers', '').split()[:3]))
        configured = profile(iface, current_ssid(iface))
        if configured['dns']:
            data['dns'] = configured['dns']
        static(iface, data)
    elif reason in ('EXPIRE', 'FAIL', 'RELEASE', 'STOP'):
        command('ip', '-4', 'route', 'flush', 'dev', iface, check=False)
        command('ip', '-4', 'address', 'flush', 'dev', iface, check=False)
        dns(iface, [])


if __name__ == '__main__':
    dhcp_hook()
