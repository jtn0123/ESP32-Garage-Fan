// See creds.h. Each group of settings is one NVS blob, written whole.
//
// The meter's login has its own blob instead of growing creds_v1. That one is
// checked by size, so a longer version would need a new key -- and an older
// image, or a rollback, would then join WiFi with whatever the abandoned key
// last held. Left alone, creds_v1 means the same thing to every image.
#include "net/creds.h"

#include <cstddef>
#include <cstdio>
#include <cstring>

#include "config.h"
#include "net/ha_url.h"
#include "net/numeric_arg.h"
#include "system/eventlog.h"

namespace creds {
namespace {
constexpr uint32_t kFormat = 0x43524431;  // CRD1; change the key for a future format
constexpr const char* kKey = "creds_v1";
constexpr uint32_t kMeterFormat = 0x4D545231;  // MTR1
constexpr const char* kMeterKey = "meter_v1";
struct Values {
  uint32_t format;
  uint16_t port;
  char ssid[kSsidCap];
  char pass[kPassCap];
  char host[kHostCap];
  char user[kUserCap];
  char mpass[kPassCap];
  char lat[kCoordCap];
  char lon[kCoordCap];
};
struct Meter {
  uint32_t format;
  char url[kHaUrlCap];
  char token[kHaTokenCap];
};
struct Field {
  const char* arg;
  size_t offset;
  size_t cap;
};
const Field kFields[] = {
    {"ssid", offsetof(Values, ssid), kSsidCap},
    {"pass", offsetof(Values, pass), kPassCap},
    {"mqtt_host", offsetof(Values, host), kHostCap},
    {"mqtt_user", offsetof(Values, user), kUserCap},
    {"mqtt_pass", offsetof(Values, mpass), kPassCap},
    {"lat", offsetof(Values, lat), kCoordCap},
    {"lon", offsetof(Values, lon), kCoordCap},
};
Values g_values{};
Meter g_meter{};
Preferences* g_prefs = nullptr;
char* buffer(Values& v, const Field& f) { return reinterpret_cast<char*>(&v) + f.offset; }
void put(char* dst, size_t cap, const char* src) { snprintf(dst, cap, "%s", src ? src : ""); }
bool persist(const Values& v) {
  return g_prefs && g_prefs->putBytes(kKey, &v, sizeof(v)) == sizeof(v);
}
bool persist(const Meter& m) {
  return g_prefs && g_prefs->putBytes(kMeterKey, &m, sizeof(m)) == sizeof(m);
}
bool valid(Values& v) {
  if (v.format != kFormat || v.port == 0)
    return false;
  for (const Field& f : kFields)
    if (!memchr(buffer(v, f), '\0', f.cap))
      return false;
  return true;
}

// An empty address is how the meter is switched off, so it is a valid one.
bool url_ok(const char* url) {
  ha_url::Endpoint unused;
  return url[0] == '\0' || ha_url::parse(url, &unused);
}
// The token goes into a request header verbatim: printable, and no spaces.
bool token_ok(const char* token) {
  for (const char* p = token; *p; ++p)
    if (*p <= ' ' || *p > '~')
      return false;
  return true;
}
bool valid(const Meter& m) {
  return m.format == kMeterFormat && memchr(m.url, '\0', sizeof(m.url)) &&
         memchr(m.token, '\0', sizeof(m.token)) && url_ok(m.url) && token_ok(m.token);
}

// Stored wins; a build that carries a login seeds a board that has none. A
// release image carries none, and that must not switch the meter off.
void restore_meter() {
  g_meter = {};
  g_meter.format = kMeterFormat;
  if (g_prefs && g_prefs->getBytesLength(kMeterKey) != 0) {
    Meter stored{};
    if (g_prefs->getBytesLength(kMeterKey) == sizeof(stored) &&
        g_prefs->getBytes(kMeterKey, &stored, sizeof(stored)) == sizeof(stored) && valid(stored)) {
      g_meter = stored;
      return;
    }
    eventlog::log("creds", "invalid stored meter login; using the build's own");
  }
  const char* const url = HA_URL;
  const char* const token = HA_TOKEN;
  if (!url[0] || !token[0])
    return;
  if (strlen(url) >= kHaUrlCap || strlen(token) >= kHaTokenCap || !url_ok(url) ||
      !token_ok(token)) {
    eventlog::log("creds", "HA_URL/HA_TOKEN in this build are unusable; meter off");
    return;
  }
  put(g_meter.url, kHaUrlCap, url);
  put(g_meter.token, kHaTokenCap, token);
  if (g_prefs && !persist(g_meter))
    eventlog::log("creds", "meter login could not be saved");
}
}  // namespace

void restore(Preferences* prefs) {
  g_prefs = prefs;
  restore_meter();
  g_values = {};
  g_values.format = kFormat;
  g_values.port = MQTT_PORT;
  put(g_values.ssid, kSsidCap, WIFI_SSID);
  put(g_values.pass, kPassCap, WIFI_PASS);
  put(g_values.host, kHostCap, MQTT_HOST);
  put(g_values.user, kUserCap, MQTT_USER);
  put(g_values.mpass, kPassCap, MQTT_PASS);
  put(g_values.lat, kCoordCap, WEATHER_LAT);
  put(g_values.lon, kCoordCap, WEATHER_LON);
  if (!prefs)
    return;
  const size_t stored_size = prefs->getBytesLength(kKey);
  if (stored_size != 0) {
    Values stored{};
    if (stored_size == sizeof(stored) &&
        prefs->getBytes(kKey, &stored, sizeof(stored)) == sizeof(stored) && valid(stored)) {
      g_values = stored;
    } else {
      // Never silently roll back to stale legacy credentials after migration.
      g_values = {};
      g_values.format = kFormat;
      g_values.port = 1883;
      eventlog::log("creds", "invalid credential snapshot; provisioning required");
    }
    return;
  }
  if (prefs->getString("ssid", "").length() != 0) {
    // Upgrade legacy stores without changing the credentials. Old keys remain
    // for rollback images; all subsequent changes use only the atomic blob.
    for (const Field& f : kFields)
      put(buffer(g_values, f), f.cap, prefs->getString(f.arg, buffer(g_values, f)).c_str());
    g_values.port = prefs->getUShort("mqtt_port", g_values.port);
  }
  if (g_values.ssid[0] && !persist(g_values))
    eventlog::log("creds", "credential seed/migration could not be saved");
}

const char* wifi_ssid() { return g_values.ssid; }
const char* wifi_pass() { return g_values.pass; }
const char* mqtt_host() { return g_values.host; }
uint16_t mqtt_port() { return g_values.port; }
const char* mqtt_user() { return g_values.user; }
const char* mqtt_pass() { return g_values.mpass; }
const char* weather_lat() { return g_values.lat; }
const char* weather_lon() { return g_values.lon; }
const char* ha_url() { return g_meter.url; }
const char* ha_token() { return g_meter.token; }
bool provisioned() { return g_values.ssid[0] != '\0'; }

Result apply_fields(const Input* fields, size_t count, const char** bad) {
  Values candidate = g_values;
  Meter meter = g_meter;
  bool net_given = false;
  bool meter_given = false;
  for (size_t i = 0; i < count; ++i) {
    const Input& input = fields[i];
    if (bad)
      *bad = input.arg;
    if (!input.arg || !input.value)
      return Result::Invalid;
    if (strcmp(input.arg, "mqtt_port") == 0) {
      long port = 0;
      if (!numeric_arg::integer(input.value, 1, 65535, &port))
        return Result::Invalid;
      candidate.port = static_cast<uint16_t>(port);
      net_given = true;
      continue;
    }
    if (strcmp(input.arg, "ha_url") == 0) {
      if (strlen(input.value) >= kHaUrlCap || !url_ok(input.value))
        return Result::Invalid;
      put(meter.url, kHaUrlCap, input.value);
      meter_given = true;
      continue;
    }
    if (strcmp(input.arg, "ha_token") == 0) {
      if (strlen(input.value) >= kHaTokenCap || !token_ok(input.value))
        return Result::Invalid;
      put(meter.token, kHaTokenCap, input.value);
      meter_given = true;
      continue;
    }
    bool found = false;
    for (const Field& f : kFields) {
      if (strcmp(input.arg, f.arg) != 0)
        continue;
      found = true;
      net_given = true;
      const size_t n = strlen(input.value);
      if (n >= f.cap || (n == 0 && strcmp(f.arg, "ssid") == 0))
        return Result::Invalid;
      put(buffer(candidate, f), f.cap, input.value);
      break;
    }
    if (!found)
      return Result::Invalid;
  }
  if (!count)
    return Result::Invalid;
  // Two blobs, one request: the network details go last, because they are the
  // ones that can cost the board its connection, and a failure there puts the
  // old meter login back.
  if (meter_given && !persist(meter))
    return Result::StorageFailure;
  if (net_given && !persist(candidate)) {
    if (meter_given && !persist(g_meter))
      eventlog::log("creds", "meter login saved, network details not");
    return Result::StorageFailure;
  }
  g_values = candidate;
  g_meter = meter;
  return Result::Ok;
}
}  // namespace creds
