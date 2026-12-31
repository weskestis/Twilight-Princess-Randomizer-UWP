"""Build Courage's pinned native React renderer on Xbox with its existing SDL device."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile

PIN = "8fcfaa480c0f996fe664a44ee238ddcd1d36702a"
SHA256 = "5bd75f28a55ff676490bce4b5e81f59bd75845086dfb3b0256bc5a0de70d6fce"


def get_source(parent, repo, commit, sha256):
    # No executable bootstrap, desktop runtime DLLs, or git credentials.
    with tempfile.TemporaryDirectory(dir=parent) as work:
        archive = Path(work) / "src.tar.gz"
        subprocess.run(["curl", "-fsSL", "--retry", "3", "--connect-timeout", "20",
                        "-o", str(archive), f"https://codeload.github.com/{repo}/tar.gz/{commit}"],
                       check=True)
        if hashlib.sha256(archive.read_bytes()).hexdigest() != sha256:
            raise RuntimeError(f"Unexpected archive digest for {repo}@{commit}")
        with tarfile.open(archive, "r:gz") as tar:
            tar.extractall(work, filter="data")
        src, = [p for p in Path(work).iterdir() if p.is_dir()]
        out = parent / repo.split("/")[-1].lower()
        src.rename(out)
        return out


def edit(path, start, replacement, end=None):
    text = path.read_text(encoding="utf-8")
    a = text.index(start)
    b = text.index(end, a + len(start)) if end else a + len(start)
    path.write_text(text[:a] + replacement + text[b:], encoding="utf-8")


def install(pc):
    module = pc / "cmake/deps/creact.cmake"
    if f"GIT_TAG {PIN}" not in module.read_text(encoding="utf-8"):
        raise RuntimeError("Expected a clean checkout of Courage with the tested Creact pin")
    src = get_source(pc / "external", "getcreact/Creact", PIN, SHA256)
    pin = json.loads((src / "cmake/dependencies.json").read_text())["quickjs_ng"]
    qjs = get_source(src, pin["repo"], pin["commit"], pin["sha256"])
    runtime = src / "runtime"

    # Keep the upstream JS interpreter, time zone support and thread sync. The
    # desktop command line and quickjs-libc helper functions have no interpreter users.
    edit(qjs / "CMakeLists.txt", "_WIN32_WINNT=0x0601", "_WIN32_WINNT=0x0A00")
    edit(qjs / "cutils.h", "static inline int js_exepath(char *buffer, size_t *size_ptr) {",
         "", "#elif defined(__APPLE__)")
    edit(qjs / "cutils.h", "static inline int js_thread_create(js_thread_t *thrd, "
         "void (*start)(void *), void *arg,\n                     int flags)\n{",
         "", "#else /* !defined(_WIN32) */")
    edit(qjs / "cutils.h", "InitializeCriticalSection(mutex);",
         "if (!InitializeCriticalSectionEx(mutex, 0, 0)) abort();")
    # Our override came from Creact's own hash-checked pin, so its patches apply.
    edit(runtime / "third_party/CMakeLists.txt",
         "if (NOT _qjs_imported AND NOT FETCHCONTENT_SOURCE_DIR_QUICKJS_NG)",
         "if (NOT _qjs_imported)")
    edit(runtime / "cmake/engine.cmake", "creact_engine PUBLIC bcrypt", "creact_engine PUBLIC WindowsApp")
    edit(runtime / "src/engine/native_stack.cpp", "MEMORY_BASIC_INFORMATION region{};",
         """ULONG_PTR low = 0, high = 0;
            GetCurrentThreadStackLimits(&low, &high);
            return {low, high};
""", "        }\n#elif defined(__APPLE__)")
    # UWP has no process environment. Use the release defaults for the
    # command ring and timing diagnostics.
    edit(runtime / "src/engine/bindings/command_ring_bindings.cpp",
         "bool ringDisabledByEnvironment() {", "bool ringDisabledByEnvironment() { return false; }\n\n",
         "        bool ringDisabledAtBuildTime()")
    edit(runtime / "src/diagnostics/boot_timing.cpp", "bool computeEnabled() {",
         "bool computeEnabled() { return false; }\n\n", "        void ensureOrigin()")

    # Packaged fonts are read via Creact's normal fallback. Desktop file mapping
    # and scanning C:/Windows/Fonts are unavailable in the Xbox AppContainer.
    fonts = runtime / "src/render/backend/text"
    edit(fonts / "font_data.cpp", "#if defined(_WIN32)", "", "namespace creact {")
    edit(fonts / "font_data.cpp", "#if defined(CREACT_FONT_DATA_WIN32)", "",
         "        std::optional<std::span<const uint8_t>> mapReadOnly(const std::string &)")
    edit(fonts / "font_data.cpp", "#endif\n", "")
    edit(fonts / "system_fonts.cpp", "#include <cstdlib>", "#include <SDL3/SDL_filesystem.h>")
    edit(fonts / "system_fonts.cpp", "std::string envPath(", """std::vector<std::string> knownFontRoots() {
            const char *base = SDL_GetBasePath();
            return {std::string(base ? base : "") + "ui/default/fonts"};
""", "        }\n    }\n\n    std::vector<std::string> wellKnownFontFiles")
    edit(fonts / "system_fonts.cpp", "std::vector<std::string> systemFontDirectories() {",
         """std::vector<std::string> systemFontDirectories() {
        return knownFontRoots();
    }

    """, "std::span<const char *const> systemFallbackFontPaths()")
    edit(fonts / "system_fonts.cpp", 'kRoot + "/segoeui.ttf", kRoot + "/arial.ttf", kRoot + "/tahoma.ttf"',
         'kRoot + "/Default-Regular.ttf", kRoot + "/Inter-Medium.ttf", kRoot + "/Inter-Bold.ttf"')
    # SDL can report DXIL and DXBC for the same adapter. Only request the blobs
    # actually shipped. The Windows SDK's host fxc compiles both stages at build time.
    edit(runtime / "src/render/backend/sdlgpu/shader_loader.cpp",
         "constexpr BlobFormat kBlobFormats[] = {", """constexpr BlobFormat kBlobFormats[] = {
            {SDL_GPU_SHADERFORMAT_DXBC, "dxbc", "main"},
""", "        };")
    edit(runtime / "cmake/shaders.cmake", "_creact_find_shadercross(_shadercross)", 'set(_shadercross "")')
    edit(module, 'set(CREACT_DIR "" CACHE PATH', '''if(NOT TARGET SDL3::SDL3)
    message(FATAL_ERROR "Creact needs the same UWP SDL3 package as Rainfall")
endif()
set(creact_SOURCE_DIR "${CMAKE_CURRENT_SOURCE_DIR}/external/creact")
set(FETCHCONTENT_SOURCE_DIR_QUICKJS_NG "${creact_SOURCE_DIR}/quickjs" CACHE PATH "" FORCE)
set(QJS_BUILD_LIBC OFF CACHE BOOL "" FORCE)
set(QJS_ENABLE_INSTALL OFF CACHE BOOL "" FORCE)
set(CREACT_BACKEND_OPENGL OFF CACHE BOOL "" FORCE)
set(CREACT_BACKEND_SDL3GPU ON CACHE BOOL "" FORCE)
set(CREACT_SHADER_FORMATS DXBC CACHE STRING "" FORCE)
set(CREACT_BUILD_TESTS OFF CACHE BOOL "" FORCE)
set(CREACT_BUILD_SHARED OFF CACHE BOOL "" FORCE)
set(CREACT_SVG ON CACHE BOOL "" FORCE)
add_subdirectory("${creact_SOURCE_DIR}" "${CMAKE_CURRENT_BINARY_DIR}/creact" EXCLUDE_FROM_ALL)
if(NOT TARGET creact_shaders)
    message(FATAL_ERROR "Creact needs Windows SDK fxc.exe to build the Xbox overlay shaders")
endif()
set(_creact_shader_owner creact)
''', 'set(CREACT_SHADER_TARGET ')
    print("Creact for Xbox prepared at", src)


if __name__ == "__main__":
    install(Path(sys.argv[1]).resolve() / "pc")
