/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "VideoHiSTB.h"
#include "AnnexB.h"
#include "ServiceBroker.h"
#include "cores/VideoPlayer/DVDClock.h"
#include "cores/VideoPlayer/DVDCodecs/DVDFactoryCodec.h"
#include "cores/VideoPlayer/VideoRenderers/RenderFactory.h"
#include "utils/log.h"
#include "windowing/WinSystem.h"
#include "windowing/GraphicContext.h"
#include <cerrno>
#include <cmath>

using namespace HISIELEC;
VideoSession::~VideoSession()
{
  if(handle&&histb_video_close(handle))
    CLog::Log(LOGERROR,"HiSTB: hardware session cleanup failed");
}
VideoBuffer::VideoBuffer(int id,std::shared_ptr<VideoSession> session,histb_frame* frame)
  : CVideoBuffer(id),m_session(std::move(session)),m_frame(frame) {}
VideoBuffer::~VideoBuffer() { histb_video_release(m_session->handle,m_frame); }
int VideoBuffer::Present(int x,int y,int width,int height)
{
  const auto& graphics=CServiceBroker::GetWinSystem()->GetGfxContext();
  return histb_video_present_gui(m_session->handle,m_frame,x,y,width,height,
                                 graphics.GetWidth(),graphics.GetHeight());
}
void BufferPool::Return(int id)
{
  std::lock_guard<std::mutex> lock(m_mutex);m_buffers.erase(id);
}
CVideoBuffer* BufferPool::Wrap(std::shared_ptr<VideoSession> session,histb_frame* frame)
{
  std::lock_guard<std::mutex> lock(m_mutex);
  const int id=m_next++;
  auto buffer=std::make_unique<VideoBuffer>(id,std::move(session),frame);
  auto* result=buffer.get();result->Acquire(GetPtr());m_buffers.emplace(id,std::move(buffer));
  return result;
}
void VideoCodec::Register()
{
  CDVDFactoryCodec::RegisterHWVideoCodec("histb",[](CProcessInfo& info){
    return std::make_unique<VideoCodec>(info);
  });
}
bool VideoCodec::Open(CDVDStreamInfo& hints,CDVDCodecOptions&)
{
  if((hints.codec!=AV_CODEC_ID_H264&&hints.codec!=AV_CODEC_ID_HEVC)||
     hints.width<=0||hints.height<=0||hints.width>3840||hints.height>2160||
     (hints.codec!=AV_CODEC_ID_HEVC&&(hints.width>1920||hints.height>1080)))return false;
  m_hints=hints;
  if(hints.extradata.GetSize() &&
     !HasAnnexBStartCode(hints.extradata.GetData(),hints.extradata.GetSize())) {
    if(!m_converter.Open(hints.codec,hints.extradata.GetData(),hints.extradata.GetSize(),true))return false;
    m_convert=m_converter.NeedConvert();
  }
  m_session=std::make_shared<VideoSession>();
  const unsigned fps=hints.fpsscale>0?static_cast<unsigned>(1000.0*hints.fpsrate/hints.fpsscale):25000;
  m_session->handle=histb_video_open_sized(hints.codec==AV_CODEC_ID_HEVC,fps,hints.width,hints.height);
  if(!m_session->handle){m_session.reset();return false;}
  m_pool=std::make_shared<BufferPool>();
  m_processInfo.SetVideoDecoderName("HiSTB VDEC",true);
  m_processInfo.SetVideoDimensions(hints.width,hints.height);
  m_processInfo.SetVideoPixelFormat("HiSTB hardware frames");
  CLog::Log(LOGINFO,"HiSTB: native codec opened {}x{}",hints.width,hints.height);
  return true;
}
bool VideoCodec::AddData(const DemuxPacket& packet)
{
  if(m_failed||!m_session)return false;
  if(m_pending.empty()) {
    if(m_codecControlFlags & DVD_CODEC_CTRL_DROP) {
      const double preroll=packet.dts!=DVD_NOPTS_VALUE?packet.dts:packet.pts;
      if(preroll!=DVD_NOPTS_VALUE&&(m_dropBeforePts==DVD_NOPTS_VALUE||preroll>m_dropBeforePts))
        m_dropBeforePts=preroll;
    }
    const uint8_t* data=packet.pData;int size=packet.iSize;
    if(size<=0)return true;
    if(m_convert) {
      if(!m_converter.Convert(packet.pData,packet.iSize)){m_failed=true;return false;}
      data=m_converter.GetConvertBuffer();size=m_converter.GetConvertSize();
    }
    if(!data||size<=0||size>1024*1024){m_failed=true;return false;}
    m_pending.assign(data,data+size);m_pendingPts=packet.pts;
  }
  const int64_t pts=m_pendingPts==DVD_NOPTS_VALUE?-1:static_cast<int64_t>(m_pendingPts*1000/DVD_TIME_BASE);
  const int result=histb_video_send(m_session->handle,m_pending.data(),m_pending.size(),pts);
  if(result==-EAGAIN)return false;
  if(result){m_failed=true;return false;}
  ++m_packetsSubmitted;m_pending.clear();return true;
}
void VideoCodec::Reset()
{
  m_pending.clear();m_drain=false;m_packetsSubmitted=m_framesReceived=0;
  m_dropBeforePts=DVD_NOPTS_VALUE;
  m_outputWait={};m_pollTimeouts=0;
  m_converter.Close();m_convert=false;
  if(m_hints.extradata.GetSize() &&
     !HasAnnexBStartCode(m_hints.extradata.GetData(),m_hints.extradata.GetSize())) {
    if(!m_converter.Open(m_hints.codec,m_hints.extradata.GetData(),m_hints.extradata.GetSize(),true))m_failed=true;
    else m_convert=m_converter.NeedConvert();
  }
  if(m_session&&histb_video_reset(m_session->handle))m_failed=true;
}
CDVDVideoCodec::VCReturn VideoCodec::GetPicture(VideoPicture* picture)
{
  if(m_failed||!m_session)return VC_ERROR;
  if(m_drain&&histb_video_eos(m_session->handle)){m_failed=true;return VC_ERROR;}
  histb_frame* frame=nullptr;histb_frame_info info{};
  const int result=histb_video_receive(m_session->handle,&frame,&info);
  if(result==-EAGAIN) {
    if(m_drain)return histb_video_drained(m_session->handle)?VC_EOF:VC_NONE;
    // VDEC runs asynchronously. Once enough access units are in flight,
    // keep polling its output instead of waiting on another demux packet.
    // Leave room for B-frame reordering before applying this backpressure.
    const unsigned pipelinePackets=(m_hints.width>1920||m_hints.height>1080)?64:16;
    if(m_packetsSubmitted>m_framesReceived+pipelinePackets) {
      const auto now=std::chrono::steady_clock::now();
      if(m_outputWait==std::chrono::steady_clock::time_point{})m_outputWait=now;
      // Access units and output frames are not one-to-one, particularly after
      // a seek. Never let this scheduling estimate block further input forever.
      if(now-m_outputWait<std::chrono::milliseconds(20))return VC_NONE;
      if(++m_pollTimeouts<=4)
        CLog::Log(LOGINFO,"HiSTB: output poll budget reached packets={} frames={} flags={}",
                  m_packetsSubmitted,m_framesReceived,m_codecControlFlags);
    }
    m_outputWait={};
    return VC_BUFFER;
  }
  if(result){m_failed=true;return VC_ERROR;}
  ++m_framesReceived;
  m_outputWait={};
  if(++m_decodedFrames==1||m_decodedFrames%120==0)
    CLog::Log(LOGINFO,"HiSTB: decoded frames={} index={} pts_ms={}",m_decodedFrames,info.index,info.pts_ms);
  const double pts=info.pts_ms<0?DVD_NOPTS_VALUE:info.pts_ms*DVD_TIME_BASE/1000;
  // Discard preroll before exporting an opaque buffer. Merely flagging a
  // returned picture retains its VPSS buffer until the next picture, which
  // can prevent the hardware from producing that next picture after seek.
  if((m_codecControlFlags & DVD_CODEC_CTRL_DROP)||
     (m_dropBeforePts!=DVD_NOPTS_VALUE&&pts!=DVD_NOPTS_VALUE&&pts<=m_dropBeforePts)) {
    histb_video_release(m_session->handle,frame);
    return VC_NONE;
  }
  picture->Reset();picture->videoBuffer=m_pool->Wrap(m_session,frame);
  picture->iWidth=info.width;picture->iHeight=info.height;
  picture->iDisplayWidth=info.width;picture->iDisplayHeight=info.height;
  picture->pts=pts;
  picture->dts=DVD_NOPTS_VALUE;
  picture->iDuration=m_hints.fpsrate>0?static_cast<double>(DVD_TIME_BASE)*m_hints.fpsscale/m_hints.fpsrate:DVD_TIME_BASE/25;
  // Opaque vendor frame: renderer dispatch is by buffer type, not linear YUV.
  picture->pixelFormat=AV_PIX_FMT_NONE;
  return VC_PICTURE;
}
// Kodi pauses its clock and video delivery. Do not latch WIN into a second
// pause state: queued frames drain and the display retains the last picture.
void VideoCodec::SetCodecControl(int flags)
{
  m_codecControlFlags=flags;
  m_drain=(flags& DVD_CODEC_CTRL_DRAIN)!=0;
}

CBaseRenderer* VideoRenderer::Create(CVideoBuffer* buffer)
{
  return dynamic_cast<VideoBuffer*>(buffer)?new VideoRenderer():nullptr;
}
void VideoRenderer::Register()
{
  // Must precede the generic renderer, which accepts any video buffer.
  VIDEOPLAYER::CRendererFactory::RegisterRenderer("0-histb",Create);
}
bool VideoRenderer::Configure(const VideoPicture& picture,float fps,unsigned orientation)
{
  if(!dynamic_cast<VideoBuffer*>(picture.videoBuffer)||orientation!=0)return false;
  UnInit();m_sourceWidth=picture.iWidth;m_sourceHeight=picture.iHeight;m_fps=fps;
  m_renderOrientation=orientation;
  CalculateFrameAspectRatio(picture.iDisplayWidth,picture.iDisplayHeight);
  SetViewMode(m_videoSettings.m_ViewMode);ManageRenderArea();m_configured=true;return true;
}
void VideoRenderer::AddVideoPicture(const VideoPicture& picture,int index)
{
  if(index<0||static_cast<size_t>(index)>=m_buffers.size())return;
  ReleaseBuffer(index);m_buffers[index]=dynamic_cast<VideoBuffer*>(picture.videoBuffer);
  if(m_buffers[index])m_buffers[index]->Acquire();
}
bool VideoRenderer::IsPictureHW(const VideoPicture& picture)
{
  return dynamic_cast<VideoBuffer*>(picture.videoBuffer)!=nullptr;
}
void VideoRenderer::ReleaseBuffer(int index)
{
  if(index<0||static_cast<size_t>(index)>=m_buffers.size())return;
  if(m_buffers[index]){m_buffers[index]->Release();m_buffers[index]=nullptr;}
}
bool VideoRenderer::Flush(bool)
{
  for(size_t i=0;i<m_buffers.size();i++)ReleaseBuffer(i);
  return true;
}
void VideoRenderer::UnInit() { Flush(false);m_configured=false; }
CRenderInfo VideoRenderer::GetRenderInfo()
{
  CRenderInfo info;info.max_buffer_size=m_buffers.size();info.formats={AV_PIX_FMT_NONE};return info;
}
void VideoRenderer::RenderUpdate(int index,int,bool,unsigned,unsigned)
{
  if(index<0||static_cast<size_t>(index)>=m_buffers.size()||!m_buffers[index])return;
  ManageRenderArea();
  const int result=m_buffers[index]->Present(std::lround(m_destRect.x1),std::lround(m_destRect.y1),
      std::lround(m_destRect.Width()),std::lround(m_destRect.Height()));
  if(result&&result!=-EAGAIN&&result!=-ESTALE)
    CLog::Log(LOGERROR,"HiSTB: frame presentation failed {}",result);
}
bool VideoRenderer::ConfigChanged(const VideoPicture& picture)
{
  return !IsPictureHW(picture)||picture.iWidth!=m_sourceWidth||picture.iHeight!=m_sourceHeight;
}
bool VideoRenderer::Supports(ESCALINGMETHOD method) const
{
  return method==VS_SCALINGMETHOD_AUTO||method==VS_SCALINGMETHOD_LINEAR;
}
