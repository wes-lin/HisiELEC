# HisiELEC

当前内核流程已统一到 SDK `histb-common-v1`：版本 `6.12.0-YYYYMMDD`，日期后缀由 SDK 统一生成。HisiELEC 与 Debian、EmuELEC 使用同一内核、Logo 保护、USB/TF/eMMC 启动配置和配套模块；详见 SDK 的 `docs/common-platform.md`。

面向 Hi3798MV200 的电视媒体系统：先在已验证的厂商用户态环境上验证 Linux 6.12 + Kodi 原生海思后端，Buildroot 系统化后置。

2026-11-03 起测试板改用 `debian-for-hi3798` 的 Debian 12，已验证配套内核、Mali 界面、1080p 原生硬解和 HDMI 音频，并通过开机启动及设置保存测试。只维护 Debian 12；旧环境通过记录保留为历史证据。状态与限制见 [Debian 12 接入记录](docs/DEBIAN12.md)。

规划日期：2026-10-30。已完成 Kodi 21.3 源码交叉编译、HiSTB 窗口系统和原生 VDEC/WIN 适配，已上板运行Estuary界面和H.264/HEVC Main10硬解。Main10异步调度卡顿已修正并获得用户流畅、基本同步确认；已新增256MiB媒体池下的4K HEVC试验路径，用户确认流畅，但HDR转SDR颜色/亮度仍异常，seek有旧帧释放告警。先前失联本轮未复现，长时间稳定性仍需验证。尚未制作 Buildroot 配方或可启动系统镜像。现有 SDK、Qt 播放器、EmuELEC 工程保留为独立参考工程。

6.12 完整系统入口：`bash build.sh`，自动构建 SDK、Debian、Kodi 和系统镜像。
先用 `bash build.sh --plan` 查看依赖顺序，见 [镜像构建说明](docs/images.md)。

## 产品目标

开机直接进入 Kodi，通过遥控器浏览本地/局域网媒体库，使用海思 VDEC/VPSS/WIN 硬件播放视频，Mali 绘制界面和字幕，ALSA 输出 HDMI 声音。系统具备独立持久化目录、日志、恢复入口和可追溯的整包升级机制。

首版范围：Hi3798MV200 / AArch64；1080p H.264、HEVC 8/10-bit；HDMI PCM 立体声；暂停、跳转、音量、基础文本字幕、自然结束和连续切片；优先有线网络。HEVC Main10 解码不等于 HDR 输出。

后续范围：4K/HDR、刷新率自动切换、HDMI 音频直通、CEC、Wi-Fi/蓝牙、PGS/复杂 ASS、直播/PVR及休眠唤醒。首版不承诺这些能力，也不承诺商业流媒体 DRM。

## 已有基础

- 用户已确认 MV200 可以运行既有 EmuELEC，作为平台可行性的实机事实。参考仓库 README 的 MV200 验收段落尚未同步此事实；成功镜像与源码的精确对应关系仍待建立。
- 当前 6.12 SDK 已验证网络、只读 TF、HDMI、Mali/Qt 显示和 H.264/HEVC Main10 + PCM 音频，含五分钟 Main10 播放。
- Qt 场景文字、卡片、动画已有用户确认。GPU 与硬解视频同时运行的叠加试验程序通过，物理合成观感待确认。
- 这些成果尚不是 Kodi 适配。现有试播程序的 FFmpeg 3.2、固定时长和独立时钟不能直接作为 Kodi 正式后端。

## 设计选择

1. 第一阶段不更换 rootfs，不替换系统 libc；用独立前缀构建 Kodi 和依赖。后续需要系统化时再用 Buildroot br2-external。
2. 仅以 Debian 12 / glibc 2.36 为运行基线，不维护 Debian 9 或纯 SDK rootfs 兼容分支。既有编译产物需在新系统重新验收；厂商私有库继续隔离在应用目录。
3. Kodi 新增 HiSTB 窗口系统、原生视频 codec、buffer 与 renderer 适配；视频尽量保持在海思硬件链路，避免整帧 CPU 拷贝。
4. Kodi 负责解封装、音频、字幕、主时钟与播放状态；厂商后端不得再启动第二套播放器时钟或重复解码音频。
5. 参考 EmuELEC 的 Mali/fbdev、库隔离、启动和镜像流程，参考 CoreELEC/LibreELEC 的专用媒体系统组织及升级体验；不直接照搬 Amlogic 驱动或现有分区镜像。
6. 先通过 Kodi 图形与原生硬解两个技术关卡，再投入完整系统封装。

## 文档入口

- [原型实机状态与已知问题](docs/PROTOTYPE-STATUS.md)
- [实现路线与阶段门槛](docs/ROADMAP.md)
- [架构及接口边界](docs/ARCHITECTURE.md)
- [SMB / NFS 网络共享](docs/NETWORK-SHARES.md)
- [软件视频颜色修复与验证](docs/SOFTWARE-VIDEO.md)
- [验证、风险与发布标准](docs/VALIDATION.md)
- [基线、复用清单和参考资料](docs/BASELINES.md)

构建与运行入口见 [BUILD.md](docs/BUILD.md)，首次环境审计见 [SDK-USERLAND-AUDIT.md](docs/SDK-USERLAND-AUDIT.md)。Kodi 21.3 固定为 `a3a448d26b8d560a65655dab2cd122994dc4e146`。源码、依赖、软件包和完整日志存放在 `~/histb/build/hisielec/`。

底层 Debian 的 TF/USB 镜像卷标统一为：启动分区 `HISTBBOOT`，系统分区 `SYSTEM`。HisiELEC 当前交付应用安装包，沿用底层系统的卷标。
