#ifndef NBT_XDRIVE_CHECK_HPP
#define NBT_XDRIVE_CHECK_HPP

#include <pthread.h>

namespace xdrive {
pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
unsigned tunnel = 0, ecu = 0, did = 0;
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
        else if (m.len >= 12 && p[2] == 0x71 && p[3] == 1 && p[4] == 0x0F && p[5] == 0x0B && p[6] == ecu) {
            const size_t n = (p[7] << 8) | p[8];
            if (n >= 3 && n <= m.len - 9) {
                if (p[9] == 0x62 && ((unsigned)p[10] << 8 | p[11]) == did) {
                    result.assign(p + 12, p + 9 + n);
                    answered = true;
                } else if (p[9] == 0x7F && p[10] == 0x22 && p[11] != 0x78) answered = true;
            }
        }
    }
    pthread_mutex_unlock(&lock);
}

std::vector<uint8_t> readDid(nbt::most::Client& most, unsigned target, unsigned address, unsigned identifier) {
    // Routine 0F0B forwards UDS. This worker always sends ReadDataByIdentifier (0x22).
    const uint8_t data[] = {0x63, 0xF0, 0x31, 1, 0x0F, 0x0B, (uint8_t)address, 0, 3,
                            0x22, (uint8_t)(identifier >> 8), (uint8_t)identifier};
    nbt::most::Msg m;
    m.dst = target; m.src = 0; m.fblock = 0x06; m.inst = 0xF0; m.fkt = 0x050; m.opType = 0;
    m.txType = 0; m.varTag = 1; m.varVal = 0; m.hdrTag = 0xFFFFu;
    m.data.assign(data, data + sizeof(data));
    pthread_mutex_lock(&lock);
    ecu = address; did = identifier; answered = false; result.clear();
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

int check() {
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
    for (unsigned i = 0; i < 3; ++i) {
        const std::vector<uint8_t> id = readDid(most, target, addresses[i], 0xF150);
        bool valid = id.size() >= 3 && id.size() <= 7;
        for (size_t j = 0; valid && j + 3 < id.size(); ++j) valid = id[j] == 0;
        if (valid) printf("XDRIVE %s %02X%02X%02X\n", names[i], id[id.size()-3], id[id.size()-2], id.back());
        else printf("XDRIVE %s unavailable\n", names[i]);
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
