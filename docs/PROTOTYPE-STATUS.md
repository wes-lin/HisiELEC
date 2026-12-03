# Kodi 原型实机记录（2026-10-30）

> 当前基线变更（2026-11-03）：测试板已重装 Debian 12，后续状态见 [Debian 12 接入记录](DEBIAN12.md)。下文 Debian 9 的通过项目不自动视为 Debian 12 通过。

这是一套独立安装的用户态原型，不是可刷写的 HisiELEC 系统镜像。

## 已取得的证据

- Kodi 21.3 Omega 从固定源码编译，包含自建 FFmpeg6.0.1 及 HiSTB 窗口、codec、renderer。
- 使用 Arm GCC8.3 和 SDK glibc2.22 编译视图，完整包 78 个 ELF 的 GLIBC 版本需求均不高于 2.22。
- 实际测试环境为原有 Debian9/glibc2.24 + Linux6.12 + 厂商显示、音视频与 Mali 驱动。纯 SDK rootfs 未验证。
- Kodi 成功创建 1280×720 EGL 窗口；日志的 GL_RENDERER 为 Mali-450 MP。
- 抓取 framebuffer 得到完整 Estuary 首页，文字、图标、背景正常。
- JSON-RPC loopback 服务可查询首页、音量、播放器状态并打开 TF 文件。
- H.264 文件`qt-audio-test-20s.mkv`持续经海思 VDEC/VPSS/WIN 处理。两次 WIN 采样的成功入队数由 226 增至 502，显示 PTS 由约 6.64 秒增至 13.78 秒；随后自然结束，活动播放器列表为空。
- 视频解码日志持续超过 840 个 VPSS 输出帧。VPSS 当前会输出隔行处理后的双倍帧率，这不是源文件帧数。
- AAC 被 Kodi 解码，ALSA PCM 状态为 RUNNING，48kHz、双声道、S16，音量 25%。这证明音频提交链路运行，不替代本次 HDMI 实际听感验收。
- 原有 native C 诊断器在相同 shim 上完成 5 秒 H.264：127 个压缩包、254 个 VPSS 输出，排空和清理返回 0。

## 未通过与待验收

- 在同一个 Kodi 会话中从 H.264 切换到 HEVC Main10 原片后，板端 SSH 连接断开，新连接在认证前关闭。尚未取回故障时的内核与 Kodi 日志，不能断言具体原因；Main10 不能标记为 Kodi 通过。
- Main10 的 native 诊断和旧播放器已通过，不代表新 Kodi 线程、缓冲和组合场景已通过。
- 暂停、seek、字幕、长时间与重复切换测试尚未完成。本轮自动化在 Main10 后因板端失联中止。
- framebuffer 截图只包含 GUI 平面，视频由独立 WIN 平面输出，不能用该截图判断视频黑屏。
- HDMI 现场画面、音频及口型同步尚待本轮实机观感确认。
- 尚无输入设备节点，因此未验收红外遥控器；可用`kodi-control`控制原型。
- 固定既有 HDMI 模式，尚未实现刷新率切换、4K/HDR、音频直通、网络媒体和开机自启动。

## 本轮修复

1. 给 HiSTB 平台补齐 Kodi GLES 视频、字幕渲染对象。
2. 厂商 Mali 没有 SONAME，EGL 改为按库名链接，消除 DT_NEEDED 中的构建机绝对路径。
3. 目标包补齐 libatomic，保留 Mali/EGL/GLES 符号链接，避免同库多个副本被重复加载。
4. HiSTB 注册定义改到 PlatformLinux 编译单元，避免被上游 ArchSetup 覆盖。
5. Kodi 会保留当前和上一帧；将允许引用数由 2 改为 4，解决渲染队列耗尽后只显示首帧的问题。
6. 预置 settings 添加 resolutions 节点，避免 Kodi 丢弃初次配置；数据、日志、库、模块均保留在独立目录。

## 产物

本机：`~/histb/build/hisielec/`

- `artifacts/kodi-home.png`：实机 GUI 截图。
- `logs/kodi-board-smoke.log`：H.264 成功进展及 Main10 中止记录，不能整体判为 PASS。
- `logs/dedup-smoke.log`：native H.264 排空/清理记录。
- `audit/package-sdk222-abi.json`：完整包 ABI 审计。
- `package/root/histb612-audio-test/hisielec-prototype/`：完整目标目录。

板端：`/root/histb612-audio-test/hisielec-prototype/`，每轮运行日志位于`trial.*`。原型尚未设置开机自启动；重启后先恢复已验证的显示驱动环境，再运行`start-kodi.sh`。

## 2026-11-01 复测（持续更新）

板子已重启，恢复相同 6.12 内核、192MiB MMZ 池、已验证显示和手工加载的音视频/GPU 模块。TF 仍以 ro,noload 挂载。本轮未修改 Kodi 程序或驱动。

- 在新 Kodi 会话中直接打开 Tiger Main10 原片，确认 VDEC/WIN 为 1920×1036、10-bit，AC3 5.1 由 Kodi 解码为 48kHz 双声道 PCM。
- 暂停时 Kodi 时间保持 23.794 秒；恢复后曾观测 Kodi 时间到 34.755 秒，而 WIN 仍停在 PTS 约 21.042 秒。停止返回成功，会话清理状态 0，SSH 未中断。
- 再次打开后执行 seek，视频时间和 WIN 帧继续推进；用户先反馈“有画面但是卡住了”，随后反馈“继续播放了”。这只能说明存在卡顿后恢复，不能判为流畅或同步通过。
- 第三轮使用独立 Kodi 会话，不插入暂停/seek，10 秒间隔采样中，播放时间约 11.97→84 秒，WIN 时间戳和成功入队持续增长，ALSA 为 RUNNING。现场用户反馈“没有声音”，因此音频物理输出未通过。
- HDMI 音频状态显示 I2S/L-PCM、48kHz、2 声道、16bit，AudioEnable=YES、AudioMute=NO；sound0 为 HDMI0 start、mute off、0dB。Kodi 音量 25%，已临时调为 60%进一步确认；尚不能断言音量就是原因。

本轮原始日志：`~/histb/build/hisielec/logs/20261101/`。内核 dmesg 和 Kodi 日志实时经 SSH 回传，避免故障后仅依赖板端未落盘文件。本轮尚未复现上次失联；失联原因仍未解决。

复测收尾：现场用户确认调到 60%后“有声音但是感觉画面卡顿”。连续播放轮由 180 秒外部超时结束，硬解会话清理状态 0，SSH 仍可用。最终统计：sent=4226、received=4021、presented=2686；最后解码日志推进到约 165 秒。接收帧约为 24fps，送显约为 16fps，提示需重点检查 Kodi 渲染调度、丢帧与 WIN 排队节奏；不能仅据计数确定根因。实际声音已确认，画面流畅性未通过。本轮没有复现板端失联。

## 2026-11-01 卡顿定位及修复

对照同一文件、同一内核和驱动，仅更改 Kodi 后端：

- 原实现：连续轮 received=4021、presented=2686，约三分之一输出没有被送显。时序日志中有 100 ～ 300ms 乃至 433ms 的调度间隙，待显示帧迟到后被 Kodi 跳过。
- 提交路径耗时采样：1738 次 present 调用，busy=0，累计 35861 微秒，最大 461 微秒，排除该轮因 WIN 拒收或提交调用长时间阻塞导致掉帧的解释。
- 异步供包/取帧修正：HEVC 有超过 16 个未匹配输出的压缩包在途时，没有输出返回 VC_NONE，让 Kodi 继续轮询硬件；不足该水位才返回 VC_BUFFER 请求输入。成功供包和取帧计数在 seek/reset 时同时清零。该水位用于异步背压，并不新增硬件帧缓冲。
- 修正后同文件：WIN 成功入队 531→781→1030→1278，与媒体时间 21.792→32.188→42.597→53.000 秒对应，恢复约 24fps。该轮最终 received=1667、presented=1663（99.76%），清理状态 0。用户确认“明显流畅，声音基本同步”。
- 暂停回归另发现重复状态控制：Kodi 速度恢复 1 而 WIN 仍为 Pause，seek 后也未推进。取消 codec SetSpeed 对 WIN 的第二套暂停控制，暂停由 Kodi 时钟及帧提交统一负责；WIN 排空小队列后保持最后画面，reset 明确解除硬件暂停。

旧版回归脚本只断言 RPC 速度与播放器状态，曾输出 PASS 但 WIN 仍 Pause，该结果不作为暂停通过证据。最终回归增加 WIN Run 状态和 seek 后队列增长断言，结果另行记录。

最终回归通过（`logs/20261101/final-regression.log`）：Main10 暂停 3 秒时间保持不变，恢复后 WIN 为 Run；seek 后 WIN 为 Run，4 秒入队 474→572；H.264 正常推进并自然结束；随后再次打开 Main10，WIN 为 Run 并成功入队 198 帧，停止和清理返回 0。没有再次失联。程序已退出，恢复原 framebuffer/控制台状态。

本轮代码改动限于 HisiELEC：`VideoHiSTB.h/.cpp`的异步在途计数、取帧返回值及暂停所有权，以及`native/histb-video.c`的提交耗时统计。SDK 和内核源码未修改。日志采集、RPC 详细日志已经或将在收尾时关闭，保持独立测试目录。

## 2026-11-01 “抓特务”4K HDR 原片测试

文件：`抓特务..I.Know.Who.You.Are.2026.2160p.WEB-DL.H.265.HDR.DDP5.1.2Audios-PandaQT.mkv`。

实际探测为 3840×1616、24fps、HEVC Main10、BT.2020/PQ（HDR），片长约 2 小时 21 分；含 AAC 双声道和默认 E-AC3 5.1 音轨。

当前 HiSTB 原型 codec 明确限制 1920×1080，故该文件回退到`ff-hevc`软件解码，日志显示 HDR passthrough off。默认 E-AC3 由 Kodi 解码并提交 48kHz 双声道 PCM。Kodi 进程采样 CPU 约 381%、RSS 约 549MiB。现场用户确认“有画面和声音，但卡顿明显”。不能作为 4K 硬解或 HDR 输出通过；4K 硬解接入及 HDR 输出仍未实现/验证。本轮未改动任何 codec 或驱动来强行开启 4K。

短时测试后执行 Stop 和 Application.Quit，SSH 仍正常。日志为`logs/20261101/zhua-tewu-probe.log`、`zhua-tewu-kodi.log`和`zhua-tewu-launch.log`。

## 2026-11-01 UHD 硬解与 256MiB 媒体池

- 新增保留旧 ABI 的`histb_video_open_sized`，UHD HEVC 采用 4096×2160 解码能力档位；H.264 仍限 1080p。HEVC 在途包水位为 1080p 的 16、UHD 的 64，并在 reset 清零。
- 192MiB 池下虽能输出 4K 帧，但出现 CMA 大块分配失败及明显视频落后，不能通过。VPSS 输出尺寸设置会被 WIN 协商覆盖，实际 WIN 帧仍是 3840×1616 NV21TILECMP；不宣称已将 VPSS 输出限制成 1920×808。
- `prepare-cma-variant.py`（已于 2026-11-14 移除，以下为历史实验记录）仅修改既有 FIP 所附 DTB 中的 MMZ size，保留 Image 和 BL31。256MiB FIP 为 13180069 字节，SHA256 `6dfe59ece6bf392c57a59c3fc4eb989f2154dffb751a39b94b3ecde1170f2820`。
- 用户明确同意写入并重启。已写入 eMMC p6，精确长度回读哈希一致；启动日志确认 0x28000000..0x37ffffff 为 256MiB 媒体池。原 32MiB p6 备份 SHA256 `73980dcf6529234cf3b696fc140935ef54a4c3a03dd900b7f576c43a5b4e3c83`，本机和板端均保存。
- 在 256MiB 池下，3840×1616/24fps/10-bit VDEC 与 WIN 持续推进；初次快照播放约 7.9 秒，WIN 已成功入队 199 帧、实际解码 23.25fps、Kodi CPU 约 13.3%。复播 60.68 秒时成功入队 1461 帧，CMA 空闲 78744KiB。现场用户确认“画面流畅，但颜色或亮度异常”。
- 当前物理输出仍为 1080p60 SDR（BT.709），GUI 虚拟尺寸 1280×720，并非 4K HDMI 或 HDR 直通。电视 EDID 不支持 HDR10/HLG/BT.2020。
- E-AC3 由 Kodi 解码后输出 48kHz 双声道 PCM。HDR 转 SDR 颜色/亮度未通过；XDR 查询为 source=HDR10、output=SDR、engine=HDR10，帧无 Mastering/Content 亮度元数据，transfer=16；PQ proc 显示 PQ Bin Load failure。不能在没有进一步证据时把这些单独认定为根因。
- UHD 暂停/恢复、seek 及切换回 1080p 的状态/帧推进断言通过，但 seek 出现旧帧释放错误（VDEC/VPSS release），因此不标记为无告警控制流程通过。
- 新 shim 在 UHD 分配前检查设备树 MMZ size，低于 256MiB 拒绝 UHD 硬解，避免再次在已知不足的池上重试分配；Kodi 仍可能软件回退。

原始证据在`logs/20261101/cma256-*`和`hdr-query-*`；启动镜像及回退备份在`uhd-cma256/`。这些实验没有修改 SDK/内核源码，只有 HisiELEC 原型及独立 FIP 产物变化。

### 2026-11-04：HisiELEC 网络设置与板端温度

设置入口统一为 HisiELEC，复用 LibreELEC 原图标、窗口控件及媒体资源并保留上游许可证。
无线高级配置支持按热点保存 DHCP/静态 IPv4、掩码、网关和最多 3 个 DNS。
静态配置、无线绑定 ping、服务重启保持、DHCP 自定义 DNS 和恢复原 DHCP 已上板通过；
有线默认路由及 DNS 保留，当前无线 192.168.5.16、有线 192.168.5.28。
本轮只提供无线地址编辑，有线 ifupdown 地址编辑与 IPv6 尚未实现；整机重启持久化未新增验收。
本地地址校验 4 项测试通过，增量安装重复执行通过。配置入口英文截图已验收，中英文 77 键一致性通过。
Kodi 已通过温度格式转换调用 /usr/local/sbin/hisilicon-temperature，CPU 温度实测 69 ～ 71°C；
没有将 CPU 读数冒充独立 GPU 温度。代码和安装包默认配置均已接入，现板端已启用。
证据与操作路径见 [系统设置](SYSTEM-SETTINGS.md)。

### 2026-11-04：1080p 启动交接修复

补齐 6.12 HIFB 默认 1080p 双缓冲显存，并增加显示服务，在 Kodi 前统一 framebuffer 与虚拟画布。
启动脚本在解绑控制台前持有图层、预绘 logo，HiSTB 后端处理首次 EGL 接管及 GUI 前清黑换帧。
系统重启已自动进入 1080p 主页，抓图确认 logo 恢复；仍采到一次短黑帧，完全无缝及电视端效果尚未验收。
20 秒 H.264 硬解+音频自然结束回归通过（494 原生帧、21.9 秒）。本轮未刷内核分区。
详细原因、部署要求与证据见 [启动画面交接](STARTUP-DISPLAY.md)。

### 2026-11-04：补齐启动图层与 GPU 首帧交接

改用独立 G1 图层保持启动 logo，Kodi 第一帧 GPU 完成后通知撤下，额外等待两个显示同步边界。
G1 首开隐藏、关闭时不再删除 G0 诊断入口；后者新增实际函数提取回归测试。
两次系统重启共 76 张有效抓图未见黑帧，4 次切层/换页期间无效采样已单独记录；电视端及断电冷启动尚未现场验收。
H.264 自然结束与音频回归通过（21.8 秒、488 原生帧），G1 正确退出、Kodi 主页正常。
临时抓图服务已移除；构建/安装/打包代码和详细记录见 [启动画面交接](STARTUP-DISPLAY.md)。

### 2026-11-04：启动 HDMI 断链修复完成

进一步发现 logo 后“无信号”来自 HDMI 模式查询句柄关闭时误停止内核持有的输出，修复前 PHY 关闭约 7.076 秒。已更新同 ABI `hi_hdmi.ko`，系统/Kodi 重启 20 秒监测各 487 次均保持 1080p60 和 PHY 开启，连续 5 次 EDID 查询与 H.264 音频回归通过。现场用户已确认启动正常。此前图层抓图没有覆盖这一链路问题；断电冷启动尚无独立记录。原因、部署及证据见 [启动画面交接](STARTUP-DISPLAY.md)。

### 2026-11-04：日志控制台统一 1080p

将 6.12 物理媒体路径的 PDM HD 默认画布从 1280×720 改为 1920×1080，同步 VOU 与 HIFB 早期默认值。匹配 ABI 的 hi_pdm.ko 已更新并重启；fbcon 首次注册即 240×67 字符，显示服务执行前已确认 fb0 与 DISP 均为 1920×1080。20 秒 482 次采样尺寸、1080p60 时序和 PHY 状态均未变化；Kodi 正常进入主页。依赖已部署的 HIFB 双缓冲显存修复，未修改 bootloader 或刷写 kernel 分区，详情见 [启动画面交接](STARTUP-DISPLAY.md)。

### 2026-11-04：设置入口与交互对齐 LibreELEC

HisiELEC 0.5.1 移到顶部 Event log 位置并条件隐藏后者，下方无重复入口。分类按右方向键直接进入对应列表，上下逐项移动并跳过标题；列表批量填充、数据就绪后显示，同页仅更新数值，网络通知不再重建系统页，热点刷新保持 SSID 选择。板端 RPC 导航、截图核对及 12 项测试通过，15 张窗口打开后的采样一致，未再观察到逐行加载跳动。实体遥控仍保留待测；详见 [系统设置](SYSTEM-SETTINGS.md)。

### 2026-11-04：SMB / NFS 客户端接入与基础回归

启用 Kodi 内置 SMB、NFS，构建采用 Debian 12 签名仓库的 ARM64 开发包，安装依赖 libsmbclient/libnfs13 及 Debian 配套 C++运行库；安装包移除旧 SDK 的 C++运行库副本。SMB2.1 认证、SMB3.11 访问、NFSv3 中文目录/文件与原生视频音频通过，暂停恢复、seek 和自然 EOF 通过；服务关闭/恢复后的目录访问回归通过。同一进程恢复无需重启。临时服务器、源、凭据和测试用户已清理，本地播放回归通过。真实 NAS 发现、NFSv4、域认证、加密、播放中断网和长期吞吐仍待专项验证。细节见 [网络共享](NETWORK-SHARES.md)。

### 2026-11-05：food.mp4 软件视频偏色修复

TF 的 2304×1440 H.264 food.mp4 走 ff-h264 软件解码，原有红色色块来自 GLES 绘制同步问题。HiSTB 专用补丁在软件视频 draw 后等待 GPU 完成；正式版本已上板，诊断注入已移除。暂停截图与参考图颜色接近，整段 124.96 秒自然结束、ALSA 正常运行；用户确认“颜色正常，播放也正常”。这不是新增 1440p H.264 硬解支持。证据、范围与限制见 [软件视频颜色修复](SOFTWARE-VIDEO.md)。
