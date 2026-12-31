# Generate an aligned, read-only lookup table. No runtime file search.
set(header "#pragma once\n#include <cstring>\n#include <stdexcept>\nnamespace sdr {\nstruct Blob { const unsigned char* data; size_t size; };\n")
set(body "inline Blob kernel(const char* name) {\n")
if(LINE_SOURCE)
    set(lines line_profiles line_consensus line_correct)
endif()
foreach(name ${lines} dense near_coarse near_wide luma balanced_luma compact_half_luma shrink cut search coarse wide sparse fine flow model paired single fast_fine half_luma half_refine half_flow half_single half_pair
             hdr_luma hdr_half_luma hdr_cut hdr_flow hdr_paired hdr_single hdr_half_flow hdr_half_single hdr_half_pair
             phase_single phase_paired phase_half_single phase_half_pair
             legacy_flow legacy_single legacy_paired phase_legacy_single phase_legacy_paired
             phase_hdr_single phase_hdr_paired phase_hdr_half_single phase_hdr_half_pair)
    file(READ "${DIR}/${name}.${KIND}" data HEX)
    string(REGEX REPLACE "(..)" "0x\\1," data "${data}")
    string(REGEX REPLACE "(0x..,0x..,0x..,0x..,0x..,0x..,0x..,0x..,)" "\\1\n" data "${data}")
    string(APPEND header "alignas(4) static constexpr unsigned char k_${name}[]{\n${data}};\n")
    string(APPEND body "    if (!std::strcmp(name, \"${name}\")) return {k_${name}, sizeof(k_${name})};\n")
endforeach()
file(WRITE "${OUT}" "${header}${body}    throw std::invalid_argument(\"Unknown compute shader\");\n}\n}\n")
