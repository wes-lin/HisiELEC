#!/bin/bash
# Source this file; all dependencies and outputs stay outside the project.
HISIELEC_ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
HISIELEC_WORK=${HISIELEC_WORK:-$(dirname "$HISIELEC_ROOT")/build/hisielec}
HISIELEC_SDK=${HISIELEC_SDK:-$(dirname "$HISIELEC_ROOT")/HiSTBLinuxV100R005C00SPC060-6.12}
HISIELEC_TC_BASE="$HISIELEC_WORK/toolchains/gcc-arm-8.3-2019.03-x86_64-aarch64-linux-gnu"
HISIELEC_TC="$HISIELEC_WORK/sdk-toolchain"
HISIELEC_HOST="$HISIELEC_WORK/host/usr"
export HISIELEC_ROOT HISIELEC_WORK HISIELEC_SDK HISIELEC_TC HISIELEC_TC_BASE HISIELEC_HOST
export PATH="$HISIELEC_HOST/bin:$HISIELEC_TC/bin:$PATH"
export LD_LIBRARY_PATH="$HISIELEC_HOST/lib/x86_64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
export AUTOM4TE="$HISIELEC_HOST/bin/autom4te"
export autom4te_perllibdir="$HISIELEC_HOST/share/autoconf"
export AC_MACRODIR="$HISIELEC_HOST/share/autoconf"
export AUTOM4TE_CFG="$HISIELEC_HOST/share/autoconf/autom4te.cfg"
export AUTOMAKE_LIBDIR="$HISIELEC_HOST/share/automake-1.16"
export automake_perllibdir="$HISIELEC_HOST/share/automake-1.16"
export ACLOCAL_PATH="$HISIELEC_HOST/share/aclocal"
export trailer_m4="$HISIELEC_HOST/share/autoconf/autoconf/trailer.m4"
export CMAKE_PREFIX_PATH="$HISIELEC_HOST${CMAKE_PREFIX_PATH:+:$CMAKE_PREFIX_PATH}"

export HISIELEC_HOST_CMAKE="$HISIELEC_WORK/host-cmake/cmake/data/bin/cmake"
