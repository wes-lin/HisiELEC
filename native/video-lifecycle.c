/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "histb-video.h"
#include <stdio.h>
int main(void) {
    for(int i=0;i<3;i++) {
        struct histb_video *video=histb_video_open(i==2,25000);
        if(!video)return 1;
        if(histb_video_close(video))return 1;
        printf("LIFECYCLE %d PASS\n",i+1);
    }
    return 0;
}
