#pragma once
// One shared definition of "do we know what time it is yet".
//
// SNTP start is fired in setup() but sync lands whenever the network allows;
// until then time(nullptr) counts up from the epoch. Anything stamping samples
// or judging staleness must gate on this rather than trusting a 1970 clock.
// The constant is simply "well after this firmware was written".

#include <cstdint>
#include <ctime>

#include "esp_timer.h"

// Any epoch below this is a clock that has not synced (the value is simply
// "well after this firmware was written"). Shared so the MQTT layer's bridge
// timestamp sanity check cannot drift from the local clock's.
inline constexpr time_t kEpochSanityFloor = 1700000000;

/** Seconds since boot. Not millis() / 1000, which falls back to 0 on day 49. */
inline uint32_t uptime_s() { return static_cast<uint32_t>(esp_timer_get_time() / 1000000); }

inline bool time_synced() { return time(nullptr) > kEpochSanityFloor; }
