// The settings row that shows the e-ink panel. panel.ts decodes and paints a
// frame; this owns the row: fetching, the refresh button and what to say when
// either one fails.

import * as api from './api.js';
import { el } from './dom.js';
import { ageText, paintFrame } from './panel.js';

let panelRow: HTMLElement | null = null;

/**
 * The e-ink panel, as it is right now.
 *
 * A canvas rather than a re-drawn layout: the device sends the same two 1-bit
 * planes it clocked to the glass, so this cannot drift from the wall. See
 * panel.ts and the DisplayFrame contract in types.ts.
 *
 * The panel refreshes on the 5-minute sample cadence, so what you see here is
 * usually a few minutes old -- said out loud under the image, because a mirror
 * that looks stale and does not explain itself reads as a broken mirror.
 */
export function panelControl(): HTMLElement {
  if (panelRow) return panelRow;
  const box = el('div', { className: 'pnl' });
  const cv = el('canvas', { id: 'pnlcv' }) as HTMLCanvasElement;
  const msg = el('div', { className: 'pnlmsg', id: 'pnlmsg', textContent: 'loading the panel…' });
  const btn = el('button', {
    className: 'updbtn',
    id: 'pnlrefresh',
    textContent: 'Refresh now',
    onclick: () => void forcePanelRefresh(cv, msg),
  });
  box.append(cv, msg, btn);
  panelRow = box;
  // The elements are captured, NOT looked up by id later: this function returns
  // the box for the caller to append, so at this point nothing here is in the
  // document yet and a getElementById would find nothing and quietly do
  // nothing. That is exactly how the first version of this shipped a canvas
  // that never fetched a frame.
  void loadPanel(cv, msg);
  return box;
}

async function loadPanel(cv: HTMLCanvasElement, msg: HTMLElement): Promise<void> {
  try {
    const frame = await api.getDisplay();
    if (!frame.ready) {
      msg.textContent = ageText(frame);
      return;
    }
    paintFrame(cv, frame);
    // Name the panel kind: on a mono part the accents render grey here, and
    // without saying so the mirror looks like it lost its colour.
    msg.textContent = frame.tricolor
      ? `${ageText(frame)} · tricolor panel`
      : `${ageText(frame)} · mono panel (the red plane is not shown, because the glass cannot)`;
  } catch (err) {
    msg.textContent = `could not read the panel: ${err instanceof Error ? err.message : String(err)}`;
  }
}

async function forcePanelRefresh(cv: HTMLCanvasElement, msg: HTMLElement): Promise<void> {
  msg.textContent = 'refreshing the panel…';
  try {
    await api.refreshDisplay();
    // The panel blocks the device for seconds while it clocks the waveform, so
    // give it a beat before asking for the new frame.
    await new Promise((r) => setTimeout(r, 4000));
  } catch (err) {
    // Reported, not swallowed. Falling through to loadPanel would paint the
    // PREVIOUS frame under a normal "refreshed Nm ago" line, so a refusal or a
    // dead controller would read as a slightly stale panel. The device answers
    // 429 with retry_in_s when a repaint comes too soon, and the operator
    // should see that rather than a reassuring timestamp.
    msg.textContent = `could not refresh the panel: ${err instanceof Error ? err.message : String(err)}`;
    return;
  }
  await loadPanel(cv, msg);
}
