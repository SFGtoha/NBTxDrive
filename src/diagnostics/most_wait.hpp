#ifndef NBT_MOST_WAIT_HPP
#define NBT_MOST_WAIT_HPP
#include "../native_version.hpp"
#include <pthread.h>
#include <time.h>
#include <errno.h>
#include <unistd.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <vector>

namespace xdrive {
static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t changed;
static unsigned tunnel, ecu, pending, outerError;
static bool answered, waiting, linkUp, linkLost;
static bool everAttached, registrySeen, linkInvalid, discoveryNoAttach, supervisedTrace;
static unsigned selectedTunnel;
static pid_t supervisingParent;
static long long supervisingDeadline;
static const char* lastResultCode="unknown";
static unsigned lastNrc;
static bool lastSilent; // an unanswered request while transport stayed up, not a send/link/ECU error
static std::vector<uint8_t> expected, result;
static long long startedMs;

static long long millis() {
    struct timespec t;
    if (clock_gettime(CLOCK_MONOTONIC, &t)) return -1;
    return t.tv_sec * 1000LL + t.tv_nsec / 1000000;
}

static long long remainingWorkerMs() {
    if(!supervisingDeadline) return 60000;
    const long long now=millis();
    return now<0?0:supervisingDeadline-now;
}

static void __attribute__((noreturn)) finish(int code) {
    printf(supervisedTrace?"TRACE attempt_ms=%lld rc=%d\n":"TRACE total_ms=%lld rc=%d\n", millis() - startedMs, code);
    fflush(stdout);
    _exit(code);
}

static void beginTrace(const char* operation) {
    startedMs = millis();
    if(!supervisedTrace) printf("TRACE worker=" NBTXDRIVE_VERSION " operation=%s monotonic_ms=%lld epoch_s=%lld\n", operation, startedMs, (long long)time(NULL));
    fflush(stdout);
    pthread_condattr_t attr;
    if (startedMs < 0 || pthread_condattr_init(&attr) ||
        pthread_condattr_setclock(&attr, CLOCK_MONOTONIC) || pthread_cond_init(&changed, &attr)) {
        puts("TRACE clock or condition init failed");
        finish(1);
    }
    pthread_condattr_destroy(&attr);
}

// Called under lock. A reply received before the caller starts waiting is valid.
static int waitLocked(bool discovery, unsigned timeoutMs) {
    struct timespec deadline;
    if (clock_gettime(CLOCK_MONOTONIC, &deadline)) return EINVAL;
    deadline.tv_sec += timeoutMs/1000;
    deadline.tv_nsec += (timeoutMs%1000)*1000000L;
    if(deadline.tv_nsec>=1000000000L){++deadline.tv_sec;deadline.tv_nsec-=1000000000L;}
    while (discovery ? (!tunnel || !linkUp) : !answered) {
        if(linkInvalid||(!discovery&&linkLost)) return ENOTCONN;
        const int rc = pthread_cond_timedwait(&changed, &lock, &deadline);
        if (rc && rc != EINTR) return rc;
    }
    return 0;
}

static void linkState(nbt::most::LinkState state, void*) {
    pthread_mutex_lock(&lock);
    if(state!=nbt::most::kDetached) everAttached=true;
    if((state==nbt::most::kDetached&&everAttached)||state==nbt::most::kRefused||state==nbt::most::kCommNotOk) {
        linkInvalid=true;
        tunnel=0;
    }
    linkUp=state==nbt::most::kUp&&!linkInvalid;
    if(!linkUp&&waiting) linkLost=true;
    pthread_cond_signal(&changed);
    pthread_mutex_unlock(&lock);
}

static unsigned waitTunnel() {
    pthread_mutex_lock(&lock);
    const int rc=waitLocked(true,8000);
    const unsigned target=rc||linkInvalid?0:tunnel;
    if(target) selectedTunnel=target;
    discoveryNoAttach=rc==ETIMEDOUT&&!everAttached&&!registrySeen&&!linkInvalid;
    const bool attached=everAttached, invalid=linkInvalid;
    pthread_mutex_unlock(&lock);
    printf("TRACE discovery_ms=%lld result=%s wait_rc=%d\n",millis()-startedMs,
           target?"ok":discoveryNoAttach?"no_attach":invalid?"link_invalid":rc==ETIMEDOUT?"timeout":"wait_error",rc);
    printf("XDRIVE MOST %s attached=%d tunnel=%04X\n",target?"ready":discoveryNoAttach?"no_attach":invalid?"link_invalid":"no_tunnel",attached,target);
    const char* minor=getenv("NBT_MOST_MINOR");
    if(target) printf("XDRIVE MOST_REQUESTED 4.%s\n",minor&&!strcmp(minor,"3")?"3":"4");
    fflush(stdout);
    return target;
}

static void registry(uint32_t id,const uint8_t* data,uint32_t length,void*) {
    if(id!=nbt::most::kAttrRegistry) return;
    bool bad=!data||length<4;
    unsigned found=0;
    if(!bad) {
        const unsigned count=nbt::most::rdLe32(data);
        bad=(length-4)%4!=0||count!=(length-4)/4;
        for(unsigned i=0;!bad&&i<count;++i) {
            const uint8_t* row=data+4+4*i;
            if(nbt::most::rdLe16(row+2)!=0x06F0) continue;
            const unsigned address=nbt::most::rdLe16(row);
            if(found||!address||address==0xFFFF) bad=true;
            else found=address;
        }
    }
    pthread_mutex_lock(&lock);
    registrySeen=true;
    if(bad||(selectedTunnel&&found!=selectedTunnel)) {
        linkInvalid=true; linkUp=false; linkLost=true; tunnel=0;
    } else if(!linkInvalid) tunnel=found;
    pthread_cond_signal(&changed);
    pthread_mutex_unlock(&lock);
}

static void response(const nbt::most::View& m, void*) {
    const uint8_t* p = m.data;
    pthread_mutex_lock(&lock);
    if (waiting && !linkLost && !answered && m.src == tunnel && m.len >= 5) {
        if (p[2] == 0x7F && p[3] == 0x31) {
            if (p[4] == 0x78) ++pending;
            else { outerError = p[4]; answered = true; }
        } else if (m.len >= 11 && p[2] == 0x71 && p[3] == 1 && p[4] == 0x0F &&
                   p[5] == 0x0B && p[6] == ecu) {
            const size_t n = (p[7] << 8) | p[8];
            const uint8_t* reply = p + 9;
            if (n <= m.len - 9 && !expected.empty()) {
                const bool positive = n >= expected.size() && !memcmp(reply, &expected[0], expected.size());
                const bool negative = n >= 3 && reply[0] == 0x7F && reply[1] == expected[0] - 0x40;
                if (negative && reply[2] == 0x78) ++pending;
                else if (positive || negative) {
                    result.assign(reply, reply + n);
                    answered = true;
                }
            }
        }
        if (answered) pthread_cond_signal(&changed);
    }
    pthread_mutex_unlock(&lock);
}

static std::vector<uint8_t> transact(nbt::most::Client& most, nbt::most::Msg& m,
        unsigned address, unsigned service, unsigned identifier, const uint8_t* prefix, size_t count, unsigned timeoutMs=4000) {
    const long long start = millis();
    pthread_mutex_lock(&lock);
    ecu = address;
    expected.assign(prefix, prefix + count);
    answered = false;
    pending = outerError = 0;
    result.clear();
    linkLost = !linkUp || linkInvalid || !selectedTunnel || tunnel!=selectedTunnel;
    if(service==0x2e&&supervisingParent>0&&getppid()!=supervisingParent) linkLost=true;
    const bool canSend=!linkLost;
    waiting = canSend;
    pthread_mutex_unlock(&lock);
    const bool sent = canSend && most.send(m);
    pthread_mutex_lock(&lock);
    const int rc = sent ? waitLocked(false, timeoutMs) : canSend?EIO:ENOTCONN;
    waiting = false;
    std::vector<uint8_t> copy;
    if (!rc) copy.swap(result);
    const unsigned busy = pending, outer = outerError;
    lastSilent = sent && rc==ETIMEDOUT && !linkLost && !busy && !outer;
    pthread_mutex_unlock(&lock);
    const bool negative = copy.size() >= 3 && copy[0] == 0x7F;
    const char* outcome = !canSend ? "link_lost" : !sent ? "send_failed" : rc == ETIMEDOUT ? "timeout" :
        rc == ENOTCONN ? "link_lost" : rc ? "wait_error" : outer ? "tunnel_negative" : negative ? "ecu_negative" : "reply";
    lastResultCode=outcome;
    lastNrc=outer?outer:negative?(unsigned)copy[2]:0;
    printf("TRACE ecu=%02X service=%02X id=%04X elapsed_ms=%lld result=%s pending=%u wait_rc=%d",
           address, service, identifier, millis()-start, outcome, busy, rc);
    if (outer || negative) printf(" nrc=%02X", outer ? outer : (unsigned)copy[2]);
    printf(" bytes=%u\n", (unsigned)copy.size());
    fflush(stdout);
    return copy;
}
}
#endif
