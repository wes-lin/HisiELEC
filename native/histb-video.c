/* SPDX-License-Identifier: GPL-2.0-or-later
 * C ABI boundary around the vendor SDK. Frames stay in the hardware pipeline.
 */
#include "histb-video.h"
#include "histb-platform.h"
#include <errno.h>
#include <fcntl.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <unistd.h>
#include <time.h>
#include "hi_common.h"
#include "hi_mpi_vdec.h"
#include "hi_mpi_win.h"
#include "hi_mpi_disp.h"

struct color_key { int32_t enabled; uint32_t value; };
#define GET_KEY _IOR('F',90,struct color_key)
#define PUT_KEY _IOW('F',91,struct color_key)
struct histb_frame {
    HI_DRV_VIDEO_FRAME_S frame;
    HI_HANDLE port;
    unsigned generation;
    int submitted, released;
    struct histb_frame *next;
};
struct histb_video {
    pthread_mutex_t mutex;
    HI_HANDLE channel, port, window;
    int sys, decoder, win_init, buffer, running, attached, enabled, port_enabled;
    int fd, key_saved, error, eos;
    unsigned generation,last_index;
    unsigned width,height,fps_milli;
    HI_U32 screen_width,screen_height;
    int hevc;
    int has_last;
    unsigned sent,received,presented,present_calls,queue_busy,generation_sent,generation_received;
    uint64_t present_us, present_max_us;
    struct color_key key;
    struct histb_frame *frames;
};
static uint64_t clock_us(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC,&t); return (uint64_t)t.tv_sec*1000000+t.tv_nsec/1000; }
static int uhd_pool_ready(void)
{
    const char *path="/sys/firmware/devicetree/base/reserved-memory/mmz-pool/size";
    unsigned char bytes[8];uint64_t size=0;int fd=open(path,O_RDONLY|O_CLOEXEC);
    if(fd<0)return 0;
    ssize_t n=read(fd,bytes,sizeof(bytes));close(fd);
    if(n!=sizeof(bytes))return 0;
    for(unsigned i=0;i<sizeof(bytes);i++)size=(size<<8)|bytes[i];
    return size>=256ULL*1024*1024;
}
static int claimed;
#define TRY(expr) do { HI_S32 r=(expr); if(r) {fprintf(stderr,"HiSTB %s: %#x\n",#expr,r);goto fail;} } while(0)
#define CLEAN(expr) do { HI_S32 r=(expr); if(r) {fprintf(stderr,"HiSTB cleanup %s: %#x\n",#expr,r);s->error=1;} } while(0)

static int create_pipeline(struct histb_video *s)
{
    const unsigned width=s->width,height=s->height;
    const int hevc=s->hevc,uhd=width>1920||height>1080;
    HI_UNF_AVPLAY_OPEN_OPT_S opt={HI_UNF_VCODEC_DEC_TYPE_NORMAL,HI_UNF_VCODEC_CAP_LEVEL_FULLHD,HI_UNF_VCODEC_PRTCL_LEVEL_H264};
    HI_UNF_VCODEC_ATTR_S attr;
    HI_UNF_AVPLAY_FRMRATE_PARAM_S fps={HI_UNF_AVPLAY_FRMRATE_TYPE_USER,{25,0}};
    HI_DRV_WIN_ATTR_S wa={0};HI_DRV_WIN_SRC_HANDLE_S src={0};
    if(uhd)opt.enCapLevel=HI_UNF_VCODEC_CAP_LEVEL_4096x2160;
    /* UHD web sources may have nonuniform packet timestamps despite a nominal
     * 24fps header. Do not force their recovery clock to a fixed frame count. */
    if(uhd)fps.enFrmRateType=HI_UNF_AVPLAY_FRMRATE_TYPE_PTS;
    fps.stSetFrmRate.u32fpsInteger=s->fps_milli/1000;
    fps.stSetFrmRate.u32fpsDecimal=s->fps_milli%1000;
    TRY(HI_MPI_VDEC_AllocChan(&s->channel,&opt));
    TRY(HI_MPI_VDEC_ChanBufferInit(s->channel,2*1024*1024,HI_INVALID_HANDLE));s->buffer=1;
    TRY(HI_MPI_VDEC_GetChanAttr(s->channel,&attr));
    attr.enType=hevc?HI_UNF_VCODEC_TYPE_HEVC:HI_UNF_VCODEC_TYPE_H264;
    TRY(HI_MPI_VDEC_SetChanAttr(s->channel,&attr));
    TRY(HI_MPI_VDEC_SetChanFrmRate(s->channel,&fps));
    TRY(HI_MPI_VDEC_CreatePort(s->channel,&s->port,VDEC_PORT_HD));
    TRY(HI_MPI_VDEC_SetPortType(s->channel,s->port,VDEC_PORT_TYPE_MASTER));
    wa.enDisp=HI_DRV_DISPLAY_1;wa.enARCvrs=HI_DRV_ASP_RAT_MODE_FULL;
    wa.stOutRect.s32Width=s->screen_width;wa.stOutRect.s32Height=s->screen_height;
    wa.enDataFormat=HI_DRV_PIX_FMT_NV21;
    TRY(HI_MPI_WIN_Create(&wa,&s->window));
    src.enSrcMode=HI_ID_VDEC;src.hSrc=s->port;src.hSecondSrc=HI_INVALID_HANDLE;
    TRY(HI_MPI_WIN_SetSource(s->window,&src));s->attached=1;
    if(uhd){
        HI_DRV_VPSS_PORT_CFG_S pc;
        TRY(HI_MPI_VDEC_GetPortAttr(s->channel,s->port,&pc));
        pc.s32OutputWidth=1920;
        pc.s32OutputHeight=((HI_U64)height*1920/width)&~1U;
        pc.bPassThrough=HI_FALSE;
        TRY(HI_MPI_VDEC_SetPortAttr(s->channel,s->port,&pc));
        fprintf(stderr,"HiSTB UHD decode %ux%u; VPSS configured %dx%d; inspect WIN for actual frame format\n",width,height,pc.s32OutputWidth,pc.s32OutputHeight);
    }
    TRY(HI_MPI_VDEC_EnablePort(s->channel,s->port));s->port_enabled=1;
    TRY(HI_MPI_WIN_SetEnable(s->window,HI_TRUE));s->enabled=1;
    TRY(HI_MPI_VDEC_ChanStart(s->channel));s->running=1;
    return 0;
fail:
    return -EIO;
}
static int destroy_pipeline(struct histb_video *s)
{
    HI_DRV_WIN_SRC_HANDLE_S src={0};
    if(s->enabled){CLEAN(HI_MPI_WIN_SetEnable(s->window,HI_FALSE));s->enabled=0;}
    if(s->attached){src.enSrcMode=HI_ID_BUTT;src.hSrc=src.hSecondSrc=HI_INVALID_HANDLE;CLEAN(HI_MPI_WIN_SetSource(s->window,&src));s->attached=0;}
    if(s->window!=HI_INVALID_HANDLE){CLEAN(HI_MPI_WIN_Destroy(s->window));s->window=HI_INVALID_HANDLE;}
    if(s->running){CLEAN(HI_MPI_VDEC_ChanStop(s->channel));s->running=0;}
    if(s->port!=HI_INVALID_HANDLE){if(s->port_enabled)CLEAN(HI_MPI_VDEC_DisablePort(s->channel,s->port));s->port_enabled=0;CLEAN(HI_MPI_VDEC_DestroyPort(s->channel,s->port));s->port=HI_INVALID_HANDLE;}
    if(s->buffer){CLEAN(HI_MPI_VDEC_ChanBufferDeInit(s->channel));s->buffer=0;}
    if(s->channel!=HI_INVALID_HANDLE){CLEAN(HI_MPI_VDEC_FreeChan(s->channel));s->channel=HI_INVALID_HANDLE;}
    return s->error?-EIO:0;
}

struct histb_video *histb_video_open(int hevc, unsigned fps_milli)
{
    return histb_video_open_sized(hevc,fps_milli,1920,1080);
}
struct histb_video *histb_video_open_sized(int hevc, unsigned fps_milli, unsigned width, unsigned height)
{
    struct histb_video *s;
    struct color_key key={HI_TRUE,0};
    int uhd=width>1920||height>1080;
    if(!width||!height||width>3840||height>2160||(uhd&&!hevc))return NULL;
    if(uhd&&!uhd_pool_ready()){
        fprintf(stderr,"HiSTB UHD requires a tested MMZ pool of at least 256 MiB\n");
        return NULL;
    }
    if(__atomic_exchange_n(&claimed,1,__ATOMIC_ACQ_REL))return NULL;
    s=calloc(1,sizeof(*s));
    if(!s){__atomic_store_n(&claimed,0,__ATOMIC_RELEASE);return NULL;}
    s->fd=-1;s->channel=s->port=s->window=HI_INVALID_HANDLE;
    if(pthread_mutex_init(&s->mutex,NULL)){free(s);__atomic_store_n(&claimed,0,__ATOMIC_RELEASE);return NULL;}
    if(fps_milli<1000||fps_milli>60000)fps_milli=25000;
    s->hevc=hevc;s->width=width;s->height=height;s->fps_milli=fps_milli;
    TRY(histb_platform_acquire());s->sys=1;
    TRY(HI_MPI_VDEC_Init());s->decoder=1;
    TRY(HI_MPI_WIN_Init());s->win_init=1;
    TRY(HI_MPI_DISP_GetVirtualScreen(HI_DRV_DISPLAY_1,&s->screen_width,&s->screen_height));
    if(!s->screen_width||!s->screen_height)goto fail;
    TRY(create_pipeline(s));
    s->fd=open("/dev/fb0",O_RDWR|O_CLOEXEC);
    if(s->fd<0||ioctl(s->fd,GET_KEY,&s->key)<0)goto fail;
    if(ioctl(s->fd,PUT_KEY,&key)<0)goto fail;
    s->key_saved=1;
    fprintf(stderr,"HiSTB hardware session open codec=%s fps=%u\n",hevc?"HEVC":"H264",fps_milli);
    return s;
fail:
    histb_video_close(s);return NULL;
}

int histb_video_send(struct histb_video *s,const uint8_t *data,size_t size,int64_t pts)
{
    VDEC_ES_BUF_S buffer={0};int result=0;
    if(!size||size>1024*1024)return -EINVAL;
    pthread_mutex_lock(&s->mutex);
    if(HI_MPI_VDEC_ChanGetBuffer(s->channel,size,&buffer))result=-EAGAIN;
    else {
        if(buffer.u32BufSize<size){buffer.u32BufSize=0;HI_MPI_VDEC_ChanPutBuffer(s->channel,&buffer);result=-EIO;}
        else {
            ++s->sent;
            if(++s->generation_sent<=4)fprintf(stderr,"HiSTB send gen=%u n=%u bytes=%zu pts=%lld head=%02x%02x%02x%02x%02x\n",s->generation,s->sent,size,(long long)pts,data[0],size>1?data[1]:0,size>2?data[2]:0,size>3?data[3]:0,size>4?data[4]:0);
            memcpy(buffer.pu8Addr,data,size);buffer.u32BufSize=size;
            buffer.u64Pts=pts<0?~(HI_U64)0:(HI_U64)pts;
            if(HI_MPI_VDEC_ChanPutBuffer(s->channel,&buffer))result=-EIO;
        }
    }
    pthread_mutex_unlock(&s->mutex);return result;
}

int histb_video_receive(struct histb_video *s,struct histb_frame **out,struct histb_frame_info *info)
{
    HI_DRV_VIDEO_FRAME_PACKAGE_S package={0};struct histb_frame *frame;int result=-EAGAIN;
    *out=NULL;
    pthread_mutex_lock(&s->mutex);
    if(!HI_MPI_VDEC_ReceiveFrame(s->channel,&package,0)) {
        if(!package.u32FrmNum||package.u32FrmNum>DEF_HI_DRV_FRAME_PACKAGE_MAX_FRAME_NUMBER){result=-EIO;goto done;}
        /* VPSS may return the same source image again with an interpolated
         * field PTS. Kodi's stream-rate renderer must count it only once. */
        if(s->has_last&&package.stFrame[0].stFrameVideo.u32FrameIndex==s->last_index){
            for(unsigned i=0;i<package.u32FrmNum;i++)
                if(HI_MPI_VDEC_ReleaseFrame(package.stFrame[i].hport,&package.stFrame[i].stFrameVideo))result=-EIO;
            goto done;
        }
        frame=calloc(1,sizeof(*frame));
        if(frame){
            frame->frame=package.stFrame[0].stFrameVideo;frame->port=package.stFrame[0].hport;
            frame->generation=s->generation;frame->next=s->frames;s->frames=frame;
            info->width=frame->frame.u32Width;info->height=frame->frame.u32Height;
            info->index=frame->frame.u32FrameIndex;
            info->pts_ms=frame->frame.u32Pts==~0U?-1:(int64_t)frame->frame.u32Pts;
            s->last_index=frame->frame.u32FrameIndex;s->has_last=1;
            ++s->received;
            if(++s->generation_received<=4||s->received%120==0)fprintf(stderr,"HiSTB receive gen=%u n=%u index=%u pts=%lld source_pts=%u\n",s->generation,s->received,info->index,(long long)info->pts_ms,frame->frame.u32SrcPts);
            *out=frame;result=0;
        }
        for(unsigned i=frame?1:0;i<package.u32FrmNum;i++)
            if(HI_MPI_VDEC_ReleaseFrame(package.stFrame[i].hport,&package.stFrame[i].stFrameVideo))result=-EIO;
        if(!frame)result=-ENOMEM;
    }
done:
    pthread_mutex_unlock(&s->mutex);
    if(result&&*out){histb_video_release(s,*out);*out=NULL;}
    return result;
}

int histb_video_present(struct histb_video *s,struct histb_frame *frame,int x,int y,int w,int h)
{
    HI_DRV_WIN_ATTR_S attr;int result=0;
    uint64_t start=clock_us();
    if(w<=0||h<=0)return -EINVAL;
    pthread_mutex_lock(&s->mutex);
    if(frame->released||frame->generation!=s->generation){result=-ESTALE;goto done;}
    if(frame->submitted)goto done;
    if(HI_MPI_WIN_GetAttr(s->window,&attr)){result=-EIO;goto done;}
    if(attr.stOutRect.s32X!=x||attr.stOutRect.s32Y!=y||attr.stOutRect.s32Width!=w||attr.stOutRect.s32Height!=h){
        attr.stOutRect.s32X=x;attr.stOutRect.s32Y=y;attr.stOutRect.s32Width=w;attr.stOutRect.s32Height=h;
        if(HI_MPI_WIN_SetAttr(s->window,&attr)){result=-EIO;goto done;}
    }
    if(!s->presented){
        HI_DRV_DISP_OUT_TYPE_E out;HI_DRV_DISP_XDR_ENGINE_E engine;
        HI_DRV_VIDEO_HDR10_INFO_S *hdr=&frame->frame.unHDRInfo.stHDR10Info;
        int r=HI_MPI_WIN_GetXdrOutputTypeAndEngine(s->window,frame->frame.enSrcFrameType,&out,&engine);
        fprintf(stderr,"HiSTB XDR query=%d source=%d output=%d engine=%d mastering=%u content=%u transfer=%u max_luma=%u min_luma=%u max_cll=%u\n",r,frame->frame.enSrcFrameType,r?-1:out,r?-1:engine,hdr->u8MasteringAvailable,hdr->u8ContentAvailable,hdr->u8TransferCharacteristics,hdr->stMasteringInfo.u32MaxDisplayMasteringLuminance,hdr->stMasteringInfo.u32MinDisplayMasteringLuminance,hdr->stContentInfo.u32MaxContentLightLevel);
    }
    if(HI_MPI_WIN_QueueFrame(s->window,&frame->frame)){result=-EAGAIN;s->queue_busy++;}
    else {frame->submitted=1;s->presented++;} /* WIN owns the hardware release after acceptance. */
done:
    { uint64_t elapsed=clock_us()-start;s->present_calls++;s->present_us+=elapsed;if(elapsed>s->present_max_us)s->present_max_us=elapsed; }
    pthread_mutex_unlock(&s->mutex);return result;
}

int histb_video_present_gui(struct histb_video *s,struct histb_frame *frame,
                           int x,int y,int w,int h,unsigned canvas_width,unsigned canvas_height)
{
    if(!canvas_width||!canvas_height||canvas_width>4096||canvas_height>2160||w<=0||h<=0)
        return -EINVAL;
    const int left=(int64_t)x*s->screen_width/canvas_width;
    const int top=(int64_t)y*s->screen_height/canvas_height;
    const int right=((int64_t)x+w)*s->screen_width/canvas_width;
    const int bottom=((int64_t)y+h)*s->screen_height/canvas_height;
    return histb_video_present(s,frame,left,top,right-left,bottom-top);
}

void histb_video_release(struct histb_video *s,struct histb_frame *frame)
{
    pthread_mutex_lock(&s->mutex);
    struct histb_frame **item=&s->frames;
    while(*item&&*item!=frame)item=&(*item)->next;
    if(*item){
        *item=frame->next;
        if(!frame->submitted&&!frame->released)CLEAN(HI_MPI_VDEC_ReleaseFrame(frame->port,&frame->frame));
        free(frame);
    }
    pthread_mutex_unlock(&s->mutex);
}

int histb_video_pause(struct histb_video *s,int pause)
{
    pthread_mutex_lock(&s->mutex);int result=HI_MPI_WIN_Pause(s->window,!!pause)?-EIO:0;
    pthread_mutex_unlock(&s->mutex);return result;
}
int histb_video_reset(struct histb_video *s)
{
    int result=0;
    pthread_mutex_lock(&s->mutex);
    /* Return user-held frames before destroying their decoder. WIN returns
     * submitted frames while destroy_pipeline still keeps VDEC alive. */
    for(struct histb_frame *f=s->frames;f;f=f->next){
        if(!f->submitted&&!f->released){if(HI_MPI_VDEC_ReleaseFrame(f->port,&f->frame))result=-EIO;f->released=1;}
    }
    /* A full pipeline boundary prevents late WIN releases from crossing a
     * decoder reset and reusing image IDs from the new stream generation. */
    if(destroy_pipeline(s))result=-EIO;
    for(struct histb_frame *f=s->frames;f;f=f->next)f->released=1;
    if(!result && create_pipeline(s))result=-EIO;
    s->generation++;s->eos=0;s->has_last=0;
    s->generation_sent=s->generation_received=0;
    pthread_mutex_unlock(&s->mutex);return result;
}
int histb_video_eos(struct histb_video *s)
{
    pthread_mutex_lock(&s->mutex);int result=0;
    if(!s->eos){if(HI_MPI_VDEC_SetEosFlag(s->channel))result=-EIO;else s->eos=1;}
    pthread_mutex_unlock(&s->mutex);return result;
}
int histb_video_drained(struct histb_video *s)
{
    VDEC_STATUSINFO_S status={0};int result=0;
    pthread_mutex_lock(&s->mutex);
    if(s->eos&&!HI_MPI_VDEC_GetChanStatusInfo(s->channel,&status))
        result=status.bEndOfStream&&status.bAllPortCompleteFrm&&!status.u32FrameBufNum&&
               !status.u32BufferUsed&&!status.u32VfmwStrmSize&&!status.u32VfmwStrmNum;
    pthread_mutex_unlock(&s->mutex);return result;
}
int histb_video_close(struct histb_video *s)
{
    int result;
    if(!s)return 0;
    /* Caller retains session lifetime until every exported frame is returned. */
    if(s->frames){fprintf(stderr,"HiSTB close with live frames\n");return -EBUSY;}
    destroy_pipeline(s);
    if(s->key_saved&&ioctl(s->fd,PUT_KEY,&s->key)<0)s->error=1;
    if(s->fd>=0)close(s->fd);
    if(s->win_init)CLEAN(HI_MPI_WIN_DeInit());
    if(s->decoder)CLEAN(HI_MPI_VDEC_DeInit());
    if(s->sys)histb_platform_release();
    result=s->error?-EIO:0;
    fprintf(stderr,"HiSTB present timing calls=%u busy=%u total_us=%llu max_us=%llu\n",s->present_calls,s->queue_busy,(unsigned long long)s->present_us,(unsigned long long)s->present_max_us);
    fprintf(stderr,"HiSTB totals sent=%u received=%u presented=%u\n",s->sent,s->received,s->presented);
    fprintf(stderr,"HiSTB hardware session close status=%d\n",result);
    pthread_mutex_destroy(&s->mutex);free(s);
    /* Cleanup failure blocks another hardware session until process restart. */
    if(!result)__atomic_store_n(&claimed,0,__ATOMIC_RELEASE);
    return result;
}
