#pragma once

// Executable commissioning specification for the Rev D fixture. This is
// deliberately outside the deployed Feather environment. No GPIO driver,
// battery approval, automatic charge request or live fan command is supplied.
#include <algorithm>
#include <cstdint>

namespace rev_d {

constexpr int kSda = 38, kScl = 39, kChargeRequest = 16, kPackTemperature = 5;
constexpr int kFanHold = 7, kFanClock = 6, kArmReadbackN = 18, kFanPwm = 17;
constexpr int kFanRail = 1, kReservoir = 2, kBattery = 10, kUsbValid = 4;
constexpr uint8_t kBqAddress = 0x6a;
constexpr uint32_t kMaxSampleMs = 250;
constexpr uint32_t kMaxServiceGapMs = 500;
constexpr uint32_t kMaxChargeMs = 12u * 60u * 60u * 1000u;
// GPIO1 readings of TP4. These allow for 1% dividers and 50 mV at the ADC,
// so an approved 4.75-5.25 V source is never refused. The real TP4 can be
// 4.21-5.56 V. The low end stays above the U13 trip. Neither limit protects
// hardware from the source. board_contract.py checks the margins.
constexpr int kMinFanMv = 4350, kMaxFanMv = 5400;

struct Sample {
  // Timestamp of the oldest reading (wrapping monotonic milliseconds).
  uint32_t at_ms = 0;
  int reservoir_mv = 0, battery_mv = 0, pack_deci_c = 0, fan_mv = 0;
  bool measurements_ok = false;
  bool rails_stable = false;
  // Independent external-source qualification, never inferred from the
  // reservoir, charger PGOOD or the mere presence of a USB host.
  bool external_source_proven = false;
  bool approved_cell = false;
  bool watchdog_proven = false;
  bool probes_ok = false;
  bool usb_attached = false;
  bool maintenance = false;
};

struct Status {
  uint8_t stat0 = 0, stat1 = 0, flags = 0;
  bool reports_charging() const {
    // CHG_STAT 01 is constant current, 10 is constant voltage. Neither
    // is consistent with a board that still has the hardware gate off.
    return (stat0 & 0x60) == 0x20 || (stat0 & 0x60) == 0x40;
  }
  bool stat1_ok() const { return (stat1 & 0xdc) == 0; }
  bool charge_ok() const {
    // VIN good, TS connected, no limit loop, voltage/TS/timer/RC flags clear.
    // Only the two charge-state bits and unused wake flags can vary.
    return (stat0 & 0x9f) == 1 && stat1_ok() && flags == 0;
  }
  bool inhibited_ok(bool fitted) const {
    if (reports_charging())
      return false;
    // The empty fixture can report an open TS, battery UVLO and input
    // limits during the ramp. Still require good VIN, no active limit
    // and no thermal, overvoltage, overcurrent or timer fault.
    return fitted ? charge_ok() : (stat0 & 0x1f) == 1 && !(stat1 & 0x84) && !(flags & 0x0d);
  }
};

// VoltageLimit records why the host inhibited. A /CE transition can
// clear timer evidence, so it cannot establish a normal charger finish.
enum class State { Cold, NoCell, Inhibited, Charging, Finished, Fault, VoltageLimit };

// IO is a fixture adapter. read/write return success and must have bounded
// timeouts. While charging, read_with_timeout(addr, out, ms) must also
// honor the remaining time across retries. Never recover a stuck bus
// while the gate is high. charge(false) directly drives GPIO16 low.
// consume_permit() atomically spends a single operator authorization in
// persistent storage BEFORE any charge enable. A reset cannot restore it.
template <typename IO>
class Charger {
 public:
  explicit Charger(IO& io) : io_(io) {}
  Charger(const Charger&) = delete;
  Charger& operator=(const Charger&) = delete;
  State state() const { return state_; }
  const Status& status() const { return last_; }

  bool begin(bool fitted = false) {
    io_.charge(false);
    if (state_ != State::Cold)
      return stop(State::Fault);
    // Disarm the possible plug-in reset before starting radios or display.
    // Preserve evidence from the read-to-clear registers before configuration.
    if (!io_.write(0x0a, 0x40) || !snapshot())
      return stop(State::Fault);
    if (!last_.inhibited_ok(fitted))
      return stop(State::Fault);
    if (!io_.write(kCurrent, kDisabled))
      return stop(State::Fault);
    for (const auto& reg : settings) {
      if (reg.address != 0x0a && !io_.write(reg.address, reg.value))
        return stop(State::Fault);
    }
    if (!verify(kDisabled))
      return stop(State::Fault);
    state_ = fitted ? State::Inhibited : State::NoCell;
    return true;
  }

  // Only an explicit, attended start calls this. A probe on an empty board
  // cannot turn the no-cell configuration into a charging configuration.
  bool request(const Sample& s) {
    if (state_ != State::Inhibited) {
      if (state_ == State::Charging)
        return stop(State::Fault);
      return false;
    }
    if (!eligible(s) || s.battery_mv >= 4000 || !ready_while_inhibited() || !verify(kDisabled))
      return stop(State::Fault);
    // Recheck after the bus and after the durable permit operation. A
    // stalled preflight should not use up an unspent authorization.
    if (!eligible(s) || !io_.consume_permit() || !eligible(s))
      return stop(State::Fault);
    if (!io_.write(kCurrent, kEnabled) || !verify(kEnabled) || !ready_while_inhibited() ||
        !eligible(s))
      return stop(State::Fault);
    started_ = last_poll_ = io_.now();
    state_ = State::Charging;
    io_.charge(true);
    if (!remaining_ms(s, io_.now()))
      return stop(State::Fault);
    return true;
  }

  bool poll(const Sample& s) {
    if (state_ != State::Charging)
      return false;
    if (!eligible(s) || !remaining_ms(s, io_.now()))
      return stop(State::Fault);
    // The ADC alone is enough to cut power to the gate. Read any pending
    // faults only after inhibiting, so a slow bus cannot postpone the stop.
    if (s.battery_mv >= 4000)
      return stop(State::VoltageLimit);
    if (!snapshot(&s) || !last_.charge_ok())
      return stop(State::Fault);
    // Done and host-disabled share a status code. Both require inhibition.
    if ((last_.stat0 & 0x60) == 0x60)
      return stop(State::Finished);
    // Don't hold /CE active indefinitely if the part reports no charging.
    if ((last_.stat0 & 0x60) == 0 && io_.now() - started_ >= 1000)
      return stop(State::Fault);
    if (!verify(kEnabled, &s))
      return stop(State::Fault);
    const uint32_t done = io_.now();
    if (!remaining_ms(s, done))
      return stop(State::Fault);
    last_poll_ = done;
    return true;
  }

  void inhibit() {
    if (state_ == State::Cold)
      stop(State::Fault);
    else if (state_ == State::Charging || state_ == State::Inhibited)
      stop(State::Finished);
    else
      stop(state_);
  }

 private:
  static constexpr uint8_t kCurrent = 0x04, kDisabled = 0xa0, kEnabled = 0x20;
  struct Setting {
    uint8_t address, value;
  };
  // BQ25186, SLUSF69A tables 6-13 through 6-21. The independent MCU
  // watchdog is mandatory since a charger register reset restores 4.2 V.
  static constexpr Setting settings[] = {
      {0x0a, 0x40},  // SYS 4.5 V, normal path, VDPPM active
      {0x09, 0x00},  // no push-button action on the TS lead
      {0x03, 0x32},  // 4.00 V
      {0x05, 0x20},  // 10% termination, tracking VINDPM, thermal regulation
      {0x06, 0x56},  // 1 A battery overcurrent setting, 3 V UVLO
      {0x08, 0x4d},  // 500 mA input limit, U2 is the upstream source limit
      {0x0b, 0xe0},  // TS nominal cold/hot 5/45 C, cool/warm active
      {0x07, 0xab},  // TS auto, 3 V precharge, 200 mV recharge, 12 h, no 2x
  };
  IO& io_;
  State state_ = State::Cold;
  Status last_{};
  uint32_t started_ = 0, last_poll_ = 0;
  uint32_t remaining_ms(const Sample& s, uint32_t now) const {
    const uint32_t age = now - s.at_ms, gap = now - last_poll_, run = now - started_;
    if (age >= kMaxSampleMs || gap >= kMaxServiceGapMs || run >= kMaxChargeMs)
      return 0;
    return std::min({kMaxSampleMs - age, kMaxServiceGapMs - gap, kMaxChargeMs - run});
  }
  bool read(uint8_t address, uint8_t& value, const Sample* active) {
    if (!active)
      return io_.read(address, value);
    const uint32_t budget = remaining_ms(*active, io_.now());
    return budget && io_.read_with_timeout(address, value, budget) &&
           remaining_ms(*active, io_.now());
  }
  bool snapshot(const Sample* active = nullptr) {
    // STAT1 and FLAG are read-to-clear. Stop on the first known fault
    // while live. With the gate off, capture all three registers.
    last_ = {};
    return read(0x01, last_.stat1, active) && (!active || last_.stat1_ok()) &&
           read(0x02, last_.flags, active) && (!active || !last_.flags) &&
           read(0x00, last_.stat0, active);
  }
  bool ready_while_inhibited() { return snapshot() && last_.inhibited_ok(true); }
  bool verify(uint8_t current, const Sample* active = nullptr) {
    uint8_t v = 0;
    if (!read(kCurrent, v, active) || v != current)
      return false;
    for (const auto& reg : settings) {
      if (!read(reg.address, v, active) || v != reg.value)
        return false;
    }
    return true;
  }
  bool eligible(const Sample& s) const {
    return io_.now() - s.at_ms < kMaxSampleMs && s.measurements_ok && s.rails_stable &&
           s.external_source_proven && s.approved_cell && s.watchdog_proven && s.probes_ok &&
           !s.maintenance && s.pack_deci_c >= 150 && s.pack_deci_c <= 350 && s.battery_mv >= 3400 &&
           s.battery_mv <= 4050 && s.reservoir_mv >= 4400 && s.reservoir_mv <= 5250;
  }
  bool stop(State reason) {
    // Always do this first. Even a wedged bus must leave the physical
    // inhibit asserted. No further starts from any terminal state.
    io_.charge(false);
    bool confirmed = io_.write(kCurrent, kDisabled) && verify(kDisabled);
    // A register echo alone cannot confirm shutdown. Keep the first
    // evidence on a fault, including read-to-clear flags.
    if (confirmed && reason != State::Fault)
      confirmed = snapshot() && last_.inhibited_ok(reason != State::NoCell);
    state_ = confirmed ? reason : State::Fault;
    return false;
  }
};

// Fan gate for commissioning. Operation requires a new button edge after
// each dropout, service session, fault or boot. No retained command replay.
// IO must bound every operation. power_interrupted() consumes a latched
// loss indication from the fixture, independent of TP9 and the filtered ADC.
template <typename IO>
class Fan {
 public:
  explicit Fan(IO& io) : io_(io) {}
  Fan(const Fan&) = delete;  // Qualification belongs to one owner of the physical gate.
  Fan& operator=(const Fan&) = delete;
  void reset() {
    // Clear before touching the clock or PWM. A high TP9 is unarmed.
    io_.hold(false);
    io_.clock_arm(false);
    io_.pwm_off();
    qualifying_ = released_ = armed_ = false;
  }
  bool poll(const Sample& s, bool arm_button, bool run_requested) {
    if (!run_requested || !s.measurements_ok || !s.watchdog_proven || !s.rails_stable ||
        s.usb_attached || s.maintenance || s.fan_mv < kMinFanMv || s.fan_mv > kMaxFanMv ||
        io_.power_interrupted())
      return reject();
    const uint32_t now = io_.now();
    if (!timely(s, now))
      return reject();
    if (!qualifying_) {
      reset();
      qualifying_ = true;
      start_ = prev_ = now;
      return false;
    }
    if (armed_)
      return confirm(s);

    const bool stable = now - start_ >= 3000;
    if (stable && !arm_button)
      released_ = true;
    if (!stable || !arm_button || !released_) {
      prev_ = now;
      return false;
    }

    // Keep the previous poll's deadline through the entire pulse sequence.
    // Check after reading /Q and PWM, before the only edge that can arm U14.
    if (!ready_for_edge(s))
      return reject();
    io_.hold(true);
    io_.wait_us(50);
    if (!ready_for_edge(s))
      return reject();
    io_.clock_arm(true);
    io_.wait_us(10);
    io_.clock_arm(false);
    if (io_.power_interrupted() || !timely(s, io_.now()))
      return reject();
    io_.wait_us(50);
    return confirm(s);
  }

 private:
  IO& io_;
  bool qualifying_ = false, released_ = false, armed_ = false;
  uint32_t start_ = 0, prev_ = 0;

  bool timely(const Sample& s, uint32_t now) const {
    return now - s.at_ms < kMaxSampleMs && (!qualifying_ || now - prev_ < kMaxServiceGapMs);
  }
  bool ready_for_edge(const Sample& s) {
    return io_.unarmed() && io_.pwm_off_verified() && !io_.power_interrupted() &&
           timely(s, io_.now());
  }
  bool confirm(const Sample& s) {
    // Once running, a sub-poll dropout clears U14 even if the ADC misses it.
    if (io_.unarmed() || (!armed_ && !io_.pwm_off_verified()) || io_.power_interrupted())
      return reject();
    const uint32_t now = io_.now();
    if (!timely(s, now))
      return reject();
    prev_ = now;
    armed_ = true;
    return true;
  }
  bool reject() {
    reset();
    return false;
  }
};
}  // namespace rev_d
