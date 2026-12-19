#include "compatibility.hpp"
#include "egs_park.h"
#include "eme_snapshot.h"
#ifndef NBT_XDRIVE_CHECK_HPP
#define NBT_XDRIVE_CHECK_HPP

#include <pthread.h>

namespace xdrive {
pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
unsigned tunnel = 0, ecu = 0;
std::vector<uint8_t> expected;
bool answered = false;
std::vector<uint8_t> result;

void registry(uint32_t id, const uint8_t* data, uint32_t length, void*) {
    if (id != nbt::most::kAttrRegistry || length < 4) return;
    const unsigned count = nbt::most::rdLe32(data);
    for (unsigned i = 0; i < count && i < (length - 4) / 4; ++i) {
        const uint8_t* row = data + 4 + 4 * i;
        if (nbt::most::rdLe16(row + 2) != 0x06F0) continue;
        pthread_mutex_lock(&lock);
        tunnel = nbt::most::rdLe16(row);
        pthread_mutex_unlock(&lock);
        break;
    }
}

void response(const nbt::most::View& m, void*) {
    const uint8_t* p = m.data;
    if (m.len < 4) return;
    pthread_mutex_lock(&lock);
    if (m.src == tunnel && !answered) {
        if (m.len >= 5 && p[2] == 0x7F && p[3] == 0x31 && p[4] != 0x78) {
            answered = true;
        } else if (m.len >= 11 && p[2] == 0x71 && p[3] == 1 && p[4] == 0x0F &&
                   p[5] == 0x0B && p[6] == ecu) {
            const size_t n = (p[7] << 8) | p[8];
            const uint8_t* reply = p + 9;
            if (n <= m.len - 9 && !expected.empty()) {
                const bool positive = n >= expected.size() &&
                                      !memcmp(reply, &expected[0], expected.size());
                const bool negative = n >= 3 && reply[0] == 0x7F &&
                                      reply[1] == expected[0] - 0x40 && reply[2] != 0x78;
                if (positive || negative) {
                    result.assign(reply, reply + n);
                    answered = true;
                }
            }
        }
    }
    pthread_mutex_unlock(&lock);
}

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
    pthread_mutex_lock(&lock);
    ecu = address;
    expected.assign(prefix, prefix + (service == 0x22 ? 3 : 2));
    answered = false;
    result.clear();
    pthread_mutex_unlock(&lock);
    if (!most.send(m)) return std::vector<uint8_t>();
    for (int i = 0; i < 80; ++i) {
        usleep(50000);
        pthread_mutex_lock(&lock);
        if (answered) {
            const std::vector<uint8_t> copy = result;
            pthread_mutex_unlock(&lock);
            return copy;
        }
        pthread_mutex_unlock(&lock);
    }
    return std::vector<uint8_t>();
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

unsigned readHybrid(nbt::most::Client& most, unsigned target, bool snapshot) {
    const unsigned address = 0x3A;
    const std::vector<uint8_t> identity = readValue(most, target, address, 0x22, 0xF150);
    if (snapshot) printRaw("EME 3A F150", identity);
    const unsigned id = identity.size() >= 6 && identity[0] == 0x62 &&
        identity[1] == 0xF1 && identity[2] == 0x50 ? softwareId(identity, 3) : 0;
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
    nbt::most::Client most;
    most.setInfoTap(&registry, NULL);
    most.addDevCtrl(0x06F0);
    if (!most.addRoute(0x06, 0xF0, 0x050, nbt::most::kAny, &response, NULL) ||
        !most.start("NBTPROJ_XDRIVE")) return 1;
    unsigned target = 0;
    for (int i = 0; i < 80 && !target; ++i) {
        usleep(100000);
        pthread_mutex_lock(&lock);
        target = tunnel;
        pthread_mutex_unlock(&lock);
    }
    if (!target) { puts("XDRIVE no MOST diagnostic tunnel"); fflush(stdout); _exit(2); }
    const unsigned addresses[] = {0x29, 0x19, 0x18};
    const char* const names[] = {"DSC", "LMV", "EGS"};
    unsigned ids[3];
    for (unsigned i = 0; i < 3; ++i) {
        ids[i] = softwareId(readDid(most, target, addresses[i], 0xF150));
        if (ids[i]) printf("XDRIVE %s %06X\n", names[i], ids[i]);
        else printf("XDRIVE %s unavailable\n", names[i]);
    }
    const bool hybrid = hybridEgs(ids[2]);
    const unsigned eme = hybrid ? readHybrid(most, target, snapshot) : 0;
    const char* profile = compatibility(ids[0], ids[1], ids[2], eme);
    printf("XDRIVE STATUS %s\n", profile);
    if (snapshot) {
        printRaw("DSC DBE1", readValue(most, target, 0x29, 0x22, 0xDBE1));
        printRaw("LMV 4002", readValue(most, target, 0x19, 0x22, 0x4002));
        const std::vector<uint8_t> rpm = readValue(most, target, 0x12, 0x01, 0x0C);
        printRaw("RPM PID 0C", rpm);
        if (rpm.size() == 4 && rpm[0] == 0x41) printf("SNAPSHOT RPM %.2f\n", ((rpm[2] << 8) | rpm[3]) / 4.0);
        const std::vector<uint8_t> speed = readValue(most, target, 0x12, 0x01, 0x0D);
        printRaw("speed PID 0D", speed);
        if (speed.size() == 3 && speed[0] == 0x41) printf("SNAPSHOT speed %u km/h\n", (unsigned)speed[2]);
        const std::vector<uint8_t> selector = readValue(most, target, 0x18, 0x22, 0xDA27);
        printRaw("EGS DA27 selector", selector);
        if (!selector.empty() && egsPark(ids[2], &selector[0], selector.size())) {
            puts("SNAPSHOT selector display P");
        } else if (ids[2] == 0x0F14B0 && selector.size() == 9 && selector[0] == 0x62 &&
            selector[3] == 0 && selector[4] >= 2 && selector[4] <= 4) {
            printf("SNAPSHOT selector display %c\n", "PRND"[selector[4] - 1]);
        }
        printDtc("DSC DTC", readValue(most, target, 0x29, 0x19, 0x02FF));
        printDtc("LMV DTC", readValue(most, target, 0x19, 0x19, 0x02FF));
        fflush(stdout);
        _exit(0);
    }
    if (!hybrid && !strcmp(profile, "Verified")) {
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
    _exit(0);
}
}
#endif
