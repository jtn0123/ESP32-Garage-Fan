#pragma once

// Host fault injection for the unpowered commissioning specification.
#include "../commissioning/rev_d.h"

#include <array>
#include <cassert>
#include <cstdio>
#include <utility>
#include <vector>

using rev_d::Sample;
using rev_d::State;

struct Fixture {
  std::array<uint8_t, 13> reg{};
  std::vector<std::pair<int, int>> writes;
  uint32_t ms = 1, delay = 0;
  unsigned calls = 0, fail = 0;
  bool granted = false, gate = false, fan = false, glitch = false, off = true;
  unsigned starts = 0, consumed = 0;
  int override_read = -1;
  bool drop_disable = false;
  uint8_t status_after_enable = 0, status_after_cut = 0;
  bool ok() {
    ms += delay;
    return ++calls != fail;
  }
  uint32_t now() const { return ms; }
  void charge(bool enable) {
    if (enable) {
      assert(consumed == 1 && !granted && reg[4] == 0x20);
      ++starts;
    } else if (gate) {
      // A good /CE transition clears CC/CV. Leave the other flags alone.
      reg[0] = (reg[0] & ~0x60) | (status_after_cut ? status_after_cut : 0x60);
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
  bool read_with_timeout(uint8_t address, uint8_t& value, uint32_t budget) {
    assert(gate && budget > 0);
    if (delay >= budget) {
      ms += budget;
      return false;
    }
    return read(address, value);
  }
  Fixture() {
    reg[0] = 0x61;
    granted = true;
  }
};
using Charge = rev_d::Charger<Fixture>;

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
