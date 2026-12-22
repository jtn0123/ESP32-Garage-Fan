#pragma once
// digitalRead is deliberately not faked: on a pin LEDC owns it logs a warning
// per call, so firmware that goes back to it should fail to build here.
using gpio_num_t = int;
inline int gpio_get_level(gpio_num_t) { return 0; }
