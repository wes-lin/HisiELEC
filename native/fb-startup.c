/* SPDX-License-Identifier: GPL-2.0-or-later
 * Align the boot console before Kodi, and draw its splash without GPU startup.
 * HDMI timing/refresh is deliberately owned by the existing display stack.
 */
#include <errno.h>
#include <fcntl.h>
#include <linux/fb.h>
#include <signal.h>
#include <time.h>
#include "hifb.h"
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <unistd.h>
#include "hi_common.h"
#include "hi_mpi_disp.h"

static int mode(int fd, const char *name)
{
    unsigned width,height;
    if(!strcmp(name,"1080p")){width=1920;height=1080;}
    else if(!strcmp(name,"720p")){width=1280;height=720;}
    else return 2;
    struct fb_var_screeninfo old,var;
    struct fb_fix_screeninfo fix;
    HI_U32 oldw=0,oldh=0;
    if(ioctl(fd,FBIOGET_VSCREENINFO,&old)||ioctl(fd,FBIOGET_FSCREENINFO,&fix))return 1;
    uint64_t required=(uint64_t)width*height*8;
    if(fix.smem_len<required){
        fprintf(stderr,"Startup buffer ownership transfer needed: %u < %llu bytes\n",
                fix.smem_len,(unsigned long long)required);
        return 3;
    }
    if(HI_SYS_Init())return 1;
    if(HI_MPI_DISP_Init()){HI_SYS_DeInit();return 1;}
    int result=1,changed=0;
    if(HI_MPI_DISP_GetVirtualScreen(HI_DRV_DISPLAY_1,&oldw,&oldh))goto done;
    var=old;
    if(var.xres!=width||var.yres!=height||var.xres_virtual!=width||var.yres_virtual!=height*2){
        var.xres=var.xres_virtual=width;var.yres=height;var.yres_virtual=height*2;
        var.xoffset=var.yoffset=0;var.activate=FB_ACTIVATE_NOW;
        if(ioctl(fd,FBIOPUT_VSCREENINFO,&var))goto done;
        changed=1;
    }
    if(oldw!=width||oldh!=height){
        if(HI_MPI_DISP_SetVirtualScreen(HI_DRV_DISPLAY_1,width,height))goto rollback;
    }
    HI_U32 actualw=0,actualh=0;
    if(ioctl(fd,FBIOGET_VSCREENINFO,&var)||var.xres!=width||var.yres!=height||
       HI_MPI_DISP_GetVirtualScreen(HI_DRV_DISPLAY_1,&actualw,&actualh)||actualw!=width||actualh!=height)goto rollback;
    printf("Startup canvas: framebuffer=%ux%u virtual=%ux%u\n",var.xres,var.yres,actualw,actualh);
    result=0;goto done;
rollback:
    HI_MPI_DISP_SetVirtualScreen(HI_DRV_DISPLAY_1,oldw,oldh);
    if(changed)ioctl(fd,FBIOPUT_VSCREENINFO,&old);
done:
    HI_MPI_DISP_DeInit();HI_SYS_DeInit();return result;
}

static int image(int fd,const char *path)
{
    struct fb_var_screeninfo v;struct fb_fix_screeninfo f;
    if(ioctl(fd,FBIOGET_VSCREENINFO,&v)||ioctl(fd,FBIOGET_FSCREENINFO,&f))return 1;
    if(v.bits_per_pixel!=32||v.red.length!=8||v.green.length!=8||v.blue.length!=8||
       !v.xres||!v.yres||(uint64_t)v.xres_virtual*4>f.line_length||
       (uint64_t)v.yres_virtual*f.line_length>f.smem_len)return 1;
    FILE *in=fopen(path,"rb");if(!in)return 1;
    unsigned w,h,max;char magic[3]={0};
    if(fscanf(in,"%2s %u %u %u",magic,&w,&h,&max)!=4||strcmp(magic,"P6")||
       !w||!h||w>4096||h>2160||max!=255||fgetc(in)!='\n'){fclose(in);return 1;}
    size_t size=(size_t)w*h*3;unsigned char *rgb=malloc(size);
    if(!rgb){fclose(in);return 1;}
    if(fread(rgb,1,size,in)!=size){free(rgb);fclose(in);return 1;}
    fclose(in);
    unsigned char *mem=mmap(NULL,f.smem_len,PROT_READ|PROT_WRITE,MAP_SHARED,fd,0);
    if(mem==MAP_FAILED){free(rgb);return 1;}
    /* Fill every scanout page so the first Mali pan cannot expose an empty page. */
    for(unsigned page=0;page+v.yres<=v.yres_virtual;page+=v.yres){
        for(unsigned y=0;y<v.yres;y++){
            uint32_t *dst=(uint32_t *)(mem+(size_t)(page+y)*f.line_length);
            for(unsigned x=0;x<v.xres;x++){
                size_t src=((size_t)(y*(uint64_t)h/v.yres)*w+x*(uint64_t)w/v.xres)*3;
                dst[x]=((uint32_t)rgb[src]<<v.red.offset)|((uint32_t)rgb[src+1]<<v.green.offset)|
                       ((uint32_t)rgb[src+2]<<v.blue.offset)|(v.transp.length==8?(UINT32_C(255)<<v.transp.offset):0);
            }
        }
    }
    msync(mem,f.smem_len,MS_SYNC);munmap(mem,f.smem_len);free(rgb);
    printf("Startup splash: %ux%u, %u pages\n",v.xres,v.yres,v.yres_virtual/v.yres);
    fflush(stdout);
    return 0;
}

/* A separate G1 plane covers Mali's G0 reset. Only the first completed Kodi
 * frame releases it; timeout and TERM also restore normal display ownership. */
static int overlay(const char *path,const char *ready)
{
    if(access("/proc/msp/hifb1",F_OK)==0){
        fprintf(stderr,"Startup overlay: G1 is already owned\n");return 1;
    }
    sigset_t signals;sigemptyset(&signals);
    sigaddset(&signals,SIGUSR1);sigaddset(&signals,SIGTERM);sigaddset(&signals,SIGINT);
    if(sigprocmask(SIG_BLOCK,&signals,NULL))return 1;
    int primary=open("/dev/fb0",O_RDWR|O_CLOEXEC);
    struct fb_var_screeninfo target,old;
    if(primary<0||ioctl(primary,FBIOGET_VSCREENINFO,&target)){if(primary>=0)close(primary);return 1;}
    int fd=open("/dev/fb1",O_RDWR|O_CLOEXEC);if(fd<0){close(primary);return 1;}
    HI_BOOL show=HI_FALSE;
    int result=1,have_old=0;
    HIFB_ZORDER_E order=HIFB_ZORDER_MOVETOP;
    if(ioctl(fd,FBIOPUT_SHOW_HIFB,&show)||ioctl(fd,FBIOGET_VSCREENINFO,&old))goto done;
    have_old=1;
    struct fb_var_screeninfo v=old;
    v.xres=v.xres_virtual=target.xres;v.yres=v.yres_virtual=target.yres;
    v.xoffset=v.yoffset=0;v.bits_per_pixel=32;
    v.red=(struct fb_bitfield){16,8,0};v.green=(struct fb_bitfield){8,8,0};
    v.blue=(struct fb_bitfield){0,8,0};v.transp=(struct fb_bitfield){24,8,0};
    v.activate=FB_ACTIVATE_NOW;
    if(ioctl(fd,FBIOPUT_VSCREENINFO,&v))goto done;
    HIFB_COLORKEY_S key={0};HIFB_ALPHA_S alpha={0};
    alpha.u8GlobalAlpha=255;alpha.u8Alpha0=alpha.u8Alpha1=255;
    HIFB_POINT_S origin={0};
    if(ioctl(fd,FBIOPUT_COLORKEY_HIFB,&key)||ioctl(fd,FBIOPUT_ALPHA_HIFB,&alpha)||
       ioctl(fd,FBIOPUT_SCREEN_ORIGIN_HIFB,&origin)||image(fd,path)||
       ioctl(fd,FBIOPUT_ZORDER,&order))goto done;
    show=HI_TRUE;
    if(ioctl(fd,FBIOPUT_SHOW_HIFB,&show))goto done;
    /* Latch the cover before telling the launcher to start Mali. */
    if(ioctl(fd,FBIOGET_VBLANK_HIFB))goto done;
    FILE *out=fopen(ready,"wx");if(!out)goto done;
    fprintf(out,"%ld\n",(long)getpid());fclose(out);
    fprintf(stderr,"Startup overlay ready: G1 %ux%u\n",v.xres,v.yres);
    struct timespec limit={30,0};
    int received=sigtimedwait(&signals,NULL,&limit);
    if(received==SIGUSR1){
        /* eglSwapBuffers may return after queuing: wait two display boundaries. */
        ioctl(primary,FBIOGET_VBLANK_HIFB);ioctl(primary,FBIOGET_VBLANK_HIFB);
        fprintf(stderr,"Startup overlay: first Kodi frame displayed\n");
        result=0;
    }else if(received==SIGTERM||received==SIGINT)result=0;
    else fprintf(stderr,"Startup overlay timed out; releasing cover\n");
done:
    show=HI_FALSE;ioctl(fd,FBIOPUT_SHOW_HIFB,&show);
    if(have_old){old.activate=FB_ACTIVATE_NOW;ioctl(fd,FBIOPUT_VSCREENINFO,&old);}
    unlink(ready);close(fd);close(primary);return result;
}

int main(int argc,char **argv)
{
    if(argc==4&&!strcmp(argv[1],"overlay"))return overlay(argv[2],argv[3]);
    if(argc!=3){fprintf(stderr,"Usage: fb-startup mode 720p|1080p, image splash.ppm, overlay splash.ppm ready-file\n");return 2;}
    int fd=open("/dev/fb0",O_RDWR|O_CLOEXEC);if(fd<0){perror("open fb0");return 1;}
    int result=!strcmp(argv[1],"mode")?mode(fd,argv[2]):!strcmp(argv[1],"image")?image(fd,argv[2]):2;
    if(result)fprintf(stderr,"Startup %s failed (%d)\n",argv[1],result);
    close(fd);return result;
}
