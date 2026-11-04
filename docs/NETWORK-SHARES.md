# Kodi SMB / NFS 网络共享

2026-11-04：为Debian 12版Kodi启用内置SMB和NFS客户端，继续使用原生海思视频后端与ALSA输出。
此功能读取NAS或电脑共享，不会让盒子作为文件服务器开机运行。

## 构建与安装

`build-kodi.sh` 默认开启 `ENABLE_SMBCLIENT`、`ENABLE_NFS`，关闭内部NFS依赖构建，
调用 `prepare-bookworm-network.sh` 从Debian bookworm及bookworm-security签名仓库提取ARM64头文件和链接库。
依赖视图在外部构建目录 `bookworm/network-deps/`；`manifest.json`记录下载包版本和SHA256，
重复构建核对缓存包哈希。显式刷新：

```sh
HISIELEC_REFRESH_NETWORK_DEPS=1 bash scripts/prepare-bookworm-network.sh
bash scripts/build-kodi.sh
python3 scripts/package-bookworm-bundle.py
```

宿主机需要APT、dpkg-deb、可验证bookworm仓库的Debian archive keyring。
默认优先使用外部构建目录 `debian-archive-keyring.gpg`，否则使用宿主机系统keyring；
可用 `HISIELEC_DEBIAN_KEYRING` 指定现有可信keyring，不关闭仓库签名校验。
APT索引、包缓存和ARM64依赖均放在构建目录，不向宿主机安装ARM64包。

本轮构建视图：libsmbclient 4.17.12（Debian包 `2:4.17.12+dfsg-0+deb12u4`），
libnfs 4.0.0（Debian包 `4.0.0-1+deb12u1`）。运行库由Debian管理，允许安装对应发行版的后续安全修订。

板端新增/明确要求 `libsmbclient`、`libnfs13`、`libstdc++6`、`libgcc-s1`、`libatomic1`。
部署脚本 `--install-deps` 自动安装，直接安装脚本检查缺失包后退出。
不再在安装包中保留旧SDK的libstdc++/libgcc/libatomic副本，避免覆盖Samba/ICU等系统库的依赖。
交叉链接允许共享库的传递符号由Debian 12解析，Kodi自身未定义符号仍受链接器检查；
板端以完整 `ldd -r` 检查动态库与符号闭包，另运行网络播放回归。
打包清单记录网络构建依赖，且拒绝未链接SMB/NFS的旧Kodi程序。

## 使用入口

在Kodi的 **视频 → 文件 → 添加视频 → 浏览 → 添加网络位置** 中选择SMB或NFS，
填写服务器地址及共享路径。SMB按服务器要求填写用户名、密码；NFS按服务器导出权限访问。
共享加入媒体源后即可浏览、入库或播放，HisiELEC的Wi-Fi设置仍负责网络接口配置。

Kodi **设置 → 服务 → SMB客户端 / NFS** 提供协议选项，必要时提高设置级别。
新安装默认SMB最低版本2、最高版本3，旧版安全认证关闭；NFS默认版本3。
已有用户设置不会因普通升级而整体覆盖。SMB1可由Kodi原有选项单独选择，本轮不作为默认或验收范围。
NFSv4选项保留，路径与NAS的v4伪根配置有关，本轮需要另行真实服务器验收。

直接填写IP的连接不依赖网络邻居发现；局域网广播发现、主机名解析和跨网段浏览受各自网络配置影响，
不能用一次直接IP访问成功代替发现功能验收。
HTTP网络播放仍沿用既有curl路径；本轮未增加SFTP、FTP、WebDAV的专项验收结论。

## 回归工具与范围

`scripts/board-network-smoke.py` 使用约20秒短片，验证目录、指定文件名、硬解帧推进、ALSA运行、
暂停恢复、8秒跳转后继续推进及自然片尾。配置从权限0600的JSON文件读取，报告只包含名称和指标。
JSON-RPC目录读取要求媒体源允许远程访问；测试时仅添加临时源，并在收尾删除，未放宽Kodi访问检查。

配置格式（使用自己的测试共享，凭据文件不要加入源码仓库）：

```json
{"sources":[{"name":"nas-test","directory":"smb://server/share/","file":"smb://server/share/clip.mkv","expected_labels":["clip.mkv"]}]}
```

```sh
chmod 600 /root/network-sources.json
LD_LIBRARY_PATH=/opt/hisielec/lib PYTHONHOME=/opt/hisielec \
  /opt/hisielec/bin/python3.11 board-network-smoke.py /root/network-sources.json --output /root/network-result.json
```

测试中使用隔离的临时[Samba](https://www.samba.org/)共享和[UNFS3](https://github.com/unfs3/unfs3)导出。
SMB共享绑定盒子回环地址，NFS数据经SSH回环转发至主机的只读导出；这验证客户端链路，
不作为真实NAS、有线/无线吞吐、4K大码率、整片稳定性或物理音画同步的验收。


## 本轮板端结果

- Kodi服务中已出现SMB、NFS设置分类，CMake明确启用两项客户端；完整 `ldd -r` 无缺库、未解析符号或版本警告。安装包ABI检查通过。
- SMB匿名、SMB账号认证、NFSv3均读取了含中文文件名的目录并播放中文命名的H.264短片；暂停恢复、8秒seek后的时钟/原生WIN帧推进及自然EOF通过。三轮分别记录189、192、189个原生队列帧，ALSA均为RUNNING；seek重建通道会重置计数，数值不是整片累计帧数。
- 强制临时SMB服务器仅支持SMB2后，认证播放20.65秒自然结束，原生486帧、ALSA运行；服务端确认SMB2_10及HMAC-SHA256签名。此前Kodi会话确认协商SMB3_11。
- 关闭SMB/NFS测试服务时，新目录访问均失败；恢复服务后，同一Kodi进程重新读取目录成功，无需重启Kodi。此测试是显式关闭/重启服务，不替代丢包、长断网或播放中断线恢复测试。
- 临时源、测试账号/密码缓存、服务、RPC测试用户与SSH端口转发已清理，未安装或启用文件服务器。仅保留正式客户端包、升级备份和测试记录。
- 清理后本地20秒H.264回归通过：22.0秒自然结束、原生488帧、ALSA运行；Kodi active、NRestarts=0。

证据位于外部构建目录 `network-protocols/`：`result.json`、各播放结果、SMB会话信息、恢复日志及 `runtime-linkage.log`。代码未修改内核、GPU或硬解驱动，未写入启动分区。真实NAS、自动发现、NFSv4、域/Kerberos认证、SMB加密、大码率及整片测试继续保留待验收。
