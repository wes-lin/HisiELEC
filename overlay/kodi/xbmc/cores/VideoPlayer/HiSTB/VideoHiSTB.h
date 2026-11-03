/* SPDX-License-Identifier: GPL-2.0-or-later */
#pragma once
#include "cores/VideoPlayer/Buffers/VideoBuffer.h"
#include "cores/VideoPlayer/DVDCodecs/Video/DVDVideoCodec.h"
#include "cores/VideoPlayer/DVDStreamInfo.h"
#include "cores/VideoPlayer/VideoRenderers/BaseRenderer.h"
#include "utils/BitstreamConverter.h"
#include "histb-video.h"
#include <array>
#include <chrono>
#include <map>
#include <mutex>

namespace HISIELEC
{
struct VideoSession
{
  histb_video* handle{nullptr};
  ~VideoSession();
};
class VideoBuffer final : public CVideoBuffer
{
public:
  VideoBuffer(int id, std::shared_ptr<VideoSession> session, histb_frame* frame);
  ~VideoBuffer() override;
  int Present(int x, int y, int width, int height);
private:
  std::shared_ptr<VideoSession> m_session;
  histb_frame* m_frame;
};
class BufferPool final : public IVideoBufferPool
{
public:
  CVideoBuffer* Get() override { return nullptr; }
  void Return(int id) override;
  CVideoBuffer* Wrap(std::shared_ptr<VideoSession> session, histb_frame* frame);
private:
  std::mutex m_mutex;
  int m_next{0};
  std::map<int,std::unique_ptr<VideoBuffer>> m_buffers;
};
class VideoCodec final : public CDVDVideoCodec
{
public:
  explicit VideoCodec(CProcessInfo& processInfo) : CDVDVideoCodec(processInfo) {}
  static void Register();
  bool Open(CDVDStreamInfo& hints, CDVDCodecOptions& options) override;
  bool AddData(const DemuxPacket& packet) override;
  void Reset() override;
  VCReturn GetPicture(VideoPicture* picture) override;
  void SetCodecControl(int flags) override;
  const char* GetName() override { return "histb-vdec"; }
  // Kodi keeps the current and previous picture; leave room for queued frames.
  unsigned GetAllowedReferences() override { return 4; }
private:
  std::shared_ptr<VideoSession> m_session;
  std::shared_ptr<BufferPool> m_pool;
  CDVDStreamInfo m_hints;
  CBitstreamConverter m_converter;
  std::vector<uint8_t> m_pending;
  double m_pendingPts{0};
  double m_dropBeforePts{DVD_NOPTS_VALUE};
  bool m_convert{false},m_drain{false},m_failed{false};
  int m_codecControlFlags{0};
  unsigned m_decodedFrames{0};
  unsigned m_packetsSubmitted{0},m_framesReceived{0};
  std::chrono::steady_clock::time_point m_outputWait{};
  unsigned m_pollTimeouts{0};
};
class VideoRenderer final : public CBaseRenderer
{
public:
  ~VideoRenderer() override { UnInit(); }
  static void Register();
  static CBaseRenderer* Create(CVideoBuffer* buffer);
  bool Configure(const VideoPicture& picture,float fps,unsigned orientation) override;
  bool IsConfigured() override { return m_configured; }
  void AddVideoPicture(const VideoPicture& picture,int index) override;
  bool IsPictureHW(const VideoPicture& picture) override;
  void UnInit() override;
  bool Flush(bool saveBuffers) override;
  void ReleaseBuffer(int index) override;
  bool NeedBuffer(int) override { return false; }
  bool IsGuiLayer() override { return false; }
  CRenderInfo GetRenderInfo() override;
  void Update() override { ManageRenderArea(); }
  void RenderUpdate(int index,int index2,bool clear,unsigned flags,unsigned alpha) override;
  bool RenderCapture(int,CRenderCapture*) override { return false; }
  bool ConfigChanged(const VideoPicture& picture) override;
  bool SupportsMultiPassRendering() override { return false; }
  bool Supports(ESCALINGMETHOD method) const override;
private:
  bool m_configured{false};
  std::array<VideoBuffer*,4> m_buffers{};
};
}
