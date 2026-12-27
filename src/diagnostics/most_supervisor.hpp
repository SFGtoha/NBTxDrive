#ifndef NBT_MOST_SUPERVISOR_HPP
#define NBT_MOST_SUPERVISOR_HPP
#include <stdlib.h>
#include <signal.h>
#include <sys/wait.h>

namespace xdrive {
// NoAttach is returned only before a single ECU request is attempted. A
// refusal, detach, registry error, diagnostic error or uncertain write can
// never select the fallback. The parent never creates a DSI connection.
static const int kTransportNoAttach=10;
static volatile sig_atomic_t supervisorInterrupted=0;
static void supervisorSignal(int) { supervisorInterrupted=1; }
typedef int (*MostWorker)(bool);

static int runMostChild(MostWorker worker,bool argument,unsigned minor,long long deadline) {
    if(supervisorInterrupted||millis()<0||millis()>=deadline) return 16;
    puts(minor==4?"TRACE transport attempt=4.4":"TRACE transport attempt=4.3"); fflush(stdout);
    const pid_t parent=getpid();
    const pid_t child=fork();
    if(child<0) return 15;
    if(child==0) {
        signal(SIGINT,SIG_DFL); signal(SIGTERM,SIG_DFL); signal(SIGHUP,SIG_DFL);
        if(setenv("NBT_MOST_MINOR",minor==4?"4":"3",1)) _exit(15);
        supervisedTrace=true;
        supervisingParent=parent;
        supervisingDeadline=deadline;
        _exit(worker(argument));
    }
    int status=0;
    for(;;) {
        const pid_t ended=waitpid(child,&status,WNOHANG);
        if(ended==child) {
            if(supervisorInterrupted) return 130;
            return WIFEXITED(status)?WEXITSTATUS(status):15;
        }
        if(ended<0&&errno!=EINTR) return 15;
        const long long now=millis();
        if(supervisorInterrupted||now<0||now>=deadline) {
            kill(child,SIGKILL);
            pid_t reaped;
            do { reaped=waitpid(child,&status,0); } while(reaped<0&&errno==EINTR);
            if(reaped!=child) return 15;
            return supervisorInterrupted?130:now<0?15:16;
        }
        usleep(20000);
    }
}
static int superviseMost(const char* operation,MostWorker worker,bool argument,unsigned budgetMs) {
    const long long start=millis();
    if(start<0) return 15;
    printf("TRACE worker=" NBTXDRIVE_VERSION " operation=%s monotonic_ms=%lld epoch_s=%lld\n",operation,start,(long long)time(NULL));
    fflush(stdout);
    signal(SIGCHLD,SIG_DFL);
    signal(SIGINT,&supervisorSignal); signal(SIGTERM,&supervisorSignal); signal(SIGHUP,&supervisorSignal);
    const char* explicitMinor=getenv("NBT_MOST_MINOR");
    const char* major=getenv("NBT_MOST_MAJOR");
    const char* role=getenv("NBT_MOST_ROLE");
    unsigned minor=4;
    bool fallback=true;
    if(explicitMinor&&*explicitMinor) {
        if(!strcmp(explicitMinor,"3")) minor=3;
        else if(strcmp(explicitMinor,"4")) { puts("TRACE transport result=invalid_override"); return 2; }
        fallback=false;
    }
    if((major&&*major&&strcmp(major,"4"))||(role&&*role&&strcmp(role,"MOSTSubSystemIntel"))) {
        puts("TRACE transport result=invalid_override"); return 2;
    }
    int rc=runMostChild(worker,argument,minor,start+budgetMs);
    printf("TRACE transport requested=4.%u rc=%d\n",minor,rc); fflush(stdout);
    if(rc==kTransportNoAttach&&minor==4&&fallback&&!supervisorInterrupted) {
        puts("TRACE transport fallback=4.3 reason=no_attach"); fflush(stdout);
        rc=runMostChild(worker,argument,3,start+budgetMs);
        printf("TRACE transport requested=4.3 rc=%d\n",rc); fflush(stdout);
    }
    if(rc==16) puts("TRACE transport result=watchdog_timeout outcome_unknown=1");
    if(rc==130) puts("TRACE transport result=interrupted outcome_unknown=1");
    printf("TRACE total_ms=%lld rc=%d\n",millis()-start,rc);
    fflush(stdout);
    return rc;
}
}
#endif
