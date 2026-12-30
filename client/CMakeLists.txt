cmake_minimum_required(VERSION 3.20)

project(BUPT-SipPhone
    VERSION 2.2.0
    DESCRIPTION "BUPT Computer Networks Audio/Video SIP Softphone powered by PJSIP 2.18 and Qt 6"
    LANGUAGES C CXX
)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

set(CMAKE_AUTOMOC ON)
set(CMAKE_AUTORCC ON)
set(CMAKE_AUTOUIC ON)

option(BUPT_WIN32_GUI "Use Windows GUI subsystem (hides console window)" OFF)

# Optional prebuilt PJSIP 2.18 install prefix (e.g. client/third_party/pjsip-install)
set(PJSIP_PREFIX "" CACHE PATH "Install prefix of prebuilt PJSIP 2.18 (contains lib/cmake/Pj)")
if(APPLE AND NOT PJSIP_PREFIX AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/third_party/pjsip-install-macos")
    set(PJSIP_PREFIX "${CMAKE_CURRENT_SOURCE_DIR}/third_party/pjsip-install-macos")
elseif(NOT PJSIP_PREFIX AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/third_party/pjsip-install")
    set(PJSIP_PREFIX "${CMAKE_CURRENT_SOURCE_DIR}/third_party/pjsip-install")
endif()

if(PJSIP_PREFIX)
    list(PREPEND CMAKE_PREFIX_PATH "${PJSIP_PREFIX}")
endif()

# Help locate Homebrew Qt6 / dependencies on Apple Silicon / Intel macOS
option(BUPT_SEARCH_HOMEBREW "Look for dependencies in Homebrew prefixes" ON)
if(APPLE AND BUPT_SEARCH_HOMEBREW)
    foreach(_brew_dir "/opt/homebrew" "/opt/homebrew/opt/qt" "/opt/homebrew/opt/openssl@3" "/usr/local" "/usr/local/opt/qt")
        if(EXISTS "${_brew_dir}")
            list(APPEND CMAKE_PREFIX_PATH "${_brew_dir}")
        endif()
    endforeach()
endif()

# Discover PJSIP 2.18 BEFORE Qt6 so Qt6's FindFFmpeg.cmake cannot shadow PJSIP's
# FindFFMPEG.cmake on case-insensitive macOS/Windows filesystems.
set(BUPT_PJSIP_TARGET "")
if(PJSIP_PREFIX)
    # Explicit build prefixes must take precedence over a stale Pj_DIR cache.
    set(Pj_DIR "${PJSIP_PREFIX}/lib/cmake/Pj")
    set(_bupt_saved_module_path "${CMAKE_MODULE_PATH}")
    list(PREPEND CMAKE_MODULE_PATH "${PJSIP_PREFIX}/lib/cmake/Pj")
    find_package(Pj CONFIG REQUIRED NO_DEFAULT_PATH)
    set(CMAKE_MODULE_PATH "${_bupt_saved_module_path}")
    unset(_bupt_saved_module_path)
else()
    find_package(Pj CONFIG QUIET)
endif()

if(Pj_FOUND AND TARGET Pj::pjsua-lib)
    set(BUPT_PJSIP_TARGET Pj::pjsua-lib)
    message(STATUS "BUPT-SipPhone: Using prebuilt PJSIP package (${Pj_DIR})")
elseif(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/third_party/pjproject/CMakeLists.txt")
    message(STATUS "BUPT-SipPhone: Prebuilt Pj package not found; falling back to third_party/pjproject")
    set(BUILD_SHARED_LIBS OFF CACHE BOOL "" FORCE)
    set(PJ_WITH_CXX ON CACHE BOOL "" FORCE)
    set(PJ_BUILD_PJSUA2 OFF CACHE BOOL "" FORCE)
    set(PJ_BUILD_APPS OFF CACHE BOOL "" FORCE)
    set(BUILD_TESTING OFF CACHE BOOL "" FORCE)
    set(CMAKE_PROJECT_pjproject_INCLUDE "${CMAKE_CURRENT_SOURCE_DIR}/config/pj_ice_update.cmake")
    add_subdirectory("${CMAKE_CURRENT_SOURCE_DIR}/third_party/pjproject"
                     "${CMAKE_CURRENT_BINARY_DIR}/pjproject"
                     EXCLUDE_FROM_ALL)
    set(BUPT_PJSIP_TARGET pjsua-lib)
else()
    message(FATAL_ERROR
        "Could not locate PJSIP 2.18. Please either:\n"
        "  1) Pass -DPJSIP_PREFIX=/path/to/pjsip-install (containing lib/cmake/Pj/PjConfig.cmake), or\n"
        "  2) Clone pjsip/pjproject 2.18 into client/third_party/pjproject."
    )
endif()

find_package(Qt6 6.4 REQUIRED COMPONENTS Core Gui Widgets Network)

# Qt 6.8 exports AGL even when the SDK omits its link stub. This Widgets
# application calls no AGL API. Omit only the obsolete transitive link flag,
# leaving the Qt frameworks and their own runtime dependencies unchanged.
if(APPLE AND TARGET WrapOpenGL::WrapOpenGL)
    get_target_property(_gl_deps WrapOpenGL::WrapOpenGL INTERFACE_LINK_LIBRARIES)
    if(_gl_deps)
        list(FILTER _gl_deps EXCLUDE REGEX "(^|/)AGL[.]framework$|^-framework AGL$")
        set_property(TARGET WrapOpenGL::WrapOpenGL PROPERTY INTERFACE_LINK_LIBRARIES "${_gl_deps}")
    endif()
endif()

set(BUPT_CORE_SOURCES
    src/core/SipTypes.h
    src/core/SceneGuide.cpp
    src/core/StunProbe.h
    src/core/StunProbe.cpp
    src/core/CallStorage.h
    src/core/CallStorage.cpp
    src/core/SipCapture.cpp
    src/core/SipCapture.h
    src/core/SipLesson.cpp
    src/core/SipLesson.h
    src/core/SipTrace.cpp
    src/core/SipTrace.h
    src/core/SipPacketSniffer.h
    src/core/SipPacketSniffer.cpp
    src/core/StudioTestCam.h
    src/core/StudioTestCam.cpp
    src/core/VideoFrameSink.h
    src/core/VideoFrameSink.cpp
    src/core/MediaStatsCollector.h
    src/core/MediaStatsCollector.cpp
    src/core/SipEngine.h
    src/core/SipEngine.cpp
)

set(BUPT_UI_SOURCES
    src/main.cpp
    src/ui/VideoStageWidget.h
    src/ui/VideoStageWidget.cpp
    src/ui/DialPadWidget.h
    src/ui/DialPadWidget.cpp
    src/ui/QosChartWidget.h
    src/ui/QosChartWidget.cpp
    src/ui/SipCaptureWidget.cpp
    src/ui/SipCaptureWidget.h
    src/ui/SipInspectorWidget.h
    src/ui/SipInspectorWidget.cpp
    src/ui/SettingsDialog.h
    src/ui/SettingsDialog.cpp
    src/ui/LocalDualSession.h
    src/ui/LocalDualSession.cpp
    src/ui/MainWindow.h
    src/ui/MainWindow.cpp
)

set(BUPT_RESOURCES)
if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/resources/resources.qrc")
    list(APPEND BUPT_RESOURCES resources/resources.qrc)
endif()

add_executable(BUPT-SipPhone
    ${BUPT_CORE_SOURCES}
    ${BUPT_UI_SOURCES}
    ${BUPT_RESOURCES}
)
target_compile_definitions(BUPT-SipPhone PRIVATE BUPT_VERSION="${PROJECT_VERSION}")

# Source builds run the same server with the developer's Python. Portable
# applications use the frozen helper installed by the platform packager.
foreach(module IN ITEMS local_service bupt_sip_server)
    configure_file("../server/sip_server/${module}.py" "dev-sip/${module}.py" COPYONLY)
endforeach()

if(MSVC)
    # PJMEDIA receives UTF-8 names from Qt and opens WAV files with Win32's
    # narrow path API. Opt this process into UTF-8 even on legacy system ACPs.
    target_sources(BUPT-SipPhone PRIVATE config/windows-utf8.manifest)
endif()

if(WIN32 AND BUPT_WIN32_GUI)
    set_target_properties(BUPT-SipPhone PROPERTIES WIN32_EXECUTABLE TRUE)
endif()

target_include_directories(BUPT-SipPhone
    PRIVATE
        "${CMAKE_CURRENT_SOURCE_DIR}/src"
        "${CMAKE_CURRENT_SOURCE_DIR}/src/core"
        "${CMAKE_CURRENT_SOURCE_DIR}/src/ui"
)

target_link_libraries(BUPT-SipPhone
    PRIVATE
        Qt6::Core
        Qt6::Gui
        Qt6::Widgets
        Qt6::Network
        ${BUPT_PJSIP_TARGET}
)

if(MSVC)
    target_compile_options(BUPT-SipPhone PRIVATE /utf-8 /W3)
    target_compile_definitions(BUPT-SipPhone PRIVATE NOMINMAX _CRT_SECURE_NO_WARNINGS)
else()
    target_compile_options(BUPT-SipPhone PRIVATE -Wall -Wextra -Wno-unused-parameter)
endif()

if(APPLE)
    foreach(_fw AudioToolbox CoreAudio CoreMedia CoreVideo AVFoundation VideoToolbox Security Foundation CoreFoundation)
        find_library(_fw_path_${_fw} ${_fw})
        if(_fw_path_${_fw})
            target_link_libraries(BUPT-SipPhone PRIVATE "${_fw_path_${_fw}}")
        endif()
    endforeach()
elseif(WIN32)
    target_link_libraries(BUPT-SipPhone
        PRIVATE
            ws2_32
            winmm
            ole32
            oleaut32
            strmiids
            iphlpapi
            gdi32
            advapi32
            bcrypt
            crypt32
            mfplat
            mfuuid
            uuid
            secur32
            user32
            shell32
    )
endif()

option(BUPT_BUILD_TESTS "Build client regression tests" ON)
if(BUPT_BUILD_TESTS)
    enable_testing()
    add_executable(bupt-core-tests tests/core_tests.cpp src/core/SceneGuide.cpp src/core/CallStorage.cpp src/core/SipTrace.cpp)
    target_include_directories(bupt-core-tests PRIVATE src/core)
    target_link_libraries(bupt-core-tests PRIVATE Qt6::Core)
    if(MSVC)
        target_compile_options(bupt-core-tests PRIVATE /utf-8 /W3)
    endif()
    add_test(NAME profile-and-addresses COMMAND bupt-core-tests)

    add_executable(bupt-capture-tests tests/capture_tests.cpp src/ui/SipCaptureWidget.cpp
        src/core/SipCapture.cpp src/core/SipLesson.cpp src/core/SipTrace.cpp)
    target_include_directories(bupt-capture-tests PRIVATE src/core src/ui)
    target_link_libraries(bupt-capture-tests PRIVATE Qt6::Widgets Qt6::Network)
    if(WIN32)
        target_link_libraries(bupt-capture-tests PRIVATE iphlpapi ws2_32)
    endif()
    if(MSVC)
        target_compile_options(bupt-capture-tests PRIVATE /utf-8 /W3)
        target_compile_definitions(bupt-capture-tests PRIVATE NOMINMAX)
    endif()
    add_test(NAME sip-capture-and-explanation COMMAND bupt-capture-tests)
    set_tests_properties(sip-capture-and-explanation PROPERTIES ENVIRONMENT "QT_QPA_PLATFORM=offscreen" TIMEOUT 45)

    add_executable(bupt-inspector-tests tests/inspector_tests.cpp src/ui/SipInspectorWidget.cpp src/core/SipTrace.cpp)
    target_include_directories(bupt-inspector-tests PRIVATE src/core src/ui)
    target_link_libraries(bupt-inspector-tests PRIVATE Qt6::Widgets)
    if(MSVC)
        target_compile_options(bupt-inspector-tests PRIVATE /utf-8 /W3)
    endif()
    add_test(NAME diagnostic-session-filter COMMAND bupt-inspector-tests)
    set_tests_properties(diagnostic-session-filter PROPERTIES ENVIRONMENT "QT_QPA_PLATFORM=offscreen" TIMEOUT 45)
endif()
