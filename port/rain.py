"""Apply the Xbox/UWP backend to Courage Reborn's Rainfall at 72c9953.

Run once in a fresh checkout with pc/external/rainfall populated.
No desktop DXC binaries or external shader compiler submodules are required.
"""
from pathlib import Path
import sys

rf = Path(sys.argv[1]) / 'pc/external/rainfall'


def read(path):
    return (rf / path).read_text(encoding='utf-8')


def write(path, data):
    (rf / path).write_text(data, encoding='utf-8', newline='\n')


def replace(txt, old, new, count=1):
    if txt.count(old) != count:
        raise RuntimeError(f"Unexpected Rainfall revision at {old!r}")
    return txt.replace(old, new)


def splice(txt, start, end, new, count=1):
    if txt.count(start) != count:
        raise RuntimeError(f"Unexpected Rainfall region at {start!r}")
    for _ in range(count):
        a = txt.index(start)
        b = txt.index(end, a + len(start))
        txt = txt[:a] + new + txt[b:]
    return txt


# SDL's D3D12 backend accepts DXBC emitted by Windows' SM 5.1 compiler.
# The register spaces in the generated HLSL must be preserved, hence 5.1.
write("cmake/dependencies.cmake", '''\
if(NOT TARGET SDL3::SDL3)
    find_package(SDL3 CONFIG REQUIRED)
endif()
set(RAINFALL_USE_SDL3_GPU ON)
set(HAS_OPENGL FALSE)
set(HAS_SHADERCROSS FALSE)
set(RAINFALL_DEV_MODE OFF)
set(RAINFALL_DEV_IMGUI OFF)
set(RAINFALL_EXTRAS_DISCORD_RPC OFF)
''')
p = 'CMakeLists.txt'
s = replace(read(p), 'check_ipo_supported(RESULT RAINFALL_USE_IPO)', 'set(RAINFALL_USE_IPO OFF)')
write(p, s + '''
target_sources(rainfall PRIVATE src/rainfall/render/sdl/uwp_fxc.cpp)
target_link_libraries(rainfall PUBLIC d3dcompiler)
target_compile_definitions(rainfall PRIVATE RF_UWP_FXC=1 NOMINMAX)
''')

# Keep Windows and d3dcompiler.h macros out of the GX code. The caller
# releases successful outputs with SDL_free on both cache and render paths.
sdl = 'src/rainfall/render/sdl/'
write(sdl+'uwp_fxc.cpp', r'''#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#include <d3dcompiler.h>
#include <SDL3/SDL.h>
#include <cstring>

namespace rainfall::gpu {
void* compileUwpDxbc(const char* source, const char* entry, SDL_GPUShaderStage stage, size_t* size) {
    *size = 0;
    ID3DBlob* code = nullptr;
    ID3DBlob* errors = nullptr;
    const char* profile = stage == SDL_GPU_SHADERSTAGE_VERTEX ? "vs_5_1" : "ps_5_1";
    HRESULT hr = D3DCompile(source, std::strlen(source), "Rainfall", nullptr, nullptr,
                            entry, profile, D3DCOMPILE_OPTIMIZATION_LEVEL1, 0, &code, &errors);
    void* result = nullptr;
    if (FAILED(hr) || !code) {
        const char* reason = errors ? static_cast<const char*>(errors->GetBufferPointer()) : "";
        SDL_SetError("FXC %s %s (0x%08x) %.1600s", profile, entry, (unsigned)hr, reason);
        SDL_LogError(SDL_LOG_CATEGORY_GPU, "%s", SDL_GetError());
    } else {
        result = SDL_malloc(code->GetBufferSize());
        if (result) {
            *size = code->GetBufferSize();
            std::memcpy(result, code->GetBufferPointer(), *size);
        } else {
            SDL_SetError("Not enough memory to copy Rainfall shader bytecode");
        }
    }
    if (code) code->Release();
    if (errors) errors->Release();
    return result;
}
}
''')
p = sdl + 'gpu_pipeline_sdl.cpp'
s = replace(read(p), '#if HAS_SHADERCROSS\n#include <SDL3_shadercross/SDL_shadercross.h>\n#endif',
            '''namespace rainfall::gpu {
void* compileUwpDxbc(const char*, const char*, SDL_GPUShaderStage, size_t*);
}''')
s = replace(s, '#if HAS_SHADERCROSS || defined(__APPLE__)', '#if RF_UWP_FXC', 4)
s = splice(s, '    if (s_targetFormat == SDL_GPU_SHADERFORMAT_MSL && strstr(source, "<metal_stdlib>")) {',
           '    if (!compiledCode) {',
           '''    compiledCode = compileUwpDxbc(source, entrypoint, stage, &compiledSize);

''', 2)
s = splice(s, '#if HAS_SHADERCROSS\n    SDL_SetBooleanProperty', '    if (config) {', '')
s = splice(s, '#if HAS_SHADERCROSS\n    rainfall::logging::info("sdl", "SDL_ShaderCross_Init...',
           '    rainfall::logging::info("sdl", "pipeline shader setup',
           '''#if RF_UWP_FXC
    s_deviceFormats = SDL_GetGPUShaderFormats(device);
    s_shadercrossReady = (s_deviceFormats & SDL_GPU_SHADERFORMAT_DXBC) != 0;
    if (!s_shadercrossReady) {
        rainfall::logging::error("sdl", "D3D12 driver lacks DXBC, formats=0x%x", (unsigned)s_deviceFormats);
        return;
    }
    s_targetFormat = SDL_GPU_SHADERFORMAT_DXBC;
''')
s = replace(s, '#if HAS_SHADERCROSS\n    SDL_ShaderCross_Quit();\n#endif', '')
write(p, s)

p = sdl + 'renderer_sdl.cpp'
s = splice(read(p), '    const SDL_GPUShaderFormat rfShaderFormats = ',
           '    {\n        const int nDrivers = SDL_GetNumGPUDrivers();',
           '''    const SDL_GPUShaderFormat rfShaderFormats = SDL_GPU_SHADERFORMAT_DXBC;
    const char* rfForcedDriver = "direct3d12";
''')
s = splice(s, '#if defined(_WIN32)\n    if (rfForcedDriver == nullptr) {',
           '    if (!s_gpuDevice) {\n        rainfall::logging::info("sdl", "trying SDL_CreateGPUDevice(driver=%s)', '')
s = replace(s, '        s_gpuDevice = SDL_CreateGPUDevice(rfShaderFormats, gpuDebugMode, rfForcedDriver);',
            '''        SDL_PropertiesID props = SDL_CreateProperties();
        if (props) {
            SDL_SetStringProperty(props, SDL_PROP_GPU_DEVICE_CREATE_NAME_STRING, rfForcedDriver);
            SDL_SetBooleanProperty(props, SDL_PROP_GPU_DEVICE_CREATE_DEBUGMODE_BOOLEAN, gpuDebugMode);
            SDL_SetBooleanProperty(props, SDL_PROP_GPU_DEVICE_CREATE_SHADERS_DXBC_BOOLEAN, true);
            // No compute passes or UAVs are used by this graphics-only pipeline.
            SDL_SetBooleanProperty(props, SDL_PROP_GPU_DEVICE_CREATE_D3D12_ALLOW_FEWER_RESOURCE_SLOTS_BOOLEAN, true);
            s_gpuDevice = SDL_CreateGPUDeviceWithProperties(props);
            SDL_DestroyProperties(props);
        }''')
s = splice(s, '    SDL_GPUPresentMode mode;\n    if (enabled) {', '\n}\n} // namespace rainfall::sdlgpu',
           '''    SDL_GPUPresentMode mode = SDL_GPU_PRESENTMODE_VSYNC;
    if (!enabled) {
        mode = SDL_WindowSupportsGPUPresentMode(s_gpuDevice, nativeWindow, SDL_GPU_PRESENTMODE_IMMEDIATE)
            ? SDL_GPU_PRESENTMODE_IMMEDIATE : SDL_GPU_PRESENTMODE_MAILBOX;
    }
    if (SDL_SetGPUSwapchainParameters(s_gpuDevice, nativeWindow, SDL_GPU_SWAPCHAINCOMPOSITION_SDR, mode)) {
        rainfall::logging::info("sdl", "Xbox VSync %s, requested interval %d", enabled ? "on" : "off", enabled ? 1 : 0);
        return true;
    }
    rainfall::logging::warn("sdl", "Xbox present mode rejected: %s", SDL_GetError());
    return !enabled && SDL_SetGPUSwapchainParameters(s_gpuDevice, nativeWindow,
        SDL_GPU_SWAPCHAINCOMPOSITION_SDR, SDL_GPU_PRESENTMODE_VSYNC);''')
write(p, s)
p = 'src/rainfall/window/window_sdl3.cpp'
s = splice(read(p), 'void rainfall::Window::applyWindowMode(', 'bool rainfall::Window::hasInputFocus()',
           '''void rainfall::Window::applyWindowMode(rainfall::WindowMode, int, int) {
    // Xbox owns the CoreWindow and supplies its pixel bounds.
    if (m_window) SDL_SyncWindow(static_cast<SDL_Window*>(m_window));
}

''')
s = replace(s, 'SDL_CreateWindow(title, width, height, rainfall::window::mapWindowFlags(flags))',
            'SDL_CreateWindow(title, width, height, SDL_WINDOW_HIGH_PIXEL_DENSITY)')
write(p, s)

p = 'src/rainfall/audio/audio_pc.cpp'
s = splice(read(p), '#ifdef _WIN32\nextern "C" unsigned int __stdcall timeBeginPeriod', '#include <pthread.h>', '#ifndef _WIN32\n')
for func in ('timeBeginPeriod', 'timeEndPeriod'):
    s = replace(s, f'    {func}(1);', '    // SDL owns timer resolution on UWP.')
write(p, s)
p = 'cmake/backend/audio.cmake'
write(p, replace(read(p), '    if(WIN32)\n        target_link_libraries(rainfall PUBLIC winmm)\n    endif()', ''))

p = 'src/rainfall/config/ini_io.cpp'
s = replace(read(p), 'CreateFileW(', 'CreateFile2(', 2)
s = replace(s, 'nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);', 'OPEN_EXISTING, nullptr);')
s = replace(s, '0, nullptr, CREATE_NEW,\n                            FILE_ATTRIBUTE_NORMAL, nullptr);', '0, CREATE_NEW, nullptr);')
write(p, s)

p = 'src/dolphin/dolphin_pc.cpp'
write(p, replace(read(p), 'return VirtualAlloc(nullptr, size,', 'return VirtualAllocFromApp(nullptr, size,'))

# JKRThread's owner releases its queue and record immediately after cancellation.
# Keep the native handle until the worker has exited. WinRT has no TerminateThread.
# Only the Windows path is compiled here. Rainfall uses a Win32 suspend count, so
# the otherwise unused OS thread "suspend" field carries the cooperative stop flag.
p = 'src/dolphin/os/OSThread.cpp'
s = replace(read(p), '#include "__os.hpp"', '#include <atomic>\n#include "__os.hpp"')
s = replace(s, '#ifdef _WIN32\nstatic DWORD WINAPI ThreadEntry(LPVOID param) {',
            '''#ifdef _WIN32
void rfUwpCancellationPoint(CRITICAL_SECTION* held) {
    if (t_currentThread &&
        std::atomic_ref<s32>(t_currentThread->suspend).load(std::memory_order_acquire) == -1) {
        if (held) LeaveCriticalSection(held);
        ExitThread(0);
    }
}

static DWORD WINAPI ThreadEntry(LPVOID param) {''')
s = replace(s, '    t_currentThread = thread;\n    pcSetDenormalFlush();\n    OSThreadFunc',
               '    t_currentThread = thread;\n    rfUwpCancellationPoint(nullptr);\n    pcSetDenormalFlush();\n    OSThreadFunc')
s = replace(s, '        TerminateThread((HANDLE)thread->pcHandle, 0);',
            '''        HANDLE handle = (HANDLE)thread->pcHandle;
        std::atomic_ref<s32>(thread->suspend).store(-1, std::memory_order_release);
        if (thread == t_currentThread) {
            CloseHandle(handle);
            thread->pcHandle = nullptr;
            ExitThread(0);
        }
        // Also release a worker cancelled before its first OSResumeThread or
        // while suspended. ResumeThread is harmless when its suspend count is 0.
        do {
            ResumeThread(handle);
        } while (WaitForSingleObjectEx(handle, 100, FALSE) == WAIT_TIMEOUT);''')
s = replace(s, 'WaitForSingleObject((HANDLE)thread->pcHandle, INFINITE);',
               'WaitForSingleObjectEx((HANDLE)thread->pcHandle, INFINITE, FALSE);')
s = replace(s, '    Sleep(1);', '    rfUwpCancellationPoint(nullptr);\n    Sleep(1);')
s = replace(s, '    SwitchToThread();', '    rfUwpCancellationPoint(nullptr);\n    SwitchToThread();')
s = replace(s, '    while (wc->gen == gen)\n        SleepConditionVariableCS(&wc->cv, &wc->cs, INFINITE);',
               '''    while (wc->gen == gen) {
        rfUwpCancellationPoint(&wc->cs);
        SleepConditionVariableCS(&wc->cv, &wc->cs, 50);
    }''')
write(p, s)

p = 'src/dolphin/os_pc.cpp'
s = replace(read(p), '#include "os/__os.hpp"', '''#include "os/__os.hpp"
void rfUwpCancellationPoint(CRITICAL_SECTION* held);''')
for spaces in (37, 33):
    before = 'SleepConditionVariableCS((CONDITION_VARIABLE*)queue->cv, (CRITICAL_SECTION*)queue->cs,\n' + ' ' * spaces + 'INFINITE);'
    s = replace(s, before, 'SleepConditionVariableCS((CONDITION_VARIABLE*)queue->cv, (CRITICAL_SECTION*)queue->cs, 50);\n' +
                ' ' * (spaces - 25) + 'rfUwpCancellationPoint((CRITICAL_SECTION*)queue->cs);')
s = replace(s, '    EnterCriticalSection((CRITICAL_SECTION*)queue->cs);',
               '    rfUwpCancellationPoint(nullptr);\n    EnterCriticalSection((CRITICAL_SECTION*)queue->cs);', 3)
s = replace(s, 'void OSSleepTicks(OSTime ticks) {', 'void OSSleepTicks(OSTime ticks) {\n    rfUwpCancellationPoint(nullptr);')
write(p, s)

jkr = Path(sys.argv[1]) / 'libs/JSystem/src/JKernel/JKRThread.cpp'
source = replace(jkr.read_text(encoding='utf-8'),
                 '            OSDetachThread(mThreadRecord);\n            OSCancelThread(mThreadRecord);',
                 '            OSCancelThread(mThreadRecord);  // UWP cancellation also joins and closes the handle')
jkr.write_text(source, encoding='utf-8', newline='\n')
print("Rainfall Xbox backend applied (D3D12 / native DXBC 5.1 / SDL audio)")
