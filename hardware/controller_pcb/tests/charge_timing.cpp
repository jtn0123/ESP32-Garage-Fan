// Timing of the independent GPIO inhibit, not merely the final register state.
#include "fixture.h"

struct SlowBus : Fixture {
  unsigned live_reads = 0;
  unsigned stall_at = 0;
  uint32_t cut_at = 0;
  uint32_t enable_delay = 0;
  bool clear_timer_at_cut = false;
  std::vector<uint32_t> budgets;

  void charge(bool enable) {
    if (gate && !enable) {
      cut_at = now();
      if (clear_timer_at_cut)
        reg[1] &= ~0x04;
    }
    Fixture::charge(enable);
    if (enable)
      ms += enable_delay;
  }
  bool read(uint8_t address, uint8_t& value) {
    assert(!gate);  // all reads with the gate high must use the bounded API
    return Fixture::read(address, value);
  }
  bool read_with_timeout(uint8_t address, uint8_t& value, uint32_t budget) {
    budgets.push_back(budget);
    if (++live_reads == stall_at) {
      ms += budget;
      return false;
    }
    return Fixture::read_with_timeout(address, value, budget);
  }
};

using TimedCharge = rev_d::Charger<SlowBus>;

static void enable(TimedCharge& c, SlowBus& f) {
  assert(c.begin(true) && c.request(sample(f)));
  f.reg[0] = 0x21;
}

static void known_stop() {
  for (int mv : {4000, 4050, 4051}) {
    for (int fault : {0, 1, 2, 3, 4}) {
      SlowBus f;
      TimedCharge c(f);
      enable(c, f);
      auto s = sample(f);
      s.battery_mv = mv;
      f.delay = 100;  // transactions after cutoff cannot postpone the physical stop
      if (fault == 1 || fault == 4)
        f.reg[1] = 0x04;  // timer flag on the same sample as voltage cutoff
      f.clear_timer_at_cut = fault == 4;
      if (fault == 2)
        f.drop_disable = true;
      if (fault == 3)
        f.reg[3] ^= 1;
      assert(!c.poll(s));
      assert(f.live_reads == 0 && !f.gate && f.cut_at == s.at_ms);
      bool visible_fault = mv > 4050 || (fault && !f.clear_timer_at_cut);
      auto expected = visible_fault ? State::Fault : State::VoltageLimit;
      assert(c.state() == expected);
      c.inhibit();
      assert(c.state() == expected);
      assert(!c.request(sample(f)));
    }
  }
  for (unsigned bad_read : {1u, 2u, 3u, 4u}) {
    SlowBus f;
    TimedCharge c(f);
    enable(c, f);
    if (bad_read == 1)
      f.reg[1] = 0x04;
    if (bad_read == 2)
      f.reg[2] = 0x04;
    if (bad_read == 3)
      f.reg[0] = 0x61;  // done
    if (bad_read == 4)
      f.reg[4] ^= 1;
    f.delay = 20;
    auto s = sample(f);
    assert(!c.poll(s) && !f.gate && f.live_reads == bad_read);
    assert(f.cut_at - s.at_ms == bad_read * f.delay);
    assert(c.state() == (bad_read == 3 ? State::Finished : State::Fault));
  }
}

static void verify_inhibit() {
  for (int stop = 0; stop < 3; ++stop) {
    for (uint8_t status : {0x20, 0x40, 0x60}) {
      SlowBus f;
      TimedCharge c(f);
      enable(c, f);
      auto s = sample(f);
      f.status_after_cut = status;
      if (stop == 0) {
        c.inhibit();
      } else {
        if (stop == 1)
          s.battery_mv = 4000;
        else
          f.reg[0] = 0x61;  // chip reported done before the cut
        assert(!c.poll(s));
      }
      auto expected = stop == 1 ? State::VoltageLimit : State::Finished;
      assert(!f.gate && f.reg[4] == 0xa0 && f.cut_at == s.at_ms);
      assert(c.state() == (status == 0x60 ? expected : State::Fault));
      assert(c.status().stat0 == (status | 1));
      assert(!c.request(sample(f)) && f.starts == 1);
      if (status != 0x60) {
        f.reg[0] = 0x61;
        c.inhibit();
        assert(c.state() == State::Fault && c.status().reports_charging());
      }
    }
  }
}

static void deadlines() {
  for (uint32_t pause : {249u, 250u, 501u}) {
    SlowBus f;
    f.ms = 0xfffffff0;
    f.enable_delay = pause;
    TimedCharge c(f);
    assert(c.begin(true));
    bool ok = pause < rev_d::kMaxSampleMs;
    assert(c.request(sample(f)) == ok);
    assert(f.gate == ok && f.consumed == 1);
    if (!ok)
      assert(c.state() == State::Fault && f.cut_at == f.now() && f.reg[4] == 0xa0);
  }
  {
    // A preemption after the final read must not renew the service deadline.
    struct DelayedReturn : SlowBus {
      unsigned clocks = 0;
      uint32_t now() {
        if (gate && live_reads == 12 && ++clocks == 2)
          ms += rev_d::kMaxSampleMs;
        return ms;
      }
    } f;
    rev_d::Charger<DelayedReturn> c(f);
    assert(c.begin(true) && c.request(sample(f)));
    f.reg[0] = 0x21;
    auto s = sample(f);
    assert(!c.poll(s) && !f.gate && c.state() == State::Fault);
    assert(f.cut_at - s.at_ms == rev_d::kMaxSampleMs);
  }
  for (uint32_t age : {249u, 250u}) {
    SlowBus f;
    TimedCharge c(f);
    enable(c, f);
    auto s = sample(f);
    f.ms += age;
    f.delay = 20;
    assert(!c.poll(s) && !f.gate && c.state() == State::Fault);
    assert(f.live_reads == unsigned(age < 250) && f.cut_at - s.at_ms == 250);
  }
  for (uint32_t delay : {0u, 25u}) {
    SlowBus f;
    TimedCharge c(f);
    assert(c.begin(true));
    auto s = sample(f);
    f.delay = delay;
    if (!delay)
      f.ms += rev_d::kMaxSampleMs;
    assert(!c.request(s) && c.state() == State::Fault);
    assert(!f.gate && !f.consumed && f.granted);
  }
  // A stall on any single transfer cannot extend the sample lifetime.
  for (unsigned i = 1; i <= 12; ++i) {
    SlowBus f;
    f.ms = 0xffffffc0;
    TimedCharge c(f);
    enable(c, f);
    f.stall_at = i;
    f.delay = 15;
    auto s = sample(f);
    assert(!c.poll(s) && !f.gate && c.state() == State::Fault);
    assert(f.live_reads == i && f.cut_at - s.at_ms == rev_d::kMaxSampleMs);
    for (unsigned j = 0; j < i; ++j) assert(f.budgets[j] == rev_d::kMaxSampleMs - j * f.delay);
  }
  for (uint32_t gap : {495u, 500u, 501u}) {
    SlowBus f;
    TimedCharge c(f);
    enable(c, f);
    auto start = f.now();
    f.ms += gap;
    f.delay = 30;
    assert(!c.poll(sample(f)) && !f.gate && c.state() == State::Fault);
    assert(f.live_reads == unsigned(gap < 500));
    assert(f.cut_at - start == std::max(gap, rev_d::kMaxServiceGapMs));
  }
  SlowBus f;
  f.ms = 0xfffffff0;
  TimedCharge c(f);
  enable(c, f);
  auto start = f.now();
  while (f.now() - start < rev_d::kMaxChargeMs - 400) {
    f.ms += 400;
    assert(c.poll(sample(f)));
    f.budgets.clear();
  }
  f.ms += 395;
  f.delay = 20;
  assert(!c.poll(sample(f)) && c.state() == State::Fault);
  assert(!f.gate && f.budgets.size() == 1 && f.budgets[0] == 5);
  assert(f.cut_at - start == rev_d::kMaxChargeMs);
}

int main() {
  known_stop();
  verify_inhibit();
  deadlines();
  std::puts("Immediate voltage, status and timer cutoffs passed with slow and stalled I2C.");
}
