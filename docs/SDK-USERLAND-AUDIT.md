# SDK 用户态优先：首次兼容性审计

日期：2026-10-30。状态：审计已开展；Kodi源码已获取，未构建Kodi界面或原生硬解后端。

## 已核实环境

| 对象 | 实测结果 |
|---|---|
| 当前测试板 | Linux6.12，Debian9/stretch，glibc2.24 |
| SDK rootbox / GCC5目标sysroot | glibc2.22，AArch64 |
| 板端libMali | ELF64/AArch64；所需版本符号GLIBC_2.17；依赖pthread/m/dl/rt/c |
| SDK libhi_msp/libhi_common | ELF64/AArch64；所需版本符号GLIBC_2.17；DT_NEEDED为libc |
| GCC12默认C++17探针 | 编译成功，直接需要GLIBC_2.34，不兼容上述两套用户态 |
| GCC12附带libstdc++ | 需要符号版本最高GLIBC_2.36，不能直接复制到旧系统 |
| GCC12直接切SDK sysroot | 编译失败：工具链include-fixed/pthread.h依赖旧sysroot没有的bits/types/struct_timespec.h；不是可用的兼容工具链 |
| SDK GCC5编译的libc探针 | 板端运行退出0：build-glibc=2.22 runtime-glibc=2.24 |

GLIBC版本符号只是必要条件，还要检查完整依赖、动态加载、ioctl、TLS与实际硬件调用；不能根据libMali只要求2.17就宣称现代用户态全部兼容。SDK探针通过只证明该C程序可在当前板端运行，不能证明Kodi或C++17可用。

## Kodi 验证基线

- 上游：https://github.com/xbmc/xbmc.git
- 标签：21.3-Omega；提交：`a3a448d26b8d560a65655dab2cd122994dc4e146`。
- 源码检出：`~/histb/build/hisielec/sources/kodi`，当前不在此树修改代码。
- 选择目的：明确的21.x发布标签和C++17验证基线，不以此声称最新版本或已获得长期安全维护。
- 此源码的FFmpeg配方为6.0.1，SHA512记录在`tools/depends/target/ffmpeg/FFMPEG-VERSION`。只检查配方，尚未下载/构建FFmpeg。
- 此分支GBM平台要求GBM/LibDRM/LibInput/Xkbcommon/UDEV/LibDisplayInfo，GLES还要求EGL；不能直接用板端fbdev libMali满足这些平台接口。

## 下一步构建决策

优先准备现代GCC/C++17、但以glibc2.22为目标的完整AArch64工具链（含匹配头文件、启动文件、libgcc、libstdc++），以同时覆盖SDK2.22及当前板端2.24。采用可锁定的工具链构建配方，先验证最小C++17、线程、dlopen和EGL探针，再构建Kodi依赖。该工具链目前尚未建立。

不要通过替换系统libc、全局LD_LIBRARY_PATH、混用两套动态加载器、复制GCC12默认libstdc++、或只掩盖版本检查来推进。若glibc2.22目标工具链不能满足所选Kodi依赖，先定位具体依赖；保留当前系统，重新评估独立用户态前缀或版本组合，而不是立即更换rootfs。

图形阶段在独立prefix输出，暂不安装自启动服务、不替换Qt、EmuELEC或现有媒体程序。Kodi音频/解封装沿用选定版本依赖，既有FFmpeg3.2试播仅作为硬件调用参考。

## 已增加工具与记录

- `scripts/audit-elf.py`：只调用readelf，不执行ELF；记录class/machine、DT_NEEDED、所需GLIBC/GLIBCXX/CXXABI版本和SHA256，区分所需版本与库自己提供的版本。
- `scripts/cxx17-probe.cpp`：C++17 optional/string_view/iostream编译及运行探针源码。
- `sources.lock.json`：仅锁实际观察到的Kodi提交，明确Buildroot后置、兼容工具链未就绪、FFmpeg尚未构建。
- 原始日志与二进制：`~/histb/build/hisielec/audit/`，包括`board-environment.txt`、`elf-audit.json`、`cxx-runtime-libraries.json`、`cxx17-old-sysroot-build.log`、`sdk-libc-probe-board.log`、`kodi-fetch.log`。大文件和目标库不写入项目源码目录。
- 板端仅增加独立的`/root/histb612-audio-test/hisielec-sdk-libc-probe`并运行；未改系统库、驱动、启动服务、媒体文件或闪存分区。

## 当前完成/待做

完成：路线调整、环境区分、核心ELF静态审计、两个现代工具链兼容性反例、SDK C探针实机验证、Kodi固定源码获取。

待做：建立兼容C++17工具链，补齐依赖闭包与EGL运行验证；再实现Kodi HiSTB窗口后端。Kodi整体编译、首页显示、Kodi原生VDEC/VPSS/WIN、音画同步和发布镜像均未完成。
