#pragma once

// Passive diagnostics on the Rev D fixture. Never authorize charging, a
// fan command or an interlock release from these sequential conversions.
#include <cstdint>

namespace rev_d {

constexpr uint8_t kMonitorAddress = 0x40;  // INA219B, A0 and A1 grounded
// TI SBOS448G tables 2 through 6. 16 V bus, +/-320 mV, two 12-bit
// conversions, shunt first, triggered once. A write starts a fresh pair.
constexpr uint16_t kMonitorConfig = 0x199b;
constexpr uint32_t kMonitorDeadlineUs = 10000;

// Stable CSV codes. Invalid records never contain numeric measurements.
enum class PowerStatus {
  Ok = 0,
  Bus = 1,
  Config = 2,
  Late = 3,
  Pending = 4,
  Overflow = 5,
  Range = 6,
  Fixture = 7,
  Adc = 8
};

struct PowerReading {
  PowerStatus status = PowerStatus::Bus;
  int32_t bus_mv = 0;    // IN-, the TP4 side of R38
  int32_t shunt_uv = 0;  // signed, positive into the board
  int32_t input_uv() const { return bus_mv * 1000 + shunt_uv; }
  int32_t current_ua() const { return shunt_uv; }  // nominal 1 ohm
  int32_t feed_uw() const {
    return static_cast<int32_t>(static_cast<int64_t>(input_uv()) * current_ua() / 1000000);
  }
};

inline PowerReading decode_power(uint16_t bus, uint16_t shunt) {
  // Register 02h has three non-voltage bits. Do not use the Current or
  // Power registers, which require a calibration register and can read zero.
  if (bus & 1)
    return {PowerStatus::Overflow};
  if (!(bus & 2))
    return {PowerStatus::Pending};
  const int32_t mv = (bus >> 3) * 4;
  const int32_t raw = (shunt & 0x8000) ? static_cast<int32_t>(shunt) - 65536 : shunt;
  // Drop the end codes as well. A clipped peak is not a valid observation.
  if ((bus & 4) || mv >= 16000 || raw >= 31992 || raw <= -31992)
    return {PowerStatus::Range};
  return {PowerStatus::Ok, mv, raw * 10};
}

// One owner of the bus, MSB first, bounded transfers, no retries. The
// separate, inhibited fixture can wait for the ADC. Do not put blocking
// conversions into an armed control loop. All errors return empty fields.
template <class Bus>
PowerReading read_power(Bus& io) {
  const uint32_t start = io.now_us();
  const auto late = [&]() { return io.now_us() - start >= kMonitorDeadlineUs; };
  uint16_t config, bus, shunt;
  if (!io.read16(kMonitorAddress, 0, config))
    return {PowerStatus::Bus};
  if (config != 0x399f && config != kMonitorConfig)
    return {PowerStatus::Config};  // unexpected device or other writer
  if (late())
    return {PowerStatus::Late};
  if (!io.write16(kMonitorAddress, 0, kMonitorConfig))
    return {PowerStatus::Bus};
  // Don't add a conversion delay if even the earliest read would be late.
  constexpr uint32_t settle = 1300;  // 40 us wake plus two conversions of up to 586 us
  if (io.now_us() - start >= kMonitorDeadlineUs - settle)
    return {PowerStatus::Late};
  io.wait_us(settle);
  if (late())
    return {PowerStatus::Late};
  if (!io.read16(kMonitorAddress, 2, bus) || late() || !io.read16(kMonitorAddress, 1, shunt) ||
      late() || !io.read16(kMonitorAddress, 0, config))
    return {late() ? PowerStatus::Late : PowerStatus::Bus};
  if (late())
    return {PowerStatus::Late};
  if (config != kMonitorConfig)
    return {PowerStatus::Config};  // reset during the pair
  return decode_power(bus, shunt);
}

}  // namespace rev_d
