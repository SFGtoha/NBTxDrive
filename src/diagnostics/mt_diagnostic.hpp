#ifndef NBT_MT_DIAGNOSTIC_HPP
#define NBT_MT_DIAGNOSTIC_HPP
#include "dde_neutral.h"
#include "compatibility.hpp"
#include <vector>

namespace xdrive {
// No missing-reply heuristic ever grants permission to switch. A learned
// DDE neutral signal with no responding EGS is only an MT candidate.
enum GearboxEvidence { GearboxUnknown, GearboxAutomatic, GearboxManualCandidate };
inline bool conventionalPair(unsigned dsc, unsigned lmv) {
    for (size_t i=0; i<sizeof(verified)/sizeof(verified[0]); ++i)
        if (verified[i].dsc==dsc && verified[i].lmv==lmv && !verified[i].requiredEme) return true;
    return false;
}
inline bool neutralRecord(const std::vector<uint8_t>& raw, DdeNeutral& state) {
    return raw.size()==12 && decodeDdeNeutral(&raw[0],raw.size(),state) &&
        state.current_centi_percent <= 10000 && state.learned_centi_percent <= 10000;
}
inline GearboxEvidence gearboxEvidence(unsigned egs, unsigned dde, const std::vector<uint8_t>& raw) {
    if (egs) return GearboxAutomatic;
    DdeNeutral state;
    if (dde && neutralRecord(raw,state) && state.learned==1) return GearboxManualCandidate;
    return GearboxUnknown;
}
inline const char* gearboxName(GearboxEvidence value) {
    if (value==GearboxAutomatic) return "Automatic";
    if (value==GearboxManualCandidate) return "Manual candidate";
    return "Unknown";
}
// Dry-run only. These are candidate conditions to verify independently on MT
// hardware; never use this result to bypass the verified EGS Park gate.
inline bool mtDryRun(unsigned dsc, unsigned lmv, unsigned egs, unsigned dde,
                     const std::vector<uint8_t>& raw, const std::vector<uint8_t>& rpm,
                     const std::vector<uint8_t>& speed, bool fresh) {
    DdeNeutral state;
    return fresh && conventionalPair(dsc,lmv) && gearboxEvidence(egs,dde,raw)==GearboxManualCandidate &&
        neutralRecord(raw,state) && state.neutral==1 && state.clutch==0 && state.engine==1 &&
        rpm.size()==4 && rpm[0]==0x41 && rpm[1]==0x0C && (rpm[2]||rpm[3]) && !(rpm[2]==0xFF&&rpm[3]==0xFF) &&
        speed.size()==3 && speed[0]==0x41 && speed[1]==0x0D && speed[2]==0;
}
}
#endif
