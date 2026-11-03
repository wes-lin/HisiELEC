# LibreELEC Wi-Fi 设置设计对照（2026-11-03）

## 参考版本

- 用户提供的本地树：`../LibreELEC.tv`，提交 `2bb0c528e76efe8e6cef51cff4b162b61bbe8449`。
- `packages/mediacenter/LibreELEC-settings/package.mk` 指定设置插件
  `43b834fa64cb4901c86c96275b417e728d34dda7`，依赖 Python3、connman、dbussy。
- 对应插件源码已按配方 SHA256 `fc2ffea6e4fefcfb543b6babe1e21bed7c0cf2c30b495f8434dd07a0e2c3d1ce`
  验证后解包到外部构建目录 `build/hisielec/references/LibreELEC-settings/`。
- 本地 ConnMan 配方为2.0，配置 `--disable-wifi --enable-iwd`，无线后端使用 iwd。
  不能把旧版本的 wpa_supplicant 依赖说明当成该分支的实际设计。
- 只读取 LibreELEC 工程，没有运行其镜像构建或修改该工程。

## 设计与当前实现

| LibreELEC 设计证据 | HisiELEC 本轮对应 |
|---|---|
| `resources/lib/modules/connman.py` 的 `menu` 分开 Network 与 Connections | 主菜单分为“网络”和“连接”；前者显示状态/自动连接，后者显示热点 |
| `menu_connections` 获取 State、Favorite、Strength、Security、IPv4 | 列表显示已连接/已保存/可用、信号与加密方式，已连接项优先；状态页显示无线及有线IPv4 |
| `open_context_menu` 按连接及保存状态选择 Connect/Disconnect/Configure/Delete/Refresh | 选中热点后提供连接、断开、重新输入密码、忘记、状态及返回；已保存热点可复用凭据 |
| `dbus_connman.Agent.RequestInput` 异步请求凭据，支持取消 | 使用 Kodi 隐藏输入键盘；取消不发起连接；密码仅通过 stdin 交给系统适配器 |
| ConnMan 使用 Service/Technology/Manager 属性和信号 | 当前仍调用已验证的 HisiELEC Wi-Fi 系统服务；UI 与后台分离，后续可替换后台 |
| ConnMan 持久化在 `/storage/.cache/connman`，服务拥有 DHCP/路由/DNS | Debian 版目前由其既有 Wi-Fi unit/dhclient 管理，不让界面直接改有线接口或抢占网络管理器 |
| 默认优先 ethernet，再 wifi | 当前无线路由 metric600，有线优先；既有连接保持 |

## 边界与后续

当前不是完整 LibreELEC 插件移植，也没有在板上安装第二个 ConnMan/iwd 管理器。
0.4版入口仅名为“HisiELEC”，使用 Estuary 原 LibreELEC 图标；直接复用固定版本插件的背景、面板、菜单及按钮控件和媒体资源，按 Debian 后端适配控件 ID、字体和内容。上游来源和许可证保留在插件 UPSTREAM.md、UPSTREAM-COPYING 与 LICENSES 中。热点操作和密码输入沿用 Kodi 标准对话框。使用 Kodi 标准语言资源，提供英文和简体中文，随界面语言选择；没有直接移植完整 LibreELEC 插件。
首版只管理一个保存的热点；IPv4 静态地址、掩码、网关及 DNS 已支持，设置按无线接口和热点保存。多配置漫游、IPv6、真正的无线电开关、
连接中取消、基于 D-Bus 信号的实时刷新尚未实现。
若继续复用完整插件，需要先适配 `/storage` 路径、dbussy/ravel、ConnMan/iwd 生命周期，
并明确取代现有 wpa_supplicant/dhclient 的迁移和回退流程，不能同时争用同一无线接口。

本轮系统适配器已验证状态读取、热点扫描、授权热点连接及 DHCP、无效密码参数拒绝，
以及拒绝忘记其他热点。忘记当前热点、所有界面菜单逐项遥控操作及全新安装路径未全部验收。
具体安装见 [系统设置基础版](SYSTEM-SETTINGS.md)。

2026-11-04：升级本工程自有 Wi-Fi unit，统一由 network-service 管理认证及 DHCP/静态 IPv4。已通过静态配置、服务重启持久化、DHCP 自定义 DNS、恢复自动配置和有线优先级实测。高级配置目前面向 Wi-Fi；有线仍由 Debian ifupdown 管理，不提供有线地址编辑。
