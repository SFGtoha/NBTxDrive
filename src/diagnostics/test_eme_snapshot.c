#include "eme_snapshot.h"
#include <assert.h>

int main(void) {
    const unsigned profiles[] = {0x0F17A0,0x0F1D60,0x0F1DE0,0x0F1DF0,0x0F2480};
    uint8_t frame[29] = {0x62,0xDE,0,0,0,0,0,1,0,1};
    assert(hybridSnapshot(0x0F1F20));
    assert(!hybridSnapshot(0) && !hybridSnapshot(0x0F14B0) && !hybridSnapshot(0x0F14B8));
    for (size_t n=0; n<sizeof(profiles)/sizeof(profiles[0]); ++n) {
        const unsigned id = profiles[n];
        assert(emeReady(id,NULL,28)==-1);
        for (size_t len=0; len<=29; ++len)
            if (len!=28) assert(emeReady(id,frame,len)==-1);
        for (int value=0; value<256; ++value) {
            frame[8]=(uint8_t)value;
            assert(emeReady(id,frame,28)==(value<2 ? value : -1));
        }
        frame[8]=1;
        for (int j=0; j<3; ++j) {
            frame[j]^=1;
            assert(emeReady(id,frame,28)==-1);
            frame[j]^=1;
        }
    }
    assert(emeReady(0,frame,28)==-1 && emeReady(0x0F2060,frame,28)==-1);
    return 0;
}
