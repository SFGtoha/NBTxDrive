// SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
// Standalone READ-ONLY research probe. Not part of the production installer/payload.
#include "most/client.hpp"
#include "compatibility.hpp"
#include "most_wait.hpp"
#include <signal.h>
#include <sys/wait.h>
#include <stdlib.h>

namespace {
enum Outcome { Readable = 0, NoAttach = 10, OpenFailed = 11, LinkFailed = 12,
               NoTunnel = 13, ReadIncomplete = 14, WorkerFailed = 15, WorkerTimedOut = 16,
               Interrupted = 130 };

#ifdef NBT_MOST_PROBE_HOST_TEST
const unsigned kDiscoveryMs = 150;
const unsigned kWorkerMs = 1200;
#else
const unsigned kDiscoveryMs = 8000;
// Discovery (8 s) + up to three reads (4 s each) + margin for setup and cleanup.
const unsigned kWorkerMs = 25000;
#endif

// All fields below use the existing diagnostic worker mutex. The parent never
// opens the DSI library; each child owns one connection and exits before retry.
bool everAttached = false;
bool invalid = false;
unsigned activeTarget = 0;
volatile sig_atomic_t interrupted = 0;

const char* resultName(int rc) {
    switch (rc) {
        case Readable: return "all_ids_read";
        case NoAttach: return "no_attach";
        case OpenFailed: return "open_failed";
        case LinkFailed: return "link_failed";
        case NoTunnel: return "no_tunnel";
        case ReadIncomplete: return "incomplete_ids";
        case WorkerFailed: return "worker_failed";
        case WorkerTimedOut: return "worker_timeout";
        case Interrupted: return "interrupted";
        default: return "unexpected_exit";
    }
}

void observeLink(nbt::most::LinkState state, void*) {
    pthread_mutex_lock(&xdrive::lock);
    if (state != nbt::most::kDetached) everAttached = true;
    if ((state == nbt::most::kDetached && everAttached) ||
        state == nbt::most::kRefused || state == nbt::most::kCommNotOk) {
        invalid = true;
        xdrive::tunnel = 0;
    }
    xdrive::linkUp = state == nbt::most::kUp && !invalid;
    if (!xdrive::linkUp && xdrive::waiting) xdrive::linkLost = true;
    pthread_cond_signal(&xdrive::changed);
    pthread_mutex_unlock(&xdrive::lock);
}

void observeRegistry(uint32_t id, const uint8_t* p, uint32_t len, void*) {
    if (id != nbt::most::kAttrRegistry) return;
    unsigned found = 0;
    bool bad = !p || len < 4;
    if (!bad) {
        const unsigned n = nbt::most::rdLe32(p);
        // Rows are u16 address + u16 FBlock/Inst, no partial or extra rows.
        bad = (len - 4) % 4 != 0 || n != (len - 4) / 4;
        for (unsigned i = 0; !bad && i < n; ++i) {
            const uint8_t* row = p + 4 + 4 * i;
            if (nbt::most::rdLe16(row + 2) != 0x06F0) continue;
            const unsigned address = nbt::most::rdLe16(row);
            if (found || address == 0 || address == 0xFFFF) bad = true;
            else found = address;
        }
    }
    pthread_mutex_lock(&xdrive::lock);
    // A changed/missing registry once the target has been selected invalidates
    // this attempt. Do not retain an old address across detach or registry loss.
    const bool changed = activeTarget && found != activeTarget;
    const bool reportInvalid = !invalid && (bad || changed);
    if (bad || changed) {
        invalid = true;
        xdrive::linkUp = false;
        xdrive::linkLost = true;
        xdrive::tunnel = 0;
    } else if (!invalid) {
        xdrive::tunnel = found;
    }
    pthread_cond_signal(&xdrive::changed);
    pthread_mutex_unlock(&xdrive::lock);
    if (reportInvalid)
        printf("MOST_PROBE registry=%s\n", bad ? "invalid" : "changed");
}

int discover(unsigned& target) {
    struct timespec deadline;
    if (clock_gettime(CLOCK_MONOTONIC, &deadline)) return WorkerFailed;
    deadline.tv_sec += kDiscoveryMs / 1000;
    deadline.tv_nsec += (kDiscoveryMs % 1000) * 1000000L;
    if (deadline.tv_nsec >= 1000000000L) {
        ++deadline.tv_sec;
        deadline.tv_nsec -= 1000000000L;
    }
    pthread_mutex_lock(&xdrive::lock);
    int waitRc = 0;
    while (!invalid && !(xdrive::linkUp && xdrive::tunnel)) {
        waitRc = pthread_cond_timedwait(&xdrive::changed, &xdrive::lock, &deadline);
        if (waitRc && waitRc != EINTR) break;
    }
    int out;
    if (invalid) out = LinkFailed;
    else if (xdrive::linkUp && xdrive::tunnel) {
        target = activeTarget = xdrive::selectedTunnel = xdrive::tunnel;
        out = Readable;
    } else if (waitRc != ETIMEDOUT) out = WorkerFailed;
    else if (!everAttached) out = NoAttach;
    else if (!xdrive::linkUp) out = LinkFailed;
    else out = NoTunnel;
    pthread_mutex_unlock(&xdrive::lock);
    return out;
}

// Existing response matching checks the tunnel address, ECU and UDS prefix.
// For this isolated probe additionally constrain the return destination to our
// registered device. A firmware that routes replies differently stays unknown;
// a future real trace can justify relaxing the guard, never a mock.
void observeResponse(const nbt::most::View& m, void* user) {
    nbt::most::Client* most = static_cast<nbt::most::Client*>(user);
    pthread_mutex_lock(&xdrive::lock);
    const bool waitingForTunnel = xdrive::waiting && !invalid && m.src == activeTarget;
    pthread_mutex_unlock(&xdrive::lock);
    if (!waitingForTunnel) return;
    const unsigned device = most->deviceId();
    if (!device || m.dst != device) {
        static unsigned logged = 0;
        if (logged++ < 4) {
            printf("MOST_PROBE ignored_reply dst=%04X expected=%04X tag=%u\n",
                   m.dst, device, m.hdrTag);
            fflush(stdout);
        }
        return;
    }
    xdrive::response(m, NULL);
}

bool current(unsigned target) {
    pthread_mutex_lock(&xdrive::lock);
    bool ok = !invalid && xdrive::linkUp && xdrive::tunnel == target;
    pthread_mutex_unlock(&xdrive::lock);
    return ok;
}

// Only the already-established diagnostic tunnel envelope and UDS
// ReadDataByIdentifier F150 are constructed by this program. Reuse the
// existing repository transaction matcher; do not link the switch worker.
unsigned readIdentity(nbt::most::Client& most, unsigned target, unsigned address) {
    const uint8_t bytes[] = {0x63, 0xF0, 0x31, 1, 0x0F, 0x0B,
                             (uint8_t)address, 0, 3, 0x22, 0xF1, 0x50};
    const uint8_t prefix[] = {0x62, 0xF1, 0x50};
    nbt::most::Msg m;
    m.dst = target; m.src = 0; m.fblock = 0x06; m.inst = 0xF0;
    m.fkt = 0x050; m.opType = 0; m.txType = 0; m.varTag = 1;
    m.varVal = 0; m.hdrTag = 0xFFFFu;
    m.data.assign(bytes, bytes + sizeof(bytes));
    const std::vector<uint8_t> v = xdrive::transact(most, m, address, 0x22, 0xF150,
                                                   prefix, sizeof(prefix));
    return v.size() >= sizeof(prefix) && !memcmp(&v[0], prefix, sizeof(prefix))
        ? xdrive::softwareId(v, sizeof(prefix)) : 0;
}

void finishAttempt(unsigned minor, int rc, unsigned ids) {
    printf("MOST_PROBE requested=4.%u result=%s valid_ids=%u switch_authorized=0\n",
           minor, resultName(rc), ids);
    fflush(stdout);
    xdrive::finish(rc);
}

void attempt(unsigned minor) {
    // Limit this probe to the existing stock service role, major and two
    // explicit minors. Do not honor arbitrary inherited overrides.
    if (setenv("NBT_MOST_ROLE", "MOSTSubSystemIntel", 1) ||
        setenv("NBT_MOST_MAJOR", "4", 1) ||
        setenv("NBT_MOST_MINOR", minor == 4 ? "4" : "3", 1)) _exit(WorkerFailed);
    unsetenv("NBT_DSI_LIB");
    xdrive::beginTrace("most-probe-read-only");
    nbt::most::Client most;
    if (!most.setInfoTap(&observeRegistry, NULL) ||
        !most.addLinkListener(&observeLink, NULL) ||
        !most.addDevCtrl(0x06F0) ||
        !most.addRoute(0x06, 0xF0, 0x050, nbt::most::kAny, &observeResponse, &most) ||
        !most.start("NBTPROJ_MOST_PROBE")) finishAttempt(minor, OpenFailed, 0);
    unsigned target = 0;
    const int status = discover(target);
    if (status != Readable) finishAttempt(minor, status, 0);
    printf("MOST_PROBE discovery=ok tunnel=%04X requested=4.%u\n", target, minor);
    fflush(stdout);
    const unsigned addresses[] = {0x29, 0x19, 0x18};
    const char* const names[] = {"DSC", "LMV", "EGS"};
    unsigned valid = 0;
    for (unsigned i = 0; i < 3; ++i) {
        if (!current(target)) finishAttempt(minor, LinkFailed, valid);
        // Exactly ReadDataByIdentifier F150: no ECU writes, sessions, resets,
        // switching, DTC clearing, or compatibility/gearbox classification.
        const unsigned id = readIdentity(most, target, addresses[i]);
        if (!current(target)) finishAttempt(minor, LinkFailed, valid);
        if (id) {
            ++valid;
            printf("MOST_PROBE ecu=%s id=%06X\n", names[i], id);
        } else printf("MOST_PROBE ecu=%s id=unknown\n", names[i]);
        fflush(stdout);
    }
    finishAttempt(minor, valid == 3 ? Readable : ReadIncomplete, valid);
}

void handleSignal(int) { interrupted = 1; }

int supervise(unsigned minor) {
    if (interrupted) return Interrupted;
    const long long start = xdrive::millis();
    if (start < 0) return WorkerFailed;
    printf("MOST_PROBE attempt=4.%u\n", minor);
    fflush(stdout);
    const pid_t child = fork();
    if (child < 0) return WorkerFailed;
    if (child == 0) {
        signal(SIGINT, SIG_DFL);
        signal(SIGTERM, SIG_DFL);
        attempt(minor);
        _exit(WorkerFailed);
    }
    int status = 0;
    for (;;) {
        const pid_t ended = waitpid(child, &status, WNOHANG);
        if (ended == child) {
            if (interrupted) return Interrupted;
            return WIFEXITED(status) ? WEXITSTATUS(status) : WorkerFailed;
        }
        if (ended < 0 && errno != EINTR) return WorkerFailed;
        const long long now = xdrive::millis();
        if (interrupted || now < 0 || now - start >= kWorkerMs) {
            // Only our child, not any existing NBT process. Reap it before
            // returning; a watchdog failure must never trigger the older probe.
            kill(child, SIGKILL);
            pid_t reaped;
            do { reaped = waitpid(child, &status, 0); } while (reaped < 0 && errno == EINTR);
            if (reaped != child) return WorkerFailed;
            return interrupted ? Interrupted : now < 0 ? WorkerFailed : WorkerTimedOut;
        }
        usleep(20000);
    }
}
} // namespace

int main(int argc, char** argv) {
    unsigned requested = 0;
    if (argc == 2 && !strcmp(argv[1], "--help")) {
        puts("Usage: nbt_most_probe [--minor 3|4]\nDefault: try 4.4; try 4.3 only if no attachment. Read-only ECU identification.");
        return 0;
    }
    if (argc != 1) {
        if (argc != 3 || strcmp(argv[1], "--minor") ||
            (strcmp(argv[2], "3") && strcmp(argv[2], "4"))) return 2;
        requested = (unsigned)(argv[2][0] - '0');
    }
    signal(SIGINT, handleSignal);
    signal(SIGTERM, handleSignal);
    const unsigned first = requested ? requested : 4;
    int rc = supervise(first);
    unsigned last = first;
    // Never fallback after an attachment, registration failure, partial ECU
    // replies, library error, or supervisor timeout. The old child is reaped.
    if (!requested && first == 4 && rc == NoAttach && !interrupted) {
        puts("MOST_PROBE fallback=4.3 reason=4.4_no_attach");
        fflush(stdout);
        last = 3;
        rc = supervise(3);
    }
    printf("MOST_PROBE final_requested=4.%u result=%s rc=%d switch_authorized=0\n",
           last, resultName(rc), rc);
    fflush(stdout);
    return rc;
}
