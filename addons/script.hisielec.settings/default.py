# SPDX-License-Identifier: GPL-2.0-or-later
"""Kodi settings window; the system adapters own system state."""
import importlib.util
import json
import ipaddress
import os
import subprocess
import sys
import threading
import xbmc
import xbmcaddon
import xbmcgui

ADDON = xbmcaddon.Addon()
T = ADDON.getLocalizedString
DIALOG = xbmcgui.Dialog()
# Run the adapters straight from the add-on so the runtime tree never keeps a
# second, easily stale copy of the settings backends.
LIB = os.path.join(ADDON.getAddonInfo('path'), 'resources', 'lib')
ADAPTERS = {'network': os.path.join(LIB, 'network-settings'),
            'system': os.path.join(LIB, 'system-settings')}
# hisielec-settings.service keeps both adapters loaded and answers over a Unix
# socket; spawning an interpreter per click is only the fallback path.
spec = importlib.util.spec_from_file_location(
    'settings_client', os.path.join(LIB, 'settings_client.py'))
settings_client = importlib.util.module_from_spec(spec)
spec.loader.exec_module(settings_client)
CLIENT = settings_client.Client()
ERRORS = {
    # Network adapter messages (kept for compatibility with installed boards).
    'Network service requires upgrade': 32075,
    'DNS file belongs to another network manager': 32076,
    'Invalid IPv4 configuration': 32071,
    'Invalid DNS servers': 32071,
    'Invalid IPv4 address or netmask': 32071,
    'Gateway must be a different host in the same subnet': 32071,
    '没有识别到无线网卡': 32042,
    '另一个网络操作正在进行': 32043,
    '热点名称无效': 32044,
    '密码无效': 32045,
    'WPA 密码须为8至63字节，或64位十六进制密钥': 32045,
    '还没有保存的热点，请先扫描并连接': 32046,
    '已保存热点暂时无法连接': 32047,
    '此热点不是当前保存的网络': 32048,
    '系统已有其他网络管理器，请先选择统一的网络后端': 32049,
    'Wi-Fi 服务被屏蔽或不可用': 32050,
    '尚未安装 HisiELEC Wi-Fi 系统服务': 32050,
    '连接或获取地址超时，已恢复原热点配置': 32041,
    # Stable codes returned by the system adapter.
    'invalid-hostname': 32138,
    'unsupported-timezone': 32138,
    'missing-timezone-data': 32138,
    'invalid-ntp': 32138,
    'invalid-ntp-servers': 32138,
    'invalid-ssh': 32138,
    'invalid-journal': 32138,
    'invalid-power': 32138,
    'unsupported-action': 32138,
    'permission-denied': 32138,
    'system-operation-failed': 32138,
}
# Scanning is a fire-and-forget background trigger now, so it must not raise a
# progress dialog; only genuinely long operations keep one.
SLOW = {('network', 'connect'), ('network', 'reconnect'),
        ('network', 'configure_ipv4'), ('system', 'diagnostics')}


def adapter(kind, action, **params):
    """One-shot adapter process, used only when the service is missing."""
    reply = subprocess.run([ADAPTERS[kind]],
                           input=json.dumps(dict(action=action, **params)),
                           text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           timeout=240)
    data = json.loads(reply.stdout)
    if not data.get('ok'):
        raise RuntimeError(data.get('error'))
    return data['result']


def call(kind, action, **params):
    progress = None
    if (kind, action) in SLOW:
        progress = xbmcgui.DialogProgressBG()
        progress.create(T(32000), T(32031))
    try:
        try:
            return CLIENT.call(kind, action, **params)
        except settings_client.Unavailable:
            # Keep working on boards that have not deployed the service yet.
            return adapter(kind, action, **params)
    except RuntimeError as error:
        raise RuntimeError(T(ERRORS.get(str(error), 32138))) from None
    except (OSError, ValueError, subprocess.SubprocessError):
        raise RuntimeError(T(32138)) from None
    finally:
        if progress:
            progress.close()


def safe(text):
    return str(text).replace('[', '［')


def state_name(state):
    return T({'COMPLETED': 32017, 'DISCONNECTED': 32008, 'SCANNING': 32033,
              'INACTIVE': 32037, 'INTERFACE_DISABLED': 32036,
              'ASSOCIATING': 32034, 'AUTHENTICATING': 32035,
              '4WAY_HANDSHAKE': 32035}.get(state, 32038))


def uptime_text(seconds):
    days, rest = divmod(int(seconds), 86400)
    hours, rest = divmod(rest, 3600)
    minutes = rest // 60
    return '{}d {}h {}m'.format(days, hours, minutes) if days else '{}h {}m'.format(hours, minutes)


def credentials(net):
    # LibreELEC only opens a keyboard for WPA networks and never asks for a
    # confirmation on open ones.
    if not net['supported']:
        DIALOG.ok(T(32000), T(32029))
        return None
    if not net['secure']:
        return ''
    keyboard = xbmc.Keyboard('', T(32027), True)
    keyboard.doModal()
    if not keyboard.isConfirmed():
        return None
    return keyboard.getText() or None


def row(typ, label, value='', action='', info=''):
    return dict(typ=typ, label=label, value=value, action=action, info=info)


class Settings(xbmcgui.WindowXMLDialog):
    def onInit(self):
        self.initializing = True
        self.setProperty('SettingsReady', 'false')
        self.section = 0
        self.shown_section = -1
        self.shown_list_type = -1
        self.nets = None
        self.rows = []
        self.row_items = []
        self.row_section = -1
        self.connection_items = []
        self.connection_ssids = []
        self.net = {}
        self.sys = {}
        self.sys_error = ''
        self.net_error = ''
        # Set by the background connect thread; the next key press picks the
        # fresh status up without ever blocking the window.
        self.pending_refresh = False
        self.categories = [(32100, 1100, 32172), (32101, 1100, 32173),
                           (32102, 1200, 32159), (32103, 1100, 32174),
                           (32104, 1900, 32157)]
        sidebar = self.getControl(1000)
        sidebar.reset()
        menu_items = []
        for label, list_type, info in self.categories:
            item = xbmcgui.ListItem(T(label))
            item.setProperty('listTyp', str(list_type))
            item.setProperty('InfoText', T(info))
            menu_items.append(item)
        sidebar.addItems(menu_items)
        # Match LibreELEC: the window opens with the selected menu entry's InfoText.
        self.setProperty('InfoText', T(self.categories[0][2]))
        self.refresh(force=True)
        self.shown_section = self.section
        self.shown_list_type = self.categories[self.section][1]
        self.setProperty('SettingsListType', str(self.shown_list_type))
        self.setProperty('InfoText', T(self.categories[0][2]))
        self.setProperty('SettingsReady', 'true')
        self.initializing = False
        self.setFocusId(1000)
        # The service pushes changes (DHCP address, watchdog reconnect) that no
        # key press would otherwise discover; only a flag is set here.
        CLIENT.start(self.service_event)
        # LibreELEC reads ConnMan's background scan cache, so its connection
        # list is complete the moment it opens. Warm our cache the same way.
        threading.Thread(target=self.warm_scan, daemon=True).start()

    def service_event(self, event):
        # Runs on the client listener thread: never touch the window from here.
        self.pending_refresh = True

    def warm_scan(self):
        try:
            call('network', 'scan_trigger')
        except RuntimeError:
            pass

    def connect_network(self, net):
        # A saved profile reconnects from its stored key, exactly like
        # ConnMan's agent: only unknown networks open the keyboard.
        if net['ssid'] == (self.net.get('saved_ssid') or ''):
            threading.Thread(target=self.run_reconnect, daemon=True).start()
            return
        password = credentials(net)
        if password is None:
            return
        # ConnMan associates in the background, so LibreELEC hands the request
        # over and returns to the list at once. Do the same: the worker only
        # talks to the adapter and reports through a notification.
        threading.Thread(target=self.run_connect,
                         args=(net['ssid'], password), daemon=True).start()

    def run_connect(self, ssid, password):
        try:
            state = call('network', 'connect', ssid=ssid, password=password)
        except RuntimeError as error:
            DIALOG.notification(T(32000), str(error))
        else:
            DIALOG.notification(T(32000), T(32039).format(
                safe(state['ssid']), ', '.join(state['addresses'])))
        finally:
            password = ''
        self.pending_refresh = True

    def run_reconnect(self):
        try:
            call('network', 'reconnect')
        except RuntimeError as error:
            DIALOG.notification(T(32000), str(error))
        self.pending_refresh = True

    def poll_pending(self):
        # Only the network state can change out of band, so this stays a
        # single cheap adapter call instead of a full refresh.
        if not self.pending_refresh:
            return
        self.pending_refresh = False
        try:
            self.net = call('network', 'status')
        except RuntimeError as error:
            self.net_error = str(error)
        self.nets = None
        if self.section in (1, 2):
            self.reload()

    def fetch(self):
        self.sys_error = ''
        self.net_error = ''
        try:
            self.sys = call('system', 'status')
        except RuntimeError as error:
            self.sys = {}
            self.sys_error = str(error)
        try:
            self.net = call('network', 'status')
        except RuntimeError as error:
            self.net = {}
            self.net_error = str(error)

    def refresh(self, fetch=True, force=False):
        # Actions that already return a full state skip the extra adapter
        # round-trip, so the list updates as fast as LibreELEC's property flip.
        if fetch:
            self.fetch()
        if force:
            self.nets = None
        self.reload()

    def reload(self):
        list_type = self.categories[self.section][1]
        if list_type == 1200:
            self.load_connections()
        elif list_type == 1900:
            self.load_about()
        else:
            self.load_settings(preserve=self.section == self.shown_section)
    def fade_lists(self, list_type, same):
        # LibreELEC fades the old pane out only when the next menu reuses the
        # same list control; otherwise the pane is simply hidden.
        try:
            if same:
                self.getControl(list_type).setAnimations(
                    [('conditional', 'effect=fade start=100 end=0 time=100 condition=True')])
            for control_id in (1100, 1200, 1900):
                self.getControl(control_id).setAnimations(
                    [('conditional', 'effect=fade start=0 end=0 time=1 condition=True')])
        except Exception:
            pass

    def fade_in(self, list_type):
        try:
            self.getControl(list_type).setAnimations(
                [('conditional', 'effect=fade start=0 end=100 time=100 condition=true')])
        except Exception:
            pass

    def switch_section(self):
        list_type = self.categories[self.section][1]
        self.fade_lists(list_type, list_type == self.shown_list_type)
        self.reload()
        self.fade_in(list_type)
        self.setProperty('SettingsListType', str(list_type))
        self.shown_section = self.section
        self.shown_list_type = list_type

    @staticmethod
    def set_row(item, value):
        item.setProperty('Typ', value['typ'])
        item.setProperty('value', str(value['value']))
        item.setProperty('entry', value['action'])
        item.setProperty('InfoText', value['info'] or T(32150))

    def load_settings(self, preserve=False):
        rows = self.getControl(1100)
        position = rows.getSelectedPosition() if preserve else 0
        if self.section == 0:
            values = [row('separator', T(32175))]
            if self.sys:
                values += [
                    row('text', T(32106), self.sys['hostname'], 'hostname', T(32151)),
                    row('text', T(32107), self.sys['timezone'], 'timezone', T(32152)),
                    row('bool', T(32108), 'true' if self.sys['ntp'] else 'false', 'ntp', T(32153)),
                    row('text', T(32130), self.sys['ntp_servers'] or T(32073),
                        'ntp_servers', T(32162)),
                ]
            else:
                values.append(row('text', T(32138), self.sys_error, '', T(32157)))
        elif self.section == 1:
            values = [row('separator', T(32101))]
            if self.net:
                net = self.net
                wired = '; '.join('{} {}'.format(x['interface'], ', '.join(x['addresses']))
                                  for x in net.get('wired', []))
                ipv4 = T(32061 if net['ipv4']['method'] == 'dhcp' else 32062)
                values += [
                    row('text', T(32007), safe(net['ssid']) or T(32008), '', T(32131)),
                    row('text', T(32006), state_name(net['state']), '', T(32131)),
                    row('text', T(32009), ', '.join(net['addresses']) or T(32010), '', T(32131)),
                    row('text', T(32011), wired or T(32010), '', T(32131)),
                    row('text', T(32015), safe(net['saved_ssid']) or T(32016), '', T(32131)),
                    row('bool', T(32012), 'true' if net['autoconnect'] else 'false',
                        'autoconnect', T(32131)),
                    row('text', T(32059), ipv4, 'ipv4', T(32131)),
                    row('button', T(32127), '', 'reconnect', T(32127)),
                ]
            else:
                values.append(row('text', T(32138), self.net_error, '', T(32131)))
        elif self.section == 3:
            values = [row('separator', T(32103))]
            if self.sys:
                ssh = self.sys['ssh']
                values += [
                    row('bool', T(32111), 'true' if ssh['enabled'] else 'false',
                        'ssh', T(32156)),
                    row('bool', T(32133), 'true' if self.sys['journal_persistent'] else 'false',
                        'journal', T(32161)),
                    row('separator', T(32171)),
                    row('button', T(32121), '', 'diagnostics', T(32160)),
                ]
            else:
                values.append(row('text', T(32138), self.sys_error, '', T(32157)))
        else:
            values = []
        # Refresh values in place: resetting a live list makes the highlight
        # and scroll position jump even when only a network address changed.
        same_rows = (self.row_section == self.section and
                     [(v['typ'], v['label'], v['action']) for v in values] ==
                     [(v['typ'], v['label'], v['action']) for v in self.rows])
        if same_rows:
            for item, old, value in zip(self.row_items, self.rows, values):
                if old != value:
                    self.set_row(item, value)
        else:
            items = []
            for value in values:
                item = xbmcgui.ListItem(value['label'])
                self.set_row(item, value)
                items.append(item)
            rows.reset()
            rows.addItems(items)
            self.row_items = items
            self.row_section = self.section
            if 0 <= position < len(items):
                rows.selectItem(position)
        self.rows = values
        if not self.initializing and self.getFocusId() == 1100:
            self.update_info(rows)

    def load_about(self):
        # LibreELEC's About page is static: only the three identity rows are
        # data driven. Distribution/Version are the HisiELEC release values.
        info = self.sys
        self.setProperty('Distribution', 'HisiELEC')
        self.setProperty('Version', '0.0.1')
        self.setProperty('Arch', info.get('arch') or T(32140))
        self.setProperty('InfoText', T(32181))

    def load_connections(self):
        rows = self.getControl(1200)
        position = rows.getSelectedPosition()
        selected = (self.connection_ssids[position]
                    if 0 <= position < len(self.connection_ssids) else None)
        if self.nets is None:
            self.nets = [] if not self.net else call('network', 'scan')
            # A signal-strength refresh must not rearrange the selected list.
            previous = {ssid: index for index, ssid in enumerate(self.connection_ssids)}
            self.nets.sort(key=lambda n: (previous.get(n['ssid'], len(previous)),
                                         n['ssid'] != self.net.get('ssid'),
                                         n['ssid'] != self.net.get('saved_ssid'),
                                         -n['signal']))
        labels = [safe(net['ssid']) for net in self.nets]
        identities = [net['ssid'] for net in self.nets]
        if not labels:
            labels = [T(32032) if self.net else self.net_error]
            identities = [None]
        same_rows = identities == self.connection_ssids
        items = self.connection_items if same_rows else [xbmcgui.ListItem(label) for label in labels]
        for item, net in zip(items, self.nets):
            connected = net['ssid'] == self.net['ssid'] and self.net['state'] == 'COMPLETED'
            if connected:
                state, address = T(32017), ', '.join(self.net['addresses'])
            elif net['ssid'] == self.net['saved_ssid']:
                state, address = T(32018), ''
            else:
                state, address = T(32019), ''
            for key, value in {
                'netType': 'wifi', 'State': state, 'Interface': '', 'Address': address,
                'Online': '1' if connected else '0',
                'Method': T(32020 if net['secure'] else 32021),
                'Strength': str(max(0, min(100, int((net['signal'] + 100) * 2)))),
                'Security': '1' if net['secure'] else '0',
                'Favorite': '1' if net['ssid'] == self.net['saved_ssid'] else '0',
            }.items():
                if item.getProperty(key) != value:
                    item.setProperty(key, value)
        if not same_rows:
            rows.reset()
            rows.addItems(items)
            self.connection_items = items
            self.connection_ssids = identities
            if selected in identities:
                rows.selectItem(identities.index(selected))
            elif 0 <= position < len(items):
                rows.selectItem(position)
        self.setProperty('InfoText', T(32159))

    def update_info(self, control):
        pos = control.getSelectedPosition()
        if 0 <= pos < len(self.rows):
            self.setProperty('InfoText', self.rows[pos]['info'] or T(32150))

    def skip_separator(self, control, step):
        pos = control.getSelectedPosition()
        # Kodi has already moved one row before onAction. Only move again
        # when that row is a heading, otherwise each key skips a real setting.
        for _ in self.rows:
            if not 0 <= pos < len(self.rows) or self.rows[pos]['typ'] != 'separator':
                break
            pos = (pos + step) % len(self.rows)
        if 0 <= pos < len(self.rows):
            control.selectItem(pos)

    def enter_section(self):
        list_type = self.categories[self.section][1]
        if list_type in (1100, 1200):
            self.setFocusId(list_type)
            if list_type == 1100:
                self.skip_separator(self.getControl(1100), 1)
                self.update_info(self.getControl(1100))

    def onFocus(self, control):
        if self.initializing:
            return
        # LibreELEC refreshes the bottom InfoText as soon as a list gets focus.
        try:
            self.poll_pending()
            if control == 1000:
                # LibreELEC switches the right pane from onFocus, so holding
                # the menu key flips sections as fast as the selection moves.
                section = self.getControl(1000).getSelectedPosition()
                if section != self.section and 0 <= section < len(self.categories):
                    self.section = section
                    self.switch_section()
                item = self.getControl(1000).getSelectedItem()
                if item:
                    self.setProperty('InfoText', item.getProperty('InfoText') or T(32150))
            elif control == 1100:
                self.skip_separator(self.getControl(1100), 1)
                self.update_info(self.getControl(1100))
            elif control == 1200:
                self.setProperty('InfoText', T(32159))
        except Exception:
            pass

    def onAction(self, action):
        action_id = action.getId()
        if action_id in (9, 10, 92):
            self.close()
            return
        self.poll_pending()
        focus = self.getFocusId()
        if focus == 1000:
            section = self.getControl(1000).getSelectedPosition()
            if section != self.section and 0 <= section < len(self.categories):
                self.section = section
                self.switch_section()
            item = self.getControl(1000).getSelectedItem()
            self.setProperty('InfoText', item.getProperty('InfoText') or T(32150))
            if action_id == 2:
                self.enter_section()
        elif focus == 1100:
            if action_id in (3, 4):
                self.skip_separator(self.getControl(1100), -1 if action_id == 3 else 1)
            self.update_info(self.getControl(1100))
        elif focus == 1200:
            self.setProperty('InfoText', T(32159))

    def onClick(self, control):
        try:
            if control == 1000:
                # LibreELEC keeps focus in the menu: the right pane already
                # switched while the user was moving the selection.
                section = self.getControl(1000).getSelectedPosition()
                if section != self.section and 0 <= section < len(self.categories):
                    self.section = section
                    self.switch_section()
            elif control == 1100:
                pos = self.getControl(1100).getSelectedPosition()
                if 0 <= pos < len(self.rows):
                    self.activate(self.rows[pos])
                    # LibreELEC returns to the list and keeps the cursor on the
                    # row that was just used.
                    self.setFocusId(1100)
                    rows = self.getControl(1100)
                    if 0 <= pos < len(self.rows):
                        rows.selectItem(pos)
                        self.update_info(rows)
            elif control == 1200:
                pos = self.getControl(1200).getSelectedPosition()
                if 0 <= pos < len(self.nets):
                    self.connection(self.nets[pos])
        except RuntimeError as error:
            DIALOG.ok(T(32000), str(error))

    def activate(self, entry):
        action = entry['action']
        if not action:
            return
        if action == 'hostname':
            keyboard = xbmc.Keyboard(self.sys['hostname'], T(32106))
            keyboard.doModal()
            if keyboard.isConfirmed() and keyboard.getText().strip():
                self.sys = call('system', 'set_hostname',
                                hostname=keyboard.getText().strip())
                # LibreELEC applies these silently and only flips the value.
                self.refresh(fetch=False)
        elif action == 'timezone':
            zones = call('system', 'timezones')
            current = self.sys['timezone']
            choice = DIALOG.select(T(32132), zones,
                                   preselect=zones.index(current) if current in zones else 0)
            if choice >= 0:
                self.sys = call('system', 'set_timezone', timezone=zones[choice])
                self.refresh(fetch=False)
        elif action == 'ntp':
            self.sys = call('system', 'set_ntp', enabled=not self.sys['ntp'])
            self.refresh(fetch=False)
        elif action == 'ntp_servers':
            keyboard = xbmc.Keyboard(self.sys['ntp_servers'], T(32130))
            keyboard.doModal()
            if keyboard.isConfirmed():
                self.sys = call('system', 'set_ntp_servers',
                                servers=keyboard.getText().strip())
                self.refresh(fetch=False)
        elif action == 'ssh':
            self.sys = call('system', 'set_ssh',
                            enabled=not self.sys['ssh']['enabled'])
            self.refresh(fetch=False)
        elif action == 'journal':
            self.sys = call('system', 'set_journal_persistent',
                            enabled=not self.sys['journal_persistent'])
            self.refresh(fetch=False)
        elif action == 'diagnostics':
            result = call('system', 'diagnostics')
            DIALOG.ok(T(32121), T(32126).format(result['path']))
        elif action == 'autoconnect':
            self.net = call('network', 'autoconnect',
                            enabled=not self.net['autoconnect'])
            self.refresh(fetch=False)
        elif action == 'ipv4':
            self.configure_ipv4()
            self.nets = None
            self.refresh()
        elif action == 'reconnect':
            threading.Thread(target=self.run_reconnect, daemon=True).start()

    def configure_ipv4(self):
        state = call('network', 'status')
        if not state['saved_ssid']:
            DIALOG.ok(T(32000), T(32074))
            return
        data = dict(state['ipv4'])
        data['address'] = data['address'] or (state['addresses'][0] if state['addresses'] else '')
        mask = str(ipaddress.IPv4Network('0.0.0.0/' + str(data['prefix'])).netmask)
        dns = ', '.join(data['dns'])
        while True:
            manual = data['method'] == 'static'
            fields = [(32060, T(32062 if manual else 32061))]
            if manual:
                fields += [(32063, data['address']), (32064, mask), (32065, data['gateway'])]
            fields += [(32066, dns or T(32073)), (32067, ''), (32068, '')]
            choice = DIALOG.select(T(32059), [T(label) + (': ' + safe(value) if value else '')
                                              for label, value in fields])
            if choice < 0 or fields[choice][0] == 32068:
                return
            field = fields[choice][0]
            if field == 32060:
                selected = DIALOG.select(T(32060), [T(32061), T(32062)],
                                         preselect=1 if manual else 0)
                if selected >= 0:
                    data['method'] = 'static' if selected else 'dhcp'
            elif field == 32067:
                try:
                    data['dns'] = [str(ipaddress.IPv4Address(value.strip()))
                                   for value in dns.split(',') if value.strip()]
                    if len(data['dns']) > 3:
                        raise ValueError()
                    if manual:
                        network = ipaddress.IPv4Network(data['address'] + '/' + mask,
                                                        strict=False)
                        data['prefix'] = network.prefixlen
                        data['netmask'] = mask
                        if data['gateway']:
                            ipaddress.IPv4Address(data['gateway'])
                except ValueError:
                    DIALOG.ok(T(32000), T(32071))
                    continue
                if DIALOG.yesno(T(32059), T(32070)):
                    call('network', 'configure_ipv4', ssid=state['saved_ssid'], ipv4=data)
                    DIALOG.ok(T(32000), T(32072))
                    return
            else:
                value = dns if field == 32066 else mask if field == 32064 else data[
                    'address' if field == 32063 else 'gateway']
                keyboard = xbmc.Keyboard(value, T(32069 if field == 32066 else field))
                keyboard.doModal()
                if keyboard.isConfirmed():
                    value = keyboard.getText().strip()
                    if field == 32066:
                        dns = value
                    elif field == 32064:
                        mask = value
                    else:
                        data['address' if field == 32063 else 'gateway'] = value

    def connection(self, net):
        state = call('network', 'status')
        saved = net['ssid'] == state['saved_ssid']
        connected = net['ssid'] == state['ssid'] and state['state'] == 'COMPLETED'
        # Same context menu LibreELEC builds for a network entry: connect or
        # disconnect, IPv4 configuration and forget for saved profiles, then a
        # refresh entry. No extra confirmations, no status dialog.
        options = [(32023, 'disconnect')] if connected else [(32022, 'connect')]
        if saved:
            options += [(32059, 'configure'), (32025, 'forget')]
        options.append((32004, 'refresh'))
        choice = DIALOG.select(safe(net['ssid']), [T(label) for label, _ in options])
        if choice < 0:
            return
        action = options[choice][1]
        if action == 'connect':
            self.connect_network(net)
            return
        if action == 'configure':
            self.configure_ipv4()
        elif action == 'forget':
            call('network', 'forget', ssid=net['ssid'])
        elif action == 'refresh':
            self.nets = None
            self.refresh()
            return
        else:
            call('network', action)
        self.nets = None
        self.refresh()


def settings_skin_dir():
    """Pick the layout directory matching the active skin, else Default.

    Kodi resolves an add-on window XML from the named folder and does not fall
    back on its own when that folder lacks the file, so an unpatched third-party
    skin would leave the settings dialog unopenable.
    """
    try:
        skin = xbmc.getSkinDir()
    except Exception:
        skin = ''
    if skin and skin != 'Default':
        candidate = os.path.join(ADDON.getAddonInfo('path'), 'resources', 'skins', skin,
                                 '1080i', 'HisiELECSettings.xml')
        if os.path.isfile(candidate):
            return skin
    return 'Default'


def current_medium():
    """Which storage booted this system: internal (eMMC) or external (TF/USB)."""
    path = os.environ.get('HISTB_SWITCH_CMDLINE', '/proc/cmdline')
    try:
        with open(path, encoding='utf-8', errors='replace') as handle:
            arguments = handle.read().split()
    except OSError:
        return ''
    root = next((arg[len('root='):] for arg in arguments if arg.startswith('root=')), '')
    if root in ('/dev/mmcblk0p8', '/dev/mmcblk0'):
        return 'internal'
    if root in ('/dev/mmcblk1p2', '/dev/sda2'):
        return 'external'
    return ''


def switch_system():
    """One-shot switch to the other boot medium; labels name no product."""
    helper = os.environ.get('HISTB_SWITCH_HELPER', '/usr/sbin/histb-system-switch')
    if not os.path.isfile(helper):
        return False
    medium = current_medium()
    if medium == 'internal':
        prompt = T(32185)
    elif medium == 'external':
        prompt = T(32186)
    else:
        return False
    if not DIALOG.yesno(T(32184), prompt):
        return False
    try:
        subprocess.run([helper, 'switch'], timeout=30,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        DIALOG.ok(T(32184), T(32187))
        return False
    return True


if len(sys.argv) > 1 and sys.argv[1] == 'switch':
    switch_system()
    raise SystemExit(0)

window = Settings('HisiELECSettings.xml', ADDON.getAddonInfo('path'), settings_skin_dir(), '1080i')
window.doModal()
del window
CLIENT.stop()
