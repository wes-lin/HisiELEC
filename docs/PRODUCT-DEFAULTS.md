# 产品默认值

应用包与镜像 overlay 均使用工程自有默认值，不从运行中的盒子复制 userdata、
凭据或个人设置到公开镜像。

## 视频能力默认值

- HiSTB HEVC 最大编码尺寸为 4096×2160，Kodi 适配层与 native 视频库一致；
  H.264 仍限制在 1920×1080。既有 UHD MMZ 下限不变。
- 4096 级 HEVC 仅代表接口允许，不代表所有 4096 素材在板端都能稳定满速。

## 字体与界面

- `configure-bookworm-skin.py` 把 `share/kodi/media/Fonts/hisielec-cjk.ttf`
  建为指向 `/usr/share/fonts/truetype/wqy/wqy-microhei.ttc` 的符号链接，由镜像
  依赖 `fonts-wqy-microhei` 提供中文字形。
- Estuary 的 `Font.xml` 中移除 `Noto Compact` 字体集，保存固定字体名的条目改为
  `hisielec-cjk.ttf`，`Default` 字体集使用 `font27`（27）。
- 标题分隔符 `U+2219` 替换为受支持的 `U+00B7`；标题高度、分组与图标位置恢复为
  上游 1080p 几何（标题 35、分组 38/14、图标 top 4）。
- 默认字体 `lookandfeel.font=Arial`，`lookandfeel.skin=skin.contuary`（不带
  `default` 属性），日志级别 0，`sources.xml` 仅包含 `/mnt/media/`，不携带
  `passwords.xml`、WebDAV 源或局域网地址。

## 默认皮肤 Contuary

镜像打包固定版本的 Contuary 皮肤 `skin.contuary`（来源与提交见
`sources.lock.json` 的 `contuary_skin`）。`scripts/build-contuary-skin.sh` 按锁定提交
克隆，`scripts/skin-contuary.py` 把补丁应用到私有副本，不修改上游检出；补丁位于
`patches/contuary/`，以 `patch --forward` 应用：

- `0001-settings-distribution-entry.patch`：在皮肤设置面板加入 HisiELEC 设置入口，
  保留 Event log 项但隐藏。
- `0002-cjk-font-fallback.patch`：默认字体集改为 `arial.ttf`，避免上游
  `NotoSans-Regular.ttf` 缺少汉字导致中文标签空白。
- `0003-power-menu-system-switch.patch`：在关机菜单加入两个动态系统切换条目，
  分别由 `SystemSwitchTarget=external|internal` 控制显示，点击后关闭菜单并执行
  `RunScript(script.hisielec.settings,switch)`。

`scripts/skin-contuary.py::verify` 校验：皮肤 id、版本、`xbmc.gui` 依赖、设置
面板补丁状态、关机菜单两个切换条目的标签与可见条件、默认字体集面、以及不得
引用 `skin.estuary`；任一不满足都会使构建失败。

新 userdata 选择 `skin.contuary` 与 `Arial` 字体集；Estuary 保留安装并启用作为
回退。Kodi 在皮肤加载失败时会回退到系统默认皮肤名，因此
`share/kodi/system/settings/settings.xml` 中默认皮肤必须保持 `skin.estuary`。

## 仅显示待机，不启用真实 S3 暂停

配套的 USB 2.4G 遥控器没有可用的硬件唤醒路径，真实 S3 suspend 会让设备无法
通过遥控唤醒。Kodi 的 Suspend 项来自 logind 的 `CanSuspend`，因此镜像在
`runtime/sleep-no-suspend.conf` 中关闭全系统 suspend，安装为
`/etc/systemd/sleep.conf.d/50-hisielec-no-suspend.conf`（`AllowSuspend=no`）。
不使用 `AllowSuspend=nob`，因为它仍允许 root 级 suspend 请求。

唯一可达的休眠方式是显示待机：Kodi 正常退出（状态 0）时 `hisielec-standby.sh`
切断 TMDS，`hisielec-powerd` 在下一次按电源键时重新拉起 Kodi；`hisielec.service`
的 `ExecStopPost` 与唤醒前 `hisielec-hdmi signal on` 负责接线，`logind-power-key.conf`
把电源键交给 `hisielec-powerd` 处理。

运行期不要重启 `systemd-logind`：它持有设备访问会话，重启后运行中的 Kodi 仍持有
已失效的 evdev 句柄，遥控按键会静默失效。修改 logind 配置后应完整重启，或重启
`hisielec.service` 让 Kodi 重新获取输入设备。

## 首次启动皮肤启用

新 profile 没有 Kodi 插件数据库，而 Kodi 通过该数据库启用插件。当前方案依赖
Kodi 自己的 `system/addon-manifest.xml`：`CAddonMgr::Init()` 在 `Application`
加载皮肤之前读取清单，`SyncInstalled()` 会在首次扫描时以 `enabled=1` 插入清单中
的插件。`configure-bookworm-skin.py` 因此加入：

```xml
<addon optional="true">skin.contuary</addon>
<addon optional="true">script.hisielec.settings</addon>
```

`optional="true"` 使 Kodi 首次扫描自动启用，同时允许用户之后禁用或切换皮肤；
普通 `<addon>` 会把皮肤变成强制系统插件。`enable-settings.sh` 仅作为设置插件被
用户禁用或旧镜像升级时的运行期兜底。

`check-product-defaults.py` 校验两个清单条目存在且带 `optional="true"`。

## 设置插件布局

`script.hisielec.settings` 为每个受支持皮肤各带一份布局：
`resources/skins/Default/1080i/` 与 `resources/skins/skin.contuary/1080i/`，
每个布局目录必须有独立 `media/` 树（Kodi 从分辨率目录的上一级解析窗口媒体）。
两套布局不得引用两套皮肤中都不存在的 `font13_title`/`font24_title`；Estuary 布局
使用焦点色 `FF12B2E7`，Contuary 布局必须使用皮肤色变量（`button_focus`）而不是
Estuary 焦点色。Contuary 布局自带中性背景 `media/bg.jpg`，替换原版偏青色壁纸。

## 构建集成

`build-kodi.sh` 应用工程 overlay 并重编 native 视频库和 Kodi。
`package-prototype.py` 暂存固定版本 Contuary 皮肤，调用
`configure-bookworm-skin.py`，复制默认 userdata，并在生成清单前运行
`check-product-defaults.py`。镜像组装使用该打包应用，先运行
`check-product-defaults.py`，再构建 overlay 并运行 `check-image-defaults.py`
校验 rootfs 级策略（systemd unit、logind、sleep、系统切换标签接线和公共文件
不得由 overlay 重复提供）。

运行应用默认值检查（在工作区根目录执行）：

```sh
python3 HisiELEC/scripts/check-product-defaults.py build/hisielec/bookworm/prototype
```

检查项包括：CJK 字体符号链接、Estuary `Noto Compact` 不存在、标题几何、
`lookandfeel.font=Arial`、`lookandfeel.skin=skin.contuary`、系统默认皮肤保持
`skin.estuary`、Contuary/Estuary addon 存在、设置插件两套布局与媒体树、
addon-manifest 可选条目、`sources.xml` 路径、默认 userdata 不含 WebDAV 或
局域网地址等个人网络配置。

## 隐私与升级

默认 sources 只有 `/mnt/media/`；密码、WebDAV 源、token、SSH 凭据和 Wi-Fi 凭据
均不从盒子导入。个人网络源应另存为独立私有备份。

已有 userdata 不会被启动初始化覆盖：新镜像得到上述默认值，保留 userdata 的升级
继续使用用户选择的字体和日志级别；Contuary 皮肤与设置插件的既有用户设置也保留。
