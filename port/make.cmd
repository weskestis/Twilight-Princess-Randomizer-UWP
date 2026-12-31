@echo off
call port\env.cmd
if errorlevel 1 exit /b 1
if "%1"=="game" goto game
python port\sdl.py sdl
if errorlevel 1 exit /b 1
cmake -S sdl -B sb %FLAGS% -DCMAKE_INSTALL_PREFIX=%CD%/sdk -DCMAKE_CXX_STANDARD=17 -DSDL_SHARED=ON -DSDL_STATIC=OFF -DSDL_TESTS=OFF -DSDL_TEST_LIBRARY=OFF -DSDL_LIBC=ON -DSDL_GPU=ON -DSDL_VIDEO=ON -DSDL_JOYSTICK=ON -DSDL_HIDAPI=OFF -DSDL_OPENGL=OFF -DSDL_OPENGLES=OFF -DSDL_VULKAN=OFF -DSDL_RENDER_GPU=OFF -DSDL_INSTALL=ON -DSDL_DIALOG=OFF -DCMAKE_SHARED_LINKER_FLAGS=/APPCONTAINER > sdl-config.log 2>&1
if errorlevel 1 (type sdl-config.log & exit /b 1)
findstr /i "GPU D3D WINRT" sdl-config.log
python port\run.py sb install || exit /b 1
exit /b 0
:game
python port\configure.py cr || exit /b 1
python port\host.py cr
if errorlevel 1 exit /b 1
python port\layout_guard.py cr || exit /b 1
python port\rain.py cr
if errorlevel 1 exit /b 1
python full\core\install.py || exit /b 1
python port\ui\install.py cr || exit /b 1
python port\pad\install.py cr || exit /b 1
python port\line4k\install.py cr || exit /b 1
python port\line4k\edge.py cr || exit /b 1
python port\title.py cr || exit /b 1
python port\creact\install.py cr || exit /b 1
python port\inputs.py || exit /b 1
cmake -S cr/pc -B b %FLAGS% -DCMAKE_PREFIX_PATH=%CD%/sdk -DCR_UI_CREACT=ON -DCR_BUILD_CREACT_UI=ON -DPC_MOD=OFF -DCOURAGE_DEV_MENU=OFF -DRAINFALL_FETCH_SDL3=OFF -DGCESFA_BUILD_TESTS=OFF -DBUILD_TESTING=OFF -DCPM_SOURCE_CACHE=%CD%/deps > game-config.log 2>&1
if errorlevel 1 (type game-config.log & exit /b 1)
exit /b 0
