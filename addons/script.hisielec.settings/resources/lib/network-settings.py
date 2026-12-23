#!/usr/bin/env python3
"""JSON-only system adapter for the HisiELEC Kodi settings add-on.

Passwords are accepted on stdin, never command arguments or JSON responses.
Only the owned wireless service/configuration is managed; Ethernet is untouched.
"""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import importlib.util
spec = importlib.util.spec_from_file_location("network_address", Path(__file__).with_name("network-address.py"))
address = importlib.util.module_from_spec(spec)
spec.loader.exec_module(address)

SERVICE = 'hisielec-wifi.service'
SYSTEM_ENV = {k: v for k, v in os.environ.items() if k not in {'LD_LIBRARY_PATH', 'PYTHONHOME'}}


def run(*args, timeout=12, check=True):
    p = subprocess.run(args, text=True, stdout=subprocess.PIPE,
                       stderr=subprocess.PIPE, timeout=timeout, env=SYSTEM_ENV)
    if check and p.returncode:
        raise RuntimeError('Network command failed: ' + args[0])
    return p.stdout.strip()


def interface():
    names = sorted(p.parent.name for p in Path('/sys/class/net').glob('*/wireless'))
    if not names:
        raise RuntimeError('没有识别到无线网卡')
    return names[0]


def wpa(iface):
    text = run('wpa_cli', '-i', iface, 'status', check=False)
    return dict(line.split('=', 1) for line in text.splitlines() if '=' in line)


def saved_ssid():
    try:
        text = config_path().read_text()
        match = re.search(r'^\s*ssid=(.+)$', text, re.M)
        if match:
            value = match[1].strip()
            return json.loads(value) if value.startswith('"') else bytes.fromhex(value).decode('utf-8')
    except (OSError, ValueError, RuntimeError):
        pass
    return ''


def status(iface):
    state = wpa(iface)
    all_addresses = json.loads(run('ip', '-j', '-4', 'address', 'show'))
    addresses = [link for link in all_addresses if link['ifname'] == iface]
    wired = [dict(interface=link['ifname'], addresses=[x['local'] for x in link['addr_info']])
             for link in all_addresses if link['ifname'] != 'lo' and link['ifname'] != iface
             and not (Path('/sys/class/net') / link['ifname'] / 'wireless').exists() and link['addr_info']]
    return dict(interface=iface, ssid=state.get('ssid', ''), saved_ssid=saved_ssid(), state=state.get('wpa_state', 'DISCONNECTED'),
                addresses=[x['local'] for link in addresses for x in link['addr_info']],
                ipv4=address.profile(iface, saved_ssid()),
                wired=wired, autoconnect=run('systemctl', 'is-enabled', SERVICE, check=False) == 'enabled',
                service=run('systemctl', 'is-active', SERVICE, check=False))


def decode_ssid(value):
    data = bytearray()
    i = 0
    while i < len(value):
        if value.startswith(chr(92) + 'x', i) and re.fullmatch('[0-9a-fA-F]{2}', value[i+2:i+4]):
            data.append(int(value[i+2:i+4], 16))
            i += 4
        elif value[i:i+2] == chr(92) * 2:
            data.append(92)
            i += 2
        else:
            data.extend(value[i].encode())
            i += 1
    return data.decode('utf-8')


SCAN_SETTLE = 3.0


def parse_scan(text):
    networks = []
    for block in re.split(r'(?m)^BSS ', text)[1:]:
        ssid = re.search(r'^\s*SSID: (.*)$', block, re.M)
        if not ssid or not ssid[1]:
            continue
        signal = re.search(r'signal: ([-\d.]+)', block)
        secure = 'RSN:' in block or 'WPA:' in block or 'Privacy' in block
        supported = not secure or 'PSK' in block
        try:
            name = decode_ssid(ssid[1])
        except UnicodeDecodeError:
            continue
        networks.append(dict(ssid=name, signal=float(signal[1]) if signal else -100,
                             secure=secure, supported=supported))
    unique = {}
    for net in sorted(networks, key=lambda x: -x['signal']):
        unique.setdefault(net['ssid'], net)
    return list(unique.values())


def scan(iface):
    run('ip', 'link', 'set', iface, 'up')
    # iw refuses to scan an interface that is down, and a trigger followed by
    # an immediate dump reads an empty driver cache: the first scan after the
    # link comes up used to return [] and get cached for the whole SCAN_TTL.
    # A blocking scan waits for the kernel to finish, and the dump fallback
    # covers drivers that reject a scan while one is still running.
    text = run('iw', 'dev', iface, 'scan', check=False, timeout=10)
    networks = parse_scan(text)
    if not networks:
        run('iw', 'dev', iface, 'scan', 'trigger', check=False)
        deadline = time.monotonic() + SCAN_SETTLE
        while not networks and time.monotonic() < deadline:
            time.sleep(0.25)
            networks = parse_scan(run('iw', 'dev', iface, 'scan', 'dump', check=False))
    return networks


def watchdog(verb):
    if run('systemctl', 'show', 'hisielec-wifi-watchdog.timer', '--property=LoadState', '--value', check=False) == 'loaded':
        run('systemctl', verb, 'hisielec-wifi-watchdog.timer')


def ensure_service(iface):
    load = run('systemctl', 'show', SERVICE, '--property=LoadState', '--value', check=False)
    if load == 'loaded':
        return
    if load != 'not-found':
        raise RuntimeError('Wi-Fi 服务被屏蔽或不可用')
    if run('systemctl', 'is-active', 'NetworkManager.service', check=False) == 'active' or run('systemctl', 'is-active', 'connman.service', check=False) == 'active':
        raise RuntimeError('系统已有其他网络管理器，请先选择统一的网络后端')
    if not re.fullmatch(r'[A-Za-z0-9_.:-]+', iface):
        raise ValueError('无线接口名称无效')
    Path('/etc/wpa_supplicant').mkdir(exist_ok=True)
    unit = ('[Unit]\nDescription=HisiELEC Wi-Fi\nAfter=hisilicon-modules.service\n'
            '[Service]\nType=simple\nExecStart=/opt/hisielec/network-service -i ' + iface +
            ' -c /etc/wpa_supplicant/hisielec.conf\nRestart=on-failure\nRestartSec=5\n'
            'KillMode=control-group\nTimeoutStopSec=15\n[Install]\nWantedBy=multi-user.target\n')
    Path('/etc/systemd/system/hisielec-wifi.service').write_text(unit)
    run('systemctl', 'daemon-reload')


def config_path():
    start = run('systemctl', 'show', SERVICE, '--property=ExecStart', '--value')
    match = re.search(r' -c (/etc/wpa_supplicant/[A-Za-z0-9_.-]+)', start)
    if not match:
        raise RuntimeError('尚未安装 HisiELEC Wi-Fi 系统服务')
    path = Path(match[1])
    if path.is_symlink():
        raise RuntimeError('拒绝写入符号链接配置')
    return path


def write_config(path, data):
    fd, name = tempfile.mkstemp(prefix='.hisielec-', dir=path.parent)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, 'wb') as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def connect(iface, request):
    ssid = request.get('ssid', '')
    password = request.get('password', '')
    if not isinstance(ssid, str) or not 1 <= len(ssid.encode()) <= 32:
        raise ValueError('热点名称无效')
    if not isinstance(password, str):
        raise ValueError('密码无效')
    if password:
        if re.fullmatch(r'[0-9a-fA-F]{64}', password):
            psk = password.lower()
        elif 8 <= len(password.encode()) <= 63:
            psk = hashlib.pbkdf2_hmac('sha1', password.encode(), ssid.encode(), 4096, 32).hex()
        else:
            raise ValueError('WPA 密码须为8至63字节，或64位十六进制密钥')
        credentials = '    key_mgmt=WPA-PSK\n    psk=' + psk
    else:
        credentials = '    key_mgmt=NONE'
    ensure_service(iface)
    path = config_path()
    old = path.read_bytes() if path.exists() else None
    payload = ('ctrl_interface=/run/wpa_supplicant\nupdate_config=0\nnetwork={\n'
               '    ssid=' + ssid.encode().hex() + '\n' + credentials + '\n}\n').encode()
    try:
        write_config(path, payload)
        run('systemctl', 'restart', '--no-block', SERVICE)
        # Wait for both association and the unit's DHCP ExecStartPost to finish.
        time.sleep(2)
        deadline = time.monotonic() + 75
        while time.monotonic() < deadline:
            current = status(iface)
            if current['service'] == 'active' and current['state'] == 'COMPLETED' and current['ssid'] == ssid and current['addresses']:
                if old is None:
                    run('systemctl', 'enable', SERVICE)
                    current = status(iface)
                watchdog('start')
                return current
            time.sleep(1)
        raise RuntimeError('连接或获取地址超时，已恢复原热点配置')
    except BaseException:
        if old is not None:
            write_config(path, old)
        else:
            path.unlink(missing_ok=True)
        run('systemctl', 'restart' if old is not None else 'stop', '--no-block', SERVICE, check=False)
        raise


def main(request):
    action = request.get('action')
    iface = interface()
    if action == 'status':
        return status(iface)
    if action == 'scan':
        return scan(iface)
    if action == 'scan_trigger':
        run('iw', 'dev', iface, 'scan', 'trigger', check=False)
        return True
    if action == 'connect':
        return connect(iface, request)
    if action == 'reconnect':
        if not config_path().is_file():
            raise RuntimeError('还没有保存的热点，请先扫描并连接')
        run('systemctl', 'restart', '--no-block', SERVICE)
        time.sleep(2)
        deadline = time.monotonic() + 75
        while time.monotonic() < deadline:
            current = status(iface)
            if current['service'] == 'active' and current['state'] == 'COMPLETED' and current['addresses']:
                watchdog('start')
                return current
            time.sleep(1)
        raise RuntimeError('已保存热点暂时无法连接')
    if action == 'disconnect':
        # Stop the watchdog as well, otherwise it would reconnect immediately.
        watchdog('stop')
        run('systemctl', 'stop', SERVICE, timeout=30)
        return status(iface)
    if action == 'forget':
        if not request.get('ssid') or request['ssid'] != saved_ssid():
            raise ValueError('此热点不是当前保存的网络')
        path = config_path()
        watchdog('stop')
        run('systemctl', 'stop', SERVICE, timeout=30)
        run('systemctl', 'disable', SERVICE)
        watchdog('disable')
        address.remove(iface, request['ssid'])
        path.unlink(missing_ok=True)
        return status(iface)
    if action == 'configure_ipv4':
        if request.get('ssid') != saved_ssid() or not saved_ssid():
            raise ValueError('此热点不是当前保存的网络')
        try:
            data = address.validate(request.get('ipv4'))
        except (ValueError, TypeError):
            raise ValueError('Invalid IPv4 configuration') from None
        # Refuse silent application when an old service still owns DHCP.
        start = run('systemctl', 'show', SERVICE, '--property=ExecStart', '--value')
        if '/opt/hisielec/network-service' not in start:
            raise RuntimeError('Network service requires upgrade')
        old = address.profile(iface, saved_ssid())
        address.save(iface, saved_ssid(), data)
        try:
            result = main(dict(action='reconnect'))
            return result
        except BaseException:
            address.save(iface, saved_ssid(), old)
            run('systemctl', 'restart', '--no-block', SERVICE, check=False)
            raise
    if action == 'autoconnect':
        enabled = request.get('enabled')
        if type(enabled) is not bool:
            raise ValueError('自动连接参数无效')
        verb = 'enable' if enabled else 'disable'
        run('systemctl', verb, SERVICE)
        watchdog(verb)
        if enabled:
            run('systemctl', 'start', '--no-block', SERVICE)
            watchdog('start')
        return status(iface)
    raise ValueError('不支持的网络操作')


if __name__ == '__main__':
    try:
        if os.geteuid() != 0:
            raise RuntimeError('当前网络适配器需要由 HisiELEC 系统服务账户运行')
        # Serialize UI changes and scan requests, with no credentials in lock files.
        with open('/run/hisielec-network.lock', 'w') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            request = json.loads(sys.stdin.read(8193))
            response = dict(ok=True, result=main(request))
    except BlockingIOError:
        response = dict(ok=False, error='另一个网络操作正在进行')
    except Exception as error:
        response = dict(ok=False, error=str(error) if isinstance(error, (ValueError, RuntimeError)) else '网络操作失败，请查看系统服务状态')
    print(json.dumps(response, ensure_ascii=False))
