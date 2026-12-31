#!/usr/bin/env python3
"""Enable SDL_GPU Direct3D 12 in a dedicated SDL3-UWP x64 checkout.

Usage: python port/sdl.py path/to/SDL3-UWP
Pinned upstream: XboxEmulationHub/SDL3-UWP a26646c48035f9829a9395a8b5fc8a048f5274b3.
Use a WindowsStore target and Visual C++ with a current Windows 10 or 11 SDK.
"""
from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
import re

CMAKE = "CMakeLists.txt"
GPU = "src/gpu/d3d12/SDL_gpu_d3d12.c"
HLSL = "src/gpu/d3d12/D3D_Blit.hlsl"
STAMP = "Modified for Courage Reborn UWP (SDL_GPU / DXBC / MAILBOX)"
INPUTS = {
    CMAKE: "9e89c6c4722389cc1cc75caf4b6f154efad567de5b0b0e5136c32743a6aa4052",
    GPU: "567885ba50ef208feb03166a4fac0fa41f40386f5f64ec201034ce9366233a5e",
    HLSL: "2e80659d2668aafdb4046480218ac1462c6d6413897b1de43da25cd7ec713034",
}

ENTRIES = ("FullscreenVert", "BlitFrom2D", "BlitFrom2DArray",
           "BlitFrom3D", "BlitFromCube", "BlitFromCubeArray")


def replace(source, old, new):
    if source.count(old) != 1:
        raise ValueError(f"Expected a unique SDL fragment at {old[:70]!r}")
    return source.replace(old, new)


def section(source, start, end, new):
    """Replace a region up to but not including its end marker."""
    if source.count(start) != 1:
        raise ValueError(f"Missing or ambiguous SDL fragment at {start[:70]!r}")
    a = source.index(start)
    b = source.index(end, a + len(start))
    return source[:a] + new + source[b:]


# Generate headers in the build tree so an old DXIL header cannot be selected by
# accident. Compile at configure time so no target can race the shader compiler.
CMAKE_GPU = r'''if(NOT WINDOWS_STORE OR NOT MSVC OR NOT SDL_GPU OR NOT SDL_VIDEO OR NOT SDL_JOYSTICK)
  message(FATAL_ERROR "Patched SDL needs MSVC, WindowsStore, SDL_GPU, SDL_VIDEO and SDL_JOYSTICK")
endif()
if(NOT SDL_VIDEO_DRIVER_WINRT OR NOT SDL_JOYSTICK_WGI)
  message(FATAL_ERROR "SDL WinRT or Windows.Gaming.Input missing")
endif()
find_program(CR_FXC NAMES fxc.exe fxc HINTS
  "$ENV{WindowsSdkVerBinPath}/x64"
  "$ENV{WindowsSdkDir}/bin/$ENV{WindowsSDKVersion}/x64"
  NO_CMAKE_FIND_ROOT_PATH)
if(NOT CR_FXC)
  message(FATAL_ERROR "Windows SDK fxc.exe is required for SDL_GPU Shader Model 5.1")
endif()
set(_cr_dx "${SDL3_SOURCE_DIR}/src/gpu/d3d12")
set(_cr_bin "${CMAKE_CURRENT_BINARY_DIR}/cr-dxbc")
file(MAKE_DIRECTORY "${_cr_bin}")
sdl_include_directories(PRIVATE "${_cr_bin}")
sdl_link_dependency(cr_d3d12 LIBS d3d12 dxgi windowsapp runtimeobject)
foreach(_cr_fn IN ITEMS @ENTRIES@)
  if(_cr_fn STREQUAL "FullscreenVert")
    set(_cr_target vs_5_1)
  else()
    set(_cr_target ps_5_1)
  endif()
  set(_cr_src "${_cr_dx}/uwp_${_cr_fn}.hlsl")
  set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${_cr_src}")
  execute_process(COMMAND "${CR_FXC}" /nologo /O3 /T "${_cr_target}"
    /E "${_cr_fn}" /Vn "g_${_cr_fn}" /Fh "${_cr_bin}/uwp_${_cr_fn}.h"
    "${_cr_src}" RESULT_VARIABLE _cr_rc)
  if(NOT _cr_rc STREQUAL "0")
    message(FATAL_ERROR "fxc failed for SDL_GPU ${_cr_fn} (${_cr_rc})")
  endif()
endforeach()
message(STATUS "Courage UWP: SDL_GPU D3D12 CoreWindow, DXBC, WGI")
if(SDL_GPU)
  if(HAVE_DXGI1_6_H OR WINDOWS_STORE)
'''


def cmake_source(s):
    s = replace(s, "if(SDL_GPU AND NOT WINDOWS_STORE)\n  if(HAVE_DXGI1_6_H)\n",
                "# " + STAMP + "\n" + CMAKE_GPU.replace("@ENTRIES@", " ".join(ENTRIES)))
    # Some cross-compilation configurations cannot run the Windows.Gaming.Input
    # compile probe. This SDK is a required build dependency for this target.
    s = replace(s, "    if(HAVE_WINDOWS_GAMING_INPUT_H)\n",
                "    if(HAVE_WINDOWS_GAMING_INPUT_H OR WINDOWS_STORE)\n"
                "      set(HAVE_WINDOWS_GAMING_INPUT_H 1)\n")
    return s


def blit_sources(s):
    # fxc reports resource register overlap for several unrelated entry points
    # sharing t0. Give each pass its own texture declaration. SDL already builds
    # the root signature from shader metadata, so no embedded signature is needed.
    preamble, *bodies = s[s.index("struct VertexToPixel"):].split("[RootSignature(BlitRS)]")
    if len(bodies) != len(ENTRIES):
        raise ValueError("Unexpected number of SDL blit shaders")
    for name, body in zip(ENTRIES, bodies):
        if name + "(" not in body:
            raise ValueError(f"Unexpected SDL blit entry {name}")
        lines = []
        for line in preamble.splitlines():
            if line.startswith("Texture") and line.split()[1] + "." not in body:
                continue
            lines.append(line.replace("sampler SourceSampler", "SamplerState SourceSampler"))
        if sum(x.startswith("Texture") for x in lines) != int(name != "FullscreenVert"):
            raise ValueError(f"Invalid resource declarations in {name}")
        yield "src/gpu/d3d12/uwp_" + name + ".hlsl", (
            "// " + STAMP + "\n// Derived from SDL D3D_Blit.hlsl. See SDL LICENSE.txt.\n"
            + "\n".join(lines) + "\n" + body.strip() + "\n")


# UWP uses the system D3D12 and DXGI import libraries. SDL_LoadObject on WinRT
# resolves packaged libraries, which cannot be used to acquire the core drivers.
# Keep D3D12 feature checks and return real failures before SDL starts rendering.
DEVICE = r'''static bool D3D12_PrepareDriver(SDL_VideoDevice *_this, SDL_PropertiesID props)
{
    (void)_this;
    if (!SDL_GetBooleanProperty(props, SDL_PROP_GPU_DEVICE_CREATE_SHADERS_DXBC_BOOLEAN, false)) {
        return SDL_SetError("The UWP D3D12 renderer needs DXBC shaders.");
    }
    return SUCCEEDED(D3D12CreateDevice(NULL, D3D_FEATURE_LEVEL_CHOICE,
                                      D3D_GUID(D3D_IID_ID3D12Device), NULL));
}

static SDL_GPUDevice *D3D12_CreateDevice(bool debugMode, bool preferLowPower, SDL_PropertiesID props)
{
    SDL_GPUDevice *result;
    D3D12Renderer *renderer = (D3D12Renderer *) SDL_calloc(1, sizeof(*renderer));
    IDXGIFactory5 *factory5 = NULL;
    HRESULT res;
    DXGI_ADAPTER_DESC1 adapterDesc;
    D3D12_FEATURE_DATA_ARCHITECTURE architecture;
    D3D12_COMMAND_QUEUE_DESC queueDesc;
    D3D12_FEATURE_DATA_D3D12_OPTIONS features;
    (void)preferLowPower;
    if (!renderer) {
        return NULL;
    }
    renderer->debug_mode = debugMode;
    renderer->supportsTearing = FALSE;
    renderer->pD3D12SerializeRootSignature = D3D12SerializeRootSignature;
    res = CreateDXGIFactory2(0, D3D_GUID(D3D_IID_IDXGIFactory4), (void **)&renderer->factory);
    if (FAILED(res)) {
        D3D12_INTERNAL_SetError(renderer, "CreateDXGIFactory2", res);
        D3D12_INTERNAL_DestroyRenderer(renderer);
        return NULL;
    }
    if (SUCCEEDED(IDXGIFactory4_QueryInterface(renderer->factory, D3D_GUID(D3D_IID_IDXGIFactory5), (void **)&factory5))) {
        if (FAILED(IDXGIFactory5_CheckFeatureSupport(factory5, DXGI_FEATURE_PRESENT_ALLOW_TEARING,
                                                     &renderer->supportsTearing, sizeof(renderer->supportsTearing)))) {
            renderer->supportsTearing = FALSE;
        }
        IDXGIFactory5_Release(factory5);
    }
    res = IDXGIFactory4_EnumAdapters1(renderer->factory, 0, &renderer->adapter);
    if (FAILED(res)) {
        D3D12_INTERNAL_SetError(renderer, "EnumAdapters1", res);
        D3D12_INTERNAL_DestroyRenderer(renderer);
        return NULL;
    }
    res = D3D12CreateDevice((IUnknown *)renderer->adapter, D3D_FEATURE_LEVEL_CHOICE,
                            D3D_GUID(D3D_IID_ID3D12Device), (void **)&renderer->device);
    if (FAILED(res)) {
        D3D12_INTERNAL_SetError(renderer, "D3D12CreateDevice", res);
        D3D12_INTERNAL_DestroyRenderer(renderer);
        return NULL;
    }
    SDL_zero(features);
    res = ID3D12Device_CheckFeatureSupport(renderer->device, D3D12_FEATURE_D3D12_OPTIONS,
                                          &features, sizeof(features));
    if (FAILED(res) || (features.ResourceBindingTier < D3D12_RESOURCE_BINDING_TIER_2 &&
        !SDL_GetBooleanProperty(props, SDL_PROP_GPU_DEVICE_CREATE_D3D12_ALLOW_FEWER_RESOURCE_SLOTS_BOOLEAN, false))) {
        SDL_SetError("D3D12 resource binding tier 2 unavailable.");
        D3D12_INTERNAL_DestroyRenderer(renderer);
        return NULL;
    }
    renderer->props = SDL_CreateProperties();
    if (SUCCEEDED(IDXGIAdapter1_GetDesc1(renderer->adapter, &adapterDesc))) {
        char *name = SDL_iconv_wchar_utf8(adapterDesc.Description);
        if (name) {
            SDL_SetStringProperty(renderer->props, SDL_PROP_GPU_DEVICE_NAME_STRING, name);
            SDL_LogInfo(SDL_LOG_CATEGORY_GPU, "UWP D3D12 adapter: %s", name);
            SDL_free(name);
        }
    }

'''


SWAPCHAIN = r'''    IUnknown *coreWindow = (IUnknown *)SDL_GetPointerProperty(
        SDL_GetWindowProperties(windowData->window),
        SDL_PROP_WINDOW_WINRT_WINDOW_POINTER, NULL);
    IDXGISwapChain1 *swapchain;
    IDXGISwapChain3 *swapchain3;
    DXGI_SWAP_CHAIN_DESC1 swapchainDesc;
    HRESULT res;
    int width = 0, height = 0;
    if (!coreWindow) {
        return SDL_SetError("Missing WinRT CoreWindow for SDL_GPU");
    }
    if (!SDL_GetWindowSizeInPixels(windowData->window, &width, &height) ||
        width < 1 || height < 1) {
        return SDL_SetError("CoreWindow does not have a drawable surface");
    }

    windowData->swapchainTextureCount = SDL_clamp(renderer->allowedFramesInFlight, 2, 3);
    SDL_zero(swapchainDesc);
    swapchainDesc.Width = (UINT)width;
    swapchainDesc.Height = (UINT)height;
    swapchainDesc.Format = SwapchainCompositionToTextureFormat[swapchainComposition];
    swapchainDesc.SampleDesc.Count = 1;
    swapchainDesc.BufferUsage = DXGI_USAGE_RENDER_TARGET_OUTPUT | DXGI_USAGE_SHADER_INPUT;
    swapchainDesc.BufferCount = windowData->swapchainTextureCount;
    swapchainDesc.Scaling = DXGI_SCALING_STRETCH;
    swapchainDesc.SwapEffect = DXGI_SWAP_EFFECT_FLIP_SEQUENTIAL;
    swapchainDesc.AlphaMode = DXGI_ALPHA_MODE_IGNORE;
    swapchainDesc.Flags = renderer->supportsTearing ? DXGI_SWAP_CHAIN_FLAG_ALLOW_TEARING : 0;
    res = IDXGIFactory2_CreateSwapChainForCoreWindow(
        (IDXGIFactory2 *)renderer->factory, (IUnknown *)renderer->commandQueue,
        coreWindow, &swapchainDesc, NULL, &swapchain);
    if (FAILED(res) && renderer->supportsTearing) {
        // A specific CoreWindow may decline the optional factory capability.
        renderer->supportsTearing = FALSE;
        swapchainDesc.Flags = 0;
        res = IDXGIFactory2_CreateSwapChainForCoreWindow(
            (IDXGIFactory2 *)renderer->factory, (IUnknown *)renderer->commandQueue,
            coreWindow, &swapchainDesc, NULL, &swapchain);
    }
    CHECK_D3D12_ERROR_AND_RETURN("CreateSwapChainForCoreWindow", false);

'''


def gpu_source(s):
    s = replace(s, "#ifdef SDL_GPU_D3D12\n", "#ifdef SDL_GPU_D3D12\n// " + STAMP +
                '\n#ifndef SDL_PLATFORM_WINRT\n#error This SDL_GPU patch requires WinRT\n#endif\n')
    s = section(s, '#if defined(SDL_PLATFORM_XBOXSERIES)\n#include "D3D12_Blit_Series.h"',
                '#undef g_FullscreenVert',
                "".join(f'#include "uwp_{name}.h"\n' for name in ENTRIES))
    s = replace(s, "shaderCreateInfo.format = SDL_GPU_SHADERFORMAT_DXIL;",
                "shaderCreateInfo.format = SDL_GPU_SHADERFORMAT_DXBC;")
    s = section(s, "static bool D3D12_PrepareDriver(", "    // Check UMA", DEVICE)
    s = section(s, "    SDL_GPUShaderFormat shaderFormats = SDL_GPU_SHADERFORMAT_DXBC;",
                "    ASSIGN_DRIVER(D3D12)",
                "    SDL_GPUShaderFormat shaderFormats = SDL_GPU_SHADERFORMAT_DXBC;\n")
    s = section(s, "    HWND dxgiHandle;", "    res = IDXGISwapChain1_QueryInterface(", SWAPCHAIN)
    s = section(s, "    /*\n     * The swapchain's parent", "    // Initialize the swapchain data",
                "    res = IDXGISwapChain3_GetDesc1(swapchain3, &swapchainDesc);\n"
                "    if (FAILED(res)) {\n        IDXGISwapChain3_Release(swapchain3);\n"
                '        CHECK_D3D12_ERROR_AND_RETURN("GetDesc1", false);\n    }\n\n')
    s = section(s, "    switch (presentMode) {", "\n}\n",
                """    return presentMode == SDL_GPU_PRESENTMODE_VSYNC || presentMode == SDL_GPU_PRESENTMODE_MAILBOX ||
           (presentMode == SDL_GPU_PRESENTMODE_IMMEDIATE && ((D3D12Renderer *)driverData)->supportsTearing);""")
    # Both modes use the same CoreWindow buffers and flags. Only the interval
    # passed to Present differs. Serialize changes with command submission.
    s = replace(s, """    if (
        swapchainComposition != windowData->swapchainComposition ||
        presentMode != windowData->present_mode) {""", """    if (swapchainComposition == windowData->swapchainComposition) {
        SDL_LockMutex(renderer->submitLock);
        windowData->present_mode = presentMode;
        SDL_UnlockMutex(renderer->submitLock);
    } else {""")
    s = replace(s, """            syncInterval,
            presentFlags);
        if (FAILED(res)) {""", """            syncInterval,
            presentFlags);
        if (presentFlags && (res == DXGI_ERROR_INVALID_CALL || res == DXGI_ERROR_UNSUPPORTED)) {
            windowData->present_mode = SDL_GPU_PRESENTMODE_MAILBOX;
            res = IDXGISwapChain_Present(windowData->swapchain, 0, 0);
        }
        if (syncInterval == 0 && (res == DXGI_ERROR_INVALID_CALL || res == DXGI_ERROR_UNSUPPORTED)) {
            SDL_LogWarn(SDL_LOG_CATEGORY_GPU, "CoreWindow rejected interval zero (0x%08x), retrying with VSync", (unsigned)res);
            windowData->present_mode = SDL_GPU_PRESENTMODE_VSYNC;
            res = IDXGISwapChain_Present(windowData->swapchain, 1, 0);
        }
        if (FAILED(res)) {""")
    s = replace(s, "        data->needsSwapchainRecreate = true;",
                "        if (data) { data->needsSwapchainRecreate = true; }")
    # A suspended window can briefly have no pixel extent. Keep the previous
    # buffers alive and ask SDL to try again after the next event pump.
    s = replace(s, "    if (windowData->needsSwapchainRecreate) {\n",
                """    if (windowData->needsSwapchainRecreate) {
        int pixelW = 0, pixelH = 0;
        if (!SDL_GetWindowSizeInPixels(window, &pixelW, &pixelH) || pixelW < 1 || pixelH < 1) {
            return true;
        }
""")
    s = replace(s, "    IDXGISwapChain3_GetDesc1(windowData->swapchain, &swapchainDesc);",
                "    res = IDXGISwapChain3_GetDesc1(windowData->swapchain, &swapchainDesc);")

    # WinRT omits desktop event, wait, and window APIs.
    s = replace(s, "        fence->event = CreateEvent(NULL, FALSE, FALSE, NULL);",
                """        fence->event = CreateEventExW(NULL, NULL, 0, EVENT_MODIFY_STATE | SYNCHRONIZE);
        if (!fence->event) {
            D3D12_INTERNAL_DestroyFence(fence);
            SDL_UnlockMutex(renderer->fenceLock);
            SDL_SetError("Failed to allocate a D3D12 fence event");
            return NULL;
        }""")
    s = replace(s, "WaitForSingleObject(fence->event, INFINITE)",
                "WaitForSingleObjectEx(fence->event, INFINITE, FALSE)")
    s = section(s, "    DWORD waitResult = WaitForMultipleObjects(", "\n    if (waitResult == WAIT_FAILED)",
                "    DWORD waitResult = WaitForMultipleObjectsEx(numFences, events, waitAll, INFINITE, FALSE);\n")
    s = section(s, "    #define MAX_ERROR_LEN 1024", "// Release / Cleanup",
                """    if (res == DXGI_ERROR_DEVICE_REMOVED && renderer->device) {
        res = ID3D12Device_GetDeviceRemovedReason(renderer->device);
    }
    SDL_LogError(SDL_LOG_CATEGORY_GPU, "%s " HRESULT_FMT, msg, (unsigned long)res);
    SDL_SetError("%s " HRESULT_FMT, msg, (unsigned long)res);
}

""")
    # Do not reference desktop-only DXGI debug, PIX or Agility SDK objects.
    s = section(s, "// Defines\n#if defined(_WIN32)", "#define WINDOW_PROPERTY_DATA", "")
    s = section(s, "// Function Pointer Signatures", "// IIDs", "")
    s = section(s, "    IDXGIDebug *dxgiDebug;", "    ID3D12Device *device;",
                "    IDXGIFactory4 *factory;\n    IDXGIAdapter1 *adapter;\n#endif\n"
                "    BOOL supportsTearing;\n")
    s = section(s, "    if (renderer->debugInfoQueue) {", "    if (renderer->device) {", "")
    s = section(s, "    if (renderer->dxgiDebug) {", "    renderer->pD3D12SerializeRootSignature = NULL;", "#endif\n")
    s = replace(s, "static void D3D12_INTERNAL_DrainInfoQueueMessages(D3D12Renderer *renderer);\n", "")
    s = s.replace("    D3D12_INTERNAL_DrainInfoQueueMessages(renderer);\n", "")
    # The stock backend accesses renderer after destroying it in some error
    # paths. Preserve the HRESULT before releasing a partially created device.
    s = re.sub(r'(?m)^([ ]*)D3D12_INTERNAL_DestroyRenderer\(renderer\);\n\1'
               r'CHECK_D3D12_ERROR_AND_RETURN\(("[^"]+"), NULL\);',
               r'\1D3D12_INTERNAL_SetError(renderer, \2, res);\n'
               r'\1D3D12_INTERNAL_DestroyRenderer(renderer);\n\1return NULL;', s)
    for disallowed in ("SDL_LoadObject(", "SDL_LoadFunction(", "IsWindow(", "ForHwnd(",
                       "MakeWindowAssociation(", "WaitForMultipleObjects(", "CreateEvent(",
                       "WaitForSingleObject(", "FormatMessageA(", "D3D12_Blit.h\""):
        if disallowed in s:
            raise ValueError("Unexpected desktop API or DXIL asset in SDL_GPU: " + disallowed)
    return s


def main(base):
    files = {name: (base / name).read_text(encoding="utf-8-sig") for name in INPUTS}
    if all(STAMP in files[name] for name in (GPU, CMAKE)):
        for name, data in blit_sources(files[HLSL]):
            if (base / name).read_text(encoding="utf-8") != data:
                raise ValueError(f"Modified generated shader: {name}")
        print("SDL3-UWP already patched")
        return
    for name, expected in INPUTS.items():
        if hashlib.sha256(files[name].encode()).hexdigest() != expected:
            raise ValueError(f"{name} differs from pinned SDL3-UWP. Use a fresh checkout at a26646c4.")
    output = {CMAKE: cmake_source(files[CMAKE]), GPU: gpu_source(files[GPU]),
              **dict(blit_sources(files[HLSL]))}
    for name, data in output.items():
        if name not in INPUTS and (base / name).exists() and (base / name).read_text(encoding="utf-8") != data:
            raise ValueError(f"Will not overwrite another shader: {name}")
    for name, data in output.items():
        (base / name).write_bytes(data.encode())
    print("SDL3-UWP patched for CoreWindow D3D12, DXBC and Windows.Gaming.Input")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sdl_repo_dir", type=Path)
    main(parser.parse_args().sdl_repo_dir)

