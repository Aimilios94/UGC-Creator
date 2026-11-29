"""Where a story's voiceover starts (owner, 29 Nov 2026).

A story often gives its voiceover as one labelled paragraph before or after the shots
("Voiceover: ..."), meant for the whole ad. The writer used to put that line on one scene (in the
owner's 8-scene ad, the last 6 s shot), so the final edit held the last frame for 7 s while the
36-word line was said. Read in code: a single voiceover paragraph that opens or closes the story is
the whole ad's line, so it starts in the first filmed scene and runs on over the shots after it
(`shots.voice_rooms`). The page shows where each line starts and runs, and lets the user move it to
any scene, with a delay in seconds.
"""

from __future__ import annotations

import re

_LABEL = re.compile(
    r"^[ \t>#*_•-]*(?:voice[\s-]?over|vo|v\.o\.|narration|narrator)\b[^:\n]{0,40}[:\-–—]\s*(.+)",
    re.I | re.S,
)


def _plain(text: str) -> str:
    return re.sub(r"[\s\"“”'‘’]+", " ", (text or "").casefold()).strip(" .!?,")


def _paragraphs(story: str) -> list[str]:
    return [p.strip() for p in re.split(r"\n\s*\n", story or "") if p.strip()]


def whole_ad_line(story: str) -> str:
    """The story's voiceover for the whole ad: the text of its only voiceover paragraph when that
    paragraph opens or closes the story, else "" (lines written inside the shots stay with them)."""
    paras = _paragraphs(story)
    found = [(i, m.group(1)) for i, p in enumerate(paras) if (m := _LABEL.match(p))]
    if len(found) != 1 or len(paras) < 2:
        return ""
    i, text = found[0]
    return text.strip() if i in (0, len(paras) - 1) else ""


def place_whole_ad_line(scenes: list[dict], story: str) -> int | None:
    """When the writer put the story's whole-ad voiceover on one scene and no other scene speaks,
    move it to the first filmed scene with no delay. Returns the scene it moved to, or None."""
    line = _plain(whole_ad_line(story))
    if not line:
        return None
    spoken = [i for i, sc in enumerate(scenes) if (sc.get("voiceover") or "").strip()]
    if len(spoken) != 1:
        return None
    src = spoken[0]
    if _plain(scenes[src]["voiceover"]) not in line:
        return None
    first = next((i for i, sc in enumerate(scenes) if sc.get("kind", "clip") != "card"), None)
    if first is None or first == src:
        return None
    scenes[first]["voiceover"], scenes[src]["voiceover"] = scenes[src]["voiceover"], ""
    scenes[first]["voice_delay_s"] = 0.0
    return first


def without_whole_ad_line(story: str) -> str:
    """The story without its whole-ad voiceover paragraph, so the scene splitter never pastes the
    line into the first or last shot's text (the video AI would read it as part of the shot)."""
    if not whole_ad_line(story):
        return story
    paras = _paragraphs(story)
    i = 0 if _LABEL.match(paras[0]) else len(paras) - 1
    return "\n\n".join(paras[:i] + paras[i + 1 :])
