cmake_minimum_required(VERSION 3.22)
project(FrayxelShaders NONE)
find_program(DXC dxc REQUIRED)
find_program(VALIDATOR spirv-val REQUIRED)
include("${CMAKE_CURRENT_LIST_DIR}/../../refinement.cmake")
option(FRAYXEL_RANKED_FLOW "Enable ranked motion and refined composition" OFF)
option(FRAYXEL_LINE_FLOW "Enable rail correction" OFF)
option(FRAYXEL_HDR_EDGES "Protect fixed strokes and exposed borders in HDR" OFF)
set(pan_opts -DFX_PAN_SUPPORT=5u)
function(kernel name entry)
    if(name MATCHES "${fx_timed}")
        kernel(phase_${name} ${entry} ${ARGN} -DFX_CUSTOM_PHASES=1)
    endif()
    set(src midpoint.hlsl)
    if(name MATCHES "^(balanced|compact_half)_luma$")
        set(src balanced.hlsl)
    endif()
    get_filename_component(source "${src}" ABSOLUTE BASE_DIR "${CMAKE_CURRENT_SOURCE_DIR}")
    fx_kernel_source("${name}")
    set(out "${CMAKE_CURRENT_BINARY_DIR}/${name}.spv")
    add_custom_command(OUTPUT "${out}"
        COMMAND "${DXC}" -T cs_6_0 -DFX_AUTO_CUT=1 -E ${entry} ${ARGN} ${fx_opts} -spirv
        -fspv-target-env=vulkan1.1 -fvk-t-shift 1 0 -fvk-s-shift 5 0 -fvk-u-shift 6 0
        -Fo "${out}" "${source}"
        COMMAND "${VALIDATOR}" --target-env vulkan1.1 "${out}"
        DEPENDS "${source}" "${DXC}" "${VALIDATOR}" VERBATIM)
    set_property(GLOBAL APPEND PROPERTY FX_KERNELS "${out}")
    set_property(GLOBAL APPEND PROPERTY FX_KERNEL_NAMES "${name}")
endfunction()
include(variants.cmake)
fx_refinement_kernels()
get_property(kernels GLOBAL PROPERTY FX_KERNELS)
get_property(names GLOBAL PROPERTY FX_KERNEL_NAMES)
list(JOIN names "," kernel_names)
set(embed "${CMAKE_CURRENT_LIST_DIR}/../../embed_kernels.cmake")
set(header "${CMAKE_CURRENT_BINARY_DIR}/spv.h")
add_custom_command(OUTPUT "${header}"
    COMMAND "${CMAKE_COMMAND}" "-DDIR=${CMAKE_CURRENT_BINARY_DIR}" -DKIND=spv "-DOUT=${header}"
            "-DNAMES=${kernel_names}" "-DLINE_FLOW=${FRAYXEL_LINE_FLOW}"
            "-DRANKED_FLOW=${FRAYXEL_RANKED_FLOW}" "-DHDR_EDGES=${FRAYXEL_HDR_EDGES}" -P "${embed}"
    DEPENDS ${kernels} "${embed}" VERBATIM)
add_custom_target(bundle ALL DEPENDS "${header}")
