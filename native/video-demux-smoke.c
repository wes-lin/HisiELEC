/* SPDX-License-Identifier: GPL-2.0-or-later
 * Diagnostic only: FFmpeg3 demux drives the C shim before Kodi integration.
 */
#include "histb-video.h"
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include <sys/ioctl.h>
#include <libavformat/avformat.h>
#include <libavcodec/avcodec.h>
static volatile sig_atomic_t stopped;
static void stop(int signal) { (void)signal;stopped=1; }
static double now(void) { struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return t.tv_sec+t.tv_nsec/1e9; }
int main(int argc,char** argv)
{
    AVFormatContext* input=NULL;AVBitStreamFilterContext* bsf=NULL;
    struct histb_video* video=NULL;struct histb_frame* held=NULL;
    struct histb_frame_info info={0};AVPacket packet;
    int packet_live=0,fd=-1,show=1,hidden=0,result=1,eof=0,drained=0,reset_done=0;
    int reset_check=argc==4&&!strcmp(argv[3],"--reset");
    uint8_t* saved_extra=NULL;int saved_extra_size=0;
    uint8_t* pending=NULL;int pending_size=0,pending_owned=0;int64_t pending_pts=-1,origin=AV_NOPTS_VALUE;
    unsigned shown=0,seconds=5;double start=0,first_wall=0;int64_t first_pts=-1;
    if(argc<2||argc>4||(argc==4&&!reset_check))return 2;
    if(argc>=3){char* end;unsigned long s=strtoul(argv[2],&end,10);if(*end||s<1||s>10)return 2;seconds=s;}
    setvbuf(stdout,NULL,_IONBF,0);signal(SIGTERM,stop);signal(SIGINT,stop);
    av_register_all();av_init_packet(&packet);packet.data=NULL;packet.size=0;
    if(avformat_open_input(&input,argv[1],NULL,NULL)<0||avformat_find_stream_info(input,NULL)<0)goto done;
    int index=av_find_best_stream(input,AVMEDIA_TYPE_VIDEO,-1,-1,NULL,0);
    if(index<0)goto done;
    AVStream* stream=input->streams[index];AVCodecContext* codec=stream->codec;
    saved_extra_size=codec->extradata_size;
    if(saved_extra_size){saved_extra=av_mallocz(saved_extra_size+AV_INPUT_BUFFER_PADDING_SIZE);if(!saved_extra)goto done;memcpy(saved_extra,codec->extradata,saved_extra_size);}
    AVRational rate=av_guess_frame_rate(input,stream,NULL);
    if((codec->codec_id!=AV_CODEC_ID_H264&&codec->codec_id!=AV_CODEC_ID_HEVC)||codec->width>1920||codec->height>1080||rate.den<=0)goto done;
    bsf=av_bitstream_filter_init(codec->codec_id==AV_CODEC_ID_HEVC?"hevc_mp4toannexb":"h264_mp4toannexb");
    if(!bsf)goto done;
    video=histb_video_open(codec->codec_id==AV_CODEC_ID_HEVC,av_rescale(rate.num,1000,rate.den));
    if(!video)goto done;
    fd=open("/dev/fb0",O_RDWR);
    if(fd<0||ioctl(fd,_IOR('F',102,int),&show)<0)goto done;
    int hide=0;if(ioctl(fd,_IOW('F',101,int),&hide)<0)goto done;hidden=1;
    start=now();
    while(!stopped&&now()-start<seconds+5) {
        if(!pending_size&&!eof) {
            int r=av_read_frame(input,&packet);
            if(r==AVERROR_EOF)eof=1;
            else if(r<0)goto done;
            else {
                packet_live=1;
                if(packet.stream_index==index) {
                    int64_t stamp=packet.dts==AV_NOPTS_VALUE?packet.pts:packet.dts;
                    if(stamp!=AV_NOPTS_VALUE){
                        int64_t ms=av_rescale_q(stamp,stream->time_base,(AVRational){1,1000});
                        if(origin==AV_NOPTS_VALUE){origin=ms;printf("SEGMENT origin_ms=%lld reset=%d\n",(long long)origin,reset_done);}
                        if(ms-origin>=seconds*1000)eof=1;
                    }
                    if(!eof){
                        int filtered=av_bitstream_filter_filter(bsf,codec,NULL,&pending,&pending_size,packet.data,packet.size,!!(packet.flags&AV_PKT_FLAG_KEY));
                        if(filtered<0||pending_size<=0)goto done;
                        pending_owned=filtered>0;
                        pending_pts=packet.pts==AV_NOPTS_VALUE?-1:av_rescale_q(packet.pts,stream->time_base,(AVRational){1,1000});
                    }
                }
                if(!pending_size){av_packet_unref(&packet);packet_live=0;}
            }
        }
        if(pending_size){
            int r=histb_video_send(video,pending,pending_size,pending_pts);
            if(r&&r!=-EAGAIN)goto done;
            if(!r){
                if(pending_owned)av_free(pending);
                pending=NULL;pending_size=pending_owned=0;
                av_packet_unref(&packet);packet_live=0;
            }
        }
        if(eof&&!pending_size&&histb_video_eos(video))goto done;
        if(!held){int r=histb_video_receive(video,&held,&info);if(r&&r!=-EAGAIN)goto done;}
        if(held&&reset_check&&!reset_done&&shown>=50) {
            if(histb_video_reset(video))goto done;
            if(histb_video_present(video,held,0,0,1280,720)!=-ESTALE)goto done;
            histb_video_release(video,held);held=NULL;
            if(pending_owned)av_free(pending);
            pending=NULL;pending_size=pending_owned=0;
            if(packet_live){av_packet_unref(&packet);packet_live=0;}
            if(av_seek_frame(input,-1,8*AV_TIME_BASE,AVSEEK_FLAG_BACKWARD)<0)goto done;
            /* Restore original AVCC/HVCC before rebuilding the old filter. */
            av_bitstream_filter_close(bsf);
            av_freep(&codec->extradata);
            codec->extradata=av_mallocz(saved_extra_size+AV_INPUT_BUFFER_PADDING_SIZE);
            if(!codec->extradata)goto done;
            memcpy(codec->extradata,saved_extra,saved_extra_size);codec->extradata_size=saved_extra_size;
            bsf=av_bitstream_filter_init(codec->codec_id==AV_CODEC_ID_HEVC?"hevc_mp4toannexb":"h264_mp4toannexb");
            if(!bsf)goto done;
            origin=AV_NOPTS_VALUE;first_wall=0;first_pts=-1;eof=0;reset_done=1;
            puts("RESET_WITH_HELD_FRAME_PASS");
        }
        if(held){
            if(!first_wall){first_wall=now();first_pts=info.pts_ms;}
            double due=first_wall+(info.pts_ms>=first_pts&&first_pts>=0?(info.pts_ms-first_pts)/1000.:0);
            if(now()>=due){
                int r=histb_video_present(video,held,0,0,1280,720);
                if(r&&r!=-EAGAIN)goto done;
                if(!r){histb_video_release(video,held);held=NULL;shown++;}
            }
        }
        if(eof&&!pending_size&&!held&&histb_video_drained(video)){drained=1;break;}
        usleep(1000);
    }
    result=stopped||shown<(unsigned)(av_q2d(rate)*(seconds-1))||!eof||!drained||(reset_check&&!reset_done);
    printf("NATIVE_SMOKE shown=%u elapsed=%.3f eof=%d drained=%d result=%d\n",shown,now()-start,eof,drained,result);
done:
    if(held)histb_video_release(video,held);
    if(video&&histb_video_close(video))result=1;
    if(hidden&&ioctl(fd,_IOW('F',101,int),&show)<0)result=1;
    if(fd>=0)close(fd);
    if(pending_owned)av_free(pending);
    if(packet_live)av_packet_unref(&packet);
    if(bsf)av_bitstream_filter_close(bsf);
    if(input)avformat_close_input(&input);
    av_free(saved_extra);
    return result;
}
