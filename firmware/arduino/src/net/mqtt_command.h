#pragma once
// What an MQTT message on the command topic means: ignore it, or drive a
// speed, and whether a human sent it. Pure header (native_mqtt_command) so
// the rule that decides if auto mode lets go can be tested without a broker.
//
// The device subscribes to the same retained topic it publishes to, so three
// different things arrive through one door: a person's command, our own last
// publish coming back round, and the broker replaying its memory at connect.
// Only the first may switch auto off.
#include <cstdint>
#include <cstdlib>
#include <cstring>

namespace mqtt_command {

constexpr int kMaxSpeed = 12;

/**
 * The speeds we published to the topic and have not yet seen return, oldest
 * first. A list, because two changes can go out before the first comes back:
 * remembering only the newest made the older one look like a person's command,
 * which put the fan back a step and switched auto off.
 */
class Echoes {
 public:
  enum class Match { kNone, kOlder, kNewest };

  void sent(int speed) {
    if (n_ == kMax)
      drop(1);
    speeds_[n_++] = speed;
  }
  void clear() { n_ = 0; }

  /** The broker keeps our order, so anything before a match was lost. */
  Match returned(int speed) {
    for (int i = 0; i < n_; i++) {
      if (speeds_[i] != speed)
        continue;
      drop(i + 1);
      return n_ ? Match::kOlder : Match::kNewest;
    }
    return Match::kNone;
  }

 private:
  static constexpr int kMax = 4;
  void drop(int count) {
    n_ -= count;
    memmove(speeds_, speeds_ + count, static_cast<size_t>(n_) * sizeof(speeds_[0]));
  }
  int speeds_[kMax] = {};
  int n_ = 0;
};

struct Command {
  bool accept;  // false: not a speed command, change nothing
  int speed;
  bool manual;  // a human acted, so auto mode lets go
};

/**
 * An echo that a later publish has overtaken is ignored: obeying it would undo
 * the newer speed. `now` and `up_ms` are millis(); the subtraction is unsigned,
 * so it stays right across the 49.7-day wrap.
 */
inline Command decide(const char* topic, const char* set_topic, const uint8_t* payload,
                      unsigned int len, Echoes* echoes, uint32_t now, uint32_t up_ms,
                      uint32_t grace_ms) {
  constexpr Command kIgnore{false, 0, false};
  if (strcmp(topic, set_topic) != 0 || len == 0 || len > 2)
    return kIgnore;
  char buf[3];
  memcpy(buf, payload, len);
  buf[len] = '\0';
  char* end = nullptr;
  const long v = strtol(buf, &end, 10);
  if (end == buf || *end != '\0' || v < 0 || v > kMaxSpeed)
    return kIgnore;
  const int speed = static_cast<int>(v);
  const Echoes::Match echo = echoes->returned(speed);
  if (echo == Echoes::Match::kOlder)
    return kIgnore;
  return {true, speed, echo == Echoes::Match::kNone && now - up_ms > grace_ms};
}

}  // namespace mqtt_command
