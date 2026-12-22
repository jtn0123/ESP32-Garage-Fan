#pragma once
#include <cstdint>
// The sensor cable: which chips would acknowledge their address right now.
inline bool sht_plugged = false, sgp_plugged = false;
class TwoWire {
 public:
  void beginTransmission(uint8_t addr) { addr_ = addr; }
  uint8_t endTransmission() {
    return (addr_ == 0x44 && sht_plugged) || (addr_ == 0x59 && sgp_plugged) ? 0 : 2;
  }

 private:
  uint8_t addr_ = 0;
};
inline TwoWire Wire;
