"""Where the voiceover starts and how far it runs (owner, 29 Nov 2026: the 8-scene ad held its last
frame 7 s because the story's whole-ad voiceover was put on the last 6 s shot)."""

from app.models import Scene
from app.services import compose as C
from app.services.providers.media import MOCK_CLIP
from app.services.providers.voice import MockVoice, VoiceRequest
from app.services.shots import voice_rooms
from app.services.voice_place import place_whole_ad_line, whole_ad_line

LINE = "New spot, new angle, same heavy feel. Move through the city without slowing down."
STORY = (
    "Subject & Garment Lock: a young man in a charcoal hoodie.\n\n"
    "Shots:\n\n"
    "Rooftop at Dawn: he steps onto the edge.\n\n"
    "Subway Stairs: he walks down the steps.\n\n"
    "Open Street: he stops in the middle of the street.\n\n"
    f'Voiceover: "{LINE}"'
)


def _scenes(lines, kinds=None):
    kinds = kinds or ["clip"] * len(lines)
    return [{"voiceover": v, "kind": k} for v, k in zip(lines, kinds, strict=True)]


def test_a_voiceover_paragraph_at_the_end_of_the_story_is_for_the_whole_ad():
    assert whole_ad_line(STORY).strip('"') == LINE
    assert whole_ad_line(f'VO: "{LINE}"\n\n{STORY.split(chr(10) * 2, 1)[0]}')  # at the start too


def test_a_voiceover_inside_the_shots_stays_with_its_shot():
    middle = 'Rooftop: he steps up.\n\nVoiceover: "Up here."\n\nStreet: he stops.'
    assert whole_ad_line(middle) == ""
    two = 'Voiceover: "One."\n\nRooftop: he steps up.\n\nVoiceover: "Two."'
    assert whole_ad_line(two) == ""
    assert whole_ad_line("No voice at all.\n\nJust shots.") == ""


def test_the_whole_ad_line_moves_to_the_first_scene():
    scenes = _scenes(["", "", LINE, ""], ["clip", "clip", "clip", "card"])
    assert place_whole_ad_line(scenes, STORY) == 0
    assert [s["voiceover"] for s in scenes] == [LINE, "", "", ""] and scenes[0]["voice_delay_s"] == 0.0


def test_a_line_is_left_where_it_is_when_other_scenes_speak_or_it_is_not_the_storys():
    scenes = _scenes(["Hi.", "", LINE])
    assert place_whole_ad_line(scenes, STORY) is None and scenes[2]["voiceover"] == LINE
    scenes = _scenes(["", "Something else."])
    assert place_whole_ad_line(scenes, STORY) is None and scenes[1]["voiceover"] == "Something else."


def _shot(line="", length=2, kind="clip", delay=0.0):
    return Scene(
        role="demo",
        description="d",
        image_prompt="i",
        motion_prompt="m",
        voiceover=line,
        duration_s=length,
        kind=kind,
        voice_delay_s=delay,
    )


def test_the_room_starts_at_the_delay_and_stops_at_the_next_line_or_the_end_card():
    shots = [_shot("Long line.", delay=1.5), _shot(), _shot(), _shot("Next."), _shot(), _shot(kind="card")]
    assert voice_rooms(shots) == [4.5, 4.0, 2.0, 4.0, 2.0, 2.0]


def test_compose_starts_the_line_after_its_delay_and_does_not_hold_when_it_has_room(tmp_path):
    wav = tmp_path / "v.wav"
    clip = MockVoice().synthesize(VoiceRequest(model="m", text="word " * 6, voice="marin"))
    wav.write_bytes(clip.wav)
    voiced = C.SceneInput(clip=MOCK_CLIP, length_s=2.0, voiceover="x", voice=wav, voice_s=clip.duration_s)
    voiced.voice_delay_s = 1.0
    quiet = C.SceneInput(clip=MOCK_CLIP, length_s=2.0 + clip.duration_s)
    voiced.voice_room_s = 1.0 + quiet.length_s
    spec = C.ComposeSpec(scenes=[voiced, quiet], master_ratio="9:16", platform="tiktok", cta_text="Shop")
    first = C.plan_timeline(spec)[0]
    assert first.duration == 2.0 and first.voice_start == 1.0 + C.VOICE_LEAD_S


def test_whole_ad_voiceover_stays_out_of_the_shot_text():
    """The owner's Volt story (29 Nov): the closing "Voiceover:" paragraph was pasted into the last
    timed shot, so the video AI would have read the spoken line as part of the shot."""
    from app.services.scene_splitter import split_story

    story = (
        "Fast sports ad, two players.\n\n"
        "0:00–0:03 — Tunnel: she cracks open the can.\n\n"
        "0:03–0:06 — Pitch: she sips and steps onto the grass.\n\n"
        "0:06–0:10 — End: both players stand side by side, the can held forward.\n\n"
        'Voiceover: "Zero crash. Crack it open and own the field.'
    )
    split = split_story(story)
    assert len(split.beats) == 3
    assert all("Zero crash" not in b.text and "Voiceover" not in b.text for b in split.beats)
    assert "Zero crash" not in split.notes
    assert whole_ad_line(story).startswith('"Zero crash')
