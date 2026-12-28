// Delay individual GPIO operations or inject a captured dropout on the host fixture.
#include "fixture.h"

#include <iostream>
#include <type_traits>

struct Timing : Fixture {
  unsigned operation = 0, stall_at = 0, loss_at = 0;
  uint32_t stall_ms = 0;

  void checkpoint() {
    ++operation;
    if (operation == stall_at)
      ms += stall_ms;
    if (operation == loss_at)
      glitch = true;
  }
  bool unarmed() {
    checkpoint();
    return Fixture::unarmed();
  }
  bool pwm_off_verified() {
    checkpoint();
    return Fixture::pwm_off_verified();
  }
  void wait_us(unsigned us) {
    checkpoint();
    Fixture::wait_us(us);
  }
};

using Fan = rev_d::Fan<Timing>;
static_assert(!std::is_copy_constructible_v<Fan>);
static_assert(!std::is_copy_assignable_v<Fan>);

static void qualify(Fan& fan, Timing& f, bool held) {
  for (int i = 0; i < 17; ++i) {
    f.ms += 200;
    assert(!fan.poll(sample(f), held, true));
  }
  assert(!f.fan && !f.hold_high && !f.clock_high);
}

static void require_rearm(Fan& fan, Timing& f) {
  assert(!f.hold_high && !f.clock_high && !f.fan && f.off);
  const auto before = f.edges;
  qualify(fan, f, true);
  assert(f.edges == before);
  assert(!fan.poll(sample(f), false, true));
  assert(fan.poll(sample(f), true, true) && f.fan && f.edges == before + 1);
  fan.reset();
}

enum class Fault { Service, SampleAge, Dropout };

static void inject(unsigned n, bool active, Fault fault) {
  Timing f;
  f.ms = 0xfffff200;  // service test crosses the millisecond counter wrap
  Fan fan(f);
  fan.reset();
  qualify(fan, f, false);
  if (active) {
    assert(fan.poll(sample(f), true, true));
    f.off = false;  // the next poll sees an existing request
  }
  const auto before = f.operation;
  f.ms += fault == Fault::Service ? 499 : 100;
  auto reading = sample(f);
  if (fault == Fault::SampleAge)
    reading.at_ms -= 249;
  if (fault == Fault::Dropout)
    f.loss_at = before + n;
  else {
    f.stall_at = before + n;
    f.stall_ms = 2;
  }
  assert(!fan.poll(reading, true, true));
  assert(f.operation >= before + n);
  // First five checks finish before the arm pulse. Later faults must
  // clear the newly armed latch before returning any permission to run.
  assert(f.edges == unsigned(active || n > 5));
  require_rearm(fan, f);
}

static void boundary(bool service) {
  Timing f;
  Fan fan(f);
  fan.reset();
  qualify(fan, f, false);
  f.ms += rev_d::kMaxServiceGapMs - 1;
  auto s = sample(f);
  s.at_ms -= rev_d::kMaxSampleMs - 1;
  assert(fan.poll(s, true, true));
  f.off = false;
  f.ms += service ? rev_d::kMaxServiceGapMs : rev_d::kMaxSampleMs;
  s = sample(f);
  if (!service)
    s.at_ms -= rev_d::kMaxSampleMs;
  assert(!fan.poll(s, true, true));
  require_rearm(fan, f);
}

// Replay both scenarios. Either the fixture keeps the MCU alive or it
// restarts after the loss. A run request held throughout cannot re-arm.
static void field_loss(uint32_t seconds, bool reboot) {
  Timing f;
  Fan fan(f);
  fan.reset();
  qualify(fan, f, false);
  assert(fan.poll(sample(f), true, true));
  f.off = false;
  f.fan_power(false);
  assert(!f.fan);
  f.ms += seconds * 1000;
  if (reboot) {
    f.ms = 1;
    fan.reset();
  }
  f.fan_power(true);
  assert(!fan.poll(sample(f), true, true));
  require_rearm(fan, f);
}

int main() {
  unsigned count = 0;
  uint32_t seconds;
  while (std::cin >> seconds) {
    assert(seconds > 0 && seconds < UINT32_MAX / 1000);
    field_loss(seconds, false);
    field_loss(seconds, true);
    ++count;
  }
  assert(std::cin.eof() && count > 0);

  // Before hold, before the pulse and after it, plus all three waits.
  for (auto fault : {Fault::Service, Fault::SampleAge, Fault::Dropout}) {
    for (unsigned n = 1; n <= 9; ++n) inject(n, false, fault);
    inject(1, true, fault);
  }
  boundary(false);
  boundary(true);
  std::puts("Fan deadlines, delayed feedback, captured rail loss and requalification passed.");
}
