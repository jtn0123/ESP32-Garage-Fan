// Typed wrappers over the firmware's HTTP surface.
//
// Every call funnels through json() so a 404 or a truncated body becomes a
// thrown Error the caller can handle, rather than `undefined` propagating into
// the render and showing up as NaN three functions later.

import type {
  ApiError,
  Archive,
  Boots,
  DeviceInfo,
  DeviceState,
  DisplayFrame,
  History,
  Sensors,
  Stats,
} from './types.js';

/**
 * The controller answered, and the answer was no. `reason` is the firmware's
 * own words ("PWM command failed"), empty when the body carried none. The
 * status stays in the message: loadHistory tells a 503 apart by it.
 */
export class ApiFailure extends Error {
  readonly status: number;
  readonly reason: string;

  constructor(url: string, status: number, reason: string) {
    super(`${url} -> ${status}`);
    this.status = status;
    this.reason = reason;
  }
}

/** Why a request failed, in words for the page. */
export function failureReason(err: unknown): string {
  if (err instanceof ApiFailure) return err.reason || `the controller answered ${err.status}`;
  // Everything else happened before an answer: a timeout, or no network.
  return 'no answer from the controller';
}

/** Throw what the controller said, in its own words where it used any. */
async function refuse(url: string, res: Response): Promise<never> {
  const body = (await res.json().catch(() => null)) as Partial<ApiError> | null;
  throw new ApiFailure(url, res.status, typeof body?.error === 'string' ? body.error : '');
}

async function json<T>(url: string, method: 'GET' | 'POST' = 'GET', init: RequestInit = {}): Promise<T> {
  // Timeout so a device that drops off the network mid-request fails the
  // call (and the poll retries) instead of holding a pending fetch forever.
  const res = await fetch(url, { ...init, method, signal: AbortSignal.timeout(10_000) });
  if (!res.ok) await refuse(url, res);
  return (await res.json()) as T;
}

export const getState = (): Promise<DeviceState> => json<DeviceState>('/api/state');
export const getDevice = (): Promise<DeviceInfo> => json<DeviceInfo>('/api/device');
export const getStats = (): Promise<Stats> => json<Stats>('/api/stats');
export const getSensors = (): Promise<Sensors> => json<Sensors>('/api/sensors');
/** The e-ink panel's last frame, for the mirror in the settings drawer. */
export const getDisplay = (): Promise<DisplayFrame> => json<DisplayFrame>('/api/display');
/** Repaint the panel now instead of waiting out the 5-minute cadence. */
export const refreshDisplay = async (): Promise<Response> => {
  const r = await fetch('/api/display/refresh', { method: 'POST' });
  if (r.status === 429) {
    // The device refuses a repaint that comes too soon: each one parks its loop
    // for seconds. Say how long rather than reporting a bare status code.
    const body = (await r.json().catch(() => ({}))) as { retry_in_s?: number };
    throw new Error(`too soon — the panel can repaint again in ${body.retry_in_s ?? '?'}s`);
  }
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r;
};
export const getHistory = (days: number): Promise<History> =>
  json<History>(`/api/history?days=${days}`);

/**
 * Restart marks for the same window. Deliberately a SEPARATE request: the
 * charts must still render when this fails (an older firmware has no such
 * route), so the caller treats an empty list and a failed fetch alike.
 */
export const getBoots = (days: number): Promise<Boots> =>
  json<Boots>(`/api/boots?days=${days}`);

/** What the card holds beyond the charts' range. */
export const getArchive = (): Promise<Archive> => json<Archive>('/api/archive');

/**
 * One whole file off the card. Its own timeout: half a megabyte of event log
 * is about ten seconds at the speed the controller can read and send it, and
 * the 10 s every other call gets would cut it off.
 */
export async function getFile(url: string): Promise<Blob> {
  const res = await fetch(url, { signal: AbortSignal.timeout(120_000) });
  if (!res.ok) await refuse(url, res);
  return res.blob();
}

/**
 * Every command endpoint answers with the new state, so the UI never guesses.
 *
 * POST, not GET: these change the device, and the firmware now registers them
 * POST-only. As GETs they fired from any `<img src>` on any page the operator
 * had open, and from link prefetchers -- the same reasoning that already made
 * /api/restart and /api/sdformat POST-only.
 */
export const setSpeed = (speed: number): Promise<DeviceState> =>
  json<DeviceState>(`/api/set?speed=${speed}`, 'POST');

export const setConfig = (query: string): Promise<DeviceState> => {
  const body = new URLSearchParams(query);
  const token = body.get('auth') ?? '';
  body.delete('auth');
  return json<DeviceState>('/api/config', 'POST', {
    headers: { 'Content-Type': 'application/x-www-form-urlencoded', 'X-Fan-Token': token },
    body: body.toString(),
  });
};

/** Credentials in the form body; authorization in X-Fan-Token. */
export async function provision(
  query: string,
  token: string,
): Promise<{ ok: boolean; error?: string; note?: string }> {
  const res = await fetch('/api/provision', {
    method: 'POST',
    headers: { 'Content-Type': 'application/x-www-form-urlencoded', 'X-Fan-Token': token },
    body: query,
  });
  const body = (await res.json().catch(() => ({}))) as { ok?: boolean; error?: string; note?: string };
  const out: { ok: boolean; error?: string; note?: string } = { ok: res.ok && body.ok === true };
  if (body.error) out.error = body.error;
  if (body.note) out.note = body.note;
  return out;
}

/** Token-guarded maintenance. Returns the raw body so the caller can show it. */
async function guarded(path: string, token: string): Promise<string> {
  // POST to match the firmware: these routes reboot the board or erase the
  // card, and are registered POST-only so GET prefetchers can never fire them.
  const res = await fetch(path, { method: 'POST', headers: { 'X-Fan-Token': token } });
  return res.text();
}

export const restart = (token: string): Promise<string> => guarded('/api/restart', token);
export const formatCard = (token: string): Promise<string> => guarded('/api/sdformat', token);

/**
 * Delete the card's contents without reformatting it.
 *
 * Distinct from formatCard because format cannot reclaim space on a healthy
 * card: SD.begin's format_if_empty only rewrites a card that fails to MOUNT,
 * so a 99%-full 28 GB card is simply remounted intact.
 */
export const purgeCard = (token: string): Promise<string> => guarded('/api/sdpurge', token);

export async function uploadFirmware(file: File, token: string): Promise<string> {
  const body = new FormData();
  body.append('firmware', file);
  const res = await fetch('/update', { method: 'POST', body, headers: { 'X-Fan-Token': token } });
  return res.text();
}

/**
 * Live state over server-sent events, one port above the page's own.
 *
 * Separate port because the firmware serves SSE from its own WiFiServer rather
 * than the WebServer -- see sse_accept(). The device serves the console on 80
 * and the stream on 8081; the mock serves the console on an arbitrary port and
 * the stream one above it, which is what lets the e2e suite cover this path at
 * all. Failure is silent on purpose: the 15 s poll is the fallback and already
 * covers it.
 */
const SSE_PORT = location.port ? Number(location.port) + 1 : 8081;
let stream: EventSource | null = null;

export function subscribe(onState: (s: DeviceState) => void): void {
  // Close any previous stream first. Nothing held a reference before, so a
  // second subscribe() (a re-init, a hot reload) left the old EventSource
  // running and both kept reconnecting forever.
  stream?.close();
  try {
    const es = new EventSource(`http://${location.hostname}:${SSE_PORT}/`);
    stream = es;
    es.onmessage = (ev) => {
      try {
        onState(JSON.parse(ev.data as string) as DeviceState);
      } catch {
        /* a torn frame is not worth a console error every few seconds */
      }
    };
    // The browser reconnects a failed EventSource roughly every 2 s, forever
    // and with no backoff -- about 43k connection attempts a day at a device
    // whose SSE server has a handful of sockets. After a run of consecutive
    // failures, stop and let the 15 s poll carry the page (which it already
    // does; failure here has always been silent by design).
    let fails = 0;
    es.onerror = () => {
      if (es.readyState !== EventSource.CLOSED && ++fails < 5) return;
      es.close();
      if (stream === es) stream = null;
    };
    es.onopen = () => {
      fails = 0;
    };
  } catch {
    /* EventSource unavailable; polling carries the page */
  }
}
