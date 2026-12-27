#ifndef NBT_DDE_NEUTRAL_H
#define NBT_DDE_NEUTRAL_H
#include <stddef.h>
#include <stdint.h>

// Diagnostic-only interpretation of the supplied DDE SGBDs. Not a vehicle compatibility gate.
struct DdeNeutral {
    unsigned current_centi_percent, learned_centi_percent;
    unsigned neutral, learned, clutch, engine, in_learning_window;
};

inline bool decodeDdeNeutral(const uint8_t* p, size_t n, DdeNeutral& out) {
    if (!p || n < 12 || p[0] != 0x62 || p[1] != 0x40 || p[2] != 0x2e) return false;
    for (size_t i = 7; i <= 11; ++i) if (p[i] > 1) return false;
    DdeNeutral v;
    v.current_centi_percent = ((unsigned)p[3] << 8) | p[4];
    v.learned_centi_percent = ((unsigned)p[5] << 8) | p[6];
    v.neutral = p[7]; v.learned = p[8]; v.clutch = p[9];
    v.engine = p[10]; v.in_learning_window = p[11];
    out = v;
    return true;
}
#endif
