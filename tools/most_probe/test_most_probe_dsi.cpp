// SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
// HOST MOCK ONLY; never link this file into an NBT executable.
#include "dsi_client.hpp"
#include "most/ids.hpp"
#include "most/msg.hpp"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

namespace {
bool scenario(const char* s) {
    const char* v = getenv("PROBE_TEST_SCENARIO");
    return v && !strcmp(v, s);
}
const uint16_t kTunnel = 0x1234;
unsigned requests = 0;
}
namespace nbt {
DsiClient::DsiClient() : lib_(NULL), conn_(NULL), cli_(NULL), attached_(false), quiet_(false),
    attachedCb_(NULL), dataCb_(NULL), detachedCb_(NULL), user_(NULL) {}

void DsiClient::setCallbacks(AttachedCb a, DataCb d, void* u) {
    attachedCb_ = a; dataCb_ = d; user_ = u;
}

void DsiClient::putU32(std::vector<uint8_t>& v, uint32_t x) { most::putLe32(v, x); }

void DsiClient::putString(std::vector<uint8_t>& v, const char* s) {
    putU32(v, (uint32_t)strlen(s) + 1);
    v.insert(v.end(), s, s + strlen(s) + 1);
    while (v.size() % 4) v.push_back(0);
}

bool DsiClient::open(const char* iface, const char* role, int major, int minor) {
    assert(!strcmp(iface, "DSYSMOSTServer"));
    assert(!strcmp(role, "MOSTSubSystemIntel"));
    assert(major == 4 && (minor == 3 || minor == 4));
    assert(!getenv("NBT_DSI_LIB"));
    if (scenario("open_error")) return false;
    if (scenario("hang")) { sleep(30); return false; }
    if (scenario("silent") || (scenario("early") && minor == 4)) return true;
    attached_ = true;
    attachedCb_(this, user_);
    return true;
}

bool DsiClient::setNotification(uint32_t id) {
    if (id == most::kAttrRegistry) {
        std::vector<uint8_t> v;
        if (scenario("no_tunnel")) most::putLe32(v, 0);
        else if (scenario("bad_registry")) most::putLe32(v, 99);
        else {
            most::putLe32(v, scenario("duplicate") ? 2 : 1);
            most::putLe16(v, kTunnel);
            most::putLe16(v, 0x06F0);
            if (scenario("duplicate")) {
                most::putLe16(v, 0x4321);
                most::putLe16(v, 0x06F0);
            }
        }
        dataCb_(this, 0, id, 0, &v[0], (uint32_t)v.size(), user_);
    }
    return true;
}

bool DsiClient::sendRequest(uint32_t id, const std::vector<uint8_t>& v) {
    if (id == most::kReqRegisterClient) {
        if (scenario("registration_silent")) return true;
        std::vector<uint8_t> reply;
        most::putLe32(reply, scenario("refused") ? most::kClientRefused : 42);
        most::putLe16(reply, 0x100);
        dataCb_(this, 0, most::kInfoClientResponse, 0, &reply[0], (uint32_t)reply.size(), user_);
        return true;
    }
    if (id == most::kReqRegisterDevCtrls) return true;
    // The test fails if the native entry point transmits ANY other message.
    assert(id == most::kReqProcessMessage);
    assert(v.size() >= 4 && most::rdLe32(&v[0]) == 42);
    most::Msg tx;
    assert(most::parseMessage(&v[4], v.size() - 4, tx));
    assert(tx.dst == kTunnel && tx.fblock == 6 && tx.inst == 0xF0 &&
           tx.fkt == 0x050 && tx.data.size() == 12);
    const uint8_t expected[] = {0x63,0xF0,0x31,1,0x0F,0x0B,0,0,3,0x22,0xF1,0x50};
    for (unsigned i = 0; i < sizeof(expected); ++i)
        if (i != 6) assert(tx.data[i] == expected[i]);
    const unsigned ecu = tx.data[6];
    assert(requests < 3);
    const unsigned order[] = {0x29, 0x19, 0x18};
    assert(ecu == order[requests++]);
    printf("HOST_WIRE ecu=%02X only_read=22F150\n", ecu);
    fflush(stdout);
    if (scenario("send_error")) return false;
    if (scenario("detach")) {
        attached_ = false;
        detachedCb_(this, user_);
        return true;
    }
    if (scenario("registry_lost")) {
        const uint8_t empty[] = {0,0,0,0};
        dataCb_(this, 0, most::kAttrRegistry, 0, empty, sizeof(empty), user_);
        return true;
    }
    const bool nrc = (scenario("partial") && ecu == 0x19) ||
                     (scenario("no_egs") && ecu == 0x18);
    const uint8_t body[] = {0,0,0x71,1,0x0F,0x0B,(uint8_t)ecu,0,(uint8_t)(nrc ? 3 : 6)};
    most::Msg rx = tx;
    rx.src = kTunnel; rx.dst = tx.src; rx.varTag = 2; rx.opType = most::kOpResultAck;
    rx.data.assign(body, body + sizeof(body));
    if (nrc) {
        const uint8_t e[] = {0x7F,0x22,0x31};
        rx.data.insert(rx.data.end(), e, e+3);
    } else {
        const uint8_t a[] = {0x62,0xF1,0x50,0x0F,
            (uint8_t)(ecu == 0x29 ? 0x1B : 0x14),
            (uint8_t)(ecu == 0x29 ? 0xD0 : ecu == 0x19 ? 0x80 : 0xB0)};
        rx.data.insert(rx.data.end(), a, a+6);
        if (scenario("invalid_id")) {
            rx.data[12] = rx.data[13] = rx.data[14] = 0;
        }
    }
    if (scenario("malformed") || (scenario("one_bad_reply") && requests == 1)) rx.data[8] = 99;
    if (scenario("wrong_destination")) rx.dst = 0x9999;
    if (scenario("wrong_source")) rx.src = 0x9999;
    if (scenario("wrong_ecu")) rx.data[6] = 0x12;
    std::vector<uint8_t> wire = most::buildMessage(rx);
    dataCb_(this, 0, most::kInfoMessage, 0, &wire[0], (uint32_t)wire.size(), user_);
    return true;
}
} // namespace nbt
