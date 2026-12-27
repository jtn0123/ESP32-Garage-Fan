#pragma once

// Executable commissioning specification for the Rev C fixture. This is
// deliberately outside the deployed Feather environment. No GPIO driver,
// battery approval, automatic charge request or live fan command is supplied.
#include <cstdint>

namespace rev_c {

constexpr int kSda = 38, kScl = 39, kChargeRequest = 16, kPackTemperature = 5;
constexpr int kFanHold = 7, kFanClock = 6, kArmReadbackN = 18, kFanPwm = 17;
constexpr int kFanRail = 1, kReservoir = 2, kBattery = 10, kUsbValid = 4;
constexpr uint8_t kBqAddress = 0x6a;
constexpr uint32_t kMaxSampleMs = 250;
constexpr uint32_t kMaxServiceGapMs = 500;
constexpr uint32_t kMaxChargeMs = 12u * 60u * 60u * 1000u;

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
  bool charge_ok() const {
    // VIN good, TS connected, no limit loop, voltage/TS/timer/RC flags clear.
    // Only the two charge-state bits and unused wake flags can vary.
    return (stat0 & 0x9f) == 1 && (stat1 & 0xdc) == 0 && flags == 0;
  }
};

enum class State { Cold, NoCell, Inhibited, Charging, Finished, Fault };

// IO is a fixture adapter. read/write return success and must have bounded
// timeouts. charge(false) directly drives GPIO16 low, independently of I2C.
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
    if (last_.reports_charging() || (last_.stat1 & 0x84) || (last_.flags & 0x05) ||
        (fitted && !last_.charge_ok()))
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
    if (!eligible(s) || s.battery_mv >= 4000 || !ready_while_inhibited() || !verify(kDisabled) ||
        !io_.consume_permit() || !eligible(s) || !io_.write(kCurrent, kEnabled) ||
        !verify(kEnabled) || !ready_while_inhibited() || !eligible(s))
      return stop(State::Fault);
    started_ = last_poll_ = io_.now();
    state_ = State::Charging;
    io_.charge(true);
    return true;
  }

  bool poll(const Sample& s) {
    if (state_ != State::Charging)
      return false;
    if (!running(s) || !snapshot() || !last_.charge_ok() || !verify(kEnabled) || !running(s))
      return stop(State::Fault);
    // Done and host-disabled share a status code. Both require inhibition.
    if ((last_.stat0 & 0x60) == 0x60 || s.battery_mv >= 4000)
      return stop(State::Finished);
    // Don't hold /CE active indefinitely if the part reports no charging.
    if ((last_.stat0 & 0x60) == 0 && io_.now() - started_ >= 1000)
      return stop(State::Fault);
    last_poll_ = io_.now();
    return true;
  }

  void inhibit() { stop(state_ == State::Fault ? State::Fault : State::Finished); }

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
  bool snapshot() {
    return io_.read(0x01, last_.stat1) && io_.read(0x02, last_.flags) &&
           io_.read(0x00, last_.stat0);
  }
  bool ready_while_inhibited() {
    return snapshot() && last_.charge_ok() && !last_.reports_charging();
  }
  bool verify(uint8_t current) {
    uint8_t v = 0;
    if (!io_.read(kCurrent, v) || v != current)
      return false;
    for (const auto& reg : settings) {
      if (!io_.read(reg.address, v) || v != reg.value)
        return false;
    }
    return true;
  }
  bool eligible(const Sample& s) const {
    return io_.now() - s.at_ms <= kMaxSampleMs && s.measurements_ok && s.rails_stable &&
           s.external_source_proven && s.approved_cell && s.watchdog_proven && s.probes_ok &&
           !s.maintenance && s.pack_deci_c >= 150 && s.pack_deci_c <= 350 && s.battery_mv >= 3400 &&
           s.battery_mv <= 4050 && s.reservoir_mv >= 4400 && s.reservoir_mv <= 5250;
  }
  bool running(const Sample& s) const {
    return eligible(s) && io_.now() - started_ < kMaxChargeMs &&
           io_.now() - last_poll_ <= kMaxServiceGapMs;
  }
  bool stop(State reason) {
    // Always do this first. Even a wedged bus must leave the physical
    // inhibit asserted. No further starts from either terminal state.
    io_.charge(false);
    uint8_t stopped = 0;
    bool confirmed =
        io_.write(kCurrent, kDisabled) && io_.read(kCurrent, stopped) && stopped == kDisabled;
    state_ = confirmed ? reason : State::Fault;
    return false;
  }
};

// Fan gate for commissioning. Operation requires a new button edge after
// each dropout, service session, fault or boot. No retained command replay.
template <typename IO>
class Fan {
 public:
  explicit Fan(IO& io) : io_(io) {}
  void reset() {
    // Clear before touching the clock or PWM. A high TP9 is unarmed.
    io_.hold(false);
    io_.clock_arm(false);
    io_.pwm_off();
    qualifying_ = released_ = armed_ = false;
  }
  bool poll(const Sample& s, bool arm_button, bool run_requested) {
    uint32_t now = io_.now();
    if (!run_requested || !s.measurements_ok || !s.watchdog_proven || !s.rails_stable ||
        s.usb_attached || s.maintenance || now - s.at_ms > kMaxSampleMs || s.fan_mv < 4500 ||
        s.fan_mv > 5250 || io_.power_interrupted() ||
        (qualifying_ && now - prev_ > kMaxServiceGapMs)) {
      reset();
      return false;
    }
    prev_ = now;
    if (!qualifying_) {
      reset();
      qualifying_ = true;
      start_ = now;
    }
    if (armed_) {
      // A sub-poll dropout asynchronously clears U14. No ADC sample
      // or interrupt is required for the physical AND to switch off.
      if (!io_.unarmed())
        return true;
      reset();
      return false;
    }
    if (now - start_ < 3000)
      return false;
    if (!arm_button) {
      released_ = true;
      return false;
    }
    if (!released_)
      return false;
    // Require /Q high before and low after a single explicit edge.
    // The wait times are fixture minima. Increase if settling needs it.
    if (!off_and_ready(s) || !io_.unarmed()) {
      reset();
      return false;
    }
    io_.hold(true);
    io_.wait_us(50);
    if (!io_.unarmed() || !off_and_ready(s)) {
      reset();
      return false;
    }
    io_.clock_arm(true);
    io_.wait_us(10);
    io_.clock_arm(false);
    io_.wait_us(50);
    if (io_.unarmed() || !off_and_ready(s)) {
      reset();
      return false;
    }
    armed_ = true;
    return true;
  }

 private:
  IO& io_;
  bool qualifying_ = false, released_ = false, armed_ = false;
  bool off_and_ready(const Sample& s) {
    return io_.pwm_off_verified() && !io_.power_interrupted() &&
           io_.now() - s.at_ms <= kMaxSampleMs;
  }
  uint32_t start_ = 0, prev_ = 0;
};
}  // namespace rev_c
