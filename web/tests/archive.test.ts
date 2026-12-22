// The "Older data" row: what it offers for what the card holds, and what it
// asks the controller for.

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { logChoices, monthChoices } from '../src/archive.js';

describe('the choices', () => {
  it('offers months newest first', () => {
    const a = { first_day: null, months: ['202611', '202701', '202612'], logs: [] };
    expect(monthChoices(a)).toEqual([
      ['202701', '2027-01'],
      ['202612', '2026-12'],
      ['202611', '2026-11'],
    ]);
  });

  it('offers logs newest first, the current one at the top and the old one last', () => {
    const logs = ['old', '20261221-2', '20261221', '20261221-10', '20261230'];
    expect(logChoices({ first_day: null, months: [], logs })).toEqual([
      ['', 'current'],
      ['20261230', 'until 2026-12-30'],
      ['20261221-10', 'until 2026-12-21 (10)'],
      ['20261221-2', 'until 2026-12-21 (2)'],
      ['20261221', 'until 2026-12-21'],
      ['old', 'before the dated logs'],
    ]);
  });
});

describe('the row', () => {
  const archive = { first_day: '20261219', months: ['202611', '202612'], logs: ['20261220'] };
  let asked: string[];
  let answer: () => Response;

  beforeEach(() => {
    vi.resetModules(); // the row is built once per page
    asked = [];
    answer = () => new Response('epoch\n');
    vi.stubGlobal('fetch', (url: string) => {
      asked.push(url);
      return Promise.resolve(url === '/api/archive' ? Response.json(archive) : answer());
    });
    URL.createObjectURL = () => 'blob:x';
    HTMLAnchorElement.prototype.click = () => {};
  });
  afterEach(() => vi.unstubAllGlobals());

  async function mount(): Promise<HTMLElement> {
    const { archiveControl } = await import('../src/archive.js');
    const box = archiveControl();
    expect(archiveControl()).toBe(box); // a repaint keeps what was picked
    await vi.waitFor(() => expect(box.querySelectorAll('#arch_log option').length).toBe(2));
    return box;
  }
  const press = (box: HTMLElement, n: number): void => box.querySelectorAll('button')[n]!.click();
  const message = (box: HTMLElement): string => box.querySelector('#archmsg')!.textContent ?? '';

  it('asks for the day, the month and the log that were picked', async () => {
    const box = await mount();
    const day = box.querySelector<HTMLInputElement>('#arch_day')!;
    expect(day.min).toBe('2026-12-19');
    day.value = '2026-12-20';
    press(box, 0);
    await vi.waitFor(() => expect(message(box)).toBe('garage-fan-20261220.csv · 1 KB'));
    press(box, 1);
    await vi.waitFor(() => expect(message(box)).toBe('garage-fan-202612.csv · 1 KB'));
    box.querySelector<HTMLSelectElement>('#arch_log')!.value = '20261220';
    press(box, 2);
    await vi.waitFor(() => expect(message(box)).toBe('garage-fan-log-20261220.txt · 1 KB'));
    expect(asked.slice(1)).toEqual([
      '/minute.csv?day=20261220',
      '/month.csv?month=202612',
      '/events.log?part=20261220',
    ]);
  });

  it('says why there is no file, and can be used again', async () => {
    const box = await mount();
    answer = () => Response.json({ error: 'no one-minute readings for that day' }, { status: 404 });
    press(box, 0);
    await vi.waitFor(() => expect(message(box)).toContain('no one-minute readings for that day'));
    expect(box.querySelectorAll('button:disabled').length).toBe(0);
  });

  it('lists the card again once it can, keeping what was picked', async () => {
    const box = await mount();
    const { archiveControl } = await import('../src/archive.js');
    const log = box.querySelector<HTMLSelectElement>('#arch_log')!;
    log.value = '20261220';
    archiveControl(); // a repaint soon after asks nothing
    expect(asked.length).toBe(1);

    const late = vi.spyOn(Date, 'now').mockReturnValue(Date.now() + 61 * 60_000);
    vi.stubGlobal('fetch', () =>
      Promise.resolve(Response.json({ error: 'sd card not mounted' }, { status: 503 })));
    archiveControl();
    await vi.waitFor(() => expect(message(box)).toContain('sd card not mounted'));

    late.mockReturnValue(Date.now() + 31_000);
    vi.stubGlobal('fetch', () =>
      Promise.resolve(Response.json({ ...archive, logs: ['20261220', '20261230'] })));
    archiveControl();
    await vi.waitFor(() => expect(log.options.length).toBe(3));
    expect(log.value).toBe('20261220');
    expect(message(box)).toBe('');
    late.mockRestore();
  });

  it('does not ask for a file without a date', async () => {
    const box = await mount();
    box.querySelector<HTMLInputElement>('#arch_day')!.value = '';
    press(box, 0);
    await vi.waitFor(() => expect(message(box)).toBe('pick a date first'));
    expect(asked).toEqual(['/api/archive']);
  });
});
