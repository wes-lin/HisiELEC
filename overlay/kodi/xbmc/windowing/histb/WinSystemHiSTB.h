/* SPDX-License-Identifier: GPL-2.0-or-later */
#pragma once

#include "platform/linux/input/LibInputHandler.h"
#include "threads/CriticalSection.h"
#include "rendering/gles/RenderSystemGLES.h"
#include "windowing/WinSystem.h"
#include "windowing/linux/WinSystemEGL.h"

#include <EGL/fbdev_window.h>
#include "histb-video.h"
#include <mutex>
#include <vector>

namespace KODI::WINDOWING::HISTB
{
class CWinSystemHiSTB final : public CWinSystemBase,
                             public CRenderSystemGLES,
                             public LINUX::CWinSystemEGL
{
public:
  CWinSystemHiSTB();
  ~CWinSystemHiSTB() override;
  static void Register();
  const std::string GetName() override { return "histb"; }
  CRenderSystemBase* GetRenderSystem() override { return this; }
  bool InitWindowSystem() override;
  bool DestroyWindowSystem() override;
  bool CreateNewWindow(const std::string& name, bool fullScreen, RESOLUTION_INFO& res) override;
  bool DestroyWindow() override;
  bool ResizeWindow(int width, int height, int left, int top) override;
  bool SetFullScreen(bool fullScreen, RESOLUTION_INFO& res, bool blankOtherDisplays) override;
  bool CanDoWindowed() override { return false; }
  bool SupportsScreenMove() override { return false; }
  void UpdateResolutions() override;
  void Register(IDispResource* resource) override;
  void Unregister(IDispResource* resource) override;

protected:
  void SetVSyncImpl(bool enable) override;
  void PresentRenderImpl(bool rendered) override;

private:
  bool m_startupPending{true};
  bool ReadFramebufferSize();
  bool ApplyRefreshRate(float rate);
  histb_display* m_display{nullptr};
  fbdev_window m_nativeWindow{};
  int m_width{0};
  int m_height{0};
  std::unique_ptr<CLibInputHandler> m_input;
  CCriticalSection m_resourceMutex;
  std::vector<IDispResource*> m_resources;
};
}
