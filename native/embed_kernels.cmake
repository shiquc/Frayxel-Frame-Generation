# Generate an aligned, read-only lookup table. No runtime file search.
set(header "#pragma once\n#include <cstring>\n#include <stdexcept>\nnamespace sdr {\nstruct Blob { const unsigned char* data; size_t size; };\n")
set(body "inline Blob kernel(const char* name) {\n")
set(names luma balanced_luma compact_half_luma shrink cut search coarse wide sparse fine flow model paired single fast_fine half_luma half_refine half_flow half_single half_pair
             hdr_luma hdr_half_luma hdr_cut hdr_flow hdr_paired hdr_single hdr_half_flow hdr_half_single hdr_half_pair
             phase_single phase_paired phase_half_single phase_half_pair
             phase_hdr_single phase_hdr_paired phase_hdr_half_single phase_hdr_half_pair)
if(KIND STREQUAL "dxil")
    list(APPEND names hud hud_half hud_hdr hud_hdr_half hud_spread hud_components hud_components_hdr hud_state hud_state_hdr hud_state_reduce hud_edge_map hud_edge_map_hdr
        enhanced_cut enhanced_hdr_cut enhanced_flow enhanced_paired enhanced_single enhanced_half_flow enhanced_half_pair enhanced_half_single enhanced_hdr_flow enhanced_hdr_paired enhanced_hdr_single enhanced_hdr_half_flow enhanced_hdr_half_pair enhanced_hdr_half_single enhanced_phase_single enhanced_phase_paired enhanced_phase_half_single enhanced_phase_half_pair enhanced_phase_hdr_single enhanced_phase_hdr_paired enhanced_phase_hdr_half_single enhanced_phase_hdr_half_pair)
endif()
foreach(name IN LISTS names)
    file(READ "${DIR}/${name}.${KIND}" data HEX)
    string(REGEX REPLACE "(..)" "0x\\1," data "${data}")
    string(REGEX REPLACE "(0x..,0x..,0x..,0x..,0x..,0x..,0x..,0x..,)" "\\1\n" data "${data}")
    string(APPEND header "alignas(4) static constexpr unsigned char k_${name}[]{\n${data}};\n")
    string(APPEND body "    if (!std::strcmp(name, \"${name}\")) return {k_${name}, sizeof(k_${name})};\n")
endforeach()
file(WRITE "${OUT}" "${header}${body}    throw std::invalid_argument(\"Unknown compute shader\");\n}\n}\n")
