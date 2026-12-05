#include <windows.h>
#include <winrt/Windows.Foundation.h>
#include <winrt/Windows.ApplicationModel.Activation.h>
#include <winrt/Windows.ApplicationModel.Core.h>
#include <winrt/Windows.UI.Core.h>
#include "HubMode.h"
#include "TpSolo.h"
#include <map>
#include <thread>

namespace fs = std::filesystem;
using namespace winrt;
using namespace Windows::ApplicationModel::Core;
using namespace Windows::UI::Core;

void require(bool condition, const char* message) {
    if (!condition) throw std::runtime_error(message);
}
void put(const fs::path& path,const std::string& value) {
    std::ofstream out(path,std::ios::binary); out << value; out.close();
    require(!out.fail(),"Cannot write the native test fixture");
}

void prove(const fs::path& local) {
    auto root = local/"TwilitRealm"/"Dusklight";
    fs::create_directories(root);
    const auto marker = root/"zelda-hub-mode.txt";
    std::map<std::string,bool> modes{{"vanilla",true}};
    for (const auto& [choice,id] : std::map<std::string,std::string>{
        {"regular","vanilla"},{"randomizer","randomizer_dev.twilitrealm.randomizer"},
        {"solo","archipelago_com.noahsmaximum.dusklight_archipelago"},
        {"online","archipelago_com.noahsmaximum.dusklight_archipelago"}}) {
        put(marker,"\xef\xbb\xbf"+choice+"\r\n");
        if (!modes.count(id)) {
            require(!zelda_hub::takeMode(root,modes) && fs::exists(marker),"Selection lost before mod registration");
        }
        modes[id]=true;
        require(zelda_hub::takeMode(root,modes)==id && !fs::exists(marker),"Wrong native one-shot selection");
    }
    auto network=tp_solo::folder(); fs::create_directories(network);
    require(network==local/L"Archipelago","Unexpected WinRT LocalState");
    std::string host="previous",name="existing",password="unchanged",seed="old";
    tp_solo::newSave(host,name,password,seed);
    require(host=="previous" && name=="existing" && password=="unchanged" && seed.empty(),"Existing manual defaults changed");
    auto online=network/"tp-online-launch.json";
    put(online,R"({"enabled":true,"url":"wss://example.test:1234","name":"Twilight","password":"test-only","expectedSeed":"12345"})");
    tp_solo::newSave(host,name,password,seed);
    require(host=="wss://example.test:1234" && name=="Twilight" && password=="test-only" && seed=="12345" && !fs::exists(online),"Online prefill or cleanup failed");
    auto plan=R"({"seed":"12345"})";
    auto digest=zelda::ap::solo::sha256(plan);
    fs::create_directories(network/"solo"); put(network/"solo"/(digest+".json"),plan);
    put(network/"tp-solo.json",tp_solo::Json({{"enabled",true},{"url","solo://"+digest},{"name","Twilight"},{"expectedSeed","12345"}}).dump());
    tp_solo::newSave(host,name,password,seed);
    require(host=="ws://zelda-solo/"+digest && name=="Twilight" && password.empty() && seed=="12345","Solo prefill failed");
    fs::remove(network/"tp-solo.json");
    put(local/"routes-ok.txt","Four choices resolved in AppContainer; online credential consumed; solo SHA-256 checked");
    auto game=LoadPackagedLibrary(L"Native\\twilight\\TwilightPrincessRandomizer.exe",0);
    if (!game) throw std::runtime_error("Map real TP EXE: "+std::to_string(GetLastError()));
    auto core=LoadPackagedLibrary(L"tp_archipelago_core.dll",0);
    if (!core) throw std::runtime_error("Load real TP AP DLL: "+std::to_string(GetLastError()));
    for(auto symbol:{"mod_meta","mod_ctx","mod_initialize","mod_update","mod_shutdown"}) {
        require(GetProcAddress(core,symbol)!=nullptr,"Missing mod lifecycle export");
    }
    auto imports=tp_solo::Json::parse(zelda::ap::solo::readFile(local/"game-imports.json",2u<<20));
    require(imports.size()>=734,"Game import fixture incomplete");
    for(const auto& entry:imports) {
        const auto symbol=entry.at("name").get<std::string>();
        const auto rva=entry.at("rva").get<size_t>();
        const auto bound=*reinterpret_cast<const uintptr_t*>(reinterpret_cast<uintptr_t>(core)+rva);
        auto actual=GetProcAddress(game,symbol.c_str());
        require(actual && reinterpret_cast<uintptr_t>(actual)==bound,"AP import was not bound to its original host symbol");
    }
    put(local/"dll-ok.txt","Windows bound "+std::to_string(imports.size())+" gameplay IAT entries and all 5 mod lifecycle exports.");
}

struct View : implements<View,IFrameworkView> {
    bool done=false;
    CoreWindow window{nullptr};
    void Initialize(CoreApplicationView const& app) {
        app.Activated([this](auto const&,auto const&){
            window.Activate();
            auto local=fs::path(Windows::Storage::ApplicationData::Current().LocalFolder().Path().c_str());
            try { prove(local); }
            catch (const hresult_error& e) {put(local/"failure.txt",to_string(e.message()));}
            catch (const std::exception& e) {put(local/"failure.txt",e.what());}
            done=true;
        });
    }
    void SetWindow(CoreWindow const& w){window=w;}
    void Load(hstring const&){}
    void Run(){while(!done)window.Dispatcher().ProcessEvents(CoreProcessEventsOption::ProcessAllIfPresent);}
    void Uninitialize(){}
};
struct Source : implements<Source,IFrameworkViewSource> {
    IFrameworkView CreateView() const { return make<View>(); }
};
int WINAPI wWinMain(HINSTANCE,HINSTANCE,PWSTR,int) {
    init_apartment(apartment_type::multi_threaded);
    CoreApplication::Run(make<Source>());
    return 0;
}
