#pragma once

#include "power_monitor.h"

namespace rev_d {

constexpr char kLogHeader[] =
    "rev_d_seq,t_us,status,elapsed_us,bus_mv,shunt_uv,j1_uv,r38_ua,feed_uw,tp3_mv,tp4_adc_mv";

template <class Log>
void write_row(Log& log, uint32_t seq, int64_t start, unsigned long elapsed,
               const PowerReading& result, int32_t tp3, int32_t tp4) {
  // The powered reservoir cannot be at zero. TP4 can reach zero when J1
  // goes away. Keep that evidence, but reject saturated or impossible ADCs.
  PowerStatus status = result.status;
  if (status == PowerStatus::Ok && (tp3 < 0 || tp4 < 0))
    status = PowerStatus::Adc;
  if (status == PowerStatus::Ok && (!tp3 || tp3 >= 6200 || tp3 % 2 || tp4 >= 6200 || tp4 % 2))
    status = PowerStatus::Range;
  log.printf("%lu,%lld,%u,%lu,", static_cast<unsigned long>(seq), static_cast<long long>(start),
             static_cast<unsigned>(status), elapsed);
  if (status == PowerStatus::Ok) {
    log.printf("%ld,%ld,%ld,%ld,%ld,%lu,%lu\n", static_cast<long>(result.bus_mv),
               static_cast<long>(result.shunt_uv), static_cast<long>(result.input_uv()),
               static_cast<long>(result.current_ua()), static_cast<long>(result.feed_uw()),
               static_cast<unsigned long>(tp3), static_cast<unsigned long>(tp4));
  } else {
    log.println(",,,,,,");  // keep the gap in the trace
  }
}

}  // namespace rev_d
