"""Build inputs for a separately-linked, packaged Xbox Dusklight Archipelago module.

The upstream mod and the stock randomizer each have their own generator and SDK
context. Only game exports actually required by the compiled mod enter the host
DEF. LocalState is used by the original AP save-mode code, never for DLL loading.
"""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import struct
import subprocess
from urllib.request import urlopen

PORT_ID = 'com.noahsmaximum.dusklight_archipelago'
HOST_NAME = 'TwilightPrincessRandomizer.exe'
AP_SHA = '52facc0c0a354063dd3b4ec5d5d763ea8e65ea92'
HOST_SHA = '40457c6adb381928e4b5fef6ed459ed291edd5e2'
STUB_SHA = '3fb5195f8f286944a211da96b7716368b994950f1292850d8419274452036405'
STUB_URL = 'https://github.com/encounter/dusklight/releases/download/sdk/windows-amd64.lib'


def import_symbols(data, expected_module='dusklight.exe'):
    if not data.startswith(b'!<arch>\n'):
        raise ValueError('Expected a COFF import library')
    start = 8
    result = {}
    while start < len(data):
        header = data[start:start + 60]
        if header[58:60] != b'`\n':
            raise ValueError('Invalid COFF archive member header')
        size = int(header[48:58])
        body = data[start + 60:start + 60 + size]
        if body.startswith(b'\x00\x00\xff\xff'):
            _, _, _, machine, _, count, _, kind = struct.unpack_from('<HHHHIIHH', body)
            if machine != 0x8664:
                raise ValueError('Expected x64 imports')
            name, dll, _ = body[20:20 + count].split(b'\0', 2)
            if dll.lower() != expected_module.lower().encode('ascii'):
                raise ValueError(f'Unexpected host {dll!r}')
            result[name.decode('ascii')] = kind & 3
        start += 60 + size + size % 2
    if len(result) < 1000:
        raise ValueError('Incomplete Dusklight game import table')
    return result


def def_file(path, exports, module):
    lines = [f'LIBRARY {module}', 'EXPORTS']
    for name, kind in sorted(exports.items()):
        if any(char.isspace() or char == '"' for char in name):
            raise ValueError('Invalid export name')
        lines.append('  ' + name + (' DATA' if kind else ''))
    path.write_text('\n'.join(lines) + '\n', encoding='ascii')


def sdk(work):
    work.mkdir(parents=True, exist_ok=True)
    stub = work / 'upstream.lib'
    if not stub.exists():
        with urlopen(STUB_URL, timeout=60) as response, stub.open('wb') as dest:
            shutil.copyfileobj(response, dest)
    content = stub.read_bytes()
    if hashlib.sha256(content).hexdigest() != STUB_SHA:
        raise RuntimeError('Unrecognized Dusklight SDK stub')
    exports = import_symbols(content)
    def_file(work / 'host-stub.def', exports, HOST_NAME)
    lld = shutil.which('lld-link.exe') or r'C:\Program Files\LLVM\bin\lld-link.exe'
    subprocess.run([lld, '/lib', '/nologo', '/machine:x64', '/def:' + str(work / 'host-stub.def'),
                    '/out:' + str(work / 'host-stub.lib')], check=True)
    rebuilt = import_symbols((work / 'host-stub.lib').read_bytes(), HOST_NAME)
    if rebuilt != exports:
        raise RuntimeError('The host import library changed the Dusklight SDK symbol contract')
    # Exercise LINK's module-definition parser with real C and C++ members from
    # a static archive before compiling either of the large game targets.
    probe = work / 'link-probe'
    probe.mkdir(exist_ok=True)
    (probe / 'game.cpp').write_text('extern "C" int ProbeC() { return 1; }\nint ProbeCpp() { return 2; }\n', encoding='ascii')
    (probe / 'entry.cpp').write_text('extern "C" void probe_entry() {}\n', encoding='ascii')
    for source in ('game.cpp','entry.cpp'):
        subprocess.run(['cl.exe','/nologo','/c','/GS-',source], cwd=probe, check=True)
    subprocess.run(['lib.exe','/nologo','/out:game.lib','game.obj'], cwd=probe, check=True)
    (probe / 'probe.def').write_text('NAME probe.exe\nEXPORTS\n  ProbeC\n  ?ProbeCpp@@YAHXZ\n', encoding='ascii')
    subprocess.run(['link.exe','/nologo','/machine:x64','/nodefaultlib','/subsystem:console',
                    '/entry:probe_entry','/out:probe.exe','/def:probe.def','entry.obj','game.lib'], cwd=probe, check=True)


def edit_once(path, before, after):
    text = path.read_text(encoding='utf-8-sig')
    if text.count(before) != 1:
        raise RuntimeError(f'Expected one .755 or AP source anchor in {path}: {before[:60]}')
    path.write_text(text.replace(before, after), encoding='utf-8', newline='\n')


def host(root, module, mod_source, work):
    import pefile
    pe = pefile.PE(str(module))
    if pe.FILE_HEADER.Machine != 0x8664 or not pe.OPTIONAL_HEADER.DllCharacteristics & 0x1000:
        raise RuntimeError('Expected an AppContainer x64 DLL')
    all_syms = import_symbols((work / 'upstream.lib').read_bytes())
    host_imports = {}
    imports = [desc.dll.decode('ascii').lower() for desc in pe.DIRECTORY_ENTRY_IMPORT]
    for dll in imports:
        if dll.startswith(('msvcp140', 'vcruntime140')) and '_app' not in dll:
            raise RuntimeError(f'Desktop CRT import {dll}')
    for desc in pe.DIRECTORY_ENTRY_IMPORT:
        if desc.dll.decode('ascii').lower() == HOST_NAME.lower():
            for entry in desc.imports:
                name = entry.name.decode('ascii')
                host_imports[name] = all_syms[name]
    if not host_imports:
        raise RuntimeError('AP module has no native game imports')
    export_names = {entry.name for entry in pe.DIRECTORY_ENTRY_EXPORT.symbols}
    if not {b'mod_meta', b'mod_ctx', b'mod_initialize', b'mod_update', b'mod_shutdown'} <= export_names:
        raise RuntimeError('AP module is missing Dusklight service exports')
    path = root / 'platforms/uwp/archipelago-host.def'
    def_file(path, host_imports, HOST_NAME)
    # NAME is the Microsoft module-definition directive for an executable.
    path.write_text(path.read_text().replace('LIBRARY ', 'NAME ', 1), encoding='ascii')
    # The fallback is the same mechanism used for __declspec(dllexport). It
    # bypasses module-definition parsing and forces archive members into LINK.
    directives = []
    for name, kind in sorted(host_imports.items()):
        directives.append('#pragma comment(linker, "/include:' + name + '")')
        directives.append('#pragma comment(linker, "/export:' + name + (',DATA' if kind else '') + '")')
    (path.parent / 'archipelago-exports.cpp').write_text('\n'.join(directives) + '\n', encoding='ascii')
    (work / 'linkrepro').mkdir(exist_ok=True)
    cmake = root / 'platforms/uwp/CMakeLists.txt'
    with cmake.open('a', encoding='utf-8') as out:
        out.write('\nif(TP_AP_DIRECT_EXPORTS)\n  target_sources(${PROJECT_NAME} PRIVATE "${CMAKE_CURRENT_LIST_DIR}/archipelago-exports.cpp")\nelse()\n  target_link_options(${PROJECT_NAME} PRIVATE "/DEF:${CMAKE_CURRENT_LIST_DIR}/archipelago-host.def")\nendif()\n')
        out.write('target_link_options(${PROJECT_NAME} PRIVATE "/LINKREPRO:' + (work / 'linkrepro').as_posix() + '")\n')
    version = (mod_source / 'mod.json').read_text(encoding='utf-8')
    import json
    meta = json.loads(version)
    if meta['id'] != PORT_ID or meta['version'] != '1.9.0':
        raise RuntimeError('Unexpected native AP mod identity')
    gate = root / 'src/dusk/mods/uwp_ports.hpp'
    anchor = 'inline constexpr AdditionalPortVersion AdditionalPorts[] = {'
    edit_once(gate, anchor, anchor + '\n    {"' + PORT_ID + '", "1.9.0"},')
    source = root / 'src/dusk/mods/loader/natives.cpp'
    edit_once(source, '#include "natives.hpp"', '''#include "natives.hpp"
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#ifdef min
#undef min
#endif
#ifdef max
#undef max
#endif''')
    end = '    } else {\n        return false;\n    }\n    if (!parse_meta(*native, mod))'
    code = '''    } else if (mod.metadata.id == "com.noahsmaximum.dusklight_archipelago") {
        // A fixed installed package path also keeps both randomizer DLL namespaces isolated.
        static const HMODULE ap = LoadPackagedLibrary(L"tp_archipelago_core.dll", 0);
        if (!ap) {
            log::write(mod.metadata.id, LOG_LEVEL_ERROR, "Could not load the packaged Archipelago module");
            return false;
        }
        native->meta = reinterpret_cast<const ModMeta*>(GetProcAddress(ap, "mod_meta"));
        native->contextSymbol = reinterpret_cast<ModContext**>(GetProcAddress(ap, "mod_ctx"));
        native->fn_initialize = reinterpret_cast<ModInitializeFn>(GetProcAddress(ap, "mod_initialize"));
        native->fn_update = reinterpret_cast<ModUpdateFn>(GetProcAddress(ap, "mod_update"));
        native->fn_shutdown = reinterpret_cast<ModShutdownFn>(GetProcAddress(ap, "mod_shutdown"));
        if (!native->meta || !native->contextSymbol || !native->fn_initialize ||
            !native->fn_update || !native->fn_shutdown) {
            return false;
        }
'''
    edit_once(source, end, code + end)
    prelaunch = root / 'src/dusk/ui/prelaunch.cpp'
    shutil.copyfile(Path(__file__).with_name('HubMode.h'), prelaunch.with_name('HubMode.h'))
    edit_once(prelaunch, '#include "prelaunch.hpp"', '#include "prelaunch.hpp"\n#include "HubMode.h"')
    anchor = '        pendingGameModeId = &mPendingGameModeId;'
    edit_once(prelaunch, anchor, anchor + '''
        const auto& registered = gamemode::getGameModeManager().getRegisteredGameModes();
        if (auto selected = zelda_hub::takeMode(dusk::ConfigPath, registered)) {
            mPendingGameModeId = *selected;
            startup_guard::stage(fmt::format("prelaunch.hub-mode:{}", *selected));
        }''')
    print(f'Configured the packaged TP gameplay module and {len(host_imports)} game exports')


if __name__ == '__main__':
    cli = argparse.ArgumentParser()
    cli.add_argument('mode', choices=['sdk', 'host'])
    cli.add_argument('--work', type=Path, required=True)
    cli.add_argument('--host', type=Path)
    cli.add_argument('--dll', type=Path)
    cli.add_argument('--mod', type=Path)
    args = cli.parse_args()
    if args.mode == 'sdk':
        sdk(args.work)
    else:
        host(args.host, args.dll, args.mod, args.work)
