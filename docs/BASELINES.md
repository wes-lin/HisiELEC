# 基线、复用清单和参考资料

> 2026-10-30路线修订：SDK/厂商用户态验证优先，Buildroot镜像后置。当前测试板实际为Debian9/glibc2.24并加载厂商库；SDK rootbox为glibc2.22。以下Buildroot结构保留为后续目标，M1先使用独立输出与依赖前缀，详见[首次兼容性审计](SDK-USERLAND-AUDIT.md)。

记录日期：2026-10-30。这是规划输入清单，不是已经下载并验证的完整构建锁。

## 本地源码基线

| 工程 | 当前路径 | 观察到的HEAD |
|---|---|---|
| Linux6.12 SDK | `~/histb/HiSTBLinuxV100R005C00SPC060-6.12` | `964a97fa061c0d1aeb318d4b2bbbe285d622eb65` |
| Linux6.12内核 | SDK下`source/kernel/linux-6.12.y` | `11d53ca7aed9b7b2a302a721e26e4d9bdd6d000d` |
| Qt播放器 | SDK下`sample/qt-player` | `98ce4c9fc38dec7ed06cc8476a796ecb43047e35` |
| EmuELEC海思移植 | `~/histb/emuelec-for-hi3798` | `7862e949f7bb4a44e87b297743971d56c6b7db24` |

用户已明确确认MV200运行EmuELEC成功。以上EmuELEC HEAD是本次观察值，未证明就是成功镜像的精确来源；M0应关联真实镜像manifest/哈希、目标配置及启动日志。仓库现有README仍称MV200待真机验收，该段不是否定用户实机结果的依据。

SDK提交中保存内核patch系列。内核分支包含历史AArch32提交，但HisiELEC目标为已验证的AArch64路径。Qt工程只提供图形/播放控制的参考，不作为HisiELEC产品界面依赖。

## 复用边界

| 来源 | 重点参考 | 需要重新验证 |
|---|---|---|
| EmuELEC `port/env.sh`、`histb-toolchain.cmake` | MV200架构、库布局、交叉构建约束 | 现代Kodi所需工具链和glibc兼容 |
| EmuELEC `build-sdl2.sh`、SDL Mali补丁、EGL smoke | fbdev EGL/GLES、输入、退出行为 | Kodi自己的窗口/事件实现；SDL后端不能直接替代它 |
| EmuELEC `histb-runtime-exec`、运行启动器 | 动态库隔离、前台应用生命周期、日志/持久化 | 单进程Kodi不能同时装载两套libc；与新rootfs的依赖集合 |
| EmuELEC打包/规范化/依赖检查 | 成品清单、ABI检查、TF与系统数据分离、可复现流程 | 新内核、新rootfs格式及目标启动布局；不照搬分区XML |
| SDK现代MMZ、VDEC/VPSS/WIN、音频与Mali | 已验证驱动/用户态调用、缓冲和清理经验 | Kodi缓冲/主时钟契约、错误处理、长稳 |
| Qt EGL/场景探针与fb-mode | EGL生命周期、fb/VT恢复、界面性能测量 | Kodi资源所有权、字幕和视频层现场合成 |
| CoreELEC/LibreELEC | 精简系统、启动服务、配置、发布与恢复设计 | 海思硬件接口与Buildroot包，不能直接复用Amlogic后端 |

## 版本选择策略

Buildroot和兼容工具链待冻结；Kodi已选21.3-Omega作为首个验证基线（并非宣称最新版本），提交a3a448d26b8d560a65655dab2cd122994dc4e146。其内置FFmpeg配方为6.0.1，需随此源码配方及补丁构建。优先从Buildroot稳定维护分支提供的Kodi依赖组合开始，评估一个候选组合并保留失败证据；冻结源码提交和所有下载哈希后再建立sources.lock。内核继续6.12系列，先保持现有验证配置，后续稳定更新单独回归。

2026-10-30读取的Buildroot master Kodi配方要求现代C++工具链、动态链接、Python3、EGL及可用平台；可见平台为GBM/Wayland/X11。该观察说明需要增加真实HiSTB平台支持，也说明现有SDK GCC5不能直接作为当前配方的Kodi工具链。master仅用于接口调查，实际依赖以冻结版本为准。

## 上游资料

以下均为只读参考；未克隆到本工程，也未修改它们的源码。

- [Buildroot官方手册：外部定制、包和文件系统](https://buildroot.org/downloads/manual/manual.html#outside-br-custom)。依据br2-external组织本项目。
- [Buildroot Kodi平台与依赖配置](https://github.com/buildroot/buildroot/blob/master/package/kodi/Config.in)。作为版本矩阵与平台门禁调查入口。
- [Kodi Linux构建说明](https://github.com/xbmc/xbmc/blob/master/docs/README.Linux.md)。依赖、工具链和构建入口。
- [Kodi窗口系统](https://github.com/xbmc/xbmc/tree/master/xbmc/windowing)及[GBM依赖](https://github.com/xbmc/xbmc/blob/master/cmake/platform/linux/gbm.cmake)。区分标准GBM与厂商fbdev路径。
- [Kodi视频codec接口](https://github.com/xbmc/xbmc/blob/master/xbmc/cores/VideoPlayer/DVDCodecs/Video/DVDVideoCodec.h)及[DRM PRIME codec实现](https://github.com/xbmc/xbmc/blob/master/xbmc/cores/VideoPlayer/DVDCodecs/Video/DVDVideoCodecDRMPRIME.cpp)。用于理解包输入、VideoPicture和缓冲所有权；不是可直接套用的海思后端。
- [LibreELEC工程](https://github.com/LibreELEC/LibreELEC.tv)及[CoreELEC工程](https://github.com/CoreELEC/CoreELEC)。参考专用媒体系统组织方式，不将二者作为当前工程的基础构建系统。

未来导入代码时逐项记录来源提交、补丁、许可证和本地修改。厂商libMali、DSP/视频固件和汇编二进制的再分发范围单独核查；Buildroot legal-info不能自动覆盖未声明的外部blob。
