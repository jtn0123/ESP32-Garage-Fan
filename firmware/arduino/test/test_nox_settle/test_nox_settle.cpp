// When the NOx index can be believed after a power-up (sensors/nox_settle.h).
#include <unity.h>

#include "sensors/nox_settle.h"

using sensors::NoxSettle;

void setUp() {}
void tearDown() {}

static constexpr uint32_t kMinute = 60000;

/** What the garage's own sensor did after both restarts on 2026-12-21. */
static int32_t hump(uint32_t minute) {
  if (minute < 1) return 0;
  if (minute < 8) return 2;
  if (minute < 13) return 7;
  if (minute < 20) return 8;
  if (minute < 28) return 5;
  if (minute < 33) return 4;
  if (minute < 38) return 3;
  return 2;
}

static void test_the_climb_after_a_restart_is_never_believed() {
  NoxSettle s;
  for (uint32_t t = 0; t < 45; t++) {
    s.feed(hump(t), t * kMinute);
    TEST_ASSERT_FALSE(s.done());
  }
  s.feed(2, 45 * kMinute);
  TEST_ASSERT_TRUE(s.done());
}

static void test_time_alone_is_not_enough() {
  // A slower sensor, or a car running at the 45th minute: wait for clean air.
  NoxSettle s;
  for (uint32_t t = 0; t < 70; t++) s.feed(4, t * kMinute);
  TEST_ASSERT_FALSE(s.done());
  s.feed(0, 70 * kMinute);  // the algorithm's blackout is not clean air
  TEST_ASSERT_FALSE(s.done());
  s.feed(1, 71 * kMinute);
  TEST_ASSERT_TRUE(s.done());
}

static void test_a_real_spike_afterwards_stays_believed() {
  NoxSettle s;
  s.feed(1, 0);
  s.feed(1, 45 * kMinute);
  s.feed(9, 46 * kMinute);
  TEST_ASSERT_TRUE(s.done());
}

static void test_a_replugged_sensor_starts_over() {
  NoxSettle s;
  s.feed(1, 0);
  s.feed(1, 45 * kMinute);
  s.reset();
  TEST_ASSERT_FALSE(s.done());
  s.feed(1, 100 * kMinute);
  TEST_ASSERT_FALSE(s.done());
  s.feed(1, 145 * kMinute);
  TEST_ASSERT_TRUE(s.done());
}

static void test_the_clock_wrapping_does_not_matter() {
  NoxSettle s;
  const uint32_t start = UINT32_MAX - 10 * kMinute;
  s.feed(1, start);
  s.feed(1, start + 44 * kMinute);
  TEST_ASSERT_FALSE(s.done());
  s.feed(1, start + 45 * kMinute);
  TEST_ASSERT_TRUE(s.done());
}

int main(int, char**) {
  UNITY_BEGIN();
  RUN_TEST(test_the_climb_after_a_restart_is_never_believed);
  RUN_TEST(test_time_alone_is_not_enough);
  RUN_TEST(test_a_real_spike_afterwards_stays_believed);
  RUN_TEST(test_a_replugged_sensor_starts_over);
  RUN_TEST(test_the_clock_wrapping_does_not_matter);
  return UNITY_END();
}
