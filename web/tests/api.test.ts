import { afterEach, describe, expect, it, vi } from 'vitest';
import { failureReason, provision, restart, setConfig, setSpeed, uploadFirmware } from '../src/api.js';

afterEach(() => vi.restoreAllMocks());

describe('credential transport', () => {
  it('sends provisioning passwords in the body and authorization in a header', async () => {
    const fetcher = vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response('{"ok":true}'));
    expect(await provision('pass=+wifi+&mqtt_pass=+mqtt+', 'test-only-token')).toEqual({ ok: true });
    const [url, init] = fetcher.mock.calls[0]!;
    expect(url).toBe('/api/provision');
    expect(init?.headers).toEqual({
      'Content-Type': 'application/x-www-form-urlencoded', 'X-Fan-Token': 'test-only-token',
    });
    const body = new URLSearchParams(init?.body as string);
    expect(body.get('pass')).toBe(' wifi ');
    expect(body.get('mqtt_pass')).toBe(' mqtt ');
  });

  it('sends both token rotation credentials outside the URL', async () => {
    const fetcher = vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response('{}'));
    await setConfig('newtoken=next-test-token&auth=current-test-token');
    const [url, init] = fetcher.mock.calls[0]!;
    expect(url).toBe('/api/config');
    expect((init?.headers as Record<string, string>)['X-Fan-Token']).toBe('current-test-token');
    expect(new URLSearchParams(init?.body as string).get('newtoken')).toBe('next-test-token');
    expect(new URLSearchParams(init?.body as string).has('auth')).toBe(false);
  });

  it('uses headers for maintenance and multipart firmware uploads', async () => {
    const fetcher = vi.spyOn(globalThis, 'fetch').mockImplementation(async () => new Response('{}'));
    await restart('test-only-token');
    await uploadFirmware(new File(['image'], 'firmware.bin'), 'test-only-token');
    expect(fetcher.mock.calls.map(([url]) => url)).toEqual(['/api/restart', '/update']);
    for (const [, init] of fetcher.mock.calls) {
      expect(init?.headers).toEqual({ 'X-Fan-Token': 'test-only-token' });
    }
    expect(fetcher.mock.calls[1]![1]?.body).toBeInstanceOf(FormData);
  });
});

describe('why a command failed', () => {
  const refusal = async (response: Response): Promise<unknown> => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(response);
    return setSpeed(5).catch((err: unknown) => err);
  };

  it('repeats the reason the controller gave', async () => {
    const err = await refusal(new Response('{"error":"PWM command failed"}', { status: 503 }));
    expect(failureReason(err)).toBe('PWM command failed');
    // loadHistory reads the status out of the message; keep it there.
    expect((err as Error).message).toMatch(/503/);
  });

  it('falls back to the status when the body says nothing usable', async () => {
    for (const body of ['', '<html>', 'null', '{"error":7}'])
      expect(failureReason(await refusal(new Response(body, { status: 500 })))).toBe('the controller answered 500');
  });

  it('says so when nothing answered', () => {
    expect(failureReason(new TypeError('Failed to fetch'))).toBe('no answer from the controller');
    expect(failureReason(new DOMException('timed out', 'TimeoutError'))).toBe('no answer from the controller');
  });
});
