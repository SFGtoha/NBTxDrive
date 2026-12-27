#include "history.h"
#include "status.h"
#include "nbt_image_abi.hpp"
#include "../diagnostics/park_setting.hpp"
#include "../diagnostics/cds_gearbox.hpp"
#include <fcntl.h>
#include <dlfcn.h>
#include <signal.h>
#include <spawn.h>
#include <stdio.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
extern char** environ;
namespace bmw {
class IDispatcher; class Bundle; class IPluginApp;
// Parcel (libCoreFramework): 0x14 bytes {data, size, capacity, allocator, position} (Parcel() @0xbd46). Parcel(bool)
// is only used for setProperty below; those parcels are created once and kept (no exported destructor).
class Parcel { public: Parcel(bool); bool readBool(bool&) const;
               // a gauge's action ("Audio gain"): its bytes (_ZNK3bmw6Parcel4sizeEv, _ZNK3bmw6Parcel10getRawDataEv;
               // a Parcel holds its values big-endian, without tags: readInt32 @0xc02e)
               unsigned size() const; const unsigned char* getRawData() const;
               private: uint32_t storage_[5]; };
template<class R,class A1,class A2,class A3,class A4> struct Delegate {
    void* object;
    R (*stub)(void*,A1);
};
typedef Delegate<bool,const Parcel&,void,void,void> ActionDelegate;
typedef Delegate<bool,const BasicString<unsigned short>&,void,void,void> CdsDelegate;
class TextID {
public:
    explicit TextID(unsigned id);   // _ZN3bmw6TextIDC1Ej -> ID(id, 0x28): {u32 id, u32 type}, trivially destructible
private:
    uint32_t storage_[4];           // 8 bytes used, extra room is harmless
};
class PluginApp {
public:
    PluginApp(IDispatcher&,BasicString<char>,const Bundle&,const Bundle&);
    ~PluginApp();
    void post(Runnable*,unsigned);
    void triggerEvent(unsigned);
    void updateModel(unsigned,const TextID&);
    void updateModel(unsigned,int);   // _ZN3bmw9PluginApp11updateModelEji (in this car's libAppFramework.A.so)
    void addHandler(unsigned,unsigned,const ActionDelegate&);
    // _ZN3bmw9PluginApp10addHandlerEjRKNS_8DelegateIbRKNS_6ParcelEvvvEE: an raAction's handler (the command map that
    // PluginApp::invokeCommand(action id, parcel) calls, libAppFramework.A.so 2026-11-27)
    void addHandler(unsigned,const ActionDelegate&);
    void updateModel(unsigned,bool);  // raBoolModel (checkbox)
    // _ZN3bmw9PluginApp11updateModelEjPKc (this car's libAppFramework.A.so): an raDataModel's text, as BMW's own pages
    // fill labels such as "BT Name:" (About, 2026-12-06)
    void updateModel(unsigned,const char*);
    // this car's libAppFramework.A.so (2026-11-17): start() = state 0/4 -> 1 + PluginAppHandler::start() (the queue of
    // post()ed runnables is served from then on); the HMI calls it only when the page is first opened.
    bool start();
    // _ZN3bmw9PluginApp4stopEv: deactivates if active, finalizes, stops PluginAppHandler, waits for its semaphore, and
    // unregisters from the dispatcher (~PluginApp only calls deactivate() in state 2 and skips stop()).
    void stop();
    void cdsAddPropertyChangedEventHandler(BasicString<char>&,unsigned,const CdsDelegate&);
    void cdsRemovePropertyChangedEventHandler(BasicString<char>&);
    // _ZN3bmw9PluginApp11setPropertyEjjRKNS_6ParcelE: component, RHMI property id (1 enabled, 2 selectable, 3 visible,
    // as in BimmerGestalt's RHMIProperty), value
    void setProperty(unsigned,unsigned,const Parcel&);
private:
    uint32_t opaque_[1024];
};
}

namespace {
bmw::PluginApp* g_sysApp=0;
long long menuMs() { struct timespec t; clock_gettime(CLOCK_MONOTONIC,&t); return t.tv_sec*1000LL+t.tv_nsec/1000000; }

const char* const kCheckLog="/fs/ram3/nbt-xdrive-check.log";
const char* const kCheckRc="/fs/ram3/nbt-xdrive-check.rc";
const char* const kSwitchLog="/fs/ram3/nbt-xdrive-switch.log";
const char* const kSwitchRc="/fs/ram3/nbt-xdrive-switch.rc";

bool runWorker(const char* tool,const char* log,const char* rc) {
    const int nul=open("/dev/null",O_RDWR);
    if(nul<0)return false;
    int fdmap[3]={nul,nul,nul};
    struct inheritance inh;
    memset(&inh,0,sizeof(inh));
    inh.flags=SPAWN_SETGROUP|SPAWN_SETSIGDEF|SPAWN_SETSIGMASK|SPAWN_NOZOMBIE;
    inh.pgroup=SPAWN_NEWPGROUP;
    sigfillset(&inh.sigdefault);
    sigemptyset(&inh.sigmask);
    char command[512];
    snprintf(command,sizeof(command),"LD_LIBRARY_PATH=/opt/sys/lib:/lib:/usr/lib "
             "/var/opt/hmi/data/rw/Plugins/NbtXDrive/%s "
             ">%s 2>&1; echo $? >%s.tmp && mv %s.tmp %s",tool,log,rc,rc,rc);
    char* argv[]={(char*)"/bin/sh",(char*)"-c",command,0};
    const bool ok=spawn("/bin/sh",3,fdmap,&inh,argv,environ)>=0;
    close(nul);
    return ok;
}

const unsigned kXdriveModeModel=4;

bool g_switchAllowed=false;
bool g_hybrid=false;
bool g_manual=false;
static bool receiveGearbox(void* object,const bmw::BasicString<unsigned short>& value) {
    if(object!=g_sysApp||!g_sysApp) return true;
    xdrive::clearGearboxCds();
    const unsigned short* data=value.data();
    if(!g_sysApp||!data) return true;
    char json[2048]; size_t i=0;
    while(i+1<sizeof(json)&&data[i]) {
        if(data[i]>127) return true;
        json[i]=(char)data[i]; ++i;
    }
    if(data[i]) return true;
    json[i]=0; unsigned gears=0;
    xdrive::GearboxJson decoded(json);
    if(decoded.manual(gears)) xdrive::saveManualCds(gears);
    return true;
}
static void requestGearbox() {
    xdrive::clearGearboxCds();
    if(!g_sysApp) return;
    bmw::BasicString<char> property("engine.info");
    bmw::CdsDelegate handler={g_sysApp,&receiveGearbox};
    // Resolve the original NBT ABI lazily so an older head unit without CDS
    // async support still loads the unchanged automatic-gearbox UI.
    typedef void (*ReadCds)(bmw::PluginApp*,bmw::BasicString<char>&,const bmw::CdsDelegate&);
    static const char* symbol="_ZN3bmw9PluginApp19cdsGetPropertyAsyncERNS_11BasicStringIcEERKNS_8DelegateIbRKNS1_ItEEvvvEE";
    void* handle=dlopen(NULL,RTLD_LAZY);
    ReadCds read=handle?(ReadCds)dlsym(handle,symbol):0;
    if(!read) {
        if(handle) dlclose(handle);
        handle=dlopen("libAppFramework.A.so",RTLD_LAZY);
        read=handle?(ReadCds)dlsym(handle,symbol):0;
    }
    if(read) read(g_sysApp,property,handler);
    if(handle) dlclose(handle);
}

void showDriveControls(bool allowed) {
    g_switchAllowed=allowed;
    static const bmw::Parcel* const yes=new bmw::Parcel(true);
    static const bmw::Parcel* const no=new bmw::Parcel(false);
    for(unsigned id=14;id<=15;++id) {
        g_sysApp->setProperty(id,1,allowed ? *yes : *no);
        g_sysApp->setProperty(id,2,allowed ? *yes : *no);
    }
}

void showParkSetting();

class XdrivePoll : public bmw::Runnable {
public:
    long long started;
    bool active;
    const char* logPath;
    const char* rcPath;
    XdrivePoll():started(0),active(false),logPath(kCheckLog),rcPath(kCheckRc) {}
    void run() {
        active=false;
        if(!g_sysApp)return;
        FILE* rc=fopen(rcPath,"r");
        if(!rc){
            if(menuMs()-started<40000){active=true;g_sysApp->post(this,100);return;}
            recordOutcome(logPath,menuMs()-started,-1,9,"menu_timeout",true);
            g_sysApp->updateModel(kXdriveModeModel,bmw::TextID(9));
            return;
        }
        int status=-1;
        fscanf(rc,"%d",&status);
        fclose(rc);
        PollDiagnostic diagnostic;
        unsigned mode=9;
        unsigned function=0x100, qualifier=0x100;
        char action[24]="";
        char compatibility[32]="";
        int ready=-1, stopped=-1;
        unsigned egs=0;
        bool verified=false;
        {
            FILE* log=fopen(logPath,"r");
            char line[256];
            while(log&&fgets(line,sizeof(line),log)){
                diagnostic.observe(line);
                unsigned value;
                if(sscanf(line,"XDRIVE EGS %x",&egs)==1)continue;
                if(sscanf(line,"XDRIVE READY %d",&ready)==1)continue;
                if(sscanf(line,"XDRIVE ENGINE_STOPPED %d",&stopped)==1)continue;
                if(sscanf(line,"XDRIVE STATUS %31[^\r\n]",compatibility)==1)continue;
                if(sscanf(line,"XDRIVE QUALIFIER %x",&value)==1)qualifier=value;
                if(sscanf(line,"XDRIVE DSC_LMV_FUNCTION %x",&value)==1)function=value;
                if(sscanf(line,"XDRIVE ACTION %23s",action)==1)continue;
            }
            if(log)fclose(log);
            const bool manual=!strcmp(compatibility,"Manual");
            verified=!strcmp(compatibility,"Verified")||manual;
            g_manual=manual;
            if(logPath==kCheckLog)g_hybrid=egs==0x0F1F20;
            if(g_hybrid && verified) {
                if(ready<0)mode=24;
                else if(!ready)mode=23;
                else if(!strcmp(action,"blocked"))mode=12;
                else if(logPath==kSwitchLog && strcmp(action,"accepted"))mode=9;
                else mode=hybridMode(status,ready,function,qualifier);
            }
            else if(g_hybrid && ready<0)mode=24;
            else if(verified && !g_hybrid)
                mode=(!status && stopped==1) ? 26 : xdriveMode(status,function,qualifier,action);
            else if(!strcmp(compatibility,"Manual candidate"))mode=51;
            else if(!strcmp(compatibility,"Diagnostic only"))mode=13;
            else mode=17;
        }
        g_sysApp->updateModel(8,bmw::TextID(g_hybrid ? 25 : 5));
        showParkSetting();
        const bool hybridAllowed=ready==1 && (mode==14 || mode==15);
        showDriveControls(verified && (g_hybrid ? hybridAllowed : (status==0 || !strcmp(action,"blocked"))));
        const bool failed=status!=0 || mode==9 || mode==17 || mode==24 ||
            (logPath==kSwitchLog && strcmp(action,"accepted"));
        mode=diagnostic.display(mode,action);
        recordOutcome(logPath,menuMs()-started,status,mode,
                      action[0]?action:(failed?"poll_error":"check"),failed);
        g_sysApp->updateModel(kXdriveModeModel,bmw::TextID(mode));
    }
};
XdrivePoll g_xdrivePoll;
bool xdriveStart(const char* tool,bool switching=false) {
    if(!g_sysApp||g_xdrivePoll.active)return true;
    if(switching && !g_switchAllowed)return true;
    showDriveControls(false);
    requestGearbox();
    g_xdrivePoll.logPath=switching?kSwitchLog:kCheckLog;
    g_xdrivePoll.rcPath=switching?kSwitchRc:kCheckRc;
    g_xdrivePoll.started=menuMs();
    if(switching && !rotateSwitch(kSwitchLog)){
        recordOutcome(kSwitchLog,0,-1,9,"history_error",true);
        g_sysApp->updateModel(kXdriveModeModel,bmw::TextID(9));
        return true;
    }
    if(unlink(g_xdrivePoll.rcPath)!=0&&access(g_xdrivePoll.rcPath,F_OK)==0){
        recordOutcome(g_xdrivePoll.logPath,0,-1,9,"rc_cleanup_error",true);
        g_sysApp->updateModel(kXdriveModeModel,bmw::TextID(9));
        return true;
    }
    if(!runWorker(tool,g_xdrivePoll.logPath,g_xdrivePoll.rcPath)){
        recordOutcome(g_xdrivePoll.logPath,menuMs()-g_xdrivePoll.started,-1,9,"spawn_error",true);
        g_sysApp->updateModel(kXdriveModeModel,bmw::TextID(9));
        return true;
    }
    g_sysApp->updateModel(kXdriveModeModel,bmw::TextID(switching?28:8));
    g_xdrivePoll.active=true;
    g_sysApp->post(&g_xdrivePoll,100);
    return true;
}
void showParkSetting() {
    if (!g_sysApp) return;
    const bool enabled = xdrive::parkCheckEnabled();
    g_sysApp->updateModel(37, g_hybrid || g_manual || enabled);
    static const bmw::Parcel* const visible = new bmw::Parcel(true);
    static const bmw::Parcel* const hidden = new bmw::Parcel(false);
    g_sysApp->setProperty(31,1,(g_hybrid || g_manual) ? *hidden : *visible);
    g_sysApp->updateModel(19,bmw::TextID(g_manual ? 48 : (g_hybrid ? 27 : 7)));
    g_sysApp->setProperty(21, 3, (g_hybrid || g_manual || enabled) ? *visible : *hidden);
}

bool parkSettingsFocus(void*, const bmw::Parcel& parcel) {
    bool focused = false;
    parcel.readBool(focused);
    if (focused) showParkSetting();
    return true;
}

bool toggleParkSetting(void*, const bmw::Parcel&) {
    if (!g_hybrid && !g_manual && !g_xdrivePoll.active && !xdrive::saveParkCheck(!xdrive::parkCheckEnabled())) {
        puts("XDRIVE could not save Park check setting");
    }
    showParkSetting();
    return true;
}

bool xdriveFocus(void*,const bmw::Parcel& parcel) {
    bool focused=false;
    parcel.readBool(focused);
    if (focused) {
        showParkSetting();
        xdriveStart("nbt_xdrive_check");
    }
    return true;
}
bool xdrive2wd(void*,const bmw::Parcel&) { return xdriveStart("nbt_xdrive_switch disable",true); }
bool xdrive4wd(void*,const bmw::Parcel&) { return xdriveStart("nbt_xdrive_switch enable",true); }


bmw::IPluginApp* create(bmw::IDispatcher& d,const char* name,const bmw::Bundle& p,const bmw::Bundle& c) {
    bmw::PluginApp* app=new bmw::PluginApp(d,bmw::BasicString<char>(name),p,c);
    g_sysApp=app;
    bmw::ActionDelegate focus={&g_xdrivePoll,&xdriveFocus};
    bmw::ActionDelegate two={&g_xdrivePoll,&xdrive2wd}, four={&g_xdrivePoll,&xdrive4wd};
    app->addHandler(17,two);
    app->addHandler(18,four);
    app->addHandler(10,1,focus);
    bmw::ActionDelegate settings={&g_xdrivePoll,&parkSettingsFocus};
    bmw::ActionDelegate toggle={&g_xdrivePoll,&toggleParkSetting};
    app->addHandler(25,1,settings);
    app->addHandler(36,toggle);
    return reinterpret_cast<bmw::IPluginApp*>(app);
}
void destroy(bmw::IPluginApp* p) {
    bmw::PluginApp* app=reinterpret_cast<bmw::PluginApp*>(p);
    g_sysApp=0;
    g_hybrid=false;
    g_manual=false;
    xdrive::clearGearboxCds();
    g_switchAllowed=false;
    app->stop();
    delete app;
    g_xdrivePoll.active=false;
}
struct PluginAppInfo {
    unsigned short major, minor;
    const char* name; const char* vendor;
    bmw::IPluginApp* (*create)(bmw::IDispatcher&,const char*,const bmw::Bundle&,const bmw::Bundle&);
    void (*destroy)(bmw::IPluginApp*);
};
typedef char InfoSize[(sizeof(PluginAppInfo)==20)?1:-1];
}
extern "C" { PluginAppInfo pluginAppInfo={1,0,"NbtXDrive","NBT-Project",create,destroy}; }
