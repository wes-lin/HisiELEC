# 构建与组件开发

完整构建在本仓库运行 `bash build.sh`，预览使用 `bash build.sh --plan`。
调度器位于工作区；系统选择、复用和输出规则见
[工作区构建](https://github.com/wes-lin/histb-workspace/blob/main/docs/build.md)。镜像组装见 [images.md](images.md)。

## 应用组件

宿主需要 Pillow 生成启动画面；Ubuntu/Debian 可安装 `sudo apt install python3-pil`。

`scripts/build-env.sh` 设置 `HISIELEC_WORK`、`HISIELEC_SDK` 和私有宿主工具路径。
统一构建依次调用宿主工具、工具链、UAPI、依赖和 Kodi 构建脚本，随后运行
`package-prototype.py` 与 `check-runtime-abi.py`。`package-prototype.py` 是仍在使用的
应用打包组件，名称不表示成品只能作为原型安装。

Kodi 源码和插件版本固定在 `sources.lock.json`；`patches/kodi/` 保存上游修改，
`overlay/kodi/` 保存 HiSTB 新增源码。厂商 EGL/Mali 头文件与库取自已准备好的 SDK。
Kodi 的工具链、sysroot 和 Debian 12 运行环境由现有组件配方管理，不能混用其他
构建目录里的 C++ 运行库。应用 ABI 与动态依赖必须通过打包检查。

```sh
# 在工作区只构建/重新打包 Kodi 应用：
make kodi REUSE_SDK=1 JOBS=4
# 已有应用时组装系统镜像：
make hisielec REUSE_SDK=1 REUSE_KODI=1 OUTPUTS="partitions disk"
```

应用输出位于 `$HISIELEC_WORK/bookworm/prototype/`。宿主编译不需要 root；
Debian 基础系统的软件包安装由统一调度器单独提权。

## 设备维护与回归

`scripts/deploy-bookworm.sh`、`install-bookworm.sh` 用于显式部署应用；完整镜像构建
不会自动连接设备。运行前阅读脚本参数并核对目标、备份与版本。
`board-*.py`、`board-*.sh` 是按需执行的设备诊断与播放回归工具，
不是无人值守构建步骤。它们覆盖播放、seek、EOS、输入、网络、显示和启动采样。

本地逻辑测试：

```sh
python3 -m unittest discover -s tests -v
```

测试通过只覆盖相应检查，不能代替电视画面、声音、字幕和整片播放的现场确认。
