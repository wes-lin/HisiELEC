# SDK 用户态优先：首次兼容性审计

日期：2026-10-30。状态：审计已开展；Kodi 源码已获取，未构建 Kodi 界面或原生硬解后端。

## 已核实环境

| 对象                            | 实测结果                                                                                                          |
| ------------------------------- | ----------------------------------------------------------------------------------------------------------------- |
| 当前测试板                      | Linux6.12，Debian9/stretch，glibc2.24                                                                             |
| SDK rootbox / GCC5 目标 sysroot | glibc2.22，AArch64                                                                                                |
| 板端 libMali                    | ELF64/AArch64；所需版本符号 GLIBC_2.17；依赖 pthread/m/dl/rt/c                                                    |
| SDK libhi_msp/libhi_common      | ELF64/AArch64；所需版本符号 GLIBC_2.17；DT_NEEDED 为 libc                                                         |
| GCC12 默认 C++17 探针           | 编译成功，直接需要 GLIBC_2.34，不兼容上述两套用户态                                                               |
| GCC12 附带 libstdc++            | 需要符号版本最高 GLIBC_2.36，不能直接复制到旧系统                                                                 |
| GCC12 直接切 SDK sysroot        | 编译失败：工具链 include-fixed/pthread.h 依赖旧 sysroot 没有的 bits/types/struct_timespec.h；不是可用的兼容工具链 |
| SDK GCC5 编译的 libc 探针       | 板端运行退出 0：build-glibc=2.22 runtime-glibc=2.24                                                               |

GLIBC 版本符号只是必要条件，还要检查完整依赖、动态加载、ioctl、TLS 与实际硬件调用；不能根据 libMali 只要求 2.17 就宣称现代用户态全部兼容。SDK 探针通过只证明该 C 程序可在当前板端运行，不能证明 Kodi 或 C++17 可用。

## Kodi 验证基线

- 上游：https://github.com/xbmc/xbmc.git
- 标签：21.3-Omega；提交：`a3a448d26b8d560a65655dab2cd122994dc4e146`。
- 源码检出：`~/histb/build/hisielec/sources/kodi`，当前不在此树修改代码。
- 选择目的：明确的 21.x 发布标签和 C++17 验证基线，不以此声称最新版本或已获得长期安全维护。
- 此源码的 FFmpeg 配方为 6.0.1，SHA512 记录在`tools/depends/target/ffmpeg/FFMPEG-VERSION`。只检查配方，尚未下载/构建 FFmpeg。
- 此分支 GBM 平台要求 GBM/LibDRM/LibInput/Xkbcommon/UDEV/LibDisplayInfo，GLES 还要求 EGL；不能直接用板端 fbdev libMali 满足这些平台接口。

## 下一步构建决策

优先准备现代 GCC/C++17、但以 glibc2.22 为目标的完整 AArch64 工具链（含匹配头文件、启动文件、libgcc、libstdc++），以同时覆盖 SDK2.22 及当前板端 2.24。采用可锁定的工具链构建配方，先验证最小 C++17、线程、dlopen 和 EGL 探针，再构建 Kodi 依赖。该工具链目前尚未建立。

不要通过替换系统 libc、全局 LD_LIBRARY_PATH、混用两套动态加载器、复制 GCC12 默认 libstdc++、或只掩盖版本检查来推进。若 glibc2.22 目标工具链不能满足所选 Kodi 依赖，先定位具体依赖；保留当前系统，重新评估独立用户态前缀或版本组合，而不是立即更换 rootfs。

图形阶段在独立 prefix 输出，暂不安装自启动服务、不替换 Qt、EmuELEC 或现有媒体程序。Kodi 音频/解封装沿用选定版本依赖，既有 FFmpeg3.2 试播仅作为硬件调用参考。

## 已增加工具与记录

- `scripts/audit-elf.py`（已于 2026-11-14 移除）：只调用 readelf，不执行 ELF；记录 class/machine、DT_NEEDED、所需 GLIBC/GLIBCXX/CXXABI 版本和 SHA256，区分所需版本与库自己提供的版本。该脚本已无任何构建或测试引用，当前 ABI 门禁由主链使用的 `scripts/check-runtime-abi.py` 承担；本文保留其审计方法描述。
- `scripts/cxx17-probe.cpp`：C++17 optional/string_view/iostream 编译及运行探针源码。
- `sources.lock.json`：仅锁实际观察到的 Kodi 提交，明确 Buildroot 后置、兼容工具链未就绪、FFmpeg 尚未构建。
- 原始日志与二进制：`~/histb/build/hisielec/audit/`，包括`board-environment.txt`、`elf-audit.json`、`cxx-runtime-libraries.json`、`cxx17-old-sysroot-build.log`、`sdk-libc-probe-board.log`、`kodi-fetch.log`。大文件和目标库不写入项目源码目录。
- 板端仅增加独立的`/root/histb612-audio-test/hisielec-sdk-libc-probe`并运行；未改系统库、驱动、启动服务、媒体文件或闪存分区。

## 当前完成/待做

完成：路线调整、环境区分、核心 ELF 静态审计、两个现代工具链兼容性反例、SDK C 探针实机验证、Kodi 固定源码获取。

待做：建立兼容 C++17 工具链，补齐依赖闭包与 EGL 运行验证；再实现 Kodi HiSTB 窗口后端。Kodi 整体编译、首页显示、Kodi 原生 VDEC/VPSS/WIN、音画同步和发布镜像均未完成。
