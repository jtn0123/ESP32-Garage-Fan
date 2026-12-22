#pragma once
// Is the NOx index worth acting on yet?
//
// The SGP41's NOx reading climbs by itself after every power-up. Measured on
// 2026-12-21 across two restarts with nothing running in the garage: index 2 at
// five minutes, 7 at ten, a peak of 8 at fifteen, then back to 2 at about
// forty. The exhaust trigger engages at 5, so an update would have started the
// fan every time. Time alone is not the test either: a colder sensor may take
// longer, so the index must also have come back to normal once.
//
// Pure header (no Arduino includes) so the native test env compiles it.

#include <cstdint>

namespace sensors {

/** The index is this in clean air. 1 is Sensirion's "typical"; 2 is its dither. */
inline constexpr int32_t kNoxNormal = 2;

class NoxSettle {
 public:
  static constexpr uint32_t kWarmupMs = 45UL * 60 * 1000;

  /** The sensor lost power, or may have: start over. */
  void reset() { started_ = done_ = false; }

  /** One reading. 0 is the algorithm's own blackout, not a normal one. */
  void feed(int32_t index, uint32_t now_ms) {
    if (!started_) {
      started_ = true;
      since_ms_ = now_ms;
    }
    if (now_ms - since_ms_ >= kWarmupMs && index > 0 && index <= kNoxNormal)
      done_ = true;
  }

  bool done() const { return done_; }

 private:
  bool started_ = false;
  bool done_ = false;
  uint32_t since_ms_ = 0;
};

}  // namespace sensors
