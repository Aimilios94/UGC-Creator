"""D37, after the Volt Ignite ad (29 Nov 2026): every person different with their own portrait, each
shot's text standing alone, one action sized to its seconds, and an edit of "What happens" reaching
the picture and the clip."""

from __future__ import annotations

from app.models import Scene, Storyboard
from app.services.ad_structure import AdStructure, CastRefs, CastSheet, Person, SceneCard, guess, user
from app.services.image_gen import PERSON_IDX, plan_person_image, plan_scene_image, world_line
from app.services.pipeline import portrait_people
from app.services.providers.media import InputImage
from app.services.slot_filler import cast_problems
from app.services.video_gen import clip_prompt, too_many_beats

TIMELINE = "0.0-0.8 s: push in as she lifts the can. 0.8-1.8 s: she sips. 1.8-3.0 s: pull out as she lowers it."


def _person(pid, label, look, clothes, **kw):
    return Person(id=pid, label=label, look=guess(look), clothes=guess(clothes), **kw)


LEAD = _person("P1", "the lead", "early 20s, blonde hair in a high ponytail, fair skin, lean", "black sports top")
MATE = _person("P2", "the teammate", "mid 20s, brunette hair in a bun, olive skin, freckles", "white training shirt")


def _sheet(*people) -> CastSheet:
    return CastSheet(
        product=guess("A matte-black can with a cyan lightning logo."),
        people=list(people or (LEAD, MATE)),
        place=guess("a football pitch at dusk"),
        time_light=guess("dusk, stadium floodlights"),
        look=guess("cinematic, 35 mm"),
    )


def _scene(description="She drinks from the can on the bench.", seconds=3, **kw):
    return Scene(
        role="demo", description=description, image_prompt="writer's picture text", motion_prompt=TIMELINE,
        duration_s=seconds, **kw,
    )  # fmt: skip


def _ad(cards, people=None) -> AdStructure:
    return AdStructure(sheet=_sheet(*(people or ())), scenes=cards)


# --- 1. every person different -------------------------------------------------------------------
def test_two_people_with_the_same_hair_and_clothes_are_flagged():
    twin = _person("P2", "the teammate", "early 20s, blonde hair, fair skin", "black sports top")
    problems = cast_problems(_ad([SceneCard()], [LEAD, twin]))
    assert problems == ["P1 and P2 would look alike (same hair and clothes)"]
    assert cast_problems(_ad([SceneCard()], [LEAD, MATE])) == []


def test_a_guessed_look_with_no_age_or_hair_is_flagged_but_the_users_words_never():
    vague = _person("P2", "the friend", "athletic build", "jeans")
    expected = ["P2's look needs an age range and hair colour and style"]
    assert cast_problems(_ad([SceneCard()], [LEAD, vague])) == expected
    theirs = Person(id="P2", label="the friend", look=user("athletic build"), clothes=guess("jeans"))
    assert cast_problems(_ad([SceneCard()], [LEAD, theirs])) == []


# --- 2. a portrait for every person --------------------------------------------------------------
def test_a_portrait_is_one_person_from_their_card_with_no_product():
    plan = plan_person_image(model="t2i", person=MATE, aspect_ratio="9:16", seed=5)
    prompt = plan.request.arguments["prompt"]
    assert plan.request.input_image is None and plan.request.extra_images == []
    assert "P2 (the teammate): mid 20s, brunette hair in a bun, olive skin, freckles; wears white" in prompt
    assert "Only this one person" in prompt and "can" not in prompt
    other = plan_person_image(model="t2i", person=MATE, aspect_ratio="9:16", seed=6)
    assert other.cache_key != plan.cache_key  # each person's own seed: never one face for two


def test_portraits_are_made_for_people_in_made_pictures_only():
    in_photo = _person("P3", "the coach", "50s, grey hair, beard", "tracksuit", in_photo=True)
    board = Storyboard(
        title="t", cta_text="Buy", continuity="separate",
        scenes=[
            _scene(uid="a"),
            _scene(uid="b", image_source="product"),
            _scene(uid="c", kind="card"),
        ],
        hooks=[{"formula": "pov", "text": "h"}] * 3,
    )  # fmt: skip
    cards = [
        SceneCard(uid="a", who=CastRefs(ids=["P1", "P3", "product"])),
        SceneCard(uid="b", who=CastRefs(ids=["P2"])),
        SceneCard(uid="c", who=CastRefs(ids=["P2"])),
    ]
    ad = _ad(cards, [LEAD, MATE, in_photo])
    board.structure = ad.model_dump(mode="json")
    assert [p.id for p in portrait_people(board, ad.sheet)] == ["P1"]  # P2 only on own picture and the card
    assert PERSON_IDX == 100


# --- 3. each shot's text stands alone ------------------------------------------------------------
def test_a_picture_gets_its_peoples_portraits_and_no_story_notes():
    face1, face2 = (InputImage(data=b, content_type="image/jpeg") for b in (b"1", b"2"))
    card = SceneCard(who=CastRefs(ids=["P1", "P2", "product"]))
    plan = plan_scene_image(
        model="m", scene=_scene(), aspect_ratio="9:16", seed=1,
        product=InputImage(data=b"p", content_type="image/jpeg"), product_sha256="p",
        notes="",  # board.shot_notes(): the notes are in the sheet (see the test below)
        keep_same="Same lead blonde and brunette teammate when shown.",
        cast="P1 (the lead): ...; P2 (the teammate): ...",
        people=[("P1 (the lead)", face1, "f1"), ("P2 (the teammate)", face2, "f2")],
        world=world_line(card, _sheet()), headcount=2,
    )  # fmt: skip
    prompt = plan.request.arguments["prompt"]
    assert plan.request.extra_images == [face1, face2]
    assert "Exactly two people in this shot: P1 (the lead)" in prompt
    assert "Reference photo 2 is a portrait of P1 (the lead)" in prompt
    assert "Reference photo 3 is a portrait of P2 (the teammate)" in prompt
    assert "Place and look: a football pitch at dusk. dusk, stadium floodlights. cinematic, 35 mm" in prompt
    assert "8 cuts" not in prompt and "when shown" not in prompt


def test_every_person_in_a_shot_is_named_even_with_long_looks():
    long_look = "early 20s, " + "very long description of hair and face and build, " * 12
    lead = _person("P1", "the lead", long_look, "black sports top")
    mate = _person("P2", "the teammate", long_look.replace("early", "mid"), "white training shirt")
    card = SceneCard(who=CastRefs(ids=["P1", "P2", "product"]))
    clip = clip_prompt(_scene(seconds=5), card=card, sheet=_sheet(lead, mate), idx=0, count=1)
    assert "In shot, exactly two people: P1, the lead" in clip.text and "; P2, the teammate" in clip.text


def test_the_story_notes_reach_the_shots_only_through_the_sheet_unless_edited_later():
    notes = "Keep the same lead plus a brunette teammate when shown. 8 cuts of 3 s."
    board = Storyboard(
        title="t", cta_text="Buy", scenes=[_scene(uid="a")], hooks=[{"formula": "pov", "text": "h"}] * 3,
        notes=notes, notes_written=notes, structure=_ad([SceneCard(uid="a")]).model_dump(mode="json"),
    )  # fmt: skip
    assert board.shot_notes() == ""  # read into the sheet when the scenes were written
    card = SceneCard(who=CastRefs(ids=["P1", "product"]))
    clip = clip_prompt(_scene(seconds=5), card=card, sheet=_sheet(), idx=0, count=1, notes=board.shot_notes())
    assert "teammate" not in clip.text and "Style and world" not in clip.text and clip.notes == "none"
    edited = board.model_copy(update={"notes": "Shot on grainy 16 mm film."})
    assert edited.shot_notes() == "Shot on grainy 16 mm film."  # the user's later edit reaches every shot
    assert board.model_copy(update={"structure": None}).shot_notes() == notes  # no sheet: as before


# --- 4. one action sized to its seconds ----------------------------------------------------------
def test_a_short_shot_gets_one_action_and_its_end_not_the_writers_timeline():
    card = SceneCard(who=CastRefs(ids=["P1", "product"]), action=guess("she drinks from the can"),
                     end=guess("the can lowered, label to the camera"))  # fmt: skip
    clip = clip_prompt(_scene(seconds=3), card=card, sheet=_sheet(), idx=0, count=2)
    assert "0.8-1.8 s" not in clip.text
    assert "Ends: the can lowered, label to the camera." in clip.text
    assert "Only the first 3 s are used: one simple action at natural speed." in clip.text


def test_the_beat_count_follows_the_seconds():
    assert too_many_beats(TIMELINE, 3) and not too_many_beats(TIMELINE, 5)
    assert not too_many_beats("", 3) and not too_many_beats("she drinks, then lowers the can", 3)
    five = "0-1 s: a. 1-2 s: b. 2-3 s: c. 3-4 s: d. 4-5 s: e."
    assert too_many_beats(five, 5) and not too_many_beats(five, 10)


# --- 5. an edit after the writer reaches the picture and the clip ---------------------------------
def test_an_edited_scene_uses_the_users_words_for_picture_and_clip():
    sc = _scene(description="She holds the ball under one foot.", seconds=5, written_desc="She juggles the ball.")
    assert sc.edited and not _scene(written_desc="She drinks from the can on the bench.").edited
    plan = plan_scene_image(
        model="m", scene=sc, aspect_ratio="9:16", seed=1,
        product=InputImage(data=b"p", content_type="image/jpeg"), product_sha256="p",
    )  # fmt: skip
    prompt = plan.request.arguments["prompt"]
    assert prompt.startswith("She holds the ball under one foot.") and "writer's picture text" not in prompt
    card = SceneCard(who=CastRefs(ids=["P1", "product"]), action=guess("she juggles the ball"))
    clip = clip_prompt(sc, card=card, sheet=_sheet(), idx=0, count=1)
    assert clip.text.startswith("She holds the ball under one foot.")
    assert "juggles" not in clip.text and "0.8-1.8 s" not in clip.text


# --- D38: main or background people, and the acting line -----------------------------------------
CROWD = Person(
    id="P3", label="spectators", look=guess("people in the stands"), clothes=guess("casual"), role="background"
)


def test_background_people_get_no_portrait_no_card_check_and_no_cut():
    from app.services.shots import changes_scene

    board = Storyboard(
        title="t", cta_text="Buy", continuity="separate", scenes=[_scene(uid="a")],
        hooks=[{"formula": "pov", "text": "h"}] * 3,
    )  # fmt: skip
    ad = _ad([SceneCard(uid="a", who=CastRefs(ids=["P1", "P3", "product"]))], [LEAD, CROWD])
    board.structure = ad.model_dump(mode="json")
    assert [p.id for p in portrait_people(board, ad.sheet)] == ["P1"]
    assert cast_problems(ad) == []  # a vague crowd is fine
    before, after = SceneCard(who=CastRefs(ids=["P1"])), SceneCard(who=CastRefs(ids=["P1", "P3"]))
    assert changes_scene(before, after) and not changes_scene(before, after, {"P1", "P2"})


def test_pictures_and_clips_keep_background_people_small_and_name_only_the_main_ones():
    from app.services.image_gen import background_line, cast_line

    sheet = _sheet(LEAD, CROWD)
    card = SceneCard(
        who=CastRefs(ids=["P1", "P3", "product"]), intent=guess("P1 wants to prove she is ready: eyes on the goal")
    )
    assert "P3" not in cast_line(card, sheet) and background_line(card, sheet) == "spectators"
    plan = plan_scene_image(
        model="m", scene=_scene(), aspect_ratio="9:16", seed=1,
        product=InputImage(data=b"p", content_type="image/jpeg"), product_sha256="p",
        cast=cast_line(card, sheet), headcount=1, background=background_line(card, sheet), world="",
    )  # fmt: skip
    prompt = plan.request.arguments["prompt"]
    assert "Exactly one person in this shot" in prompt
    assert "Only in the background, small and out of focus behind them: spectators." in prompt
    clip = clip_prompt(_scene(seconds=5), card=card, sheet=sheet, idx=0, count=1).text
    assert "In shot, exactly one person: P1, the lead" in clip and "people in the stands" not in clip
    assert "Only in the background, small and out of focus: spectators." in clip
    assert "P1 wants to prove she is ready: eyes on the goal." in clip
    assert "Gaze engaged in the task, natural blinking, never a frozen stare." in clip


def test_at_most_four_main_people_and_the_users_switch_wins():
    from app.services.ad_structure import cap_main, merge_structure

    people = [_person(f"P{i}", f"player {i}", f"{20 + i}, dark hair", f"kit {i}") for i in range(1, 7)]
    cards = [SceneCard(who=CastRefs(ids=["P1", "P2", "P3", "P4"])), SceneCard(who=CastRefs(ids=["P1", "P5", "P6"]))]
    people[5].role_source = "user"  # the user made P6 main: it stays
    ad = _ad(cards, people)
    cap_main(ad)
    assert [p.id for p in ad.sheet.people if p.role == "main"] == ["P1", "P2", "P3", "P6"]
    edit = ad.model_copy(deep=True)
    edit.sheet.people[1].role = "background"
    merged = merge_structure(ad, edit)
    assert merged.sheet.people[1].role == "background" and merged.sheet.people[1].role_source == "user"


# --- 7. after the Volt test (29 Nov) and the projector story (30 Nov) ------------------------------
def test_a_3_s_shot_never_gets_the_writers_movement_even_without_time_marks():
    """The handoff and juggling shots had the movement written twice; the second copy brought the
    removed juggling back."""
    card = SceneCard(who=CastRefs(ids=["P1", "product"]), action=guess("she rests a foot on the ball, can raised"))
    scene = _scene(seconds=3)
    scene.motion_prompt = "Camera dollies in as she juggles the ball once, traps it and raises the can."
    clip = clip_prompt(scene, card=card, sheet=_sheet(), idx=0, count=2)
    assert "juggles" not in clip.text and "dollies in" not in clip.text


def test_a_guessed_line_never_brings_back_a_move_the_action_left_out():
    card = SceneCard(
        who=CastRefs(ids=["P1", "P2", "product"]),
        action=guess("the lead places the can upright on the bench; her teammate picks it up"),
        intent=guess("P1 wants to pass the boost: eyes on P2 as she tosses; P2 wants to show it: eyes on the can"),
        end=guess("P2 holds the can up, label to the camera"),
    )
    scene = _scene(seconds=5)
    scene.motion_prompt = "0-2 s: she places the can. 2-5 s: P2 catches it and holds it up."
    clip = clip_prompt(scene, card=card, sheet=_sheet(), idx=0, count=2)
    assert "tosses" not in clip.text and "catches" not in clip.text
    assert "P2 wants to show it: eyes on the can" in clip.text
    assert "she places the can" in clip.text


def test_text_on_screen_lines_are_never_filmed():
    from app.services.video_gen import film_only

    text = 'Visual: a tent at night, a movie on the wall.\nText on screen: "Fits in your backpack."'
    assert film_only(text) == "Visual: a tent at night, a movie on the wall."


def test_a_shot_with_no_main_person_gets_no_acting_line():
    card = SceneCard(
        who=CastRefs(ids=["product"]),
        action=guess("the projector glows in the open trunk"),
        intent=guess("product (no person) wants to demonstrate portability: camera shows compact size"),
    )
    clip = clip_prompt(_scene(seconds=4), card=card, sheet=_sheet(), idx=0, count=2)
    assert "wants to demonstrate" not in clip.text


# --- 8. the projector test (30 Nov): the product working the right way, each shot its own light ----
def test_a_working_product_says_how_it_faces_and_never_copies_the_photos_angle():
    from app.services.image_gen import product_use_line

    sheet = _sheet(LEAD)
    sheet.product_use = guess("the lens points at the wall it projects on; a bright picture appears there")
    card = SceneCard(who=CastRefs(ids=["P1", "product"]), action=guess("she sets the projector on a box"))
    pic = plan_scene_image(
        model="fal-ai/nano-banana/edit", scene=_scene(), aspect_ratio="9:16", seed=1,
        product=InputImage(b"x", "image/jpeg"), product_sha256="s", world=world_line(card, sheet),
        product_use=product_use_line(card, sheet),
    ).request.arguments["prompt"]  # fmt: skip
    assert "The product in use: the lens points at the wall it projects on" in pic
    assert "never the photo's angle" in pic
    clip = clip_prompt(_scene(seconds=4), card=card, sheet=sheet, idx=0, count=2)
    assert "In use: the lens points at the wall" in clip.text
    # a shot without the product gets no such line
    assert product_use_line(SceneCard(who=CastRefs(ids=["P1"])), sheet) == ""


def test_each_shot_gets_only_its_own_light_from_a_per_place_list():
    from app.services.image_gen import shot_light

    sheet = _sheet()
    sheet.time_light = guess(
        "varied: daytime for apartment, dark with fairy lights for bedroom, night for backyard and tent, dusk for car"
    )
    tent = SceneCard(place_change=guess("Inside a Camping Tent"))
    assert shot_light(tent, sheet) == "night for backyard and tent"
    assert (
        shot_light(SceneCard(place_change=guess("Cozy Bedroom Ceiling")), sheet) == "dark with fairy lights for bedroom"
    )
    # one light for the whole ad stays whole
    sheet.time_light = guess("golden hour, warm side light from the left")
    assert shot_light(tent, sheet) == "golden hour, warm side light from the left"
