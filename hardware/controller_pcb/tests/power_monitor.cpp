// Fake a DCN on the shared bus. Do not touch real hardware.
#include "../commissioning/power_log.h"

#include <cassert>
#include <cstdio>
#include <string>
#include <vector>

namespace {
using namespace rev_d;

constexpr uint16_t bus_at(int mv) { return static_cast<uint16_t>((mv / 4 << 3) | 2); }

struct Fake {
  uint16_t config = 0x399f, bus = bus_at(4800), shunt = 20000;
  uint32_t us = 100;
  bool reset = false;
  int fail = 0, slow = 0;
  std::vector<int> calls;

  uint32_t now_us() const { return us; }
  void wait_us(uint32_t t) {
    assert(t >= 1212);
    us += t;
  }
  bool step(int reg) {
    calls.push_back(reg);
    const auto n = static_cast<int>(calls.size());
    us += n == slow ? 10000 : 300;
    return n != fail;
  }
  bool read16(uint8_t address, uint8_t reg, uint16_t& value) {
    assert(address == 0x40 && reg <= 2);
    if (reset && reg == 1)
      config = 0x399f;
    value = reg == 0 ? config : reg == 1 ? shunt : bus;
    return step(reg);
  }
  bool write16(uint8_t address, uint8_t reg, uint16_t value) {
    assert(address == 0x40 && reg == 0 && value == 0x199b);
    config = value;
    return step(-1);
  }
};

struct Sink {
  std::string out;
  template <typename... Args>
  void printf(const char* fmt, Args... args) {
    char text[128];
    const int n = std::snprintf(text, sizeof(text), fmt, args...);
    assert(n > 0 && n < static_cast<int>(sizeof(text)));
    out += text;
  }
  void println(const char* text) { out += std::string(text) + "\n"; }
};

void rejection(PowerReading r, PowerStatus expected) {
  assert(r.status == expected && !r.bus_mv && !r.shunt_uv);
  assert(!r.input_uv() && !r.current_ua() && !r.feed_uw());
}

void conversion() {
  Fake f;
  f.us = UINT32_MAX - 800;
  const auto r = read_power(f);
  assert((f.calls == std::vector<int>{0, -1, 2, 1, 0}));
  assert(r.status == PowerStatus::Ok && r.bus_mv == 4800 && r.shunt_uv == 200000);
  assert(r.input_uv() == 5000000 && r.current_ua() == 200000 && r.feed_uw() == 1000000);
  f.bus = bus_at(4920);
  f.shunt = 0xfff8;
  const auto reverse = read_power(f);
  assert(reverse.status == PowerStatus::Ok && reverse.current_ua() == -80);
  assert(reverse.input_uv() == 4919920 && reverse.feed_uw() == -393);
  const auto zero = decode_power(2, 0);
  assert(zero.status == PowerStatus::Ok && zero.feed_uw() == 0);
  assert(decode_power(bus_at(15996), 31984).feed_uw() > 5000000);
  rejection(decode_power(0, 10), PowerStatus::Pending);
  rejection(decode_power(3, 10), PowerStatus::Overflow);
  rejection(decode_power(6, 10), PowerStatus::Range);
  rejection(decode_power(bus_at(16000), 0), PowerStatus::Range);
  for (int raw : {31992, -31992, 32000, -32000, 32767, -32768})
    rejection(decode_power(bus_at(5000), static_cast<uint16_t>(raw)), PowerStatus::Range);

  Sink log;
  write_row(log, 0, 4294967300LL, 3400, r, 4112, 4808);
  assert(log.out == "0,4294967300,0,3400,4800,200000,5000000,200000,1000000,4112,4808\n");
  log.out.clear();
  write_row(log, 1, 4294987300LL, 3400, {PowerStatus::Fixture, 4800, 1234}, 4112, 4808);
  assert(log.out == "1,4294987300,7,3400,,,,,,,\n");
  log.out.clear();
  write_row(log, 2, 4295007300LL, 3400, r, 4112, 6200);
  assert(log.out == "2,4295007300,6,3400,,,,,,,\n");
  for (const auto bad : {0u, 4095u, 6200u, 6600u}) {
    log.out.clear();
    write_row(log, 2, 4295007300LL, 3400, r, bad, 4808);
    assert(log.out == "2,4295007300,6,3400,,,,,,,\n");
  }
  for (bool first : {false, true}) {
    log.out.clear();
    write_row(log, 3, 60000, 3400, r, first ? -1 : 4200, first ? 4800 : -1);
    assert(log.out == "3,60000,8,3400,,,,,,,\n");
  }
  log.out.clear();
  write_row(log, 4, 80000, 3400, zero, 4200, 0);
  assert(log.out == "4,80000,0,3400,0,0,0,0,0,4200,0\n");
}

void failures() {
  for (int i = 1; i <= 5; ++i) {
    Fake f;
    f.fail = i;
    rejection(read_power(f), PowerStatus::Bus);
    assert(static_cast<int>(f.calls.size()) == i);
    Fake slow;
    slow.slow = i;
    rejection(read_power(slow), PowerStatus::Late);
    assert(static_cast<int>(slow.calls.size()) == i);
    if (i <= 2)
      assert(slow.us == 100u + 10000u + 300u * (i - 1));  // no wait after late trigger
  }
  Fake wrong;
  wrong.config = 0;
  rejection(read_power(wrong), PowerStatus::Config);
  assert(wrong.calls.size() == 1);
  Fake reset;
  reset.reset = true;
  rejection(read_power(reset), PowerStatus::Config);
  Fake f;
  assert(read_power(f).status == PowerStatus::Ok);
  f.bus &= ~2u;
  rejection(read_power(f), PowerStatus::Pending);
}
// Feed the actual UART writer into the Python importer with a known
// 5 V, 0.5 ohm source. This file exists only in the test scratch directory.
void calibration_trace() {
  Sink log;
  log.println("# SYNTHETIC host fixture");
  log.println(kLogHeader);
  for (unsigned seq = 0; seq < 20; ++seq) {
    Fake f;
    const unsigned ma = 40 * (1 + seq / 5);
    f.bus = bus_at(5000 - 3 * ma / 2);
    f.shunt = ma * 100;
    write_row(log, seq, 20000 * seq, 2800, read_power(f), 4200, 5008 - 3 * ma / 2);
  }
  std::fputs(log.out.c_str(), stdout);
}
}  // namespace

int main(int argc, char** argv) {
  if (argc == 2 && std::string(argv[1]) == "--synthetic") {
    calibration_trace();
    return 0;
  }
  conversion();
  failures();
  std::puts("Rev D power conversions, trace, reset, NACK and deadline checks passed.");
}
