/* SPDX-License-Identifier: GPL-2.0-or-later
 * List EDID-backed modes, optionally exercise rates and restore the initial mode.
 */
#include "histb-video.h"
#include <stdio.h>
#include <stdlib.h>
#include <signal.h>
#include <string.h>
#include <unistd.h>
static struct histb_display *display;
static volatile sig_atomic_t stop;
static void interrupted(int signal){(void)signal;stop=1;}
static void restore(void){histb_display_close(display);display=NULL;}
static void output(void)
{
    char line[512];FILE *in=fopen("/proc/msp/hdmi0_vo","r");
    if(!in)return;
    while(fgets(line,sizeof(line),in))
        if(strstr(line,"VideoTiming")||strstr(line,"DispFmt")||strstr(line,"PixelClk"))fputs(line,stdout);
    fclose(in);
}
int main(int argc,char **argv)
{
    unsigned rates[8];int result=0;
    setvbuf(stdout,NULL,_IONBF,0);
    signal(SIGINT,interrupted);signal(SIGTERM,interrupted);
    display=histb_display_open();if(!display)return 1;
    atexit(restore);
    int count=histb_display_get_rates(display,rates,8);
    printf("EDID rates:");for(int i=0;i<count;i++)printf(" %u",rates[i]);
    printf("; current=%u\n",histb_display_get_rate(display));
    for(int i=1;i<argc&&!stop;i++){
        unsigned rate=(unsigned)strtoul(argv[i],NULL,10);
        result=histb_display_set_rate(display,rate);
        printf("set=%u result=%d readback=%u\n",rate,result,histb_display_get_rate(display));
        output();if(result)break;
        sleep(1);
    }
    restore();usleep(500000);puts("Restored:");output();return result?1:0;
}
