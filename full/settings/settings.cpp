#ifndef NOMINMAX
#define NOMINMAX
#endif
#include "settings.hpp"
#include "menu.hpp"
#if defined(_WIN32)
#include <windows.h>
#include <winrt/Windows.Foundation.h>
#include <winrt/Windows.Foundation.Collections.h>
#include <winrt/Windows.UI.Core.h>
#include <winrt/Windows.Gaming.Input.h>
#include <winrt/Windows.UI.Popups.h>
#include <winrt/Windows.System.h>
#include <d3d11.h>
#include <dxgi1_2.h>
#include <d2d1_1.h>
#include <d2d1_1helper.h>
#include <dwrite.h>
#include <cmath>

#pragma comment(lib, "d3d11.lib")
#pragma comment(lib, "dxgi.lib")
#pragma comment(lib, "d2d1.lib")
#pragma comment(lib, "dwrite.lib")

namespace courage::setup {
using winrt::check_hresult;
using winrt::com_ptr;
using winrt::Windows::UI::Core::CoreWindow;
using winrt::Windows::UI::Core::CoreProcessEventsOption;

struct Pad {
    Input held=Input::None;
    ULONGLONG repeat=0;
    static Input read() noexcept {
        using namespace winrt::Windows::Gaming::Input;
        using B=GamepadButtons;
        try {
            for(auto pad:Gamepad::Gamepads()) {
                auto reading=pad.GetCurrentReading();
                auto on=[&](B button){return (reading.Buttons&button)!=B::None;};
                if(on(B::B))return Input::B;
                if(on(B::A))return Input::A;
                if(on(B::X))return Input::X;
                if(on(B::Y))return Input::Y;
                if(on(B::Menu))return Input::Play;
                if(on(B::LeftShoulder))return Input::Prev;
                if(on(B::RightShoulder))return Input::Next;
                if(reading.LeftTrigger>.6)return Input::PageUp;
                if(reading.RightTrigger>.6)return Input::PageDown;
                if(on(B::DPadUp)||reading.LeftThumbstickY>.63)return Input::Up;
                if(on(B::DPadDown)||reading.LeftThumbstickY<-.63)return Input::Down;
                if(on(B::DPadLeft)||reading.LeftThumbstickX<-.63)return Input::Left;
                if(on(B::DPadRight)||reading.LeftThumbstickX>.63)return Input::Right;
            }
        } catch(...) { /* Disconnect during enumeration. */ }
        return Input::None;
    }
    Input poll() {
        auto k=read();
        auto now=GetTickCount64();
        if(k!=held) {held=k;repeat=now+390;return k;}
        if(k==Input::None || k==Input::A || k==Input::B || k==Input::Play || k==Input::Y || now<repeat)
            return Input::None;
        repeat=now+(k==Input::Prev||k==Input::Next?180:90);
        return k;
    }
};

struct Core {
    using Key=winrt::Windows::System::VirtualKey;
    CoreWindow window=CoreWindow::GetForCurrentThread();
    bool closing=false;
    Input key=Input::None;
    Pad pad;
    CoreWindow::Closed_revoker closed{window.Closed(winrt::auto_revoke,[this](auto&&,auto&&){closing=true;})};
    CoreWindow::KeyDown_revoker keyDown{window.KeyDown(winrt::auto_revoke,[this](auto&&,auto&& event){
        switch(event.VirtualKey()) {
        case Key::Enter:key=Input::A;break;
        case Key::Escape:key=Input::B;break;
        case Key::Back:key=Input::X;break;
        case Key::Delete:key=Input::Y;break;
        case Key::Left:key=Input::Left;break;
        case Key::Right:key=Input::Right;break;
        case Key::Up:key=Input::Up;break;
        case Key::Down:key=Input::Down;break;
        case Key::PageUp:key=Input::Prev;break;
        case Key::PageDown:key=Input::Next;break;
        case Key::F5:key=Input::Play;break;
        default:break;
        }
    })};
    void pump() { window.Dispatcher().ProcessEvents(CoreProcessEventsOption::ProcessAllIfPresent); }
    Input poll() {
        auto k=pad.poll();
        return key==Input::None?k:std::exchange(key,Input::None);
    }
    void release() {
        auto until=GetTickCount64()+390;
        while(!closing&&Pad::read()!=Input::None&&GetTickCount64()<until) {pump();SleepEx(10,FALSE);}
        key=Input::None;pad.held=Pad::read();pad.repeat=GetTickCount64()+390;
    }
};

// This swap chain belongs only to the pre-game settings page. Release all D2D
// bitmap references, then flush D3D11 before SDL binds the gameplay swap chain.
class Screen {
    com_ptr<ID3D11Device> d3;
    com_ptr<ID3D11DeviceContext> context;
    com_ptr<IDXGISwapChain1> chain;
    com_ptr<ID2D1Factory1> factory;
    com_ptr<ID2D1Device> device;
    com_ptr<ID2D1DeviceContext> target;
    com_ptr<ID2D1SolidColorBrush> ink;
    com_ptr<IDWriteFactory> type;
    com_ptr<IDWriteTextFormat> heading,large,body,detail,meta;
    static constexpr UINT32 bg=0x09131d, baseColor=0x112431, mint=0x8fedd4,
        cream=0xffd792, white=0xf2f7fa, secondary=0xb2c7d4, muted=0x8ba6b6;
    void format(com_ptr<IDWriteTextFormat>& out,float size,bool bold=false) {
        check_hresult(type->CreateTextFormat(L"Segoe UI",nullptr,bold?DWRITE_FONT_WEIGHT_SEMI_BOLD:DWRITE_FONT_WEIGHT_NORMAL,
            DWRITE_FONT_STYLE_NORMAL,DWRITE_FONT_STRETCH_NORMAL,size,L"en-US",out.put()));
        check_hresult(out->SetParagraphAlignment(DWRITE_PARAGRAPH_ALIGNMENT_CENTER));
    }
    void box(float x,float y,float w,float h,UINT32 color) {
        ink->SetColor(D2D1::ColorF(color));
        target->FillRectangle(D2D1::RectF(x,y,x+w,y+h),ink.get());
    }
    void label(const string& value,const com_ptr<IDWriteTextFormat>& font,float x,float y,float w,float h,
               UINT32 color,bool right=false,bool wrap=false) {
        if(value.empty())return;
        winrt::hstring wide;
        try {wide=winrt::to_hstring(value);}
        catch(...) {wide=L"Text unavailable";}
        ink->SetColor(D2D1::ColorF(color));
        font->SetTextAlignment(right?DWRITE_TEXT_ALIGNMENT_TRAILING:DWRITE_TEXT_ALIGNMENT_LEADING);
        font->SetWordWrapping(wrap?DWRITE_WORD_WRAPPING_WRAP:DWRITE_WORD_WRAPPING_NO_WRAP);
        target->DrawText(wide.c_str(),static_cast<UINT32>(wide.size()),font.get(),D2D1::RectF(x,y,x+w,y+h),
                         ink.get(),D2D1_DRAW_TEXT_OPTIONS_CLIP);
    }
    void begin() {
        target->BeginDraw();
        target->Clear(D2D1::ColorF(bg));
        box(100,163,1720,2,0x28434f);
        box(100,933,1720,2,0x28434f);
        label("COURAGE REBORN     /     DUSKLIGHT   1.0.6",meta,100,52,810,36,mint);
        label("Randomizer",heading,98,83,820,70,white);
    }
    void present() {
        check_hresult(target->EndDraw());
        check_hresult(chain->Present(1,0));
    }
    void modal(const string& title,const string& text,const string& prompt,UINT32 color) {
        box(330,325,1260,426,0x040c13);
        box(337,332,1246,412,0x173240);
        box(337,332,1246,6,color);
        label(title,heading,395,370,1130,68,white);
        label(text,body,395,450,1130,155,secondary,false,true);
        label(prompt,detail,395,638,1130,55,color);
    }
    void keyboard(const Menu& menu) {
        label("Edit seed name",large,125,190,1650,50,white);
        box(125,250,1670,112,baseColor);
        label(menu.editing+"_",body,150,255,1610,100,mint,false,true);
        for(int i=0;i<70;++i) {
            float x=126.f+168.f*(i%10),y=378.f+72.f*(i/10);
            bool on=menu.letter==i;
            box(x,y,156,62,on?mint:baseColor);
            auto character=Menu::keys[i];
            label(character==' '?"Space":string(1,character),body,x+(character==' '?38:68),y,108,62,on?bg:white);
        }
        label(menu.note,detail,125,875,1650,49,cream);
        label("D-pad   Move        A   Type        X   Erase        Y   Clear        Menu   Save name        B   Cancel",body,125,947,1660,65,white);
    }
public:
    explicit Screen(CoreWindow const& window) {
        check_hresult(D3D11CreateDevice(nullptr,D3D_DRIVER_TYPE_HARDWARE,nullptr,D3D11_CREATE_DEVICE_BGRA_SUPPORT,
            nullptr,0,D3D11_SDK_VERSION,d3.put(),nullptr,context.put()));
        auto dxDevice=d3.as<IDXGIDevice1>();
        com_ptr<IDXGIAdapter> adapter;
        check_hresult(dxDevice->GetAdapter(adapter.put()));
        com_ptr<IDXGIFactory2> dxFactory;
        check_hresult(adapter->GetParent(__uuidof(IDXGIFactory2),dxFactory.put_void()));
        DXGI_SWAP_CHAIN_DESC1 desc{};
        desc.Width=1920;desc.Height=1080;
        desc.Format=DXGI_FORMAT_B8G8R8A8_UNORM;
        desc.SampleDesc.Count=1;
        desc.BufferUsage=DXGI_USAGE_RENDER_TARGET_OUTPUT;
        desc.BufferCount=2;
        desc.Scaling=DXGI_SCALING_STRETCH;
        desc.SwapEffect=DXGI_SWAP_EFFECT_FLIP_SEQUENTIAL;
        desc.AlphaMode=DXGI_ALPHA_MODE_IGNORE;
        check_hresult(dxFactory->CreateSwapChainForCoreWindow(d3.get(),
            reinterpret_cast<IUnknown*>(winrt::get_abi(window)),&desc,nullptr,chain.put()));
        check_hresult(D2D1CreateFactory(D2D1_FACTORY_TYPE_SINGLE_THREADED,__uuidof(ID2D1Factory1),nullptr,factory.put_void()));
        check_hresult(factory->CreateDevice(dxDevice.get(),device.put()));
        check_hresult(device->CreateDeviceContext(D2D1_DEVICE_CONTEXT_OPTIONS_NONE,target.put()));
        com_ptr<IDXGISurface> surface;
        check_hresult(chain->GetBuffer(0,__uuidof(IDXGISurface),surface.put_void()));
        com_ptr<ID2D1Bitmap1> bitmap;
        auto props=D2D1::BitmapProperties1(D2D1_BITMAP_OPTIONS_TARGET|D2D1_BITMAP_OPTIONS_CANNOT_DRAW,
            D2D1::PixelFormat(desc.Format,D2D1_ALPHA_MODE_IGNORE),96.f,96.f);
        check_hresult(target->CreateBitmapFromDxgiSurface(surface.get(),&props,bitmap.put()));
        target->SetTarget(bitmap.get());
        target->SetDpi(96.f,96.f);
        check_hresult(target->CreateSolidColorBrush(D2D1::ColorF(white),ink.put()));
        check_hresult(DWriteCreateFactory(DWRITE_FACTORY_TYPE_SHARED,__uuidof(IDWriteFactory),
            reinterpret_cast<IUnknown**>(type.put())));
        format(heading,49,true);format(large,36,true);format(body,29,true);format(detail,26);format(meta,22,true);
    }
    ~Screen() {
        if(target)target->SetTarget(nullptr);
        ink=nullptr;target=nullptr;device=nullptr;factory=nullptr;
        chain=nullptr;
        if(context){context->ClearState();context->Flush();}
    }
    void busy(const string& seed,ULONGLONG elapsed) {
        begin();
        label("Generating world",heading,260,337,1400,80,white);
        label(seed,large,260,434,1400,96,cream,false,true);
        box(260,559,1400,8,baseColor);
        auto pos=static_cast<float>(std::abs(static_cast<int>(elapsed%3600)-1800))/1800.f;
        box(260+pos*1160,559,240,8,mint);
        label("Working through the selected rules, item placements and hints. Keep this window open.",
              detail,260,603,1400,72,secondary,false,true);
        label(to_string(elapsed/1000)+" s",body,1460,354,200,55,mint,true);
        present();
    }
    void draw(Menu& menu) {
        begin();
        if(menu.isTyping) {keyboard(menu);present();return;}
        label("SEED",meta,1010,52,810,36,cream,true);
        label(menu.p.cfg.GetSeed(),body,790,78,1030,80,white,true,true);
        box(100,190,408,721,baseColor);
        for(int n=0;n<numberTabs;++n) {
            float y=207.f+n*46.f;
            if(n==menu.tab) {box(100,y,408,46,0x234454);box(100,y,5,46,mint);}
            label(labels[n],detail,130,y,345,46,n==menu.tab?mint:secondary);
        }
        label(menu.title(),large,549,184,940,61,white);
        label(to_string(menu.cursor()+1)+"  /  "+to_string(menu.count()),detail,1520,184,285,61,muted,true);
        int first=menu.start();
        for(int n=first;n<std::min(first+visibleRows,menu.count());++n) {
            auto r=menu.row(n);
            float y=252.f+(n-first)*52.f;
            bool on=n==menu.cursor();
            if(on)box(538,y,1280,50,mint);
            else if((n-first)%2==0)box(538,y,1280,50,0x0d1c29);
            if(r.changed)box(546,y+19,11,11,on?bg:cream);
            label(r.label,detail,569,y,r.value.empty()?1218.f:831.f,50,on?bg:white);
            label(r.value,detail,1404,y,390,50,on?bg:r.changed?cream:secondary,true);
        }
        label(menu.note.empty()?menu.row(menu.cursor()).help:menu.note,detail,553,776,1250,143,
              menu.note.empty()?secondary:cream,false,true);
        label("LB / RB   Section      LT / RT   Page      D-pad   Move or change      A   Choose      X   Default      Y   Roll      Menu   Play      B   Back",
              detail,100,948,1720,66,white,false,true);
        if(menu.exitPrompt)modal("Leave the randomizer?","Unsaved changes to these settings will be lost. Saved seeds stay available.","A   Exit       B   Keep editing",cream);
        if(menu.resetPrompt)modal("Restore defaults?","This resets the current rules and starting inventory. Your seed name stays the same.","A   Restore defaults       B   Cancel",cream);
        if(menu.savePrompt)modal("Save preset "+to_string(menu.slot)+"?","This replaces any settings in this slot. Your saved games stay separate.","A   Save       B   Cancel",cream);
        present();
    }
};

static void report(const std::exception& e) {
    std::fprintf(stderr,"Randomizer settings: %s\n",e.what());
}
static string runWorker(Menu& menu,Engine& engine,Core& core, Screen* screen) {
    auto time=GetTickCount64();
    auto name=menu.p.cfg.GetSeed();
    auto task=std::async(std::launch::async,[&] {return menu.p.generate(menu.base,engine,menu.expected);});
    while(task.wait_for(std::chrono::milliseconds(16))!=std::future_status::ready) {
        core.pump();
        if(!core.closing && screen && core.window.Visible())screen->busy(name,GetTickCount64()-time);
    }
    return task.get();
}
static bool controller(Menu& menu,Engine& engine,Core& core) {
    Screen screen(core.window);
    core.release();
    while(!core.closing) {
        core.pump();
        if(core.closing)break;
        if(!core.window.Visible()){SleepEx(30,FALSE);continue;}
        try {
            auto reply=menu.input(core.poll());
            if(reply==Choice::Leave)return false;
            if(reply==Choice::Begin) {
                auto hash=runWorker(menu,engine,core,&screen);
                std::fprintf(stderr,"Selected randomizer world %s\n",hash.c_str());
                core.release();
                return !core.closing;
            }
        } catch(const std::exception& e) {
            report(e); menu.note=e.what();
            core.release();
        }
        screen.draw(menu);
    }
    return false;
}

// If the GPU cannot open the temporary settings surface, preserve access to
// the last saved profile and to the phone-friendly permalink import.
static bool fallback(Menu& menu,Engine& engine,Core& core) {
    using namespace winrt::Windows::UI::Popups;
    using Status=winrt::Windows::Foundation::AsyncStatus;
    auto ask=[&](const string& text) {
        MessageDialog dialog(winrt::to_hstring(text),L"Courage Reborn Randomizer");
        dialog.Commands().Append(UICommand(L"Play"));
        dialog.Commands().Append(UICommand(L"Load Import.txt"));
        dialog.Commands().Append(UICommand(L"Cancel"));
        dialog.CancelCommandIndex(2);
        auto op=dialog.ShowAsync();
        while(op.Status()==Status::Started) {
            core.pump();
            if(core.closing){op.Cancel();return 0;}
            SleepEx(15,FALSE);
        }
        if(op.Status()!=Status::Completed)return 0;
        auto item=op.GetResults();
        if(!item)return 0;
        return item.Label()==L"Play"?1:item.Label()==L"Load Import.txt"?2:0;
    };
    core.release();
    while(!core.closing) {
        auto choice=ask("The full-screen menu is unavailable. Use your current settings for "+
                        menu.p.cfg.GetSeed()+" or load a permalink.\n"+menu.note.substr(0,260));
        if(!choice)return false;
        try {
            if(choice==2){ menu.p.permalink(read(menu.base/"Import.txt",8192));menu.dirty();menu.checkForced(); }
            runWorker(menu,engine,core,nullptr);
            core.release();
            return !core.closing;
        } catch(const std::exception& e) {report(e);menu.note=e.what();}
    }
    return false;
}
} // namespace courage::setup

bool cr_settings(const std::filesystem::path& base,randomizer::Randomizer& engine) {
    using namespace courage::setup;
    try {
        if(!CoreWindow::GetForCurrentThread())return false;
        Core core;
        Menu menu(base);
        try {return controller(menu,engine,core);}
        catch(const winrt::hresult_error& e) {
            std::fprintf(stderr,"Settings surface unavailable (0x%08x)\n",static_cast<unsigned>(e.code().value));
            return fallback(menu,engine,core);
        }
    } catch(const std::exception& e) {report(e);}
    catch(...) {std::fprintf(stderr,"Randomizer settings UI unavailable\n");}
    return false;
}
#endif
