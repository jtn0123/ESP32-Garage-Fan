// See air.h.
#include "sensors/air.h"

#include <Adafruit_SHT4x.h>
#include <Arduino.h>
#include <NOxGasIndexAlgorithm.h>
#include <SensirionI2CSgp41.h>
#include <VOCGasIndexAlgorithm.h>
#include <Wire.h>

#include <cmath>

#include "sensors/nox_settle.h"
#include "sensors/presence.h"
#include "sensors/rolling.h"
#include "system/eventlog.h"

namespace air {
namespace {

Adafruit_SHT4x g_sht;
SensirionI2CSgp41 g_sgp;
VOCGasIndexAlgorithm g_voc_algo;
NOxGasIndexAlgorithm g_nox_algo;

constexpr uint8_t kShtAddr = 0x44;
constexpr uint8_t kSgpAddr = 0x59;
constexpr uint8_t kConditioningTicks = 10;  // SGP41 datasheet: 10 s before NOx is real

sensors::Presence g_sht_there;
sensors::Presence g_sgp_there;
bool g_sht_begun = false;
uint32_t g_last_tick_ms = 0;
uint8_t g_conditioning_left = kConditioningTicks;

float g_t = NAN;
float g_h = NAN;
int32_t g_voc_raw = -1;
int32_t g_nox_raw = -1;
int32_t g_voc = -1;
int32_t g_nox = -1;

// 30 samples at the 1 Hz tick = a 30 s mean. The raw g_t/g_h stay for the
// SGP41's compensation input (instantaneous is correct there); everything
// outside this module sees the mean. NOx is deliberately not smoothed: of the
// 61 exhaust spikes in 60 days only 3 lasted a single reading, and a mean would
// only start the fan later.
sensors::RollingAvg<30> g_t_avg;
sensors::RollingAvg<30> g_h_avg;
sensors::RollingAvg<30> g_voc_avg;
sensors::NoxSettle g_nox_settle;

// Address-only transaction: one quiet NACK when nothing is there, so looking
// for a sensor that was never fitted costs microseconds and logs nothing.
bool answers(uint8_t addr) {
  Wire.beginTransmission(addr);
  return Wire.endTransmission() == 0;
}

bool probe_sht() {
  if (!answers(kShtAddr))
    return false;
  // begin() exactly once. The library deletes its two sensor objects on entry
  // and leaves them dangling when the chip does not answer, so calling it
  // again after a failed retry would free them twice. The driver it built is
  // still good after an unplug; a soft reset is all a returning sensor needs.
  if (g_sht_begun)
    return g_sht.reset();
  if (!g_sht.begin(&Wire))
    return false;
  g_sht_begun = true;
  // High precision is ~8 ms per read at 1 Hz -- nothing on this loop cares.
  g_sht.setPrecision(SHT4X_HIGH_PRECISION);
  g_sht.setHeater(SHT4X_NO_HEATER);  // the whole point is an unheated reading
  return true;
}

// The self-test blocks ~320 ms, but only once the chip has acknowledged.
bool probe_sgp() {
  uint16_t test = 0;
  return answers(kSgpAddr) && g_sgp.executeSelfTest(test) == 0 && test == 0xD400;
}

void look_for_missing(uint32_t now) {
  if (g_sht_there.due(now) && g_sht_there.probed(probe_sht(), now))
    eventlog::log("air", "sht41 back");
  if (g_sgp_there.due(now) && g_sgp_there.probed(probe_sgp(), now)) {
    // It may have been without power: condition again before believing NOx,
    // and forget the readings from before the gap. The index algorithms keep
    // what they have learned about this garage's air.
    g_conditioning_left = kConditioningTicks;
    g_voc_raw = g_nox_raw = g_voc = g_nox = -1;
    g_voc_avg.reset();
    g_nox_settle.reset();
    eventlog::log("air", "sgp41 back");
  }
}

void read_sht(uint32_t now) {
  if (g_sht_there.up()) {
    sensors_event_t hum;
    sensors_event_t temp;
    if (g_sht.getEvent(&hum, &temp)) {
      g_t = temp.temperature;
      g_h = hum.relative_humidity;
      g_t_avg.push(g_t);
      g_h_avg.push(g_h);
      g_sht_there.hit();
    } else if (g_sht_there.miss(now)) {
      // Ten straight misses is a detached cable, not a glitch. There is no
      // second thermometer to fall back on: the reading goes blank, auto
      // holds its speed, and look_for_missing() keeps trying the cable.
      eventlog::log("air", "sht41 stopped answering; auto holds until it is back");
      g_t = NAN;
      g_h = NAN;
      g_t_avg.reset();
      g_h_avg.reset();
    }
  }
}

void read_sgp(uint32_t now) {
  if (!g_sgp_there.up())
    return;
  // Compensation in the SGP41's fixed-point format; datasheet defaults when
  // the SHT41 has no reading yet.
  float t = isnan(g_t) ? 25.0f : g_t;
  float h = isnan(g_h) ? 50.0f : g_h;
  // The conversions have no headroom: an SHT41 reporting 101 %RH in condensing
  // air would wrap the uint16 ticks to the opposite end of the SGP41's scale.
  t = t < -45.0f ? -45.0f : (t > 130.0f ? 130.0f : t);
  h = h < 0.0f ? 0.0f : (h > 100.0f ? 100.0f : h);
  const uint16_t rh_ticks = static_cast<uint16_t>(h * 65535.0f / 100.0f);
  const uint16_t t_ticks = static_cast<uint16_t>((t + 45.0f) * 65535.0f / 175.0f);
  uint16_t voc = 0;
  uint16_t nox = 0;
  uint16_t err;
  if (g_conditioning_left > 0) {
    // NOx needs its hotplate conditioned before the first real measurement.
    err = g_sgp.executeConditioning(rh_ticks, t_ticks, voc);
    if (err == 0) {
      --g_conditioning_left;
      g_sgp_there.hit();
    } else if (g_sgp_there.miss(now)) {
      // Same cap as the measurement path: a conditioning loop that never
      // completes must not silently pin the readings at -1 forever.
      eventlog::log("air", "sgp41 never finished conditioning; gas readings off");
    }
    return;
  }
  err = g_sgp.measureRawSignals(rh_ticks, t_ticks, voc, nox);
  if (err != 0) {
    if (g_sgp_there.miss(now))
      eventlog::log("air", "sgp41 stopped answering; gas readings off until it is back");
    return;
  }
  g_sgp_there.hit();
  g_voc_raw = voc;
  g_nox_raw = nox;
  g_voc = g_voc_algo.process(voc);
  g_nox = g_nox_algo.process(nox);
  g_nox_settle.feed(g_nox, now);
  // 0 is the index algorithm's warm-up blackout, not a reading.
  if (g_voc > 0)
    g_voc_avg.push(static_cast<float>(g_voc));
}

}  // namespace

void begin() {
  g_sgp.begin(Wire);
  const uint32_t now = millis();
  g_sht_there.probed(probe_sht(), now);
  g_sgp_there.probed(probe_sgp(), now);
  eventlog::log("air", "sht41=%s sgp41=%s", sht_ok() ? "ok" : "absent", sgp_ok() ? "ok" : "absent");
}

bool tick() {
  const uint32_t now = millis();
  if (now - g_last_tick_ms < 1000)
    return false;
  g_last_tick_ms = now;
  look_for_missing(now);
  read_sht(now);
  read_sgp(now);
  return true;
}

bool sht_ok() { return g_sht_there.up(); }
bool sgp_ok() { return g_sgp_there.up(); }
float temp_c() { return sht_ok() ? g_t_avg.avg() : NAN; }
float rh() { return sht_ok() ? g_h_avg.avg() : NAN; }
int32_t voc_raw() { return sgp_ok() ? g_voc_raw : -1; }
int32_t nox_raw() { return sgp_ok() ? g_nox_raw : -1; }
int32_t voc_index() {
  if (!sgp_ok())
    return -1;
  // Before the first real index lands the raw value carries the warm-up
  // sentinel (0, or -1 while conditioning) unchanged.
  return g_voc_avg.empty() ? g_voc : static_cast<int32_t>(lroundf(g_voc_avg.avg()));
}
int32_t nox_index() { return sgp_ok() ? g_nox : -1; }
bool nox_settled() { return sgp_ok() && g_nox_settle.done(); }

Reading latest() {
  const auto real = [](int32_t v) { return sgp_ok() && v > 0 ? static_cast<float>(v) : NAN; };
  return {sht_ok() ? g_t : NAN, sht_ok() ? g_h : NAN, real(g_voc),
          real(g_nox),          real(g_voc_raw),      real(g_nox_raw)};
}

}  // namespace air
