cmake_minimum_required(VERSION 3.22)
project(FrayxelShaders NONE)
find_program(DXC dxc REQUIRED)
find_program(VALIDATOR spirv-val REQUIRED)
set(pan_opts -DFX_PAN_SUPPORT=5u)
function(kernel name entry)
    if(name MATCHES "^(hdr_|legacy_)?(paired|single|half_pair|half_single)$")
        kernel(phase_${name} ${entry} ${ARGN} -DFX_CUSTOM_PHASES=1)
    endif()
    set(src midpoint.hlsl)
    if(name MATCHES "^(balanced|compact_half)_luma$")
        set(src balanced.hlsl)
    endif()
    set(out "${CMAKE_CURRENT_BINARY_DIR}/${name}.spv")
    add_custom_command(OUTPUT "${out}"
        COMMAND "${DXC}" -T cs_6_0 -DFX_AUTO_CUT=1 -E ${entry} ${ARGN} -spirv
        -fspv-target-env=vulkan1.1 -fvk-t-shift 1 0 -fvk-s-shift 5 0 -fvk-u-shift 6 0
        -Fo "${out}" "${CMAKE_CURRENT_SOURCE_DIR}/${src}"
        COMMAND "${VALIDATOR}" --target-env vulkan1.1 "${out}"
        DEPENDS "${src}" "${DXC}" "${VALIDATOR}" VERBATIM)
    set_property(GLOBAL APPEND PROPERTY FX_KERNELS "${out}")
endfunction()
include(variants.cmake)
get_property(kernels GLOBAL PROPERTY FX_KERNELS)
list(LENGTH kernels count)
if(NOT count EQUAL 45)
    message(FATAL_ERROR "Expected 45 kernels")
endif()
set(header "${CMAKE_CURRENT_BINARY_DIR}/spv.h")
add_custom_command(OUTPUT "${header}"
    COMMAND "${CMAKE_COMMAND}" "-DDIR=${CMAKE_CURRENT_BINARY_DIR}" -DKIND=spv "-DOUT=${header}"
            -P "${CMAKE_CURRENT_SOURCE_DIR}/embed_kernels.cmake"
    DEPENDS ${kernels} embed_kernels.cmake VERBATIM)
add_custom_target(bundle ALL DEPENDS "${header}")
