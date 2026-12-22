#pragma once
// The names of the files this firmware keeps on the card for good, and the
// only place a name that arrived over HTTP is turned into a path.
//
//   /climate-202612.csv          one row per 5 minutes, one file per UTC month
//   /minute/202612/20261221.csv  one row per minute, one file per local day
//   /logs/20261221.log           a full event log, named for the day it filled
//   /logs/20261221-2.log         ...and a second one that same day
//
// Every name from a request is checked character by character before it is put
// in a path, so "../" or a stray slash can never reach the filesystem.
//
// Pure header (no Arduino includes) so the native test env compiles it.

#include <cstddef>
#include <cstdio>
#include <cstring>
#include <ctime>

namespace card_paths {

inline constexpr const char* kMinuteDir = "/minute";
inline constexpr const char* kLogDir = "/logs";
inline constexpr const char* kEventsPath = "/events.log";
/** What rotation kept before 1.32.0. Still offered; no longer written. */
inline constexpr const char* kEventsOldPath = "/events.old";
inline constexpr size_t kPathCap = 40;

/** `n` digits at `s`, as a number; -1 if any of them is not a digit. */
inline int digits(const char* s, int n) {
  int v = 0;
  for (int i = 0; i < n; i++) {
    if (s[i] < '0' || s[i] > '9')
      return -1;
    v = v * 10 + (s[i] - '0');
  }
  return v;
}

/** YYYYMM and nothing after it. */
inline bool month_ok(const char* s) {
  if (strlen(s) != 6 || digits(s, 6) < 200000)
    return false;
  const int month = digits(s + 4, 2);
  return month >= 1 && month <= 12;
}

/** YYYYMMDD and nothing after it. */
inline bool day_ok(const char* s) {
  char month[7];
  snprintf(month, sizeof(month), "%.6s", s);
  if (strlen(s) != 8 || !month_ok(month))
    return false;
  const int day = digits(s + 6, 2);
  return day >= 1 && day <= 31;
}

/** An archived log's name without its extension: YYYYMMDD, or YYYYMMDD-N. */
inline bool log_ok(const char* s) {
  char day[9];
  snprintf(day, sizeof(day), "%.8s", s);
  if (!day_ok(day))
    return false;
  const char* rest = s + 8;
  if (!*rest)
    return true;
  const size_t n = strlen(rest);
  return rest[0] == '-' && n >= 2 && n <= 3 && rest[1] != '0' &&
         digits(rest + 1, static_cast<int>(n) - 1) > 0;
}

/** The path for a name month_ok() accepted. */
inline void month_path(char (&out)[kPathCap], const char* month) {
  snprintf(out, sizeof(out), "/climate-%.6s.csv", month);
}

/** The path for a name day_ok() accepted. */
inline void day_path(char (&out)[kPathCap], const char* day) {
  snprintf(out, sizeof(out), "%s/%.6s/%.8s.csv", kMinuteDir, day, day);
}

/** The path for a name log_ok() accepted. */
inline void log_path(char (&out)[kPathCap], const char* name) {
  snprintf(out, sizeof(out), "%s/%.11s.log", kLogDir, name);
}

/** The operator's calendar day, YYYYMMDD. */
inline void local_day(char (&out)[9], time_t t) {
  struct tm tmv;
  localtime_r(&t, &tmv);
  if (strftime(out, sizeof(out), "%Y%m%d", &tmv) != 8)
    out[0] = '\0';
}

/**
 * The file name in `path` with `ext` removed, when it ends in it. FAT matches
 * names without case, and so must this. False (and out empty) otherwise.
 */
template <size_t N>
bool stem(char (&out)[N], const char* path, const char* ext) {
  out[0] = '\0';
  const char* slash = strrchr(path, '/');
  const char* base = slash ? slash + 1 : path;
  const size_t len = strlen(base);
  const size_t tail = strlen(ext);
  if (len <= tail || len - tail >= N)
    return false;
  for (size_t i = 0; i < tail; i++) {
    const char c = base[len - tail + i];
    if ((c >= 'A' && c <= 'Z' ? static_cast<char>(c + 32) : c) != ext[i])
      return false;
  }
  memcpy(out, base, len - tail);
  out[len - tail] = '\0';
  return true;
}

}  // namespace card_paths
