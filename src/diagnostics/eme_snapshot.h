#ifndef NBT_EME_SNAPSHOT_H
#define NBT_EME_SNAPSHOT_H

#include <stddef.h>
#include <stdint.h>

// Diagnostic snapshot only. Do not infer drive readiness from RPM or LMV.
static inline int hybridSnapshot(unsigned egs) {
    return egs == 0x0F1F20; // GKEG3HY, X5 xDrive40e report #8
}

// T_GRTB, G_EME2 at 0x3A. Only profiles with a matching DE00 layout.
static inline const char* emeProfile(unsigned id) {
    switch (id) {
    case 0x0F17A0: return "EME_10";
    case 0x0F1D60: return "EME_I12";
    case 0x0F1DE0: return "EME_F18";
    case 0x0F1DF0: return "EME_F45";
    case 0x0F2480: return "EME_F30";
    default: return NULL;
    }
}

// EME_HVPM_DCDC_ANSTEUERUNG: 16 fields, 25 data bytes.
// STAT_FAHRB follows SOC (2 bytes), SOC minimum, charger and external charge.
// Negative means unknown, including any unrecognized response layout.
static inline int emeReady(unsigned id, const uint8_t* reply, size_t size) {
    if (!emeProfile(id) || !reply || size != 28 || reply[0] != 0x62 ||
        reply[1] != 0xDE || reply[2] != 0x00 || reply[8] > 1) return -1;
    return reply[8];
}
#endif
