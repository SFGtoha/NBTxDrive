#ifndef NBT_XDRIVE_PARK_SETTING_HPP
#define NBT_XDRIVE_PARK_SETTING_HPP

#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>

namespace xdrive {
static const char kParkSetting[] = "/var/opt/hmi/data/rw/NbtXDrive-park-check";

static inline bool parkCheckEnabled() {
    FILE* file = fopen(kParkSetting, "rb");
    if (!file) return true;
    const int value = fgetc(file);
    const int end = fgetc(file);
    const bool disabled = value == '0' && end == EOF && !ferror(file);
    fclose(file);
    return !disabled;
}

static inline bool saveParkCheck(bool enabled) {
    char staged[] = "/var/opt/hmi/data/rw/NbtXDrive-park-check.XXXXXX";
    const int fd = mkstemp(staged);
    if (fd < 0) return false;
    const char value = enabled ? '1' : '0';
    const bool saved = write(fd, &value, 1) == 1 && fsync(fd) == 0;
    const bool closed = close(fd) == 0;
    if (saved && closed && rename(staged, kParkSetting) == 0) return true;
    unlink(staged);
    return false;
}
}
#endif
