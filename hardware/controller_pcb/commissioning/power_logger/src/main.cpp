// Rev D, empty J2/J3/J6/J7, protected J1 test source, isolated UART RX
// at TP7. No cell, real fan, networking or automatic control on this target.
#include <Arduino.h>
#include <Wire.h>
#include <driver/gpio.h>
#include <esp_adc/adc_cali_scheme.h>
#include <esp_adc/adc_oneshot.h>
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

// analogReadMilliVolts also returns zero on a driver error. Read the
// conversion result separately so a disconnected source remains observable.
struct Rails {
  adc_oneshot_unit_handle_t unit{};
  adc_cali_handle_t calibration{};
  adc_channel_t reservoir{}, fan{};

  bool configure(int pin, adc_channel_t& channel) const {
    adc_unit_t id;
    adc_oneshot_chan_cfg_t config{};
    config.atten = ADC_ATTEN_DB_12;
    config.bitwidth = ADC_BITWIDTH_12;
    return adc_oneshot_io_to_channel(pin, &id, &channel) == ESP_OK && id == ADC_UNIT_1 &&
           adc_oneshot_config_channel(unit, channel, &config) == ESP_OK;
  }

  bool begin() {
    adc_oneshot_unit_init_cfg_t config{};
    config.unit_id = ADC_UNIT_1;
    if (adc_oneshot_new_unit(&config, &unit) != ESP_OK || !configure(kReservoir, reservoir) ||
        !configure(kFanRail, fan))
      return false;
    // The S3 curve is shared by channels at the same attenuation on ADC1.
    adc_cali_curve_fitting_config_t curve{};
    curve.unit_id = ADC_UNIT_1;
    curve.chan = reservoir;
    curve.atten = ADC_ATTEN_DB_12;
    curve.bitwidth = ADC_BITWIDTH_12;
    return adc_cali_create_scheme_curve_fitting(&curve, &calibration) == ESP_OK;
  }

  int32_t read_mv(adc_channel_t channel) const {
    int raw, mv;
    if (adc_oneshot_read(unit, channel, &raw) != ESP_OK || raw < 0 || raw >= 4095 ||
        adc_cali_raw_to_voltage(calibration, raw, &mv) != ESP_OK || mv < 0)
      return -1;
    return 2 * mv;
  }
};

Rails rails;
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
  ready = connected && charger.begin(false) && charger.state() == State::NoCell && fixture_ok() &&
          rails.begin();
  Serial0.begin(115200, SERIAL_8N1, 44, 43);
  const Status& s = charger.status();
  Serial0.printf("# Rev D empty fixture ready=%d STAT1=%02x FLAG=%02x STAT0=%02x\n", ready, s.stat1,
                 s.flags, s.stat0);
  Serial0.println(kLogHeader);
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
  const int32_t tp3 = ready ? rails.read_mv(rails.reservoir) : 0;
  const int32_t tp4 = ready ? rails.read_mv(rails.fan) : 0;
  const auto elapsed = static_cast<unsigned long>(esp_timer_get_time() - start);
  ready = ready && fixture_ok();
  if (!ready)
    result.status = PowerStatus::Fixture;
  else if (elapsed >= kMonitorDeadlineUs)
    result.status = PowerStatus::Late;
  write_row(Serial0, seq++, start, elapsed, result, tp3, tp4);
}
