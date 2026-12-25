# 启动画面与 1080p 交接

启动阶段从 bootloader 保留的 Logo 连续进入 Linux 控制台、Kodi 启动图和主页。
本工程在 SDK HIFB/PDM/HDMI 驱动与 Kodi HiSTB 窗口层配合下，确保整个交接过程
没有分辨率跳变或逐帧黑屏；具体实现如下。

## 默认分辨率与显存

- SDK 6.12 HIFB 驱动默认给 fb0 预留足以容纳 1080p 双缓冲的显存
  （至少 16588800 字节），不依赖启动脚本在运行时重新分配。
- SDK 6.12 PDM 的 `PDM_GetDefDispParam` 对物理媒体路径的 HD 显示默认返回
  1920×1080，与已有的 1080p60 时序一致；VOU 与 HIFB 首次打开即使用原生尺寸，
  早期控制台不再先以 1280×720 绘制再放大。VOU 与 HIFB 消费同一个默认值。
- `hisielec-display.service` 在 `hisilicon-modules.service` 之后、Kodi 之前，
  按用户保存的 GUI 模式调用 `prepare-display.sh` 准备 framebuffer 与 DISP 虚拟画布，
  不修改 HDMI 时序或刷新率。默认 1080p；用户保存 720p 时使用 720p。
- `kodi-session.sh` 在解绑 fbcon 前持有 fb0，且只在实际尺寸不符时调整；保存的
  控制台状态也使用对齐后的模式，退出后继续提供对应尺寸的控制台。

## 启动图与辅助图层

- `fb-startup` 使用 Kodi 原有 `splash.jpg` 转换的 PPM，CPU 填充全部显示缓冲页，
  覆盖 GPU 初始化前的空档。PPM 由构建脚本 `scripts/build-startup.sh` 生成到
  构建目录，不向源码仓库加入大图。
- 为覆盖 G0/Mali 初始化时的清屏，启动工具在 G1 辅助图层显示同一幅启动图，
  绘制完成并等待垂直同步后才启动 Kodi。Kodi 在 GUI 创建后完成第一帧 GPU 绘制与
  换帧，再通知辅助进程；辅助进程在等待两个显示同步边界后隐藏 G1 并关闭。
  正常绘制不再每帧检查启动图，启动等待上限 30 秒，服务退出及异常路径会撤下辅助
  图层；若 G1 已有其他持有者则保留原来的主图层启动方式。
- HiSTB EGL 创建首个窗口后重绘一次早期画面，以处理 vendor EGL 可能重置
  framebuffer 的行为；随后跳过 GUI 对象创建前的清黑换帧，启动图或正常 GUI 第一帧
  完成后恢复通常换帧行为。用户关闭 Kodi splash 时仍可进入正常 GUI。
- SDK 6.12 HIFB 驱动让 G1 首次打开时保持隐藏，避免空白显存先露出；修正其关闭
  时把未设置的 WBC 层号 0 当作 G0 而删除 G0 诊断入口的问题。

## HDMI 链路保持

Kodi 枚举电视支持的模式时，native display helper 打开 `/dev/hi_hdmi` 查询 EDID
后会关闭句柄；旧驱动在最后一个句柄关闭时直接 `HdmiRelease`，即使内核仍持有链路，
导致约 7 秒的链路中断与电视“无信号”。SDK 6.12 `drv_hdmi_intf.c` 的关闭路径现对
“仅查询、内核仍持有”的情况保留运行链路，真实用户会话的释放行为保留。

## 构建与工具

- `scripts/build-startup.sh` 编译 `fb-startup` 并生成 `startup.ppm`；
  `package-prototype.py` 打包工具、PPM 与显示服务，`install-bookworm.sh` 安装依赖
  服务；`prepare-image-overlay.py` 组装 overlay。
- 设备端采样与诊断工具：
  - `scripts/board-startup-capture.py`：启动期抓图，`--restart` 在空闲状态下重启
    服务采集，`--notify` 供临时系统启动审计；
  - `scripts/board-hdmi-link-trace.py`：采样 HDMI 链路状态，`--restart` 仅在 Kodi
    空闲时使用，`--strict` 检查链路持续开启，`--expect-1080p` 同时核验控制台与
    DISP 画布；
  - `scripts/board-display-smoke.py`、`board-refresh-smoke.py` 等按需使用。
- 相关回归测试：`kernel612-hifb-proc-test.py`、`kernel612-hdmi-query-close-test.py`、
  `kernel612-display-init-test.py`、`kernel612-memory-config-test.py` 位于 SDK
  `scripts/tests/`。

## 已知限制

- 采样抓图只能证明显示图层内容，不能证明电视接收端在每个时刻均无短暂黑屏或信号
  变化；断电冷启动仍需要现场验收。
- 当前未修改 bootloader 自身的输出或独立启动 Logo；下游若主动保存 720p GUI，
  显示服务仍按保存设置切换，不强行覆盖用户选择。
