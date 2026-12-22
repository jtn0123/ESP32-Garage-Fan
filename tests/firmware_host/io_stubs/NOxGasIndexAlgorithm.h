#pragma once
#include <cstdint>
inline int32_t nox_reads = 1;
struct NOxGasIndexAlgorithm {
  int32_t process(int32_t) { return nox_reads; }
};
