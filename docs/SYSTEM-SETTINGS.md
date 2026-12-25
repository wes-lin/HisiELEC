# 系统设置

Kodi 的 HisiELEC 设置入口来自 `addons/script.hisielec.settings/`。
界面与资源来源见插件内的上游说明和许可证；系统后端是本工程的 Debian 适配器。
当前默认皮肤的入口配置见 [PRODUCT-DEFAULTS.md](PRODUCT-DEFAULTS.md)。

## 当前功能

设置页提供系统、网络、连接、服务和关于等分类。网络界面支持查看状态、
扫描热点、输入密码、连接/断开、忘记热点和开机自动连接；无线 IPv4 支持
DHCP、静态地址、网关和 DNS。支持开放网络和 WPA/WPA2-PSK，当前管理单个保存
热点；有线接口由 Debian 网络配置管理。

系统设置提供主机名、时区、NTP 和时间服务器等已有后端接口。
中英文文案使用 Kodi 标准语言资源（`resource.language.en_gb`、`zh_cn`），
界面操作调用后台服务，不把密码写入命令行。
具体字段和权限检查由 `resources/lib/network-settings`、`system-settings` 负责。

## 关机菜单与一次性系统切换

HisiELEC 的关机菜单（Contuary 的 `DialogButtonMenu.xml`，由
`patches/contuary/0003-power-menu-system-switch.patch` 加入）包含两个动态条目：

- `SystemSwitchTarget=external` 时显示“切换到外部系统”；
- `SystemSwitchTarget=internal` 时显示“切换到内部系统”。

条目点击后关闭关机菜单并执行
`RunScript(script.hisielec.settings,switch)`。设置插件 `default.py`：

- 提供 `current_medium()`：读取 `/proc/cmdline` 的 `root=`，`/dev/mmcblk0p8` 或
  `/dev/mmcblk0` 判为 `internal`，`/dev/mmcblk1p2` 或 `/dev/sda2` 判为 `external`。
- 参数为 `switch` 时调用 `switch_system()`：确认对话框后运行
  `/usr/sbin/histb-system-switch switch`，失败时弹出“系统切换失败”提示。
- 文案使用语言资源 id `32182`–`32187`（英文与简体中文）。

由于 Kodi 菜单由皮肤渲染，无法直接读取 `/proc/cmdline`，启动器
`runtime/kodi-session.sh` 在拉起 Kodi 之前运行 `runtime/system-switch-label.py`，
把当前介质对应的目标（`external` 或 `internal`）写入活动皮肤的
`userdata/addon_data/<skin>/settings.xml` 的 `SystemSwitchTarget` 设置；
没有切换助手时不写入并移除旧值。默认 bootargs 的恢复由公共
`histb-resize-root` 在启动早期调用 `histb-system-switch restore` 完成。

切换行为：从内部系统切到外部，或从外部系统切到内部时，`histb-system-switch`
改写 eMMC p2 的 64 KiB bootargs 镜像并读回 SHA-256 校验，然后重启。内部系统
启动后自动恢复默认 USB → TF → eMMC 顺序，因此切换只生效一次。

## 后台与持久化

`hisielec-settings.service` 通过 Unix socket 调用适配器；服务不可用时回退为
逐次执行子进程。设置与适配器通过 JSON 交互，输入在写配置前校验。
WPA 文件按 0600 权限原子写入，网络服务管理认证及 DHCP/静态配置，路由使用
Wi-Fi metric600 以保留有线优先级。已有 NetworkManager/ConnMan 时不新建第二套
竞争的管理服务。当前 Kodi 与适配器按 root 运行。

`configure-kodi-defaults.py` 幂等补齐温度命令和 CA 路径，保留用户已有值。
CPU 温度由系统传感器工具提供；没有独立 GPU 测量时不冒充 GPU 温度。

## 安装和检查

完整应用打包自动携带插件、后台、服务及默认配置；镜像 overlay 由
`prepare-image-overlay.py` 生成，公共 bootargs 镜像与切换助手由 SDK 打包器注入，
overlay 不得重复包含这些共享文件（`check-image-defaults.py` 校验）。
`install-network-settings.sh` 用于显式更新目标系统上的设置组件，会更新服务并
使其生效；它不属于普通宿主镜像构建步骤。安装与设备参数需按脚本帮助核对。

本地测试位于 `tests/test_settings_service.py`、`test_settings_navigation.py`、
`test_network_address.py` 和 `test_system_switch.py`（覆盖切换标签脚本、介质识别、
确认对话框与切换助手调用）。实际新装系统、错误密码恢复、物理遥控与长期网络负载
需要分别上板验证，不能从配置测试通过推导。
