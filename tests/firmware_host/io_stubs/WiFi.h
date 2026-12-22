#pragma once
// A network with one Home Assistant on it, which answers `ha_state`.
#include <algorithm>
#include <cstdarg>
#include <string>
#include "Arduino.h"
constexpr int WL_CONNECTED = 3;
struct WifiStub {
  int status() { return WL_CONNECTED; }
};
inline WifiStub WiFi;
struct EspStub {
  unsigned long long getEfuseMac() { return 0xABCDEF; }
};
inline EspStub ESP;
inline std::string ha_state = "42.0", ha_host, ha_request;
inline int ha_port = 0;
class WiFiClient {
 public:
  void setTimeout(int) {}
  int connect(const char* host, uint16_t port) {
    ha_host = host;
    ha_port = port;
    reply_ = "HTTP/1.1 200 OK\r\n\r\n{\"state\":\"" + ha_state + "\"}";
    return 1;
  }
  __attribute__((format(printf, 2, 3))) void printf(const char* fmt, ...) {
    char buf[1024];
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(buf, sizeof(buf), fmt, ap);
    va_end(ap);
    ha_request = buf;
  }
  int available() { return static_cast<int>(reply_.size()); }
  bool connected() { return !reply_.empty(); }
  int read(uint8_t* out, size_t cap) {
    const size_t n = std::min(cap, reply_.size());
    std::copy_n(reply_.begin(), n, out);
    reply_.erase(0, n);
    return static_cast<int>(n);
  }

 private:
  std::string reply_;
};
