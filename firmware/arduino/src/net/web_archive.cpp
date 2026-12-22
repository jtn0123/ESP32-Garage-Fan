// See web_archive.h.
#include "net/web_archive.h"

#include <Arduino.h>
#include <SD.h>

#include <cstdio>
#include <cstring>

#include "esp_task_wdt.h"
#include "generated_wire.h"
#include "net/http_tx.h"
#include "storage/card_paths.h"
#include "storage/csv_row.h"
#include "storage/sdcard.h"
#include "system/crashlog.h"

namespace web_archive {
namespace {

WebServer* g_http = nullptr;

void refuse(int code, const char* why) {
  char body[96];
  snprintf(body, sizeof(body), "{\"error\":\"%s\"}", why);
  g_http->send(code, "application/json", body);
}

/** Send `path` whole, after `head` (a header line the file does not carry). */
void send_file(const char* path, const char* mime, const char* save_as, const char* head,
               const char* missing) {
  CRUMB("sd_send");
  File f = SD.open(path, FILE_READ);
  if (!f || f.isDirectory()) {
    if (f)
      f.close();
    CRUMB_CLEAR();
    refuse(404, missing);
    return;
  }
  char disposition[96];
  snprintf(disposition, sizeof(disposition), "Content-Disposition: attachment; filename=%s\r\n",
           save_as);
  http_tx::Chunked tx(g_http->client(), mime, save_as[0] ? disposition : "");
  tx.print(head);
  char buf[512];
  size_t left = f.size();
  while (left > 0 && tx.ok()) {
    const int got =
        f.read(reinterpret_cast<uint8_t*>(buf), left < sizeof(buf) ? left : sizeof(buf));
    if (got <= 0)
      break;
    tx.write(buf, static_cast<size_t>(got));
    left -= static_cast<size_t>(got);
    esp_task_wdt_reset();  // half a megabyte through a slow peer takes a while
  }
  f.close();
  CRUMB_CLEAR();
  // A card that stopped answering half way must not look like a short day.
  if (left > 0)
    tx.abort();
  else
    tx.end();
}

/** False, and answered, when there is no card to read. */
bool card_ready() {
  if (sdcard::ok())
    return true;
  refuse(503, "sd card not mounted");
  return false;
}

void handle_minute() {
  const String day = g_http->arg("day");
  if (!card_paths::day_ok(day.c_str())) {
    refuse(400, "day must be YYYYMMDD");
    return;
  }
  if (!card_ready())
    return;
  char path[card_paths::kPathCap], save_as[40];
  card_paths::day_path(path, day.c_str());
  snprintf(save_as, sizeof(save_as), "garage-fan-%.8s.csv", day.c_str());
  send_file(path, "text/csv", save_as, "", "no one-minute readings for that day");
}

void handle_month() {
  const String month = g_http->arg("month");
  if (!card_paths::month_ok(month.c_str())) {
    refuse(400, "month must be YYYYMM");
    return;
  }
  if (!card_ready())
    return;
  char path[card_paths::kPathCap], save_as[40];
  card_paths::month_path(path, month.c_str());
  snprintf(save_as, sizeof(save_as), "garage-fan-%.6s.csv", month.c_str());
  send_file(path, "text/csv", save_as, storage::kCsvHeader, "no readings for that month");
}

// The whole flight-recorder file, not the 2 KB tail /api/events?sd=1 gives.
// Without `part` it is the log being written, served inline as it always was:
// deploy checks and tools/fantape read it that way.
void handle_events_file() {
  const String part = g_http->arg("part");
  const bool old = part == "old";
  if (g_http->hasArg("part") && !old && !card_paths::log_ok(part.c_str())) {
    refuse(400, "no such log");
    return;
  }
  if (!card_ready())
    return;
  if (!g_http->hasArg("part")) {
    send_file(card_paths::kEventsPath, "text/plain", "", "", "no events.log");
    return;
  }
  char path[card_paths::kPathCap], save_as[40];
  snprintf(path, sizeof(path), "%s", card_paths::kEventsOldPath);
  if (!old)
    card_paths::log_path(path, part.c_str());
  snprintf(save_as, sizeof(save_as), "garage-fan-log-%.11s.txt", part.c_str());
  send_file(path, "text/plain", save_as, "", "no such log");
}

using Valid = bool (*)(const char*);

/**
 * Call `each` with the name (extension removed) of every entry in `dir` that
 * `valid` accepts. By name only: opening each one, as openNextFile does, would
 * cost a card round trip per file across years of them.
 */
template <class Each>
void for_each_name(const char* dir, const char* ext, Valid valid, Each each) {
  File d = SD.open(dir);
  if (d && d.isDirectory()) {
    uint16_t seen = 0;
    for (String path = d.getNextFileName(); path.length() > 0; path = d.getNextFileName()) {
      if ((++seen & 0x3F) == 0)
        esp_task_wdt_reset();
      char name[24];
      if (card_paths::stem(name, path.c_str(), ext) && valid(name))
        each(name);
    }
  }
  if (d)
    d.close();
}

/** The smallest valid name in `dir`, which for these names is the earliest. */
void earliest(char (&out)[24], const char* dir, const char* ext, Valid valid) {
  out[0] = '\0';
  for_each_name(dir, ext, valid, [&out](const char* name) {
    if (!out[0] || strcmp(name, out) < 0)
      snprintf(out, sizeof(out), "%s", name);
  });
}

bool climate_month(const char* name) {
  return strncasecmp(name, "climate-", 8) == 0 && card_paths::month_ok(name + 8);
}

void handle_archive() {
  if (!card_ready())
    return;
  CRUMB("sd_list");
  char month[24], day[24] = "";
  earliest(month, card_paths::kMinuteDir, "", card_paths::month_ok);
  if (month[0]) {
    char dir[card_paths::kPathCap];
    snprintf(dir, sizeof(dir), "%s/%s", card_paths::kMinuteDir, month);
    earliest(day, dir, ".csv", card_paths::day_ok);
  }
  http_tx::Chunked tx(g_http->client(), "application/json");
  if (day[0])
    tx.printf("{" WK_FIRST_DAY "\"%s\"," WK_MONTHS "[", day);
  else
    tx.print("{" WK_FIRST_DAY "null," WK_MONTHS "[");
  const char* comma = "";
  for_each_name("/", ".csv", climate_month, [&](const char* name) {
    tx.printf("%s\"%s\"", comma, name + 8);
    comma = ",";
  });
  tx.print("]," WK_LOGS "[");
  comma = "";
  if (SD.exists(card_paths::kEventsOldPath)) {
    tx.print("\"old\"");
    comma = ",";
  }
  for_each_name(card_paths::kLogDir, ".log", card_paths::log_ok, [&](const char* name) {
    tx.printf("%s\"%s\"", comma, name);
    comma = ",";
  });
  tx.print("]}");
  tx.end();
  CRUMB_CLEAR();
}

}  // namespace

void register_routes(WebServer& http) {
  g_http = &http;
  http.on("/api/archive", handle_archive);
  http.on("/minute.csv", handle_minute);
  http.on("/month.csv", handle_month);
  http.on("/events.log", handle_events_file);
}

}  // namespace web_archive
