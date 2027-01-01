cmake_minimum_required(VERSION 3.20)
project(Frayxel VERSION 0.9.2 LANGUAGES CXX)
option(FRAYXEL_AUTO_PAN "Use guarded long-range matches for standard full-resolution flow" ON)
option(FRAYXEL_LINE_FLOW "Correct repeated rails in Standard and Balanced" ON)
option(FRAYXEL_RANKED_FLOW "Enable ranked flow and the light Performance path" ON)
option(FRAYXEL_HDR_EDGES "Protect fixed strokes and exposed borders in HDR" ON)
if(FRAYXEL_AUTO_PAN)
    add_compile_definitions(FX_AUTO_PAN)
endif()
if(NOT WIN32 OR NOT CMAKE_SIZEOF_VOID_P EQUAL 8)
    message(FATAL_ERROR "The D3D11 backend requires 64-bit Windows.")
endif()

add_library(frayxel_gpu SHARED native/gpu.cpp native/frayxel.h
    native/realtime_d3d11.cpp native/frayxel_rt_d3d11.h native/d3d11_batch.h)
target_compile_features(frayxel_gpu PRIVATE cxx_std_17)
target_compile_definitions(frayxel_gpu PRIVATE FRAYXEL_BUILD NOMINMAX WIN32_LEAN_AND_MEAN)
target_link_libraries(frayxel_gpu PRIVATE d3d11 dxgi)
target_compile_definitions(frayxel_gpu PRIVATE FX_OPTIONAL_COMPILER)
add_library(frayxel_headers INTERFACE)
target_include_directories(frayxel_headers INTERFACE
    "$<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}/native>" "$<INSTALL_INTERFACE:include>")
target_link_libraries(frayxel_gpu PUBLIC "$<BUILD_INTERFACE:frayxel_headers>")
target_include_directories(frayxel_gpu PUBLIC "$<INSTALL_INTERFACE:include>")
set_target_properties(frayxel_gpu PROPERTIES EXPORT_NAME D3D11)
set_target_properties(frayxel_headers PROPERTIES EXPORT_NAME Headers)
add_library(Frayxel::D3D11 ALIAS frayxel_gpu)
add_library(Frayxel::Headers ALIAS frayxel_headers)
# Offline motion selection diagnostics only. Never linked into the player.
add_library(frayxel_probe SHARED EXCLUDE_FROM_ALL native/gpu.cpp native/frayxel.h)
target_compile_features(frayxel_probe PRIVATE cxx_std_17)
target_compile_definitions(frayxel_probe PRIVATE FRAYXEL_BUILD NOMINMAX WIN32_LEAN_AND_MEAN FX_GATE_TEXTURE)
target_link_libraries(frayxel_probe PRIVATE d3d11 dxgi d3dcompiler)
add_executable(frayxel native/main.cpp)
# C++/WinRT selects <experimental/coroutine> in C++17, rejected by MSVC 19.52.
if(MSVC_VERSION GREATER_EQUAL 1952)
    target_compile_features(frayxel PRIVATE cxx_std_20)
else()
    target_compile_features(frayxel PRIVATE cxx_std_17)
endif()
target_compile_definitions(frayxel PRIVATE NOMINMAX WIN32_LEAN_AND_MEAN)
target_link_libraries(frayxel PRIVATE frayxel_gpu windowsapp windowscodecs ole32)
set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS frayxel/midpoint.hlsl)
file(READ "${CMAKE_CURRENT_SOURCE_DIR}/frayxel/midpoint.hlsl" midpoint_source)
file(GENERATE OUTPUT "${CMAKE_CURRENT_BINARY_DIR}/midpoint-performance.hlsl"
     CONTENT "#define FX_PERFORMANCE 1\n${midpoint_source}")

add_executable(frayxel_pack_shaders native/pack_shaders.cpp native/shader_variants.h)
target_compile_features(frayxel_pack_shaders PRIVATE cxx_std_17)
target_compile_definitions(frayxel_pack_shaders PRIVATE NOMINMAX WIN32_LEAN_AND_MEAN)
target_link_libraries(frayxel_pack_shaders PRIVATE d3dcompiler)
if(FRAYXEL_HDR_EDGES)
    target_compile_definitions(frayxel_pack_shaders PRIVATE FX_PACK_HDR_EDGES)
endif()
if(FRAYXEL_RANKED_FLOW)
    target_compile_definitions(frayxel_pack_shaders PRIVATE FX_PACK_RANKED_FLOW)
    set(ranked_sources frayxel/ranked_flow/search.hlsl frayxel/ranked_flow/rank.hlsl
                       frayxel/ranked_flow/confidence.hlsl frayxel/ranked_flow/smooth.hlsl)
endif()
set(shader_bundle "${CMAKE_CURRENT_BINARY_DIR}/$<CONFIG>/embedded_shaders.h")
add_custom_command(OUTPUT "${shader_bundle}"
    COMMAND ${CMAKE_COMMAND} -E make_directory "${CMAKE_CURRENT_BINARY_DIR}/$<CONFIG>"
    COMMAND frayxel_pack_shaders
        "${CMAKE_CURRENT_SOURCE_DIR}/frayxel/midpoint.hlsl"
        "${CMAKE_CURRENT_BINARY_DIR}/midpoint-performance.hlsl"
        "${CMAKE_CURRENT_SOURCE_DIR}/frayxel/balanced.hlsl"
        "${CMAKE_CURRENT_SOURCE_DIR}/frayxel/line_flow.hlsl" "${shader_bundle}"
    DEPENDS frayxel_pack_shaders native/shader_variants.h frayxel/midpoint.hlsl frayxel/balanced.hlsl
        frayxel/line_flow.hlsl ${ranked_sources} "${CMAKE_CURRENT_BINARY_DIR}/midpoint-performance.hlsl"
    VERBATIM)
target_sources(frayxel_gpu PRIVATE "${shader_bundle}")
target_include_directories(frayxel_gpu PRIVATE "${CMAKE_CURRENT_BINARY_DIR}/$<CONFIG>")
target_compile_definitions(frayxel_gpu PRIVATE FX_EMBED_SHADERS $<$<BOOL:${FRAYXEL_LINE_FLOW}>:FX_LINE_FLOW>)

add_custom_target(frayxel_assets ALL
    COMMAND ${CMAKE_COMMAND} -E copy_if_different
        "${CMAKE_CURRENT_SOURCE_DIR}/frayxel/midpoint.hlsl"
        "${CMAKE_CURRENT_BINARY_DIR}/midpoint-performance.hlsl"
        "${CMAKE_CURRENT_SOURCE_DIR}/frayxel/starter.json"
        "${CMAKE_CURRENT_SOURCE_DIR}/frayxel/motion.json"
        "$<TARGET_FILE_DIR:frayxel_gpu>"
    DEPENDS frayxel_gpu
    VERBATIM)
add_dependencies(frayxel frayxel_assets)
include(CTest)
option(FRAYXEL_NATIVE_SDR "Build both D3D12 and Vulkan SDR libraries and probes" OFF)
option(FRAYXEL_D3D12 "Build the D3D12 SDR library and probe" OFF)
option(FRAYXEL_VULKAN "Build the Vulkan SDR library and probe" OFF)
if(FRAYXEL_NATIVE_SDR OR FRAYXEL_D3D12 OR FRAYXEL_VULKAN)
    add_subdirectory(experiments/native_sdr)
endif()
option(FRAYXEL_STATIC_CRT "Statically link the MSVC runtime in SDK DLLs" ON)
enable_language(RC)
configure_file(native/version.rc.in version.rc @ONLY)
if(BUILD_TESTING)
    add_executable(frayxel_version_test tests/version.cpp)
    target_link_libraries(frayxel_version_test PRIVATE frayxel_headers version)
    target_compile_features(frayxel_version_test PRIVATE cxx_std_17)
endif()
foreach(backend frayxel_gpu frayxel_d3d12 frayxel_vk)
    if(TARGET ${backend})
        target_sources(${backend} PRIVATE native/version.cpp "${CMAKE_CURRENT_BINARY_DIR}/version.rc")
        target_compile_definitions(${backend} PRIVATE
            FX_VERSION_MAJOR=${PROJECT_VERSION_MAJOR} FX_VERSION_MINOR=${PROJECT_VERSION_MINOR}
            FX_VERSION_PATCH=${PROJECT_VERSION_PATCH})
        if(BUILD_TESTING)
            add_test(NAME version_${backend} COMMAND frayxel_version_test "$<TARGET_FILE:${backend}>"
                ${PROJECT_VERSION_MAJOR} ${PROJECT_VERSION_MINOR} ${PROJECT_VERSION_PATCH})
        endif()
        if(MSVC AND FRAYXEL_STATIC_CRT)
            set_property(TARGET ${backend} PROPERTY MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")
        endif()
    endif()
endforeach()
include(cmake/RealtimeSDK.cmake)
if(BUILD_TESTING)
    # Offline flow inspection. Use the exact same shader bundle as the SDK.
    add_library(frayxel_flow_probe SHARED EXCLUDE_FROM_ALL native/gpu.cpp)
    add_dependencies(frayxel_flow_probe frayxel_gpu)
    target_compile_features(frayxel_flow_probe PRIVATE cxx_std_17)
    target_compile_definitions(frayxel_flow_probe PRIVATE FRAYXEL_BUILD NOMINMAX WIN32_LEAN_AND_MEAN
        FX_EMBED_SHADERS FX_FLOW_READBACK $<$<BOOL:${FRAYXEL_LINE_FLOW}>:FX_LINE_FLOW>)
    target_include_directories(frayxel_flow_probe PRIVATE "${CMAKE_CURRENT_BINARY_DIR}/$<CONFIG>")
    target_link_libraries(frayxel_flow_probe PRIVATE d3d11 dxgi d3dcompiler)
    # Run each layout in a fresh process to separate driver allocation pools.
    add_executable(frayxel_memory_test EXCLUDE_FROM_ALL tests/memory.cpp)
    target_compile_features(frayxel_memory_test PRIVATE cxx_std_17)
    target_compile_definitions(frayxel_memory_test PRIVATE NOMINMAX WIN32_LEAN_AND_MEAN)
    target_link_libraries(frayxel_memory_test PRIVATE frayxel_gpu dxgi)
    add_executable(frayxel_selection_bench EXCLUDE_FROM_ALL tests/selection_bench.cpp)
    target_compile_features(frayxel_selection_bench PRIVATE cxx_std_17)
    target_compile_definitions(frayxel_selection_bench PRIVATE NOMINMAX WIN32_LEAN_AND_MEAN)
    target_link_libraries(frayxel_selection_bench PRIVATE frayxel_gpu d3d11 dxgi)
    add_executable(frayxel_rt_bench EXCLUDE_FROM_ALL tests/realtime_bench.cpp)
    target_compile_features(frayxel_rt_bench PRIVATE cxx_std_17)
    target_compile_definitions(frayxel_rt_bench PRIVATE NOMINMAX WIN32_LEAN_AND_MEAN)
    target_link_libraries(frayxel_rt_bench PRIVATE Frayxel::D3D11 d3d11 dxgi)
    add_executable(frayxel_texture_test tests/texture.cpp)
    target_compile_features(frayxel_texture_test PRIVATE cxx_std_17)
    target_compile_definitions(frayxel_texture_test PRIVATE NOMINMAX WIN32_LEAN_AND_MEAN)
    target_link_libraries(frayxel_texture_test PRIVATE frayxel_gpu d3d11 dxgi)
    add_dependencies(frayxel_texture_test frayxel_assets)
    add_test(NAME embedded_texture_parity COMMAND frayxel_texture_test ":frayxel-standard")
    add_test(NAME embedded_performance_parity COMMAND frayxel_texture_test ":frayxel-performance")
    add_test(NAME texture_parity COMMAND frayxel_texture_test
        "$<TARGET_FILE_DIR:frayxel_gpu>/midpoint.hlsl")
    add_test(NAME performance_texture_parity COMMAND frayxel_texture_test
        "$<TARGET_FILE_DIR:frayxel_gpu>/midpoint-performance.hlsl")
    add_executable(frayxel_edge_test tests/edge_precision.cpp)
    target_compile_features(frayxel_edge_test PRIVATE cxx_std_17)
    target_compile_definitions(frayxel_edge_test PRIVATE NOMINMAX WIN32_LEAN_AND_MEAN)
    target_link_libraries(frayxel_edge_test PRIVATE Frayxel::D3D11 d3d11 dxgi d3dcompiler)
    add_test(NAME edge_precision COMMAND frayxel_edge_test "${CMAKE_CURRENT_SOURCE_DIR}/tests/edge_precision.hlsl")
    add_executable(frayxel_rt_test tests/realtime.cpp)
    target_compile_features(frayxel_rt_test PRIVATE cxx_std_17)
    target_compile_definitions(frayxel_rt_test PRIVATE NOMINMAX WIN32_LEAN_AND_MEAN
        $<$<BOOL:${FRAYXEL_LINE_FLOW}>:FX_LINE_FLOW>)
    target_link_libraries(frayxel_rt_test PRIVATE Frayxel::D3D11 d3d11 dxgi)
    add_test(NAME realtime_d3d11 COMMAND frayxel_rt_test)
endif()
if(MSVC)
    target_compile_options(frayxel_gpu PRIVATE /W4 /utf-8)
    target_compile_options(frayxel PRIVATE /W4 /utf-8)
endif()
