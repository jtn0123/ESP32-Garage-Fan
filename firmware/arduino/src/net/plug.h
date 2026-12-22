#pragma once
// The Tapo P110M watt meter on the fan's supply, polled out of Home
// Assistant. This is the fan link's ONLY feedback: the control wire is
// fire-and-forget (no tach, no ack -- PROTOCOL.md), and on 2026-08-13 the fan
// ran at full power for a day while everything on this device honestly said
// OFF. A watt reading that disagrees with the commanded speed is the one
// signal that can catch that class of failure.
//
// Why via HA and not the plug directly: the P110M's native protocol is
// "TPAP", newer than anything python-kasa or any open client speaks; the plug
// is Matter-commissioned into HA, and HA's REST API is the supported way to
// read it. The address and token live in NVS beside the WiFi details
// (net/creds.h). They used to be compiled in, so the published release image
// -- built without anyone's .env -- installed with the meter silently gone.
// Transport is plain HTTP on the LAN for the same measured mbedtls reason as
// net/weather.h, so the token crosses the network readable.
#include <stddef.h>
#include <stdint.h>

#include "net/plug_window.h"

namespace plug {

/** True when a Home Assistant address and token are stored: polling is on. */
bool enabled();

/** Rate-limited poll; call from the loop once WiFi is up. */
void tick();

/** Latest measured draw in watts, or NAN before the first good read. */
float watts();

/** Latest mains voltage, or NAN. */
float volts();

/** Seconds since the last good read, or -1 before the first. */
int32_t age_s();

/**
 * Does the measured draw agree with the commanded speed?
 *  +1 agree, -1 DISAGREE (sustained), 0 cannot say (stale reading, speed
 * changed too recently, or the poller is disabled).
 *
 * The band is generous on purpose -- adjacent speeds overlap at the low end
 * of the table and mains voltage moves the draw a few percent. This exists to
 * catch "commanded 0, pulling 40 W", not to grade the calibration.
 */
int verdict();

/** Expected draw for a speed, from the measured baseline table. */
float expected_w(int speed);

/**
 * The speed the MEASURED draw implies, or -1 with no reading.
 *
 * The number the 2026-08-20 tape never carried: the fan pulled ~45 W all
 * night -- the speed-12 level -- while every line reported the commanded 10.
 */
int measured_speed();

/**
 * The cycling profile (net/plug_cycle.h): true while the meter shows the fan
 * switching itself on and off -- four or more confirmed run/stop flips in ten
 * minutes -- with ONE speed held the whole time. Distinct from verdict -1,
 * which is "steadily wrong": on 2026-08-20 the fan cycled all night at a
 * held speed 10 and the verdict only flapped.
 */
bool cycling();

/** Confirmed run/stop flips inside the last ten minutes; 0 when steady. */
uint8_t flips();

/** What the meter saw across one 5-minute history bucket. */
struct Bucket {
  int8_t flips;  // confirmed run/stop flips; -1 = no meter / never answered
  float min_w;   // lowest and highest reading in the bucket, NAN when none.
  float max_w;   // The chart draws the RANGE: a single snapshot per bucket is
                 // what aliased the 2026-08-20 cycling into jitter.
};

/**
 * The bucket since the previous call, and start a new one. Called by the
 * 5-minute sample so the history row records what happened BETWEEN rows
 * rather than one instant of it.
 */
Bucket take_bucket();

/** Seconds between meter polls -- the trace's sample spacing. */
uint16_t poll_interval_s();

/** Raw polls behind /api/plugtrace: 15 min of 15 s samples, oldest first. */
uint8_t trace_count();
Reading trace_at(uint8_t i);

/**
 * The retained kTopicAlert payload for the CURRENT verdict:
 * {"kind":"plug_disagree","speed":N,"expect_w":X,"measured_w":Y} or
 * {"kind":"ok"}, or {"kind":"unknown"} without a usable reading. Published
 * whenever what it last said stops being true and re-asserted on every broker
 * connect, so the retained value never outlives the condition. Only for
 * publishing: it records what the topic now says.
 */
void alert_json(char* out, size_t cap);

}  // namespace plug
