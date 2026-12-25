# HisiELEC 镜像组装

在项目目录运行 `bash build.sh`，`--plan` 查看顺序；统一参数见
[工作区构建](https://github.com/wes-lin/histb-workspace/blob/main/docs/build.md)。工作区直接扩展 Debian 软件包基础系统，
不先生成完整 Debian 分区包或整盘镜像。

HisiELEC 基础镜像追加字体、ALSA/XKB 数据、SMB/NFS 等系统依赖。
`scripts/assemble-image.sh` 检查依赖，叠加 Kodi、设置/显示/电源服务和公共 GPU
模块，调用 Debian 适配器及 SDK 镜像后端。缺少依赖或模块不匹配时停止发布。

HisiELEC 的 overlay 只包含 `/opt/hisielec` 应用与 `/etc` 下的系统 unit/配置；
`/usr/sbin/histb-resize-root`、`/usr/sbin/histb-system-switch` 及
`/etc/histb-bootargs-auto.bin`、`/etc/histb-bootargs-force-emmc.bin` 由 SDK 公共
打包器 `scripts/images/package.py` 注入，`check-image-defaults.py` 会拒绝 overlay
重复提供这些文件。

输出为工作区 `artifacts/images/hisielec/partitions/` 及
`hisielec-mv200.img`。后者为 USB/TF 共用的整盘镜像，分区包同时携带
`bootargs.bin`、`bootargs-force-emmc.bin`、`emmc_bootargs.txt` 与
`emmc_bootargs_force_emmc.txt`。
`manifest.json`、`SHA256SUMS` 记录实际容量与构建身份。

根文件系统按内容加 12% + 48 MiB 余量、向上取 16 MiB 整数倍，最低 512 MiB。
首次启动再扩展到实际介质容量；HisiELEC 工作基础镜像的大小不是成品容量。
应用副本会清理不需要的开发文件、缓存及调试符号，具体回收记录以构建输出为准。

## 应用与插件

`scripts/package-prototype.py` 收集 Kodi 应用、运行库、Contuary 皮肤、设置插件
和 IPTV Simple Client。`--reuse-kodi` 只跳过 Kodi 主程序编译，仍运行应用打包
和插件检查。版本与来源见 `sources.lock.json`、[产品默认值](PRODUCT-DEFAULTS.md)。

IPTV Simple Client 位于 `/opt/hisielec/share/kodi/addons/pvr.iptvsimple/`，
由 `scripts/build-iptvsimple.sh` 构建。镜像不带个人 M3U/EPG、频道列表、账号或实例
配置。可选 inputstream 插件未随包提供，依赖它们的播放、回看或时移能力需另行配置。
构建不读取设备 Kodi userdata，也不自动部署设备。
