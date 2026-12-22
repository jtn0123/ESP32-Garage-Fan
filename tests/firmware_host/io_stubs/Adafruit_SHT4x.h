#pragma once
#include <cassert>
#include "Wire.h"
struct sensors_event_t {
  float temperature, relative_humidity;
};
enum { SHT4X_HIGH_PRECISION, SHT4X_NO_HEATER };
inline float sht_temp_c = 20;
inline bool sht_flaky = false;  // acknowledges its address, then nothing else
class Adafruit_SHT4x {
 public:
  // As the library does it (1.0.5): free the old sensor objects, then return
  // early WITHOUT clearing the pointers when the chip does not answer. The
  // next begin() frees them again, which on the board is heap corruption.
  bool begin(TwoWire*) {
    assert(objects_ != kDangling && "begin() after a failed begin(): double free");
    if (objects_ == kLive)
      objects_ = kDangling;
    if (!sht_plugged || sht_flaky)
      return false;
    objects_ = kLive;
    return true;
  }
  bool reset() { return sht_plugged && !sht_flaky; }
  void setPrecision(int) {}
  void setHeater(int) {}
  bool getEvent(sensors_event_t* h, sensors_event_t* t) {
    h->relative_humidity = 50;
    t->temperature = sht_temp_c;
    return sht_plugged && !sht_flaky;
  }

 private:
  enum { kNone, kLive, kDangling } objects_ = kNone;
};
