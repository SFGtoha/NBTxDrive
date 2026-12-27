#ifndef NBT_XDRIVE_STATUS_H
#define NBT_XDRIVE_STATUS_H
#include <string.h>
#include <stdio.h>

// Only affects the displayed result. Eligibility is computed separately.
struct PollDiagnostic {
    unsigned error, reason;
    bool rejected;
    PollDiagnostic():error(0),reason(0),rejected(false) {}
    void observe(const char* line) {
        if(!strncmp(line,"TRACE transport attempt=",24)){error=reason=0;rejected=false;return;}
        if (strstr(line,"no MOST diagnostic tunnel") || strstr(line,"TRACE MOST start failed")) {
            error=29;
            return;
        }
        if ((!strncmp(line,"XDRIVE GEARBOX Manual",21)) && error==32) error=0;
        unsigned code;
        if (sscanf(line,"XDRIVE BLOCK_REASON %u",&code)==1 &&
            (code==23 || code==24 || code==26 || code==34 || code==35 || (code>=41 && code<=50)))
            reason=code;
        unsigned ecu,service,id;
        if (sscanf(line,"TRACE ecu=%x service=%x id=%x",&ecu,&service,&id)!=3) return;
        if (strstr(line," result=reply ")) return;
        if (service==0x2E) {
            rejected=strstr(line," result=ecu_negative ")!=NULL;
            return;
        }
        if (error) return;
        if (strstr(line," result=ecu_negative ")) error=37;
        else if (strstr(line," result=timeout "))
            error=ecu==0x29 ? 30 : ecu==0x19 ? 31 : ecu==0x18 ? 32 :
                  ecu==0x3A ? 33 : ecu==0x12 && id==0x0C ? 34 :
                  ecu==0x12 && id==0x0D ? 35 : 38;
        else error=38;
    }
    unsigned display(unsigned mode,const char* action) const {
        if (!strcmp(action,"accepted")) return mode;
        if (rejected) return 36;
        if (!strcmp(action,"no-ack")) return 39;
        if (!strcmp(action,"unconfirmed")) return 40;
        if (reason && !strcmp(action,"blocked")) return error ? error : reason;
        if (error && (mode==9 || mode==12 || mode==13 || mode==17 || mode==24))
            return error;
        return mode;
    }
};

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
