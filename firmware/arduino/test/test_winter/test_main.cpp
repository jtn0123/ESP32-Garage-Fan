// Winter mode's stored memory (fan/winter.h).
#include <unity.h>

#include <initializer_list>

#include "fan/winter.h"

void setUp() {}
void tearDown() {}

static void test_every_setup_survives_the_trip() {
  for (int bits = 0; bits < 8; ++bits) {
    for (int speed = 0; speed <= 12; ++speed) {
      fan::Winter w;
      w.on = true;
      w.auto_on = bits & 1;
      w.floor_on = bits & 2;
      w.start_on = bits & 4;
      w.speed = speed;
      const fan::Winter back = fan::winter_unpack(fan::winter_pack(w));
      TEST_ASSERT_TRUE(back.on);
      TEST_ASSERT_EQUAL(w.auto_on, back.auto_on);
      TEST_ASSERT_EQUAL(w.floor_on, back.floor_on);
      TEST_ASSERT_EQUAL(w.start_on, back.start_on);
      TEST_ASSERT_EQUAL(speed, back.speed);
    }
  }
}

static void test_off_is_zero() {
  fan::Winter w;
  w.auto_on = true;
  w.speed = 9;
  TEST_ASSERT_EQUAL(0, fan::winter_pack(w));
  TEST_ASSERT_FALSE(fan::winter_unpack(0).on);
}

static void test_no_real_speed_goes_back_to_off() {
  fan::Winter w;
  w.on = true;
  for (int speed : {-2, -1, 13}) {
    w.speed = speed;
    const fan::Winter back = fan::winter_unpack(fan::winter_pack(w));
    TEST_ASSERT_TRUE(back.on);
    TEST_ASSERT_EQUAL(0, back.speed);
  }
}

static void test_garbage_reads_as_off() {
  for (int32_t v : {-1, 2, 14, 1 | (13 << 4), INT32_MAX, INT32_MIN})
    TEST_ASSERT_FALSE(fan::winter_unpack(v).on);
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_every_setup_survives_the_trip);
  RUN_TEST(test_off_is_zero);
  RUN_TEST(test_no_real_speed_goes_back_to_off);
  RUN_TEST(test_garbage_reads_as_off);
  return UNITY_END();
}
