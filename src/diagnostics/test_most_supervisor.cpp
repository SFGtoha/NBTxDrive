// Host-only process orchestration test: no DSI, ECU, network or vehicle code.
#include <assert.h>
#include <errno.h>
#include <stdio.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include <stdlib.h>
namespace xdrive {
static bool supervisedTrace;
static pid_t supervisingParent;
static long long supervisingDeadline;
static long long millis() { struct timespec t; if(clock_gettime(CLOCK_MONOTONIC,&t))return -1; return t.tv_sec*1000LL+t.tv_nsec/1000000; }
}
#include "../native_version.hpp"
#include "most_supervisor.hpp"
static char file[]="/tmp/nbtxdrive-supervisor.XXXXXX";
static int outcome=0;
static int fake(bool) {
    const char* value=getenv("NBT_MOST_MINOR");
    FILE* log=fopen(file,"a"); if(!log) return 15;
    fprintf(log,"%s",value); fclose(log);
    if(outcome==1) return 2; // attached then failed: no fallback
    if(outcome==2){usleep(400000);return 10;} // watchdog: no fallback
    if(outcome==3) return 0;
    return !strcmp(value,"4")?10:0;
}
static void expect(const char* record) {
    FILE* f=fopen(file,"r");char text[16]={0};size_t count=fread(text,1,sizeof(text)-1,f);fclose(f);
    assert(count==strlen(record)&&!strcmp(text,record));
    f=fopen(file,"w");assert(f);fclose(f);
}
int main() {
    const int fd=mkstemp(file);assert(fd>=0);close(fd);
    unsetenv("NBT_MOST_MINOR");unsetenv("NBT_MOST_MAJOR");unsetenv("NBT_MOST_ROLE");
    assert(xdrive::superviseMost("check",fake,false,2000)==0);expect("43");
    outcome=1;assert(xdrive::superviseMost("check",fake,false,2000)==2);expect("4");
    outcome=2;assert(xdrive::superviseMost("check",fake,false,150)==16);expect("4");
    outcome=3;setenv("NBT_MOST_MINOR","3",1);assert(xdrive::superviseMost("check",fake,false,2000)==0);expect("3");
    unlink(file);return 0;
}
