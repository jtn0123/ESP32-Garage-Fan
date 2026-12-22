#pragma once
// The real framing (net/chunked_writer.h has its own native test) reduced to
// what a client would end up holding.
#include <cstdarg>
#include <string>
#include "WebServer.h"
inline std::string sent_body, sent_type, sent_headers;
inline bool sent_whole = false;
namespace http_tx {
class Chunked {
 public:
  Chunked(int, const char* mime, const char* headers = "") {
    sent_body.clear();
    sent_type = mime;
    sent_headers = headers;
    sent_whole = false;
  }
  bool write(const char* p, size_t n) {
    sent_body.append(p, n);
    return true;
  }
  bool print(const char* s) { return write(s, std::char_traits<char>::length(s)); }
  bool printf(const char* fmt, ...) __attribute__((format(printf, 2, 3))) {
    char tmp[160];
    va_list ap;
    va_start(ap, fmt);
    const int n = vsnprintf(tmp, sizeof(tmp), fmt, ap);
    va_end(ap);
    return write(tmp, static_cast<size_t>(n));
  }
  void end() { sent_whole = true; }
  void abort() { sent_whole = false; }
  bool ok() const { return true; }
};
}  // namespace http_tx
