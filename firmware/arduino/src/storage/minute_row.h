#pragma once
// One minute of readings, folded into one CSV row for the card's long-term
// record (storage/minute_log).
//
// The five-minute rows are single instants, so a minute of exhaust or a short
// power spike between two of them never happened as far as the file knows. A
// minute row carries the average AND the lowest and highest second in it, plus
// how many seconds it was built from: the loop stops taking readings while it
// serves a download or repaints the panel, and a thin minute should say so.
//
// An absent reading is an EMPTY field. The five-minute file writes -999 there
// for its own parser's sake; this one is read by people and spreadsheets,
// where -999 quietly wrecks an average.
//
// Pure header (no Arduino includes) so the native test env compiles it.

#include <cmath>
#include <cstdarg>
#include <cstddef>
#include <cstdint>
#include <cstdio>

namespace minute_row {

// clang-format off
inline constexpr const char* kHeader = "epoch,seconds,temp_c,temp_c_min,temp_c_max,rh,rh_min,rh_max,voc,voc_min,voc_max,nox,nox_min,nox_max,watts,watts_min,watts_max,voc_raw,nox_raw,outside_f,speed,why\n";  // NOLINT(whitespace/line_length)
// clang-format on

/** Everything known at one second. NAN = no reading. */
struct Second {
  float temp_c = NAN;
  float rh = NAN;
  float voc = NAN;
  float nox = NAN;
  float voc_raw = NAN;
  float nox_raw = NAN;
  float watts = NAN;
  float outside_f = NAN;
  int speed = 0;
  const char* why = "";  // a string literal: kept by pointer until the row is written
};

/** Average, lowest and highest of the readings that existed. */
struct Span {
  double sum = 0;
  float lo = NAN;
  float hi = NAN;
  uint32_t n = 0;

  void add(float v) {
    if (std::isnan(v))
      return;
    if (n == 0 || v < lo)
      lo = v;
    if (n == 0 || v > hi)
      hi = v;
    sum += static_cast<double>(v);
    n++;
  }
  float avg() const { return n ? static_cast<float>(sum / n) : NAN; }
};

/** Appends fields to a fixed buffer; once one does not fit, ok() stays false. */
class RowWriter {
 public:
  RowWriter(char* out, size_t cap) : out_(out), cap_(cap) {}

  void number(float v, int decimals) {
    if (std::isnan(v))
      append(",");
    else
      append(",%.*f", decimals, static_cast<double>(v));
  }
  void span(const Span& s, int decimals) {
    number(s.avg(), decimals);
    number(s.lo, decimals);
    number(s.hi, decimals);
  }
  void append(const char* fmt, ...) __attribute__((format(printf, 2, 3))) {
    if (!ok_)
      return;
    va_list ap;
    va_start(ap, fmt);
    const int n = vsnprintf(out_ + len_, cap_ - len_, fmt, ap);
    va_end(ap);
    ok_ = n >= 0 && static_cast<size_t>(n) < cap_ - len_;
    if (ok_)
      len_ += static_cast<size_t>(n);
  }
  bool ok() const { return ok_; }
  size_t length() const { return len_; }

 private:
  char* out_;
  size_t cap_;
  size_t len_ = 0;
  bool ok_ = true;
};

/** The minute being collected. */
class Minute {
 public:
  /** The minute (epoch / 60) being filled, 0 when there is none. */
  int64_t id() const { return id_; }

  void start(int64_t id) {
    *this = Minute{};
    id_ = id;
  }

  void add(const Second& s) {
    temp_.add(s.temp_c);
    rh_.add(s.rh);
    voc_.add(s.voc);
    nox_.add(s.nox);
    watts_.add(s.watts);
    voc_raw_.add(s.voc_raw);
    nox_raw_.add(s.nox_raw);
    last_ = s;
    seconds_++;
  }

  /** The row, newline included. 0 when it would not fit: half a row would
   *  corrupt the file for every later reader. */
  size_t render(char* out, size_t cap) const {
    RowWriter w(out, cap);
    w.append("%lld,%u", static_cast<long long>(id_ * 60), static_cast<unsigned>(seconds_));
    w.span(temp_, 2);
    w.span(rh_, 1);
    w.span(voc_, 0);
    w.span(nox_, 0);
    w.span(watts_, 1);
    w.number(voc_raw_.avg(), 0);
    w.number(nox_raw_.avg(), 0);
    w.number(last_.outside_f, 1);
    w.append(",%d,%s\n", last_.speed, last_.why);
    return w.ok() ? w.length() : 0;
  }

  bool empty() const { return seconds_ == 0; }

 private:
  int64_t id_ = 0;
  uint32_t seconds_ = 0;
  Span temp_, rh_, voc_, nox_, watts_, voc_raw_, nox_raw_;
  Second last_;
};

}  // namespace minute_row
