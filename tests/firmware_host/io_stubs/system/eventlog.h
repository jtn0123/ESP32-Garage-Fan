#pragma once
#include <cstdarg>
#include <cstdio>
#include <string>
#include <vector>
namespace eventlog {
inline std::vector<std::string> lines;
__attribute__((format(printf, 2, 3))) inline void log(const char* tag, const char* fmt, ...) {
  char buf[256];
  va_list ap;
  va_start(ap, fmt);
  vsnprintf(buf, sizeof(buf), fmt, ap);
  va_end(ap);
  lines.push_back(std::string(tag) + " " + buf);
}
inline void flush_tick() {}
inline int count(const std::string& text) {
  int n = 0;
  for (const auto& line : lines) n += line.find(text) != std::string::npos;
  return n;
}
}  // namespace eventlog
