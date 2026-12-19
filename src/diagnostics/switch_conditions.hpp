#ifndef NBT_XDRIVE_SWITCH_CONDITIONS_HPP
#define NBT_XDRIVE_SWITCH_CONDITIONS_HPP
#include <stdint.h>
#include <vector>

namespace xdrive {
inline bool switchAllowed(bool enable, bool hybrid, int ready, bool checkPark,
                          bool park, bool fresh, const std::vector<uint8_t>& function,
                          const std::vector<uint8_t>& status, const std::vector<uint8_t>& rpm,
                          const std::vector<uint8_t>& speed) {
    if (!fresh || ((hybrid || checkPark) && !park)) return false;
    // The verified 40e reports READY from EME, including electric operation at 0 RPM.
    if (!hybrid && (rpm.size() != 4 || rpm[0] != 0x41 || rpm[1] != 0x0C || !(rpm[2] | rpm[3]) ||
        (rpm[2] == 0xFF && rpm[3] == 0xFF))) return false;
    if (speed.size() != 3 || speed[0] != 0x41 || speed[1] != 0x0D || speed[2] != 0)
        return false;
    const bool known = function.size() == 4 && function[0] == 0x62 &&
        function[1] == 0xDB && function[2] == 0xE1 &&
        status.size() >= 6 && status[0] == 0x62 && status[1] == 0x40 && status[2] == 2;
    const bool awd = known && function[3] == 1 && status[5] == 0x20;
    if (hybrid) {
        const bool off = known && function[3] == 0 &&
            (status[5] == 0x28 || status[5] == 0x70 || status[5] == 0xE8);
        if (ready != 1 || status.size() != 7 || (!awd && !off)) return false;
    }
    return enable || awd;
}
}
#endif
