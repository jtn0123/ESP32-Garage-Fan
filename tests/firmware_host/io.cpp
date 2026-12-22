// Run the production modules that talk to the outside world -- the broker, the
// sensor cable, Home Assistant -- against fakes of those three things only.
#include <cassert>
#include <cmath>
#include <cstring>
#include <string>
#include "PubSubClient.h"
#include "Adafruit_SHT4x.h"
#include "NOxGasIndexAlgorithm.h"
#include "SensirionI2CSgp41.h"
#include "config.h"
#include "fan/control.h"
#include "net/creds.h"
#include "net/mqtt_link.h"
#include "net/plug.h"
#include "sensors/air.h"
#include "sensors/climate.h"
#include "system/eventlog.h"
#include "system/ota_rollback.h"

void ota_rollback_mark_healthy() {}
namespace climate {
void refresh_inside() {}
float inside_c() { return NAN; }  // auto holds: only MQTT moves the fan here
float outside_c_fresh() { return NAN; }
}  // namespace climate

namespace {

void run_mqtt(int seconds) {
  for (int i = 0; i < seconds; ++i) {
    fake_ms += 1000;
    mqtt_link::tick();
  }
}

void run_air(int seconds) {
  for (int i = 0; i < seconds; ++i) {
    fake_ms += 1000;
    air::tick();
  }
}

// The glue from fan_controller_main.cpp, minus the web push.
void start_fan(Preferences* prefs) {
  fan::set_notify([](int speed, bool from_mqtt) {
    mqtt_link::publish_state(speed);
    if (!from_mqtt)
      mqtt_link::echo_set(speed);
  });
  fan::restore(prefs);
  mqtt_link::init();
}

}  // namespace

int main(int argc, char** argv) {
  assert(argc == 2);
  const std::string test = argv[1];
  Preferences prefs;
  if (test == "reconnect-keeps-speed") {
    creds::restore(&prefs);
    start_fan(&prefs);
    run_mqtt(20);
    broker.publish(kTopicSet, "3", true);
    run_mqtt(1);
    assert(fan::speed() == 3);
    broker.drop();
    fan::apply(8, "http", true);  // changed while the broker cannot hear it
    fan::set_auto(true);
    assert(broker.retained[kTopicSet] == "3");
    run_mqtt(30);
    assert(broker.session && fan::speed() == 8 && fan::auto_on());
    assert(broker.retained[kTopicSet] == "8" && broker.retained[kTopicState] == "8");
  } else if (test == "boot-keeps-speed") {
    creds::restore(&prefs);
    prefs.numbers["speed"] = 5;
    broker.retained[kTopicSet] = "9";
    start_fan(&prefs);
    run_mqtt(20);
    assert(fan::speed() == 5 && broker.retained[kTopicSet] == "5");
  } else if (test == "echo-keeps-auto") {
    creds::restore(&prefs);
    start_fan(&prefs);
    run_mqtt(20);
    fan::set_auto(true);
    for (int speed = 1; speed <= 12; ++speed) {
      fan::apply(speed, "auto", false);
      run_mqtt(1);
      assert(fan::speed() == speed && fan::auto_on());
    }
  } else if (test == "overlapping-echoes") {
    // Two steps go out before the first one comes back.
    creds::restore(&prefs);
    start_fan(&prefs);
    run_mqtt(20);
    fan::set_auto(true);
    fan::apply(5, "auto", false);
    fan::apply(4, "auto", false);
    run_mqtt(3);
    assert(fan::speed() == 4 && fan::auto_on());
    assert(broker.retained[kTopicSet] == "4" && broker.retained[kTopicState] == "4");
  } else if (test == "climate-without-barometer") {
    creds::restore(&prefs);
    start_fan(&prefs);
    run_mqtt(20);
    mqtt_link::publish_climate(21.5f, 40, 1001.25f);
    assert(broker.retained[kTopicClimate] == "{\"temp_c\":21.50,\"rh\":40.0,\"hpa\":1001.2}");
    mqtt_link::publish_climate(21.5f, 40, NAN);
    assert(broker.retained[kTopicClimate] == "{\"temp_c\":21.50,\"rh\":40.0,\"hpa\":null}");
  } else if (test == "command-takes-over") {
    creds::restore(&prefs);
    start_fan(&prefs);
    run_mqtt(20);
    fan::set_auto(true);
    for (const char* junk : {"13", "-1", "1x", ""}) {
      broker.publish(kTopicSet, junk, false);
      run_mqtt(1);
      assert(fan::speed() == 0 && fan::auto_on());
    }
    broker.publish(kTopicSet, "6", false);
    run_mqtt(1);
    assert(fan::speed() == 6 && !fan::auto_on());
    assert(broker.retained[kTopicState] == "6");
  } else if (test == "thermometer-returns") {
    sht_plugged = true;
    air::begin();
    run_air(30);
    assert(air::sht_ok() && air::temp_c() == 20);
    sht_plugged = false;
    run_air(300);  // several failed retries: begin() again would double free
    assert(!air::sht_ok() && std::isnan(air::temp_c()) && std::isnan(air::rh()));
    assert(eventlog::count("sht41 stopped answering") == 1);
    sht_plugged = sht_flaky = true;  // half-seated: acknowledges, never reads
    run_air(120);
    assert(!air::sht_ok());
    sht_flaky = false;
    sht_temp_c = 30;
    run_air(61);
    // Nothing from before the gap is averaged into the first reading after it.
    assert(air::sht_ok() && air::temp_c() == 30);
    assert(eventlog::count("sht41 back") == 1);
  } else if (test == "thermometer-late") {
    // Never fitted is a supported setup, so looking for it stays quiet.
    air::begin();
    run_air(600);
    assert(!air::sht_ok() && !air::sgp_ok() && eventlog::lines.size() == 1);
    sht_plugged = true;
    run_air(61);
    assert(air::sht_ok() && air::temp_c() == 20);
  } else if (test == "gas-sensor-returns") {
    sgp_plugged = true;
    air::begin();
    run_air(30);
    assert(air::voc_index() == 120 && sgp_conditionings == 10);
    sgp_plugged = false;
    run_air(30);
    assert(!air::sgp_ok() && air::voc_index() == -1 && air::voc_raw() == -1);
    sgp_plugged = true;
    while (!air::sgp_ok()) {
      run_air(1);
      assert(fake_ms < 200000);
    }
    // Conditioned again, and the old index is not passed off as a new one.
    assert(air::voc_index() == -1);
    run_air(10);
    assert(sgp_conditionings == 20 && air::voc_index() == 120);
    assert(eventlog::count("sgp41 back") == 1);
  } else if (test == "exhaust-warmup") {
    // The index climbs by itself after a power-up, so it is not acted on until
    // it has come back down -- and an unplugged sensor starts over.
    sgp_plugged = sht_plugged = true;
    air::begin();
    nox_reads = 8;
    run_air(50 * 60);
    assert(air::nox_index() == 8 && !air::nox_settled());
    nox_reads = 1;
    run_air(1);
    assert(air::nox_settled());
    sgp_plugged = false;
    run_air(30);
    assert(!air::nox_settled());
    sgp_plugged = true;
    run_air(10 * 60);
    assert(air::nox_index() == 1 && !air::nox_settled());
  } else if (test == "one-second") {
    // What the minute log records: the second itself, blank when there is none.
    air::begin();
    run_air(1);
    assert(std::isnan(air::latest().temp_c) && std::isnan(air::latest().voc));
    sgp_plugged = sht_plugged = true;
    run_air(100);
    sht_temp_c = 30;
    run_air(1);
    const air::Reading now = air::latest();
    assert(now.temp_c == 30 && air::temp_c() < 21);
    assert(now.voc == 120 && now.nox == 1 && now.voc_raw == 30000 && now.nox_raw == 15000);
    assert(!air::tick());  // a second is reported once
  } else if (test == "meter-survives-release") {
    // A local build with a login runs once, then a release build with none.
    build_ha_url = "http://ha.example:8124";
    build_ha_token = "test-only-%s-token";
    creds::restore(&prefs);
    build_ha_url = build_ha_token = "";
    creds::restore(&prefs);
    assert(plug::enabled());
    fake_ms = 30000;
    plug::tick();
    assert(ha_host == "ha.example" && ha_port == 8124);
    assert(ha_request.find("Authorization: Bearer test-only-%s-token\r\n") != std::string::npos);
    assert(plug::watts() == 42.0f && plug::age_s() == 0);
    assert(eventlog::count("test-only") == 0);
    // A different login in a later build does not replace the stored one.
    build_ha_url = "http://other.example";
    build_ha_token = "other";
    creds::restore(&prefs);
    assert(std::strcmp(creds::ha_url(), "http://ha.example:8124") == 0);
    // An unreadable stored login falls back to what the build carries.
    prefs.blobs["meter_v1"].resize(3);
    creds::restore(&prefs);
    assert(std::strcmp(creds::ha_url(), "http://other.example") == 0);
  } else if (test == "meter-alert" || test == "meter-outage") {
    build_ha_url = "http://ha.example:8124";
    build_ha_token = "t";
    creds::restore(&prefs);
    start_fan(&prefs);
    run_mqtt(20);
    const std::string ok = "{\"kind\":\"ok\"}", unknown = "{\"kind\":\"unknown\"}";
    const auto poll = [](int times) {
      for (int i = 0; i < times; ++i) {
        fake_ms += 15000;
        mqtt_link::tick();
        plug::tick();
      }
    };
    ha_state = "1.4";  // what a stopped fan draws
    fake_ms = 30000;
    plug::tick();
    assert(broker.retained[kTopicAlert] == unknown);
    poll(10);
    assert(plug::verdict() == 1 && broker.retained[kTopicAlert] == ok);
    if (test == "meter-alert") {
      fan::apply(6, "http", true);
      poll(2);  // settling after a speed change is not news
      assert(plug::verdict() == 0 && broker.retained[kTopicAlert] == ok);
      poll(10);
      assert(broker.retained[kTopicAlert].find("plug_disagree") != std::string::npos);
      ha_state = "12.5";
      poll(1);
      assert(broker.retained[kTopicAlert] == ok);
    } else {
      ha_state = "unavailable";
      poll(6);
      assert(broker.retained[kTopicAlert] == unknown);
      poll(6);  // old enough that it may not be shown as the draw now
      assert(plug::age_s() == -1 && std::isnan(plug::watts()));
      poll(2000);
      assert(plug::age_s() == -1 && eventlog::count("cannot read the watt meter") == 1);
      ha_state = "1.4";
      poll(4);
      assert(plug::watts() == 1.4f && broker.retained[kTopicAlert] == ok);
      assert(eventlog::count("HA reads resumed") == 1);
    }
  } else if (test == "meter-unset") {
    creds::restore(&prefs);
    assert(!plug::enabled() && !prefs.blobs.count("meter_v1"));
    fake_ms = 30000;
    plug::tick();
    assert(ha_request.empty() && plug::age_s() == -1);
    // https:// in .env is unusable, so it must not be half-stored.
    build_ha_url = "https://ha.example";
    build_ha_token = "t";
    creds::restore(&prefs);
    assert(!plug::enabled());
  } else {
    assert(false);
  }
}
