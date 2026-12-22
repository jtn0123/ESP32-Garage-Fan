// Run production handlers and control logic against fallible transport/storage/drivers.
#include <cassert>
#include <cstring>
#include <cstdio>
#include <string>
#include <utility>
#include "config.h"
#include "net/creds.h"
#include "net/admin_token.h"
#include "net/web_controls.h"
#include "net/web_provision.h"
#include "fan/control.h"
#include "fan/gas_boost.h"
#include "sensors/air.h"
#include "sensors/climate.h"
#include "system/odometer.h"
static WebServer http;
static int announces = 0;
static void state() { http.send(200, "application/json", "{}"); }
static void push() { ++announces; }
static void notify(int, bool) { ++announces; }
/** POST /api/config with one setting, the way the console sends it. */
static int config(const char* name, const char* value) {
  http.args.clear();
  http.args[name] = value;
  http.request("/api/config");
  return http.status;
}
int main(int argc, char** argv) {
  assert(argc == 2);
  const std::string test = argv[1];
  Preferences prefs;
  char token[40] = "example-update-token";
  creds::restore(&prefs);
  if (test == "actuator-attach")
    attach_ok = false;
  fan::restore(&prefs);
  fan::set_notify(notify);
  web_controls::register_routes(http, &prefs, token, state, push);
  web_provision::register_routes(http, token);
  http.headers["X-Fan-Token"] = token;
  // Older implementations used a query token. Including it here lets the
  // credential/actuator regressions independently reproduce on the old code.
  http.args["token"] = token;
  if (test == "credential-length") {
    http.args["ssid"] = "new-net";
    http.args["mqtt_pass"] = std::string(65, 'x');
    http.request("/api/provision");
    assert(http.status == 400);
    assert(std::strcmp(creds::wifi_ssid(), "old-net") == 0);
    creds::restore(&prefs);
    assert(std::strcmp(creds::wifi_ssid(), "old-net") == 0);
    assert(!restarted);
  } else if (test == "credential-port") {
    http.args["ssid"] = "new-net";
    http.args["mqtt_port"] = "1883junk";
    http.request("/api/provision");
    assert(http.status == 400);
    assert(std::strcmp(creds::wifi_ssid(), "old-net") == 0);
    assert(!restarted);
  } else if (test == "credential-storage") {
    const auto old = prefs.blobs;
    prefs.fail_write = true;
    http.args["ssid"] = "new-net";
    http.request("/api/provision");
    assert(http.status == 503);
    assert(prefs.blobs == old);
    assert(std::strcmp(creds::wifi_ssid(), "old-net") == 0);
    assert(!restarted);
  } else if (test == "credential-success") {
    http.args["ssid"] = "new-net";
    http.args["pass"] = " wifi ";
    http.args["mqtt_pass"] = " mqtt ";
    http.args["mqtt_port"] = "65535";
    http.request("/api/provision");
    assert(http.status == 200 && restarted);
    creds::restore(&prefs);
    assert(std::strcmp(creds::wifi_ssid(), "new-net") == 0);
    assert(std::strcmp(creds::wifi_pass(), " wifi ") == 0);
    assert(std::strcmp(creds::mqtt_pass(), " mqtt ") == 0);
    assert(creds::mqtt_port() == 65535);
  } else if (test == "meter-login") {
    // Stored on its own: the network blob an older image reads is untouched.
    const auto network = prefs.blobs["creds_v1"];
    const std::string token185(185, 'k');
    http.args["ha_url"] = "http://ha.example:8123";
    http.args["ha_token"] = token185;
    http.request("/api/provision");
    assert(http.status == 200 && restarted);
    assert(prefs.blobs["creds_v1"] == network);
    creds::restore(&prefs);
    assert(std::strcmp(creds::ha_url(), "http://ha.example:8123") == 0);
    assert(creds::ha_token() == token185);
    // Changing the address alone keeps the token; clearing it stops the meter.
    http.args.clear();
    http.args["ha_url"] = "";
    http.request("/api/provision");
    assert(http.status == 200 && creds::ha_url()[0] == '\0' && creds::ha_token() == token185);
  } else if (test == "meter-refused") {
    build_ha_url = "http://ha.example";
    build_ha_token = "old";
    creds::restore(&prefs);
    const auto saved = prefs.blobs;
    const std::pair<const char*, std::string> bad[] = {
        {"ha_url", "https://ha.example"},   {"ha_url", "ha.example:8123"},
        {"ha_url", "http://ha:99999"},      {"ha_url", "http://" + std::string(64, 'a')},
        {"ha_token", "two words"},          {"ha_token", "line\r\nX: y"},
        {"ha_token", std::string(257, 'k')}};
    for (const auto& [arg, value] : bad) {
      http.args.clear();
      http.args["ssid"] = "new-net";  // a good field beside a bad one is refused too
      http.args[arg] = value;
      http.request("/api/provision");
      assert(http.status == 400 && http.body.find(arg) != std::string::npos);
      assert(prefs.blobs == saved && std::strcmp(creds::ha_token(), "old") == 0);
    }
    assert(!restarted);
  } else if (test == "meter-storage") {
    // The network write is the second of two; when it fails, neither sticks.
    prefs.fail_key = "creds_v1";
    http.args["ssid"] = "new-net";
    http.args["ha_url"] = "http://ha.example";
    http.args["ha_token"] = "new";
    http.request("/api/provision");
    assert(http.status == 503 && !restarted);
    assert(creds::ha_url()[0] == '\0' && std::strcmp(creds::wifi_ssid(), "old-net") == 0);
    creds::restore(&prefs);
    assert(creds::ha_url()[0] == '\0' && std::strcmp(creds::wifi_ssid(), "old-net") == 0);
  } else if (test == "credential-migration") {
    Preferences legacy;
    legacy.strings["ssid"] = "legacy-net";
    legacy.strings["pass"] = "legacy-pass";
    legacy.numbers["mqtt_port"] = 1884;
    creds::restore(&legacy);
    assert(std::strcmp(creds::wifi_ssid(), "legacy-net") == 0);
    assert(!legacy.blobs["creds_v1"].empty());
    legacy.strings["ssid"] = "stale-net";
    creds::restore(&legacy);
    assert(std::strcmp(creds::wifi_ssid(), "legacy-net") == 0);
  } else if (test == "numeric-speed") {
    for (const char* value : {"junk", "", "3junk", "2.5", "999999999999999999999999", "-1", "13"}) {
      http.args["speed"] = value;
      http.request("/api/set");
      assert(http.status == 400);
      assert(fan::speed() == 0 && announces == 0);
    }
    http.args["speed"] = "12";
    http.request("/api/set");
    assert(http.status == 200 && fan::speed() == 12);
  } else if (test == "numeric-config") {
    for (const char* value : {"nan", "inf", "2.5junk", "", "1e999"}) {
      http.args["max"] = "12";
      http.args["onf"] = value;
      http.request("/api/config");
      assert(http.status == 400);
      assert(fan::auto_max() == 9 && announces == 0);
    }
    http.args.erase("onf");
    http.args["auto"] = "2";
    http.request("/api/config");
    assert(http.status == 400 && fan::auto_max() == 9);
  } else if (test == "limit-config") {
    // The winter limits: both switches and both temperatures land, persist,
    // and a bad value in any one of them changes nothing at all.
    assert(!fan::floor_on() && !fan::start_on());
    http.args["flooron"] = "1";
    http.args["floorf"] = "62.5";
    http.args["starton"] = "1";
    http.args["startf"] = "75";
    http.request("/api/config");
    assert(http.status == 200);
    assert(fan::floor_on() && fan::floor_f() == 62.5f);
    assert(fan::start_on() && fan::start_f() == 75.0f);
    fan::restore(&prefs);  // what a reboot would read back
    assert(fan::floor_on() && fan::floor_f() == 62.5f && fan::start_on());
    for (const char* bad : {"2", "on", ""}) {
      http.args.clear();
      http.headers["X-Fan-Token"] = token;
      http.args["floorf"] = "70";
      http.args["flooron"] = bad;
      http.request("/api/config");
      assert(http.status == 400 && fan::floor_on() && fan::floor_f() == 62.5f);
    }
    for (const char* bad : {"31", "121", "nan"}) {
      http.args.clear();
      http.headers["X-Fan-Token"] = token;
      http.args["flooron"] = "0";
      http.args["startf"] = bad;
      http.request("/api/config");
      assert(http.status == 400 && fan::floor_on() && fan::start_f() == 75.0f);
    }
    // Manual mode has no thermostat, so it claims no limit.
    fan::set_auto(false);
    assert(fan::limit() == nullptr);
  } else if (test == "gas-config") {
    assert(gas_boost::nox_on() == 5 && gas_boost::voc_on() == 250 && gas_boost::speed() == 6);
    assert(config("gasnox", "8") == 200 && config("gasvoc", "300") == 200);
    assert(config("gasspd", "7") == 200 && config("gason", "0") == 200);
    fan::restore(&prefs);  // what a reboot would read back
    assert(gas_boost::nox_on() == 8 && gas_boost::voc_on() == 300);
    assert(gas_boost::speed() == 7 && !gas_boost::on());
    for (const char* bad : {"2", "101", "5junk", ""})
      assert(config("gasnox", bad) == 400 && gas_boost::nox_on() == 8);
    // Below 200 the release point falls under the index's own average.
    assert(config("gasvoc", "199") == 400 && gas_boost::voc_on() == 300);
    assert(config("gasvoc", "200") == 200 && gas_boost::voc_on() == 200);
    prefs.putInt("gasvoc", 125);  // saved by an older version
    fan::restore(&prefs);
    assert(gas_boost::voc_on() == 200);
  } else if (test == "exhaust") {
    // A cold morning: the garage sits at the low limit and the car starts.
    climate::garage_c = 17;
    climate::yard_c = -5;
    config("winter", "1");
    const auto ticks = [](int n) {
      for (int i = 0; i < n; ++i)
        fan::tick_auto();
    };
    air::nox = 9;
    air::settled = false;  // the sensor's own climb after a restart
    ticks(10);
    assert(fan::speed() == 0 && !gas_boost::cause());
    assert(std::strcmp(fan::why(), "floor") == 0);
    air::settled = true;
    ticks(6);
    assert(fan::speed() == 6 && std::strcmp(gas_boost::cause(), "nox") == 0);
    assert(std::strcmp(fan::why(), "nox") == 0);
    air::nox = 1;  // gone within the minute: the 15 are still served
    ticks(24);
    assert(fan::speed() == 6);
    ticks(8);
    assert(fan::speed() == 0 && !gas_boost::cause());
    // The two triggers hold separately: clean air by one does not end the other.
    air::voc = 400;
    air::nox = 9;
    ticks(40);
    air::nox = 1;
    ticks(1);
    assert(std::strcmp(gas_boost::cause(), "voc") == 0 && fan::speed() == 6);
    // Taken over by hand, auto starts over.
    fan::apply(2, "http", true);
    assert(!gas_boost::cause() && std::strcmp(fan::why(), "hand") == 0);
  } else if (test == "winter-manual") {
    // 68 F garage, cold yard, fan left running by hand: the button rests it,
    // and pressing it again puts the hand-set speed back.
    climate::garage_c = 20;
    climate::yard_c = 0;
    fan::apply(6, "http", true);
    assert(config("winter", "1") == 200);
    assert(fan::winter_on() && fan::auto_on() && fan::floor_on() && fan::start_on());
    assert(fan::speed() == 5);  // answered now, not at the next tick
    assert(std::strcmp(fan::limit(), "start") == 0);
    for (int i = 0; i < 20; ++i)
      fan::tick_auto();
    assert(fan::speed() == 0);
    assert(config("winter", "1") == 200);  // twice must not remember itself
    assert(config("winter", "0") == 200);
    assert(!fan::winter_on() && !fan::auto_on() && fan::speed() == 6);
    assert(!fan::floor_on() && !fan::start_on());
    for (const char* bad : {"2", "on", ""})
      assert(config("winter", bad) == 400 && !fan::winter_on());
  } else if (test == "winter-auto") {
    // Auto was already venting at 68 F. The start point never stops a run
    // under way, so winter mode has to begin a fresh one.
    climate::garage_c = 20;
    climate::yard_c = 0;
    fan::set_auto(true);
    for (int i = 0; i < 20; ++i)
      fan::tick_auto();
    assert(fan::speed() == fan::auto_max());
    config("winter", "1");
    for (int i = 0; i < 20; ++i)
      fan::tick_auto();
    assert(fan::speed() == 0);
    // Warm afternoon: it vents from the start point down to the low limit.
    climate::garage_c = 24;
    for (int i = 0; i < 20; ++i)
      fan::tick_auto();
    assert(fan::speed() == fan::auto_max());
    climate::garage_c = 17.7f;
    for (int i = 0; i < 20; ++i)
      fan::tick_auto();
    assert(fan::speed() == 0 && std::strcmp(fan::limit(), "floor") == 0);
    config("winter", "0");
    assert(fan::auto_on() && !fan::floor_on() && !fan::start_on());
  } else if (test == "winter-by-hand") {
    // A speed chosen during winter mode outlives it.
    fan::apply(6, "http", true);
    config("winter", "1");
    fan::apply(4, "http", true);
    assert(fan::winter_on() && !fan::auto_on());
    config("winter", "0");
    assert(!fan::winter_on() && !fan::auto_on() && fan::speed() == 4);
  } else if (test == "auto-starts-over") {
    // Venting from 75 F, taken over by hand, handed back at 68 F: under the
    // start point, so the run from before must not carry on.
    climate::garage_c = 24;
    climate::yard_c = 0;
    config("winter", "1");
    for (int i = 0; i < 20; ++i)
      fan::tick_auto();
    assert(fan::speed() == fan::auto_max());
    const auto by_hand = [] { fan::apply(3, "http", true); };
    const auto switched_off = [] { fan::set_auto(false); };
    for (int way = 0; way < 2; ++way) {
      climate::garage_c = 24;
      fan::set_auto(true);
      for (int i = 0; i < 20; ++i)
        fan::tick_auto();
      assert(fan::speed() == fan::auto_max());
      way ? by_hand() : switched_off();
      climate::garage_c = 20;
      fan::set_auto(true);
      for (int i = 0; i < 20; ++i)
        fan::tick_auto();
      assert(fan::speed() == 0 && std::strcmp(fan::limit(), "start") == 0);
    }
  } else if (test == "winter-limit-off") {
    for (const char* limit : {"flooron", "starton"}) {
      config("winter", "1");
      assert(fan::winter_on());
      config(limit, "0");
      assert(!fan::winter_on() && fan::auto_on());
      assert(fan::floor_on() != fan::start_on());  // the other one stays
      fan::restore(&prefs);
      assert(!fan::winter_on());
    }
  } else if (test == "winter-reboot") {
    fan::apply(6, "http", true);
    config("winter", "1");
    // Power lost after the mode was stored and before its switches were.
    prefs.putBool("flooron", false);
    prefs.putBool("starton", false);
    fan::restore(&prefs);
    assert(fan::winter_on() && fan::floor_on() && fan::start_on());
    config("winter", "0");
    fan::restore(&prefs);
    assert(!fan::winter_on() && !fan::floor_on() && !fan::start_on());
    assert(fan::speed() == 6 && !fan::auto_on());
  } else if (test == "winter-refused") {
    // The output refuses the speed to go back to: winter mode stays whole.
    fan::apply(6, "http", true);
    climate::garage_c = 20;
    climate::yard_c = 0;
    config("winter", "1");
    write_ok = false;
    assert(config("winter", "0") == 503);
    assert(fan::winter_on() && fan::auto_on() && fan::floor_on() && fan::start_on());
    write_ok = true;
    assert(config("winter", "0") == 200 && fan::speed() == 6 && !fan::winter_on());
  } else if (test == "numeric-raw") {
    for (const char* value : {"garbage", "10junk", "1.5", "101", ""}) {
      http.args["high_pct"] = value;
      http.request("/api/raw");
      assert(http.status == 400 && fan::speed() == 0);
    }
  } else if (test == "actuator-write") {
    fan::apply(9, "http", false);
    fan::set_auto(true);
    const int previous_announces = announces;
    const auto saved = prefs.numbers;
    const uint16_t high = fan::commanded_high_us();
    write_ok = false;
    http.args["speed"] = "10";
    http.request("/api/set");
    assert(http.status == 503);
    assert(fan::speed() == 9 && fan::auto_on());
    assert(fan::commanded_high_us() == high);
    assert(announces == previous_announces && prefs.numbers == saved);
    http.args["high_pct"] = "100";
    http.request("/api/raw");
    assert(http.status == 503 && fan::speed() == 9);
    write_ok = true;
    http.request("/api/set");
    assert(http.status == 200 && fan::speed() == 10 && !fan::auto_on());
  } else if (test == "actuator-attach") {
    assert(fan::speed() == -2);
    http.args["speed"] = "12";
    http.request("/api/set");
    assert(http.status == 503 && fan::speed() == -2 && announces == 0);
    attach_ok = true;
    http.request("/api/set");
    assert(http.status == 200 && fan::speed() == 12);
  } else if (test == "query-auth") {
    http.headers.clear();
    http.args["ssid"] = "new-net";
    http.request("/api/provision");
    assert(http.status == 403 && !restarted);
  } else if (test == "public-token") {
    snprintf(token, sizeof(token), "%s", "iliving-ota");
    http.headers["X-Fan-Token"] = token;
    http.args["token"] = token;
    http.args["ssid"] = "new-net";
    http.request("/api/provision");
    assert(http.status == 403 && !restarted);
  } else if (test == "origin") {
    http.headers["Origin"] = "http://evil.example";
    http.args["speed"] = "12";
    http.request("/api/set");
    assert(http.status == 403 && fan::speed() == 0);
  } else if (test == "token-rotation") {
    http.args["newtoken"] = "next-test-only-token";
    http.request("/api/config");
    assert(http.status == 200 && std::strcmp(token, "next-test-only-token") == 0);
    assert(prefs.strings["token"] == token);
    http.args["newtoken"] = "another-test-only-token";
    http.request("/api/config");
    assert(http.status == 403);
  } else if (test == "token-bootstrap") {
    prefs.strings["token"] = "iliving-ota";
    assert(admin_token::restore(&prefs, "private-test-only-token") == "private-test-only-token");
    assert(admin_token::restore(&prefs, "") == "private-test-only-token");
    assert(admin_token::restore(&prefs, "different-test-only-token") == "private-test-only-token");
  } else if (test == "token-bootstrap-failure") {
    prefs.fail_write = true;
    assert(admin_token::restore(&prefs, "private-test-only-token").empty());
    assert(admin_token::restore(&prefs, "iliving-ota").empty());
  } else if (test == "token-storage") {
    prefs.fail_write = true;
    http.args["newtoken"] = "next-test-only-token";
    http.args["max"] = "12";
    http.request("/api/config");
    assert(http.status == 503 && fan::auto_max() == 9);
    assert(std::strcmp(token, "example-update-token") == 0);
  } else {
    assert(false);
  }
}
