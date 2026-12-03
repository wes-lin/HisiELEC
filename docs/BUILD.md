# 构建入口

6.12 完整系统使用 `bash build.sh`，`bash build.sh --plan` 查看顺序。
公共依赖由 [SDK 统一入口](../../HiSTBLinuxV100R005C00SPC060-6.12/docs/build.md) 管理，下面保留应用组件的开发说明。

已完成源码构建、GUI/H.264实机验证及Main10异步调度修复复测。先前失联本轮未复现，长时间稳定性仍待验收。以下是原型入口，不是完整系统镜像。

## 输出隔离

项目：`~/histb/HisiELEC`；上游检出、下载、工具链、依赖和日志：`~/histb/build/hisielec`。可用`HISIELEC_WORK`和`HISIELEC_SDK`覆盖。现有SDK源码、系统libc和启动服务不被安装脚本替换。

## 顺序

```sh
./scripts/prepare-host-tools.sh
./scripts/prepare-toolchain.sh
./scripts/prepare-uapi.sh
./scripts/prepare-kodi.sh
./scripts/stage-vendor-egl.sh
./scripts/build-depends.sh > ../build/hisielec/logs/depends.log 2>&1
./scripts/build-kodi.sh > ../build/hisielec/logs/kodi.log 2>&1
./scripts/package-prototype.py
./scripts/check-runtime-abi.py ../build/hisielec/package/root/histb612-audio-test/hisielec-prototype
```

依赖脚本需本机apt下载源、Python pip、基础C/C++工具和网络，不使用sudo。宿主工具安装在工作目录。厂商 EGL 头文件和 libMali 来自 SDK 的 out/hi3798mv200/hi3798mv2dmo/，不再依赖私人审计副本。库文件仍检查已验证的 SHA-256，缺少输入时明确失败。

工具链使用Arm GCC8.3、其配套libstdc++，以及海思SDK glibc2.22头文件和启动文件。wrapper显式设置C++、编译器、依赖、Linux6.12 UAPI及glibc头文件的顺序，避免旧sysroot与编译器include-fixed错误混用。已用链接跟踪确认crt1/crti/libc来自SDK2.22；完整包78个ELF的GLIBC版本需求均不高于2.22；板端为Debian9/glibc2.24，纯SDK rootfs尚未验证。

Kodi21.3源固定在sources.lock.json；`patches/kodi`保存既有文件修改，`overlay/kodi`保存新增HiSTB窗口、codec和renderer源码。prepare-kodi.sh只接受指定HEAD，不自动reset其他工作。Native视频shim使用SDK GCC5编译C ABI，并重新编译physical MMZ模式的三个VDEC用户态实现，避免安装库原SMMU配置混入。

首个构建配置关闭SMB/NFS库、蓝光、CEC、无线相关服务和数据库远程连接，先验证本地文件。FFmpeg6按Kodi配方构建，FFmpeg3仅用于native诊断工具。后续功能通过独立配置扩展。

## 已做的实机门槛

- GCC8 C++17/charconv + SDK2.22编译视图：在当前Debian9/glibc2.24板端运行通过。
- native-video：两次H.264和一次HEVC初始化/清理通过。
- native-video-demux-smoke：Main10原片5秒、122帧，排空并清理成功。此工具使用FFmpeg3，仅验证C shim，不是Kodi播放通过。

## 启动与数据

原型目录：`/root/histb612-audio-test/hisielec-prototype`。启动脚本只在已有匹配驱动和/dev/mali、/dev/fb0就绪时运行，保存fb模式/色键并恢复原VT绑定。初次配置音量25%，Kodi数据用官方KODI_DATA指向本目录profile，不改系统HOME或现有Qt配置。

kodi-rpc.py经127.0.0.1:9090控制原型；如Kodi未启动会明确报错。可以调用Input.Down、Input.Select、Player.Open、Player.PlayPause和Application.Quit。JSON-RPC已在Kodi实机中查询首页、音量和播放状态并成功打开H.264文件。详细验收边界见PROTOTYPE-STATUS.md。

## 独立控制入口

板端没有系统Python3，使用包内解释器封装：

```sh
cd /root/histb612-audio-test/hisielec-prototype
./start-kodi.sh
# 另一个SSH连接
./kodi-control JSONRPC.Ping
./kodi-control Input.Down
./kodi-control Player.Open '{"item":{"file":"/mnt/tf612/qt-audio-test-20s.mkv"}}'
./kodi-control Player.GetProperties '{"playerid":1,"properties":["time","speed","percentage"]}'
./kodi-control Player.PlayPause '{"playerid":1}'
./kodi-control Player.Stop '{"playerid":1}'
./kodi-control Application.Quit
```

日志在每次启动生成的`trial.*/kodi-temp/kodi.log`和`stderr.log`，不混入系统日志目录。尚无遥控器输入、开机自启动或整盘安装。
