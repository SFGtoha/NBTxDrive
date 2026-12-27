#include "compatibility.hpp"
#include "egs_park.h"
#include "eme_snapshot.h"
#include "switch_conditions.hpp"
#include "park_setting.hpp"
#include "mt_diagnostic.hpp"
#include "most/client.hpp"
#include <stdio.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include <vector>
#include "most_wait.hpp"
#include "most_supervisor.hpp"

namespace xdrive {
std::vector<uint8_t> exchange(nbt::most::Client& most, unsigned target, unsigned address,
                              unsigned service, unsigned identifier, int value = -1) {
    uint8_t data[] = {0x63, 0xF0, 0x31, 1, 0x0F, 0x0B, (uint8_t)address, 0, 0,
                      (uint8_t)service, 0, 0, (uint8_t)value};
    data[8] = service == 1 ? 2 : value >= 0 ? 4 : 3;
    data[10] = service == 1 ? identifier : identifier >> 8;
    data[11] = identifier;
    const uint8_t prefix[] = {(uint8_t)(service + 0x40), data[10], data[11]};
    nbt::most::Msg m;
    m.dst = target; m.src = 0; m.fblock = 0x06; m.inst = 0xF0; m.fkt = 0x050; m.opType = 0;
    m.txType = 0; m.varTag = 1; m.varVal = 0; m.hdrTag = 0xFFFFu;
    m.data.assign(data, data + 9 + data[8]);
    return transact(most, m, address, service, identifier, prefix, service == 1 ? 2 : 3);
}

int changeMode(bool enable) {
    beginTrace(enable ? "ON" : "OFF");
    nbt::most::Client most;
    if (!most.setInfoTap(&registry, NULL) || !most.addLinkListener(&linkState, NULL) ||
        !most.addDevCtrl(0x06F0) || !most.addRoute(0x06, 0xF0, 0x050, nbt::most::kAny, &response, NULL) ||
        !most.start("NBTPROJ_XDTEST")) { puts("TRACE MOST start failed"); finish(1); }
    const unsigned target = waitTunnel();
    if (!target) { puts("XDRIVE no MOST diagnostic tunnel"); fflush(stdout); finish(discoveryNoAttach?10:2); }

    const unsigned read = 0x22;
    const std::vector<uint8_t> dsc = exchange(most, target, 0x29, read, 0xF150);
    const std::vector<uint8_t> lmv = exchange(most, target, 0x19, read, 0xF150);
    const std::vector<uint8_t> egs = exchange(most, target, 0x18, read, 0xF150);
    const bool egsSilent=lastSilent;
    const unsigned dscId=identitySoftwareId(dsc);
    const unsigned lmvId=identitySoftwareId(lmv);
    const unsigned egsId=identitySoftwareId(egs);
    const bool hybrid = hybridEgs(egsId);
    unsigned emeId = 0;
    if (hybrid) {
        const std::vector<uint8_t> identity = exchange(most, target, 0x3A, read, 0xF150);
        if (identity.size() >= 6 && identity[0] == 0x62 && identity[1] == 0xF1 && identity[2] == 0x50)
            emeId = softwareId(identity, 3);
        printf("XDRIVE EME %06X\n", emeId);
    }
    unsigned ddeId=0;
    std::vector<uint8_t> neutral;
    if(!egsId&&egsSilent&&freshManualCds()) {
        const std::vector<uint8_t> dde=exchange(most,target,0x12,read,0xF150);
        if(dde.size()>=6&&dde[0]==0x62&&dde[1]==0xF1&&dde[2]==0x50) ddeId=softwareId(dde,3);
        if(documentedDde(ddeId)) neutral=exchange(most,target,0x12,read,0x402E);
    }
    const bool manual=manualProfile(dscId,lmvId,egsId,ddeId,neutral,egsSilent,freshManualCds());
    const char* resultStatus=manual?"Manual":compatibility(dscId,lmvId,egsId,emeId);
    printf("XDRIVE GEARBOX %s\n",manual?"Manual":egsId?"Automatic":"Unknown");
    printf("XDRIVE STATUS %s\n",resultStatus);
    if(strcmp(resultStatus,"Verified")!=0&&!manual) {
        puts("XDRIVE ACTION unsupported"); fflush(stdout); finish(2);
    }
    struct timespec begin, now;
    const bool started = clock_gettime(CLOCK_MONOTONIC, &begin) == 0;
    const std::vector<uint8_t> function = exchange(most, target, 0x29, read, 0xDBE1);
    const std::vector<uint8_t> status = exchange(most, target, 0x19, read, 0x4002);
    const std::vector<uint8_t> rpm = hybrid ? std::vector<uint8_t>() : exchange(most, target, 0x12, 1, 0x0C);
    int ready = -1;
    if (hybrid) {
        const std::vector<uint8_t> state = exchange(most, target, 0x3A, read, 0xDE00);
        ready = emeReady(emeId, state.empty() ? NULL : &state[0], state.size());
        printf("XDRIVE READY %d\n", ready);
    }
    const std::vector<uint8_t> speed = exchange(most, target, 0x12, 1, 0x0D);
    const bool checkPark = !manual && (hybrid || parkCheckEnabled());
    bool park = false;
    std::vector<uint8_t> display;
    if (checkPark) {
        display = exchange(most, target, 0x18, read, 0xDA27);
        park = !display.empty() && egsPark(egsId, &display[0], display.size());
    }
    // For MT neutral is queried last and is mandatory; the AT Park setting
    // never disables this guard. The selector may have moved during earlier reads.
    if(manual) neutral=exchange(most,target,0x12,read,0x402E);
    printf("XDRIVE PARK_CHECK %s\n",manual?"manual-neutral":checkPark?"enabled":"disabled");
    const bool fresh = started && clock_gettime(CLOCK_MONOTONIC, &now) == 0 &&
        (now.tv_sec - begin.tv_sec < 2 ||
         (now.tv_sec - begin.tv_sec == 2 && now.tv_nsec <= begin.tv_nsec));
    printf("PROBE before: DSC=%02X LMV=%02X Park=%d RPM=%d speed=%d\n",
           function.size() == 4 ? function[3] : 0xFF, status.size() >= 6 ? status[5] : 0xFF,
           park,
           rpm.size() == 4 ? ((rpm[2] << 8) | rpm[3]) / 4 : -1,
           speed.size() == 3 ? speed[2] : -1);
    printf("TRACE preconditions fresh=%d ready=%d\n", fresh, ready);
    if(manual) {
        const bool currentCds=freshManualCds();
        DdeNeutral n;
        const bool valid=neutralRecord(neutral,n);
        printf("TRACE MT cds=%d dde=%06X valid=%d neutral=%d learned=%d clutch=%d engine=%d\n",
            currentCds,ddeId,valid,valid?(int)n.neutral:-1,valid?(int)n.learned:-1,
            valid?(int)n.clutch:-1,valid?(int)n.engine:-1);
        if(!manualActionAllowed(dscId,lmvId,egsId,ddeId,neutral,rpm,speed,fresh,egsSilent,currentCds,function,status,enable)) {
            unsigned reason=50;
            if(!fresh) reason=44;
            else if(speed.size()!=3||speed[0]!=0x41||speed[1]!=0x0d||speed[2]==0xff) reason=35;
            else if(speed[2]) reason=41;
            else if(valid&&(n.neutral!=1||n.clutch!=0)) reason=49;
            else if(valid&&n.engine!=1) reason=26;
            printf("XDRIVE BLOCK_REASON %u\n",reason);
            puts("XDRIVE ACTION blocked"); fflush(stdout); finish(2);
        }
    } else if(!switchAllowed(enable,hybrid,ready,checkPark,park,fresh,function,status,rpm,speed)) {
        printf("XDRIVE BLOCK_REASON %u\n",blockedMessage(hybrid,ready,checkPark,park,
               fresh,display,function,status,rpm,speed));
        puts("XDRIVE ACTION blocked"); fflush(stdout); finish(2);
    }

    const std::vector<uint8_t> ack = exchange(most, target, 0x29, 0x2E, 0xDBE1, enable ? 1 : 0);
    const bool accepted = ack.size() == 3 && ack[0] == 0x6E;
    for (int attempt = 0; attempt < 3; ++attempt) {
        const std::vector<uint8_t> f = exchange(most, target, 0x29, read, 0xDBE1);
        const std::vector<uint8_t> l = exchange(most, target, 0x19, read, 0x4002);
        const bool gotDsc = f.size() == 4 && f[0] == 0x62;
        const bool gotLmv = l.size() >= 6 && l[0] == 0x62;
        const bool expectedState = gotDsc && gotLmv &&
            (enable ? f[3] == 1 && l[5] == 0x20 :
                      f[3] == 0 && (l[5] == 0x28 || l[5] == 0x70 || l[5] == 0xE8));
        printf("TRACE readback=%d DSC=%d LMV=%d match=%d\n", attempt+1, gotDsc ? f[3] : -1,
               gotLmv ? l[5] : -1, expectedState);
        if (expectedState || attempt == 2) {
            printf("XDRIVE LMV %06X\n", lmvId);
            if (gotDsc) printf("XDRIVE DSC_LMV_FUNCTION %02X\n", f[3]);
            if (gotLmv) printf("XDRIVE QUALIFIER %02X\n", l[5]);
            printf("XDRIVE ACTION %s\n", accepted ? (expectedState ? "accepted" : "unconfirmed") : "no-ack");
            fflush(stdout);
            finish(0);
        }
        usleep(100000);
    }
    finish(3);
}
}

int main(int argc, char** argv) {
    if (argc != 2) return 2;
    if (!strcmp(argv[1], "enable")) return xdrive::superviseMost("ON",&xdrive::changeMode,true,38000);
    if (!strcmp(argv[1], "disable")) return xdrive::superviseMost("OFF",&xdrive::changeMode,false,38000);
    return 2;
}
