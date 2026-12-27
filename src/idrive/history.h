#ifndef NBT_HISTORY_H
#define NBT_HISTORY_H
#include "../native_version.hpp"
#include <errno.h>
#include <stdio.h>
#include <string.h>

// The current switch plus nine previous attempts. Rename within the same RAM filesystem.
static bool rotateSwitch(const char* path) {
    char from[160], to[160];
    for (int i=9; i>0; --i) {
        snprintf(to,sizeof(to),"%s.%d",path,i);
        if (i==1) snprintf(from,sizeof(from),"%s",path);
        else snprintf(from,sizeof(from),"%s.%d",path,i-1);
        if (rename(from,to) && errno!=ENOENT) return false;
    }
    return true;
}

static void recordOutcome(const char* path,long long elapsed,int rc,unsigned mode,const char* result,bool failed) {
    FILE* out=fopen(path,"a");
    if (!out) return;
    fprintf(out,"TRACE menu=" NBTXDRIVE_VERSION " total_ms=%lld rc=%d mode=%u result=%s\n",elapsed,rc,mode,result);
    fclose(out);
    if (!failed) return;
    char temp[160],last[160];
    snprintf(temp,sizeof(temp),"%s.failed.tmp",path);
    snprintf(last,sizeof(last),"%s.failed",path);
    FILE* src=fopen(path,"r");
    if (!src) return;
    FILE* dst=fopen(temp,"w");
    if (dst) {
        char buf[1024];
        size_t n;
        bool ok=true;
        while ((n=fread(buf,1,sizeof(buf),src))!=0) {
            if (fwrite(buf,1,n,dst)!=n) { ok=false; break; }
        }
        if (!fclose(dst) && ok && !ferror(src)) rename(temp,last);
    }
    fclose(src);
}
#endif
