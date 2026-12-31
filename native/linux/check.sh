#!/usr/bin/env bash
# Exercise the extracted SDK without changing the system or the source tree.
set -euo pipefail
sdk=$(cd -- "$(dirname -- "$0")" && pwd -P)
software=0
mode=pair
for arg in "$@"; do
    case "$arg" in
        --abi|--full|--rails) mode=$arg ;;
        --software) software=1 ;;
        *) echo "Usage: bash check.sh [--abi|--rails|--full] [--software]" >&2; exit 2 ;;
    esac
done
if [[ $(uname -m) != x86_64 || $(uname -s) != Linux ]]; then
    echo "Linux x86_64 required." >&2
    exit 1
fi
out=$(mktemp -d "$PWD/frayxel-test.XXXXXXXX")
echo "Results: $out"
cd "$out"
exec > >(tee report.txt) 2>&1
echo "Frayxel Linux Vulkan / $(uname -smr)"
if [[ -r /etc/os-release ]]; then grep '^PRETTY_NAME=' /etc/os-release || true; fi
if [[ -f "$sdk/SHA256SUMS" ]]; then
    (cd "$sdk" && sha256sum --quiet -c SHA256SUMS)
fi
if ! "$sdk/bin/fx_abi"; then
    echo "ABI check failed. Check the archive layout, executable permissions, glibc and libvulkan.so.1."
    exit 1
fi
echo "PASS: C ABI and SDK version."
if [[ $mode == --abi ]]; then exit 0; fi
if (( software )); then
    for icd in /usr/share/vulkan/icd.d/lvp_icd{.x86_64,}.json; do
        if [[ -f "$icd" ]]; then
            export VK_DRIVER_FILES="$icd" VK_ICD_FILENAMES="$icd"
            break
        fi
    done
    if [[ ! -f "$icd" ]]; then
        echo "Mesa lavapipe not found. On Ubuntu install mesa-vulkan-drivers."
        exit 1
    fi
    echo "Software Vulkan ($icd). Do not use these timings for GPU comparisons."
fi
if [[ $mode == --rails || $mode == --full ]]; then
    if command -v python3 >/dev/null; then
        python3 -B "$sdk/rails.py" "$sdk/bin/fx_pair"
        echo "PASS: moving rails, three presets."
    elif [[ $mode == --rails ]]; then
        echo "Python 3 required for --rails." >&2
        exit 1
    else
        echo "SKIP: install Python 3 for the moving rail test."
    fi
    if [[ $mode == --rails ]]; then exit 0; fi
fi
if ! "$sdk/bin/fx_pair"; then
    echo "Vulkan interpolation failed. Check vulkaninfo --summary and driver features."
    echo "For a VM without hardware Vulkan, try bash check.sh --software with Mesa lavapipe."
    exit 1
fi
for rate in 2 3 4 5 6; do
    file="generated$rate.rgba"
    if [[ $(wc -c < "$file") -ne $((320 * 180 * 4 * (rate - 1))) ]]; then
        echo "Unexpected size: $file"
        exit 1
    fi
    sha256sum "$file"
done
if command -v python3 >/dev/null; then
    python3 "$sdk/preview.py"
fi
echo "PASS: 2x to 6x, 15 output frames."
if [[ $mode == --full ]]; then
    "$sdk/bin/fx_realtime"
    echo "PASS: extended Vulkan tests."
fi
