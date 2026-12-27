#ifndef NBT_CDS_GEARBOX_HPP
#define NBT_CDS_GEARBOX_HPP
#include <stddef.h>
#include <stdint.h>
#include <string.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include <unistd.h>
#include <sys/stat.h>

namespace xdrive {
// Minimal bounded JSON reader for the original NBT engine.info property. Only
// direct, unique numeric members of its info object establish gearbox type.
class GearboxJson {
    const char* at_;
    int type_, gears_;
    bool info_;
    void ws() { while (*at_==' '||*at_=='\t'||*at_=='\r'||*at_=='\n') ++at_; }
    bool take(char c) { ws(); if (*at_!=c) return false; ++at_; return true; }
    bool string(char* out, size_t capacity) {
        if (!take('"')) return false;
        size_t used=0; bool plain=true;
        while (*at_ && *at_!='"') {
            unsigned char c=(unsigned char)*at_++;
            if (c<32) return false;
            if (c=='\\') {
                plain=false;
                if (!*at_) return false;
                const char esc=*at_++;
                if (esc=='u') {
                    for (int i=0;i<4;++i) {
                        if (!*at_ || !strchr("0123456789abcdefABCDEF",*at_)) return false;
                        ++at_;
                    }
                } else if (!strchr("\"\\/bfnrt",esc)) return false;
            } else if (out && used+1<capacity) out[used++]=(char)c;
            else if(out) plain=false;
        }
        if (*at_!='"') return false;
        ++at_;
        if (out) { if (!plain) return false; out[used]=0; }
        return true;
    }
    bool number(int* result=0) {
        ws(); bool negative=false;
        if (*at_=='-') { negative=true; ++at_; }
        if (*at_<'0'||*at_>'9') return false;
        if (*at_=='0' && at_[1]>='0'&&at_[1]<='9') return false;
        int n=0; bool valid=true;
        while (*at_>='0'&&*at_<='9') { if(n>9999) valid=false; if(valid) n=n*10+(*at_-'0'); ++at_; }
        if (*at_=='.') {
            ++at_; if(*at_<'0'||*at_>'9') return false;
            while(*at_>='0'&&*at_<='9') { if(*at_!='0') valid=false; ++at_; }
        }
        if (*at_=='e'||*at_=='E') {
            valid=false; ++at_; if(*at_=='+'||*at_=='-') ++at_;
            if(*at_<'0'||*at_>'9') return false;
            while(*at_>='0'&&*at_<='9') ++at_;
        }
        if (result) { if (!valid||negative) return false; *result=n; }
        return true;
    }
    bool skip(unsigned depth) {
        if(depth>8) return false;
        ws();
        if(*at_=='{') return object(0,depth+1);
        if(*at_=='[') {
            ++at_; if(take(']')) return true;
            do { if(!skip(depth+1)) return false; } while(take(','));
            return take(']');
        }
        if(*at_=='"') return string(0,0);
        if(!strncmp(at_,"null",4)||!strncmp(at_,"true",4)) { at_+=4; return true; }
        if(!strncmp(at_,"false",5)) { at_+=5; return true; }
        return number();
    }
    // mode 1: root; mode 2: info object; mode 0: unrelated object.
    bool object(unsigned mode,unsigned depth) {
        if(depth>8||!take('{')) return false;
        if(take('}')) return true;
        do {
            char key[96];
            if (!string(mode?key:0,sizeof(key))||!take(':')) return false;
            if(mode==1&&!strcmp(key,"info")) {
                if(info_) return false;
                info_=true;
                if(!object(2,depth+1)) return false;
            } else if(mode==2&&!strcmp(key,"gearboxType")) {
                if(type_!=-1||!number(&type_)) return false;
            } else if(mode==2&&!strcmp(key,"numberOfGears")) {
                if(gears_!=-1||!number(&gears_)) return false;
            } else if(!skip(depth+1)) return false;
        } while(take(','));
        return take('}');
    }
public:
    explicit GearboxJson(const char* json):at_(json),type_(-1),gears_(-1),info_(false) {}
    bool manual(unsigned& gears) {
        if(!at_||!object(1,0)) return false;
        ws();
        if(*at_||!info_||type_!=0||gears_<4||gears_>8) return false;
        gears=(unsigned)gears_; return true;
    }
};

static const char* const cdsGearboxFile="/fs/ram3/nbt-xdrive-gearbox.info";
inline long long gearboxClockMs() {
    struct timespec now;
    if(clock_gettime(CLOCK_MONOTONIC,&now)) return -1;
    return now.tv_sec*1000LL+now.tv_nsec/1000000;
}
inline void clearGearboxCds() { unlink(cdsGearboxFile); }
inline bool saveManualCds(unsigned gears) {
    const long long now=gearboxClockMs();
    if(now<0||gears<4||gears>8) return false;
    char path[]="/fs/ram3/nbt-xdrive-gearbox.XXXXXX";
    const int fd=mkstemp(path);
    if(fd<0) return false;
    FILE* stream=fdopen(fd,"w");
    if(!stream) { close(fd); unlink(path); return false; }
    bool good=fprintf(stream,"CDS-MT %u %lld\n",gears,now)>0;
    if(fclose(stream)!=0) good=false;
    if(good&&rename(path,cdsGearboxFile)==0) return true;
    unlink(path); return false;
}
inline bool freshManualCds(unsigned* gearCount=0) {
    struct stat status;
    if(lstat(cdsGearboxFile,&status)!=0||!S_ISREG(status.st_mode)||status.st_size<=0||status.st_size>80) return false;
    FILE* stream=fopen(cdsGearboxFile,"r");
    if(!stream) return false;
    long long stamp=-1; unsigned gears=0; char extra=0;
    const int fields=fscanf(stream,"CDS-MT %u %lld %c",&gears,&stamp,&extra);
    fclose(stream);
    const long long now=gearboxClockMs();
    // The HMI requests a fresh property at each operation. The bounded age
    // allows two discovery attempts plus a silent EGS query but rejects stale RAM data.
    if(fields!=2||gears<4||gears>8||stamp<0||now<stamp||now-stamp>28000) return false;
    if(gearCount) *gearCount=gears;
    return true;
}
}
#endif
