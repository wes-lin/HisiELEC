/* SPDX-License-Identifier: GPL-2.0-or-later */
/*
 * HisiELEC HDMI output control for the standby/wake path.
 *
 * The boot loader and the kernel own the HDMI channel (see
 * /proc/msp/hdmi0: KernelCnt 1, UserCnt 0), so this helper only borrows the
 * driver node long enough to flip AVMUTE or TMDS start/stop, exactly like
 * native/histb-display.c does for the sink capability query.
 *
 * "signal off" is the real standby: it parks the driver event thread first and
 * then powers the TMDS PHY down, so the sink shows "no signal" and the HPD
 * pulse that follows cannot restart the output.
 */
#define HI_HDMI_SUPPORT_2_0
#include <errno.h>
#include <fcntl.h>
#include <linux/fb.h>
#include <stdio.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <unistd.h>
#include "hi_common.h"
#include "drv_hdmi_ioctl.h"

#define HDMI_NODE "/dev/hi_hdmi"
#define HDMI_PROC "/proc/msp/hdmi0"

static int open_hdmi(void)
{
    int fd = open(HDMI_NODE, O_RDWR | O_CLOEXEC);
    if (fd < 0)
        fprintf(stderr, "hisielec-hdmi: open %s: %s\n", HDMI_NODE, strerror(errno));
    return fd;
}

/* AVMUTE keeps the TMDS link up but blanks video and mutes audio. */
static int set_mute(int enable)
{
    DRV_HDMI_AVMUTE_S mute;
    int fd = open_hdmi();
    int ret;

    if (fd < 0)
        return 1;
    memset(&mute, 0, sizeof(mute));
    mute.enHdmiID = HDMI_DEVICE_ID0;
    mute.bAvMute = enable ? HI_TRUE : HI_FALSE;
    ret = ioctl(fd, CMD_HDMI_SET_AVMUTE, &mute);
    close(fd);
    if (ret != HI_SUCCESS) {
        fprintf(stderr, "hisielec-hdmi: SET_AVMUTE(%d) -> %d (%s)\n",
                enable, ret, strerror(errno));
        return 1;
    }
    return 0;
}

static int write_control(const char *path, const char *value)
{
    size_t len = strlen(value);
    ssize_t written;
    int fd = open(path, O_WRONLY | O_CLOEXEC);

    if (fd < 0)
        return -1;
    written = write(fd, value, len);
    close(fd);
    if (written != (ssize_t)len) {
        if (written >= 0)
            errno = EIO;
        return -1;
    }
    return 0;
}

/* Find `token` on the same line as `key` in a small procfs snapshot. */
static int line_has(const char *buf, const char *key, const char *token)
{
    const char *pos = strstr(buf, key);
    size_t len = strlen(token);

    if (!pos)
        return 0;
    pos += strlen(key);
    while (*pos && *pos != '\n') {
        if (!strncmp(pos, token, len))
            return 1;
        pos++;
    }
    return 0;
}

static int read_proc_state(int *thread_running, int *started)
{
    char buf[4096];
    ssize_t len;
    int fd = open(HDMI_PROC, O_RDONLY | O_CLOEXEC);

    if (fd < 0)
        return -1;
    len = read(fd, buf, sizeof(buf) - 1);
    close(fd);
    if (len <= 0)
        return -1;
    buf[len] = '\0';
    *thread_running = line_has(buf, "ThreadRun", "YES");
    *started = line_has(buf, "RunStatus", "START");
    return 0;
}

/* "thread 0/1" drives DRV_HDMI_ThreadStateSet() through the proc debug
 * interface.  With the timer parked the driver ignores HPD/RSEN pulses, which
 * is what keeps a stopped PHY down while the sink re-detects the source. */
static int set_thread(int enable)
{
    return write_control(HDMI_PROC, enable ? "thread 1\n" : "thread 0\n");
}

/* CMD_HDMI_STOP powers the TMDS PHY down, so the sink reports "no signal"
 * instead of holding a black picture.  Cutting the link makes many TVs pulse
 * their HPD line; the driver would answer that from its event thread with a
 * fresh DRV_HDMI_Start and the picture would return within a second.  Parking
 * the thread before the STOP keeps the output down for the whole standby.
 * With HI_HDMI_SUPPORT_2_0 the ioctl payload is the device id, not a struct. */
static int set_signal(int enable)
{
    HDMI_DEVICE_ID_E id = HDMI_DEVICE_ID0;
    int thread_running = 0;
    int started = 0;
    int failed = 0;
    int fd, ret;

    if (enable) {
        if (set_thread(1)) {
            fprintf(stderr, "hisielec-hdmi: thread 1: %s\n", strerror(errno));
            failed = 1;
        }
        /* A boot-time call (or a repeated wake) must not re-run the mode
         * strategy: only start when the driver is not already outputting. */
        if (read_proc_state(&thread_running, &started) == 0 && started)
            return failed;
        fd = open_hdmi();
        if (fd < 0)
            return 1;
        ret = ioctl(fd, CMD_HDMI_START, &id);
        close(fd);
        if (ret != HI_SUCCESS) {
            fprintf(stderr, "hisielec-hdmi: START -> %d (%s)\n", ret, strerror(errno));
            return 1;
        }
        return failed;
    }

    if (set_thread(0)) {
        fprintf(stderr, "hisielec-hdmi: thread 0: %s\n", strerror(errno));
        failed = 1;
    }
    fd = open_hdmi();
    if (fd < 0)
        return 1;
    ret = ioctl(fd, CMD_HDMI_STOP, &id);
    close(fd);
    if (ret != HI_SUCCESS) {
        fprintf(stderr, "hisielec-hdmi: STOP -> %d (%s)\n", ret, strerror(errno));
        return 1;
    }
    return failed;
}

static int set_layer(int enable)
{
    int fd = open("/proc/msp/hifb0", O_WRONLY | O_CLOEXEC);
    const char *command = enable ? "show\n" : "hide\n";
    ssize_t written;

    if (fd < 0) {
        fprintf(stderr, "hisielec-hdmi: open /proc/msp/hifb0: %s\n", strerror(errno));
        return 1;
    }
    written = write(fd, command, strlen(command));
    close(fd);
    if (written != (ssize_t)strlen(command)) {
        fprintf(stderr, "hisielec-hdmi: write hifb0: %s\n", strerror(errno));
        return 1;
    }
    return 0;
}


/* The sink keeps showing the last frame once the layer stops scanning, and
 * AVMUTE freezes that frame permanently on this panel.  The fbcon rebind that
 * follows a clean Kodi exit repaints the console log, so the last scanned
 * frame must be turned black before the layer is hidden.  Clearing both
 * virtual pages also covers the page Mali/HWC left selected. */
static int blank_framebuffer(void)
{
    struct fb_var_screeninfo var;
    struct fb_fix_screeninfo fix;
    size_t stride;
    void *map;
    int fd = open("/dev/fb0", O_RDWR | O_CLOEXEC);

    if (fd < 0) {
        fprintf(stderr, "hisielec-hdmi: open /dev/fb0: %s\n", strerror(errno));
        return 1;
    }
    if (ioctl(fd, FBIOGET_VSCREENINFO, &var) || ioctl(fd, FBIOGET_FSCREENINFO, &fix)) {
        fprintf(stderr, "hisielec-hdmi: query /dev/fb0: %s\n", strerror(errno));
        close(fd);
        return 1;
    }
    stride = (size_t)var.xres * ((var.bits_per_pixel + 7) / 8);
    if (!var.bits_per_pixel || var.bits_per_pixel % 8 || !var.yres || var.yres > 2160 ||
        fix.line_length < stride || fix.smem_len < (size_t)fix.line_length * var.yres ||
        fix.smem_len > 64u * 1024 * 1024) {
        fprintf(stderr, "hisielec-hdmi: unusable framebuffer geometry\n");
        close(fd);
        return 1;
    }
    map = mmap(NULL, fix.smem_len, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    if (map == MAP_FAILED) {
        fprintf(stderr, "hisielec-hdmi: mmap /dev/fb0: %s\n", strerror(errno));
        close(fd);
        return 1;
    }
    /* msync() is rejected by this framebuffer; the mapping is coherent. */
    memset(map, 0, fix.smem_len);
    munmap(map, fix.smem_len);
    close(fd);
    return 0;
}

/* Standby: stop console repaint, scan a black frame, then park the layer.
 * Wake: restore the layer first; Kodi repaints its own splash immediately. */
static int set_screen(int enable)
{
    if (enable) {
        int ret = set_layer(1);

        write_control("/sys/class/graphics/fbcon/cursor_blink", "1\n");
        return ret;
    }

    write_control("/sys/class/graphics/fbcon/cursor_blink", "0\n");
    if (blank_framebuffer()) {
        /* Still hide the layer so a stray frame cannot keep the panel lit. */
        set_layer(0);
        return 1;
    }
    /* Two frames would be 34 ms at 60 Hz; leave room for a slow mode. */
    usleep(150000);
    return set_layer(0);
}

static int parse_on_off(const char *value)
{
    if (!strcmp(value, "on"))
        return 1;
    if (!strcmp(value, "off"))
        return 0;
    return -1;
}

static void usage(void)
{
    fprintf(stderr,
            "usage: hisielec-hdmi mute on|off\n"
            "       hisielec-hdmi screen on|off\n"
            "       hisielec-hdmi signal on|off\n");
}

int main(int argc, char **argv)
{
    int enable;

    if (argc != 3) {
        usage();
        return 2;
    }
    enable = parse_on_off(argv[2]);
    if (enable < 0) {
        usage();
        return 2;
    }
    if (!strcmp(argv[1], "mute"))
        return set_mute(enable);
    if (!strcmp(argv[1], "screen"))
        return set_screen(enable);
    if (!strcmp(argv[1], "signal"))
        return set_signal(enable);
    usage();
    return 2;
}
