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

constexpr int kNoEcho = -1;  // no publish of ours is awaiting its round trip
constexpr int kMaxSpeed = 12;

struct Command {
  bool accept;  // false: not a speed command, change nothing
  int speed;
  bool manual;  // a human acted, so auto mode lets go
};

/**
 * `echoed` is the speed we last published to the topic and have not yet seen
 * return, or kNoEcho. `now` and `up_ms` are millis(); the subtraction is
 * unsigned, so it stays right across the 49.7-day wrap.
 */
inline Command decide(const char* topic, const char* set_topic, const uint8_t* payload,
                      unsigned int len, int echoed, uint32_t now, uint32_t up_ms,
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
  return {true, speed, speed != echoed && now - up_ms > grace_ms};
}

}  // namespace mqtt_command
