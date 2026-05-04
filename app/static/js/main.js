/**
 * main.js
 * =======
 * Client-side interactivity for AR Fashion Assistant
 *
 * Responsibilities:
 *   1. Wire all control panel buttons to sendKey()
 *   2. Forward keyboard shortcuts to /update_controls
 *   3. Poll /api/recommendations every 3 s and update the panel
 *   4. Handle snapshot button + toast notification
 *   5. Pause / resume toggle label sync
 *
 * Authors : Manas Reddy, Gokulnath · SRM University
 */

'use strict';

// ── Utility ──────────────────────────────────────────────────────────────────

/**
 * Send a single control key to the Flask backend.
 * @param {string} key
 */
function sendKey(key) {
  fetch(`/update_controls?key=${encodeURIComponent(key)}`, { method: 'GET' })
    .catch(() => {/* ignore network errors during live stream */});
}

// ── Keyboard listener ─────────────────────────────────────────────────────────

// Keys that map directly to backend control characters
const KEY_MAP = {
  'w': 'w', 'a': 'a', 's': 's', 'd': 'd',   // shirt position
  'i': 'i', 'j': 'j', 'k': 'k', 'l': 'l',   // pants position
  'z': 'z', 'x': 'x',                         // shirt scale
  'c': 'c', 'v': 'v',                         // pants scale
  'n': 'n', 'p': 'p',                         // shirt cycle
  'm': 'm', 'b': 'b',                         // pants cycle
  'r': 'r',                                   // pause / resume
  'q': 'q',                                   // snapshot
  '0': '0',                                   // reset
};

document.addEventListener('keydown', (e) => {
  // Ignore when focus is on an input element
  if (e.target.tagName === 'INPUT' || e.target.tagName === 'TEXTAREA') return;

  const key = e.key.toLowerCase();
  if (KEY_MAP[key]) {
    e.preventDefault();
    sendKey(KEY_MAP[key]);

    if (key === 'q') triggerSnapshotToast();
    if (key === 'r') togglePauseLabel();
  }
});

// ── Button wiring ──────────────────────────────────────────────────────────────

document.addEventListener('DOMContentLoaded', () => {
  // Wire every element with data-key attribute
  document.querySelectorAll('[data-key]').forEach((el) => {
    el.addEventListener('click', () => {
      const k = el.getAttribute('data-key');
      sendKey(k);
      if (k === 'q') triggerSnapshotToast();
      if (k === 'r') togglePauseLabel();
    });
  });

  // Start recommendation polling if on try-on page
  if (document.getElementById('rec-content')) {
    fetchRecommendations();
    setInterval(fetchRecommendations, 3000);
  }
});

// ── Snapshot ───────────────────────────────────────────────────────────────────

function triggerSnapshotToast() {
  const toast = document.getElementById('snap-toast');
  if (!toast) return;
  toast.classList.remove('hidden');
  clearTimeout(toast._timer);
  toast._timer = setTimeout(() => toast.classList.add('hidden'), 3000);
}

// ── Pause label toggle ─────────────────────────────────────────────────────────

let _paused = false;
function togglePauseLabel() {
  _paused = !_paused;
  const btn = document.getElementById('pause-btn');
  if (btn) btn.textContent = _paused ? '▶ Resume' : '⏸ Pause';
}

// ── AI Recommendation polling ──────────────────────────────────────────────────

function fetchRecommendations() {
  fetch('/api/recommendations')
    .then((r) => r.json())
    .then((data) => {
      updateRecommendationPanel(data);
      updateSizeBadge(data.size);
    })
    .catch(() => {/* silent fail */});
}

function updateSizeBadge(size) {
  const badge = document.getElementById('size-badge');
  if (badge && size) badge.textContent = `SIZE: ${size}`;
}

function updateRecommendationPanel(data) {
  const panel = document.getElementById('rec-content');
  if (!panel) return;

  const colorDots = (data.colors || [])
    .map((c) => `<span class="color-dot">${c}</span>`)
    .join('');

  panel.innerHTML = `
    <div class="rec-row">
      <span>Recommended Size</span>
      <span class="rec-val">${data.size || '–'}</span>
    </div>
    <div class="rec-row">
      <span>Skin Tone</span>
      <span class="rec-val">${data.skin_tone || '–'}</span>
    </div>
    <div style="margin-bottom:.4rem;font-size:.76rem;color:#94a3b8;">${data.guidance || ''}</div>
    <div style="font-size:.75rem;color:#94a3b8;margin-bottom:.3rem;">Suggested Colours:</div>
    <div class="color-dots">${colorDots}</div>
  `;
}
