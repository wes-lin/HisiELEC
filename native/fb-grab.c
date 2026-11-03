/* SPDX-License-Identifier: GPL-2.0-or-later
 * Read the current RGB graphics plane as PPM; WIN video is a separate plane.
 */
#include <fcntl.h>
#include <linux/fb.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/ioctl.h>
#include <unistd.h>
int main(void)
{
    struct fb_var_screeninfo var={0};struct fb_fix_screeninfo fix={0};
    int fd=open("/dev/fb0",O_RDONLY|O_CLOEXEC);
    if(fd<0||ioctl(fd,FBIOGET_VSCREENINFO,&var)||ioctl(fd,FBIOGET_FSCREENINFO,&fix))return 1;
    if(var.bits_per_pixel!=32||!var.xres||!var.yres||var.xres>4096||var.yres>2160||
       var.red.length!=8||var.green.length!=8||var.blue.length!=8||
       (uint64_t)(var.xoffset+var.xres)*4>fix.line_length||
       (uint64_t)(var.yoffset+var.yres)*fix.line_length>fix.smem_len)return 2;
    uint32_t* row=malloc(var.xres*4);unsigned char* rgb=malloc(var.xres*3);
    if(!row||!rgb)return 1;
    printf("P6\n%u %u\n255\n",var.xres,var.yres);
    for(unsigned y=0;y<var.yres;y++){
        size_t done=0,bytes=var.xres*4;
        off_t offset=(off_t)(var.yoffset+y)*fix.line_length+var.xoffset*4;
        while(done<bytes){ssize_t n=pread(fd,(char*)row+done,bytes-done,offset+done);if(n<=0)return 1;done+=n;}
        for(unsigned x=0;x<var.xres;x++){
            rgb[x*3]=row[x]>>var.red.offset;
            rgb[x*3+1]=row[x]>>var.green.offset;
            rgb[x*3+2]=row[x]>>var.blue.offset;
        }
        if(fwrite(rgb,3,var.xres,stdout)!=var.xres)return 1;
    }
    free(row);free(rgb);close(fd);return ferror(stdout)?1:0;
}
