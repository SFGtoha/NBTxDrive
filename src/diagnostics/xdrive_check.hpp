#pragma once
#include "compatibility.hpp"
#include "egs_park.h"
#include "eme_snapshot.h"
#include "mt_diagnostic.hpp"
#include "most_wait.hpp"

namespace xdrive {
// Permit only the read services used by Check and the diagnostic snapshot.
std::vector<uint8_t> readValue(nbt::most::Client& most, unsigned target, unsigned address,
                               unsigned service, unsigned identifier) {
    if (service != 0x22 && service != 0x19 && service != 0x01)
        return std::vector<uint8_t>();
    const bool obd = service == 0x01;
    const unsigned size = obd ? 2 : 3;
    const uint8_t data[] = {0x63, 0xF0, 0x31, 1, 0x0F, 0x0B, (uint8_t)address, 0,
                            (uint8_t)size, (uint8_t)service,
                            (uint8_t)(obd ? identifier : identifier >> 8), (uint8_t)identifier};
    const uint8_t prefix[] = {(uint8_t)(service + 0x40), data[10], data[11]};
    nbt::most::Msg m;
    m.dst = target; m.src = 0; m.fblock = 0x06; m.inst = 0xF0; m.fkt = 0x050; m.opType = 0;
    m.txType = 0; m.varTag = 1; m.varVal = 0; m.hdrTag = 0xFFFFu;
    m.data.assign(data, data + 9 + size);
    return transact(most, m, address, service, identifier, prefix, service == 0x22 ? 3 : 2);
}

std::vector<uint8_t> readDid(nbt::most::Client& most, unsigned target, unsigned address,
                             unsigned identifier) {
    const std::vector<uint8_t> reply = readValue(most, target, address, 0x22, identifier);
    if (reply.size() < 3 || reply[0] != 0x62) return std::vector<uint8_t>();
    return std::vector<uint8_t>(reply.begin() + 3, reply.end());
}

void printRaw(const char* label, const std::vector<uint8_t>& reply) {
    printf("SNAPSHOT %s:", label);
    if (reply.empty()) printf(" unavailable");
    for (size_t i = 0; i < reply.size(); ++i) printf(" %02X", (unsigned)reply[i]);
    puts("");
    fflush(stdout);
}

void printDtc(const char* label, const std::vector<uint8_t>& reply) {
    printRaw(label, reply);
    if (reply.size() < 3 || reply[0] != 0x59 || reply[1] != 0x02 ||
        (reply.size() - 3) % 4 != 0) return;
    if (reply.size() == 3) printf("SNAPSHOT %s: no matching records\n", label);
    for (size_t i = 3; i < reply.size(); i += 4) {
        printf("SNAPSHOT %s %02X%02X%02X status=%02X\n", label,
               (unsigned)reply[i], (unsigned)reply[i + 1],
               (unsigned)reply[i + 2], (unsigned)reply[i + 3]);
    }
    fflush(stdout);
}

void printIdentityResult(const char* name,unsigned id) {
    const char* state=id?"ok":!strcmp(lastResultCode,"reply")?"invalid_response":lastResultCode;
    printf("XDRIVE ECU_CHECK %s %s nrc=%02X\n",name,state,lastNrc&0xff);
}

unsigned readHybrid(nbt::most::Client& most, unsigned target, bool snapshot) {
    const unsigned address = 0x3A;
    const std::vector<uint8_t> identity = readValue(most, target, address, 0x22, 0xF150);
    if (snapshot) printRaw("EME 3A F150", identity);
    const unsigned id = identity.size() >= 6 && identity[0] == 0x62 &&
        identity[1] == 0xF1 && identity[2] == 0x50 ? softwareId(identity, 3) : 0;
    printIdentityResult("EME",id);
    const char* profile = emeProfile(id);
    if (id) printf("XDRIVE EME %06X\n", id);
    else puts("XDRIVE EME unavailable");
    if (snapshot && id) printf("SNAPSHOT EME ID %06X %s\n", id, profile ? profile : "unknown profile");
    int ready = -1;
    if (profile) {
        const std::vector<uint8_t> state = readValue(most, target, address, 0x22, 0xDE00);
        if (snapshot) printRaw("EME DE00", state);
        ready = emeReady(id, state.empty() ? NULL : &state[0], state.size());
    }
    printf("XDRIVE READY %d\n", ready);
    if (snapshot) {
        if (ready < 0) puts("SNAPSHOT EME READY unknown");
        else printf("SNAPSHOT EME READY %s (STAT_FAHRB=%d)\n", ready ? "ON" : "OFF", ready);
    }
    return id;
}

int check(bool snapshot) {
    beginTrace(snapshot ? "snapshot" : "check");
    nbt::most::Client most;
    if (!most.setInfoTap(&registry, NULL) || !most.addLinkListener(&linkState, NULL) ||
        !most.addDevCtrl(0x06F0) || !most.addRoute(0x06, 0xF0, 0x050, nbt::most::kAny, &response, NULL) ||
        !most.start("NBTPROJ_XDRIVE")) { puts("TRACE MOST start failed"); puts("XDRIVE MOST open_failed attached=0 tunnel=0000"); finish(1); }
    const unsigned target = waitTunnel();
    if (!target) { puts("XDRIVE no MOST diagnostic tunnel"); fflush(stdout); finish(discoveryNoAttach?10:2); }
    const unsigned addresses[] = {0x29, 0x19, 0x18};
    const char* const names[] = {"DSC", "LMV", "EGS"};
    unsigned ids[3];
    bool egsSilent=false;
    for (unsigned i = 0; i < 3; ++i) {
        ids[i] = softwareId(readDid(most, target, addresses[i], 0xF150));
        if(i==2) egsSilent=lastSilent;
        printIdentityResult(names[i],ids[i]);
        if (ids[i]) printf("XDRIVE %s %06X\n", names[i], ids[i]);
        else printf("XDRIVE %s unavailable\n", names[i]);
    }
    const bool hybrid = hybridEgs(ids[2]);
    const unsigned eme = hybrid ? readHybrid(most, target, snapshot) : 0;
    unsigned ddeId = 0;
    std::vector<uint8_t> neutral;
    long long neutralAt = -1;
    if (!ids[2] || snapshot) {
        const std::vector<uint8_t> identity = readValue(most,target,0x12,0x22,0xF150);
        if (snapshot) printRaw("DDE F150",identity);
        if (identity.size()>=6 && identity[0]==0x62 && identity[1]==0xF1 && identity[2]==0x50)
            ddeId=softwareId(identity,3);
        printIdentityResult("DDE",ddeId);
        if(ddeId) printf("XDRIVE DDE %06X\n",ddeId);
        neutral=readValue(most,target,0x12,0x22,0x402E);
        neutralAt=millis();
        printRaw("DDE 402E",neutral);
        DdeNeutral state;
        if (neutralRecord(neutral,state))
            printf("SNAPSHOT DDE neutral=%u learned=%u clutch=%u engine=%u window=%u duty=%u learned_duty=%u\n",
                   state.neutral,state.learned,state.clutch,state.engine,state.in_learning_window,
                   state.current_centi_percent,state.learned_centi_percent);
        else puts("SNAPSHOT DDE neutral record unknown");
    }
    const GearboxEvidence gearbox=gearboxEvidence(ids[2],ddeId,neutral);
    unsigned gearCount=0;
    const bool cdsManual=freshManualCds(&gearCount);
    const bool manual=manualProfile(ids[0],ids[1],ids[2],ddeId,neutral,egsSilent,cdsManual);
    printf("XDRIVE GEARBOX %s\n",manual ? "Manual" : gearboxName(gearbox));
    printf("SNAPSHOT MT cds_manual=%d gears=%u egs_silent=%d dde=%06X\n",cdsManual,gearCount,egsSilent,ddeId);
    const char* profile=compatibility(ids[0],ids[1],ids[2],eme);
    if(manual) profile="Manual";
    else if(gearbox==GearboxManualCandidate&&conventionalPair(ids[0],ids[1])&&documentedDde(ddeId)&&egsSilent)
        profile="Manual candidate";
    printf("XDRIVE STATUS %s\n",profile);
    if (snapshot) {
        printRaw("DSC DBE1", readValue(most, target, 0x29, 0x22, 0xDBE1));
        printRaw("LMV 4002", readValue(most, target, 0x19, 0x22, 0x4002));
        const std::vector<uint8_t> rpm = readValue(most, target, 0x12, 0x01, 0x0C);
        printRaw("RPM PID 0C", rpm);
        if (rpm.size() == 4 && rpm[0] == 0x41) printf("SNAPSHOT RPM %.2f\n", ((rpm[2] << 8) | rpm[3]) / 4.0);
        const std::vector<uint8_t> speed = readValue(most, target, 0x12, 0x01, 0x0D);
        printRaw("speed PID 0D", speed);
        if (speed.size() == 3 && speed[0] == 0x41) printf("SNAPSHOT speed %u km/h\n", (unsigned)speed[2]);
        const long long now=millis();
        const bool fresh=neutralAt>=0 && now>=neutralAt && now-neutralAt<=2000;
        printf("SNAPSHOT MT dry_run=%s switch_authorized=0\n",
               mtDryRun(ids[0],ids[1],ids[2],ddeId,neutral,rpm,speed,fresh) ? "candidate_neutral" : "blocked");
        const std::vector<uint8_t> selector = readValue(most, target, 0x18, 0x22, 0xDA27);
        printRaw("EGS DA27 selector", selector);
        if (!selector.empty() && egsPark(ids[2], &selector[0], selector.size())) {
            puts("SNAPSHOT selector display P");
        } else if (ids[2] == 0x0F14B0 && selector.size() == 9 && selector[0] == 0x62 &&
            selector[3] == 0 && selector[4] >= 2 && selector[4] <= 4) {
            printf("SNAPSHOT selector display %c\n", "PRND"[selector[4] - 1]);
        }
        // Optional read-only measurements never gate a switch or delay the menu.
        printRaw("LMV 4003 actual torque", readValue(most, target, 0x19, 0x22, 0x4003));
        printRaw("LMV 4004 clutch service", readValue(most, target, 0x19, 0x22, 0x4004));
        printRaw("LMV 400B actuator", readValue(most, target, 0x19, 0x22, 0x400B));
        printDtc("DSC DTC", readValue(most, target, 0x29, 0x19, 0x02FF));
        printDtc("LMV DTC", readValue(most, target, 0x19, 0x19, 0x02FF));
        fflush(stdout);
        finish(0);
    }
    if (!hybrid && (!strcmp(profile, "Verified")||manual)) {
        const std::vector<uint8_t> rpm = readValue(most, target, 0x12, 0x01, 0x0C);
        if (rpm.size() == 4 && rpm[0] == 0x41 && rpm[1] == 0x0C &&
            !(rpm[2] == 0xFF && rpm[3] == 0xFF))
            printf("XDRIVE ENGINE_STOPPED %d\n", !(rpm[2] | rpm[3]));
    }
    const std::vector<uint8_t> function = readDid(most, target, 0x29, 0xDBE1);
    if (function.size() == 1) printf("XDRIVE DSC_LMV_FUNCTION %02X\n", function[0]);
    else puts("XDRIVE DSC_LMV_FUNCTION unavailable");
    const std::vector<uint8_t> status = readDid(most, target, 0x19, 0x4002);
    if (status.size() >= 3) printf("XDRIVE QUALIFIER %02X\n", status[2]);
    fflush(stdout);
    finish(0);
}
}
