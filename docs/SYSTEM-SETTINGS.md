# HisiELEC 系统设置基础版

2026-11-03：参考 LibreELEC 的“设置插件 + 系统网络后端”分工，以及
Estuary 已有的发行版设置入口。参考源码：
[LibreELEC settings](https://github.com/LibreELEC/service.libreelec.settings)、
[ConnMan 模块](https://github.com/LibreELEC/service.libreelec.settings/blob/master/resources/lib/modules/connman.py)。
本实现为独立编写的 Debian 适配器，不宣称已经移植 LibreELEC/ConnMan。

## 入口和功能

Kodi 设置页 → **HisiELEC**；也可从程序附加组件运行。
0.4 版复用 LibreELEC 资源和双栏 WindowXML，按本地 LibreELEC 源码分为“网络/连接”，支持状态、热点扫描、密码输入、
复用已保存热点、断开、忘记和开机自动连接开关。
详细对照见 [LibreELEC Wi-Fi 设计](LIBREELEC-WIFI-DESIGN.md)。
首版支持单个已保存热点、开放网络与 WPA/WPA2-PSK，不支持企业认证和仅 SAE 的热点。
SSID 的 iw UTF-8 转义会解码为中文，非 UTF-8 名称暂不列出。

插件在 `addons/script.hisielec.settings/`，默认通过 `hisielec-settings.service`
（Unix socket）调用插件自带的 `resources/lib/network-settings` 与
`resources/lib/system-settings`；服务不可用时才回退为逐次执行适配器子进程。
两套适配器之间仍以 stdin/stdout JSON 协议交互。密码不通过命令行参数传递，
不写入插件设置或源码；WPA 配置以 0600 权限原子更新。
输入错误在改动配置前拒绝，连接超时会尝试恢复原配置并重启原连接。
错误密码恢复分支尚未以真实错误密码进行完整现场验收。

已存在 `hisielec-wifi.service` 时沿用该服务及其 watchdog，不接管有线接口。
没有该服务时，首次连接可生成 HisiELEC 自有 Wi-Fi unit，并使用随包的
`network-service` 与 Debian dhclient（路由 metric600）。若系统已经运行
NetworkManager/ConnMan，则拒绝新建第二套网络管理器。
首次新建服务的路径尚未在全新刷机系统验收；当前实测使用既有 Wi-Fi 服务。

当前 Kodi 以 root 运行，适配器也要求 root。这不是非特权 Kodi 的权限代理；
后续若降权，需要独立的受控系统接口，不能直接给普通用户任意系统命令权限。

## 安装和打包

`package-prototype.py` 自动打包插件、适配器和新安装所需服务脚本。
设置相关脚本统一归属插件目录 `addons/script.hisielec.settings/resources/lib/`：
`network-settings`、`network-service`、`network-address.py`、`network-dhcp-hook`、
`system-settings`、`enable-settings.sh`、`kodi-temperature`、`configure-kodi-defaults.py`。
插件运行时从该目录直接调用 `network-settings` 与 `system-settings`，不在
`/opt/hisielec/` 保留第二份副本；只有被 systemd/Kodi 引用的服务脚本
（`network-service`、`network-address.py`、`network-dhcp-hook`、`kodi-temperature`
等）按固定路径安装到运行目录。
`configure-kodi-defaults.py` 在 Kodi 启动前幂等补齐 `advancedsettings.xml` 的
`cputempcommand` 与 `network/catrustfile`，只追加缺失项，保留用户已有配置。
`runtime/` 只保留启动、会话、显示与 Kodi 控制等系统集成脚本。
`scripts/install-network-settings.sh` 会把 `runtime/hisielec-settings.service`
按 `@APP@` 替换后写入 `/etc/systemd/system/`，`daemon-reload` 并启用、重启该服务；
`package-prototype.py` 也会打包这个 unit。
`configure-bookworm-skin.py` 对齐 LibreELEC 的顶部入口：将 HisiELEC 放到 Event log 原位置，插件存在时隐藏 Event log，避免在下方再增加一项。重复安装不会生成重复入口。
`hisielec.service` 的 ExecStartPost 在本机 RPC 就绪后仅启用本工程自带插件。

只更新已有测试板的插件可执行：

```sh
bash scripts/install-network-settings.sh /opt/hisielec
```

Kodi 空闲时重启以发现新插件；增量安装脚本会备份并升级本工程自有旧 Wi-Fi unit；正在连接时会重连一次，保留热点凭据和服务开机状态。有线接口保持由 Debian 管理。
完整安装通过更新后的包及 hisielec.service 完成。

## 已验证

- 插件由 Kodi Python3 解释器加载并启用，中文菜单及网络状态对话框可打开。
- 系统适配器扫描出热点，并正确处理中文 SSID 转义。
- 无效短密码拒绝，原配置 SHA256 不变。
- 使用既有授权热点完成一次实际配置更新、认证及 DHCP。
- 凭据文件 0600，有线默认路由保持，Wi-Fi 地址 192.168.5.16。
- 服务重启后插件仍启用，设置页入口可用。

日志：`logs/20261103/network-settings/backend-connect.log`。
首次系统安装、物理遥控器逐项操作、真实错误密码回退及长期压力尚未验收。

## 历史诊断（192MiB 配置；后续已恢复 256MiB）

启动序列抓取 20 帧：约 0.4 ～ 1.5 秒为黑画面，1.8 秒出现原有 Kodi 启动图，
约 3 秒进入主页；启动图文件和默认开关均存在，不将启动过渡黑屏当成启动图丢失。
证据：`artifacts/startup-capture/`；该时间来自一次服务启动，不是完整冷启动耗时。

“抓特务”短测：3840×1616、HEVC Main10 HDR、24fps，媒体池 192MiB。
日志提示原生 UHD 路径要求至少 256MiB；实际 decoder=`ff-hevc`，无原生 WIN，
因此当前为软件解码，明显卡顿与此一致。固定 60Hz 的 24fps 节奏不均为另一项限制，
不能解释或修复软件 4K 解码的性能问题。恢复 4K 硬解需另测 256MiB 内核及 HDR 色彩。
日志：`logs/20261103/network-settings/grab-short-diagnosis.log`。

## 0.3 界面与语言

设置页仍为独立发行版入口，没有修改 Kodi 原生网络设置字段。
左侧网络/连接分类，右侧状态/热点列表，底部为当前条目说明；与 LibreELEC 主窗口一致，不额外显示刷新/关闭按钮。
入口和插件文案改用 Kodi 标准语言资源，包含 en_GB 与 zh_CN，随 Kodi 界面语言选择。
英文双栏界面已在板端打开并抓取 framebuffer 验证，语言资源键一致性和语法已检查；
简体中文整屏显示尚未切换语言进行现场验收。
截图：`artifacts/settings-ui/network.png`。

媒体池已恢复 256MiB，“抓特务”恢复 HiSTB VDEC 硬解，用户确认短测流畅、基本同步。
后续修正 UHD 路径按 PTS 计算帧率，约 120 ～ 220 秒片段的驱动视频 PTS 与 Kodi 时钟最大采样差 0.277 秒；
这不是物理口型测量，修正版现场音画确认、HDR 色彩和整片长稳仍待验收。
详见 DEBIAN12.md 的本轮 256MiB 验证记录。

## 2026-11-04：原版资源、IPv4 和温度

- 设置页名称为 HisiELEC，使用 Estuary 的 LibreELEC 图标；窗口采用固定上游版本的背景、面板、菜单及 WLAN/以太网资源，布局与 LibreELEC Settings 主窗口逐行对齐。底部 1500/1501 按钮保留上游结构但不赋标签，因此与 LibreELEC 主窗口一样不显示；上游仅在 Wi-Fi 配置子窗口调用 showButton 时才显示按钮。未接入 ConnMan，系统适配器仍为 Debian 版本。
- 主窗口分为 System、Network、Connections、Services、About 五类：System 为 `OS Configuration` 分组加主机名/时区/NTP/时间服务器。About 页照搬 LibreELEC 原版 `about.py` 的只读布局：蓝色标签 + 白色值三行（Distribution / Version / Architecture），下方依次为团队介绍文本框、Support/Documentation/Code/Donations 链接文本框，以及上游同款底部空文本框；取值仅三项，Distribution 固定为 `HisiELEC`、Version 固定为 `0.0.1`、Architecture 取自系统适配器。链接文案暂沿用 LibreELEC 的论坛/wiki/GitHub/OpenCollective 地址。两页底部均无刷新/关闭按钮，仅保留当前条目说明。
- 插件直接执行自身 `resources/lib/network-settings` 与 `resources/lib/system-settings`，`/opt/hisielec/` 不再保留这两个适配器的副本（旧副本曾导致 About 页处理器显示 0、地址格式不一致）。只有被 systemd/Kodi 以固定路径引用的 `network-service`、`network-address.py`、`network-dhcp-hook`、`kodi-temperature` 等仍安装到运行目录。
- 路径：设置 → HisiELEC → 网络 → IPv4 配置；或连接 → 已保存热点 → IPv4 配置。支持 DHCP/静态 IPv4、掩码、可选网关和最多 3 个 IPv4 DNS。DHCP 下留空 DNS 跟随 DHCP；静态模式应按需填写 DNS。编辑后必须选择应用，返回或取消不落盘。
- 配置以 0600 权限保存在 /etc/hisielec/network.json，按接口与 SSID 区分；切换热点不会继承另一热点的静态地址。无线路由及直连路由 metric600，有线优先。配置重连失败会恢复原配置并重新发起连接。
- DNS 使用 resolvconf（若安装），否则在普通 /etc/resolv.conf 中仅维护本接口的标记行，保留既有有线 DNS；其他管理器持有的符号链接拒绝写入。
- 升级工具 scripts/upgrade-network-service.py 只替换本工程自有 Wi-Fi unit，保留 WPA 文件、开机启用状态及原 unit 备份；不替换第三方网络管理器。
- 板端验证：非法广播地址拒绝且原配置不变；静态地址 192.168.5.16/24 及网关/DNS192.168.5.1 可用；绑定无线接口 ping 通过；静态配置经服务重启保留；DHCP 配合自定义 DNS 通过；最后恢复原 DHCP，有线 192.168.5.28 及默认路由保留。未做整机重启测试，也未宣称有线地址编辑或 IPv6 已支持。
- Kodi 原本直接接收不了 hisilicon-temperature 输出的十进制及度数符号。`addons/script.hisielec.settings/resources/lib/kodi-temperature` 转换为 Kodi 要求的整数和 C 标记；默认及既有 advancedsettings.xml 均接入 cputempcommand，保留用户已有自定义命令。默认单位摄氏度，当前板端已设为摄氏度。RPC System.CPUTemperature 读到 69°C；GPU 无独立测量来源，仍显示不可用。
- 英文窗口和高级编辑页面已抓图验证，中英文 77 个语言键通过一致性检查；中文整屏尚未现场验收。

证据：外部构建目录 logs/20261104/settings/ipv4.log，artifacts/settings-ui/libreelec-style.png、ipv4.png；本地验证 python3 -m unittest discover -s tests -p test_network_address.py（4 项测试，含 11 种无效静态参数）。

## 2026-11-04：常驻设置服务（方案 a）

打开设置页原本要对 `system`、`network` 各起一次解释器（每次约 0.5 秒），
因此窗口先出现、右栏要等一下才有数据。方案 a 把两个适配器做成常驻进程：

- `runtime/hisielec-settings.service` 以 root 常驻，启动即预热两套状态快照；
  监听 `/run/hisielec/settings.sock`（`RuntimeDirectory=hisielec`，目录 0750、
  socket 0660，仅 root 可访问）。
- 协议为单行 JSON：请求 `{"op":"call","kind":"system|network","action":...,"params":{...}}`，
  响应 `{"ok":true,"result":...}` 或 `{"ok":false,"error":"<稳定错误码>"}`；
  错误码由 `default.py` 映射成语言字符串，未知错误回退到通用提示。
- 缓存：`system:status` / `network:status` 5 秒，`network:scan` 20 秒；过期条目
  采用 stale-while-revalidate——先返回旧快照、后台线程刷新，窗口不等待命令执行。
  写操作成功后立即失效并回填返回值。
- 扫描：`scan_trigger` 先丢弃扫描缓存再后台预热；窗口打开时的预热线程使
  “连接”页不必等待 `iw scan`。
- 事件：写操作成功后广播 `{"event":"system"|"network"}`；另有 5 秒周期监视
  `wpa_state`/SSID/IPv4 地址，DHCP 或 watchdog 重连等无人触发的状态变化也会推送。
  插件订阅线程只置 `pending_refresh`，由下一次按键处理，避免跨线程操作窗口。
- 兼容：socket 不存在时客户端抛 `Unavailable`，`default.py` 回退到旧的逐次适配器
  子进程路径，未安装该服务的旧镜像仍可用。
- 并发：写操作按 kind 串行，并复用 `/run/hisielec-network.lock` 与一次性适配器
  互斥，避免两套入口交错修改网络配置。

实测（hi3798mv200，2026-11-04，板端同一构建内 A/B 对比）：

- socket 单次状态请求：system 2.5 ms、network 5.7 ms；缓存命中 2.5–3.5 ms。
- 服务路径：插件 `onInit` 内数据抓取 47 ms，窗口 209 ms 时数据已就绪。
- 强制回退一次性适配器：1233 ms（system 727 ms + network 478 ms），
  窗口 1429 ms 才就绪——即改造前“等一下才有数据”的来源。
- 一次性适配器基线：system 508–512 ms、network 481–524 ms（解释器启动占主要部分）。
- 事件推送：订阅端在写操作完成后收到 `{"event": "system"}`。
- 板端截图：System / Network / Connections / Services / About 五页数据完整。
- 本地：`python3 -m unittest tests.test_settings_service` 7 项通过。

证据：`.tmp/shots/svc_s1..5.png`、`.tmp/shots/open.png`（首帧）、
`.tmp/shots/open_final.png`（数据完整）。

## 2026-11-04：入口位置、方向键和刷新稳定性

对照本地 LibreELEC.tv 的 `1014-estuary-settings-icon.patch` 与固定版本 settings 插件的 `oeWindows.py`，HisiELEC 0.5.1 调整如下：

- 设置页顶部保留文件管理、附加组件、系统信息、HisiELEC 四个入口。Event log 以 `!System.HasAddon(script.hisielec.settings)` 条件隐藏，功能本身保留；下方不再重复显示 HisiELEC。
- 左侧分类上下选中即切换内容，右方向键进入相应设置/连接列表，不需要先按确认。进入普通设置时跳过分组标题；上下方向键逐项移动，修正原先在 Kodi 已经移动后再次前进一项的问题。关于页为静态信息，保持左侧焦点。
- 原窗口逐条 `addItem` 会重复绑定整张列表，初始数据未填完时就可能显示；后台网络通知还会重建系统页。现菜单/列表批量 `addItems`，数据准备好后显示内容，右侧可见页面仅在准备完成后切换。网络通知只刷新网络相关页面。
- 同一页数据变化时更新已有行的属性，保留焦点与滚动位置；Wi-Fi 信号变化不再重排已显示热点，热点成员变化后按 SSID 恢复选择。

行为测试覆盖右键直接进入、单步移动、网络通知不重建系统页、数值更新保持行与焦点，以及扫描变化保持选中热点。可执行 `python3 -m unittest discover -s tests -p 'test_settings*.py'`。

板端更新备份位于 `/root/hisielec-deploy/settings-ui-align-backup/`；本轮只更新设置插件和皮肤配置，无需重编 Kodi 或更换内核。

本轮板端验收：顶部设置页为 4 个入口，HisiELEC 位于原 Event log 位置且下方无重复项；系统、网络、连接、服务分类的右方向键均进入正确列表，关于页保持左侧焦点。系统设置从第一项按 Down 到第二项、Up 返回第一项通过。连接列表空闲后保持选中热点，没有执行连接、断开或改写网络配置。窗口打开 16 次离散采样中，首张为入口页，随后 15 张 640×360 设置窗口采样一致，未观察到逐行填充或布局二次变化；这不是每帧渲染时序保证。Kodi 无 Python 异常，active、NRestarts=0。

5 项窗口行为测试与 7 项 settings service 测试共 12 项通过，皮肤迁移重复执行确认幂等；`package-prototype.py` 已生成包含 0.5.1 插件与新入口的构建目录。证据位于外部构建目录 `settings-ui-align/`，包括 `rpc-results.json`、`open-frames/`、`tests.log` 与 `package.log`。本轮按键使用 Kodi RPC 模拟，未将其记为实体遥控验收。
