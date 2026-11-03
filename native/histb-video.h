/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef HISIELEC_VIDEO_H
#define HISIELEC_VIDEO_H
#include <stddef.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
struct histb_video;
struct histb_frame;
struct histb_display;
struct histb_display *histb_display_open(void);
unsigned histb_display_get_rate(struct histb_display *);
int histb_display_get_rates(struct histb_display *, unsigned *rates, unsigned capacity);
int histb_display_set_rate(struct histb_display *, unsigned rate_millihz);
void histb_display_close(struct histb_display *);
struct histb_frame_info { unsigned width, height, index; int64_t pts_ms; };
/* All return values: 0 success; -EAGAIN retry; other negatives fatal. */
struct histb_video *histb_video_open(int hevc, unsigned fps_milli);
struct histb_video *histb_video_open_sized(int hevc, unsigned fps_milli, unsigned width, unsigned height);
int histb_video_send(struct histb_video *, const uint8_t *, size_t, int64_t pts_ms);
int histb_video_receive(struct histb_video *, struct histb_frame **, struct histb_frame_info *);
int histb_video_present(struct histb_video *, struct histb_frame *, int x, int y, int w, int h);
/* Convert GUI pixels to the display's independent virtual-screen coordinates. */
int histb_video_present_gui(struct histb_video *, struct histb_frame *, int x, int y, int w, int h,
                           unsigned canvas_width, unsigned canvas_height);
void histb_video_release(struct histb_video *, struct histb_frame *);
int histb_video_pause(struct histb_video *, int pause);
int histb_video_reset(struct histb_video *);
int histb_video_eos(struct histb_video *);
int histb_video_drained(struct histb_video *);
int histb_video_close(struct histb_video *);
#ifdef __cplusplus
}
#endif
#endif
