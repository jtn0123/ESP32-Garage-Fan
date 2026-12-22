#pragma once
#include <cstdint>
namespace air {
inline int32_t voc = 100, nox = 1;
inline bool settled = true;
inline int32_t voc_index() { return voc; }
inline int32_t nox_index() { return nox; }
inline bool nox_settled() { return settled; }
}  // namespace air
