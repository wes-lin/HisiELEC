# Debian 12 基线接入（2026-11-03）

用户已将测试板更换为 `~/histb/debian-for-hi3798` 生成的 Debian 12。
HisiELEC 后续开发以此系统为基础，保留原生海思 Kodi 后端；Buildroot 封装继续后置。

后续测试顺序、通过条件和待测状态集中维护在
[当前测试计划](VALIDATION.md#当前测试计划2026-11-03debian-12)。
本文按阶段保存历史证据；最新板端为 `6.12.0-20261104`，
旧基线的整片结果与新默认 SDK 镜像的待测项目需分开读取。

当前结果：`6.12.0-hisielec` 已写入并启动，Kodi 已设置开机启动，重启后自动进入主页。
H.264 和 1080p HEVC Main10 均确认使用原生后端，用户确认 Main10 画面流畅、声音基本同步。
三轮服务启停、设置持久化及 evdev/libinput 导航测试通过。尚不是独立发行镜像或长稳验收版本。

## 初装 Debian 的观测（接入前）

- Debian 12 bookworm / AArch64；系统内核 `6.12.0-histb`。
- `hisilicon-modules.service` 已加载 15 个显示、视频和音频模块，ALSA 可见 HISI-AIAO。
- `/dev/fb0` 存在；原镜像没有 Mali 设备树节点、devfreq、evdev，不能直接运行 Kodi GPU 界面。
- 设备树媒体池为 128 MiB，CMA 总计 144 MiB。此前 Debian 9 的 256 MiB 测试不适用于本基线。
- TF 由 Debian 自动挂载在 `/mnt/media/<UUID>/`，沿用其挂载管理，不再接管 `/mnt/tf612`。
- 旧 Kodi 21.3 包已在新系统完成动态依赖解析；随包 Python 3.11.7 能执行。
  此项不代表 EGL、硬解或 HDMI 实机通过。

## 构建与安装

```sh
bash ../HiSTBLinuxV100R005C00SPC060-6.12/build.sh sdk
bash ../HiSTBLinuxV100R005C00SPC060-6.12/build.sh sdk --reuse-sdk
```

输出在 `~/histb/build/hisielec/bookworm/`。构建脚本复制现有 media-probe 构建树到独立目录，
使用同一 GCC 12.2 重建内核、15 个媒体模块、GPU 时钟/稳压器/Mali 模块。
内核使用独立版本 `6.12.0-hisielec`，启用 devfreq、evdev、uinput 和 RC/NEC 模块；
设备树继承现有 USB/网络配置，增加已验证 GPU 节点，媒体池使用 192 MiB。
红外硬件节点和遥控键值映射仍待接入，启用 RC core 不等于红外已可用。

构建和打包脚本不访问设备，不写启动分区，也不替换 Debian 镜像产物。
候选内核必须配套其媒体模块；仅更改 vermagic 或使用旧 GPU 模块不可接受。

在板端安装用户态（需先安装 `libasound2-data xkb-data libx11-data fonts-dejavu-core fonts-wqy-microhei systemd-timesyncd`）：

```sh
bash scripts/install-bookworm.sh /path/to/prototype.tar.gz /path/to/gpu/modules
```

安装到 `/opt/hisielec`，服务为 `hisielec.service`，安装脚本不启用或启动服务；本轮通过测试后已在测试板明确启用。
安装脚本会把根系统主机名覆盖为 `HisiELEC`（同步 `/etc/hosts` 的 `127.0.1.1`），
共享的 `debian-for-hi3798` 基线仍保留芯片名 `hi3798mv200`，无需修改该工程或重建基础镜像。
更新完成后删除旧用户态副本；按用户要求不维护旧版本兼容分支。
用户配置位于 `/var/lib/hisielec`，每轮日志位于 `/var/log/hisielec/trial.*`，
字体缓存位于 `/var/cache/hisielec`。原型包不替换系统 libc、udev 或 systemd。

配套内核启动后先执行 `systemctl start hisielec`，检查 GPU、主页和日志。
通过启停及播放回归后再决定是否 `systemctl enable hisielec`。
不要在尚未验证的内核下自动循环启动 Kodi。

## 未完成

遥控器实体按键及红外接收、PGS/更复杂字幕、真实 NAS 的 SMB/NFS 发现与长期吞吐、整片播放与长稳验收。
原先的跳转旧帧释放告警已通过用户态通道重建修正，见下方回归记录；仍需整片和长期验收。
HDR 调色和“抓特务”专项按用户要求暂停。
日志目录：`~/histb/build/hisielec/logs/20261103/`。
当前启动分区已另行备份为 `bookworm/kernel-bookworm-backup.bin`，与旧 Debian 9 的备份分开保存。

## 本轮产物与检查

- Debian 工程提交：`f3315eab73ac199f770a3e11a3ced6c76eb0fbe2`，工作树干净。
- 内核基础提交：`11d53ca7aed9b7b2a302a721e26e4d9bdd6d000d`；本地 6 个修改/新增文件已随候选包保存，并记录 SHA256。这是开发构建。
- 候选 FIP：`bookworm/kernel-candidate/hi_kernel.bin`，14753320 字节，SHA256 `2d730d807720bd21bf7a5be503f43b7eb44002438f6f2258de5ec6e022f6f981`。
- 内核和 18 个厂商/GPU 模块版本均为 `6.12.0-hisielec`。15 个媒体模块的强未定义符号已对照内核及模块导出检查；GPU modpost 检查通过。
- uImage 头/数据 CRC、附加 FDT、FIP 分区容量、板端候选文件 SHA256 全部检查通过。
- 原启动分区完整 32 MiB 备份 SHA256：`b24fe30a1ea09adbd7f999a8a18aeec7ca524d37d588d0763a68f3baf09aee1a`；本机和板端一致。
- 用户已明确授权写入与重启，14753320 字节精确回读哈希通过；当前运行 `6.12.0-hisielec`，媒体池 192 MiB，CMA 总计 208 MiB。
- Debian 字体、ALSA/XKB 数据已安装。服务配置通过 `systemd-analyze verify`；初始 Kodi 界面为 1280×720，HDMI 输出为 1080p60。

- 当前用户态包为 `bookworm/hisielec-kodi21.3-bookworm.tar.gz`，以同目录 `SHA256SUMS` 为准。72 个 ELF 按 Debian 12/glibc 2.36 上限检查通过。
- 已安装到 `/opt/hisielec`，服务 enabled。配置与日志独立保存；默认媒体源为 `/mnt/media/`。
- 按用户要求删除旧原型压缩包、旧 `board-modules` 以及板端旧用户态副本，移除媒体模块的旧文件回退分支。历史测试日志和当前 Debian 12 内核恢复备份保留。

### 1080p 界面（2026-11-03 开发验证）

启动器默认在 Mali 初始化前设置 1920×1080、32 位、双缓冲（虚拟尺寸 1920×2160）；
读取 Kodi 已保存的 720p 设置时使用 1280×720 双缓冲。
HIFB 会在首次打开时恢复默认模式，因此启动器持续持有 fb0 文件描述符，直到退出清理。
停止服务仍恢复保存的控制台模式。界面分辨率改由 Kodi 菜单保存，不再通过 `HISIELEC_GUI_MODE` 覆盖。

板端 Kodi 日志已确认 `GUI format 1920x1080`、60 Hz，图形缓冲区为 16200 KiB；
Main10 原片播放期间 WIN 队列持续增加，ALSA 为 RUNNING。电视观感尚未由用户确认。
Kodi 设置菜单已提供 720p/1080p，确认后通过应用重启生效，详见下节；
GUI 尺寸不支持进程内热切换；HDMI 刷新率可以在保持 GUI 尺寸的情况下切换，见下节。

## HDMI 自动刷新率与整片监测（2026-11-03）

原生显示后端读取电视 EDID 的 CEA VIC，向 Kodi 提供可用刷新率。
自动匹配可选择“开始/停止时调整显示刷新率”；启用时保留当前 GUI 尺寸，
避免触发 Mali 不支持的进程内画布尺寸变化。SYS/DISP 使用共享引用计数，
播放结束释放解码器不会提前关闭显示管理器。

实测 24fps Main10 自动切至 1080p24，25fps H.264 自动切至 1080p50，
两次均有原生 WIN 队列推进和 ALSA RUNNING，停止后恢复 1080p60。
电视未声明 1080p25，因此选择 50Hz。证据：
`logs/20261103/refresh-auto-smoke.log`。
探针验证 23.976/24/29.97/30/50/59.94/60 模式设置和恢复；
23.976 的驱动像素时钟报告为 74157kHz，存在精度差异，
尚未验证物理输出的精确分数频率，不能据此宣称该项时钟精度通过。

`scripts/board-film-soak.py` 从头播放指定本地影片，每 30 秒记录时间、
WIN 队列、ALSA 状态、HDMI 模式、Kodi RSS、可用内存及 CMA；
自然片尾检查播放时长、刷新率恢复和新增内核错误。
2026-11-03 14:59（北京时间）已启动 Tiger 原片的实时整片监测，
片长 5581.386 秒（约 93 分钟），完成前不计入长稳通过项。
板端独立服务为 `hisielec-film-soak.service`，结果及采样位于
`/var/log/hisielec/film-soak/20261103-main10/`。
SSH 断开不会终止此服务；重启会中断测试，`running` 状态本身不代表成功。
实体遥控、SMB/NFS 及 HDR 暂缓。

后续稳定性回归由 `scripts/board-stability-suite.py` 排队执行，
仅在整片结果为 `pass` 后开始；失败或取消时保留证据并停止后续测试。
本轮包含三轮 H.264/Main10 切换及刷新率恢复、三次 H.264 自然片尾、
各两轮六次跳转、Main10 暂停恢复、三轮服务启停和一次空闲 Kodi
SIGKILL 后的服务自动恢复。日志与阶段结果位于
`/var/log/hisielec/stability-suite/20261103/`，服务为
`hisielec-stability-suite.service`。队列启动不代表测试已经通过；
机器检测音频运行和播放进度，不能替代整片口型同步的现场确认。
服务启停与异常退出恢复也不替代物理断电冷启动验证。

### 本轮完成结果

2026-11-03 16:32:35（北京时间）Tiger 整片监测通过：实际运行
5584.49 秒，影片时长 5581.386 秒，自然片尾退出、恢复 1080p60，
新增内核释放/崩溃错误为零。机器采样确认播放推进和音频运行，
整片主观口型同步仍须现场观察。

16:38:26 后续稳定性回归通过，共 13 个阶段：三轮切片/刷新率切换，
三次 H.264 自然片尾，Main10/H.264 各两轮六次跳转，
Main10 暂停恢复/跳转，三轮服务启停，以及一次空闲 Kodi 异常退出自动恢复。
新增内核错误审计通过；物理断电冷启动未测。
证据已归档到 `logs/20261103/film-soak/` 和 `logs/20261103/stability-suite/`。

## Wi-Fi 接入排查与上板验证（2026-11-03）

原 `6.12.0-hisielec` 已内置 `rtl8xxxu`，但没有无线 PHY/网口，
USB 枚举也没有此前使用的 RTL8188FTV `0bda:f179`。
对照 4.4 发现其另有 `0xf98a0000` xHCI、SPI69 中断和
`0xf9960000` 第三路 INNO USB2 PHY；当前 6.12 未启用 xHCI，设备树也缺少该控制器。
后续上板已确认网卡连接在缺失的 xHCI 端口。

已新增 `xhci-hi3798mv200.c`，依据旧 `clk-hiusb3.c` 初始化第三路
PHY 和 xHCI，复用内核通用 xHCI 驱动。所有共享 CRG 操作使用掩码，
保留 EHCI/OHCI 的 PHY0/PHY1；先只启用 high-speed，不改变 SATA/COMBPHY 复用。
单独候选设备树为 `hi3798mv200-media-wifi.dts`，原媒体/GPU 默认设备树不启用它。
源码检查、内核、配套模块及 DTB 编译通过，上板结果如下。

构建隔离候选（不自动写板）：

```sh
mkdir -p ../build/hisielec/wifi-probe
HISIELEC_WORK="$PWD/../build/hisielec/wifi-probe" HISIELEC_KERNEL_WIFI=1 \
  bash ../HiSTBLinuxV100R005C00SPC060-6.12/build.sh sdk
HISIELEC_WORK="$PWD/../build/hisielec/wifi-probe" \
  bash ../HiSTBLinuxV100R005C00SPC060-6.12/build.sh sdk --reuse-sdk
```

候选版本为 `6.12.0-hisielec-wifi`，须配套重建媒体和 GPU 模块，不能混用原模块。
完整候选包已生成于 `build/hisielec/wifi-probe/bookworm/kernel-candidate/`，
包含内核、DTB、媒体/GPU/内核自带模块、固件、源码差异及校验清单；
163 个模块的 ELF vermagic 与候选版本一致，完整 SHA256 清单验证通过。
FIP 为 14753556 字节，SHA256
`5e7ad11f8a3150b6927022a0a20f2b614c1a0d0bcd64638b9017a1fb9658d5d3`。
已在原基线整片与稳定性回归结束后切换候选，保留有线管理连接。

板端已安装 `iw`、`wireless-regdb` 和 Debian 的 `firmware-realtek`。
Bookworm 固件包没有 `rtl8188fufw.bin`，因此另从 linux-firmware 固定提交
`02665d2016e1360cd2135998f36cfa303b5be6e1` 提取该文件并安装，
SHA256 为 `e6189d6d7032b83f0ed4284629c43db66262449a866f33fd329e611239f62e1f`。
来源及许可证保存在板端 `/usr/local/share/doc/hisielec-wifi/`；
本地文件在 `build/hisielec/wifi-probe/firmware/`。当前网络仍使用 eth0。

## 播放、输入与启动证据

- H.264 从本地 TF 读取，原生 codec 为 1920×820，ALSA RUNNING；自然结束后可切换 Main10。重启后再次打开 H.264，WIN 成功入队 258 帧，停止清理状态 0。
- Main10 为 1920×1036 / 10-bit：连续 5 秒 WIN 入队增加 120，用户确认“画面流畅，声音基本同步”。控制回归 sent=2918、received=2895、presented=2887，关闭状态 0。
- 暂停 3 秒播放时间保持不变；恢复与 seek 后 WIN 为 Run 且队列继续增加。初始版本 seek 曾有释放/音频告警，后续修正结果见下节。
- 6 个 USB 输入节点可见，Kodi libinput 已识别 Telink BLE Remote 和 AI Smart control。
  通过 evdev 写入下/上键，主页 Movies → TV shows → Movies；此项不替代遥控器实体按键验收。
- 三轮 systemctl 启停成功、音量 60 和指定 HISI-AIAO 声卡持久化。修复服务未声明 User 导致缺少 HOME 的退出问题，以及正常 TERM 停止被误记为失败的问题。
- 指定 `ALSA:sysdefault:CARD=HISIAIAO`，避免每次打开声卡先尝试不存在的 `Default`。
- 安装 systemd-timesyncd，NTP 同步成功且时间戳落盘；再次重启后日期正确、Kodi 自动进入 Home，系统失败服务数为 0。
- 完整验证日志：`board-regression.log`、`input-smoke.log`、`service-cycles.log`、`autostart-after-reboot.log`；GUI 截图为 `artifacts/bookworm-home.png`。

## 统一部署与文本字幕

源码及已构建输出齐备后，用 `python3 scripts/package-bookworm-bundle.py` 重新生成基础包。
它先整理用户态和执行 ABI 审计，再生成应用、配套内核/模块和完整包，使用临时文件替换，
避免打包中断损坏上次可用包。每个包附 SHA256 清单。

在 Debian 12 板端解压完整包后运行：

```sh
bash HisiELEC/scripts/deploy-bookworm.sh --check
bash HisiELEC/scripts/deploy-bookworm.sh --install-deps --enable
```

统一入口校验文件、Debian 依赖、内核版本及 eMMC kernel 分区内容；匹配后停止 Kodi、
安装应用、保留 `/var/lib/hisielec`、恢复服务并等待 RPC 就绪。
内核版本不匹配时仅预装候选模块，退出码 3；不会自动写入启动分区或重启。
首次系统的时钟应先由 NTP 校正，再使用 APT。

基础 SRT 已做图形平面截图验证：外置 `qt-subtitle-test.srt` 的中文正常显示；
暂停 3 秒媒体时间保持 47.641 秒，字幕区域像素不变；跳转后媒体时间约 59 秒，
显示对应 55–60 秒的第 12 段。证据：`logs/20261103/subtitles.log`、
`artifacts/kodi-subtitles.png` 和 `artifacts/subtitle-seek.png`。
这些截图不包含独立视频平面，不能单独作为电视端视频与字幕合成观感验收。

统一部署已在当前设备实际执行通过：整包校验、应用替换、RPC 恢复成功，
音量 60、HISI-AIAO 声卡及用户配置保持。日志：`unified-deploy.log`。
Estuary 的主要文本字体改用 Debian 文泉驿微米黑，解决中文文件名方框；
保留时钟和等宽字体。界面验证截图：`artifacts/media-cjk.png`。

同步 WIN 复位试验未通过：禁用窗口后复位会造成送显停止，且仍有旧帧归还告警。
该失败实现已回退；
`seek-synchronous-reset.log` 只记录失败试验，不能作为通过证据。

SDK 的 6.12 工具已整理到 `scripts/kernel612/{build,tests,runtime}/`，
HisiELEC 的 FIP 对齐调用已更新到 `scripts/kernel612/build/align-fip.py`。

## 跳转通道生命周期修正（2026-11-03）

原先直接 ResetChan 会使显示窗口的延后释放跨过解码器复位边界。
当前用户态在跳转时先归还未送显帧，关闭/解绑/销毁窗口，再停止并销毁旧 VDEC/VPSS 通道，
然后重新创建通道。旧导出帧的元数据保留到 Kodi 归还，但不能再送入新一代通道。
未修改内核或启动分区。

Kodi 后端补齐跳转前置帧的 DROP 处理，记录时间边界并立即归还前置帧。
输入包数与输出帧数的差值只用于调度估算，等待输出超过 20 ms 后允许补充输入，避免永久断粮。
VPSS 同一源帧编号、不同插值 PTS 的重复输出只计一次，保持 Kodi 片源帧率调度。
此实现尚未验收独立的双倍场率去隔行模式。

- Main10：15、75、30、120、5、150 秒六次前后跳转全部恢复帧推进，ALSA 保持 RUNNING。
  日志 `seek-final-main10.log`。
- H.264：2、10、4、12、1、8 秒六次跳转通过；日志 `seek-unique-frame-h264.log`。
- 两组测试均未新增 VDEC 旧帧释放、BUG/Oops/Call trace 告警。此结论不等于所有日志无 warning；
  跳转期间仍可能记录 Kodi `OutputPicture - timeout waiting for buffer`。
- H.264 关键帧较疏，部分跳转需要等待后续可解码帧；尚未实现任意时刻逐帧精确定位。
- `seek-port-reset.log`、`seek-bounded-poll.log`、`seek-session-reset-h264.log`、
  `seek-port-rate-h264.log` 为失败试验，不能作为通过证据。

连续播放/暂停恢复/seek60/停止复测通过，日志 `controls-final-main10.log`。
H.264 短片自然播放结束耗时 21.8 秒，观察到 487 帧原生送显和 ALSA RUNNING，
随后播放器回到空闲；日志 `eos-final-h264.log`。此项验证尾帧排空，不替代整片长稳验收。

最终三轮服务启停通过：每轮恢复 1920×1080 双缓冲，音量 52 与 HISI-AIAO 声卡设置保持，
停止状态为成功；日志 `service-final-1080.log`。测试脚本读取当前音量作为基准，
不强制更改用户音量。密集开发重启会消耗 systemd 启动限额，测试开始前清空该服务计数，
生产服务的失败限速配置保持不变。

## 菜单分辨率、网络与 ASS 验证

Kodi：Settings → System → Display → Resolution，提供 1280×720 和 1920×1080。
更改后显示明确的“重启 Kodi、停止当前播放”确认，15 秒未确认不更改、不重启。
海思 Mali 在进程内缓存 framebuffer 参数；跟踪确认 `egl_platform_backend_swap` 在
PAN 失败后写回旧参数，重建 EGL surface 不能稳定热切换，因此当前不使用该方案。

确认后 Kodi 以退出码 65 结束，启动器恢复控制台并启动新会话；服务主进程和内核不重启。
新会话在 EGL 初始化前读取已保存的界面尺寸。意外退出仍交给 systemd 原有失败限速处理，
不会在启动器内无条件重试。菜单输入的无效分辨率编号会被拒绝。
`gui-menu-final.log` 验证四次往返、实际 framebuffer 尺寸、应用 PID 更换、服务 PID 不变；
`service-gui-wrapper.log` 验证三轮正常服务启停、1080p 和音量 52 保持。

视频坐标与界面尺寸分开：通过 DISP API 查询虚拟屏幕尺寸，把 Kodi 目标矩形换算到
海思 WIN 坐标。当前虚拟屏幕 1280×720、物理 HDMI 1920×1080；
1920×820 测试片在 1080p GUI 下的 WIN 输出为 `(0,86,1280,547)`，保持完整宽度与黑边比例。
日志 `http-native-geometry.log`。

基础 HTTP 验证通过：主机单文件只读服务支持字节范围请求，通过 SSH loopback 转发到板端；
Kodi 使用 curl/FFmpeg 读取 MKV，H.264 原生硬解、ALSA RUNNING，21.8 秒自然结束，
观察到 469 帧送显。日志 `http-native-eos.log`、`http-range-server.log`。
该项不代表 SMB/NFS、公网、HTTPS 或网络吞吐压力测试。测试服务器与转发已关闭。
最初 Python SimpleHTTPServer 不支持 Range 导致 MKV 读尾失败，此失败不计为通过。

ASS：`tests/media/ass-smoke.ass` 覆盖中文、颜色、描边、定位、分层和移动事件。
libass 0.17.1 加载四个事件，fontconfig 选择文泉驿微米黑；4.238 秒暂停截图确认白色底部
中文字和黄色定位文字显示。日志 `ass-overlay.log`，截图 `artifacts/ass-overlay.png`。
截图不包含独立视频平面，不能替代电视端合成观感确认。

移动 ASS 验证：9.274 秒与 11.651 秒暂停截图中，文字边界左侧由 316 移到 616，
符合移动事件；截图 `artifacts/ass-motion-{1,2}.png`，日志 `ass-motion.log`。

PGS 基础位图验证通过：`make-pgs-smoke.py` 生成原创 SUP 图案，复用已固定 FFmpeg 源码
构建的主机工具把它封装进测试 MKV。默认 PGS 轨在 4.297 秒显示白字与黄色边框，
9.618 秒已清除，且轨道仍启用；底部图形平面亮像素由 5904 降至 0。
截图 `artifacts/pgs-default-{1,2}.png`，日志 `pgs-default-overlay.log`。
测试片重封装存在源 H.264 DTS 补正告警，仅作为字幕图像样本，不作为音画质量验收素材。
最初测试在 1 秒重新选择同一轨道，重建字幕解码器后错过已发送的事件，截图为空；
该失败见 `pgs-overlay.log`，不记为通过。PGS 切轨/跳转、真实蓝光复杂组合仍待验证。

最终 Main10 用户态回归通过：连续播放、暂停恢复、seek60 后继续推进及停止，
日志 `gui-main10-regression.log`。界面切换选择需要重启应用，当前播放会停止。

### Wi-Fi 实机连接结果

`6.12.0-hisielec-wifi` 正常启动；xHCI 第三路 USB2 枚举到 RTL8188FU，
`rtl8xxxu` 加载固件 revision 4.0，产生 `wlx38839a920642`。
四次扫描均成功，后三轮包含接口 down/up；扫描数量分别为 5、8、10、10。
用户指定 ZTE-1003 后完成 WPA2-PSK/CCMP 认证，DHCP 获取 `192.168.5.16/24`，
网关及 DNS 为 `192.168.5.1`。凭据只保存在板端 root 可读配置，未写入项目或日志。

绑定 Wi-Fi 设备的网关 ping 10/10 成功，平均约 5.37ms；
绑定设备及无线源地址的 DNS 查询成功，证书验证的 HTTPS 请求返回 200。
两轮主动断开/重连成功，每轮随后网关 ping 3/3 成功。
有线 `192.168.5.28` 和优先默认路由保持，Wi-Fi 路由 metric 为 600；
测试 DHCP hook 保留原 DNS 配置，避免覆盖有线设置。

新内核下 H264/Main10 短播放、ALSA 和 24/50Hz 自动切换及停止恢复 60Hz 通过。
新内核未重做 93 分钟整片；此前整片通过结果属于 `6.12.0-hisielec`。
无线吞吐长稳、重启自动连接及物理冷启动尚未验收。
板端日志为 `/var/log/hisielec/wifi-20261103/`，主机归档为
`logs/20261103/wifi/`。

本次写入前的完整 p6 备份：
`build/hisielec/wifi-probe/kernel-before-wifi.bin`，SHA256
`00a4d61316140b245a4142b2ef90d014174db70a99d30aa15feb38fc947c0375`。
板端备份及原 GPU 模块位于 `/root/hisielec-deploy/wifi-kernel-20261103/`。
回退须恢复该启动分区及其中的 `gpu-before`，原内核模块目录仍保留。

Wi-Fi 与短视频共存测试中，网关 ping 20/20 成功，平均约 4.01ms。
当前监管域为 world00；开机较早的 regulatory.db 请求发生在 rootfs 可用前，
后续需将监管数据库纳入启动环境或配置合适的加载时序。

### SDK / Debian 默认构建接入

SDK 的 `make -f Makefile.6.12` 默认构建同一 GPU/Wi-Fi 驱动实现，
版本采用 `6.12.0-histb`，输出位于 SDK 的
`out/hi3798mv200_6.12/platform/bookworm/kernel-candidate/`。
Debian 工程默认取完整平台包，安装媒体、GPU、xHCI 等模块及固定固件，
基础配置包含 iw/wpasupplicant/无线监管数据库和 Realtek 固件包。
HisiELEC 的内核构建、GPU 构建和打包脚本委托给 SDK 的共同实现，
保留 HisiELEC 自己的版本与输出前缀，不再复制两份实现。

主机测试通过 Debian 配置/密码的 7 项测试、签名验证的软件包解析、
默认平台模块目录的 depmod 和 GPU/xHCI modprobe 依赖解析。
旧基础镜像缺少 iw 时明确拒绝发布；当前没有免密 sudo，未生成新的完整基础镜像。
重复打包发现 fip_create 原地更新旧 FIP 的问题，共同打包器改为临时目录
生成、全部校验后发布，失败保留原成品。

## 新内核短视频回归（2026-11-03）

在 `6.12.0-hisielec-wifi`（xHCI/Wi-Fi 候选内核，非 SDK 默认 `6.12.0-histb`）上执行；
Kodi 为 `8fb2efca…`、原生库为 `f856c36f…`，GUI 为 1920×1080 双缓冲（fb0 虚拟 1920×2160），
`videoplayer.adjustrefreshrate=2`，播放器空闲且服务 `NRestarts=0`。

- H.264 `qt-audio-test-20s.mkv` 自然片尾 22.7 秒，原生送显 486 帧，ALSA RUNNING。
- H.264 六次前后跳转 2/10/4/12/1/8 秒全部恢复推进，无新增 VDEC 释放/BUG/Oops。
- HEVC Main10 `Tiger.on.the.Beat…mkv`：连续播放、暂停 3 秒、seek 60 秒和停止通过；
  另六次跳转 15/75/30/120/5/150 秒全部通过，音频保持 RUNNING。
- 自动刷新率四轮：Main10 → 1080p24（PixelClk 74250），H.264 → 1080p50（148500），
  停止均恢复 1080p60。
- 三轮“切换 + H.264 自然片尾”重复通过；结束后内核新增日志 30 行，
  未发现 BUG/Oops/Call trace/OOM/VDEC 释放错误；服务未重启，显示恢复 1080p60。
- 证据：`logs/20261103/kernel-video-regression/`。

2026-11-03 18:52 启动该内核的 Tiger 整片实时监测
（`hisielec-film-soak-wifi.service`，输出 `/var/log/hisielec/film-soak/20261103-wifi/`）。
19:29 播放至约 39% 时用户现场确认画面正常；19:44 按用户要求停止，
实际播放约 3115 秒（55%，未自然片尾）。用户明确要求将本项标记为通过，
依据是同一视频此前已完整跑完及本次现场观察；因此 `6.12.0-hisielec-wifi`
本轮没有独立完成整片自然片尾，这一限制保留，不能据此宣称该内核已独立通过整片。
停止后显示恢复 1080p60，播放器空闲，Kodi 服务未重启，监测期间未新增内核错误。

## Wi-Fi 持久化与 30 分钟负载（2026-11-03）

### 持久化改造

板端原有手工 `wpa_supplicant -B -i <iface>` + `dhclient` 已固化为 systemd 服务：

- `hisielec-wifi.service`（`Type=simple`，`Restart=always`，`RestartSec=5`）：
  等待 `wlx38839a920642` 出现 → 启动 supplicant（日志 `/var/log/hisielec/wifi.log`）→
  等待 `wpa_state=COMPLETED` → `dhclient -4 -1 -sf wifi-dhcp-hook.sh` 获取地址；
  启动前清理遗留的 dhclient PID，避免重复租约。
- `hisielec-wifi-watchdog.timer`（每 15 秒，`OnBootSec=45s`）：
  `wpa_cli disconnect` 后 supplicant 会停在 `DISCONNECTED` 且不会自行重连，这是
  `Restart=always` 覆盖不到的场景。看门狗连续 2 次（约 30 秒）检测到非 `COMPLETED`
  即执行 `wpa_cli reconnect`；再等 5 秒仍未恢复则 `systemctl restart hisielec-wifi.service`。
- WPA 配置仍为 `/etc/wpa_supplicant/hisielec-wifi-test.conf`（`chmod 600`），
  安装脚本只引用路径、不复制内容，仓库中不含热点 PSK。
- 可复现脚本：`scripts/install-wifi-persistence.sh`（可选参数为接口、WPA 配置、DHCP hook，
  已通过 `bash -n`）；负载脚本：`scripts/board-wifi-load.sh`。

### 开机与恢复验证

时间戳取自板端 `/var/log/syslog` 与 `journalctl -u hisielec-wifi.service`：

| 场景     | 关键时间线                                                                                                     | 结果                                                  |
| -------- | -------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------- |
| 真实重启 | 19:54:25 进入新 boot；19:54:28 服务启动；19:54:31 完成关联；19:54:32 DHCPACK `192.168.5.16`                    | 开机约 7 秒（服务启动后 4 秒）自动联网；Kodi 同时自启 |
| 主动断线 | 19:56:34.7 `wpa_cli disconnect`；19:56:43/59 看门狗连续两次 `DISCONNECTED`；19:57:00.7 重新关联；19:57:04 结束 | 约 26 秒自动恢复，无需人工干预                        |
| 进程崩溃 | 19:57:17 `kill -9` supplicant（`status=9/KILL`）；19:57:22 systemd 重启；19:57:23.5 关联；19:57:24 DHCPACK     | 约 7 秒重新关联并重新绑定地址，`NRestarts` 递增       |

两个 unit 当前均为 `enabled` + `active`；`hisielec-wifi.service` 运行稳定后
`NRestarts=1`（即上述崩溃测试触发的一次重启，之后未再重启）。

### 30 分钟持续传输 + 硬解并发

执行命令：

```sh
/root/hisielec-deploy/board-wifi-load.sh 1800 \
  /var/log/hisielec/wifi-20261103/load-20261103-200917 \
  "/mnt/media/5e0d38b8-3882-4723-b6e2-81a5d48ac16c/Tiger.on.the.Beat.1988.BluRay.1080p.x265.10bit.2Audio.-SSDSSE.mkv" \
  wlx38839a920642 \
  https://mirrors.tuna.tsinghua.edu.cn/ubuntu-releases/22.04/ubuntu-22.04.5-live-server-amd64.iso \
  101.6.15.130
```

期间每 30 秒采样资源与网卡计数；`ping -I wlx38839a920642` 同时探测网关
`192.168.5.1` 与公网 `223.5.5.5`；板端用 `wget --bind-address=192.168.5.16`
持续下载（为下载目的 IP 加 `/32` 无线路由，确保流量不落到 `eth0`），
并用 `board-film-soak.py` 同步播放 Tiger（HEVC Main10 1080p）。

实测 1808 秒（30.1 分钟）：

- 吞吐：无线 `rx_bytes` 增量 8,667,201,922 B ≈ **8.07 GiB**，平均 **4.80 MB/s
  （4.57 MiB/s，38.4 Mbit/s）**；`tx_bytes` 增量 270,205,733 B。
- 链路：启动时 `-35 dBm` / tx 43.3 Mbit/s，结束时 `-44 dBm` / tx 39.0 Mbit/s，
  SSID `ZTE-1003`，2.4 GHz（2452 MHz）。
- 丢包：网关 1802 发 1801 收（**0.055%**，avg 84.8 ms，max 346.7 ms）；
  公网 1802 发 1800 收（**0.111%**，avg 102.4 ms，max 363.2 ms）。
  高 RTT/抖动与下载占满链路一致，属于缓冲区膨胀现象，不影响连通性。
- 无线计数：`rx_errors`、`tx_errors`、`rx_dropped`、`tx_dropped`、`rx_crc_errors`
  全程为 0。
- 资源：`MemAvailable` 672,932–793,672 kB；Kodi `VmRSS` 105,424–107,344 kB
  （起始 106,692，结束 105,424），**无持续增长**；`load1` 8.65–10.03；
  板端无温度传感器，`temp_millic` 恒为 0。
- 播放：Tiger 推进至 1784.6 秒 / 5581.4 秒（32%），按测试时长停止，**非自然片尾**；
  59 个运行期采样全部为 `hdmi=1080p24`、`audio_running=true`；停止后恢复 `1080p60`，
  Kodi 服务未重启。
- 内核：`dmesg` 新增 2 行，均为 VDEC 打开时的
  `Not found module ID: 0x0000000a` / `Get demux function err`（发生在播放启动瞬间，
  前两次中止的尝试也各出现一次），随后播放正常；**无 BUG/Oops/Call trace/OOM/VDEC
  释放错误**。
- CMA：`CmaFree` 由 170,884 kB → 59,848 kB → 约 875 秒起多次为 **0 kB**，
  之后长期处于低位；停止播放与下载后回升至 **96,296 kB（约 94 MiB）** 并稳定。
  本轮未造成播放失败，但持续硬解时 CMA 余量极低，是 4K/HDR 专项的主要风险点。

### 说明与限制

- 同目录的 `result.json`（17:06）是接入阶段的 `basic-connectivity-pass`，
  其中 “throughput soak not run / boot auto-connect not configured” 已被本节结论取代；
  持久化与负载结论以本节及 `load-20261103-200917/` 为准。
- 前两次负载尝试（`load-20261103-200009` 226 秒、`load-20261103-200359` 310 秒）
  因监控进程提前退出而中止（播放结果 `cancelled`），不作为有效样本。
- Debian 自带 `wpa_supplicant.service`（D-Bus 模式，未绑定接口）仍为
  `enabled`/`active`，与本服务并存；本轮未观察到冲突，镜像固化时可评估关闭。
- 本项只证明 1080p Main10 与 2.4 GHz 下的持久化、恢复和并发稳定性，
  不代表 5 GHz、4K/HDR 或物理冷启动已通过。
- 证据路径：`/var/log/hisielec/wifi-20261103/load-20261103-200917/`
  （`samples.csv`、`ping-*.log`、`download.log`、`playback/`、
  `dmesg-before.log` / `dmesg-after.log`、`net-start.txt` / `net-end.txt`、`summary.txt`）。

### 电视过扫描与进退片黑屏（用户偏好更新）

用户确认四周裁切，并选择固定 60Hz 以减少进退片的短暂无信号。
检查时 GUI/framebuffer/GP0/HDMI 均为 1920×1080，皮肤缩放为 0，
板端截图内容完整；电视端过扫描为主要怀疑，尚不能由截图证明电视显示范围。
当前设备先将 `lookandfeel.skinzoom` 设置为 -5，用户反馈缩小过多、黑边明显；
随后调整为 -2，用户仍反馈不合适；现恢复为 0 并进入 Kodi 屏幕校准检查，
裁切原因尚未定论，不将皮肤缩放补偿视为已修复；
通用镜像不保存这一电视专属补偿。电视若启用点对点显示，可恢复 Kodi 缩放为 0。

设备和通用原型默认将 `videoplayer.adjustrefreshrate` 设为 0（关闭），
保持 1080p60，避免播放开始/停止时的 60↔24/50Hz HDMI 重新锁定。
保留自动匹配能力，用户可重新启用；固定 60Hz 的 24fps 影片可能出现节奏不均。
刷新率探针改为临时启用匹配并在结束时恢复原偏好，避免覆盖用户选择。

### 1080p GUI 裁切根因与修复

用户电视照片显示校准标题偏右、说明文字及底部方框大幅裁切，
而同一画面的 framebuffer 截图居中完整；用户确认 720p 曾正常。
检查驱动源码后确认 GP 输入画布来自 DISP VirtualScreen，
此前仍为 1280×720，未随 framebuffer 1920×1080 更新。
实际显示因此将左上角 720p 区域放大约 1.5 倍；此前“主要怀疑电视过扫描”的判断已被修正，
皮肤缩放无法修复这一底层映射问题。

实机将 VirtualScreen 更新为 1920×1080 后，用户确认“已经居中，图案完整”。
原生显示上下文现读取实际 framebuffer 的 720p/1080p 尺寸，保存原虚拟尺寸，
启动时同步虚拟画布，退出时恢复；视频窗口初始尺寸也取查询到的虚拟尺寸。
皮肤缩放恢复为 0，保持 1080p60 及自动刷新率关闭。
首次部署后服务启动日志确认 `display canvas 1280x720 -> 1920x1080`，
H264/Main10 固定 60Hz 播放、音频与入队推进通过。
证据：`logs/20261103/canvas-fixed60-probe.log`，照片现场确认与板端截图分别记录。
此修复不要求重新刷内核。

Kodi 网络设置基础版已接入，入口、安装、实测及限制见 [系统设置](SYSTEM-SETTINGS.md)。
同页记录了启动图抓帧与“抓特务”当前回退 4K 软解的诊断证据。

### 256MiB 媒体池恢复及 4K 硬解复测

用户明确要求恢复验证 256MiB 配置。使用 `prepare-cma-variant.py`（该脚本已于
2026-11-14 随零引用清理移除，以下为当时的历史实验记录）对实际运行的
`6.12.0-hisielec-wifi` FIP 只修改 DT 的 MMZ pool size；BL31、Image、GPU/Wi-Fi
节点和模块保持不变。候选 14753556 字节，SHA256
`ab9523decc353b8f590278f1a83cfb270b774e9234b1d6ae64854fe0fe4552da`。
完整 p6 备份在主机 `build/hisielec/uhd256/running-kernel-partition.bin` 和板端
`/root/hisielec-deploy/uhd256-20261103/kernel-before.bin`，SHA256
`139334124aee6c40914d01574c9f16bd4ce20d16b56ef2bb63146247d20e6583`。
候选已写入、回读一致并重启，池为 256MiB，CMA 总计 272MiB，Wi-Fi 自动连接及 Kodi 启动正常。

“抓特务”3840×1616 Main10 HDR 已恢复 `HiSTB VDEC`，有真实原生 WIN 和 ALSA 运行，
用户首次观察确认“画面流畅，声音基本同步”。约 341 秒连续性检查完成，
最后队列 7845、清理状态 0，没有新增内核释放/崩溃错误。
这轮探针只验收硬解、推进、音频运行与内核错误，不代表整片同步或 HDR 色彩通过。
后段发现视频 PTS 落后主时钟数秒，原连续性结果不能用作长期音画同步验收。

原片前 220 秒的包时间戳检查有 5031 个视频包，间隔并非均匀的 1/24 秒。
UHD 路径此前使用固定 USER 帧率恢复；现改为 PTS 恢复，1080p 路径保持原策略。
针对原片约 120 ～ 220 秒重新跳转播放，19 次采样的驱动视频 PTS 与播放时钟差绝对值
最大 0.277 秒，没有重现数秒偏离。该指标包含采样时差和 WIN 队列，不是物理口型偏差。
修正后这一轮用户未注意到，现场确认仍保留待测，不能挪用修正前的反馈。

日志：`logs/20261103/uhd256/board/`、`uhd256-pts-check/`、
`source-packets.log`。当前板端启动镜像为 256MiB 变体；SDK 默认基础包仍为 192MiB，
尚未将这轮变体作为通用默认镜像发布。4K 整片、复杂 seek、HDR 输出颜色继续专项验收。

### 2026-11-04：HisiELEC 设置与温度

入口改名为 HisiELEC，复用 LibreELEC 图标和窗口资源。Wi-Fi 新增按热点保存的 DHCP/静态 IPv4、掩码、网关和 DNS，板端静态/重连/DHCP 及恢复测试通过，保持有线优先。Kodi cputempcommand 通过格式转换调用既有 hisilicon-temperature，实测读到 69°C。详情及范围见 [系统设置](SYSTEM-SETTINGS.md)。

### 2026-11-04：内核版本日期后缀与重编上板

内核发布名改为 `6.12.0-YYYYMMDD`：SDK `release-date.sh` 生成
`HISTB_PLATFORM_RELEASE`，`stage-bookworm-kernel.sh` 按该格式动态校验。
本次以 Wi-Fi 变体（xHCI + `hi3798mv200-media-wifi.dtb`）重编并写入，
运行版本为 `6.12.0-20261104`。

写入前完整备份 p6：板端 `kernel-20261104/kernel-before.bin`，33554432 字节，
SHA256 `3f2476b321a98320185eea047202a674f3c812fad2315d05a2d5325abcd4a933`。
候选 FIP 以 192 MiB 媒体池构建，上板前用 `prepare-cma-variant.py`（已移除）调整为 256 MiB，
14753556 字节，SHA256 `455c752896ca2543cc7c09249ef7556fa4c96ee4010e4307f7e647f1994a337e`，
写入后精确回读一致。

内核版本变更时同步更新 `/opt/hisielec/modules/`：`kernel-release.txt` 与三个 GPU 模块
（`mali.ko`、`clk-hi3798mv200-gpu.ko`、`hi3798mv200-gpu-regulator.ko`）必须与运行内核同版本，
否则 `prepare-platform.sh` 以 “Kernel release differs from the tested prototype” 退出。
新版本媒体/GPU 模块同时安装到 `/usr/lib/modules/6.12.0-20261104/` 并执行 `depmod`。

冷启动验证：`uname -r` 为 `6.12.0-20261104`；MMZ 池 256 MiB（CMA 总计 272 MiB）；
eth0 与 `wlx38839a920642` 均正常；Mali 已加载且 `/dev/mali` 存在；
Kodi 服务 `active`、`NRestarts=0`，日志为
`GUI format 1920x1080, Display HDMI: 1920x1080 @ 60.00Hz`；
dmesg 无 BUG/Oops/Call trace/vermagic 错误。

### 2026-11-04：1080p 启动图恢复

本轮更新同 ABI hi_fb.ko，默认显存可容纳 1080p 双缓冲；配合提前准备画布、保持图层和 CPU 启动图，系统重启后自动进入主页，原有 Kodi logo 可见。
启动采样仍捕捉到 GPU 接管时的一次黑帧，不能宣称电视端完全无黑屏；断电冷启动未验收。
需要同时更新启动工具、服务、Kodi 程序与显示模块，单独拷贝启动脚本不完整。见 [启动画面交接](STARTUP-DISPLAY.md)。

后续已补齐独立 G1 启动图层：覆盖 Mali 初始化，在 Kodi 第一帧完成并经过两个显示同步边界后撤下。
新版两次系统重启的 76 张有效抓图均未见黑帧；4 次切层/首页换页采样无效，已记录；电视端与断电冷启动未现场验收。
同 ABI 显示模块新增 G1 首开隐藏与 proc 归属修复，视频/音频自然结束回归通过。详情见 STARTUP-DISPLAY.md。

### 2026-11-04：启动 HDMI 断链修复完成

进一步发现 logo 后“无信号”来自 HDMI 模式查询句柄关闭时误停止内核持有的输出，修复前 PHY 关闭约 7.076 秒。已更新同 ABI `hi_hdmi.ko`，系统/Kodi 重启 20 秒监测各 487 次均保持 1080p60 和 PHY 开启，连续 5 次 EDID 查询与 H.264 音频回归通过。现场用户已确认启动正常。此前图层抓图没有覆盖这一链路问题；断电冷启动尚无独立记录。原因、部署及证据见 [启动画面交接](STARTUP-DISPLAY.md)。

### 2026-11-04：日志控制台统一 1080p

将 6.12 物理媒体路径的 PDM HD 默认画布从 1280×720 改为 1920×1080，同步 VOU 与 HIFB 早期默认值。匹配 ABI 的 hi_pdm.ko 已更新并重启；fbcon 首次注册即 240×67 字符，显示服务执行前已确认 fb0 与 DISP 均为 1920×1080。20 秒 482 次采样尺寸、1080p60 时序和 PHY 状态均未变化；Kodi 正常进入主页。依赖已部署的 HIFB 双缓冲显存修复，未修改 bootloader 或刷写 kernel 分区，详情见 [启动画面交接](STARTUP-DISPLAY.md)。

### 2026-11-04：SMB / NFS 客户端接入与基础回归

启用 Kodi 内置 SMB、NFS，构建采用 Debian 12 签名仓库的 ARM64 开发包，安装依赖 libsmbclient/libnfs13 及 Debian 配套 C++ 运行库；安装包移除旧 SDK 的 C++ 运行库副本。SMB2.1 认证、SMB3.11 访问、NFSv3 中文目录/文件与原生视频音频通过，暂停恢复、seek 和自然 EOF 通过；服务关闭/恢复后的目录访问回归通过。同一进程恢复无需重启。临时服务器、源、凭据和测试用户已清理，本地播放回归通过。真实 NAS 发现、NFSv4、域认证、加密、播放中断网和长期吞吐仍待专项验证。细节见 [网络共享](NETWORK-SHARES.md)。

### 2026-11-04：Kodi 官方插件源证书修复

`depends` 构建的 OpenSSL 把默认 CA 路径编成了构建机路径
`/home/wesl/histb/build/hisielec/depends/aarch64-linux-gnu-release/ssl/cert.pem`，
该路径在板端不存在；Kodi 又未配置 `catrustfile`，不会回退到自带的
`share/kodi/system/certs/cacert.pem`。于是仓库索引 HTTPS 校验报 `(60)`，
`CAddonDatabase` 把 `repository.xbmc.org` 的插件关联清空，界面“从库安装”没有条目。
系统 `wget` 正常是因为它使用 Debian 系统证书，与 Kodi 内置 curl 无关。

默认及既有 `advancedsettings.xml` 现均写入
`network/catrustfile = special://xbmc/system/certs/cacert.pem`；
原 `configure-temperature.py` 改名为 `configure-kodi-defaults.py`，启动前幂等补齐
温度命令与该证书配置，不覆盖用户已有项。证书文件由 Kodi 的
`cmake/installdata/common/certificates.txt` 随 `system/certs/*` 安装，不依赖构建机。

板端已热修复并重启验证：日志 `SSL_CERT_FILE` 指向
`/opt/hisielec/share/kodi/system/certs/cacert.pem`；`repository.xbmc.org` 3.4.0
刷新成功（耗时 8 秒），831 个插件条目写入 `addonlinkrepo`；RPC 可列出
167 个视频插件，自带元数据插件已从 mirrors.kodi.tv 下载并升级到新版本。
本轮强制刷新期间 Kodi 曾以 134 退出一次，systemd 自动重启后完成安装；
历史日志另有 139/143 退出记录，属既有偶发问题，本次未复现。

### 2026-11-05：退出 Kodi 后电视真正“无信号”

此前退出 Kodi 只做 AVMUTE + 隐藏图层，电视仍保持链路并停留在最后一帧日志。
现改为真正的机顶盒待机：`hisielec-standby.sh` 先 `screen off`，再
`hisielec-hdmi signal off`。`signal off` 的顺序不能颠倒——

1. `echo thread 0 > /proc/msp/hdmi0` 停掉驱动 HPD/RSEN 事件线程；
2. 再发 `CMD_HDMI_STOP` 关闭 TMDS PHY。

如果先 STOP，拔链产生的 HPD 脉冲会被事件线程接住并重新执行 `DRV_HDMI_Start`，
画面约 1 秒后自己回来，这也是之前“看起来关了又亮”的原因。线程 park 之后
`PhyOutputEnable` 保持 `NO`，电视持续显示“无信号”。唤醒由常驻
`hisielec-powerd` 监听遥控器电源键完成，systemd 启动 `hisielec.service` 时
`ExecStartPre` 依次执行 `signal on`（先 `thread 1`，再在 `RunStatus` 非 `START`
时补 `CMD_HDMI_START`）、`screen on`、`mute off`。

板端实测：`systemctl stop hisielec` 后 2/30/60 秒采样均为
`ThreadRun NO`、`RunStatus OPEN STOP`、`PhyOutputEnable NO`，无回弹；
`systemctl start hisielec` 后 3 秒内恢复 `ThreadRun YES`、`OPEN START`、
`PhyOutputEnable YES`，Kodi 正常起播，待机标记被清除。崩溃退出（非 0 状态）
仍保留画面交给 `Restart=on-failure`。

### 2026-11-05：food.mp4 软件视频偏色修复

TF 的 2304×1440 H.264 food.mp4 走 ff-h264 软件解码，原有红色色块来自 GLES 绘制同步问题。HiSTB 专用补丁在软件视频 draw 后等待 GPU 完成；正式版本已上板，诊断注入已移除。暂停截图与参考图颜色接近，整段 124.96 秒自然结束、ALSA 正常运行；用户确认“颜色正常，播放也正常”。这不是新增 1440p H.264 硬解支持。证据、范围与限制见 [软件视频颜色修复](SOFTWARE-VIDEO.md)。
