#pragma once
// A client and its broker in one: retained messages are remembered, a
// subscriber is handed the retained one, and hears its own publishes.
#include <deque>
#include <map>
#include <string>
#include <utility>
#include "WiFi.h"
struct Broker {
  bool session = false;
  std::map<std::string, std::string> retained;
  std::string subscribed;
  std::deque<std::pair<std::string, std::string>> inbox;
  void publish(const std::string& topic, const std::string& payload, bool retain) {
    if (retain)
      retained[topic] = payload;
    if (session && topic == subscribed)
      inbox.push_back({topic, payload});
  }
  void drop() {
    session = false;
    subscribed.clear();
    inbox.clear();
  }
};
inline Broker broker;
class PubSubClient {
 public:
  using Callback = void (*)(char*, uint8_t*, unsigned int);
  explicit PubSubClient(WiFiClient&) {}
  void setServer(const char*, uint16_t) {}
  void setCallback(Callback cb) { cb_ = cb; }
  void setKeepAlive(int) {}
  bool connected() { return broker.session; }
  int state() { return broker.session ? 0 : -3; }
  bool connect(const char*, const char*, const char*, const char*, int, bool, const char*) {
    return broker.session = true;
  }
  bool publish(const char* topic, const char* payload, bool retain) {
    broker.publish(topic, payload, retain);
    return true;
  }
  bool subscribe(const char* topic) {
    broker.subscribed = topic;
    if (broker.retained.count(topic))
      broker.inbox.push_back({topic, broker.retained[topic]});
    return true;
  }
  bool loop() {
    while (!broker.inbox.empty()) {
      auto [topic, payload] = broker.inbox.front();
      broker.inbox.pop_front();
      cb_(topic.data(), reinterpret_cast<uint8_t*>(payload.data()),
          static_cast<unsigned int>(payload.size()));
    }
    return true;
  }

 private:
  Callback cb_ = nullptr;
};
