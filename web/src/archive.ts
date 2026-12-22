// The settings row that hands out what the card keeps for good: a day of
// one-minute readings, a month of five-minute ones, or an event log.
//
// Downloads go through fetch rather than a plain link, because a link to a day
// the card does not have saves a file containing an error message.

import * as api from './api.js';
import { el } from './dom.js';
import type { Archive } from './types.js';

/** Today in this browser, as a date input spells it. */
const today = (): string => {
  const d = new Date();
  const two = (n: number): string => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${two(d.getMonth() + 1)}-${two(d.getDate())}`;
};

/** "20261221" -> "2026-12-21". */
const dashed = (day: string): string => `${day.slice(0, 4)}-${day.slice(4, 6)}-${day.slice(6, 8)}`;

/** The months to offer, newest first: "202612" labelled "2026-12". */
export function monthChoices(a: Archive): [value: string, label: string][] {
  return [...a.months]
    .sort((x, y) => y.localeCompare(x))
    .map((m) => [m, `${m.slice(0, 4)}-${m.slice(4, 6)}`]);
}

/**
 * The event logs to offer, newest first. '' is the one being written now. A
 * finished log is named for the day it filled up, so it reads "until".
 */
export function logChoices(a: Archive): [value: string, label: string][] {
  // By day, then by the number a second log on the same day gets: as plain
  // text "-10" would sort before "-2".
  const order = (name: string): [string, number] => {
    const [day = '', nth = '1'] = name.split('-');
    return [day, Number(nth)];
  };
  const dated = a.logs
    .filter((l) => l !== 'old')
    .sort((x, y) => {
      const [dx, nx] = order(x);
      const [dy, ny] = order(y);
      return dy.localeCompare(dx) || ny - nx;
    })
    .map((l): [string, string] => {
      const [day, nth] = order(l);
      return [l, `until ${dashed(day)}${nth > 1 ? ` (${nth})` : ''}`];
    });
  // What rotation kept before the logs were dated: older than all of them.
  const old: [string, string][] = a.logs.includes('old') ? [['old', 'before the dated logs']] : [];
  return [['', 'current'], ...dated, ...old];
}

/** Hand a finished download to the browser under a name worth keeping. */
function save(blob: Blob, name: string): void {
  const url = URL.createObjectURL(blob);
  const a = el('a', { href: url, download: name });
  document.body.append(a);
  a.click();
  a.remove();
  // Not at once: some browsers read the URL after the click returns.
  setTimeout(() => URL.revokeObjectURL(url), 60_000);
}

/** Replace what a list offers, keeping what was picked if it is still there. */
function fill(box: HTMLSelectElement, choices: [string, string][]): void {
  const picked = box.value;
  box.replaceChildren(...choices.map(([value, textContent]) => el('option', { value, textContent })));
  if (choices.some(([value]) => value === picked)) box.value = picked;
}

/** How long a list of the card stays good, and how soon to try again without one. */
const RELIST_MS = 60 * 60_000;
const RETRY_MS = 30_000;

let row: HTMLElement | null = null;
let relist: () => void = () => {};

/**
 * Built once and reused: a repaint must not undo a choice or lose a download's
 * progress line. The list inside it is asked for again now and then, so a card
 * that was not mounted yet, or a log finished since, turns up without a reload.
 */
export function archiveControl(): HTMLElement {
  if (row) {
    relist();
    return row;
  }
  const box = el('div', { className: 'arch' });
  const msg = el('div', { id: 'archmsg' });
  msg.setAttribute('role', 'status');
  const buttons: HTMLButtonElement[] = [];

  const line = (
    name: string,
    field: HTMLInputElement | HTMLSelectElement,
    file: () => { url: string; name: string } | null,
  ): void => {
    field.setAttribute('aria-label', name);
    const go = el('button', { className: 'updbtn', textContent: 'Download' });
    go.setAttribute('aria-label', `download ${name}`);
    go.onclick = async () => {
      const want = file();
      if (!want) {
        msg.textContent = 'pick a date first';
        return;
      }
      // One at a time: the controller serves one request, then the next.
      for (const b of buttons) b.disabled = true;
      msg.textContent = `downloading ${want.name}…`;
      try {
        const blob = await api.getFile(want.url);
        save(blob, want.name);
        msg.textContent = `${want.name} · ${Math.ceil(blob.size / 1024)} KB`;
      } catch (err) {
        msg.textContent = `could not download it: ${api.failureReason(err)}`;
      } finally {
        for (const b of buttons) b.disabled = false;
      }
    };
    buttons.push(go);
    box.append(el('span', { className: 'archl', textContent: name }), field, go);
  };

  const day = el('input', { className: 'fld', id: 'arch_day', type: 'date', value: today() });
  line('one minute', day, () => {
    const d = day.value.replaceAll('-', '');
    return d ? { url: `/minute.csv?day=${d}`, name: `garage-fan-${d}.csv` } : null;
  });
  const month = el('select', { className: 'fld', id: 'arch_month' });
  line('five minutes', month, () =>
    month.value
      ? { url: `/month.csv?month=${month.value}`, name: `garage-fan-${month.value}.csv` }
      : null,
  );
  const log = el('select', { className: 'fld', id: 'arch_log' });
  line('event log', log, () => ({
    url: log.value ? `/events.log?part=${log.value}` : '/events.log',
    name: `garage-fan-log-${log.value || today().replaceAll('-', '')}.txt`,
  }));

  const month0 = today().slice(0, 7).replace('-', '');
  fill(month, monthChoices({ first_day: null, months: [month0], logs: [] }));
  fill(log, [['', 'current']]);
  box.append(msg);
  row = box;

  // Ask the card what it has. The row already works without the answer.
  let due = 0;
  let complaint = '';
  relist = () => {
    // Not during a download: the controller is busy, and the ask would time out.
    if (Date.now() < due || buttons.some((b) => b.disabled)) return;
    due = Date.now() + RETRY_MS;
    void api.getArchive().then(
      (have) => {
        due = Date.now() + RELIST_MS;
        if (have.first_day) day.min = dashed(have.first_day);
        if (have.months.length) fill(month, monthChoices(have));
        fill(log, logChoices(have));
        if (msg.textContent === complaint) msg.textContent = '';
      },
      (err: unknown) => {
        complaint = `could not list the card: ${api.failureReason(err)}`;
        msg.textContent = complaint;
      },
    );
  };
  relist();
  return box;
}
