// One minute folded into one CSV row (storage/minute_row.h).
#include <unity.h>

#include <algorithm>
#include <string>

#include "storage/minute_row.h"

using minute_row::Minute;
using minute_row::Second;

void setUp() {}
void tearDown() {}

static std::string row(const Minute& m) {
  char buf[224];
  const size_t n = m.render(buf, sizeof(buf));
  return std::string(buf, n);
}

static void test_average_lowest_and_highest() {
  Minute m;
  m.start(29964480);
  for (float w : {4.0f, 4.0f, 46.0f}) {
    Second s;
    s.temp_c = 20;
    s.watts = w;
    s.speed = 9;
    s.why = "vent";
    m.add(s);
  }
  TEST_ASSERT_EQUAL_STRING("1797868800,3,20.00,20.00,20.00,,,,,,,,,,18.0,4.0,46.0,,,,9,vent\n",
                           row(m).c_str());
}

static void test_a_missing_reading_is_blank_and_does_not_pull_the_average() {
  Minute m;
  m.start(1);
  Second s;
  s.nox = 8;
  m.add(s);
  s.nox = NAN;
  m.add(s);
  TEST_ASSERT_EQUAL_STRING("60,2,,,,,,,,,,8,8,8,,,,,,,0,\n", row(m).c_str());
}

static void test_the_last_second_names_the_speed_and_why() {
  Minute m;
  m.start(1);
  Second s;
  s.why = "rest";
  m.add(s);
  s.speed = 1;
  s.why = "nox";
  s.outside_f = 31.25f;
  m.add(s);
  TEST_ASSERT_EQUAL_STRING("60,2,,,,,,,,,,,,,,,,,,31.2,1,nox\n", row(m).c_str());
}

static void test_every_row_has_the_headers_columns() {
  Minute m;
  m.start(1);
  m.add(Second{});
  const std::string header = minute_row::kHeader;
  const std::string r = row(m);
  TEST_ASSERT_EQUAL(std::count(header.begin(), header.end(), ','),
                    std::count(r.begin(), r.end(), ','));
}

static void test_the_longest_row_fits_the_buffer_the_writer_uses() {
  Second s;
  s.temp_c = s.outside_f = -100.55f;
  s.rh = 100;
  s.voc = s.nox = 500;
  s.voc_raw = s.nox_raw = 65535;
  s.watts = 99999.9f;
  s.speed = -2;
  s.why = "floor";
  Minute m;
  m.start(29964480);
  for (int i = 0; i < 61; i++) m.add(s);
  TEST_ASSERT_GREATER_THAN(100, row(m).size());
}

static void test_a_row_that_does_not_fit_is_not_written_at_all() {
  Minute m;
  m.start(1);
  m.add(Second{});
  char small[20];
  TEST_ASSERT_EQUAL(0, m.render(small, sizeof(small)));
}

static void test_starting_again_forgets_the_last_minute() {
  Minute m;
  TEST_ASSERT_TRUE(m.empty());
  m.start(1);
  Second s;
  s.temp_c = 99;
  m.add(s);
  TEST_ASSERT_FALSE(m.empty());
  m.start(2);
  TEST_ASSERT_TRUE(m.empty());
  s.temp_c = 1;
  m.add(s);
  TEST_ASSERT_EQUAL_STRING("120,1,1.00,1.00,1.00,,,,,,,,,,,,,,,,0,\n", row(m).c_str());
}

int main(int, char**) {
  UNITY_BEGIN();
  RUN_TEST(test_average_lowest_and_highest);
  RUN_TEST(test_a_missing_reading_is_blank_and_does_not_pull_the_average);
  RUN_TEST(test_the_last_second_names_the_speed_and_why);
  RUN_TEST(test_every_row_has_the_headers_columns);
  RUN_TEST(test_the_longest_row_fits_the_buffer_the_writer_uses);
  RUN_TEST(test_a_row_that_does_not_fit_is_not_written_at_all);
  RUN_TEST(test_starting_again_forgets_the_last_minute);
  return UNITY_END();
}
