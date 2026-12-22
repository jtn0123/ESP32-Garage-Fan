#!/usr/bin/env bash
# Build the fan controller firmware, push it over the air, and VERIFY it came
# back confirmed.
#   scripts/deploy.sh [device-host]           # default garage-fan.local
#   FAN_OTA_TOKEN=... scripts/deploy.sh       # non-default OTA token
#   DEPLOY_VERIFY_TIMEOUT=600 scripts/deploy.sh
#
# This replaces an espota.py-based script inherited from ESP32-Temp-Sensor. That
# one could never have worked here: the fan firmware links no ArduinoOTA, so
# nothing listens on port 3232, and its verify polled espsensor/+/availability
# and a homeassistant/sensor/..._temperature/config topic that this device never
# publishes. The fan's OTA is a plain multipart POST to /update with X-Fan-Token
#
# The verify step exists because an upload "succeeding" only proves the bytes
# were written. The firmware writes to the inactive A/B slot and ota_rollback
# confirms an image only after it reaches the MQTT broker; an unconfirmed image
# is reverted after three failed boots. So the outcomes are: confirmed on the
# new version, rolled back onto the OLD version, or genuinely dark.
set -euo pipefail
HOST="${1:-garage-fan.local}"
ENV="${DEPLOY_ENV:-feather_esp32s2_fan_controller}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VERIFY_TIMEOUT="${DEPLOY_VERIFY_TIMEOUT:-300}"
pio run -d "$ROOT/firmware/arduino" -e "$ENV"

# Read the header AFTER building: generation may have changed it.
HDR="$ROOT/firmware/arduino/src/generated_config.h"
HDR_TOKEN=$(sed -n 's/^#define FAN_OTA_TOKEN "\(.*\)"$/\1/p' "$HDR" 2>/dev/null | head -1)
TOKEN="${FAN_OTA_TOKEN:-${HDR_TOKEN:-}}"
if [[ ${#TOKEN} -lt 6 || ${#TOKEN} -ge 39 || "$TOKEN" = "iliving-ota" ||
      "$TOKEN" = "pick_a_long_random_token" || "$TOKEN" = *$'\r'* || "$TOKEN" = *$'\n'* ]]; then
  echo "ABORT: set a private FAN_OTA_TOKEN (6-38 characters) before deploying."
  exit 1
fi
# Keep the secret out of URLs and curl's process arguments. Delete on exit.
AUTH_FILE=$(mktemp "${TMPDIR:-/tmp}/fan-auth.XXXXXX")
chmod 600 "$AUTH_FILE"
trap 'rm -f "$AUTH_FILE"' EXIT
printf 'X-Fan-Token: %s\n' "$TOKEN" > "$AUTH_FILE"

BIN="$ROOT/firmware/arduino/.pio/build/$ENV/firmware.bin"
[[ -f "$BIN" ]] || { echo "ABORT: no firmware.bin at $BIN"; exit 1; }

# The version this build carries. Read from the generated header rather than
# the VERSION file, because the header is what the compiler actually saw: if a
# stale build is sitting in .pio, this catches it instead of verifying against a
# number that was never flashed. Read before flashing so a failed verify can say
# which version we EXPECTED to see.
EXPECTED_FW=$(sed -n 's/^#define FW_VERSION "\(.*\)"$/\1/p' \
  "$ROOT/firmware/arduino/src/generated_config.h" 2>/dev/null | head -1)
if [[ -z "$EXPECTED_FW" ]]; then
  echo "ABORT: could not read FW_VERSION from generated_config.h."
  echo "Build first (make build) so the header exists. Without it the"
  echo "post-deploy verify would compare empty against empty and report"
  echo "VERIFIED for any device that answers."
  exit 1
fi

# Refuse to ship an image with no WiFi credentials. gen_device_header only
# WARNS on a missing WIFI_SSID (CI builds legitimately have none), and a build
# run in a shell without the repo .env sourced regenerates the header with
# empty credentials -- flashed once on 2026-08-01, which bricked the device's
# network until a USB reflash. A warning scrolled past in build output is not a
# gate; this is.
BUILT_SSID=$(sed -n 's/#define WIFI_SSID "\(.*\)"/\1/p' \
  "$ROOT/firmware/arduino/src/generated_config.h" 2>/dev/null | head -1)
if [[ -z "$BUILT_SSID" ]]; then
  echo "ABORT: the built image has an EMPTY WiFi SSID."
  echo "Source the repo .env (or set WIFI_SSID/WIFI_PASSWORD) and rebuild;"
  echo "flashing this image would leave the device unreachable over the network."
  exit 1
fi

# Which A/B slot is running now. The version alone cannot tell a redeploy of the
# same VERSION from the old image having been rolled back to.
OLD_SLOT=$(curl -s -m 5 "http://$HOST/api/state" 2>/dev/null | sed -n 's/.*"slot":"\([^"]*\)".*/\1/p' || true)  # NOSONAR: plain-HTTP LAN device, see smoke-block comment

echo "Uploading $(basename "$BIN") ($(wc -c <"$BIN" | tr -d ' ') bytes) to $HOST..."
code=$(curl -s -o /tmp/fan-ota-resp.txt -w '%{http_code}' -m 180 \
  -H "@$AUTH_FILE" -F "firmware=@$BIN" "http://$HOST/update")  # NOSONAR: plain-HTTP LAN device, see smoke-block comment
if [[ "$code" != "200" ]]; then
  echo "ABORT: /update returned HTTP $code"
  echo "  $(head -c 300 /tmp/fan-ota-resp.txt)"
  echo "  (401/403 means a wrong FAN_OTA_TOKEN)"
  exit 1
fi

echo "Uploaded; device rebooting - verifying it comes back confirmed..."

# --- verify -------------------------------------------------------------------
# /api/state carries both the running version and the A/B confirm flag, so one
# endpoint answers "is it up", "is it the new image", and "did it stick".
started=$SECONDS
deadline=$((SECONDS + VERIFY_TIMEOUT))
fw=""
slot=""
while [[ $SECONDS -lt $deadline ]]; do
  state=$(curl -s -m 5 "http://$HOST/api/state" 2>/dev/null || true)  # NOSONAR: plain-HTTP LAN device, see smoke-block comment
  if [[ -n "$state" ]]; then
    fw=$(echo "$state" | sed -n 's/.*"fw":"\([^"]*\)".*/\1/p')  # NOSONAR: plain-HTTP LAN device, see smoke-block comment
    # [a-z]*, not \(true\|false\): BRE alternation with \| is a GNU extension
    # that BSD/macOS sed does not support, so on the machine this script is
    # actually run from it matched nothing, `confirmed` stayed empty, and the
    # verify looped to its timeout. It then printed DEPLOY UNCONFIRMED --
    # telling the operator the image never reached the broker and to consider
    # power-cycling -- for a board that had confirmed in 3 seconds. The `fw`
    # line above uses plain BRE, which is why the version was read fine and
    # only the confirmation went missing. (Seen for real deploying 1.14.23.)
    confirmed=$(echo "$state" | sed -n 's/.*"confirmed":\([a-z]*\).*/\1/p')  # NOSONAR: plain-HTTP LAN device, see smoke-block comment
    slot=$(echo "$state" | sed -n 's/.*"slot":"\([^"]*\)".*/\1/p')  # NOSONAR: plain-HTTP LAN device, see smoke-block comment
    if [[ "$fw" = "$EXPECTED_FW" && "$confirmed" = "true" && -n "$OLD_SLOT" && "$slot" = "$OLD_SLOT" ]]; then
      # An upload always lands in the other slot. Same version, same slot means
      # the old image is running: not rebooted yet, or rolled back.
      echo "  still running the old image from $slot, waiting..."  # NOSONAR: plain-HTTP LAN device, see smoke-block comment
    elif [[ "$fw" = "$EXPECTED_FW" && "$confirmed" = "true" ]]; then
      # --- post-deploy smoke ---------------------------------------------------
      # The version match proves the bytes arrived; these prove the boot is
      # healthy. Added 2026-08-09 after an OTA upload starved the task watchdog
      # and panicked the board -- the old verify would still have said VERIFIED
      # on the next boot without mentioning the corpse.
      # NOSONAR on the $state consumers: S5332 traces these to the plain-HTTP
      # curl above. The target is a LAN-only ESP32 with no TLS stack; HTTP is
      # the device's only protocol, not an oversight.
      cause=$(echo "$state" | sed -n 's/.*"last_reset":"\([^"]*\)".*/\1/p')    # NOSONAR
      sd_mb=$(echo "$state" | sed -n 's/.*"sd_total_mb":\([0-9]*\).*/\1/p')   # NOSONAR
      drops=$(echo "$state" | sed -n 's/.*"drops":\([0-9]*\).*/\1/p')         # NOSONAR
      echo "  smoke: boot_cause=$cause sd_total_mb=${sd_mb:-?} wifi_drops=${drops:-?}"  # NOSONAR
      # Fail closed: fw/confirmed arrive EARLY in the JSON, so a truncated
      # response can pass the version gate with the health fields missing --
      # and an empty $cause would then sail past the panic check while
      # ${sd_mb:-0} invented a false "card not mounted". Missing evidence is
      # a failed check, not a passed one.
      if [[ -z "$cause" || -z "$sd_mb" || -z "$drops" ]]; then
        echo "SMOKE FAIL: /api/state response is missing health fields (truncated?)"
        exit 1
      fi
      # Prefix match: crashlog appends the dying breadcrumb, so the cause
      # reads "panic during sd_mount", not a bare "panic".
      case "$cause" in
        panic*)
          echo "SMOKE FAIL: this boot follows a PANIC - the new image crashed once"
          echo "already. Read $HOST/api/events before trusting it."
          exit 1
          ;;
        *)
          # every non-panic cause (sw_reset, poweron, ...) is a healthy boot
          ;;
      esac
      if [[ "$sd_mb" -eq 0 ]]; then
        echo "SMOKE WARN: SD card not mounted - the flight recorder has no"
        echo "persistence; check $HOST/api/events for the mount failure line."
      fi
      # NOSONAR below: S5332 again -- $fw is traced from the plain-HTTP curl,
      # which is this LAN-only device's only protocol (see block comment above).
      echo "VERIFIED: $HOST online, running $fw, image confirmed, smoke passed ($((SECONDS - started))s)"  # NOSONAR
      exit 0
    elif [[ "$fw" = "$EXPECTED_FW" ]]; then
      echo "  running $fw but not yet confirmed (needs the broker), waiting..."  # NOSONAR: plain-HTTP LAN device, see smoke-block comment
    elif [[ -n "$fw" ]]; then
      echo "  online but reporting $fw (want $EXPECTED_FW), waiting..."  # NOSONAR: plain-HTTP LAN device, see smoke-block comment
    fi
  fi
  sleep 5
done

if [[ -n "$fw" && -n "$OLD_SLOT" && "$slot" = "$OLD_SLOT" ]]; then
  echo "DEPLOY ROLLED BACK: $HOST is running the old image ($fw in $slot)."  # NOSONAR: plain-HTTP LAN device, see smoke-block comment
  echo "The new image never reached the broker and boot-health reverted it."
elif [[ "$fw" = "$EXPECTED_FW" ]]; then
  echo "DEPLOY UNCONFIRMED: $HOST runs $EXPECTED_FW but never confirmed the image."
  echo "It could not reach the MQTT broker; boot-health will roll it back after"
  echo "three failed boots. Check the broker before power-cycling."
elif [[ -n "$fw" ]]; then
  echo "DEPLOY ROLLED BACK: $HOST is online but reports $fw, not $EXPECTED_FW."  # NOSONAR: plain-HTTP LAN device, see smoke-block comment
  echo "The new image never reached the broker and boot-health reverted it."
else
  echo "DEPLOY UNVERIFIED: $HOST did not answer /api/state within ${VERIFY_TIMEOUT}s."
  echo "Note ESP32-S2 CDC drops serial prints unless a DTR-asserting terminal is"
  echo "attached, so a silent board is not proof of failure - try mDNS first."
fi
exit 1
