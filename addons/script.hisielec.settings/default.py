# SPDX-License-Identifier: GPL-2.0-or-later
"""Kodi settings window; the system adapter owns networking and credentials."""
import json
import ipaddress
import subprocess
import xbmc
import xbmcaddon
import xbmcgui

ADDON = xbmcaddon.Addon()
T = ADDON.getLocalizedString
DIALOG = xbmcgui.Dialog()
ERRORS = {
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
}


def call(action, **params):
    progress = xbmcgui.DialogProgressBG()
    progress.create(T(32000), T(32031))
    try:
        reply = subprocess.run(['/opt/hisielec/network-settings'],
                               input=json.dumps(dict(action=action, **params)),
                               text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               timeout=240)
        data = json.loads(reply.stdout)
        if not data.get('ok'):
            raise RuntimeError(T(ERRORS.get(data.get('error'), 32052)))
        return data['result']
    except (OSError, ValueError, subprocess.SubprocessError):
        raise RuntimeError(T(32051)) from None
    finally:
        progress.close()


def safe(text):
    return text.replace('[', '［')


def state_name(state):
    return T({'COMPLETED': 32017, 'DISCONNECTED': 32008, 'SCANNING': 32033,
              'INACTIVE': 32037, 'INTERFACE_DISABLED': 32036,
              'ASSOCIATING': 32034, 'AUTHENTICATING': 32035,
              '4WAY_HANDSHAKE': 32035}.get(state, 32038))


def details(state):
    wired = '; '.join('{} {}'.format(x['interface'], ', '.join(x['addresses']))
                      for x in state.get('wired', []))
    return T(32040).format(safe(state['ssid']) or T(32008), state_name(state['state']),
                          ', '.join(state['addresses']) or T(32010), wired or T(32010),
                          T(32013 if state['autoconnect'] else 32014))


def connect(net):
    if not net['supported']:
        DIALOG.ok(T(32000), T(32029))
        return
    password = ''
    if net['secure']:
        keyboard = xbmc.Keyboard('', T(32027), True)
        keyboard.doModal()
        if not keyboard.isConfirmed():
            return
        password = keyboard.getText()
        if not password:
            return
    elif not DIALOG.yesno(T(32000), T(32028)):
        return
    try:
        state = call('connect', ssid=net['ssid'], password=password)
    finally:
        password = ''
    DIALOG.ok(T(32000), T(32039).format(safe(state['ssid']), ', '.join(state['addresses'])))


class Settings(xbmcgui.WindowXMLDialog):
    def onInit(self):
        self.section = 0
        self.nets = []
        self.getControl(20).setLabel(T(32000))
        self.getControl(23).setLabel(T(32005))
        self.getControl(2000).setLabel(T(32004))
        self.getControl(2001).setLabel(T(32003))
        sidebar = self.getControl(1000)
        sidebar.reset()
        sidebar.addItems([T(32001), T(32002)])
        self.refresh()
        self.setFocusId(1000)

    def refresh(self):
        try:
            self.state = call('status')
            rows = self.getControl(1200)
            rows.reset()
            self.getControl(21).setLabel(T(32001 if self.section == 0 else 32002))
            self.getControl(22).setLabel(T(32054 if self.section == 0 else 32055))
            if self.section == 0:
                wired = '; '.join('{} {}'.format(x['interface'], ', '.join(x['addresses']))
                                  for x in self.state.get('wired', []))
                entries = [(32007, safe(self.state['ssid']) or T(32008)),
                           (32006, state_name(self.state['state'])),
                           (32009, ', '.join(self.state['addresses']) or T(32010)),
                           (32011, wired or T(32010)),
                           (32012, T(32013 if self.state['autoconnect'] else 32014)),
                           (32015, safe(self.state['saved_ssid']) or T(32016)),
                           (32059, T(32061 if self.state['ipv4']['method'] == 'dhcp' else 32062))]
                for label, value in entries:
                    item = xbmcgui.ListItem(T(label), value)
                    item.setProperty('icon', 'eth.png' if label == 32011 else 'wlan.png')
                    rows.addItem(item)
            else:
                self.nets = call('scan')
                self.nets.sort(key=lambda n: (n['ssid'] != self.state['ssid'],
                                             n['ssid'] != self.state['saved_ssid'], -n['signal']))
                for net in self.nets:
                    flag = 32017 if net['ssid'] == self.state['ssid'] and self.state['state'] == 'COMPLETED' else 32018 if net['ssid'] == self.state['saved_ssid'] else 32019
                    item = xbmcgui.ListItem(safe(net['ssid']), '{} · {}'.format(T(flag), T(32020 if net['secure'] else 32021)))
                    item.setProperty('icon', 'wlan.png')
                    item.setProperty('signal', '{} dBm'.format(int(net['signal'])))
                    rows.addItem(item)
                if not self.nets:
                    rows.addItem(xbmcgui.ListItem(T(32032)))
        except RuntimeError as error:
            DIALOG.ok(T(32000), str(error))

    def onAction(self, action):
        if action.getId() in (9, 10, 92):
            self.close()
        elif self.getFocusId() == 1000:
            section = self.getControl(1000).getSelectedPosition()
            if section != self.section:
                self.section = section
                self.refresh()

    def onClick(self, control):
        try:
            if control == 2001:
                self.close()
            elif control == 2000:
                self.refresh()
            elif control == 1000:
                self.section = self.getControl(1000).getSelectedPosition()
                self.refresh()
                self.setFocusId(1200)
            elif control == 1200:
                pos = self.getControl(1200).getSelectedPosition()
                if self.section == 0:
                    if pos == 6:
                        self.configure_ipv4()
                        self.refresh()
                    elif pos == 4:
                        choice = DIALOG.select(T(32012), [T(32057), T(32058)],
                                               preselect=0 if self.state['autoconnect'] else 1)
                        if choice >= 0:
                            call('autoconnect', enabled=choice == 0)
                            self.refresh()
                    else:
                        DIALOG.ok(T(32006), details(self.state))
                elif 0 <= pos < len(self.nets):
                    self.connection(self.nets[pos])
        except RuntimeError as error:
            DIALOG.ok(T(32000), str(error))

    def configure_ipv4(self):
        state = call('status')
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
            choice = DIALOG.select(T(32059), [T(label) + (': ' + safe(value) if value else '') for label, value in fields])
            if choice < 0 or fields[choice][0] == 32068:
                return
            field = fields[choice][0]
            if field == 32060:
                selected = DIALOG.select(T(32060), [T(32061), T(32062)], preselect=1 if manual else 0)
                if selected >= 0:
                    data['method'] = 'static' if selected else 'dhcp'
            elif field == 32067:
                try:
                    data['dns'] = [str(ipaddress.IPv4Address(value.strip())) for value in dns.split(',') if value.strip()]
                    if len(data['dns']) > 3:
                        raise ValueError()
                    if manual:
                        network = ipaddress.IPv4Network(data['address'] + '/' + mask, strict=False)
                        data['prefix'] = network.prefixlen
                        data['netmask'] = mask
                        if data['gateway']:
                            ipaddress.IPv4Address(data['gateway'])
                except ValueError:
                    DIALOG.ok(T(32000), T(32071))
                    continue
                if DIALOG.yesno(T(32059), T(32070)):
                    call('configure_ipv4', ssid=state['saved_ssid'], ipv4=data)
                    DIALOG.ok(T(32000), T(32072))
                    return
            else:
                value = dns if field == 32066 else mask if field == 32064 else data['address' if field == 32063 else 'gateway']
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
        state = call('status')
        saved = net['ssid'] == state['saved_ssid']
        connected = net['ssid'] == state['ssid'] and state['state'] == 'COMPLETED'
        options = [(32023, 'disconnect')] if connected else [(32022, 'reconnect' if saved else 'connect')]
        if saved:
            options += [(32059, 'configure'), (32024, 'connect'), (32025, 'forget')]
        options += [(32006, 'status')]
        choice = DIALOG.select(safe(net['ssid']), [T(label) for label, _ in options])
        if choice < 0:
            return
        action = options[choice][1]
        if action == 'connect':
            connect(net)
        elif action == 'configure':
            self.configure_ipv4()
        elif action == 'status':
            DIALOG.ok(T(32006), details(state))
        elif action == 'forget':
            if DIALOG.yesno(T(32000), T(32030)):
                call('forget', ssid=net['ssid'])
        else:
            call(action)
        self.refresh()


window = Settings('HisiELECSettings.xml', ADDON.getAddonInfo('path'), 'Default', '1080i')
window.doModal()
del window
