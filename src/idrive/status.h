#ifndef NBT_XDRIVE_STATUS_H
#define NBT_XDRIVE_STATUS_H
#include <string.h>

static inline unsigned hybridMode(int status, int ready, unsigned function, unsigned qualifier) {
    if (status || (ready != 0 && ready != 1)) return 24;
    if (!ready) return 23;
    if (function == 1 && qualifier == 0x20) return 15;
    if (function == 0 && (qualifier == 0x28 || qualifier == 0x70 || qualifier == 0xE8)) return 14;
    return 9;
}

static inline unsigned xdriveMode(int status,unsigned function,unsigned qualifier,const char* action) {
    if(!strcmp(action,"blocked"))return 12;
    if(!strcmp(action,"unsupported"))return 13;
    if(status==0&&function<=0xFF){
        if(function==1&&qualifier==0x20)return 15;
        if(function==0&&(qualifier==0x28||qualifier==0x70||qualifier==0xE8))return 14;
        if(function==0&&qualifier==0xE0)return 10;
        if(qualifier==0x60)return 11;
    }
    return 9;
}

#endif
