#pragma once
// The Home Assistant address, split into what a socket needs. One parser for
// both ends: creds refuses to store an address net/plug could not dial, so a
// typo is an error on the settings page rather than a meter that never reads.
// Pure header (native_ha_url).
//
// Plain HTTP only, for the measured reason in net/weather.h: the ESP32-S2
// cannot afford a TLS session. An https:// address is refused, not downgraded.
#include <cctype>
#include <cstddef>
#include <cstdint>
#include <cstring>

namespace ha_url {

constexpr size_t kHostCap = 64;
constexpr uint16_t kDefaultPort = 8123;

struct Endpoint {
  char host[kHostCap];
  uint16_t port;
};

/** "http://host[:port][/]" -> host and port. False for anything else. */
inline bool parse(const char* url, Endpoint* out) {
  constexpr char kScheme[] = "http://";
  if (!url || strncmp(url, kScheme, sizeof(kScheme) - 1) != 0)
    return false;
  const char* p = url + sizeof(kScheme) - 1;
  size_t n = 0;
  while (isalnum(static_cast<unsigned char>(p[n])) || p[n] == '.' || p[n] == '-') ++n;
  if (n == 0 || n >= kHostCap)
    return false;
  memcpy(out->host, p, n);
  out->host[n] = '\0';
  out->port = kDefaultPort;
  p += n;
  if (*p == ':') {
    uint32_t port = 0;
    const char* digits = ++p;
    while (isdigit(static_cast<unsigned char>(*p)) && port <= 65535)
      port = port * 10 + static_cast<uint32_t>(*p++ - '0');
    if (p == digits || port == 0 || port > 65535)
      return false;
    out->port = static_cast<uint16_t>(port);
  }
  if (*p == '/')
    ++p;
  return *p == '\0';
}

}  // namespace ha_url
