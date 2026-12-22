#pragma once
#include "Wire.h"
inline int sgp_conditionings = 0;
class SensirionI2CSgp41 {
 public:
  void begin(TwoWire&) {}
  uint16_t executeSelfTest(uint16_t& result) {
    result = 0xD400;
    return sgp_plugged ? 0 : 1;
  }
  uint16_t executeConditioning(uint16_t, uint16_t, uint16_t& voc) {
    voc = 1;
    sgp_conditionings += sgp_plugged;
    return sgp_plugged ? 0 : 1;
  }
  uint16_t measureRawSignals(uint16_t, uint16_t, uint16_t& voc, uint16_t& nox) {
    voc = 30000;
    nox = 15000;
    return sgp_plugged ? 0 : 1;
  }
};
