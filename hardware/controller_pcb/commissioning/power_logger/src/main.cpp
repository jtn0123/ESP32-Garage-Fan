// Rev D, empty J2/J3/J6/J7, protected J1 test source, isolated UART RX
// at TP7. No cell, real fan, networking or automatic control on this target.
#include <Arduino.h>
#include <Wire.h>
#include <driver/gpio.h>
#include <esp_timer.h>

#include "../../rev_d.h"
#include "../../power_log.h"

#if !defined(CONFIG_IDF_TARGET_ESP32S3) || !defined(REV_D_J1_FIXTURE)
#error "The Rev D power logger requires its dedicated ESP32-S3 fixture target"
#endif

namespace {
using namespace rev_d;

void hold_low(int pin) {
  const auto output = static_cast<gpio_num_t>(pin);
  ESP_ERROR_CHECK(gpio_set_level(output, 0));
  ESP_ERROR_CHECK(gpio_set_direction(output, GPIO_MODE_OUTPUT));
}

// The charger adapter can only inhibit. It cannot grant a permit or drive
// GPIO16 high. Boot uses the shared NoCell transaction order and readback.
struct Bench {
  static void charge(bool) { hold_low(kChargeRequest); }
  static uint32_t now() { return millis(); }
  static uint32_t now_us() { return micros(); }
  static void wait_us(uint32_t us) { delayMicroseconds(us); }

  static bool send(uint8_t address, uint8_t reg, const uint8_t* data, size_t count) {
    Wire.beginTransmission(address);
    const bool queued = Wire.write(reg) == 1 && Wire.write(data, count) == count;
    return Wire.endTransmission() == 0 && queued;
  }
  static bool receive(uint8_t address, uint8_t reg, uint8_t* data, size_t count) {
    Wire.beginTransmission(address);
    const bool queued = Wire.write(reg) == 1;
    // On a failed enqueue, release the bus rather than leave a repeated start pending.
    if (Wire.endTransmission(!queued) != 0 || !queued || Wire.requestFrom(address, count) != count)
      return false;
    for (size_t i = 0; i < count; ++i) {
      const int byte = Wire.read();
      if (byte < 0)
        return false;
      data[i] = static_cast<uint8_t>(byte);
    }
    return true;
  }
  static bool write(uint8_t reg, uint8_t value) { return send(kBqAddress, reg, &value, 1); }
  static bool read(uint8_t reg, uint8_t& out) { return receive(kBqAddress, reg, &out, 1); }
  static bool read_with_timeout(uint8_t, uint8_t&, uint32_t) { return false; }  // never active
  static bool write16(uint8_t address, uint8_t reg, uint16_t value) {
    const uint8_t data[] = {static_cast<uint8_t>(value >> 8), static_cast<uint8_t>(value)};
    return send(address, reg, data, 2);
  }
  static bool read16(uint8_t address, uint8_t reg, uint16_t& out) {
    uint8_t data[2];
    if (!receive(address, reg, data, 2))
      return false;
    out = (static_cast<uint16_t>(data[0]) << 8) | data[1];
    return true;
  }
};

Bench bench;
Charger<Bench> charger(bench);
bool ready = false;
uint32_t seq = 0;
int64_t next_us = 0;

bool fixture_ok() { return digitalRead(kArmReadbackN) == HIGH && digitalRead(kUsbValid) == LOW; }
}  // namespace

void setup() {
  hold_low(kChargeRequest);
  hold_low(kFanHold);
  hold_low(kFanClock);
  hold_low(kFanPwm);
  pinMode(kArmReadbackN, INPUT_PULLUP);
  pinMode(kUsbValid, INPUT);
  const bool connected = Wire.begin(kSda, kScl, 100000);
  Wire.setTimeOut(3);
  ready = connected && charger.begin(false) && charger.state() == State::NoCell && fixture_ok();
  Serial0.begin(115200, SERIAL_8N1, 44, 43);
  const Status& s = charger.status();
  Serial0.printf("# Rev D empty fixture ready=%d STAT1=%02x FLAG=%02x STAT0=%02x\n", ready, s.stat1,
                 s.flags, s.stat0);
  Serial0.println(kLogHeader);
  if (ready) {
    analogSetAttenuation(ADC_11db);
    // Initialize both calibrated ADC channels outside the sample window.
    analogReadMilliVolts(kReservoir);
    analogReadMilliVolts(kFanRail);
  }
}

void loop() {
  const int64_t start = esp_timer_get_time();
  if (start < next_us) {
    delay(1);
    return;
  }
  next_us = start + 20000;
  ready = ready && fixture_ok();
  PowerReading result = ready ? read_power(bench) : PowerReading{PowerStatus::Fixture};
  const uint32_t tp3 = ready ? 2 * analogReadMilliVolts(kReservoir) : 0;
  const uint32_t tp4 = ready ? 2 * analogReadMilliVolts(kFanRail) : 0;
  const auto elapsed = static_cast<unsigned long>(esp_timer_get_time() - start);
  ready = ready && fixture_ok();
  if (!ready)
    result.status = PowerStatus::Fixture;
  else if (elapsed >= kMonitorDeadlineUs)
    result.status = PowerStatus::Late;
  write_row(Serial0, seq++, start, elapsed, result, tp3, tp4);
}
