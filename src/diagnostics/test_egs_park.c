#include "egs_park.h"
#include <assert.h>

static void checkPark(unsigned id) {
    unsigned char frame[] = {0x62,0xDA,0x27,0,1,0,0,0,0,0};
    assert(egsPark(id, frame,9));
    assert(!egsPark(id, NULL,9));
    for (unsigned n=0;n<=10;n++)
        if (n!=9) assert(!egsPark(id, frame,n));
    for (unsigned i=0;i<9;i++) {
        unsigned char saved=frame[i];
        for (unsigned j=0;j<256;j++) {
            frame[i]=(unsigned char)j;
            assert(egsPark(id, frame,9)==(j==saved));
        }
        frame[i]=saved;
    }
}

int main(void) {
    const unsigned char park[] = {0x62,0xDA,0x27,0,1,0,0,0,0};
    checkPark(0x0F14B0);
    checkPark(0x0F14B8);
    checkPark(0x0F1F20);
    assert(!egsPark(0, park, sizeof(park)));
    assert(!egsPark(0x0F14B9, park, sizeof(park)));
    return 0;
}
