#pragma once
// Copyright 2026 Justin
//
// Runtime credentials: WiFi, MQTT, the weather coordinates and the Home
// Assistant login for the watt meter, held in NVS and owned here, so a published release image --
// which is built on CI from a clean checkout and therefore carries EMPTY compiled-in credentials --
// is installable on a provisioned board. Before this module, the only image that could join the
// network was one built on a machine holding .env, and "update the fan" meant a laptop, a build and
// a file picker (2026-08-20).
//
// Precedence: a value stored in NVS wins. The compiled-in defaults from
// generated_config.h are used only to SEED NVS once, the first time a build
// that knows about this module boots on a board whose NVS has no SSID yet --
// which is how the already-deployed board provisions itself without anyone
// typing a password. After that, the settings page (POST /api/provision,
// token-guarded) is the way credentials change, and a reflash of any image,
// credentialed or not, leaves them alone.
#include <Preferences.h>

#include <cstdint>

namespace creds {

// Sizes are the protocol maxima plus the terminator.
constexpr size_t kSsidCap = 33;  // 802.11 SSID <= 32 bytes
constexpr size_t kPassCap = 65;  // WPA2 passphrase <= 63, plus room
constexpr size_t kHostCap = 65;
constexpr size_t kUserCap = 65;
constexpr size_t kCoordCap = 17;     // "-123.4567" and then some
constexpr size_t kHaUrlCap = 80;     // "http://" + a 63-byte host + ":65535/"
constexpr size_t kHaTokenCap = 257;  // HA's long-lived tokens run ~185 bytes

// Load the snapshot, or migrate legacy NVS; seed a blank store from compiled defaults.
// Must run before wifi_link::begin() and mqtt_link::init().
void restore(Preferences* prefs);

const char* wifi_ssid();
const char* wifi_pass();
const char* mqtt_host();
uint16_t mqtt_port();
const char* mqtt_user();
const char* mqtt_pass();
const char* weather_lat();
const char* weather_lon();
// The Home Assistant login behind net/plug, both "" when no meter is set up.
// The URL is guaranteed to satisfy ha_url::parse.
const char* ha_url();
const char* ha_token();

// True once an SSID is known from either source.
bool provisioned();

// Validate the whole request and persist it before changing any live values. A
// failed write or invalid field leaves the previous set intact.
struct Input {
  const char* arg;
  const char* value;
};
enum class Result { Ok, Invalid, StorageFailure };
Result apply_fields(const Input* fields, size_t count, const char** bad = nullptr);

}  // namespace creds
