#include "../diagnostics/compatibility.hpp"
#include "../diagnostics/eme_snapshot.h"
#include "status.h"
#include <assert.h>

int main() {
    using namespace xdrive;
    const unsigned dsc=0x0F1BD0, lmv=0x0F1480, egs=0x0F1F20, eme=0x0F1DE0;
    assert(!strcmp(compatibility(dsc,lmv,egs,eme),"Verified (read-only)"));
    assert(!strcmp(compatibility(dsc,lmv,egs),"Diagnostic only"));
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
    assert(hybridMode(0,1,1,0xE0)==9);
    assert(hybridMode(0,1,0x100,0x100)==9);
    assert(xdriveMode(0,1,0x20,"")==15);
    assert(xdriveMode(0,0,0xE8,"")==14);
    return 0;
}
