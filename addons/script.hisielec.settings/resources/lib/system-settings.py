#!/usr/bin/env python3
"""JSON-only system adapter for the HisiELEC Kodi settings add-on.

The adapter only changes host name, time zone, time synchronisation, SSH,
journal persistence and explicit power actions.  Everything else is read-only
status for the settings window.  Error replies are stable English codes so the
add-on can localise them.
"""
import io
import json
import os
import re
import subprocess
import sys
import tarfile
import time
from datetime import datetime
from pathlib import Path

ENV = {k: v for k, v in os.environ.items()
       if k not in {'LD_LIBRARY_PATH', 'PYTHONHOME'}}
SSH_UNIT = 'ssh'
TIMESYNC_UNIT = 'systemd-timesyncd'
JOURNAL_DROPIN = Path('/etc/systemd/journald.conf.d/90-hisielec.conf')
TIMESYNC_DROPIN = Path('/etc/systemd/timesyncd.conf.d/90-hisielec.conf')
TIMEZONES = [
    'Asia/Shanghai', 'Asia/Hong_Kong', 'Asia/Taipei', 'Asia/Tokyo',
    'Asia/Seoul', 'Asia/Singapore', 'Asia/Kolkata', 'Asia/Dubai', 'UTC',
    'Europe/London', 'Europe/Berlin', 'Europe/Paris', 'Europe/Moscow',
    'America/New_York', 'America/Chicago', 'America/Denver',
    'America/Los_Angeles', 'America/Sao_Paulo',
    'Australia/Sydney', 'Pacific/Auckland',
]


def run(*args, timeout=15, check=True):
    p = subprocess.run(args, text=True, stdout=subprocess.PIPE,
                       stderr=subprocess.PIPE, timeout=timeout, env=ENV)
    if check and p.returncode:
        raise RuntimeError('system-operation-failed')
    return p.stdout.strip()


def read(path, limit=8192):
    try:
        return Path(path).read_text(errors='replace').strip()[:limit]
    except OSError:
        return ''


def write_atomic(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.tmp')
    tmp.write_text(text)
    os.replace(tmp, path)


def unit_state(unit):
    enabled = run('systemctl', 'is-enabled', unit, check=False)
    active = run('systemctl', 'is-active', unit, check=False)
    return dict(enabled=enabled == 'enabled', active=active == 'active',
                state=active or 'unknown')


def timezone_state():
    current = run('timedatectl', 'show', '--property=Timezone', '--value',
                  check=False)
    return current or ''


def ntp_state():
    value = run('timedatectl', 'show', '--property=NTP', '--value',
                check=False)
    if not value:
        value = run('timedatectl', 'show', '--property=NTPSynchronized',
                    '--value', check=False)
    return value == 'yes'


def timesync_servers():
    servers = []
    for path in ('/etc/systemd/timesyncd.conf', str(TIMESYNC_DROPIN)):
        for line in read(path).splitlines():
            line = line.strip()
            if line.startswith('NTP='):
                servers = line[4:].split()
    return ' '.join(servers)


def journal_persistent():
    storage = 'auto'
    for path in ('/etc/systemd/journald.conf', str(JOURNAL_DROPIN)):
        match = re.search(r'(?m)^\s*Storage=(\w+)', read(path))
        if match:
            storage = match.group(1).lower()
    if storage == 'persistent':
        return True
    if storage == 'auto' and Path('/var/log/journal').is_dir():
        return True
    return False


def memory():
    data = {}
    for line in read('/proc/meminfo').splitlines():
        key, _, rest = line.partition(':')
        if key in ('MemTotal', 'MemAvailable'):
            data[key] = int(rest.split()[0])
    total = data.get('MemTotal', 0) // 1024
    available = data.get('MemAvailable', 0) // 1024
    return dict(total=total, available=available, used=max(total - available, 0))


def storage(path):
    try:
        stat = os.statvfs(path)
    except OSError:
        return dict(path=path, total=0, free=0)
    total = stat.f_blocks * stat.f_frsize
    free = stat.f_bavail * stat.f_frsize
    return dict(path=path, total=total, free=free, used=total - free)


def media_path():
    root = Path('/mnt/media')
    if not root.is_dir():
        return ''
    for entry in sorted(root.iterdir()):
        try:
            if entry.is_dir() and os.path.ismount(entry):
                return str(entry)
        except OSError:
            continue
    return ''


def temperature():
    for zone in sorted(Path('/sys/class/thermal').glob('thermal_zone*/temp')):
        raw = read(zone, 32)
        if raw.lstrip('-').isdigit():
            return int(raw) // 1000
    raw = run('/opt/hisielec/kodi-temperature', check=False).split()
    return int(raw[0]) if raw and raw[0].lstrip('-').isdigit() else -1


def network_summary():
    addresses = []
    for line in run('ip', '-4', '-brief', 'address', check=False).splitlines():
        parts = line.split()
        if len(parts) >= 3 and parts[0] != 'lo' and not parts[0].startswith('sit'):
            addresses.append('{} {}'.format(parts[0], parts[2]))
    macs = []
    for path in sorted(Path('/sys/class/net').iterdir()):
        if path.name == 'lo' or path.name.startswith('sit'):
            continue
        mac = read(str(path / 'address'), 32)
        if mac:
            macs.append('{} {}'.format(path.name, mac))
    return '; '.join(addresses), '; '.join(macs)


def cpu_model():
    for wanted in ('model name', 'hardware'):
        for line in read('/proc/cpuinfo').splitlines():
            key, _, value = line.partition(':')
            if key.strip().lower() == wanted and value.strip():
                return value.strip()
    compatible = read('/proc/device-tree/compatible').replace('\x00', ' ').split()
    return compatible[0].replace(',', ' ') if compatible else ''


def system_status():
    os_release = {}
    for line in read('/etc/os-release').splitlines():
        key, _, value = line.partition('=')
        os_release[key] = value.strip().strip('"')
    uptime = 0.0
    try:
        uptime = float(read('/proc/uptime', 64).split()[0])
    except (ValueError, IndexError):
        pass
    media = media_path()
    addresses, macs = network_summary()
    return dict(hostname=os.uname().nodename, kernel=os.uname().release,
                arch=os.uname().machine,
                os_name=os_release.get('PRETTY_NAME', 'Debian GNU/Linux'),
                model=read('/proc/device-tree/model', 128).rstrip('\x00'),
                cpu=cpu_model(), addresses=addresses, mac=macs,
                timezone=timezone_state(), ntp=ntp_state(),
                ntp_servers=timesync_servers(),
                ssh=unit_state(SSH_UNIT),
                journal_persistent=journal_persistent(),
                uptime=int(uptime),
                memory=memory(), root=storage('/'),
                media=storage(media) if media else None,
                temperature=temperature())


def set_hostname(request):
    name = request.get('hostname', '')
    if not isinstance(name, str) or not re.fullmatch(
            r'[A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?', name):
        raise ValueError('invalid-hostname')
    run('hostnamectl', 'set-hostname', name)
    hosts = Path('/etc/hosts')
    try:
        text = hosts.read_text()
        updated = re.sub(r'(?m)^127\.0\.1\.1\s+\S+.*$',
                         '127.0.1.1 ' + name, text)
        if updated != text:
            hosts.write_text(updated)
    except OSError:
        pass
    return system_status()


def set_timezone(request):
    zone = request.get('timezone', '')
    if zone not in TIMEZONES:
        raise ValueError('unsupported-timezone')
    target = Path('/usr/share/zoneinfo') / zone
    if not target.is_file():
        raise RuntimeError('missing-timezone-data')
    run('timedatectl', 'set-timezone', zone)
    return system_status()


def set_ntp(request):
    enabled = request.get('enabled')
    if type(enabled) is not bool:
        raise ValueError('invalid-ntp')
    run('timedatectl', 'set-ntp', 'true' if enabled else 'false')
    return system_status()


def set_ntp_servers(request):
    servers = request.get('servers', '')
    if not isinstance(servers, str):
        raise ValueError('invalid-ntp-servers')
    tokens = servers.split()
    if len(tokens) > 4 or any(not re.fullmatch(
            r'[A-Za-z0-9][A-Za-z0-9.:_-]{0,252}', token)
            for token in tokens):
        raise ValueError('invalid-ntp-servers')
    if tokens:
        write_atomic(TIMESYNC_DROPIN,
                     '[Time]\nNTP={}\n'.format(' '.join(tokens)))
    else:
        try:
            TIMESYNC_DROPIN.unlink()
        except FileNotFoundError:
            pass
    run('systemctl', 'restart', TIMESYNC_UNIT, check=False)
    return system_status()


def set_ssh(request):
    enabled = request.get('enabled')
    if type(enabled) is not bool:
        raise ValueError('invalid-ssh')
    if enabled:
        run('systemctl', 'enable', SSH_UNIT)
        run('systemctl', 'start', SSH_UNIT)
    else:
        run('systemctl', 'stop', SSH_UNIT)
        run('systemctl', 'disable', SSH_UNIT)
    return system_status()


def set_journal_persistent(request):
    enabled = request.get('enabled')
    if type(enabled) is not bool:
        raise ValueError('invalid-journal')
    storage = 'persistent' if enabled else 'volatile'
    write_atomic(JOURNAL_DROPIN, '[Journal]\nStorage={}\n'.format(storage))
    if enabled:
        Path('/var/log/journal').mkdir(parents=True, exist_ok=True)
    run('systemctl', 'restart', 'systemd-journald', check=False)
    return system_status()


def power_action(request):
    action = request.get('action')
    if action not in ('reboot', 'poweroff'):
        raise ValueError('invalid-power')
    command = 'reboot' if action == 'reboot' else 'poweroff'
    subprocess.Popen(['systemctl', command, '--no-block'], env=ENV,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return dict(action=action)


def diagnostics():
    destination = Path('/var/log/hisielec')
    destination.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime('%Y%m%d-%H%M%S')
    archive = destination / ('diagnostics-' + stamp + '.tar.gz')
    sources = []
    kodi_log = Path('/var/log/hisielec/kodi.log')
    if kodi_log.is_file():
        sources.append((kodi_log, 'kodi.log'))
    with tarfile.open(archive, 'w:gz') as tar:
        for path, name in sources:
            try:
                tar.add(path, arcname=name)
            except OSError:
                pass
        for name, command in (
                ('dmesg.txt', ['dmesg']),
                ('journal.txt', ['journalctl', '-b', '--no-pager', '-n', '2000']),
                ('network.txt', ['ip', 'address']),
                ('modules.txt', ['lsmod']),
                ('timedatectl.txt', ['timedatectl']),
                ('services.txt', ['systemctl', '--failed', '--no-pager'])):
            text = run(*command, check=False, timeout=30)
            info = tarfile.TarInfo(name)
            data = (text + '\n').encode()
            info.size = len(data)
            info.mtime = int(time.time())
            tar.addfile(info, io.BytesIO(data))
        for directory in ('/proc/msp', '/sys/class/graphics/fb0'):
            path = Path(directory)
            if not path.exists():
                continue
            for entry in sorted(path.iterdir()):
                if not entry.is_file():
                    continue
                text = read(entry, 65536)
                info = tarfile.TarInfo('sys/' + entry.name)
                data = (text + '\n').encode()
                info.size = len(data)
                info.mtime = int(time.time())
                tar.addfile(info, io.BytesIO(data))
    return dict(path=str(archive), size=archive.stat().st_size)


def main(request):
    action = request.get('action')
    if action == 'status':
        return system_status()
    if action == 'timezones':
        return TIMEZONES
    if action == 'set_hostname':
        return set_hostname(request)
    if action == 'set_timezone':
        return set_timezone(request)
    if action == 'set_ntp':
        return set_ntp(request)
    if action == 'set_ntp_servers':
        return set_ntp_servers(request)
    if action == 'set_ssh':
        return set_ssh(request)
    if action == 'set_journal_persistent':
        return set_journal_persistent(request)
    if action == 'power':
        return power_action(request)
    if action == 'diagnostics':
        return diagnostics()
    raise ValueError('unsupported-action')


if __name__ == '__main__':
    try:
        if os.geteuid() != 0:
            raise RuntimeError('permission-denied')
        request = json.loads(sys.stdin.read(8193))
        response = dict(ok=True, result=main(request))
    except Exception as error:
        response = dict(ok=False, error=str(error) if isinstance(
            error, (ValueError, RuntimeError)) else 'system-operation-failed')
    print(json.dumps(response, ensure_ascii=False))
