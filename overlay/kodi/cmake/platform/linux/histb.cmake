list(APPEND PLATFORM_REQUIRED_DEPS EGL OpenGLES LibInput Xkbcommon UDEV)
set(HISTB_VIDEO_ROOT "" CACHE PATH "Directory containing libhisielec-video.so")
set(HISTB_VIDEO_INCLUDE "" CACHE PATH "Directory containing histb-video.h")
if(NOT EXISTS "${HISTB_VIDEO_ROOT}/libhisielec-video.so" OR
   NOT EXISTS "${HISTB_VIDEO_INCLUDE}/histb-video.h")
  message(FATAL_ERROR "Build the HiSTB native video shim and set HISTB_VIDEO_ROOT/HISTB_VIDEO_INCLUDE")
endif()
include_directories(SYSTEM "${HISTB_VIDEO_INCLUDE}")
list(APPEND DEPLIBS "${HISTB_VIDEO_ROOT}/libhisielec-video.so")
