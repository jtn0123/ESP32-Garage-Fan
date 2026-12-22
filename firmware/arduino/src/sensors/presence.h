#pragma once
// Is a plug-in sensor there? Ten straight misses mean the cable came off;
// after that it is looked for once a minute until it answers again. Pure
// header (native_presence), so the "comes back by itself" half is testable.
//
// Before this, a sensor marked down stayed down until the next reboot: one
// loose connector and auto mode held its last speed for good.
#include <cstdint>

namespace sensors {

class Presence {
 public:
  static constexpr uint8_t kMaxMisses = 10;  // at the 1 Hz tick: ten seconds
  static constexpr uint32_t kRetryMs = 60 * 1000;

  bool up() const { return up_; }

  /** Record a probe's answer. True when it brought a missing sensor back. */
  bool probed(bool answered, uint32_t now) {
    const bool back = answered && !up_;
    up_ = answered;
    misses_ = 0;
    probed_ms_ = now;
    return back;
  }

  void hit() { misses_ = 0; }

  /** Record a failed read. True only for the miss that takes it down. */
  bool miss(uint32_t now) {
    if (!up_ || ++misses_ < kMaxMisses)
      return false;
    probed(false, now);
    return true;
  }

  /** Down, and a minute since anybody last looked. */
  bool due(uint32_t now) const { return !up_ && now - probed_ms_ >= kRetryMs; }

 private:
  bool up_ = false;
  uint8_t misses_ = 0;
  uint32_t probed_ms_ = 0;
};

}  // namespace sensors
