#include "dde_neutral.h"
#include <assert.h>
#include <string.h>
int main() {
    const uint8_t valid[] = {0x62,0x40,0x2e,0x13,0x88,0x13,0x9c,1,1,0,1,1};
    DdeNeutral d;
    assert(decodeDdeNeutral(valid,sizeof valid,d));
    assert(d.current_centi_percent == 5000 && d.learned_centi_percent == 5020);
    assert(d.neutral == 1 && d.learned == 1 && d.clutch == 0 && d.engine == 1 && d.in_learning_window == 1);
    assert(!decodeDdeNeutral(NULL,sizeof valid,d));
    for (size_t n=0;n<sizeof valid;++n) assert(!decodeDdeNeutral(valid,n,d));
    uint8_t other[sizeof valid]; memcpy(other,valid,sizeof other);
    for (size_t i=0;i<3;++i) {
        other[i] ^= 1; assert(!decodeDdeNeutral(other,sizeof other,d)); other[i] ^= 1;
    }
    for (size_t i=7;i<=11;++i) {
        const uint8_t old=other[i];
        other[i]=2; assert(!decodeDdeNeutral(other,sizeof other,d));
        other[i]=255; assert(!decodeDdeNeutral(other,sizeof other,d));
        other[i]=old;
    }
    other[7]=0; other[9]=1; assert(decodeDdeNeutral(other,sizeof other,d));
    assert(!d.neutral && d.clutch);
    const uint8_t negative[]={0x7f,0x22,0x31}; assert(!decodeDdeNeutral(negative,sizeof negative,d));
    return 0;
}
