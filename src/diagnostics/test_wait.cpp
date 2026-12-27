// Host-only synthetic MOST callbacks. No vehicle or network access.
#include <stdint.h>
#include <assert.h>
#include <stdio.h>
#include <vector>
#include <pthread.h>
namespace nbt { namespace most {
enum LinkState { kDetached, kRegistering, kRefused, kCommNotOk, kUp };
struct Msg {};
struct View { unsigned src; const uint8_t* data; size_t len; };
const unsigned kAttrRegistry=42;
unsigned rdLe32(const uint8_t* p) { return p[0]; }
unsigned rdLe16(const uint8_t* p) { return p[0]+256*p[1]; }
struct Client { int scenario; bool send(const Msg&); };
}}
#include "most_wait.hpp"
using namespace xdrive;
static void good() {
    const uint8_t data[]={0,0,0x71,1,15,11,25,0,4,0x62,0x40,2,7};
    nbt::most::View v={1,data,sizeof(data)};
    response(v,0);
}
static void* delayed(void*) { usleep(30000); good(); return 0; }
static pthread_t worker;
bool nbt::most::Client::send(const Msg&) {
    uint8_t data[]={0,0,0x71,1,15,11,25,0,3,0x7F,0x22,0x78};
    View v={1,data,sizeof(data)};
    switch (scenario) {
        case 0: good(); break;
        case 1: response(v,0); assert(!pthread_create(&worker,0,delayed,0)); break;
        case 2: data[11]=0x31; response(v,0); break;
        case 3: linkState(kDetached,0); break;
        case 4: return false;
        case 5: data[6]=12; data[11]=0x31; response(v,0); break;
        case 6: data[2]=0x7F; data[3]=0x31; data[4]=0x22; response(v,0); break;
    }
    return true;
}
int main() {
    beginTrace("host");
    const uint8_t row[]={1,0,0,0,1,0,0xf0,6};
    registry(42,row,sizeof(row),0);
    linkState(nbt::most::kUp,0);
    assert(waitTunnel()==1);
    for(int i=0;i<7;++i) {
        linkInvalid=false; tunnel=selectedTunnel=1;
        linkState(nbt::most::kUp,0);
        nbt::most::Client c={i};
        nbt::most::Msg m;
        uint8_t prefix[]={0x62,0x40,2};
        long long start=millis();
        std::vector<uint8_t> v=transact(c,m,25,34,0x4002,prefix,3);
        if(i==1) {pthread_join(worker,0); assert(pending==1);}
        if(i<2) assert(v.size()==4 && v[3]==7);
        else if(i==2) assert(v.size()==3 && v[2]==0x31);
        else assert(v.empty());
        if(i==5) assert(millis()-start>=3990);
        if(i==6) assert(outerError==0x22);
    }
    puts("MOST replay OK");
}
