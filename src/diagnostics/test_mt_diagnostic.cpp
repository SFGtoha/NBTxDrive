#include "mt_diagnostic.hpp"
#include <assert.h>
using namespace xdrive;
static std::vector<uint8_t> v(const uint8_t* p, size_t n) { return std::vector<uint8_t>(p,p+n); }
int main() {
    const uint8_t bytes[]={0x62,0x40,0x2e,0x13,0x88,0x13,0x9c,1,1,0,1,1};
    const uint8_t r[]={0x41,0x0c,0x0a,0xc0}, s[]={0x41,0x0d,0};
    std::vector<uint8_t> raw=v(bytes,sizeof bytes), rpm=v(r,sizeof r), speed=v(s,sizeof s);
    const unsigned dsc=0x0F1860,lmv=0x0F1480,dde=0x123456;
    assert(gearboxEvidence(0x0F14B0,dde,raw)==GearboxAutomatic);
    assert(gearboxEvidence(0,dde,raw)==GearboxManualCandidate);
    assert(gearboxEvidence(0,0,raw)==GearboxUnknown);
    assert(mtDryRun(dsc,lmv,0,dde,raw,rpm,speed,true));
    assert(!mtDryRun(dsc,lmv,0x0F14B0,dde,raw,rpm,speed,true));
    assert(!mtDryRun(dsc,lmv,0,dde,raw,rpm,speed,false));
    assert(!mtDryRun(0,lmv,0,dde,raw,rpm,speed,true));
    for (int i=7;i<=10;++i) {
        raw[i]^=1; assert(!mtDryRun(dsc,lmv,0,dde,raw,rpm,speed,true)); raw[i]^=1;
    }
    raw[3]=0xff; assert(gearboxEvidence(0,dde,raw)==GearboxUnknown); raw[3]=bytes[3];
    raw.push_back(0); assert(gearboxEvidence(0,dde,raw)==GearboxUnknown); raw.pop_back();
    speed[2]=1; assert(!mtDryRun(dsc,lmv,0,dde,raw,rpm,speed,true)); speed[2]=0;
    rpm[2]=rpm[3]=0; assert(!mtDryRun(dsc,lmv,0,dde,raw,rpm,speed,true));
    // The production compatibility table remains the authoritative switch guard.
    assert(compatibility(dsc,lmv,0)[0]=='I');
    return 0;
}
