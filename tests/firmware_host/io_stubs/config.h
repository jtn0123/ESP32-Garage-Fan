#pragma once
#include "../stubs/config.h"
constexpr const char* kTopicSet = "garage/fan/set";
constexpr const char* kTopicState = "garage/fan/state";
constexpr const char* kTopicAvail = "garage/fan/availability";
constexpr const char* kTopicClimate = "garage/climate";
constexpr const char* kTopicAlert = "garage/fan/alert";
constexpr uint32_t kMqttGraceMs = 10000;
#define FAN_PLUG_POWER_ENTITY "sensor.power"
#define FAN_PLUG_VOLT_ENTITY "sensor.volts"
