# 架构与接口边界

## 构建分层

- 工作区：仓库注册、源码引用、公共 SDL2/ALSA、依赖调度与系统选择。
- SDK：6.12 内核、DTB、媒体/GPU/Wi-Fi 模块、固件、bootloader、启动参数和镜像打包。
- Debian：从签名仓库制作 Bookworm 基础系统，安装板级服务和公共模块。
- HisiELEC：扩展 Debian 软件包依赖，构建 Kodi、皮肤、设置插件和 IPTV 插件，叠加运行服务。

HisiELEC 使用 Debian 12 / systemd。下载、工具链、编译目录与产物位于工作区，
镜像由 `scripts/assemble-image.sh` 合成并交给 SDK 公共打包器。

## 播放与显示

Kodi VideoPlayer 负责解封装、音频、字幕、主时钟和播放控制。
HiSTB codec、buffer 与 renderer 直接位于 Kodi 进程中，通过 native 库对接
VDEC → VPSS → WIN；GUI 和字幕通过 EGL/GLES → Mali/HIFB 输出。
音频通过 Kodi AudioEngine、ALSA 和海思 AO/HDMI 输出。

新增源码主要位于 `overlay/kodi/xbmc/cores/VideoPlayer/HiSTB/` 和
`overlay/kodi/xbmc/windowing/histb/`。帧生命周期、seek/reset、硬件背压和清理
由对应后端维护，不引入第二个播放器时钟。普通软件视频保留 Kodi FFmpeg 路径。

`runtime/` 保存显示准备（`prepare-display.sh`、`gui-mode.py`）、平台检查、
Kodi 会话（`kodi-session.sh`）、系统切换标签（`system-switch-label.py`）和
电源入口（`hisielec-standby.sh`、`hisielec-power.service`）；
设置插件与系统 unit 分别由 `addons/`、`runtime/` 保存，镜像 overlay 在构建时生成。
各 systemd 单元由 `prepare-image-overlay.py` 安装到 `/etc/systemd/system/`。
具体显示交接见 [STARTUP-DISPLAY.md](STARTUP-DISPLAY.md)，设置与切换菜单见
[SYSTEM-SETTINGS.md](SYSTEM-SETTINGS.md)。

## 发布边界

三个系统消费同一公共内核包，模块必须同时匹配日期版本和文件校验值。
公共打包器会向每个系统 rootfs 注入 `histb-resize-root`、
`histb-system-switch` 及两份 64 KiB bootargs 镜像；HisiELEC overlay 只提供
`/opt/hisielec` 下的应用与运行文件，不复制这些共享文件。
rootfs 为 ext4，系统和设置持久化由当前 Debian 服务及应用路径管理。
成品为 eMMC 分区包与 USB/TF 通用整盘镜像，不宣称具有只读系统、A/B 更新
或原子回滚能力。发布包保留版本、校验清单和恢复所需的配套启动文件
（含 `bootargs-force-emmc.bin` 与 `emmc_bootargs_force_emmc.txt`）。
