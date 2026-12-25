# Kodi SMB / NFS 网络共享

Debian 12 版 Kodi 启用内置 SMB 和 NFS 客户端，并继续使用原生海思视频后端与 ALSA
输出。此功能让盒子读取 NAS 或电脑共享，不会让盒子作为文件服务器开机运行。

## 构建与安装

`build-kodi.sh` 默认开启 `ENABLE_SMBCLIENT`、`ENABLE_NFS`，关闭内部 NFS 依赖构建，
调用 `prepare-bookworm-network.sh` 从 Debian bookworm 及 bookworm-security 签名仓库
提取 ARM64 头文件和链接库。

依赖视图位于构建目录 `$HISIELEC_WORK/bookworm/network-deps/`；`manifest.json` 记录
下载包版本和 SHA256，重复构建核对缓存包哈希。显式刷新：

```sh
HISIELEC_REFRESH_NETWORK_DEPS=1 bash scripts/prepare-bookworm-network.sh
bash scripts/build-kodi.sh
python3 scripts/package-bookworm-bundle.py
```

宿主机需要 APT、dpkg-deb 和可验证 bookworm 仓库的 Debian archive keyring。
默认优先使用构建目录中的 `debian-archive-keyring.gpg`，否则使用宿主机系统 keyring；
可用 `HISIELEC_DEBIAN_KEYRING` 指定现有可信 keyring，不关闭仓库签名校验。
APT 索引、包缓存和 ARM64 依赖均放在构建目录，不向宿主机安装 ARM64 包。

当前依赖基线：libsmbclient 4.17.12（Debian 包 `2:4.17.12+dfsg-0+deb12u4`），
libnfs 4.0.0（Debian 包 `4.0.0-1+deb12u1`）。运行库由 Debian 管理，允许安装对应
发行版的后续安全修订。

板端需要 `libsmbclient`、`libnfs13`、`libstdc++6`、`libgcc-s1`、`libatomic1`。
部署脚本 `--install-deps` 自动安装，直接安装脚本检查缺失包后退出。
安装包不保留旧 SDK 的 libstdc++/libgcc/libatomic 副本，避免覆盖 Samba/ICU 等系统库
的依赖。交叉链接允许共享库的传递符号由 Debian 12 解析，Kodi 自身未定义符号仍受
链接器检查；板端以完整 `ldd -r` 检查动态库与符号闭包，并运行网络播放回归。
打包清单记录网络构建依赖，并拒绝未链接 SMB/NFS 的旧 Kodi 程序。

## 使用入口

在 Kodi 的 **视频 → 文件 → 添加视频 → 浏览 → 添加网络位置** 中选择 SMB 或 NFS，
填写服务器地址及共享路径。SMB 按服务器要求填写用户名、密码；NFS 按服务器导出
权限访问。共享加入媒体源后即可浏览、入库或播放，HisiELEC 的 Wi-Fi 设置仍负责网络
接口配置。

Kodi **设置 → 服务 → SMB客户端 / NFS** 提供协议选项，必要时提高设置级别。
新安装默认 SMB 最低版本 2、最高版本 3，旧版安全认证关闭；NFS 默认版本 3。
已有用户设置不会因普通升级而整体覆盖。SMB1 可由 Kodi 原有选项单独选择，但不作为
默认。NFSv4 选项保留，路径与 NAS 的 v4 伪根配置有关，需要对应服务器支持。
直接填写 IP 的连接不依赖网络邻居发现；局域网广播发现、主机名解析和跨网段浏览受
各自网络配置影响。HTTP 网络播放沿用既有 curl 路径；SFTP、FTP、WebDAV 不在当前
专项验收范围。

## 回归工具与范围

`scripts/board-network-smoke.py` 使用约 20 秒短片，验证目录、指定文件名、硬解帧
推进、ALSA 运行、暂停恢复、8 秒跳转后继续推进及自然片尾。配置从权限 0600 的 JSON
文件读取，报告只包含名称和指标。JSON-RPC 目录读取要求媒体源允许远程访问；测试时
仅添加临时源，并在收尾删除，未放宽 Kodi 访问检查。

配置格式（使用自己的测试共享，凭据文件不要加入源码仓库）：

```json
{"sources":[{"name":"nas-test","directory":"smb://server/share/","file":"smb://server/share/clip.mkv","expected_labels":["clip.mkv"]}]}
```

```sh
chmod 600 /root/network-sources.json
LD_LIBRARY_PATH=/opt/hisielec/lib PYTHONHOME=/opt/hisielec \
  /opt/hisielec/bin/python3.11 board-network-smoke.py /root/network-sources.json --output /root/network-result.json
```

测试可使用隔离的临时 [Samba](https://www.samba.org/) 共享和
[UNFS3](https://github.com/unfs3/unfs3) 导出；SMB 共享可绑定回环地址，NFS 数据经
SSH 回环转发到主机只读导出。这类测试验证客户端链路，不作为真实 NAS、吞吐、4K
大码率、整片稳定性或物理音画同步的验收。

## 当前实现与限制

- Kodi 设置中出现 SMB、NFS 分类，CMake 明确启用两项客户端；完整 `ldd -r` 无缺库、
  未解析符号或版本警告，安装包 ABI 检查通过。
- SMB 账号认证（协商 SMB2_10/SMB3_11）、SMB 匿名及 NFSv3 读取含中文文件名的目录与
  短片、暂停恢复、seek 后帧推进与自然 EOF 已支持；强制仅 SMB2 的服务器也可播放。
- 关闭 SMB/NFS 测试服务时新目录访问失败；恢复服务后同一 Kodi 进程重新读取目录
  成功，无需重启 Kodi。这是显式关闭/重启服务测试，不替代丢包、长断网或播放中
  断线恢复测试。
- 测试未安装或启用文件服务器；真实 NAS、自动发现、NFSv4、域/Kerberos 认证、
  SMB 加密、大码率及整片稳定性仍需按实际环境验收。
