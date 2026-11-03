/* Save/restore the existing mode; changing buffer count requires exclusive use. */
#include <linux/fb.h>
#include <fcntl.h>
#include <sys/ioctl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <stdint.h>

/* SDK HIFB_COLORKEY_S: HI_BOOL + HI_U32, fixed 8-byte ioctl ABI. */
struct color_key { int32_t enabled; uint32_t value; };
#define GET_COLOR_KEY _IOR('F',90,struct color_key)
#define PUT_COLOR_KEY _IOW('F',91,struct color_key)
#define KEY_STATE_MAGIC UINT32_C(0x48464b31)

int main(int argc,char **argv) {
    if(argc!=3){fprintf(stderr,"Usage: fb-mode save|restore FILE, buffers 1|2, mode 720p|1080p (exclusive use)\n");return 2;}
    int fd=open("/dev/fb0",O_RDWR);if(fd<0){perror("open fb0");return 1;}
    struct fb_var_screeninfo var;struct fb_fix_screeninfo fix;
    if(ioctl(fd,FBIOGET_VSCREENINFO,&var)<0 || ioctl(fd,FBIOGET_FSCREENINFO,&fix)<0){perror("get mode");close(fd);return 1;}
    int result=0;
    if(!strcmp(argv[1],"save")) {
        struct color_key key;const uint32_t magic=KEY_STATE_MAGIC;
        if(ioctl(fd,GET_COLOR_KEY,&key)<0){perror("get color key");close(fd);return 1;}
        FILE *out=fopen(argv[2],"wb");
        if(!out || (fwrite(&var,sizeof(var),1,out)!=1 || fwrite(&magic,sizeof(magic),1,out)!=1 || fwrite(&key,sizeof(key),1,out)!=1)){perror("save mode");result=1;}
        if(out)fclose(out);
    } else if(!strcmp(argv[1],"restore")) {
        FILE *in=fopen(argv[2],"rb");
        if(!in || fread(&var,sizeof(var),1,in)!=1){fprintf(stderr,"Invalid saved framebuffer mode\n");if(in)fclose(in);close(fd);return 1;}
        uint32_t magic=0;struct color_key key;
        const int has_key=fread(&magic,sizeof(magic),1,in)==1 && magic==KEY_STATE_MAGIC && fread(&key,sizeof(key),1,in)==1;
        fclose(in);var.activate=FB_ACTIVATE_NOW;
        if(ioctl(fd,FBIOPUT_VSCREENINFO,&var)<0){perror("restore mode");result=1;}
        if(has_key && ioctl(fd,PUT_COLOR_KEY,&key)<0){perror("restore color key");result=1;}
    } else if(!strcmp(argv[1],"mode")) {
        unsigned width, height;
        if(!strcmp(argv[2],"1080p")){width=1920;height=1080;}
        else if(!strcmp(argv[2],"720p")){width=1280;height=720;}
        else {fprintf(stderr,"Supported modes: 720p, 1080p\n");close(fd);return 2;}
        var.xres=var.xres_virtual=width;
        var.yres=height;var.yres_virtual=height*2;
        var.xoffset=var.yoffset=0;var.activate=FB_ACTIVATE_NOW;
        if(ioctl(fd,FBIOPUT_VSCREENINFO,&var)<0){perror("set mode");result=1;}
        if(!result && (ioctl(fd,FBIOGET_VSCREENINFO,&var)<0 ||
           var.xres!=width || var.yres!=height || var.yres_virtual<height*2)) {
            fprintf(stderr,"Framebuffer mode was not accepted\n");result=1;
        }
    } else if(!strcmp(argv[1],"buffers")) {
        int buffers=atoi(argv[2]);
        if(buffers<1 || buffers>2 || (unsigned long long)var.yres*fix.line_length*buffers>fix.smem_len){
            fprintf(stderr,"Unsupported buffer count or insufficient framebuffer memory\n");close(fd);return 1;
        }
        var.yres_virtual=var.yres*buffers;var.xoffset=var.yoffset=0;var.activate=FB_ACTIVATE_NOW;
        if(ioctl(fd,FBIOPUT_VSCREENINFO,&var)<0){perror("set buffers");result=1;}
    } else result=2;
    if(ioctl(fd,FBIOGET_VSCREENINFO,&var)==0)
        printf("Framebuffer: %ux%u virtual=%ux%u bpp=%u yoffset=%u\n",var.xres,var.yres,var.xres_virtual,var.yres_virtual,var.bits_per_pixel,var.yoffset);
    close(fd);return result;
}
