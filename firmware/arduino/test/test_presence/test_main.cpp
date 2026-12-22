// Copyright 2026 Justin
// Native tests for sensors/presence.h -- a sensor that drops out must come
// back on its own, not at the next reboot.
#include <unity.h>

#include "sensors/presence.h"

using sensors::Presence;

void setUp() {}
void tearDown() {}

static void test_ten_misses_take_it_down_once() {
  Presence p;
  TEST_ASSERT_TRUE(p.probed(true, 0));
  for (int i = 0; i < 9; ++i) TEST_ASSERT_FALSE(p.miss(1000));
  TEST_ASSERT_TRUE(p.up());
  TEST_ASSERT_TRUE(p.miss(1000));
  TEST_ASSERT_FALSE(p.up());
  TEST_ASSERT_FALSE(p.miss(1000));  // one log line per outage, not one a second
}

static void test_a_hit_forgives_earlier_misses() {
  Presence p;
  p.probed(true, 0);
  for (int round = 0; round < 5; ++round) {
    for (int i = 0; i < 9; ++i) TEST_ASSERT_FALSE(p.miss(0));
    p.hit();
  }
  TEST_ASSERT_TRUE(p.up());
}

static void test_retries_once_a_minute_until_it_answers() {
  Presence p;
  p.probed(true, 0);
  for (int i = 0; i < 10; ++i) p.miss(5000);
  TEST_ASSERT_FALSE(p.due(5000));
  TEST_ASSERT_FALSE(p.due(64999));
  TEST_ASSERT_TRUE(p.due(65000));
  TEST_ASSERT_FALSE(p.probed(false, 65000));
  TEST_ASSERT_FALSE(p.due(65001));
  TEST_ASSERT_TRUE(p.due(125000));
  TEST_ASSERT_TRUE(p.probed(true, 125000));
  TEST_ASSERT_TRUE(p.up());
  TEST_ASSERT_FALSE(p.due(999999));  // present: nothing to look for
}

static void test_recovery_starts_with_a_full_allowance() {
  Presence p;
  p.probed(true, 0);
  for (int i = 0; i < 10; ++i) p.miss(0);
  p.probed(true, 60000);
  for (int i = 0; i < 9; ++i) TEST_ASSERT_FALSE(p.miss(60000));
  TEST_ASSERT_TRUE(p.up());
}

static void test_absent_at_boot_is_still_looked_for() {
  Presence p;
  TEST_ASSERT_FALSE(p.probed(false, 100));
  TEST_ASSERT_FALSE(p.up());
  TEST_ASSERT_TRUE(p.due(60100));
}

static void test_retry_survives_the_millis_wrap() {
  Presence p;
  const uint32_t t = 0xFFFFFFFFu - 1000;
  p.probed(false, t);
  TEST_ASSERT_FALSE(p.due(10));
  TEST_ASSERT_TRUE(p.due(t + 60000));
}

int main(int, char**) {
  UNITY_BEGIN();
  RUN_TEST(test_ten_misses_take_it_down_once);
  RUN_TEST(test_a_hit_forgives_earlier_misses);
  RUN_TEST(test_retries_once_a_minute_until_it_answers);
  RUN_TEST(test_recovery_starts_with_a_full_allowance);
  RUN_TEST(test_absent_at_boot_is_still_looked_for);
  RUN_TEST(test_retry_survives_the_millis_wrap);
  return UNITY_END();
}
