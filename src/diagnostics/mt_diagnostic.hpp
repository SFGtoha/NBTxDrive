#ifndef NBT_MT_DIAGNOSTIC_HPP
#define NBT_MT_DIAGNOSTIC_HPP
#include "dde_neutral.h"
#include "compatibility.hpp"
#include "cds_gearbox.hpp"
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
// These DDE software indices resolve to the three SGBD variants for which
// STATUS_NULLGANG_ERKENNUNG (402E) has the same documented definition.
inline bool documentedDde(unsigned id) {
    switch(id) {
    case 0x0F1740: case 0x0F18A0: case 0x0F1920: // D72N47A0
    case 0x0F1F70: case 0x0F1F80: // D75BX7A0
    case 0x0F1F90: case 0x0F1FA0: // D70BX7A0
        return true;
    default: return false;
    }
}
inline bool manualProfile(unsigned dsc,unsigned lmv,unsigned egs,unsigned dde,
                          const std::vector<uint8_t>& raw,bool egsSilent,bool positiveCds) {
    // Positive CDS is mandatory. EGS silence corroborates it; any response or
    // transport failure contradicts/invalidates the manual path.
    return positiveCds&&egsSilent&&conventionalPair(dsc,lmv)&&documentedDde(dde)&&
        gearboxEvidence(egs,dde,raw)==GearboxManualCandidate;
}
// Common read-only neutral condition, also applied at the manual action gate.
// Automatic gearbox switching retains its original EGS Park handling.
inline bool mtDryRun(unsigned dsc, unsigned lmv, unsigned egs, unsigned dde,
                     const std::vector<uint8_t>& raw, const std::vector<uint8_t>& rpm,
                     const std::vector<uint8_t>& speed, bool fresh) {
    DdeNeutral state;
    return fresh && conventionalPair(dsc,lmv) && gearboxEvidence(egs,dde,raw)==GearboxManualCandidate &&
        neutralRecord(raw,state) && state.neutral==1 && state.clutch==0 && state.engine==1 &&
        rpm.size()==4 && rpm[0]==0x41 && rpm[1]==0x0C && (rpm[2]||rpm[3]) && !(rpm[2]==0xFF&&rpm[3]==0xFF) &&
        speed.size()==3 && speed[0]==0x41 && speed[1]==0x0D && speed[2]==0;
}
inline bool manualActionAllowed(unsigned dsc,unsigned lmv,unsigned egs,unsigned dde,
             const std::vector<uint8_t>& raw,const std::vector<uint8_t>& rpm,
             const std::vector<uint8_t>& speed,bool fresh,bool egsSilent,bool positiveCds,
             const std::vector<uint8_t>& function,const std::vector<uint8_t>& status,bool enable) {
    if(!manualProfile(dsc,lmv,egs,dde,raw,egsSilent,positiveCds)||
       !mtDryRun(dsc,lmv,egs,dde,raw,rpm,speed,fresh)) return false;
    const unsigned rpm4=((unsigned)rpm[2]<<8)|rpm[3];
    if(rpm4<1600||rpm4>8000) return false;
    const bool known=function.size()==4&&function[0]==0x62&&function[1]==0xdb&&function[2]==0xe1&&
        status.size()>=6&&status[0]==0x62&&status[1]==0x40&&status[2]==2;
    const bool on=known&&function[3]==1&&status[5]==0x20;
    const bool off=known&&function[3]==0&&(status[5]==0x28||status[5]==0x70||status[5]==0xe8);
    // For MT both directions require an understood starting state.
    return enable ? (on||off) : on;
}

}
#endif
