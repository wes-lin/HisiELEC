# HisiELEC 镜像构建

在项目目录运行：

```sh
bash build.sh --plan
bash build.sh -j 8
# 已有经过验证的 SDK 包和已安装的 Kodi 时：
bash build.sh --reuse-sdk --reuse-kodi
```

入口统一委托 SDK，依次执行公共平台、Debian 基础系统、Debian 镜像、
追加 HisiELEC 系统依赖、Kodi 编译/应用打包与 HisiELEC 镜像合成。
只为 Debian 软件包安装调用 sudo；编译和最终组装不需要 root。

HisiELEC 通过 Debian 的 `make_base.py --base` 扩展已适配的 Debian 镜像，
不会重新 debootstrap。Debian 父镜像只读挂载，追加字体、ALSA/XKB 数据、
SMB/NFS 等库。基础镜像按配置、脚本、镜像和父镜像 SHA-256 验证后复用。

`scripts/assemble-image.sh` 是底层合成组件，保留离线组装方式：检查基础系统
已安装依赖，叠加 Kodi/显示/电源/设置服务，替换为公共包的 GPU 模块，再调用
Debian 适配器及 SDK 公共镜像打包器。缺依赖或模块不配套时拒绝发布。

默认输出为同级 `artifacts/images/hisielec/`：

- `partitions/`：完整分区刷机包；
- `hisielec-mv200.img`：同一个文件可用于 USB 或 TF；
- manifest、README 与 SHA256SUMS。

`HISIELEC_BASE_IMAGE` 选择扩展后的基础镜像，`HISIELEC_WORK` 选择 Kodi 输出，
`HISTB_PLATFORM_WORK` 选择所有系统共享的平台输出。

rootfs 大小与 Debian 共用同一条规则：由基础镜像实际占用加上本次注入的
overlay 文件推导（12% + 48 MiB 余量，向上取 16 MiB 的整数倍），不再使用
按系统写死的常量。余量同时吸收 `--slim` 随后删除的文档/翻译数据；首次启动
由 `histb-resize-root` 扩展到实际介质容量，因此该尺寸只需覆盖“刷机完成到
首次扩容”之间的窗口。

## 内置 IPTV Simple Client

应用打包入口 `scripts/package-prototype.py` 会调用 `scripts/build-iptvsimple.sh`，
按 `sources.lock.json` 固定的 `21.11.0-Omega` commit 编译 IPTV Simple Client。
`--reuse-kodi` 只跳过 Kodi 主程序编译，不会跳过插件构建和校验。
插件使用刚安装的 Kodi SDK 与同一 AArch64 工具链；pugixml 1.14 归档校验
SHA-256 后编译，与现有 zlib/lzma 一起静态链接。

插件内置于 `/opt/hisielec/share/kodi/addons/pvr.iptvsimple/`，包括实际 `.so`、
设置界面、翻译及许可证。镜像组装前再次校验平台、架构、运行库和可选依赖，
缺插件或校验失败时不生成新镜像。普通直播使用 Kodi 内置播放链路；
`inputstream.ffmpegdirect`、`inputstream.adaptive`、`inputstream.rtmp` 为可选依赖，
本流程不附带它们，因此相关时移、部分回看、DASH/DRM 等功能不保证可用。

**镜像不写入任何 M3U/EPG 地址、频道列表、账号或实例设置。**
构建不连接设备、不复制设备用户目录；首次使用在 Kodi 的 PVR 客户端页面
启用插件并自行配置。已有设备上的频道源不受这次构建影响。

仅生成 eMMC 包：

```sh
bash build.sh --reuse-sdk --reuse-kodi --outputs partitions
```

## 应用体积裁剪

`scripts/prepare-image-overlay.py` 只对写入镜像的那份 `/opt/hisielec` 做裁剪，
`build/hisielec/bookworm/prototype`（打包产物）保持原样，便于回溯崩溃栈：

- 删除 `lib/python3.11/config-3.11-aarch64-linux-gnu/`：Python 编译期目录
  （`Makefile`、`libpython3.11.a`、`python.o`），运行时不需要，约 57 MiB；
- 删除解释器里的开发组件 `ensurepip`、`idlelib`、`turtledemo`、`tkinter`、
  `lib2to3`，合计约 5 MiB（镜像本就没有 `_tkinter` 模块，Tk 绑定无法加载）；
- 删除只对编译器有意义的 `include/`（Kodi C API 头文件）与 `lib/kodi/cmake`、
  `share/kodi/cmake`，约 2 MiB；
- 删除架构不匹配的 egg（如 `Pillow-…-linux-x86_64.egg`）以及同一项目的旧
  版本 egg（`setuptools` 两个 `post` 构建），并把 `easy-install.pth` 里
  失效条目一并清理，约 9 MiB；
- `bin/python3` 与 `bin/python3.11` 内容相同时改成指向后者的符号链接，
  与 Debian 自身的布局一致，约 32 MiB；
- 对 `/opt/hisielec` 下所有 AArch64 ELF 执行 `strip --strip-unneeded`，
  只删调试/符号表，`.text`、`.rodata` 保持不变，约 57 MiB
  （`kodi-histb` 34 MiB、两个 Python 解释器各 23 MiB）。

回收量记录在打包产物 `manifest.json` 的 `image_trim` 字段（含逐文件
`stripped[].saved_bytes` 与被删除/保留的 egg 名称），构建日志也会打印
`Trimmed image copy: recovered N MiB`。
交叉 strip 依次尝试 `HISIELEC_STRIP`、SDK 工具链的 `aarch64-histbv100-linux-strip`
和 `aarch64-linux-gnu-strip`；都不可用时会跳过 strip 并打印提示，镜像仍可构建。

合计约 162 MiB，叠加收紧后的 rootfs 余量，HisiELEC 镜像从约 1025 MiB
降到约 780 MiB（rootfs 分区 736 MiB）。

详细命令、依赖图和路径见 [SDK 统一构建](../../HiSTBLinuxV100R005C00SPC060-6.12/docs/build.md)。
原 `build-images.sh`、独立内核/GPU 构建包装及 `make-base.sh` 已移除。
