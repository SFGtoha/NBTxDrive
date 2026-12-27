#ifndef NBT_XDRIVE_COMPATIBILITY_HPP
#define NBT_XDRIVE_COMPATIBILITY_HPP

#include <stddef.h>
#include <stdint.h>
#include <vector>

namespace xdrive {
struct Configuration {
    unsigned dsc, lmv, egs;
    unsigned requiredEme; // Zero on conventional drivetrains.
};

// Only add complete combinations verified on the vehicle.
static const Configuration verified[] = {
    {0x0F1BD0, 0x0F1480, 0x0F14B0, 0}, // X5 F15 2014, NBT_M15392A
    {0x0F1BD0, 0x0F1480, 0x0F14B8, 0}, // X5 F15 2016, NBT_L15325B (P snapshot, #5)
    {0x0F1BD0, 0x0F1480, 0x0F1F20, 0x0F1DE0}, // X5 F15 40e, #8
    {0x0F1860, 0x0F1480, 0x0F14B0, 0}, // 428i and F34 (#2, #3), P snapshot on 428i
    {0x0F1620, 0x0F1480, 0x0F14B0, 0}, // X3 F25 2013, HU_NBT SWFL 003.009.004
};

inline unsigned softwareId(const std::vector<uint8_t>& data, size_t offset = 0) {
    if (data.size() < offset + 3 || data.size() > offset + 7) return 0;
    const size_t start = data.size() - 3;
    for (size_t i = offset; i < start; ++i)
        if (data[i] != 0) return 0;
    const unsigned id = (data[start] << 16) | (data[start + 1] << 8) | data[start + 2];
    return id == 0xFFFFFF ? 0 : id;
}

inline unsigned identitySoftwareId(const std::vector<uint8_t>& raw) {
    if(raw.size()<6||raw[0]!=0x62||raw[1]!=0xf1||raw[2]!=0x50) return 0;
    return softwareId(raw,3);
}

inline const char* compatibility(unsigned dsc, unsigned lmv, unsigned egs, unsigned eme = 0) {
    if (!dsc || !lmv || !egs) return "Identification failed";
    for (size_t i = 0; i < sizeof(verified) / sizeof(verified[0]); ++i) {
        const Configuration& row = verified[i];
        if (row.dsc != dsc || row.lmv != lmv || row.egs != egs) continue;
        if (row.requiredEme && !eme) return "Identification failed";
        if (row.requiredEme != eme) return "Diagnostic only";
        return "Verified";
    }
    return "Diagnostic only";
}
}
#endif
