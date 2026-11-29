// Where each spoken line starts and how far it runs (owner, 29 Nov 2026). The same rules as the
// final edit (backend shots.voice_rooms and compose.plan_timeline): a line starts `voice_delay_s`
// into its scene and runs on over the next shots that say nothing, up to the next line or the end
// card. When it needs more time than that, the edit speeds it up a little (at most 1.15x) and then
// holds the last frame for the rest.
const WORDS_PER_SECOND = 2.5; // backend scene_plan.WORDS_PER_SECOND (the owner's 36 words took 14.65 s)
const LEAD_TAIL_S = 0.5; // compose VOICE_LEAD_S + VOICE_TAIL_S
const MAX_TEMPO = 1.15; // compose MAX_TEMPO
export const MAX_SCENE_S = 10;

export function speechSeconds(line) {
  const words = (line || '').trim().split(/\s+/).filter(Boolean).length;
  return words / WORDS_PER_SECOND;
}

const speaks = (s) => Boolean((s.voiceover || '').trim());

export function voiceRooms(scenes) {
  return scenes.map((s, i) => {
    let room = Math.max(0, s.duration_s - (s.voice_delay_s || 0));
    for (const next of scenes.slice(i + 1)) {
      if (speaks(next) || next.kind === 'card') break;
      room += next.duration_s;
    }
    return room;
  });
}

function holdFor(speech, room) {
  const need = speech + LEAD_TAIL_S;
  if (need <= room) return 0;
  const tempo = Math.min(MAX_TEMPO, need / Math.max(room, 0.1));
  return Math.max(0, speech / tempo + LEAD_TAIL_S - room);
}

/** Scene i's line: seconds of speech, its room, the frame hold it would cause, the last scene it
 * reaches, where it starts in the ad, and the fixes that remove a hold. Null when i says nothing. */
export function voiceFit(scenes, i) {
  const s = scenes[i];
  if (!s || !speaks(s)) return null;
  const speech = speechSeconds(s.voiceover);
  const room = voiceRooms(scenes)[i];
  const hold = holdFor(speech, room);
  const delay = s.voice_delay_s || 0;
  let reach = i;
  let t = s.duration_s - delay;
  while (t < speech + LEAD_TAIL_S && reach + 1 < scenes.length && !speaks(scenes[reach + 1]) && scenes[reach + 1].kind !== 'card') {
    reach += 1;
    t += scenes[reach].duration_s;
  }
  const startsAt = scenes.slice(0, i).reduce((sum, x) => sum + x.duration_s, 0) + delay;
  let earlier = null; // the latest earlier scene the line fits from, with no hold
  for (let k = i - 1; k >= 0 && !speaks(scenes[k]) && scenes[k].kind !== 'card'; k -= 1) {
    const moved = scenes.map((x, j) => (j === k ? { ...x, voiceover: s.voiceover, voice_delay_s: 0 } : j === i ? { ...x, voiceover: '' } : x));
    if (holdFor(speech, voiceRooms(moved)[k]) === 0) {
      earlier = k;
      break;
    }
  }
  const longer = Math.ceil(s.duration_s + (speech + LEAD_TAIL_S - room));
  return { speech, room, hold, reach, startsAt, earlier, longer: hold > 0 && longer <= MAX_SCENE_S && s.kind !== 'card' ? longer : null };
}

/** Move scene i's line (and its delay) to scene k; k must say nothing yet. */
export function moveVoice(scenes, i, k) {
  return scenes.map((x, j) => {
    if (j === k) return { ...x, voiceover: scenes[i].voiceover, voice_delay_s: 0 };
    if (j === i) return { ...x, voiceover: '', voice_delay_s: 0 };
    return x;
  });
}
