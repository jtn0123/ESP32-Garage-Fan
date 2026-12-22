// See minute_log.h.
#include "storage/minute_log.h"

#include <Arduino.h>
#include <SD.h>

#include "storage/card_paths.h"
#include "storage/sdcard.h"
#include "system/crashlog.h"
#include "system/timeutil.h"

namespace minute_log {
namespace {

minute_row::Minute g_minute;
bool g_tail_checked = false;  // once per boot, and again after a failed write

bool put(File* f, const char* text, size_t n) {
  return f->write(reinterpret_cast<const uint8_t*>(text), n) == n;
}

// Power lost in the middle of a write leaves half a row with no line end, and
// the next row would be glued onto it. True when `path` ends that way.
bool ends_mid_row(const char* path) {
  if (!SD.exists(path))
    return false;
  File f = SD.open(path, FILE_READ);
  uint8_t last = '\n';
  if (f && f.size() > 0 && f.seek(f.size() - 1))
    f.read(&last, 1);
  if (f)
    f.close();
  return last != '\n';
}

void write_out() {
  if (!sdcard::ok())
    return;
  char row[224];
  const size_t n = g_minute.render(row, sizeof(row));
  char day[9];
  card_paths::local_day(day, static_cast<time_t>(g_minute.id() * 60));
  if (n == 0 || !card_paths::day_ok(day))
    return;
  char path[card_paths::kPathCap];
  card_paths::day_path(path, day);
  CRUMB("sd_minute");
  const bool torn = !g_tail_checked && ends_mid_row(path);
  File f = SD.open(path, FILE_APPEND, /*create=*/true);  // makes the month folder too
  bool ok = static_cast<bool>(f);
  if (ok && f.size() == 0)
    ok = put(&f, minute_row::kHeader, strlen(minute_row::kHeader));
  if (ok && torn)
    ok = put(&f, "\n", 1);
  if (ok)
    ok = put(&f, row, n);
  if (f)
    f.close();
  CRUMB_CLEAR();
  g_tail_checked = ok;
  if (!ok)
    sdcard::mark_unmounted();  // the retry ladder looks at the card again
}

}  // namespace

void add(const minute_row::Second& s) {
  if (!time_synced())
    return;
  const int64_t id = static_cast<int64_t>(time(nullptr)) / 60;
  if (id != g_minute.id()) {
    if (!g_minute.empty())
      write_out();
    g_minute.start(id);
  }
  g_minute.add(s);
}

}  // namespace minute_log
