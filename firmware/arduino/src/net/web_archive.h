#pragma once
// The files the card keeps for good, and the routes that hand them out:
//
//   GET /api/archive               what there is: first day, months, logs
//   GET /minute.csv?day=YYYYMMDD   one local day of one-minute rows
//   GET /month.csv?month=YYYYMM    one month of five-minute rows
//   GET /events.log[?part=NAME]    the event log being written, or an old one
//
// Each file goes out in one piece, exactly as stored. The loop is blocked
// while it does (about 60 KB/s; the fan's waveform is hardware and does not
// notice), which is why the minute rows are split by day.

#include <WebServer.h>

namespace web_archive {

void register_routes(WebServer& http);

}  // namespace web_archive
