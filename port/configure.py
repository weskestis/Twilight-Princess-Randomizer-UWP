"""Adapt the 1.0.0 PC project's build for an x64 AppContainer."""
import pathlib, sys
pc = pathlib.Path(sys.argv[1]) / 'pc'
p = pc / 'CMakeLists.txt'
s = p.read_text(encoding='utf-8')
i = s.index('if(WIN32)\n    enable_language(RC)')
j = s.index('if(COMMAND target_precompile_headers)',i)
s = s[:i] + '''
if(NOT WINDOWS_STORE OR NOT MSVC OR NOT CMAKE_SIZEOF_VOID_P EQUAL 8)
    message(FATAL_ERROR "Select WindowsStore and the x64 MSVC toolchain")
endif()
set_target_properties(courage PROPERTIES WIN32_EXECUTABLE TRUE)
target_link_options(courage PRIVATE /APPCONTAINER /DYNAMICBASE /NXCOMPAT /MANIFEST:NO)
target_link_libraries(courage PRIVATE WindowsApp runtimeobject)
target_compile_definitions(courage PRIVATE NOMINMAX)
''' + s[j:]
s = s.replace('target_link_libraries(courage PRIVATE dbghelp)', '# Desktop crash reporter omitted')
s = s.replace('RAINFALL_SHADERCROSS_FROM_SOURCE ON', 'RAINFALL_SHADERCROSS_FROM_SOURCE OFF')
s = s.replace('/WHOLEARCHIVE:$<TARGET_FILE_NAME:rainfall>', '/WHOLEARCHIVE:$<TARGET_FILE:rainfall>')
s = s.replace('project(CourageReborn VERSION 1.0.0 LANGUAGES C CXX)', '''project(CourageReborn VERSION 1.0.0 LANGUAGES C CXX)
add_compile_definitions(WINAPI_FAMILY=WINAPI_FAMILY_APP _WIN32_WINNT=0x0A00 WINVER=0x0A00)
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreadedDLL")
set(CMAKE_FIND_USE_PACKAGE_REGISTRY FALSE)
set(CMAKE_FIND_USE_SYSTEM_PACKAGE_REGISTRY FALSE)''')
p.write_text(s, encoding='utf-8')
p = pc / 'cmake/deps/dependencies.cmake'
s = p.read_text(encoding='utf-8')
s = s.replace('find_package(SDL3 CONFIG QUIET)', 'find_package(SDL3 CONFIG REQUIRED)')
for k in ('RAINFALL_INCLUDE_EXTRAS','RAINFALL_EXTRAS_DISCORD_RPC','CR_DISCORD_RPC','RAINFALL_SHADERCROSS_CLI'):
    s = s.replace('set('+k+' ON', 'set('+k+' OFF')
s = s.replace('include(${CMAKE_CURRENT_SOURCE_DIR}/cmake/deps/dxc.cmake)', '')
s = s.replace('include("${CMAKE_CURRENT_SOURCE_DIR}/cmake/deps/mobile_shaders.cmake")','')
s = s.replace('add_subdirectory("${CMAKE_CURRENT_SOURCE_DIR}/external/rainfall")','''set(RAINFALL_ENABLE_SHADERCROSS OFF CACHE BOOL "" FORCE)
add_subdirectory("${CMAKE_CURRENT_SOURCE_DIR}/external/rainfall")
set_property(TARGET rainfall PROPERTY INTERPROCEDURAL_OPTIMIZATION_RELEASE FALSE)''')
s = s.replace('grab_dep(spdlog gabime/spdlog v1.17.0 TRUE)', '''CPMAddPackage(NAME spdlog GITHUB_REPOSITORY gabime/spdlog GIT_TAG v1.17.0 DOWNLOAD_ONLY YES)
    add_library(uwp_spdlog INTERFACE)
    target_include_directories(uwp_spdlog INTERFACE "${spdlog_SOURCE_DIR}/include")
    target_compile_definitions(uwp_spdlog INTERFACE SPDLOG_FMT_EXTERNAL SPDLOG_NO_TLS SPDLOG_DISABLE_DEFAULT_LOGGER)
    target_link_libraries(uwp_spdlog INTERFACE fmt::fmt)
    add_library(spdlog::spdlog ALIAS uwp_spdlog)''')
# Only use the selected dependency trees. No system-side zlib may be linked.
i = s.index('unset(ZLIB_CONF_WRITTEN CACHE)')
j = s.index('CPMAddPackage(\n    NAME zstd',i)
s = s[:i]+'''CPMAddPackage(NAME ZLIB GITHUB_REPOSITORY madler/zlib GIT_TAG v1.3.2
    OPTIONS "ZLIB_BUILD_EXAMPLES OFF" "ZLIB_BUILD_TESTING OFF" "ZLIB_BUILD_SHARED OFF" "ZLIB_BUILD_STATIC ON")
if(NOT TARGET ZLIB::ZLIB)
    add_library(ZLIB::ZLIB ALIAS zlibstatic)
endif()
''' + s[j:]
s = s.replace('GIT_TAG v1.5.6','GIT_TAG v1.5.6\n    GIT_SHALLOW TRUE')
p.write_text(s, encoding='utf-8')
p=pc / 'external/siphon/CMakeLists.txt'
s=p.read_text(encoding='utf-8')
s=s[:s.index('if(SIPHON_FETCH_CONFLUENCE)')]+'''if(NOT TARGET Confluence::confluence OR NOT TARGET ZLIB::ZLIB)
    message(FATAL_ERROR "Parent must provide Confluence and ZLIB")
endif()
''' +s[s.index('if(NOT (ZSTD_LIBRARIES'):]
p.write_text(s,encoding='utf-8')
# The UWP API family uses CreateFile2, retaining read-only shared mapping.
p=pc / 'external/gcesfa/include/gcesfa/utils/mmap.hpp'
s=p.read_text(encoding='utf-8')
i=s.index('mFileHandle = CreateFileW(')
j=s.index('if (mFileHandle == INVALID_HANDLE_VALUE)',i)
p.write_text(s[:i]+'''mFileHandle = CreateFile2(path.c_str(), GENERIC_READ, FILE_SHARE_READ, OPEN_EXISTING, nullptr);
        '''+s[j:],encoding='utf-8')
