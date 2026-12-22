#pragma once
#include "../stubs/config.h"
// The board calls sdcard.cpp makes; none of them matters to what is tested.
constexpr int SD_CS_PIN = 1, SRAM_CS_PIN = 2, EPD_CS_PIN = 3, OUTPUT = 1, HIGH = 1;
constexpr int MALLOC_CAP_8BIT = 1;
inline void pinMode(int, int) {}
inline void digitalWrite(int, int) {}
inline uint32_t heap_caps_get_largest_free_block(int) { return 64 * 1024; }
struct EspStub {
  uint32_t getFreeHeap() { return 64 * 1024; }
};
inline EspStub ESP;
