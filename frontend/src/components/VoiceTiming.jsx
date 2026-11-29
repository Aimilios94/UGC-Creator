import { AlertTriangle } from 'lucide-react';
import { Help } from './Help';
import { HELP } from '../lib/help';
import { moveVoice, voiceFit } from '../lib/voiceFit';

const secs = (n) => `${Math.round(n * 10) / 10} s`;

/** Under a scene's voiceover: where the line starts (any scene, plus a delay in seconds), how far it
 * runs, and a warning with one-click fixes when it would hold the last frame (owner, 29 Nov 2026). */
export default function VoiceTiming({ scenes, i, name, onScenes, disabled = false }) {
  const fit = voiceFit(scenes, i);
  const s = scenes[i];
  if (!fit || s.kind === 'card') return null; // the end card grows to fit its own line
  const id = `vstart${i}`;
  const set = (patch) => onScenes(scenes.map((x, j) => (j === i ? { ...x, ...patch } : x)));
  const over = fit.hold > 0.3;
  const runs = fit.reach > i ? `runs over ${name(i)} to ${name(fit.reach)}` : over ? `has only ${name(i)}` : `fits in ${name(i)}`;
  return (
    <div className="voice-timing">
      <div className="voice-timing-row">
        <label htmlFor={id} className="label-like">
          Starts <Help text={HELP.voice_start} />
        </label>
        <input
          id={id}
          type="number"
          min={0}
          max={Math.max(0, s.duration_s - 0.5)}
          step={0.5}
          value={s.voice_delay_s || 0}
          onChange={(e) => set({ voice_delay_s: Math.min(Math.max(0, s.duration_s - 0.5), Math.max(0, Number(e.target.value) || 0)) })}
          disabled={disabled}
          aria-label={`Seconds into ${name(i)} before the line starts`}
        />
        <span className="small">s into this scene</span>
        <label htmlFor={`vmove${i}`} className="small">
          or move it to
        </label>
        <select id={`vmove${i}`} value={i} onChange={(e) => onScenes(moveVoice(scenes, i, Number(e.target.value)))} disabled={disabled}>
          {scenes.map((x, k) => (
            <option key={k} value={k} disabled={k !== i && Boolean((x.voiceover || '').trim())}>
              {name(k)}
              {k !== i && (x.voiceover || '').trim() ? ' (has its own line)' : ''}
            </option>
          ))}
        </select>
      </div>
      <p className="flow-note small">
        About {secs(fit.speech)} of speech, starting at {secs(fit.startsAt)} in the ad; it {runs}.
      </p>
      {over && (
        <div className="clip-over" role="alert">
          <p>
            <AlertTriangle size={14} aria-hidden="true" /> This line needs about <strong>{secs(fit.speech + 0.5)}</strong>, but it has {secs(fit.room)} before the next spoken line or the end card. The video would
            hold its last frame for about <strong>{secs(fit.hold)}</strong>.
          </p>
          <div className="clip-over-actions">
            {fit.earlier != null && (
              <button type="button" className="btn btn-secondary btn-small" onClick={() => onScenes(moveVoice(scenes, i, fit.earlier))} disabled={disabled}>
                Start it in {name(fit.earlier)}
              </button>
            )}
            {fit.longer != null && (
              <button type="button" className="btn btn-ghost btn-small" onClick={() => set({ duration_s: fit.longer })} disabled={disabled}>
                Make this scene {fit.longer} s
              </button>
            )}
            <span className="small">or shorten the line.</span>
          </div>
        </div>
      )}
    </div>
  );
}
