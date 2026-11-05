/* SPDX-License-Identifier: GPL-2.0-or-later */
/*
 * HisiELEC standby power-key watcher.
 *
 * Kodi consumes the remote while it runs, so nothing would bring the box back
 * from display standby. This daemon stays resident, listens on every evdev
 * node (several readers per device are allowed, it never grabs them) and only
 * reacts when the standby flag written by hisielec-standby.sh exists.
 *
 * Wake path: let systemd start the Kodi unit; its ExecStartPre restarts the
 * TMDS output and restores the layer, and also clears the flag.
 */
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <linux/input.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/epoll.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#define INPUT_DIR "/dev/input"
#define STANDBY_FLAG "/run/hisielec-standby"
#define SERVICE "hisielec.service"
#define DEBOUNCE_MS 1500
#define RESCAN_MS 2000
#define MAX_DEVICES 32

struct device {
    int fd;
    char path[64];
    char name[64];
};

static struct device devices[MAX_DEVICES];
static int device_count;
static char helper[PATH_MAX] = "hisielec-hdmi";
static int probe;
static long last_wake_ms;

static void on_signal(int signo)
{
    (void)signo;
    /* Only used to break out of epoll_wait; the flag lives in poll()'s EINTR. */
    _exit(0);
}

static long now_ms(void)
{
    struct timespec ts;

    clock_gettime(CLOCK_MONOTONIC, &ts);
    return ts.tv_sec * 1000L + ts.tv_nsec / 1000000L;
}

static void resolve_helper(void)
{
    char self[PATH_MAX];
    ssize_t len = readlink("/proc/self/exe", self, sizeof(self) - 1);
    char *slash;

    if (len <= 0)
        return;
    self[len] = '\0';
    slash = strrchr(self, '/');
    if (!slash)
        return;
    slash[1] = '\0';
    snprintf(helper, sizeof(helper), "%shisielec-hdmi", self);
}

static int is_power_key(unsigned int code)
{
    switch (code) {
    case KEY_POWER:
    case KEY_POWER2:
    case KEY_SLEEP:
    case KEY_SUSPEND:
    case KEY_WAKEUP:
        return 1;
    default:
        return 0;
    }
}

static int run(char *const argv[])
{
    pid_t pid = fork();
    int status;

    if (pid < 0) {
        fprintf(stderr, "hisielec-powerd: fork: %s\n", strerror(errno));
        return -1;
    }
    if (pid == 0) {
        execvp(argv[0], argv);
        _exit(127);
    }
    while (waitpid(pid, &status, 0) < 0 && errno == EINTR)
        ;
    return WIFEXITED(status) ? WEXITSTATUS(status) : -1;
}

static void wake(void)
{
    /* A quick exit/standby/exit sequence can trip StartLimitBurst, so clear a
     * rate-limit failure before starting. Real crash loops still stop because
     * only a power key reaches this point. The unit's ExecStartPre restarts the
     * TMDS output and restores the display layer. */
    char *reset[] = { "systemctl", "reset-failed", SERVICE, NULL };
    char *start[] = { "systemctl", "start", SERVICE, NULL };

    run(reset);
    if (run(start))
        fprintf(stderr, "hisielec-powerd: cannot start %s\n", SERVICE);
}

static int standby_fresh(void)
{
    struct stat info;

    if (stat(STANDBY_FLAG, &info) != 0)
        return 0;
    /* Ignore the tail of the keypress that just sent Kodi to standby. */
    return time(NULL) - info.st_mtime < 2;
}

static void handle_key(const char *source, unsigned int code)
{
    long now = now_ms();

    if (!is_power_key(code))
        return;
    if (access(STANDBY_FLAG, F_OK) != 0) {
        if (probe)
            fprintf(stderr, "%s: power key %u ignored (Kodi is running)\n",
                    source, code);
        return;
    }
    if (standby_fresh())
        return;
    if (now - last_wake_ms < DEBOUNCE_MS)
        return;
    last_wake_ms = now;
    fprintf(stderr, "%s: power key %u -> wake\n", source, code);
    wake();
}

static void remove_device(int epfd, struct device *dev)
{
    if (dev->fd < 0)
        return;
    epoll_ctl(epfd, EPOLL_CTL_DEL, dev->fd, NULL);
    close(dev->fd);
    dev->fd = -1;
    fprintf(stderr, "hisielec-powerd: stopped watching %s\n", dev->path);
}

static void read_device(int epfd, struct device *dev)
{
    struct input_event events[32];
    ssize_t len;
    size_t i, count;

    for (;;) {
        len = read(dev->fd, events, sizeof(events));
        if (len < 0) {
            if (errno == EINTR)
                continue;
            if (errno != EAGAIN && errno != EWOULDBLOCK) {
                fprintf(stderr, "hisielec-powerd: %s: %s\n", dev->path,
                        strerror(errno));
                remove_device(epfd, dev);
            }
            return;
        }
        if (len == 0) {
            remove_device(epfd, dev);
            return;
        }
        count = (size_t)len / sizeof(events[0]);
        for (i = 0; i < count; i++) {
            if (events[i].type != EV_KEY)
                continue;
            if (probe)
                fprintf(stderr, "%s [%s] code=%u value=%d\n", dev->path,
                        dev->name, events[i].code, events[i].value);
            if (events[i].value == 1)
                handle_key(dev->path, events[i].code);
        }
        if ((size_t)len < sizeof(events))
            return;
    }
}

static int device_known(const char *path)
{
    int i;

    for (i = 0; i < device_count; i++)
        if (devices[i].fd >= 0 && !strcmp(devices[i].path, path))
            return 1;
    return 0;
}

static void rescan(int epfd)
{
    DIR *dir = opendir(INPUT_DIR);
    struct dirent *entry;
    char path[64];
    char name[64];
    char namepath[80];
    struct epoll_event event;
    int fd, slot;

    if (!dir)
        return;
    while ((entry = readdir(dir)) != NULL) {
        if (strncmp(entry->d_name, "event", 5) != 0)
            continue;
        snprintf(path, sizeof(path), INPUT_DIR "/%s", entry->d_name);
        if (device_known(path))
            continue;
        for (slot = 0; slot < device_count; slot++)
            if (devices[slot].fd < 0)
                break;
        if (slot == MAX_DEVICES)
            continue;
        fd = open(path, O_RDONLY | O_NONBLOCK | O_CLOEXEC);
        if (fd < 0)
            continue;
        name[0] = '\0';
        snprintf(namepath, sizeof(namepath), "/sys/class/input/%s/device/name",
                 entry->d_name);
        {
            int namefd = open(namepath, O_RDONLY | O_CLOEXEC);
            if (namefd >= 0) {
                ssize_t got = read(namefd, name, sizeof(name) - 1);
                if (got > 0) {
                    name[got] = '\0';
                    name[strcspn(name, "\n")] = '\0';
                }
                close(namefd);
            }
        }
        memset(&event, 0, sizeof(event));
        event.events = EPOLLIN;
        event.data.ptr = &devices[slot];
        if (epoll_ctl(epfd, EPOLL_CTL_ADD, fd, &event) != 0) {
            close(fd);
            continue;
        }
        devices[slot].fd = fd;
        snprintf(devices[slot].path, sizeof(devices[slot].path),
                 "%s", path);
        snprintf(devices[slot].name, sizeof(devices[slot].name),
                 "%s", name);
        fprintf(stderr, "hisielec-powerd: watching %s [%s]\n",
                devices[slot].path, devices[slot].name);
        if (slot == device_count)
            device_count++;
    }
    closedir(dir);
}

int main(int argc, char **argv)
{
    struct epoll_event events[32];
    struct epoll_event *event;
    int epfd;
    long last_scan = 0;

    if (argc == 2 && !strcmp(argv[1], "--probe"))
        probe = 1;
    else if (argc != 1) {
        fprintf(stderr, "usage: hisielec-powerd [--probe]\n");
        return 2;
    }
    resolve_helper();
    signal(SIGTERM, on_signal);
    signal(SIGINT, on_signal);
    signal(SIGPIPE, SIG_IGN);

    epfd = epoll_create1(EPOLL_CLOEXEC);
    if (epfd < 0) {
        fprintf(stderr, "hisielec-powerd: epoll_create1: %s\n", strerror(errno));
        return 1;
    }

    for (;;) {
        int ready = epoll_wait(epfd, events, 32, RESCAN_MS);
        int i;

        if (ready < 0) {
            if (errno == EINTR)
                continue;
            fprintf(stderr, "hisielec-powerd: epoll_wait: %s\n", strerror(errno));
            break;
        }
        for (i = 0; i < ready; i++) {
            event = &events[i];
            if (event->events & (EPOLLHUP | EPOLLERR))
                remove_device(epfd, event->data.ptr);
            else
                read_device(epfd, event->data.ptr);
        }
        if (now_ms() - last_scan >= RESCAN_MS) {
            rescan(epfd);
            last_scan = now_ms();
        }
    }
    return 0;
}
