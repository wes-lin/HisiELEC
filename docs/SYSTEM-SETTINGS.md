# HisiELEC 系统设置基础版

2026-11-03：参考 LibreELEC 的“设置插件 + 系统网络后端”分工，以及
Estuary 已有的发行版设置入口。参考源码：
[LibreELEC settings](https://github.com/LibreELEC/service.libreelec.settings)、
[ConnMan 模块](https://github.com/LibreELEC/service.libreelec.settings/blob/master/resources/lib/modules/connman.py)。
本实现为独立编写的 Debian 适配器，不宣称已经移植 LibreELEC/ConnMan。

## 入口和功能

Kodi 设置页 → **HisiELEC**；也可从程序附加组件运行。
0.4版复用 LibreELEC 资源和双栏 WindowXML，按本地 LibreELEC 源码分为“网络/连接”，支持状态、热点扫描、密码输入、
复用已保存热点、断开、忘记和开机自动连接开关。
详细对照见 [LibreELEC Wi-Fi 设计](LIBREELEC-WIFI-DESIGN.md)。
首版支持单个已保存热点、开放网络与 WPA/WPA2-PSK，不支持企业认证和仅 SAE 的热点。
SSID 的 iw UTF-8 转义会解码为中文，非 UTF-8 名称暂不列出。

插件在 `addons/script.hisielec.settings/`，调用 `/opt/hisielec/network-settings`，
通过 stdin/stdout JSON 与系统命令适配器交互。密码不通过命令行参数传递，
不写入插件设置或源码；WPA 配置以0600权限原子更新。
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
`configure-bookworm-skin.py` 复用 Estuary 原 LibreELEC 入口的位置和导航布局。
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
- 凭据文件0600，有线默认路由保持，Wi-Fi 地址192.168.5.16。
- 服务重启后插件仍启用，设置页入口可用。

日志：`logs/20261103/network-settings/backend-connect.log`。
首次系统安装、物理遥控器逐项操作、真实错误密码回退及长期压力尚未验收。

## 历史诊断（192MiB 配置；后续已恢复256MiB）

启动序列抓取20帧：约0.4～1.5秒为黑画面，1.8秒出现原有 Kodi 启动图，
约3秒进入主页；启动图文件和默认开关均存在，不将启动过渡黑屏当成启动图丢失。
证据：`artifacts/startup-capture/`；该时间来自一次服务启动，不是完整冷启动耗时。

“抓特务”短测：3840×1616、HEVC Main10 HDR、24fps，媒体池192MiB。
日志提示原生 UHD 路径要求至少256MiB；实际 decoder=`ff-hevc`，无原生 WIN，
因此当前为软件解码，明显卡顿与此一致。固定60Hz的24fps节奏不均为另一项限制，
不能解释或修复软件4K解码的性能问题。恢复4K硬解需另测256MiB内核及HDR色彩。
日志：`logs/20261103/network-settings/grab-short-diagnosis.log`。

## 0.3 界面与语言

设置页仍为独立发行版入口，没有修改 Kodi 原生网络设置字段。
左侧网络/连接分类，右侧状态/热点列表，底部刷新与关闭。
入口和插件文案改用 Kodi 标准语言资源，包含 en_GB 与 zh_CN，随 Kodi 界面语言选择。
英文双栏界面已在板端打开并抓取 framebuffer 验证，语言资源键一致性和语法已检查；
简体中文整屏显示尚未切换语言进行现场验收。
截图：`artifacts/settings-ui/network.png`。

媒体池已恢复256MiB，“抓特务”恢复 HiSTB VDEC 硬解，用户确认短测流畅、基本同步。
后续修正 UHD 路径按 PTS 计算帧率，约120～220秒片段的驱动视频PTS与Kodi时钟最大采样差0.277秒；
这不是物理口型测量，修正版现场音画确认、HDR色彩和整片长稳仍待验收。
详见 DEBIAN12.md 的本轮256MiB验证记录。

## 2026-11-04：原版资源、IPv4 和温度

- 设置页名称为 HisiELEC，使用 Estuary 的 LibreELEC 图标；窗口采用固定上游版本的背景、面板、菜单、按钮及 WLAN/以太网资源。未接入 ConnMan，系统适配器仍为 Debian 版本。
- 路径：设置 → HisiELEC → 网络 → IPv4 配置；或连接 → 已保存热点 → IPv4 配置。支持 DHCP/静态 IPv4、掩码、可选网关和最多3个 IPv4 DNS。DHCP 下留空 DNS 跟随 DHCP；静态模式应按需填写 DNS。编辑后必须选择应用，返回或取消不落盘。
- 配置以0600权限保存在 /etc/hisielec/network.json，按接口与 SSID 区分；切换热点不会继承另一热点的静态地址。无线路由及直连路由 metric600，有线优先。配置重连失败会恢复原配置并重新发起连接。
- DNS 使用 resolvconf（若安装），否则在普通 /etc/resolv.conf 中仅维护本接口的标记行，保留既有有线 DNS；其他管理器持有的符号链接拒绝写入。
- 升级工具 scripts/upgrade-network-service.py 只替换本工程自有 Wi-Fi unit，保留 WPA 文件、开机启用状态及原 unit 备份；不替换第三方网络管理器。
- 板端验证：非法广播地址拒绝且原配置不变；静态地址192.168.5.16/24及网关/DNS192.168.5.1可用；绑定无线接口 ping 通过；静态配置经服务重启保留；DHCP配合自定义DNS通过；最后恢复原DHCP，有线192.168.5.28及默认路由保留。未做整机重启测试，也未宣称有线地址编辑或 IPv6 已支持。
- Kodi 原本直接接收不了 hisilicon-temperature 输出的十进制及度数符号。runtime/kodi-temperature 转换为 Kodi 要求的整数和 C 标记；默认及既有 advancedsettings.xml 均接入 cputempcommand，保留用户已有自定义命令。默认单位摄氏度，当前板端已设为摄氏度。RPC System.CPUTemperature 读到69°C；GPU无独立测量来源，仍显示不可用。
- 英文窗口和高级编辑页面已抓图验证，中英文77个语言键通过一致性检查；中文整屏尚未现场验收。

证据：外部构建目录 logs/20261104/settings/ipv4.log，artifacts/settings-ui/libreelec-style.png、ipv4.png；本地验证 python3 -m unittest discover -s tests -p test_network_address.py（4项测试，含11种无效静态参数）。
