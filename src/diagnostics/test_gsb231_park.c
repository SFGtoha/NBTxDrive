#include "gsb231_park.h"
#include <assert.h>

int main(void) {
    unsigned char frame[] = {0x62,0xDA,0x27,0,1,0,0,0,0,0};
    assert(gsb231Park(frame,9));
    assert(!gsb231Park(NULL,9));
    for (unsigned n=0;n<=10;n++)
        if (n!=9) assert(!gsb231Park(frame,n));
    for (unsigned i=0;i<9;i++) {
        unsigned char saved=frame[i];
        for (unsigned j=0;j<256;j++) {
            frame[i]=(unsigned char)j;
            assert(gsb231Park(frame,9)==(j==saved));
        }
        frame[i]=saved;
    }
    return 0;
}
