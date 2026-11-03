/* SPDX-License-Identifier: GPL-2.0-or-later */
#define HI_HDMI_SUPPORT_2_0
#include "histb-video.h"
#include "histb-platform.h"
#include <errno.h>
#include <fcntl.h>
#include <linux/fb.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/ioctl.h>
#include <unistd.h>
#include "hi_common.h"
#include "hi_mpi_disp.h"
#include "drv_hdmi_ioctl.h"

static pthread_mutex_t platform_mutex=PTHREAD_MUTEX_INITIALIZER;
static unsigned platform_users;
int histb_platform_acquire(void)
{
    int result=0;
    pthread_mutex_lock(&platform_mutex);
    if(!platform_users){
        if(HI_SYS_Init())result=-EIO;
        else if(HI_MPI_DISP_Init()){HI_SYS_DeInit();result=-EIO;}
    }
    if(!result)platform_users++;
    pthread_mutex_unlock(&platform_mutex);
    return result;
}
void histb_platform_release(void)
{
    pthread_mutex_lock(&platform_mutex);
    if(platform_users&&!--platform_users){HI_MPI_DISP_DeInit();HI_SYS_DeInit();}
    pthread_mutex_unlock(&platform_mutex);
}

struct refresh_mode { unsigned rate, vic; HI_DRV_DISP_FMT_E format; };
static const struct refresh_mode modes[] = {
    {23976,32,HI_DRV_DISP_FMT_1080P_23_976}, {24000,32,HI_DRV_DISP_FMT_1080P_24},
    {25000,33,HI_DRV_DISP_FMT_1080P_25}, {29970,34,HI_DRV_DISP_FMT_1080P_29_97},
    {30000,34,HI_DRV_DISP_FMT_1080P_30}, {50000,31,HI_DRV_DISP_FMT_1080P_50},
    {59940,16,HI_DRV_DISP_FMT_1080P_59_94}, {60000,16,HI_DRV_DISP_FMT_1080P_60}
};
struct histb_display {
    HI_DRV_DISP_FMT_E saved;
    HI_DRV_DISP_STEREO_MODE_E stereo;
    HI_U32 saved_width, saved_height;
    int canvas_changed;
};
static int capabilities(DRV_HDMI_SINK_CAPABILITY_S *cap)
{
    /* Read the boot-owned device without taking HDMI channel ownership. */
    int fd=open("/dev/hi_hdmi",O_RDWR|O_CLOEXEC);
    if(fd<0)return -errno;
    int result=ioctl(fd,CMD_HDMI_GET_SINK_CAPABILITY,cap);
    close(fd);
    return result?-EIO:0;
}
static int supported(const DRV_HDMI_SINK_CAPABILITY_S *cap,unsigned vic)
{
    for(unsigned i=0;i<cap->stCap.u32SupportVICNum&&i<HDMI_EDID_MAX_VIC_COUNT;i++)
        if(cap->stCap.au32SupportFormat[i]==vic)return 1;
    return 0;
}
struct histb_display *histb_display_open(void)
{
    struct histb_display *display=calloc(1,sizeof(*display));
    if(!display)return NULL;
    if(histb_platform_acquire()){free(display);return NULL;}
    if(HI_MPI_DISP_GetFormat(HI_DRV_DISPLAY_1,&display->stereo,&display->saved)||
       display->stereo!=HI_DRV_DISP_STEREO_NONE){
        histb_platform_release();free(display);return NULL;
    }
    /* The GP input canvas follows DISP virtual size, not the framebuffer.
     * Leaving the boot canvas at 1280x720 crops a 1920x1080 framebuffer and
     * scales its upper-left portion by 1.5, although fb-grab looks correct.
     */
    struct fb_var_screeninfo var={0};
    int fd=open("/dev/fb0",O_RDONLY|O_CLOEXEC);
    int result=fd<0?-1:ioctl(fd,FBIOGET_VSCREENINFO,&var);
    if(fd>=0)close(fd);
    if(result||!((var.xres==1280&&var.yres==720)||(var.xres==1920&&var.yres==1080))||
       HI_MPI_DISP_GetVirtualScreen(HI_DRV_DISPLAY_1,&display->saved_width,&display->saved_height)){
        histb_platform_release();free(display);return NULL;
    }
    if(display->saved_width!=var.xres||display->saved_height!=var.yres){
        if(HI_MPI_DISP_SetVirtualScreen(HI_DRV_DISPLAY_1,var.xres,var.yres)){
            HI_MPI_DISP_SetVirtualScreen(HI_DRV_DISPLAY_1,display->saved_width,display->saved_height);
            histb_platform_release();free(display);return NULL;
        }
        display->canvas_changed=1;
        fprintf(stderr,"HiSTB display canvas %ux%u -> %ux%u\n",
                display->saved_width,display->saved_height,var.xres,var.yres);
    }
    return display;
}
unsigned histb_display_get_rate(struct histb_display *display)
{
    HI_DRV_DISP_FMT_E format;HI_DRV_DISP_STEREO_MODE_E stereo;
    if(!display||HI_MPI_DISP_GetFormat(HI_DRV_DISPLAY_1,&stereo,&format))return 0;
    for(unsigned i=0;i<sizeof(modes)/sizeof(modes[0]);i++)
        if(format==modes[i].format)return modes[i].rate;
    return 0;
}
int histb_display_get_rates(struct histb_display *display,unsigned *rates,unsigned capacity)
{
    DRV_HDMI_SINK_CAPABILITY_S cap={0};unsigned count=0;
    if(!display||!rates)return -EINVAL;
    if(capabilities(&cap))return -EIO;
    for(unsigned i=0;i<sizeof(modes)/sizeof(modes[0]);i++)
        if(supported(&cap,modes[i].vic)){
            if(count>=capacity)return -ENOSPC;
            rates[count++]=modes[i].rate;
        }
    return count;
}
int histb_display_set_rate(struct histb_display *display,unsigned rate)
{
    DRV_HDMI_SINK_CAPABILITY_S cap={0};
    HI_DRV_DISP_FMT_E previous,actual;HI_DRV_DISP_STEREO_MODE_E stereo,actual_stereo;
    const struct refresh_mode *mode=NULL;
    if(!display)return -EINVAL;
    for(unsigned i=0;i<sizeof(modes)/sizeof(modes[0]);i++)
        if(rate==modes[i].rate)mode=&modes[i];
    if(!mode||capabilities(&cap)||!supported(&cap,mode->vic))return -ENOTSUP;
    if(HI_MPI_DISP_GetFormat(HI_DRV_DISPLAY_1,&stereo,&previous))return -EIO;
    if(previous==mode->format&&stereo==HI_DRV_DISP_STEREO_NONE)return 0;
    int result=HI_MPI_DISP_SetFormat(HI_DRV_DISPLAY_1,HI_DRV_DISP_STEREO_NONE,mode->format);
    if(!result){
        usleep(500000);
        result=HI_MPI_DISP_GetFormat(HI_DRV_DISPLAY_1,&actual_stereo,&actual);
        if(!result&&(actual!=mode->format||actual_stereo!=HI_DRV_DISP_STEREO_NONE))result=-1;
    }
    if(result){
        int rollback=HI_MPI_DISP_SetFormat(HI_DRV_DISPLAY_1,stereo,previous);
        fprintf(stderr,"HiSTB refresh %u failed=%#x rollback=%#x\n",rate,result,rollback);
        return -EIO;
    }
    fprintf(stderr,"HiSTB HDMI refresh=%u mHz format=%d\n",rate,mode->format);
    return 0;
}
void histb_display_close(struct histb_display *display)
{
    if(!display)return;
    if(display->canvas_changed)
        fprintf(stderr,"HiSTB canvas restore=%#x\n",HI_MPI_DISP_SetVirtualScreen(
            HI_DRV_DISPLAY_1,display->saved_width,display->saved_height));
    HI_DRV_DISP_FMT_E current;HI_DRV_DISP_STEREO_MODE_E stereo;
    if(!HI_MPI_DISP_GetFormat(HI_DRV_DISPLAY_1,&stereo,&current)&&
       (current!=display->saved||stereo!=display->stereo))
        fprintf(stderr,"HiSTB display restore=%#x\n",HI_MPI_DISP_SetFormat(HI_DRV_DISPLAY_1,display->stereo,display->saved));
    histb_platform_release();free(display);
}
