// Copyright 2026 Justin
// Native tests for net/mqtt_command.h -- which MQTT messages move the fan,
// and which of those count as a human switching auto mode off.
#include <unity.h>

#include <cstring>
#include <initializer_list>

#include "net/mqtt_command.h"

using mqtt_command::Command;
using mqtt_command::decide;
using mqtt_command::Echoes;

namespace {
constexpr int kNoEcho = -1;
constexpr const char* kSet = "garage/fan/set";
constexpr uint32_t kGrace = 10000;
constexpr uint32_t kUp = 5000;
constexpr uint32_t kLater = kUp + kGrace + 1;  // first instant past the window

Command send(const char* payload, int echoed = kNoEcho, uint32_t now = kLater,
             const char* topic = kSet, uint32_t up = kUp) {
  Echoes echoes;
  if (echoed != kNoEcho)
    echoes.sent(echoed);
  return decide(topic, kSet, reinterpret_cast<const uint8_t*>(payload),
                static_cast<unsigned int>(strlen(payload)), &echoes, now, up, kGrace);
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
  Echoes echoes;
  const Command c = decide(kSet, kSet, raw, 2, &echoes, kLater, kUp, kGrace);
  TEST_ASSERT_TRUE(c.accept);
  TEST_ASSERT_EQUAL(12, c.speed);
}

static void test_an_overtaken_echo_is_ignored() {
  Echoes echoes;
  for (int s : {5, 4, 5})
    echoes.sent(s);
  auto arrives = [&](const char* p) {
    return decide(kSet, kSet, reinterpret_cast<const uint8_t*>(p), 1, &echoes, kLater, kUp, kGrace);
  };
  TEST_ASSERT_FALSE(arrives("5").accept);  // the first 5, not the last
  TEST_ASSERT_FALSE(arrives("4").accept);
  const Command last = arrives("5");
  TEST_ASSERT_TRUE(last.accept);
  TEST_ASSERT_FALSE(last.manual);
  TEST_ASSERT_TRUE(arrives("5").manual);  // nothing pending: a person
}

static void test_a_lost_echo_does_not_linger() {
  Echoes echoes;
  echoes.sent(5);
  echoes.sent(4);
  TEST_ASSERT_TRUE(echoes.returned(4) == Echoes::Match::kNewest);  // 5 never came
  TEST_ASSERT_TRUE(echoes.returned(5) == Echoes::Match::kNone);
  for (int s = 0; s <= 6; ++s)  // more than it holds: the oldest go
    echoes.sent(s);
  TEST_ASSERT_TRUE(echoes.returned(2) == Echoes::Match::kNone);
  TEST_ASSERT_TRUE(echoes.returned(3) == Echoes::Match::kOlder);
  TEST_ASSERT_TRUE(echoes.returned(6) == Echoes::Match::kNewest);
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
  RUN_TEST(test_an_overtaken_echo_is_ignored);
  RUN_TEST(test_a_lost_echo_does_not_linger);
  return UNITY_END();
}
