#pragma once
#include <cstdint>
#include <stdexcept>
namespace sdr {
// Each offset names disjoint storage. Placements remain live for the entire slot.
struct ScratchLayout {
    uint64_t size = 0;
    uint64_t append(uint64_t bytes, uint64_t alignment) {
        if (!alignment || (alignment & (alignment - 1)) || size > UINT64_MAX - (alignment - 1))
            throw std::runtime_error("Invalid scratch alignment");
        uint64_t offset = (size + alignment - 1) & ~(alignment - 1);
        if (bytes > UINT64_MAX - offset) throw std::runtime_error("Scratch size overflow");
        size = offset + bytes;
        return offset;
    }
};
template <class Context> uint64_t usage(const Context *fx) {
    uint64_t total = 0;
    for (const auto &slot : fx->slots)
        if (slot) total += slot->scratchBytes;
    return total;
}
// A replacement is built while the old binding is still valid.
template <class Context> uint64_t remaining(const Context *fx) {
    return fx->limit ? fx->limit - usage(fx) : UINT64_MAX;
}
inline void checkBudget(uint64_t required, uint64_t available) {
    if (required > available) throw std::runtime_error("Scratch budget exceeded (old and new slots overlap)");
}
} // namespace sdr
