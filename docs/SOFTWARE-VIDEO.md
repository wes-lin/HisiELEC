# GLES 软件视频颜色修复

## 复现文件与路径

TF 卡的 `food.mp4` 为 2304×1440、29.970 fps、H.264 High Level 5.0、
8 bit YUV420P，时长约 119.5 秒，音轨为 AAC LC 双声道 44.1 kHz。
没有 HDR/PQ/BT.2020 元数据。这一尺寸超出当前 HiSTB H.264 原生后端的
1920×1080 接入限制，Kodi 使用 `ff-h264` 软件解码和 GLES 渲染。

该文件原先出现严重偏红和大块红色色块。此次没有放宽硬解限制或修改内核。

## 证据与修复

- 截获板端第一个解码帧的 Y、U、V 上传数据，与主机 FFmpeg 解码结果三个平面
  逐字节相同；不能将这次偏色归因为输入文件损坏或 CPU 解码输出错误。
- 单独的纹理尺寸、YUV 三平面、采样器绑定及颜色矩阵检查未发现异常。
- 在每次软件视频 draw 后等待 GPU 完成，色块消失；仅首次 draw 等待仍会复现。
  证据指向 Mali fbdev 软件视频绘制的异步完成与资源复用问题，尚未定位到闭源
  驱动内部的具体原因。

`patches/kodi/0008-histb-software-video-draw-sync.patch` 在
`LinuxRendererGLES.cpp` 的单次绘制和 FBO 绘制路径加入 `glFinish()`，
只对 `histb` 平台编译生效。原生 VDEC/WIN 渲染器不经过此路径。
该等待会串行化软件视频 GPU 绘制，不能据此宣称任意高分辨率软件解码都流畅。

## 正式版本验证（2026-11-05）

正式 Kodi 已构建并部署，诊断用 `LD_PRELOAD` 与 systemd 临时配置均已移除。
暂停抓图中没有原先的红色色块。排除顶部暂停 OSD 后，与相邻时间的 BT.709
参考解码图对齐比较，RGB 平均绝对误差约 1.91/255，PSNR 约 41.62 dB。
这些数值只描述此帧 framebuffer 的颜色接近程度，不替代整片性能和电视观感验收。

实测日志与参考图位于 `~/histb/build/hisielec/food-probe/`：
`final-reference-comparison.json`、`food-final-pause.png`、
`final-reference-best.png`、`final-playback.log`。
整段播放在 124.96 秒内自然结束，采样中的媒体时间最高 118.29 秒，
解码器始终报告 `ff-h264`，ALSA 观察到 RUNNING；本轮无需重启 Kodi。
用户已现场确认“颜色正常，播放也正常”。

随后同一 Kodi 进程播放 `qt-audio-test-20s.mkv`，21.9 秒自然结束，
WIN 成功入队 488 帧、ALSA 观察到 RUNNING；证明本轮原生 H.264 播放回归通过。
服务保持 active、NRestarts=0，测试结束活动播放器为空。
