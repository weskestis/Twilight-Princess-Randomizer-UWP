"""Wire the controller tracker into CR 1.0.0 and Rainfall's SDL GPU backend."""
from pathlib import Path

def edit(file, anchor, replacement):
    p=Path("cr/pc")/file
    contents=p.read_text(encoding="utf8")
    if contents.count(anchor)!=1:
        raise RuntimeError(f"Unknown tracker patch point in {file}: {anchor!r}")
    p.write_text(contents.replace(anchor,replacement),encoding="utf8")

main="src/main_pc.cpp"
decl='#include "cr/core/frames/vdt.hpp"'
edit(main,decl,decl+'\nextern "C" bool cr_tracker_frame(bool);')
anchor="            const bool running = gameRunning();"
edit(main,anchor,'''            // Continue servicing CoreWindow / SDL and the render thread. Do
            // not simulate, forward held menu buttons, or accumulate ticks.
            // Keep the partial timestep from before the pause. lastNs has
            // already advanced so resume does not inject an extra game tick.
            if (gameInitialized && cr_tracker_frame(gameRunning() && !pauseMenuOpen())) {
                cr::vdt::setPaused(true);
                holdGameClock(true);
                rainfall::renderer::beginFrame();
                rainfall::renderer::endFrame();
                rPacer.endFrame(frameStart);
                continue;
            }

'''+anchor)
gpu="external/rainfall/src/rainfall/render/sdl/renderer_sdl.cpp"
decl='#include <SDL3/SDL_gpu.h>'
edit(gpu,decl,decl+'''
extern "C" void cr_tracker_blit(SDL_GPUDevice*, SDL_GPUCommandBuffer*, SDL_GPUTexture*, int, int);
extern "C" void cr_tracker_release(SDL_GPUDevice*);''')
anchor='''    int dlSlot = -1;'''
edit(gpu,anchor,'''    cr_tracker_blit(s_gpuDevice, s_cmdBuf, s_swapchainTexture, s_windowWidth, s_windowHeight);
'''+anchor)
anchor='    rainfall::sdlgpu::shutdownDepthToIA8Shaders();'
edit(gpu,anchor,'    cr_tracker_release(s_gpuDevice);\n'+anchor)

# The low-level renderer only requires the same SDL headers as Rainfall.
# Avoid leaking global.h or any of the game macros into that translation unit.
with Path("cr/pc/CMakeLists.txt").open("a",encoding="utf8") as f:
    f.write("""
target_sources(courage PRIVATE "D:/cx/full/tracker/ready.cpp")
add_library(cr_tracker_overlay STATIC "D:/cx/full/tracker/overlay.cpp")
target_compile_features(cr_tracker_overlay PRIVATE cxx_std_20)
target_compile_options(cr_tracker_overlay PRIVATE /EHsc /utf-8)
target_compile_definitions(cr_tracker_overlay PRIVATE NOMINMAX)
target_link_libraries(cr_tracker_overlay PRIVATE SDL3::SDL3)
target_link_libraries(courage PRIVATE cr_tracker_overlay)
""")
