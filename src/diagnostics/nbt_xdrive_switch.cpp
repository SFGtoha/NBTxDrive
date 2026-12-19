#include "compatibility.hpp"
#include "gsb231_park.h"
#include "park_setting.hpp"
#include "most/client.hpp"
#include <stdio.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include <vector>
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
        if (m.len >= 5 && p[2] == 0x7F && p[3] == 0x31 && p[4] != 0x78)
            answered = true;
        else if (m.len >= 11 && p[2] == 0x71 && p[3] == 1 && p[4] == 0x0F && p[5] == 0x0B && p[6] == ecu) {
            const size_t n = (p[7] << 8) | p[8];
            if (n >= 2 && n <= m.len - 9) {
                if (n >= expected.size() && !memcmp(p + 9, &expected[0], expected.size())) {
                    result.assign(p + 9, p + 9 + n);
                    answered = true;
                } else if (n >= 3 && p[9] == 0x7F && p[10] == expected[0] - 0x40 && p[11] != 0x78) { result.assign(p + 9, p + 9 + n); answered = true; }
            }
        }
    }
    pthread_mutex_unlock(&lock);
}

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
    pthread_mutex_lock(&lock);
    ecu = address; expected.assign(prefix, prefix + (service == 1 ? 2 : 3)); answered = false; result.clear();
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

int changeMode(bool enable) {
    nbt::most::Client most;
    most.setInfoTap(&registry, NULL);
    most.addDevCtrl(0x06F0);
    if (!most.addRoute(0x06, 0xF0, 0x050, nbt::most::kAny, &response, NULL) ||
        !most.start("NBTPROJ_XDTEST")) return 1;
    unsigned target = 0;
    for (int i = 0; i < 80 && !target; ++i) {
        usleep(100000);
        pthread_mutex_lock(&lock);
        target = tunnel;
        pthread_mutex_unlock(&lock);
    }
    if (!target) { puts("XDRIVE no MOST diagnostic tunnel"); fflush(stdout); _exit(2); }

    const unsigned read = 0x22;
    const std::vector<uint8_t> dsc = exchange(most, target, 0x29, read, 0xF150);
    const std::vector<uint8_t> lmv = exchange(most, target, 0x19, read, 0xF150);
    const std::vector<uint8_t> egs = exchange(most, target, 0x18, read, 0xF150);
    const unsigned lmvId = softwareId(lmv, 3);
    const char* resultStatus = compatibility(softwareId(dsc, 3), lmvId, softwareId(egs, 3));
    printf("XDRIVE STATUS %s\n", resultStatus);
    if (strcmp(resultStatus, "Verified") != 0) {
        puts("XDRIVE ACTION unsupported"); fflush(stdout); _exit(2);
    }
    struct timespec begin, now;
    clock_gettime(CLOCK_MONOTONIC, &begin);
    const std::vector<uint8_t> function = exchange(most, target, 0x29, read, 0xDBE1);
    const std::vector<uint8_t> status = exchange(most, target, 0x19, read, 0x4002);
    const std::vector<uint8_t> rpm = exchange(most, target, 0x12, 1, 0x0C);
    const std::vector<uint8_t> speed = exchange(most, target, 0x12, 1, 0x0D);
    const bool checkPark = parkCheckEnabled();
    bool park = false;
    if (checkPark) {
        const std::vector<uint8_t> display = exchange(most, target, 0x18, read, 0xDA27);
        park = softwareId(egs, 3) == 0x0F14B0 && !display.empty() &&
               gsb231Park(&display[0], display.size());
    }
    printf("XDRIVE PARK_CHECK %s\n", checkPark ? "enabled" : "disabled");
    clock_gettime(CLOCK_MONOTONIC, &now);
    printf("PROBE before: DSC=%02X LMV=%02X Park=%d RPM=%d speed=%d\n",
           function.size() == 4 ? function[3] : 0xFF, status.size() >= 6 ? status[5] : 0xFF,
           park,
           rpm.size() == 4 ? ((rpm[2] << 8) | rpm[3]) / 4 : -1,
           speed.size() == 3 ? speed[2] : -1);
    const bool known = function.size() == 4 && function[0] == 0x62 &&
                       status.size() >= 6 && status[0] == 0x62;
    const bool awd = known && function[3] == 1 && status[5] == 0x20;
    if ((!enable && !awd) ||
        (checkPark && !park) ||
        rpm.size() != 4 || rpm[0] != 0x41 || !(rpm[2] | rpm[3]) ||
        speed.size() != 3 || speed[0] != 0x41 || speed[2] != 0 ||
        now.tv_sec - begin.tv_sec > 2) {
        puts("XDRIVE ACTION blocked"); fflush(stdout); _exit(2);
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
        if (expectedState || attempt == 2) {
            printf("XDRIVE LMV %06X\n", lmvId);
            if (gotDsc) printf("XDRIVE DSC_LMV_FUNCTION %02X\n", f[3]);
            if (gotLmv) printf("XDRIVE QUALIFIER %02X\n", l[5]);
            printf("XDRIVE ACTION %s\n", accepted ? (expectedState ? "accepted" : "unconfirmed") : "no-ack");
            fflush(stdout);
            _exit(0);
        }
        usleep(100000);
    }
    _exit(3);
}
}
#endif

int main(int argc, char** argv) {
    if (argc != 2) return 2;
    if (!strcmp(argv[1], "enable")) return xdrive::changeMode(true);
    if (!strcmp(argv[1], "disable")) return xdrive::changeMode(false);
    return 2;
}
