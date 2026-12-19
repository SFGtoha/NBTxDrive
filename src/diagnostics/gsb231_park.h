#ifndef NBT_GSB231_PARK_H
#define NBT_GSB231_PARK_H

#include <stddef.h>
#include <string.h>

// GSB231 only. DA27 reports the display and selector, not mechanical lock.
// Accept only the complete stationary P response recorded on the F15.
static inline int gsb231Park(const unsigned char* reply, size_t length) {
    static const unsigned char park[] = {0x62, 0xDA, 0x27, 0, 1, 0, 0, 0, 0};
    return reply && length == sizeof(park) && memcmp(reply, park, sizeof(park)) == 0;
}
#endif
