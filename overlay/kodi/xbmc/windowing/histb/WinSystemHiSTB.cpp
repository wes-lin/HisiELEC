/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "WinSystemHiSTB.h"
#include "ServiceBroker.h"
#include "cores/VideoPlayer/HiSTB/VideoHiSTB.h"

#include "cores/VideoPlayer/DVDCodecs/DVDFactoryCodec.h"
#include "cores/VideoPlayer/VideoRenderers/LinuxRendererGLES.h"
#include "cores/VideoPlayer/VideoRenderers/RenderFactory.h"
#include "guilib/DispResource.h"
#include "rendering/gles/ScreenshotSurfaceGLES.h"
#include "settings/DisplaySettings.h"
#include "utils/log.h"
#include "windowing/GraphicContext.h"
#include "windowing/WindowSystemFactory.h"

#include <algorithm>
#include <cerrno>
#include <cmath>
#include <climits>
#include <cstring>
#include <cstdlib>
#include <signal.h>
#include <fcntl.h>
#include <linux/fb.h>
#include <sys/ioctl.h>
#include <unistd.h>
#include <utility>

using namespace KODI::WINDOWING::HISTB;

CWinSystemHiSTB::CWinSystemHiSTB() : LINUX::CWinSystemEGL(0, "") {}
CWinSystemHiSTB::~CWinSystemHiSTB() { DestroyWindowSystem(); }

void CWinSystemHiSTB::Register()
{
  CWindowSystemFactory::RegisterWindowSystem(
      []() -> std::unique_ptr<CWinSystemBase> { return std::make_unique<CWinSystemHiSTB>(); },
      "histb");
}

bool CWinSystemHiSTB::ReadFramebufferSize()
{
  const int fd = open("/dev/fb0", O_RDWR | O_CLOEXEC);
  if (fd < 0)
  {
    CLog::Log(LOGERROR, "HiSTB: cannot open fb0: {}", strerror(errno));
    return false;
  }
  fb_var_screeninfo var{};
  const int status = ioctl(fd, FBIOGET_VSCREENINFO, &var);
  close(fd);
  if (status < 0 || !var.xres || !var.yres || var.xres > 4096 || var.yres > 2160 ||
      var.bits_per_pixel != 32)
  {
    CLog::Log(LOGERROR, "HiSTB: unsupported framebuffer mode");
    return false;
  }
  m_width = var.xres;
  m_height = var.yres;
  return true;
}

bool CWinSystemHiSTB::InitWindowSystem()
{
  if (!ReadFramebufferSize())
    return false;
  m_display = histb_display_open();
  if (!m_display)
    CLog::Log(LOGWARNING, "HiSTB: refresh control unavailable; retaining current HDMI mode");
  VIDEOPLAYER::CRendererFactory::ClearRenderer();
  CDVDFactoryCodec::ClearHWAccels();
  CLinuxRendererGLES::Register();
  HISIELEC::VideoRenderer::Register();
  CDVDFactoryCodec::ClearHWVideoCodecs();
  HISIELEC::VideoCodec::Register();
  CScreenshotSurfaceGLES::Register();
  if (!m_eglContext.CreateDisplay(EGL_DEFAULT_DISPLAY) ||
      !m_eglContext.InitializeDisplay(EGL_OPENGL_ES_API) ||
      !m_eglContext.ChooseConfig(EGL_OPENGL_ES2_BIT))
  {
    DestroyWindowSystem();
    return false;
  }
  CEGLAttributesVec attributes;
  attributes.Add({EGL_CONTEXT_CLIENT_VERSION, 2});
  if (!m_eglContext.CreateContext(attributes))
  {
    DestroyWindowSystem();
    return false;
  }
  m_input = std::make_unique<CLibInputHandler>();
  m_input->Start();
  CLog::Log(LOGINFO, "HiSTB: fbdev EGL window system {}x{}", m_width, m_height);
  return CWinSystemBase::InitWindowSystem();
}

bool CWinSystemHiSTB::CreateNewWindow(const std::string&, bool fullScreen, RESOLUTION_INFO& res)
{
  // Mali caches framebuffer geometry for its process lifetime. Menu changes
  // are confirmed in DisplaySettings and applied by restarting Kodi.
  if (res.iWidth != m_width || res.iHeight != m_height)
    return false;
  if (!ApplyRefreshRate(res.fRefreshRate))
    return false;
  DestroyWindow();
  m_nativeWindow.width = m_width;
  m_nativeWindow.height = m_height;
  if (!m_eglContext.CreateSurface(reinterpret_cast<EGLNativeWindowType>(&m_nativeWindow)) ||
      !m_eglContext.BindContext())
  {
    DestroyWindow();
    return false;
  }
  m_nWidth = m_width;
  m_nHeight = m_height;
  m_fRefreshRate = res.fRefreshRate;
  m_bFullScreen = fullScreen;
  m_bWindowCreated = true;
  m_eglContext.SetVSync(true);
  std::unique_lock<CCriticalSection> lock(m_resourceMutex);
  for (auto* resource : m_resources)
    resource->OnResetDisplay();
  return true;
}

bool CWinSystemHiSTB::DestroyWindow()
{
  if (m_bWindowCreated)
  {
    std::unique_lock<CCriticalSection> lock(m_resourceMutex);
    for (auto* resource : m_resources)
      resource->OnLostDisplay();
  }
  m_eglContext.DestroySurface();
  m_bWindowCreated = false;
  return true;
}

bool CWinSystemHiSTB::DestroyWindowSystem()
{
  m_input.reset();
  DestroyWindow();
  m_eglContext.Destroy();
  histb_display_close(m_display);
  m_display = nullptr;
  CWinSystemBase::DestroyWindowSystem();
  return true;
}

bool CWinSystemHiSTB::ResizeWindow(int width, int height, int, int)
{
  return width == m_width && height == m_height;
}

bool CWinSystemHiSTB::SetFullScreen(bool fullScreen, RESOLUTION_INFO& res, bool)
{
  if (!fullScreen || res.iWidth != m_width || res.iHeight != m_height)
    return false;
  if (!m_bWindowCreated && !CreateNewWindow("Kodi", true, res))
    return false;
  if (!ApplyRefreshRate(res.fRefreshRate))
    return false;
  return ResetRenderSystem(m_width, m_height);
}

bool CWinSystemHiSTB::ApplyRefreshRate(float rate)
{
  const auto target = static_cast<unsigned>(std::lround(rate * 1000.0f));
  if (!m_display)
    return target == 60000;
  if (histb_display_get_rate(m_display) == target)
  {
    m_fRefreshRate = rate;
    return true;
  }
  {
    std::unique_lock<CCriticalSection> lock(m_resourceMutex);
    for (auto* resource : m_resources)
      resource->OnLostDisplay();
  }
  const int result = histb_display_set_rate(m_display, target);
  {
    std::unique_lock<CCriticalSection> lock(m_resourceMutex);
    for (auto* resource : m_resources)
      resource->OnResetDisplay();
  }
  if (result)
  {
    CLog::Log(LOGERROR, "HiSTB: HDMI refresh {} mHz rejected: {}", target, result);
    return false;
  }
  m_fRefreshRate = rate;
  CLog::Log(LOGINFO, "HiSTB: HDMI refresh now {} Hz; GUI canvas retained", rate);
  return true;
}

void CWinSystemHiSTB::UpdateResolutions()
{
  if (!m_width || !m_height)
    return;
  CDisplaySettings::GetInstance().ClearCustomResolutions();
  RESOLUTION_INFO mode(1920, 1080);
  UpdateDesktopResolution(mode, "HDMI", 1920, 1080, 1920, 1080, 60.0f, 0);
  GetGfxContext().ResetOverscan(mode);
  CDisplaySettings::GetInstance().GetResolutionInfo(RES_DESKTOP) = mode;
  unsigned rates[8]{};
  int count = m_display ? histb_display_get_rates(m_display, rates, 8) : -1;
  if (count <= 0)
  {
    rates[0] = m_display ? histb_display_get_rate(m_display) : 60000;
    if (!rates[0]) rates[0] = 60000;
    count = 1;
  }
  for (const auto& dimensions : {std::pair<int,int>{1280,720}, {1920,1080}})
  {
    for (int i = 0; i < count; ++i)
    {
    RESOLUTION_INFO candidate(dimensions.first, dimensions.second);
    UpdateDesktopResolution(candidate, "HDMI", dimensions.first, dimensions.second,
                            dimensions.first, dimensions.second, rates[i] / 1000.0f, 0);
    candidate.strId = "histb-gui-" + std::to_string(dimensions.first) + "-" + std::to_string(rates[i]);
    GetGfxContext().ResetOverscan(candidate);
    CDisplaySettings::GetInstance().AddResolutionInfo(candidate);
    }
  }
}

void CWinSystemHiSTB::SetVSyncImpl(bool enable) { m_eglContext.SetVSync(enable); }
void CWinSystemHiSTB::PresentRenderImpl(bool rendered)
{
  if (!rendered)
    return;
  // InitWindow clears/flips before CGUIComponent exists. Keep the boot splash
  // scanned out until ShowSplash (or the first GUI frame) replaces it.
  if (m_startupPending && !CServiceBroker::GetGUI())
    return;
  if (m_startupPending)
    glFinish(); // Release the G1 cover only after a completed G0 frame.
  if (!m_eglContext.TrySwapBuffers())
    CLog::Log(LOGERROR, "HiSTB: EGL swap failed");
  else if (m_startupPending)
  {
    const char* text = std::getenv("HISIELEC_STARTUP_OVERLAY_PID");
    if (text)
    {
      char* end = nullptr;
      errno = 0;
      long pid = std::strtol(text, &end, 10);
      if (!errno && end != text && *end == '\0' && pid > 1 && pid <= INT_MAX)
        kill(static_cast<pid_t>(pid), SIGUSR1);
    }
    CLog::Log(LOGDEBUG, "HiSTB: first GUI frame completed; startup cover released");
    m_startupPending = false;
  }
}

void CWinSystemHiSTB::Register(IDispResource* resource)
{
  std::unique_lock<CCriticalSection> lock(m_resourceMutex);
  if (std::find(m_resources.begin(), m_resources.end(), resource) == m_resources.end())
    m_resources.push_back(resource);
}
void CWinSystemHiSTB::Unregister(IDispResource* resource)
{
  std::unique_lock<CCriticalSection> lock(m_resourceMutex);
  m_resources.erase(std::remove(m_resources.begin(), m_resources.end(), resource), m_resources.end());
}
