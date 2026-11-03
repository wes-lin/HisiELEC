# Kodi 原型实机记录（2026-10-30）

> 当前基线变更（2026-11-03）：测试板已重装 Debian 12，后续状态见 [Debian 12 接入记录](DEBIAN12.md)。下文 Debian 9 的通过项目不自动视为 Debian 12 通过。

这是一套独立安装的用户态原型，不是可刷写的HisiELEC系统镜像。

## 已取得的证据

- Kodi 21.3 Omega从固定源码编译，包含自建FFmpeg6.0.1及HiSTB窗口、codec、renderer。
- 使用Arm GCC8.3和SDK glibc2.22编译视图，完整包78个ELF的GLIBC版本需求均不高于2.22。
- 实际测试环境为原有Debian9/glibc2.24 + Linux6.12 + 厂商显示、音视频与Mali驱动。纯SDK rootfs未验证。
- Kodi成功创建1280×720 EGL窗口；日志的GL_RENDERER为Mali-450 MP。
- 抓取framebuffer得到完整Estuary首页，文字、图标、背景正常。
- JSON-RPC loopback服务可查询首页、音量、播放器状态并打开TF文件。
- H.264文件`qt-audio-test-20s.mkv`持续经海思VDEC/VPSS/WIN处理。两次WIN采样的成功入队数由226增至502，显示PTS由约6.64秒增至13.78秒；随后自然结束，活动播放器列表为空。
- 视频解码日志持续超过840个VPSS输出帧。VPSS当前会输出隔行处理后的双倍帧率，这不是源文件帧数。
- AAC被Kodi解码，ALSA PCM状态为RUNNING，48kHz、双声道、S16，音量25%。这证明音频提交链路运行，不替代本次HDMI实际听感验收。
- 原有native C诊断器在相同shim上完成5秒H.264：127个压缩包、254个VPSS输出，排空和清理返回0。

## 未通过与待验收

- 在同一个Kodi会话中从H.264切换到HEVC Main10原片后，板端SSH连接断开，新连接在认证前关闭。尚未取回故障时的内核与Kodi日志，不能断言具体原因；Main10不能标记为Kodi通过。
- Main10的native诊断和旧播放器已通过，不代表新Kodi线程、缓冲和组合场景已通过。
- 暂停、seek、字幕、长时间与重复切换测试尚未完成。本轮自动化在Main10后因板端失联中止。
- framebuffer截图只包含GUI平面，视频由独立WIN平面输出，不能用该截图判断视频黑屏。
- HDMI现场画面、音频及口型同步尚待本轮实机观感确认。
- 尚无输入设备节点，因此未验收红外遥控器；可用`kodi-control`控制原型。
- 固定既有HDMI模式，尚未实现刷新率切换、4K/HDR、音频直通、网络媒体和开机自启动。

## 本轮修复

1. 给HiSTB平台补齐Kodi GLES视频、字幕渲染对象。
2. 厂商Mali没有SONAME，EGL改为按库名链接，消除DT_NEEDED中的构建机绝对路径。
3. 目标包补齐libatomic，保留Mali/EGL/GLES符号链接，避免同库多个副本被重复加载。
4. HiSTB注册定义改到PlatformLinux编译单元，避免被上游ArchSetup覆盖。
5. Kodi会保留当前和上一帧；将允许引用数由2改为4，解决渲染队列耗尽后只显示首帧的问题。
6. 预置settings添加resolutions节点，避免Kodi丢弃初次配置；数据、日志、库、模块均保留在独立目录。

## 产物

本机：`~/histb/build/hisielec/`

- `artifacts/kodi-home.png`：实机GUI截图。
- `logs/kodi-board-smoke.log`：H.264成功进展及Main10中止记录，不能整体判为PASS。
- `logs/dedup-smoke.log`：native H.264排空/清理记录。
- `audit/package-sdk222-abi.json`：完整包ABI审计。
- `package/root/histb612-audio-test/hisielec-prototype/`：完整目标目录。

板端：`/root/histb612-audio-test/hisielec-prototype/`，每轮运行日志位于`trial.*`。原型尚未设置开机自启动；重启后先恢复已验证的显示驱动环境，再运行`start-kodi.sh`。

## 2026-11-01 复测（持续更新）

板子已重启，恢复相同6.12内核、192MiB MMZ池、已验证显示和手工加载的音视频/GPU模块。TF仍以ro,noload挂载。本轮未修改Kodi程序或驱动。

- 在新Kodi会话中直接打开Tiger Main10原片，确认VDEC/WIN为1920×1036、10-bit，AC3 5.1由Kodi解码为48kHz双声道PCM。
- 暂停时Kodi时间保持23.794秒；恢复后曾观测Kodi时间到34.755秒，而WIN仍停在PTS约21.042秒。停止返回成功，会话清理状态0，SSH未中断。
- 再次打开后执行seek，视频时间和WIN帧继续推进；用户先反馈“有画面但是卡住了”，随后反馈“继续播放了”。这只能说明存在卡顿后恢复，不能判为流畅或同步通过。
- 第三轮使用独立Kodi会话，不插入暂停/seek，10秒间隔采样中，播放时间约11.97→84秒，WIN时间戳和成功入队持续增长，ALSA为RUNNING。现场用户反馈“没有声音”，因此音频物理输出未通过。
- HDMI音频状态显示I2S/L-PCM、48kHz、2声道、16bit，AudioEnable=YES、AudioMute=NO；sound0为HDMI0 start、mute off、0dB。Kodi音量25%，已临时调为60%进一步确认；尚不能断言音量就是原因。

本轮原始日志：`~/histb/build/hisielec/logs/20261101/`。内核dmesg和Kodi日志实时经SSH回传，避免故障后仅依赖板端未落盘文件。本轮尚未复现上次失联；失联原因仍未解决。


复测收尾：现场用户确认调到60%后“有声音但是感觉画面卡顿”。连续播放轮由180秒外部超时结束，硬解会话清理状态0，SSH仍可用。最终统计：sent=4226、received=4021、presented=2686；最后解码日志推进到约165秒。接收帧约为24fps，送显约为16fps，提示需重点检查Kodi渲染调度、丢帧与WIN排队节奏；不能仅据计数确定根因。实际声音已确认，画面流畅性未通过。本轮没有复现板端失联。


## 2026-11-01 卡顿定位及修复

对照同一文件、同一内核和驱动，仅更改Kodi后端：

- 原实现：连续轮received=4021、presented=2686，约三分之一输出没有被送显。时序日志中有100～300ms乃至433ms的调度间隙，待显示帧迟到后被Kodi跳过。
- 提交路径耗时采样：1738次present调用，busy=0，累计35861微秒，最大461微秒，排除该轮因WIN拒收或提交调用长时间阻塞导致掉帧的解释。
- 异步供包/取帧修正：HEVC有超过16个未匹配输出的压缩包在途时，没有输出返回VC_NONE，让Kodi继续轮询硬件；不足该水位才返回VC_BUFFER请求输入。成功供包和取帧计数在seek/reset时同时清零。该水位用于异步背压，并不新增硬件帧缓冲。
- 修正后同文件：WIN成功入队531→781→1030→1278，与媒体时间21.792→32.188→42.597→53.000秒对应，恢复约24fps。该轮最终received=1667、presented=1663（99.76%），清理状态0。用户确认“明显流畅，声音基本同步”。
- 暂停回归另发现重复状态控制：Kodi速度恢复1而WIN仍为Pause，seek后也未推进。取消codec SetSpeed对WIN的第二套暂停控制，暂停由Kodi时钟及帧提交统一负责；WIN排空小队列后保持最后画面，reset明确解除硬件暂停。

旧版回归脚本只断言RPC速度与播放器状态，曾输出PASS但WIN仍Pause，该结果不作为暂停通过证据。最终回归增加WIN Run状态和seek后队列增长断言，结果另行记录。


最终回归通过（`logs/20261101/final-regression.log`）：Main10暂停3秒时间保持不变，恢复后WIN为Run；seek后WIN为Run，4秒入队474→572；H.264正常推进并自然结束；随后再次打开Main10，WIN为Run并成功入队198帧，停止和清理返回0。没有再次失联。程序已退出，恢复原framebuffer/控制台状态。

本轮代码改动限于HisiELEC：`VideoHiSTB.h/.cpp`的异步在途计数、取帧返回值及暂停所有权，以及`native/histb-video.c`的提交耗时统计。SDK和内核源码未修改。日志采集、RPC详细日志已经或将在收尾时关闭，保持独立测试目录。

## 2026-11-01 “抓特务”4K HDR原片测试

文件：`抓特务..I.Know.Who.You.Are.2026.2160p.WEB-DL.H.265.HDR.DDP5.1.2Audios-PandaQT.mkv`。

实际探测为3840×1616、24fps、HEVC Main10、BT.2020/PQ（HDR），片长约2小时21分；含AAC双声道和默认E-AC3 5.1音轨。

当前HiSTB原型codec明确限制1920×1080，故该文件回退到`ff-hevc`软件解码，日志显示HDR passthrough off。默认E-AC3由Kodi解码并提交48kHz双声道PCM。Kodi进程采样CPU约381%、RSS约549MiB。现场用户确认“有画面和声音，但卡顿明显”。不能作为4K硬解或HDR输出通过；4K硬解接入及HDR输出仍未实现/验证。本轮未改动任何codec或驱动来强行开启4K。

短时测试后执行Stop和Application.Quit，SSH仍正常。日志为`logs/20261101/zhua-tewu-probe.log`、`zhua-tewu-kodi.log`和`zhua-tewu-launch.log`。


## 2026-11-01 UHD硬解与256MiB媒体池

- 新增保留旧ABI的`histb_video_open_sized`，UHD HEVC采用4096×2160解码能力档位；H.264仍限1080p。HEVC在途包水位为1080p的16、UHD的64，并在reset清零。
- 192MiB池下虽能输出4K帧，但出现CMA大块分配失败及明显视频落后，不能通过。VPSS输出尺寸设置会被WIN协商覆盖，实际WIN帧仍是3840×1616 NV21TILECMP；不宣称已将VPSS输出限制成1920×808。
- `prepare-cma-variant.py`仅修改既有FIP所附DTB中的MMZ size，保留Image和BL31。256MiB FIP为13180069字节，SHA256 `6dfe59ece6bf392c57a59c3fc4eb989f2154dffb751a39b94b3ecde1170f2820`。
- 用户明确同意写入并重启。已写入eMMC p6，精确长度回读哈希一致；启动日志确认0x28000000..0x37ffffff为256MiB媒体池。原32MiB p6备份SHA256 `73980dcf6529234cf3b696fc140935ef54a4c3a03dd900b7f576c43a5b4e3c83`，本机和板端均保存。
- 在256MiB池下，3840×1616/24fps/10-bit VDEC与WIN持续推进；初次快照播放约7.9秒，WIN已成功入队199帧、实际解码23.25fps、Kodi CPU约13.3%。复播60.68秒时成功入队1461帧，CMA空闲78744KiB。现场用户确认“画面流畅，但颜色或亮度异常”。
- 当前物理输出仍为1080p60 SDR（BT.709），GUI虚拟尺寸1280×720，并非4K HDMI或HDR直通。电视EDID不支持HDR10/HLG/BT.2020。
- E-AC3由Kodi解码后输出48kHz双声道PCM。HDR转SDR颜色/亮度未通过；XDR查询为source=HDR10、output=SDR、engine=HDR10，帧无Mastering/Content亮度元数据，transfer=16；PQ proc显示PQ Bin Load failure。不能在没有进一步证据时把这些单独认定为根因。
- UHD暂停/恢复、seek及切换回1080p的状态/帧推进断言通过，但seek出现旧帧释放错误（VDEC/VPSS release），因此不标记为无告警控制流程通过。
- 新shim在UHD分配前检查设备树MMZ size，低于256MiB拒绝UHD硬解，避免再次在已知不足的池上重试分配；Kodi仍可能软件回退。

原始证据在`logs/20261101/cma256-*`和`hdr-query-*`；启动镜像及回退备份在`uhd-cma256/`。这些实验没有修改SDK/内核源码，只有HisiELEC原型及独立FIP产物变化。

### 2026-11-04：HisiELEC 网络设置与板端温度

设置入口统一为 HisiELEC，复用 LibreELEC 原图标、窗口控件及媒体资源并保留上游许可证。
无线高级配置支持按热点保存 DHCP/静态 IPv4、掩码、网关和最多3个 DNS。
静态配置、无线绑定 ping、服务重启保持、DHCP 自定义 DNS和恢复原 DHCP 已上板通过；
有线默认路由及 DNS 保留，当前无线192.168.5.16、有线192.168.5.28。
本轮只提供无线地址编辑，有线 ifupdown 地址编辑与 IPv6 尚未实现；整机重启持久化未新增验收。
本地地址校验4项测试通过，增量安装重复执行通过。配置入口英文截图已验收，中英文77键一致性通过。
Kodi 已通过温度格式转换调用 /usr/local/sbin/hisilicon-temperature，CPU 温度实测69～71°C；
没有将 CPU 读数冒充独立 GPU 温度。代码和安装包默认配置均已接入，现板端已启用。
证据与操作路径见 [系统设置](SYSTEM-SETTINGS.md)。
