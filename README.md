# HisiELEC

Hi3798MV200 / AArch64 的 Debian 12 + Kodi 21.3 媒体系统。
Kodi 集成 HiSTB 窗口和原生 VDEC/VPSS/WIN 后端，Mali 绘制界面，ALSA 输出声音。
默认皮肤及已集成产品配置见 [产品默认值](docs/PRODUCT-DEFAULTS.md)。

## 构建

在本仓库运行：

```sh
bash build.sh --plan
bash build.sh -j 4
bash build.sh --reuse-sdk --reuse-kodi --outputs partitions disk
```

入口委托同级工作区。工作区准备公共 SDK 平台包、Debian 软件包基础系统、
Kodi 应用，再扩展 HisiELEC 软件包依赖并组装镜像；不先构建完整 Debian 成品。
输出在工作区 `artifacts/images/hisielec/`：`partitions/` 是 eMMC 刷机包，
`hisielec-mv200.img` 是 USB/TF 通用镜像。首次启动扩展根文件系统。

与 Debian、EmuELEC 共用 SDK 的日期版本内核、模块、Logo 显存保护、启动介质选择、
bootloader 和启动参数。卷标统一为 `HISTBBOOT`、`SYSTEM`。
详见 [构建](docs/BUILD.md) 和 [镜像组装](docs/images.md)。

## 功能与维护

已集成 Kodi 原生视频后端、显示交接、系统设置、Wi-Fi 配置、SMB/NFS 客户端、
IPTV Simple Client，以及关机菜单中的一次性系统切换（内部 eMMC ↔ 外部 TF/USB）。
软件解码仍由 Kodi 的 FFmpeg 路径处理。开关机菜单与设置项说明见
[系统设置](docs/SYSTEM-SETTINGS.md)。当前实现、验证范围及限制分别记录在以下文档：

- [架构与源码边界](docs/ARCHITECTURE.md)
- [系统设置](docs/SYSTEM-SETTINGS.md)
- [网络共享](docs/NETWORK-SHARES.md)
- [启动画面交接](docs/STARTUP-DISPLAY.md)
- [软件视频颜色修复](docs/SOFTWARE-VIDEO.md)
- [验证方法](docs/VALIDATION.md)
- [镜像组装](docs/images.md)
- [构建与组件开发](docs/BUILD.md)

HEVC Main10 解码不等于 HDR 输出。媒体格式、4K、字幕、遥控与网络环境的支持
需按具体素材和设备验收；镜像离线校验不会被记作屏幕、声音或长稳测试通过。
源码版本在 `sources.lock.json`，下载、工具链、依赖与应用产物在工作区
`build/hisielec/`，不提交个人 Kodi 设置或设备账号。
