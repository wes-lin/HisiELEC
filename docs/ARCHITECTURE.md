# 架构及接口边界

> 2026-10-30路线修订：SDK/厂商用户态验证优先，Buildroot镜像后置。当前测试板实际为Debian9/glibc2.24并加载厂商库；SDK rootbox为glibc2.22。以下Buildroot结构保留为后续目标，M1先使用独立输出与依赖前缀，详见[首次兼容性审计](SDK-USERLAND-AUDIT.md)。

## 系统分层

```text
遥控器 / Kodi 皮肤 / 媒体库 / 网络来源
                  │
        Kodi VideoPlayer / 主时钟
          ┌───────┴─────────┐
          │                 │
     视频压缩包          音频解码/AudioEngine
          │                 │
   HiSTB codec/buffer       ALSA
          │                 │
      VDEC → VPSS → WIN    AO/HDMI PCM
                     │
Kodi renderer ── 呈现/矩形/时间戳
                     │
Kodi GUI/字幕 → GLES/EGL → Mali/HIFB → 显示合成/HDMI
```

GUI、音频和视频都由一个受管 Kodi 会话协调。原生后端直接集成到 Kodi 进程，首选不依赖外部播放进程。现有 container-* 工具保留为驱动诊断参考。

## Buildroot 与目录规划

以下为后续创建的目标结构，目前未生成可执行配方：

```text
HisiELEC/
  README.md
  docs/
  external/                    # br2-external
    external.desc
    external.mk
    Config.in
    configs/hisielec_mv200_defconfig
    board/hisilicon/hi3798mv200/
      linux.config             # 基础配置 + 独立功能片段
      dts/
      rootfs-overlay/
      post-build.sh
      post-image.sh
      genimage.cfg             # 必须先核验实际启动/分区约束
    package/
      histb-platform/          # SYS/display初始化与退出
      histb-media/             # 按新内核重编的厂商模块及用户态库
      histb-mali/              # libMali、EGL/GLES provider及头文件
      hisielec-runtime/        # 服务、数据目录、诊断与恢复
    patches/
      linux/
      kodi/                    # windowing、codec、renderer分开维护
  sources.lock                 # M0后创建，包含真实版本/提交/校验值
  scripts/                     # 后续引导、构建、验证与打包入口
```

下载缓存、源码检出、build、镜像、设备日志放到工作树外，以环境变量指定输出根；不将工具链和成品镜像提交到 Git。Buildroot 自带 Kodi 包作为依赖/构建配方基础，海思平台选择和构建参数需要小范围补丁或 external 扩展，不能直接勾选 GBM 代替 HiSTB。

初期系统选择 systemd + udev、glibc、动态链接、ALSA；不引入桌面、PulseAudio/PipeWire。先有线 DHCP、SSH 调试，再增加面向电视的网络设置。旧内核 ko 不复制到6.12，所有模块与准确 kernel config、Module.symvers、源码提交一起构建记录。

## Kodi 图形适配

设计名：WinSystemHiSTB / EGL HiSTB。在冻结的 Kodi 分支上对照其真实窗口接口落地，提供原生 fbdev window、EGL display/surface/context、GLES能力检测、vsync及输入集成。

- 参考既有 EmuELEC Mali fbdev 和当前 Qt/EGL 生命周期；SDL 补丁本身不是 Kodi 窗口后端。
- Mali-450 已验证 GLES2，目标 Kodi 版本的着色器、纹理格式、EGL扩展要求需实测，不能推定满足全部功能。
- 避免把 Kodi GBM/DRM 模块假装成 fbdev；当前不是标准 DRM/KMS 平台。
- 1280x720 GUI作为最初性能基线，视频可以保持1080p；GUI输出模式不硬编码到不可切换的SDK初始化函数。
- 图形初始化和故障退出要恢复 fb/VT/显示状态，避免和原 Qt/EmulationStation/display-keeper争用。

## 原生海思视频适配

设计名：DVDVideoCodecHiSTB、VideoBufferHiSTB、RendererHiSTB。实际注册点、格式标识与调用签名随选定 Kodi 分支确认；不预设为可独立安装的二进制插件。

codec：接收 Kodi 的压缩视频包，处理容器格式到ES的转换、背压、序列头、分辨率变化、drain、flush与reset。FFmpeg使用所选Kodi/Buildroot兼容版本，不把试播依赖的FFmpeg3.2 ABI引入Kodi进程。

buffer：封装真实海思帧/队列引用与PTS，明确每次Acquire/Release对应关系、缓冲池上限及线程退出次序。Seek后旧代帧不得回流。不能只制造带PTS的空VideoPicture宣称完成呈现。

renderer：负责呈现时间、丢帧、矩形、裁剪、纵横比及WIN资源。首轮技术关卡必须确认现有VDEC→VPSS→WIN自动队列能否受Kodi主时钟控制；若不能，评估用户取帧/送帧接口或原生外置视频层适配，并记录接口证据，不用两个时钟互相追赶来掩盖问题。

音频：由 Kodi AudioEngine + ALSA 输出，先48kHz立体声。复用现有AO/ALSA暂停成果，验证延迟、排空和实际暂停语义；不沿用试播程序固定0.25增益，避免Kodi音量与后端音量重复缩放。

字幕与GUI：由Kodi绘制在图形层。优先评估HIFB像素alpha和层顺序；黑色色键只作受控验证起点，需验证纯黑UI、抗锯齿、半透明菜单与字幕描边。若像素alpha不可用，应明确色键方案的视觉约束。截取fb不能证明底层视频正确合成。

## 系统与更新

启动顺序：内核/设备 → MMZ/common → display/audio/video/GPU依赖 → 平台初始化与设备就绪检查 → Kodi。启动失败保留SSH/恢复终端，设置有限次数重启，不形成无限重启环。模块不可卸载时以受控重启恢复，不能把rmmod当成既有可用能力。

开发阶段使用独立可写rootfs、手动启动Kodi，保留当前调试环境。发布阶段目标为只读系统镜像（优先评估SquashFS）+ 可写/storage + /run临时状态，Kodi userdata、缓存、插件数据和诊断明确映射到/storage。用户媒体挂载与系统数据分离；当前TF测试卡继续只读，不能直接转为/storage。

升级采用整包版本与兼容性检查，打包内核/模块/系统、manifest、哈希和恢复说明。现有eMMC布局和启动器是否支持A/B尚未证明；先设计可恢复的离线升级及配置备份，A/B作为后续专项，不默认已有原子回滚。不得覆盖已知可用镜像或沿用其他系统分区XML。
