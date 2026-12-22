// See gas_boost.h. The latch itself is fan_gas_floor in auto_logic.h.
#include "fan/gas_boost.h"

#include "config.h"
#include "fan/auto_logic.h"
#include "sensors/air.h"
#include "system/eventlog.h"

namespace gas_boost {
namespace {

Preferences* g_prefs = nullptr;
bool g_on = kFanGasDefaults.enabled;
int g_speed = kFanGasDefaults.boost_speed;
int g_voc_on = kFanGasDefaults.on_index;
int g_nox_on = kFanNoxDefaults.on_index;

constexpr uint16_t kMinRunTicks = fan_min_run_ticks(kAutoTickMs);

struct Latch {
  bool high = false;
  uint16_t run_ticks = 0;
};
Latch g_voc;
Latch g_nox;

int run(Latch* latch, const char* name, int index, FanGasCfg cfg) {
  cfg.enabled = g_on;
  cfg.boost_speed = g_speed;
  const bool was = latch->high;
  const int floor_speed = fan_gas_floor(index, &latch->high, cfg, &latch->run_ticks, kMinRunTicks);
  // Both edges go to the flight recorder, so "why did the fan spin up at 6am"
  // has an answer.
  if (latch->high != was)
    eventlog::log("gas", "boost %s by=%s voc=%ld nox=%ld floor=%d", latch->high ? "ON" : "off",
                  name, (long)air::voc_index(), (long)air::nox_index(), floor_speed);
  return floor_speed;
}

}  // namespace

void restore(Preferences* prefs) {
  g_prefs = prefs;
  if (!prefs)
    return;
  g_on = prefs->getBool("gason", kFanGasDefaults.enabled);
  g_speed = prefs->getInt("gasspd", kFanGasDefaults.boost_speed);
  g_voc_on = prefs->getInt("gasvoc", kFanGasDefaults.on_index);
  if (g_voc_on < kGasTriggerMin)  // saved before there was a minimum
    g_voc_on = kGasTriggerMin;
  g_nox_on = prefs->getInt("gasnox", kFanNoxDefaults.on_index);
}

int tick() {
  FanGasCfg voc = kFanGasDefaults;
  voc.on_index = g_voc_on;
  voc.off_index = g_voc_on - kGasReleaseGap;
  FanGasCfg nox = kFanNoxDefaults;
  nox.on_index = g_nox_on;
  // -1 reads as "no sensor" to the latch: until the index has settled after a
  // power-up it climbs past the trigger on its own (sensors/nox_settle.h).
  const int nox_index = air::nox_settled() ? static_cast<int>(air::nox_index()) : -1;
  const int by_voc = run(&g_voc, "voc", static_cast<int>(air::voc_index()), voc);
  const int by_nox = run(&g_nox, "nox", nox_index, nox);
  return by_voc > by_nox ? by_voc : by_nox;
}

void forget() { g_voc = g_nox = Latch{}; }

bool on() { return g_on; }
int speed() { return g_speed; }
int voc_on() { return g_voc_on; }
int nox_on() { return g_nox_on; }
const char* cause() { return g_nox.high ? "nox" : (g_voc.high ? "voc" : nullptr); }

void set_on(bool on) {
  g_on = on;
  if (!on)
    forget();
  if (g_prefs)
    g_prefs->putBool("gason", on);
}

void set_speed(int v) {
  g_speed = v;
  if (g_prefs)
    g_prefs->putInt("gasspd", v);
}

void set_voc_on(int v) {
  g_voc_on = v;
  if (g_prefs)
    g_prefs->putInt("gasvoc", v);
}

void set_nox_on(int v) {
  g_nox_on = v;
  if (g_prefs)
    g_prefs->putInt("gasnox", v);
}

}  // namespace gas_boost
