// Copyright 2026 Justin
// Native tests for net/ha_url.h -- the address the watt-meter poll dials.
#include <unity.h>

#include <initializer_list>
#include <string>

#include "net/ha_url.h"

using ha_url::Endpoint;
using ha_url::parse;

void setUp() {}
void tearDown() {}

static void expect(const char* url, const char* host, uint16_t port) {
  Endpoint e{};
  TEST_ASSERT_TRUE_MESSAGE(parse(url, &e), url);
  TEST_ASSERT_EQUAL_STRING(host, e.host);
  TEST_ASSERT_EQUAL(port, e.port);
}

static void test_usable_addresses() {
  expect("http://192.0.2.10:8123", "192.0.2.10", 8123);
  expect("http://192.0.2.10:8123/", "192.0.2.10", 8123);
  expect("http://ha.example", "ha.example", 8123);
  expect("http://home-assistant:80", "home-assistant", 80);
  expect("http://ha:65535", "ha", 65535);
}

static void test_refused_addresses() {
  Endpoint e{};
  for (const char* url : {"", "http://", "https://ha.example:8123", "192.0.2.10:8123",
                          "http://ha:0", "http://ha:", "http://ha:65536", "http://ha:99999999999",
                          "http://ha:80x", "http://ha/lovelace", "http://user@ha",
                          "http://ha example", "http://ha\r\nX: y", "http://:8123"})
    TEST_ASSERT_FALSE_MESSAGE(parse(url, &e), url);
  TEST_ASSERT_FALSE(parse(nullptr, &e));
}

static void test_host_length_is_bounded() {
  Endpoint e{};
  TEST_ASSERT_TRUE(parse(("http://" + std::string(63, 'a')).c_str(), &e));
  TEST_ASSERT_FALSE(parse(("http://" + std::string(64, 'a')).c_str(), &e));
}

int main(int, char**) {
  UNITY_BEGIN();
  RUN_TEST(test_usable_addresses);
  RUN_TEST(test_refused_addresses);
  RUN_TEST(test_host_length_is_bounded);
  return UNITY_END();
}
