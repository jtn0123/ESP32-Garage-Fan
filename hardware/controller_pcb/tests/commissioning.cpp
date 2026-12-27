// Host fault injection for the unpowered commissioning specification.
#include "../commissioning/rev_c.h"

#include <array>
#include <cassert>
#include <cstdio>
#include <utility>
#include <vector>

using rev_c::Sample;
using rev_c::State;

struct Fixture {
  std::array<uint8_t, 13> reg{};
  std::vector<std::pair<int, int>> writes;
  uint32_t ms = 1, delay = 0;
  unsigned calls = 0, fail = 0;
  bool granted = false, gate = false, fan = false, glitch = false, off = true;
  unsigned starts = 0, consumed = 0;
  int override_read = -1;
  bool drop_disable = false;
  uint8_t status_after_enable = 0;
  bool ok() {
    ms += delay;
    return ++calls != fail;
  }
  uint32_t now() const { return ms; }
  void charge(bool enable) {
    if (enable) {
      assert(consumed == 1 && !granted && reg[4] == 0x20);
      ++starts;
    }
    gate = enable;
  }
  // Model the asynchronous clear separately from sampled power. Neither
  // the enabled level nor a high clock level acts as a second rising edge.
  bool supply = true, hold_high = false, clock_high = false;
  int stuck_readback = -1;
  unsigned edges = 0, waits = 0, loss_at_wait = 0;
  void fan_power(bool good) {
    supply = good;
    if (!good)
      fan = false;
  }
  void hold(bool enable) {
    hold_high = enable;
    if (!enable)
      fan = false;
  }
  void clock_arm(bool enable) {
    if (enable && !clock_high) {
      assert(off);
      ++edges;
      if (supply && hold_high)
        fan = true;
    }
    clock_high = enable;
  }
  bool unarmed() const { return stuck_readback == -1 ? !fan : bool(stuck_readback); }
  void wait_us(unsigned n) {
    assert(n >= 10);
    if (++waits == loss_at_wait)
      fan_power(false);
    ms += delay;
  }
  bool pwm_off_verified() const { return off; }
  void pwm_off() {
    assert(!fan);
    off = true;
  }
  bool power_interrupted() { return std::exchange(glitch, false); }
  bool consume_permit() {
    if (!granted)
      return false;
    granted = false;
    ++consumed;
    return true;
  }
  bool write(uint8_t address, uint8_t value) {
    // No write to the charge registers while the external gate is high.
    assert(!gate);
    writes.emplace_back(address, value);
    if (!ok())
      return false;
    if (address == 4 && value == 0xa0 && drop_disable)
      return true;
    if (address == 4 && value == 0x20 && status_after_enable)
      reg[0] = status_after_enable;
    reg.at(address) = value;
    return true;
  }
  bool read(uint8_t address, uint8_t& value) {
    if (!ok())
      return false;
    value = reg.at(address);
    if (override_read == address)
      value ^= 1;
    if (address == 1)
      reg[1] &= ~4;
    if (address == 2)
      reg[2] = 0;
    return true;
  }
  Fixture() {
    reg[0] = 0x61;
    granted = true;
  }
};
using Charge = rev_c::Charger<Fixture>;

static Sample sample(const Fixture& f) {
  Sample s;
  s.at_ms = f.now();
  s.reservoir_mv = 4600;
  s.battery_mv = 3650;
  s.fan_mv = 4800;
  s.pack_deci_c = 250;
  s.measurements_ok = s.probes_ok = s.watchdog_proven = s.approved_cell = true;
  s.external_source_proven = s.rails_stable = true;
  return s;
}

static unsigned good_cycle() {
  Fixture f;
  Charge c(f);
  assert(c.begin(true) && !f.gate && f.reg[4] == 0xa0);
  assert(f.writes[0] == std::make_pair(0x0a, 0x40));
  assert(f.writes[1] == std::make_pair(0x04, 0xa0));
  assert(f.reg[3] == 0x32 && f.reg[5] == 0x20 && f.reg[6] == 0x56 && f.reg[7] == 0xab &&
         f.reg[8] == 0x4d && f.reg[9] == 0 && f.reg[11] == 0xe0);
  assert(c.request(sample(f)) && f.gate);
  f.reg[0] = 0x21;
  assert(c.poll(sample(f)));
  f.reg[0] = 0x41;
  f.ms += 500;
  assert(c.poll(sample(f)));
  f.reg[0] = 0x61;
  assert(!c.poll(sample(f)) && !f.gate && f.reg[4] == 0xa0);
  assert(c.state() == State::Finished && !c.request(sample(f)));
  return f.calls;
}

static void bus_faults() {
  const unsigned n = good_cycle();
  for (unsigned fail = 1; fail <= n; fail++) {
    Fixture f;
    f.fail = fail;
    Charge c(f);
    if (c.begin(true) && c.request(sample(f))) {
      f.reg[0] = 0x21;
      if (c.poll(sample(f))) {
        f.reg[0] = 0x41;
        if (c.poll(sample(f))) {
          f.reg[0] = 0x61;
          assert(!c.poll(sample(f)));
        }
      }
    }
    assert(!f.gate && c.state() == State::Fault && !c.request(sample(f)));
    assert(f.writes.back() == std::make_pair(4, 0xa0));
  }
  // Even an acknowledged but lost disable write must latch a fault.
  Fixture f;
  Charge c(f);
  assert(c.begin(true) && c.request(sample(f)));
  f.drop_disable = true;
  c.inhibit();
  assert(!f.gate && f.reg[4] == 0x20 && c.state() == State::Fault);
  std::printf("All %u I2C transfer faults and a lost disable write left GPIO16 low.\n", n);
}

static void charger_faults() {
  // A part reporting charge current while /CE is high contradicts the
  // independent inhibit. It must never qualify, even with fresh samples.
  for (uint8_t status : {0x21, 0x41}) {
    for (int phase = 0; phase < 4; ++phase) {
      Fixture f;
      Charge c(f);
      if (phase < 2) {
        f.reg[0] = status;
        assert(!c.begin(phase != 0));
      } else {
        assert(c.begin(true));
        if (phase == 2)
          f.reg[0] = status;
        else
          f.status_after_enable = status;
        assert(!c.request(sample(f)));
      }
      assert(!f.starts && !f.gate && f.reg[4] == 0xa0 && c.state() == State::Fault);
    }
  }
  {
    Fixture f;
    f.reg[0] = 0xe1;
    f.reg[1] = 0x40;
    f.reg[2] = 0x82;
    Charge c(f);
    assert(c.begin() && c.state() == State::NoCell);
    assert(!c.request(sample(f)) && !f.gate && !f.starts && f.reg[4] == 0xa0);
  }
  for (int r = 3; r <= 11; ++r) {
    Fixture f;
    Charge c(f);
    f.override_read = r;
    assert(!c.begin(true) && c.state() == State::Fault && !f.gate);
    Fixture live;
    Charge active(live);
    assert(active.begin(true) && active.request(sample(live)));
    live.reg[0] = 0x21;
    live.reg[r] ^= 1;
    assert(!active.poll(sample(live)) && !live.gate && active.state() == State::Fault);
  }
  for (auto [addr, mask] : std::array<std::pair<int, int>, 3>{{{0, 0x9f}, {1, 0xdc}, {2, 0xff}}}) {
    for (int bit = 1; bit <= 128; bit *= 2)
      if (mask & bit) {
        for (int step = 0; step < 3; step++) {
          Fixture f;
          Charge c(f);
          if (step >= 1)
            assert(c.begin(true));
          if (step == 2) {
            assert(c.request(sample(f)));
            f.reg[0] = 0x21;
          }
          f.reg[addr] ^= bit;
          if (step == 0)
            assert(!c.begin(true));
          if (step == 1)
            assert(!c.request(sample(f)));
          if (step == 2)
            assert(!c.poll(sample(f)));
          assert(c.state() == State::Fault && !f.gate && !c.request(sample(f)));
          if (addr == 1 && bit == 4)
            assert((c.status().stat1 & 4) && !(f.reg[1] & 4));
        }
      }
  }
  // Each predicate must work both at enable and while running.
  for (int stage = 0; stage < 2; stage++)
    for (int i = 0; i < 15; i++) {
      Fixture f;
      Charge c(f);
      assert(c.begin(true));
      if (stage) {
        assert(c.request(sample(f)));
        f.reg[0] = 0x21;
      }
      auto s = sample(f);
      switch (i) {
        case 0:
          s.pack_deci_c = 149;
          break;
        case 1:
          s.pack_deci_c = 351;
          break;
        case 2:
          s.probes_ok = false;
          break;
        case 3:
          s.approved_cell = false;
          break;
        case 4:
          s.battery_mv = 3399;
          break;
        case 5:
          s.battery_mv = 4051;
          break;
        case 6:
          s.reservoir_mv = 4399;
          break;
        case 7:
          s.reservoir_mv = 5251;
          break;
        case 8:
          s.external_source_proven = false;
          break;
        case 9:
          s.rails_stable = false;
          break;
        case 10:
          s.watchdog_proven = false;
          break;
        case 11:
          s.maintenance = true;
          break;
        case 12:
          s.measurements_ok = false;
          break;
        case 13:
          f.ms += 251;
          break;
        case 14:
          f.delay = 25;
          break;  // data goes stale during verification
      }
      assert(!(stage ? c.poll(s) : c.request(s)) && !f.gate);
      assert(c.state() == State::Fault && !c.request(sample(f)));
      assert(f.starts == unsigned(stage));
    }
  {
    Fixture f;
    Charge c(f);
    assert(c.begin(true) && c.request(sample(f)));
    f.reg[0] = 0x21;
    f.ms += 501;
    assert(!c.poll(sample(f)) && !f.gate);
    // Hard reset clears volatile state, but never reissues the permit.
    f.reg[0] = 0x61;
    Charge reboot(f);
    assert(reboot.begin(true) && !reboot.request(sample(f)) && !f.gate);
  }
  {
    Fixture f;
    f.ms = 0xfffffff0;
    Charge c(f);
    assert(c.begin(true) && c.request(sample(f)));
    f.reg[0] = 0x41;
    for (uint32_t t = 500; t < rev_c::kMaxChargeMs; t += 500) {
      f.ms += 500;
      assert(c.poll(sample(f)));
    }
    f.ms += 500;
    assert(!c.poll(sample(f)) && !f.gate && c.state() == State::Fault);
  }
  {
    Fixture f;
    Charge c(f);
    assert(c.begin(true) && c.request(sample(f)));
    auto s = sample(f);
    s.battery_mv = 4000;
    f.reg[0] = 0x41;
    assert(!c.poll(s) && c.state() == State::Finished && !f.gate);
  }
}

static void fan_faults() {
  for (int i = 0; i < 12; i++) {
    Fixture f;
    f.ms = 0xffffff00;
    rev_c::Fan<Fixture> fan(f);
    fan.reset();
    auto step = [&](bool pressed, bool requested = true) {
      f.ms += 250;
      return fan.poll(sample(f), pressed, requested);
    };
    for (int t = 0; t < 17; t++) assert(!step(true));  // held across boot
    assert(!step(false));
    f.off = i != 0;
    bool running = step(true);
    if (!i) {
      assert(!running && !f.fan);
      continue;
    }
    assert(running && f.fan);
    f.off = false;  // a speed was applied after arm
    auto s = sample(f);
    switch (i) {
      case 1:
        s.fan_mv = 4499;
        break;
      case 2:
        s.fan_mv = 5251;
        break;
      case 3:
        s.usb_attached = true;
        break;
      case 4:
        s.maintenance = true;
        break;
      case 5:
        f.glitch = true;
        break;
      case 6:
        f.ms += 251;
        break;
      case 7:
        f.ms += 501;
        s.at_ms = f.ms;
        break;
      case 8:
        s.watchdog_proven = false;
        break;
      case 9:
        break;  // OFF
      case 10:
        // Supply fell and recovered before the MCU saw a new sample.
        f.fan_power(false);
        f.fan_power(true);
        assert(!f.fan && f.hold_high && !f.off && !f.glitch);
        break;
      case 11:
        f.stuck_readback = 1;  // open feedback lead, IO18 pulled high
        break;
    }
    assert(!fan.poll(s, true, i != 9) && !f.fan && f.off);
    assert(!f.hold_high && !f.clock_high && f.edges == 1);
    f.stuck_readback = -1;
    for (int t = 0; t < 18; t++) assert(!step(true));
    assert(f.edges == 1);
    assert(!step(false) && step(true));
    fan.reset();
    assert(!f.fan && f.off);
  }
}
static void latch_faults() {
  for (int scenario = 0; scenario < 7; ++scenario) {
    Fixture f;
    rev_c::Fan<Fixture> fan(f);
    fan.reset();
    auto step = [&](bool press) {
      f.ms += 200;
      return fan.poll(sample(f), press, true);
    };
    for (int t = 0; t < 17; ++t) assert(!step(false));
    switch (scenario) {
      case 0:
        f.stuck_readback = 0;
        break;
      case 1:
        f.stuck_readback = 1;
        break;
      case 2:
        f.fan_power(false);
        break;  // ADC stuck high, U13 vetoes /RD
      case 3:
      case 4:
      case 5:
        f.loss_at_wait = scenario - 2;
        break;
      case 6:
        f.delay = 251;
        break;
    }
    assert(!step(true));
    assert(!f.fan && !f.hold_high && !f.clock_high && f.off);
    assert(f.edges <= 1);
    if (scenario == 0 || scenario == 6)
      assert(!f.edges);
    f.fan_power(true);
    f.stuck_readback = -1;
    f.delay = 0;
    unsigned before = f.edges;
    for (int t = 0; t < 21; ++t) assert(!step(true));
    assert(!f.fan && before == f.edges);
    assert(!step(false) && step(true));
    assert(f.fan && !f.clock_high && f.edges == before + 1);
    fan.reset();
  }
}
int main() {
  bus_faults();
  charger_faults();
  fan_faults();
  latch_faults();
  std::puts("Readback, timer, thermal, reboot, watchdog and fan interlocks passed.");
}
