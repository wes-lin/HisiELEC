# 验证方法

构建检查和设备验证分开记录。每轮保留源码/配方身份、公共平台校验值、
应用与镜像 SHA256、日志、退出状态和现场观察。失败、超时、未运行均不能标作通过。

## 本地与镜像

- `tests/` 覆盖设置服务、网络地址、导航、IPTV 打包与一次性系统切换
  （`test_system_switch.py`、`test_settings_service.py`、
  `test_settings_navigation.py`、`test_network_address.py`、
  `test_iptv_package.py`、媒体相关测试）。
- `check-runtime-abi.py` 检查应用 ELF 和运行依赖。
- `check-image-defaults.py` 检查 rootfs 级策略：sleep/logind、standby 接线、
  系统切换标签脚本与 `kodi-session.sh` 接线，以及 overlay 不得包含公共切换文件。
- `check-product-defaults.py` 检查打包应用默认值（字体、皮肤、默认 userdata、
  设置插件布局、addon-manifest、无个人网络配置）。
- `skin-contuary.py` 校验 Contuary 皮肤版本、设置入口与关机菜单两个系统切换条目。
- SDK 公共打包器检查内核/模块、两份 bootargs 镜像、ext4 扩容结构、sparse 往返、
  MBR/FAT 和卷标；`scripts/tests/image-package-test.py` 与
  `scripts/tests/kernel612-system-switch-test.py` 覆盖镜像注入与切换工具。

## 设备回归

`scripts/board-regression.py`、`board-stability-suite.py` 及其他 `board-*` 工具
按需覆盖播放、暂停/seek、自然 EOF、启动、输入、网络与长稳采样。
使用前核对参数和目标，镜像构建本身不部署设备。

播放检查需要区分硬解、软件解码、实际送显与现场口型同步。framebuffer 截图只包含
GUI 平面，不能证明 WIN 视频层或物理 HDMI 输出正常。日志中的 PTS 差值不代替
听感和口型检查。HDR 颜色、复杂字幕、不同遥控器与 NAS 应分别验收。

系统维护检查包括模块版本、失败服务、设置重启持久化、介质挂载、首次启动扩容，
以及关机菜单的一次性系统切换：从内部切外部、从外部切内部后，确认下一次重启
恢复默认 USB → TF → eMMC 顺序。完整刷机前应核对板型和分区布局，并保留可用备份；
应用部署和整盘刷写分别记录。
