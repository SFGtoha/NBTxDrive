#include "../diagnostics/compatibility.hpp"
#include "../diagnostics/eme_snapshot.h"
#include "status.h"
#include "../diagnostics/switch_conditions.hpp"
#include <assert.h>

int main() {
    using namespace xdrive;
    const unsigned dsc=0x0F1BD0, lmv=0x0F1480, egs=0x0F1F20, eme=0x0F1DE0;
    assert(!strcmp(compatibility(dsc,lmv,egs,eme),"Verified"));
    assert(!strcmp(compatibility(dsc,lmv,egs),"Identification failed"));
    assert(!strcmp(compatibility(dsc,lmv,egs,0x0F2480),"Diagnostic only"));
    assert(!strcmp(compatibility(dsc,0,egs,eme),"Identification failed"));
    assert(!strcmp(compatibility(dsc,lmv,0x0F14B0),"Verified"));
    assert(!strcmp(compatibility(dsc,lmv,0x0F14B8),"Verified"));
    assert(!strcmp(compatibility(0x0F1860,lmv,0x0F14B0),"Verified"));
    assert(!strcmp(compatibility(0x0F1620,lmv,0x0F14B0),"Verified"));
    assert(hybridMode(0,-1,1,0x20)==24);
    assert(hybridMode(1,1,1,0x20)==24);
    assert(hybridMode(0,0,1,0xE0)==23);
    assert(hybridMode(0,1,1,0x20)==15);
    assert(hybridMode(0,1,0,0xE8)==14);
    assert(hybridMode(0,1,1,0xE0)==9);
    assert(hybridMode(0,1,0x100,0x100)==9);
    assert(xdriveMode(0,1,0x20,"")==15);
    assert(xdriveMode(0,0,0xE8,"")==14);
    std::vector<uint8_t> f{0x62,0xDB,0xE1,1}, l{0x62,0x40,2,9,0xC4,0x20,0x0F};
    std::vector<uint8_t> rpm{0x41,0x0C,0x12,0xBC}, speed{0x41,0x0D,0}, empty;
    assert(switchAllowed(false,true,1,true,true,true,f,l,rpm,speed));
    for (int on=0;on<=1;++on) {
        assert(!switchAllowed(on,true,0,true,true,true,f,l,rpm,speed));
        assert(!switchAllowed(on,true,-1,true,true,true,f,l,rpm,speed));
        assert(!switchAllowed(on,true,1,false,false,true,f,l,rpm,speed));
        assert(!switchAllowed(on,true,1,true,true,false,f,l,rpm,speed));
        assert(!switchAllowed(on,true,1,true,true,true,empty,l,rpm,speed));
        assert(!switchAllowed(on,true,1,true,true,true,f,empty,rpm,speed));
        assert(!switchAllowed(on,false,-1,true,true,true,f,l,empty,speed));
        assert(!switchAllowed(on,true,1,true,true,true,f,l,rpm,empty));
        assert(switchAllowed(on,true,1,true,true,true,f,l,{0x41,0x0C,0,0},speed));
        assert(!switchAllowed(on,false,-1,true,true,true,f,l,{0x41,0x0C,0,0},speed));
        assert(!switchAllowed(on,true,0,true,true,true,f,l,{0x41,0x0C,0,0},speed));
        assert(!switchAllowed(on,false,-1,true,true,true,f,l,{0x41,0x0C,255,255},speed));
        assert(!switchAllowed(on,true,1,true,true,true,f,l,rpm,{0x41,0x0D,1}));
    }
    f[3]=0; l[5]=0xE8;
    assert(switchAllowed(true,true,1,true,true,true,f,l,rpm,speed));
    assert(switchAllowed(true,true,1,true,true,true,f,l,{0x41,0x0C,0,0},speed));
    assert(!switchAllowed(false,true,1,true,true,true,f,l,rpm,speed));
    std::vector<uint8_t> gear{0x62,0xDA,0x27,0,2,0,0,0,0};
    for (int i=2;i<=4;i++) {
        gear[4]=i;
        assert(blockedMessage(false,-1,true,false,true,gear,f,l,rpm,speed)==42);
    }
    assert(blockedMessage(false,-1,true,false,true,empty,f,l,rpm,speed)==43);
    assert(blockedMessage(false,-1,true,false,true,gear,f,l,rpm,{0x41,0x0D,3})==41);
    assert(blockedMessage(false,-1,true,true,true,gear,f,l,rpm,empty)==35);
    assert(blockedMessage(false,-1,true,true,true,gear,f,l,empty,speed)==34);
    assert(blockedMessage(false,-1,true,true,true,gear,f,l,{0x41,0x0C,0,0},speed)==26);
    assert(blockedMessage(true,0,true,true,true,gear,f,l,empty,speed)==23);
    assert(blockedMessage(true,-1,true,true,true,gear,f,l,empty,speed)==24);
    assert(blockedMessage(false,-1,true,true,false,gear,f,l,rpm,speed)==44);
    assert(blockedMessage(false,-1,true,true,true,gear,f,empty,rpm,speed)==45);
    assert(blockedMessage(false,-1,true,true,true,gear,empty,l,rpm,speed)==46);
    assert(blockedMessage(false,-1,true,true,true,gear,f,l,rpm,speed)==47);
    PollDiagnostic diag;
    diag.observe("XDRIVE BLOCK_REASON 42");
    assert(diag.display(12,"blocked")==42);
    diag.observe("TRACE ecu=19 service=22 id=4002 elapsed_ms=1200 result=timeout pending=0");
    assert(diag.display(12,"blocked")==31);
    assert(diag.display(14,"accepted")==14);
    assert(diag.display(14,"no-ack")==39);
    assert(diag.display(15,"unconfirmed")==40);
    diag.observe("TRACE ecu=29 service=2E id=DBE1 elapsed_ms=20 result=ecu_negative pending=0");
    assert(diag.display(14,"no-ack")==36);
    PollDiagnostic missing;
    missing.observe("XDRIVE no MOST diagnostic tunnel");
    assert(missing.display(17,"")==29);
    return 0;
}
