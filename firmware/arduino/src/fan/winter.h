#pragma once
// Winter mode's memory: what to put back when the button is switched off.
//
// Winter mode is auto with both absolute limits (auto_logic.h) switched on at
// once. Switching it on would otherwise lose how the fan was set up before, so
// that is kept here and stored with the mode itself as ONE NVS integer: a
// power cut can leave the mode on or off, never on with nothing to go back to.
//
// Pure header (no Arduino includes) so the native test env compiles it.

#include <cstdint>

namespace fan {

struct Winter {
  bool on = false;
  // The setup to go back to.
  bool auto_on = false;
  bool floor_on = false;
  bool start_on = false;
  int speed = 0;  // 0..12, used only when it was in manual
};

/** Zero whenever the mode is off, which is also what a board without it reads. */
inline int32_t winter_pack(const Winter& w) {
  if (!w.on)
    return 0;
  // A raw calibration duty or a failed output has no speed to go back to.
  const int speed = w.speed >= 0 && w.speed <= 12 ? w.speed : 0;
  return 1 | (w.auto_on ? 2 : 0) | (w.floor_on ? 4 : 0) | (w.start_on ? 8 : 0) | (speed << 4);
}

/** Anything winter_pack could not have written reads as off. */
inline Winter winter_unpack(int32_t v) {
  Winter w;
  if (v < 0 || !(v & 1) || (v >> 4) > 12)
    return w;
  w.on = true;
  w.auto_on = v & 2;
  w.floor_on = v & 4;
  w.start_on = v & 8;
  w.speed = static_cast<int>(v >> 4);
  return w;
}

}  // namespace fan
