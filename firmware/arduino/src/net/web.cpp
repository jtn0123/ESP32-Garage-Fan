// See web.h. The live product surface only: the page, state, device facts,
// config and speed writes, and the live sensor read. The read-side data
// routes live in web_history.cpp, maintenance/forensics in web_maint.cpp,
// bench diagnostics in web_debug.cpp and OTA in web_ota.cpp; the shared
// gates are net/web_gate.h.
#include "net/web.h"

#include <Arduino.h>
#include <WebServer.h>
#include <WiFi.h>

#include <cmath>
#include <cstdio>
#include <cstring>

#include "config.h"
#include "esp_ota_ops.h"
#include "fan/control.h"
#include "fan/gas_boost.h"
#include "generated_page.h"
#include "generated_wire.h"
#include "net/creds.h"
#include "net/admin_token.h"
#include "net/http_tx.h"
#include "net/mqtt_link.h"
#include "net/plug.h"
#include "net/sse.h"
#include "net/web_archive.h"
#include "net/web_debug.h"
#include "net/web_controls.h"
#include "net/web_gate.h"
#include "net/web_health.h"
#include "net/web_history.h"
#include "net/web_maint.h"
#include "net/web_ota.h"
#include "net/web_provision.h"
#include "net/wifi_link.h"
#include "sensors/air.h"
#include "sensors/battery.h"
#include "sensors/climate.h"
#include "storage/sdcard.h"
#include "system/crashlog.h"
#include "system/eventlog.h"
#include "system/odometer.h"
#include "system/ota_rollback.h"
#include "system/timeutil.h"

// Static assets served verbatim. At file scope (not in the namespace) so the
// unindented raw-string bodies do not fight the namespace indent rule --
// their bytes are the response and cannot be re-indented.
static const char kManifest[] PROGMEM = R"json({
"name":"Garage fan","short_name":"GarageFan","start_url":"/",
"display":"standalone","background_color":"#0b0e13","theme_color":"#0b0e13",
"icons":[{"src":"/icon.svg","sizes":"any","type":"image/svg+xml"}]})json";

static const char kIcon[] PROGMEM =
    R"svg(<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">
<rect width="100" height="100" rx="22" fill="#0b0e13"/>
<g fill="#3b82f6"><circle cx="50" cy="50" r="9"/>
<path d="M50 14a10 10 0 0 1 10 10c0 8-6 12-8 18l-4-1c-2-9-8-13-8-19a10 10 0 0 1 10-8z"/>
<path d="M50 86a10 10 0 0 1-10-10c0-8 6-12 8-18l4 1c2 9 8 13 8 19a10 10 0 0 1-10 8z"/>
<path d="M14 50a10 10 0 0 1 10-10c8 0 12 6 18 8l-1 4c-9 2-13 8-19 8a10 10 0 0 1-8-10z"/>
<path d="M86 50a10 10 0 0 1-10 10c-8 0-12-6-18-8l1-4c9-2 13-8 19-8a10 10 0 0 1 8 10z"/>
</g></svg>)svg";

namespace web {
namespace {

WebServer g_http(80);
Preferences* g_prefs = nullptr;
char g_token[40];

}  // namespace

void state_json(char* out, size_t cap) {
  const esp_partition_t* run = esp_ota_get_running_partition();
  const float oc = climate::outside_c_fresh();
  char outside[16];
  if (isnan(oc))
    snprintf(outside, sizeof(outside), "null");
  else
    snprintf(outside, sizeof(outside), "%.1f", oc * 9 / 5 + 32);
  bool chg = false;
  float eta = NAN;
  battery::eta(&chg, &eta);
  char batt[96];
  if (battery::kind() && !isnan(battery::volts())) {
    char mvh[16] = "null";
    const float slope = battery::slope_mv_per_h();
    if (!isnan(slope))
      snprintf(mvh, sizeof(mvh), "%.0f", slope);
    char etas[16] = "null";
    if (!isnan(eta))
      snprintf(etas, sizeof(etas), "%.1f", eta);
    char pcts[16] = "null";
    if (!isnan(battery::percent()))
      snprintf(pcts, sizeof(pcts), "%.0f", battery::percent());
    snprintf(batt, sizeof(batt),
             "{" WK_V "%.3f," WK_PCT "%s," WK_CHG "%s," WK_ETA_H "%s," WK_MVH "%s}",
             battery::volts(), pcts, chg ? "true" : "false", etas, mvh);
  } else {
    snprintf(batt, sizeof(batt), "null");
  }
  // The watt meter on the fan's supply, or null when none is set up or it has
  // never read; plug_on tells those two apart. verdict: 1 agree, -1 disagree,
  // 0 cannot say.
  char plugs[224];
  if (plug::enabled() && plug::age_s() >= 0) {
    char vs[16] = "null";
    if (!isnan(plug::volts()))
      snprintf(vs, sizeof(vs), "%.1f", plug::volts());
    // expect_w and implied_spd travel WITH the reading: "45.1 W" means
    // nothing on its own, and beside "should be 30.2 at speed 10" it means
    // everything. Null while a raw duty is driven -- there is no table entry.
    char ew[16] = "null";
    const float expect = plug::expected_w(fan::speed());
    if (!isnan(expect))
      snprintf(ew, sizeof(ew), "%.1f", expect);
    snprintf(plugs, sizeof(plugs),
             "{" WK_W "%.1f," WK_V "%s," WK_AGE_S "%ld," WK_VERDICT "%d," WK_CYCLING "%s," WK_FLIPS
             "%u," WK_EXPECT_W "%s," WK_IMPLIED_SPD "%d}",
             plug::watts(), vs, (long)plug::age_s(), plug::verdict(),
             plug::cycling() ? "true" : "false", plug::flips(), ew, plug::measured_speed());
  } else {
    snprintf(plugs, sizeof(plugs), "null");
  }
  char limit[12] = "null";
  if (const char* name = fan::limit())
    snprintf(limit, sizeof(limit), "\"%s\"", name);
  char gas_by[12] = "null";
  if (const char* name = gas_boost::cause())
    snprintf(gas_by, sizeof(gas_by), "\"%s\"", name);
  const char* nox_ready = !air::sgp_ok() ? "null" : (air::nox_settled() ? "true" : "false");
  // Keys are the WK_* macros generated from web/src/types.ts -- rename a
  // field there and this stops compiling instead of silently drifting.
  snprintf(out, cap,
           "{" WK_SPEED "%d," WK_AUTO "%s," WK_AUTO_MAX "%d," WK_AUTO_MIN "%d," WK_ON_F
           "%.1f," WK_OFF_F "%.1f," WK_FLOOR_ON "%s," WK_FLOOR_F "%.1f," WK_START_ON
           "%s," WK_START_F "%.1f," WK_WINTER "%s," WK_LIMIT "%s," WK_OUTSIDE_F "%s," WK_FW
           "\"%s\"," WK_SLOT "\"%s\"," WK_CONFIRMED "%s," WK_UNHEALTHY_BOOTS "%lu," WK_SENSOR
           "%s," WK_LAST_RESET "\"%s\"," WK_BOOTS "%lu," WK_PREV_DEATH "\"%s\"," WK_SD_Q
           "%s," WK_SD_TOTAL_MB "%lu," WK_SD_USED_MB "%lu," WK_SD_FREE_MB "%lu," WK_BATT
           "%s," WK_RSSI "%d," WK_DROPS "%lu," WK_MQTT "%s," WK_UPTIME_S "%lu," WK_IP
           "\"%s\"," WK_PLUG_ON "%s," WK_PLUG "%s," WK_GAS_ON "%s," WK_GAS_SPD "%d," WK_GAS_VOC
           "%d," WK_GAS_NOX "%d," WK_GAS_BY "%s," WK_NOX_READY "%s," WK_WH_TODAY "%.1f," WK_COST_KWH
           "%.3f," WK_ACTUATOR_FAULT "%s}",
           fan::speed(), fan::auto_on() ? "true" : "false", fan::auto_max(), fan::auto_min(),
           fan::engage_f(), fan::release_f(), fan::floor_on() ? "true" : "false", fan::floor_f(),
           fan::start_on() ? "true" : "false", fan::start_f(), fan::winter_on() ? "true" : "false",
           limit, outside, kFwVersion, run ? run->label : "?",
           ota_rollback_image_confirmed() ? "true" : "false",
           (unsigned long)ota_rollback_unhealthy_boots(), climate::ok() ? "true" : "false",
           crashlog::last_death(), (unsigned long)crashlog::boots(), crashlog::prev_death(),
           sdcard::quarantined() ? "true" : "false", (unsigned long)sdcard::total_mb(),
           (unsigned long)sdcard::used_mb(), (unsigned long)sdcard::free_mb(), batt, WiFi.RSSI(),
           (unsigned long)wifi_link::drops(), mqtt_link::connected() ? "true" : "false",
           (unsigned long)uptime_s(), WiFi.localIP().toString().c_str(),
           plug::enabled() ? "true" : "false", plugs, gas_boost::on() ? "true" : "false",
           gas_boost::speed(), gas_boost::voc_on(), gas_boost::nox_on(), gas_by, nox_ready,
           odometer::wh_today(), odometer::cost_per_kwh(), fan::output_fault() ? "true" : "false");
}

void push_state() { sse::push(); }

namespace {

// Copy src into a JSON string body, escaping the two characters that would
// otherwise terminate it early. The SSID and broker host come from the user's
// .env, so one stray quote there would take out the whole settings pane.
static void json_str(char* dst, size_t cap, const char* src) {
  size_t j = 0;
  for (size_t i = 0; src[i] && j + 2 < cap; i++) {
    if (src[i] == '"' || src[i] == '\\')
      dst[j++] = '\\';
    dst[j++] = src[i];
  }
  dst[j] = 0;
}

static void handle_state() {
  char buf[960];
  state_json(buf, sizeof(buf));
  g_http.send(200, "application/json", buf);
}

// Facts the console needs exactly once per page load: the measured duty table
// -- the single source of truth behind the PWM readouts, the scope trace and
// the capture grid -- plus identity and network strings that never change at
// runtime. Deliberately not folded into /api/state, which is polled every 15 s
// and pushed on every SSE frame.
static void handle_device() {
  char high[96];
  size_t n = 0;
  for (size_t i = 0; i < sizeof(kHighUs) / sizeof(kHighUs[0]) && n < sizeof(high); i++)
    n += snprintf(high + n, sizeof(high) - n, i ? ",%u" : "%u", kHighUs[i]);
  uint8_t mac[6] = {0};
  WiFi.macAddress(mac);
  // Identity strings come from creds (NVS-backed) so the page shows what the
  // board is actually using, not what some build once compiled in. Secrets
  // (passwords, the HA token) are never emitted; the user name, coordinates
  // and HA address are what the provisioning form needs to pre-fill.
  char ssid[80], host[80], user[80], lat[24], lon[24], ha[creds::kHaUrlCap + 2];
  json_str(ssid, sizeof(ssid), creds::wifi_ssid());
  json_str(host, sizeof(host), creds::mqtt_host());
  json_str(user, sizeof(user), creds::mqtt_user());
  json_str(lat, sizeof(lat), creds::weather_lat());
  json_str(lon, sizeof(lon), creds::weather_lon());
  json_str(ha, sizeof(ha), creds::ha_url());
  char out[768];
  snprintf(out, sizeof(out),
           "{" WK_ID "\"%s-%02x%02x%02x\"," WK_HOST "\"%s\"," WK_REPO "\"%s\"," WK_BROKER
           "\"%s:%u\"," WK_SSID "\"%s\"," WK_MQTT_USER "\"%s\"," WK_LAT "\"%s\"," WK_LON
           "\"%s\"," WK_HA_URL "\"%s\"," WK_TOPIC_SET "\"%s\"," WK_PERIOD_US "%u," WK_SAMPLE_S
           "%lu," WK_HIGH_US "[%s]}",
           FAN_HOSTNAME, mac[3], mac[4], mac[5], FAN_HOSTNAME, FAN_GITHUB_REPO, host,
           (unsigned)creds::mqtt_port(), ssid, user, lat, lon, ha, kTopicSet, (unsigned)kPeriodUs,
           (unsigned long)(kSampleMs / 1000), high);
  g_http.send(200, "application/json", out);
}

static void handle_sensors() {
  // A LIVE read, not the newest ring entry -- the console polls this once a
  // minute and calls the result `live`; it should be. Temp/RH are the SHT41
  // (the only thermometer since the BME280 went barometer-only); pressure is
  // best-effort and serializes as null when the barometer has no answer.
  float t;
  float h;
  float p;
  if (!climate::sample(&t, &h, &p)) {
    g_http.send(200, "application/json", "{\"ok\":false}");
    return;
  }
  char hpa[16];
  if (isnan(p))
    snprintf(hpa, sizeof(hpa), "null");
  else
    snprintf(hpa, sizeof(hpa), "%.1f", p);
  char buf[224];
  snprintf(buf, sizeof(buf),
           "{" WK_OK "true," WK_TEMP_C "%.2f," WK_RH "%.1f," WK_HPA "%s," WK_VOC_RAW
           "%ld," WK_NOX_RAW "%ld," WK_VOC "%ld," WK_NOX "%ld}",
           t, h, hpa, (long)air::voc_raw(), (long)air::nox_raw(), (long)air::voc_index(),
           (long)air::nox_index());
  g_http.send(200, "application/json", buf);
}

}  // namespace

void begin(Preferences* prefs) {
  g_prefs = prefs;
  const String tk = admin_token::restore(prefs, FAN_OTA_TOKEN);
  snprintf(g_token, sizeof(g_token), "%s", tk.c_str());
  // WebServer discards every header it was not told to keep, so guard_origin()
  // would see nothing -- and, since "no Origin" means "non-browser caller",
  // would wave every cross-origin write straight through. This one line is
  // what makes the CSRF guard real rather than decorative.
  {
    const char* kWanted[] = {"Origin", "X-Fan-Token"};
    g_http.collectHeaders(kWanted, 2);
  }
  sse::set_state_source(state_json);
  g_http.on("/", []() {
    // Unconditionally gzipped: the page is only ever stored compressed, and
    // there is no browser in service that does not accept it. A CLI client
    // wanting to read it needs curl --compressed.
    http_tx::send_big(g_http.client(), "text/html", reinterpret_cast<const char*>(kPageGz),
                      sizeof(kPageGz), "Content-Encoding: gzip\r\n");
  });
  g_http.on("/api/state", handle_state);
  g_http.on("/api/device", handle_device);
  // POST-only: these three CHANGE the device, and a route registered without
  // a method answers GET too. That made every one of them reachable from any
  // web page the operator happened to have open -- `<img src="http://
  // garage-fan.local/api/set?speed=0">` stops the fan, with no auth on the
  // LAN by design -- and reachable by link prefetchers and history-restoring
  // browsers besides. The response is not readable cross-origin (no CORS
  // header here), but the write lands, which is the whole attack.
  web_controls::register_routes(g_http, prefs, g_token, handle_state, push_state);
  g_http.on("/api/sensors", handle_sensors);
  g_http.on("/manifest.json", []() {
    http_tx::send_big(g_http.client(), "application/json", kManifest, sizeof(kManifest) - 1);
  });
  g_http.on("/icon.svg", []() {
    http_tx::send_big(g_http.client(), "image/svg+xml", kIcon, sizeof(kIcon) - 1);
  });
  web_history::register_routes(g_http);
  web_archive::register_routes(g_http);
  web_health::register_routes(g_http);
  web_maint::register_routes(g_http, g_token);
  web_debug::register_routes(g_http, g_token);
  web_ota::register_routes(g_http, g_token);
  web_provision::register_routes(g_http, g_token);
  g_http.onNotFound([]() { g_http.send(404, "application/json", "{\"error\":\"404\"}"); });
}

void start() {
  g_http.begin();
  sse::start();
}

void handle() {
  g_http.handleClient();
  sse::accept();
}

}  // namespace web
