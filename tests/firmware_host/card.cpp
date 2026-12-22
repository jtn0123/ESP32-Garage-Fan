// Run the modules that keep files on the card, and the routes that hand them
// out, against a card in memory.
#include <cassert>
#include <cstring>
#include <ctime>
#include <string>
#include "SD.h"
#include "WebServer.h"
#include "net/http_tx.h"
#include "net/web_archive.h"
#include "storage/csv_row.h"
#include "storage/minute_log.h"
#include "storage/sdcard.h"

static time_t fake_now = 0;
extern "C" time_t time(time_t* out) {
  if (out)
    *out = fake_now;
  return fake_now;
}

namespace {

constexpr time_t kMorning = 1797868800;  // 2026-12-21 11:00:00 in New York
WebServer http;

/** One reading a second for `seconds`, the temperature climbing 0.01 each. */
void run_minutes(int seconds, minute_row::Second s = {}) {
  for (int i = 0; i < seconds; ++i, ++fake_now) {
    s.temp_c = 20.0f + 0.01f * static_cast<float>(fake_now % 60);
    minute_log::add(s);
  }
}

size_t lines(const std::string& text) {
  return static_cast<size_t>(std::count(text.begin(), text.end(), '\n'));
}

int get(const char* path, const char* arg = nullptr, const char* value = "") {
  http.args.clear();
  if (arg)
    http.args[arg] = value;
  sent_body.clear();
  sent_whole = false;
  http.request(path);
  return http.status ? http.status : 200;  // Chunked answers 200 by itself
}

/** Log lines until the file has been put away or `limit` is reached. */
void fill_log(int limit) {
  const std::string line(99, 'x');
  for (int i = 0; i < limit; ++i)
    assert(sdcard::append_event_line(line.c_str()));
}

}  // namespace

int main(int argc, char** argv) {
  assert(argc == 2);
  const std::string test = argv[1];
  setenv("TZ", "EST5EDT,M3.2.0,M11.1.0", 1);
  tzset();
  fake_now = kMorning;
  sdcard::mount_guarded();
  assert(sdcard::ok());
  web_archive::register_routes(http);
  const std::string today = "/minute/202612/20261221.csv";
  constexpr int kFull = 512 * 1024 / 100 + 2;

  if (test == "minute-rows") {
    minute_row::Second s;
    s.nox = 1;
    s.speed = 6;
    s.why = "nox";
    run_minutes(121, s);
    assert(card_files[today] ==
           std::string(minute_row::kHeader) +
               "1797868800,60,20.30,20.00,20.59,,,,,,,1,1,1,,,,,,,6,nox\n"
               "1797868860,60,20.30,20.00,20.59,,,,,,,1,1,1,,,,,,,6,nox\n");
  } else if (test == "minute-days") {
    // Files follow the operator's calendar, not UTC's: 23:59 is still today.
    fake_now = kMorning + 13 * 3600 - 60;
    run_minutes(121);
    assert(lines(card_files[today]) == 2);
    assert(lines(card_files["/minute/202612/20261222.csv"]) == 2);
    // A restart in the middle of a day adds to the file, header and all.
    card_files[today] = std::string(minute_row::kHeader) + "kept\n";
    fake_now = kMorning;
    run_minutes(61);
    assert(card_files[today].find("kept\n17978") != std::string::npos);
    assert(lines(card_files[today]) == 3);
  } else if (test == "minute-torn-row") {
    // Power lost mid-write: the half row keeps to its own line.
    card_dirs.insert("/minute/202612");
    card_files[today] = std::string(minute_row::kHeader) + "17978686";
    run_minutes(121);
    assert(card_files[today].find("17978686\n1797868800,60,") != std::string::npos);
    assert(lines(card_files[today]) == 4 && card_files[today].find("\n\n") == std::string::npos);
  } else if (test == "minute-no-clock") {
    fake_now = 5;
    run_minutes(180);
    assert(card_files.empty());
    fake_now = kMorning;  // the clock lands mid-boot; 1970 never reaches the card
    run_minutes(61);
    assert(card_files.size() == 1 && lines(card_files[today]) == 2);
  } else if (test == "minute-card-pulled") {
    run_minutes(61);
    card_present = false;
    run_minutes(60);
    assert(!sdcard::ok());
    const int opens = card_opens;
    run_minutes(300);
    assert(card_opens == opens);  // not hammered while it is gone
    card_present = true;
    sdcard::mount_guarded();
    run_minutes(60);
    assert(lines(card_files[today]) == 3);
  } else if (test == "minute-write-refused") {
    card_writable = false;
    run_minutes(61);
    assert(!sdcard::ok());
  } else if (test == "log-archive") {
    fill_log(kFull);
    assert(card_files["/logs/20261221.log"].size() > 512 * 1024);
    assert(lines(card_files["/events.log"]) == 1);  // the line that found it full
    fill_log(kFull);
    assert(card_files.count("/logs/20261221-2.log") == 1);
    fake_now += 86400;
    fill_log(kFull);
    assert(card_files.count("/logs/20261222.log") == 1);
    // Every line written is in exactly one of them.
    size_t kept = 0;
    for (const auto& f : card_files)
      kept += lines(f.second);
    assert(kept == 3 * static_cast<size_t>(kFull));
  } else if (test == "log-no-clock") {
    fake_now = 5;
    fill_log(kFull + 10);
    assert(card_files.size() == 1);
    fake_now = kMorning;
    fill_log(1);
    assert(card_files.count("/logs/20261221.log") == 1);
  } else if (test == "log-rename-refused") {
    fake_ms = 1000;
    card_renames = false;
    fill_log(kFull + 10);
    assert(card_files.size() == 1);
    assert(lines(card_files["/events.log"]) == static_cast<size_t>(kFull) + 10);
    card_renames = true;
    fill_log(1);  // not tried again on every line...
    assert(card_files.size() == 1);
    fake_ms += 3600001;
    fill_log(1);  // ...but an hour later
    assert(card_files.count("/logs/20261221.log") == 1);
  } else if (test == "list") {
    assert(get("/api/archive") == 200);
    assert(sent_body == "{\"first_day\":null,\"months\":[],\"logs\":[]}" && sent_whole);
    for (const char* f : {"/minute/202612/20261221.csv", "/minute/202612/20261219.csv",
                          "/minute/202701/20270101.csv", "/minute/202612/notes.txt",
                          "/climate-202611.csv", "/CLIMATE-202612.CSV", "/climate-2026.csv",
                          "/logs/20261220.log", "/logs/20261220-2.log", "/logs/junk.log",
                          "/events.log", "/events.old"}) {
      card_files[f] = "x\n";
      card_dirs.insert(parent_of(f));
    }
    card_dirs.insert("/minute");
    assert(get("/api/archive") == 200 && sent_whole);
    assert(sent_body.find("\"first_day\":\"20261219\"") != std::string::npos);
    assert(sent_body.find("\"months\":[\"202611\",\"202612\"]") != std::string::npos);
    assert(sent_body.find("\"logs\":[\"old\",\"20261220") != std::string::npos);
    assert(sent_body.find("\"20261220-2\"") != std::string::npos);
    assert(sent_body.find("junk") == std::string::npos);
  } else if (test == "downloads") {
    run_minutes(61);
    assert(get("/minute.csv", "day", "20261221") == 200 && sent_whole);
    assert(sent_body == card_files[today]);
    assert(sent_headers.find("filename=garage-fan-20261221.csv") != std::string::npos);
    assert(get("/minute.csv", "day", "20261220") == 404 && sent_body.empty());

    // The month files hold bare rows; the download adds the column names. This
    // one is longer than a read, so the pieces have to join up.
    std::string month;
    for (int i = 0; i < 400; ++i)
      month += "row " + std::to_string(i) + "\n";
    card_files["/climate-202612.csv"] = month;
    assert(get("/month.csv", "month", "202612") == 200 && sent_whole);
    assert(sent_body == storage::kCsvHeader + month);
    assert(get("/month.csv", "month", "202611") == 404);

    // deploy.sh and fantape read the plain address as they always did.
    card_files["/events.log"] = "now\n";
    card_files["/events.old"] = "before\n";
    card_files["/logs/20261220-2.log"] = "dated\n";
    assert(get("/events.log") == 200 && sent_body == "now\n" && sent_headers.empty());
    assert(get("/events.log", "part", "old") == 200 && sent_body == "before\n");
    assert(get("/events.log", "part", "20261220-2") == 200 && sent_body == "dated\n");
    assert(get("/events.log", "part", "20261220") == 404);
  } else if (test == "bad-names") {
    // Nothing a client sends reaches the filesystem unless it is a plain name.
    card_files["/secret"] = "x";
    const int opens = card_opens;
    for (const char* bad : {"", "2026122", "202612211", "20261321", "20261200", "../secret",
                            "2026/221", "2026122a", "%2e%2e"}) {
      assert(get("/minute.csv", "day", bad) == 400);
      assert(get("/month.csv", "month", bad) == 400);
      assert(get("/events.log", "part", bad) == 400);
    }
    for (const char* bad : {"20261221-", "20261221-0", "20261221-123", "20261221/../secret", "OLD"})
      assert(get("/events.log", "part", bad) == 400);
    assert(get("/minute.csv") == 400 && get("/month.csv") == 400);
    assert(card_opens == opens);
  } else if (test == "no-card") {
    sdcard::mark_unmounted();
    assert(get("/api/archive") == 503);
    assert(get("/minute.csv", "day", "20261221") == 503);
    assert(get("/month.csv", "month", "202612") == 503);
    assert(get("/events.log") == 503);
  } else if (test == "read-fails") {
    // A card that stops half way must not pass for a short day.
    card_files["/climate-202612.csv"] = std::string(5000, 'x');
    card_reads_until = 1024;
    get("/month.csv", "month", "202612");
    assert(!sent_whole);
  } else {
    assert(false);
  }
}
