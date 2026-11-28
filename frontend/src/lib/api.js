// API client. One place for the base URL, the browser session ID and the access code.
//
// No sign-in: the browser creates a random session ID once and sends it with every
// request; a job can only be opened from the session that created it.

const BASE = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000').replace(/\/$/, '');

// Full URL of an API path (for audio previews played straight from the API).
export const apiUrl = (path) => `${BASE}${path}`;

let memorySession = null;
let memoryCode = '';

function randomId() {
  const bytes = new Uint8Array(24);
  crypto.getRandomValues(bytes);
  return btoa(String.fromCharCode(...bytes)).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
}

export function sessionId() {
  try {
    let id = localStorage.getItem('ugc.session');
    if (!id) {
      id = randomId();
      localStorage.setItem('ugc.session', id);
    }
    return id;
  } catch {
    memorySession = memorySession || randomId();
    return memorySession;
  }
}

export function getAccessCode() {
  try {
    return sessionStorage.getItem('ugc.access') || memoryCode;
  } catch {
    return memoryCode;
  }
}

export function setAccessCode(code) {
  memoryCode = code;
  try {
    sessionStorage.setItem('ugc.access', code);
  } catch {
    /* private mode: keep it in memory */
  }
}

// A readable message from the API's error: a plain sentence, or the first field that was refused.
const FIELD = { description: 'scene text', voiceover: 'voiceover', on_screen_text: 'on-screen text', image_prompt: 'starting picture instruction', motion_prompt: 'movement instruction', duration_s: 'length', title: 'title', cta_text: 'call to action', text: 'hook' };
function errorText(detail) {
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail) && detail.length) {
    const d = detail[0];
    const loc = (d.loc || []).filter((x) => x !== 'body');
    const scene = loc[0] === 'scenes' && Number.isInteger(loc[1]) ? `Scene ${loc[1] + 1}, ` : '';
    const field = FIELD[loc[loc.length - 1]] || loc[loc.length - 1] || 'a field';
    const max = d.ctx?.max_length ? ` is too long (at most ${d.ctx.max_length} characters)` : `: ${d.msg}`;
    return `${scene}${field}${max}.`;
  }
  return 'Something went wrong. Please try again.';
}

export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

// The live API scales to zero when unused, and waking it takes several seconds; meanwhile
// Cloud Run may drop a request (the browser sees a network error). So reads are retried
// quietly until the API answers, and before a write the API is woken with a safe read, so
// the write itself is sent once and never twice. While waking, a 'ugc:waking' event lets
// the page say so.
const WAKE_LIMIT_MS = 60000;
const AWAKE_FOR_MS = 5 * 60 * 1000; // after a recent answer, assume the API is still awake
let lastAnswer = 0;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const RETRY_STATUS = new Set([502, 503, 504]);

function waking(on) {
  try {
    window.dispatchEvent(new CustomEvent('ugc:waking', { detail: on }));
  } catch {
    /* no window (tests) */
  }
}

async function fetchRead(url, opts) {
  const start = Date.now();
  let pause = 1500;
  let woke = false;
  try {
    for (;;) {
      try {
        const res = await fetch(url, opts);
        if (!RETRY_STATUS.has(res.status) || Date.now() - start > WAKE_LIMIT_MS) return res;
      } catch (err) {
        if (Date.now() - start > WAKE_LIMIT_MS) throw err;
      }
      if (!woke) waking((woke = true));
      await sleep(pause);
      pause = Math.min(pause * 1.5, 5000);
    }
  } finally {
    if (woke) waking(false);
  }
}

async function wakeUp() {
  if (Date.now() - lastAnswer < AWAKE_FOR_MS) return;
  try {
    const res = await fetchRead(`${BASE}/health`, { method: 'GET' });
    if (res.ok) lastAnswer = Date.now();
  } catch {
    /* the write below reports the error */
  }
}

async function request(path, { method = 'GET', json, form } = {}) {
  const headers = { 'X-Session-Id': sessionId() };
  const code = getAccessCode();
  if (code) headers['X-Access-Code'] = code;
  let body;
  if (json !== undefined) {
    headers['Content-Type'] = 'application/json';
    body = JSON.stringify(json);
  } else if (form) {
    body = form;
  }
  let res;
  try {
    if (method === 'GET') {
      res = await fetchRead(`${BASE}${path}`, { method, headers });
    } else {
      await wakeUp();
      res = await fetch(`${BASE}${path}`, { method, headers, body });
    }
  } catch {
    throw new ApiError('Cannot reach the server. Check your connection and try again.', 0);
  }
  lastAnswer = Date.now();
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new ApiError(errorText(data.detail), res.status);
  }
  return data;
}

export const api = {
  config: () => request('/config'),
  checkAccess: (code) => request('/access/check', { method: 'POST', json: { code } }),
  // options: { campaignId, campaignName, useBrandKit }
  createJob: (brief, photo, options = {}) => {
    const form = new FormData();
    form.append('brief', JSON.stringify(brief));
    if (photo) form.append('photo', photo); // optional: with none, the AI makes the product from the brief
    if (options.campaignId) form.append('campaign_id', options.campaignId);
    if (options.campaignName) form.append('campaign_name', options.campaignName);
    form.append('use_brand_kit', options.useBrandKit ? 'true' : 'false');
    return request('/jobs', { method: 'POST', form });
  },
  campaigns: () => request('/campaigns'),
  getBrandKit: () => request('/brand-kit'),
  saveBrandKit: (kit) => request('/brand-kit', { method: 'PUT', json: kit }),
  uploadLogo: (file) => {
    const form = new FormData();
    form.append('logo', file);
    return request('/brand-kit/logo', { method: 'POST', form });
  },
  history: () => request('/jobs'), // this browser's ads (M2 item 4)
  deleteMyData: () => request('/my-data', { method: 'DELETE' }), // D34
  getJob: (id) => request(`/jobs/${encodeURIComponent(id)}`),
  saveStoryboard: (id, storyboard) =>
    request(`/jobs/${encodeURIComponent(id)}/storyboard`, { method: 'PUT', json: storyboard }),
  approve: (id, mode = 'images') =>
    request(`/jobs/${encodeURIComponent(id)}/approve`, { method: 'POST', json: { mode } }),
  story: (id, story) => request(`/jobs/${encodeURIComponent(id)}/story`, { method: 'POST', json: { story } }),
  uploadSceneImage: (id, idx, file) => {
    const form = new FormData();
    form.append('image', file);
    return request(`/jobs/${encodeURIComponent(id)}/scenes/${idx}/image`, { method: 'POST', form });
  },
  makeVideo: (id, storyboard) =>
    request(`/jobs/${encodeURIComponent(id)}/video`, { method: 'POST', json: storyboard ?? null }),
  retry: (id) => request(`/jobs/${encodeURIComponent(id)}/retry`, { method: 'POST' }),
  // The exact text each clip gets for this (unsaved) storyboard; free (D30).
  clipTexts: (id, storyboard) =>
    request(`/jobs/${encodeURIComponent(id)}/clip-texts`, { method: 'POST', json: storyboard }),
  // "Shorten it for me": one cheap AI call; returns { text }, nothing is saved.
  shortenScene: (id, idx, storyboard) =>
    request(`/jobs/${encodeURIComponent(id)}/scenes/${idx}/shorten`, { method: 'POST', json: storyboard }),
  setSound: (id, sound) => request(`/jobs/${encodeURIComponent(id)}/sound`, { method: 'PUT', json: sound }),
  // "Keep 22 s" (plan v2.3): the picked length follows the scenes; nothing else changes.
  keepLength: (id, seconds) =>
    request(`/jobs/${encodeURIComponent(id)}/length`, { method: 'PUT', json: { video_length_s: seconds } }),
  // "Add scenes to reach 40 s": one cheap AI call; the new scenes are marked as the AI's guess.
  addScenes: (id) => request(`/jobs/${encodeURIComponent(id)}/scenes/add`, { method: 'POST' }),
  // Quick questions (D31 phase 5): answers by slot ('' = let the AI decide), or skip all; then the
  // storyboard is written (the writer's usual calls, a few cents).
  answerQuestions: (id, answers, skip = false) =>
    request(`/jobs/${encodeURIComponent(id)}/answers`, { method: 'POST', json: { answers, skip } }),
  voices: () => request('/voices'),
  music: () => request('/music'),
  themes: () => request('/themes'),
};

export function rememberJob(id) {
  try {
    const list = JSON.parse(localStorage.getItem('ugc.jobs') || '[]').filter((j) => j !== id);
    localStorage.setItem('ugc.jobs', JSON.stringify([id, ...list].slice(0, 20)));
  } catch {
    /* not essential */
  }
}

export function recentJobs() {
  try {
    return JSON.parse(localStorage.getItem('ugc.jobs') || '[]');
  } catch {
    return [];
  }
}
