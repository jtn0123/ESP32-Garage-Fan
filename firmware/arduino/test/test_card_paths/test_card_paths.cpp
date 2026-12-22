// The names of the files kept on the card, and which ones a request may ask
// for (storage/card_paths.h).
#include <unity.h>

#include <cstdlib>
#include <initializer_list>

#include "storage/card_paths.h"

using namespace card_paths;

void setUp() {}
void tearDown() {}

static void test_only_real_dates_are_names() {
  TEST_ASSERT_TRUE(month_ok("202612"));
  TEST_ASSERT_TRUE(day_ok("20261231"));
  for (const char* bad : {"", "2026", "202600", "202613", "2026-1", "2026121", "199912"})
    TEST_ASSERT_FALSE_MESSAGE(month_ok(bad), bad);
  for (const char* bad : {"", "202612", "20261200", "20261232", "20261301", "2026121x",
                          "202612311", "../../ab", "2026/231"})
    TEST_ASSERT_FALSE_MESSAGE(day_ok(bad), bad);
}

static void test_archived_log_names() {
  for (const char* good : {"20261221", "20261221-2", "20261221-99"})
    TEST_ASSERT_TRUE_MESSAGE(log_ok(good), good);
  for (const char* bad : {"", "old", "20261221-", "20261221-0", "20261221-02", "20261221-100",
                          "20261221-x", "20261221.log", "20261221/.."})
    TEST_ASSERT_FALSE_MESSAGE(log_ok(bad), bad);
}

static void test_the_longest_names_fit_their_paths() {
  char path[kPathCap];
  day_path(path, "20261221");
  TEST_ASSERT_EQUAL_STRING("/minute/202612/20261221.csv", path);
  month_path(path, "202612");
  TEST_ASSERT_EQUAL_STRING("/climate-202612.csv", path);
  log_path(path, "20261221-99");
  TEST_ASSERT_EQUAL_STRING("/logs/20261221-99.log", path);
}

static void test_a_day_is_the_operators_not_utcs() {
  setenv("TZ", "EST5EDT,M3.2.0,M11.1.0", 1);
  tzset();
  char day[9];
  local_day(day, 1797915600 - 1);  // 23:59:59 on the 21st at home, the 22nd in UTC
  TEST_ASSERT_EQUAL_STRING("20261221", day);
  local_day(day, 1797915600);
  TEST_ASSERT_EQUAL_STRING("20261222", day);
}

static void test_stem_takes_the_name_out_of_a_path() {
  char out[24];
  TEST_ASSERT_TRUE(stem(out, "/minute/202612/20261221.csv", ".csv"));
  TEST_ASSERT_EQUAL_STRING("20261221", out);
  TEST_ASSERT_TRUE(stem(out, "CLIMATE-202612.CSV", ".csv"));
  TEST_ASSERT_EQUAL_STRING("CLIMATE-202612", out);
  TEST_ASSERT_TRUE(stem(out, "/minute/202612", ""));
  TEST_ASSERT_EQUAL_STRING("202612", out);
  TEST_ASSERT_FALSE(stem(out, "/logs/20261221.txt", ".log"));
  TEST_ASSERT_FALSE(stem(out, "/.log", ".log"));
  TEST_ASSERT_FALSE(stem(out, "/a-name-much-longer-than-any-of-ours.log", ".log"));
  TEST_ASSERT_EQUAL_STRING("", out);
}

int main(int, char**) {
  UNITY_BEGIN();
  RUN_TEST(test_only_real_dates_are_names);
  RUN_TEST(test_archived_log_names);
  RUN_TEST(test_the_longest_names_fit_their_paths);
  RUN_TEST(test_a_day_is_the_operators_not_utcs);
  RUN_TEST(test_stem_takes_the_name_out_of_a_path);
  return UNITY_END();
}
