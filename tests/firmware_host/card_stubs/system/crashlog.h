#pragma once
#include <cstdint>
namespace crashlog {
inline constexpr uint32_t kSdSentinelMagic = 1;
inline uint32_t rtc_sd_sentinel = 0;
}  // namespace crashlog
#define CRUMB(x) (void)(x)
#define CRUMB_CLEAR() (void)0
