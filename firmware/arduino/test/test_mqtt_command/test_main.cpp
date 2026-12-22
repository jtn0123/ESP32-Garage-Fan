// Copyright 2026 Justin
// Native tests for net/mqtt_command.h -- which MQTT messages move the fan,
// and which of those count as a human switching auto mode off.
#include <unity.h>

#include <cstring>
#include <initializer_list>

#include "net/mqtt_command.h"

using mqtt_command::Command;
using mqtt_command::decide;
using mqtt_command::kNoEcho;

namespace {
constexpr const char* kSet = "garage/fan/set";
constexpr uint32_t kGrace = 10000;
constexpr uint32_t kUp = 5000;
constexpr uint32_t kLater = kUp + kGrace + 1;  // first instant past the window

Command send(const char* payload, int echoed = kNoEcho, uint32_t now = kLater,
             const char* topic = kSet, uint32_t up = kUp) {
  return decide(topic, kSet, reinterpret_cast<const uint8_t*>(payload),
                static_cast<unsigned int>(strlen(payload)), echoed, now, up, kGrace);
}
}  // namespace

void setUp() {}
void tearDown() {}

static void test_every_speed_is_a_manual_command() {
  const char* names[] = {"0", "1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "11", "12"};
  for (int s = 0; s <= 12; ++s) {
    const Command c = send(names[s]);
    TEST_ASSERT_TRUE(c.accept);
    TEST_ASSERT_EQUAL(s, c.speed);
    TEST_ASSERT_TRUE(c.manual);
  }
}

static void test_own_echo_is_not_manual() {
  // 2026-08-09: auto read its own publish as a human and switched itself off.
  const Command c = send("7", 7);
  TEST_ASSERT_TRUE(c.accept);
  TEST_ASSERT_EQUAL(7, c.speed);
  TEST_ASSERT_FALSE(c.manual);
}

static void test_same_speed_without_a_pending_echo_is_manual() {
  // Asking for the speed it already runs at is still a human taking over.
  TEST_ASSERT_TRUE(send("7", kNoEcho).manual);
}

static void test_different_speed_while_an_echo_is_pending_is_manual() {
  const Command c = send("3", 7);
  TEST_ASSERT_EQUAL(3, c.speed);
  TEST_ASSERT_TRUE(c.manual);
}

static void test_grace_window_is_not_manual() {
  TEST_ASSERT_FALSE(send("4", kNoEcho, kUp).manual);
  TEST_ASSERT_FALSE(send("4", kNoEcho, kUp + kGrace).manual);
  TEST_ASSERT_TRUE(send("4", kNoEcho, kUp + kGrace + 1).manual);
  TEST_ASSERT_TRUE(send("4", kNoEcho, kUp).accept);  // still obeyed
}

static void test_grace_survives_the_millis_wrap() {
  const uint32_t up = 0xFFFFFFFFu - 1000;
  TEST_ASSERT_FALSE(send("4", kNoEcho, 500, kSet, up).manual);  // 1.5 s after
  TEST_ASSERT_TRUE(send("4", kNoEcho, kGrace, kSet, up).manual);
}

static void test_bad_payloads_are_ignored() {
  for (const char* p : {"", "13", "99", "-1", "1x", "x", "on", "1.", "100", "007", "12 "})
    TEST_ASSERT_FALSE_MESSAGE(send(p).accept, p);
}

static void test_other_topics_are_ignored() {
  for (const char* t : {"garage/fan/state", "garage/fan/set/", "garage/fan", ""})
    TEST_ASSERT_FALSE_MESSAGE(send("5", kNoEcho, kLater, t).accept, t);
}

static void test_payload_is_not_read_past_its_length() {
  // MQTT payloads carry no terminator; the bytes after `len` are not ours.
  const uint8_t raw[] = {'1', '2', '9', '9'};
  const Command c = decide(kSet, kSet, raw, 2, kNoEcho, kLater, kUp, kGrace);
  TEST_ASSERT_TRUE(c.accept);
  TEST_ASSERT_EQUAL(12, c.speed);
}

int main(int, char**) {
  UNITY_BEGIN();
  RUN_TEST(test_every_speed_is_a_manual_command);
  RUN_TEST(test_own_echo_is_not_manual);
  RUN_TEST(test_same_speed_without_a_pending_echo_is_manual);
  RUN_TEST(test_different_speed_while_an_echo_is_pending_is_manual);
  RUN_TEST(test_grace_window_is_not_manual);
  RUN_TEST(test_grace_survives_the_millis_wrap);
  RUN_TEST(test_bad_payloads_are_ignored);
  RUN_TEST(test_other_topics_are_ignored);
  RUN_TEST(test_payload_is_not_read_past_its_length);
  return UNITY_END();
}
