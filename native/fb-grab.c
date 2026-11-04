/* SPDX-License-Identifier: GPL-2.0-or-later
 * Snapshot the scanned-out RGB graphics plane. WIN video is a separate plane.
 */
#include <errno.h>
#include <fcntl.h>
#include <linux/fb.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <time.h>
#include <unistd.h>

/* Mali's HWC/fence refresh changes the driver's scanout address without
 * updating fb_var.yoffset. Reading yoffset then captures a drawing/back page. */
static off_t scanout(const char *proc,const struct fb_var_screeninfo *v,const struct fb_fix_screeninfo *f,int *hifb)
{
    FILE *p=fopen(proc,"r");
    char line[256];unsigned long long address=0;
    *hifb=0;
    if(p){
        while(fgets(line,sizeof(line),p)){
            if(sscanf(line,"Cur HD Disp Addr : 0x%llx",&address)==1)break;
        }
        fclose(p);
        if(address>=f->smem_start){
            uint64_t offset=address-f->smem_start;
            if(offset%f->line_length==0&&offset+(uint64_t)v->yres*f->line_length<=f->smem_len){
                *hifb=1;return (off_t)offset;
            }
        }
    }
    return (off_t)v->yoffset*f->line_length;
}

int main(int argc,char **argv)
{
    int metadata=0,secondary=0;
    for(int i=1;i<argc;i++){
        if(!strcmp(argv[i],"--metadata"))metadata=1;
        else if(!strcmp(argv[i],"--fb1"))secondary=1;
        else return 2;
    }
    const char *device=secondary?"/dev/fb1":"/dev/fb0";
    const char *proc=secondary?"/proc/msp/hifb1":"/proc/msp/hifb0";
    if(secondary&&access(proc,F_OK))return 3;
    struct fb_var_screeninfo v={0},after={0};struct fb_fix_screeninfo f={0},next={0};
    int fd=open(device,O_RDONLY|O_CLOEXEC);
    if(fd<0)return 1;
    int32_t visible=0;
    if(secondary&&(ioctl(fd,_IOR('F',102,int32_t),&visible)||!visible)){close(fd);return 3;}
    unsigned char *frame=NULL,*rgb=NULL;int source=0,accepted=0;off_t offset=0;
    for(unsigned attempt=0;attempt<5;attempt++){
        if(ioctl(fd,FBIOGET_VSCREENINFO,&v)||ioctl(fd,FBIOGET_FSCREENINFO,&f))return 1;
        if(v.bits_per_pixel!=32||!v.xres||!v.yres||v.xres>4096||v.yres>2160||!f.line_length||
           v.red.length!=8||v.green.length!=8||v.blue.length!=8||
           ((uint64_t)v.xoffset+v.xres)*4>f.line_length||
           (uint64_t)v.yres*f.line_length>f.smem_len)return 2;
        offset=scanout(proc,&v,&f,&source);
        size_t bytes=(size_t)v.yres*f.line_length;
        if((uint64_t)offset+bytes>f.smem_len)return 2;
        free(frame);frame=malloc(bytes);if(!frame)return 1;
        size_t done=0;
        while(done<bytes){
            ssize_t n=pread(fd,frame+done,bytes-done,offset+done);
            if(n<0&&errno==EINTR)continue;
            if(n<=0)return 1;
            done+=(size_t)n;
        }
        int after_source=0;
        if(ioctl(fd,FBIOGET_VSCREENINFO,&after)||ioctl(fd,FBIOGET_FSCREENINFO,&next))return 1;
        if(!memcmp(&v,&after,sizeof(v))&&!memcmp(&f,&next,sizeof(f))&&
           scanout(proc,&after,&next,&after_source)==offset&&after_source==source){accepted=1;break;}
    }
    if(secondary&&(ioctl(fd,_IOR('F',102,int32_t),&visible)||!visible)){free(frame);close(fd);return 3;}
    if(!accepted){free(frame);close(fd);return 3;}
    size_t size=(size_t)v.xres*v.yres*3;rgb=malloc(size);if(!rgb){free(frame);return 1;}
    for(unsigned y=0;y<v.yres;y++){
        const uint32_t *row=(const uint32_t *)(frame+(size_t)y*f.line_length+v.xoffset*4);
        for(unsigned x=0;x<v.xres;x++){
            size_t pixel=((size_t)y*v.xres+x)*3;
            rgb[pixel]=row[x]>>v.red.offset;
            rgb[pixel+1]=row[x]>>v.green.offset;
            rgb[pixel+2]=row[x]>>v.blue.offset;
        }
    }
    if(metadata)fprintf(stderr,"device=%s source=%s offset=%lld yoffset=%u smem=%#llx size=%ux%u\n",
        device,source?"hifb-scanout":"fb-var",(long long)offset,v.yoffset,
        (unsigned long long)f.smem_start,v.xres,v.yres);
    printf("P6\n%u %u\n255\n",v.xres,v.yres);
    int failed=fwrite(rgb,1,size,stdout)!=size||ferror(stdout);
    free(rgb);free(frame);close(fd);return failed?1:0;
}
