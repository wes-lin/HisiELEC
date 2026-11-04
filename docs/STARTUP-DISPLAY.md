# 1080p 启动画面交接

2026-11-04：控制台原为1280×720，Kodi 使用1920×1080。原启动脚本先解绑 fbcon，再打开 fb0并改尺寸，导致图层可能经历最后一次关闭/重新打开；切换分辨率后没有早期画面，Kodi 又在 GUI 创建前呈现一次黑帧。启动图本身仍存在且开启。

修复包含：

- SDK 的6.12 HIFB驱动默认给 fb0预留至少16588800字节（1080p双缓冲）。显示模块由initramfs在Debian前直接insmod，不能依赖rootfs的modprobe参数；同ABI模块可直接替换，重启生效。
- `hisielec-display.service` 在 Debian `hisilicon-modules.service` 后、Kodi前按保存的 GUI 模式准备 framebuffer 与 DISP 虚拟画布，不修改 HDMI 时序或刷新率。默认1080p；用户保存720p时使用720p。
- `kodi-session.sh` 在解绑 fbcon 前持有 fb0，且只在实际尺寸不符时调整；保存的控制台状态也使用对齐后的模式，退出后继续提供对应尺寸的控制台。
- `fb-startup` 使用 Kodi 原有 splash.jpg 转换的 PPM，CPU 填充全部显示缓冲页，覆盖 GPU 初始化前的空档。PPM由构建脚本生成到外部构建目录，未向源码仓库加入大图。
- HiSTB EGL 创建首个窗口后重绘一次早期画面，以处理 vendor EGL 可能重置 framebuffer 的行为；随后跳过 GUI 对象创建前的清黑换帧，启动图或正常 GUI 第一帧完成后恢复通常换帧行为。用户关闭 Kodi splash 时仍可进入正常 GUI；早期系统启动图为发行版独立阶段。
- 仅增加启动服务/工具和 HiSTB 首次显示处理；解码、媒体池、音量、自动刷新率配置不作调整。

构建：`bash scripts/build-startup.sh`，Kodi 使用既有 CMake构建；`package-prototype.py` 自动打包工具、PPM与显示服务，`install-bookworm.sh` 安装依赖服务。
已有板端升级需同时安装新版 Kodi、kodi-session.sh、fb-startup、startup.ppm、prepare-display.sh及hisielec-display.service，并安装匹配内核ABI、包含默认双缓冲显存修复的hi_fb.ko，并在Kodi unit中添加 Requires/After=hisielec-display.service。缺少工具时不要只更新启动脚本。

验证与限制：服务重启的修复前、早期版及最终版抓图位于外部构建目录 `startup-validation/`；PNG抓取会增加启动负载，采样时间不等于用户日常冷启动耗时。framebuffer抓图也不能证明电视接收端绝对没有短暂黑屏或信号变化。系统重启测试记录待下方补充；断电冷启动需要现场验证。

初次完整启动验证发现显存只有7372800字节，直接扩为16588800字节失败。此问题在服务重启时因显存已扩好而被掩盖；最终通过6.12显示模块默认显存提前预留解决，不依赖失败ioctl或运行中重新分配。失败抓图保留在startup-validation/first-boot-allocation-failure。

## 本轮验证结果

- 已部署同ABI的6.12.0-20261104显示模块，新模块SHA256见外部构建目录startup-validation/result.json；原模块与Kodi程序备份在板端/root/hisielec-deploy/startup-backup/。
- 系统重启后boot-id为d5baf23e-bcdb-40f7-bdde-a18554678192；早期显示服务通过，framebuffer和DISP虚拟画布均为1920×1080，Kodi自动进入主页，媒体池保持256MiB。未改写kernel分区。
- 重启抓图确认日志后出现提前绘制的Kodi logo，之后进入主页；采样仍捕捉到GPU接管阶段的一次全黑帧，因此本轮不宣称完全无缝。电视端是否仍会短暂无信号，以及断电冷启动，尚需现场确认。
- 20秒H.264短片自然结束回归通过：21.9秒完成，原生WIN累计494帧，ALSA观察到RUNNING；退出播放器后恢复主页。
- Kodi增量编译、显示工具交叉编译、shell语法和Debian12运行库ABI检查通过；构建产物已接入打包脚本。临时启动抓图unit及其依赖已从板端移除。

最终采用显示模块默认显存修复。测试过的rootfs modprobe参数方案不能影响已经由initramfs加载的模块，已移除；不把该方案列为有效修复。

## 后续：独立启动图层交接

为覆盖G0/Mali初始化时的清屏，启动工具现使用G1辅助图层显示同一幅启动图，绘制完成并等待垂直同步后才启动Kodi。Kodi在GUI对象创建后完成第一帧GPU绘制与换帧，再通知辅助进程；辅助进程再等待两个显示同步边界后隐藏G1并关闭。正常绘制不再每帧检查启动图，启动等待上限为30秒，服务退出及异常路径会撤下辅助图层；若G1已有其他持有者则保留原来的主图层启动方式。

6.12驱动同时让G1首次打开时保持隐藏，避免空白显存先露出；修正其关闭时把未设置的WBC层号0当作G0而删除G0诊断入口的问题。该修复有实际函数提取测试kernel612-hifb-proc-test.py。

抓图工具改为优先读取HIFB当前显示地址，并复制整帧后验证地址/尺寸稳定；单靠yoffset不足以覆盖HWC换帧路径。支持--fb1抓取辅助层，配合启动期间的ShowState记录选择可见启动图层。常规抓图仍只包含图形面，不能代替电视信号测量。

### 独立图层版本验证结果

- 已上板替换同ABI的6.12.0-20261104 HIFB模块、Kodi与启动工具，完成两次系统重启，boot-id分别为95130d04-10d3-4b70-aa7c-c1230252c58e和83a9bf54-65d7-4ae5-bbad-511a97c2fd37。
- 两轮共76张有效抓图均未检测到全黑；启动logo覆盖GPU初始化阶段，并衔接G0启动图与主页。4次抓取因切层/首页换页期间缓冲变化被丢弃；第二轮切层重试可立即获取G0。不能把丢弃的采样当作黑帧，也不能据离散抓图保证接收端每个时刻均无闪烁。
- 新版本H.264自然结束回归通过：21.8秒、原生WIN累计488帧、ALSA观察到RUNNING；退出后主页正常，G1关闭且G0诊断入口保留。
- 辅助层已在首帧后退出，没有遮住后续菜单/播放；SIGTERM及超时均有清理路径。临时审计unit及其依赖已移除，未改写kernel分区。
- Kodi增量编译、显示工具-Wall/-Wextra/-Werror交叉编译、同ABI显示模块构建、proc归属回归测试及73个运行时ELF的Debian12 ABI检查通过。

证据：外部构建目录startup-validation/startup-overlay-boot/、startup-overlay-boot-repeat/、overlay-result.json、overlay-playback-regression.log及overlay-boot-final.log。采集脚本已归档为scripts/board-startup-capture.py，使用--restart执行空闲状态下的服务重启采集，--notify用于临时系统启动审计服务。

当前软件侧已解决此前观察到的logo后黑帧；电视接收端与断电冷启动仍需现场验收，不以本轮软件抓图替代。


## HDMI 查询句柄关闭导致短暂无信号

图形面交接修复后，现场仍报告 logo 到主页之间电视提示“无信号”。此前抓图只验证了图层内容，不能排除 HDMI 链路中断。

进一步采样确认：Kodi 枚举电视支持的模式时，native display helper 打开 `/dev/hi_hdmi` 查询 EDID 后关闭句柄，没有创建 HDMI 用户会话。驱动最后一个文件句柄关闭时仍调用 `HdmiRelease`，即使 `KernelCnt=1`、`UserCnt=0`，也停止了内核持有的 HDMI。修复前监测在3.851秒变为 `OPEN STOP`、PHY关闭，到10.927秒恢复，约7.076秒；输出时序始终为1080p60。

SDK `drv_hdmi_intf.c` 的6.12关闭路径现对“仅查询、内核仍持有”的情况保留运行链路；真实用户会话的释放行为保留。实际函数提取测试 `kernel612-hdmi-query-close-test.py` 在旧实现失败、修复后通过，覆盖查询关闭、真实会话关闭、非最后句柄和已关闭状态。

已构建并安装匹配 `6.12.0-20261104` 的 `hi_hdmi.ko`，原模块备份在板端 `/root/hisielec-deploy/hdmi-handoff-backup/`，重启生效，未写 kernel 分区。修复后系统重启与 Kodi 重启分别监测20秒、487次采样，均保持 `OPEN START`、PHY开启、无mute，时序1080p60；另连续5次EDID查询关闭未造成断链。H.264短片21.9秒自然结束，原生491帧、ALSA观察到RUNNING。

现场用户随后确认“目前是正常了”，完成本轮电视端验收；断电冷启动仍没有单独记录。原始证据位于外部构建目录 `hdmi-handoff/`。通用采样脚本为 `scripts/board-hdmi-link-trace.py`，板端用配套Python运行，`--restart`仅在Kodi空闲时使用；`--notify`供临时启动审计，`--strict`检查链路持续开启，`--expect-1080p`同时核验控制台与DISP画布。


## 早期控制台原生1080p

现场在链路修复后确认启动正常，又指出日志阶段像720p、随后变为1080p。原因是物理输出虽已1080p60，PDM默认虚拟画布仍为1280×720；HIFB首次打开从PDM取得该尺寸，控制台因此先以720p绘制并放大，直到Debian的显示服务统一画布。

SDK `source/msp/drv/pdm/drv_pdm.c::PDM_GetDefDispParam` 现在对6.12物理媒体路径的HD显示默认返回1920×1080，与既有1080p60物理时序一致。VOU与HIFB消费同一个默认值，控制台首次注册即使用原生尺寸；其他显示路径的默认值保留。依赖上一轮HIFB默认至少16588800字节显存修复，需配套部署，不能只在显存仍为720p的旧版本上单独替换PDM模块。

已安装匹配6.12.0-20261104的 `hi_pdm.ko`，原模块备份在板端 `/root/hisielec-deploy/native-1080-backup/`，未写kernel或boot分区。重启boot-id为 `e0e851a0-be6f-4525-a517-421b5b5d8feb`。内核3.659秒首次fbcon注册为240×67字符（8×16字体，对应1920×1080像素）；在 `hisielec-display.service` 执行前取证，fb0为1920×1080、虚拟缓冲1920×2160、32bpp，DISP虚拟画布1920×1080。

从显示服务前到Kodi主页共20.037秒、482次采样，framebuffer与DISP画布始终1920×1080，HDMI维持1080p60、PHY开启、无mute或状态变化。Kodi为active且NRestarts=0，启动辅助层在首帧后正常撤下。临时启动审计服务和依赖已移除。记录在外部构建目录 `hdmi-handoff/native-1080-boot/`；构建候选目录同步了新版PDM、HDMI模块与SHA256SUMS。

本轮覆盖Linux驱动接管后的屏幕日志、logo和Kodi阶段，未修改bootloader自身的输出或独立启动logo，也没有执行断电冷启动。后续用户若主动保存720p GUI，显示服务仍按保存设置切换，不强行覆盖用户选择。

此次原生1080p默认值更新后的H.264音频回归通过：21.9秒自然结束、原生WIN累计489帧、ALSA观察到RUNNING；退出后播放器空闲、Kodi主页运行，HDMI仍为START、PHY开启。`get demux function err`为既有探测日志，本轮没有把它计为新故障；未见BUG/Oops/Call trace或模块ABI加载错误。汇总为 `hdmi-handoff/native-1080-result.json`。
