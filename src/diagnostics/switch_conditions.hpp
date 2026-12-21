#ifndef NBT_XDRIVE_SWITCH_CONDITIONS_HPP
#define NBT_XDRIVE_SWITCH_CONDITIONS_HPP
#include <stdint.h>
#include <vector>

namespace xdrive {
// Only called after switchAllowed denied an action. IDs match the iDrive texts.
inline unsigned blockedMessage(bool hybrid, int ready, bool checkPark, bool park, bool fresh,
        const std::vector<uint8_t>& selector, const std::vector<uint8_t>& function,
        const std::vector<uint8_t>& status, const std::vector<uint8_t>& rpm,
        const std::vector<uint8_t>& speed) {
    if (!fresh) return 44;
    if (speed.size()!=3 || speed[0]!=0x41 || speed[1]!=0x0D || speed[2]==0xFF) return 35;
    if (speed[2]) return 41;
    if ((checkPark || hybrid) && !park) {
        const bool other = selector.size()==9 && selector[0]==0x62 && selector[1]==0xDA &&
            selector[2]==0x27 && selector[4]>=2 && selector[4]<=4;
        return other ? 42 : 43;
    }
    if (hybrid) {
        if (ready!=1) return ready==0 ? 23 : 24;
    } else {
        if (rpm.size()!=4 || rpm[0]!=0x41 || rpm[1]!=0x0C ||
            (rpm[2]==0xFF && rpm[3]==0xFF)) return 34;
        if (!(rpm[2] | rpm[3])) return 26;
    }
    if (function.size()!=4 || function[0]!=0x62 || function[1]!=0xDB ||
        function[2]!=0xE1 || function[3]>1) return 46;
    if (status.size()<6 || (hybrid && status.size()!=7) ||
        status[0]!=0x62 || status[1]!=0x40 || status[2]!=2) return 45;
    if (!function[3] && (status[5]==0x28 || status[5]==0x70 || status[5]==0xE8)) return 47;
    return 45;
}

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
