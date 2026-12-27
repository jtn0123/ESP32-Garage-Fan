#pragma once

// Both the controller and the analyzer replay drive the spare pin HIGH.
// On the custom S3 board that pin is PWM. Never reuse either pin map there.
#if defined(ARDUINO_ARCH_ESP32)
#include <sdkconfig.h>
#endif

#if defined(CONFIG_IDF_TARGET_ESP32S3) || defined(ARDUINO_ESP32S3_DEV) || \
    (defined(ARDUINO_ARCH_ESP32) && !defined(CONFIG_IDF_TARGET_ESP32S2))
#error "Feather S2 firmware cannot drive this target. Use a qualified board-specific port."
#endif
