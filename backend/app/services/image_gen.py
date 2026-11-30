"""Reference image per scene: the real product photo edited into the scene (Nano Banana edit on fal).

The image is generated at the master aspect ratio, because the image-to-video model
takes the clip's ratio from its input image.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from ..models import Scene
from .llm_trace import Usage
from .media_cache import cache_key
from .providers.media import InputImage, MediaRequest
from .styles import IMAGE as IMAGE_STYLE

FIDELITY = (
    " Keep the product's design from the reference photo exactly the same: same shape, proportions, colours,"
    " logo and packaging text. Its angle and position follow this scene, never the photo's angle."
    " Add no other text, letters, signs or captions anywhere in the image."
)
# No product photo (strategy plan A6): the first picture is made from the product as the user
# described it, and that picture is the product's reference for every later one.
NO_TEXT = " Add no text, letters, signs or captions anywhere in the image."
FROM_TEXT = " The product, exactly as described: {product}." + NO_TEXT
FROM_FIRST = (
    " Reference photo 1 is this ad's first picture: keep the product exactly as it is there (same shape,"
    " proportions, colours and details); take only the product from it, never its place, pose, light or"
    " framing. The product: {product}." + NO_TEXT
)


# An own picture whose shape is too far from the ad's (a crop would cut more than a quarter) is
# placed on a soft blurred copy of itself, then the image model replaces the blurred areas with
# more of the same scene, so the clip starts from one full-frame photo. A blurred fill on its own
# was animated by Kling into every scene that followed (the owner's real test, 21 Nov 2026).
EXTEND = (
    "This photo was placed in a frame of a different shape; the soft blurred areas at its edges are"
    " only a placeholder. Replace every blurred area with a natural, sharp continuation of the same"
    " scene, so the whole frame is one seamless photo. Keep the sharp part exactly as it is: the same"
    " people, product, place, light, colours, position and framing. No borders, bars, frames or blur,"
    " and no added text, letters, signs or captions."
)


# A portrait of each person, made once before the shot pictures (D37), so two people never share a
# face. Kept as picture renders numbered from here (100 + the person's number), with no schema change.
PERSON_IDX = 100
PORTRAIT = (
    "Reference portrait of one person for a video ad's cast. {who}. Waist-up, facing the camera, relaxed"
    " neutral expression, plain light grey studio background, soft even front light, sharp focus on the"
    " face. Only this one person in the picture, with empty hands. No text, letters or logos."
)


@dataclass
class PlannedRender:
    request: MediaRequest
    cache_key: str
    usage: Usage  # billing units of this render, for the estimate and the record


def plan_scene_image(
    *,
    model: str,
    scene: Scene,
    aspect_ratio: str,
    seed: int,
    product: InputImage | None,
    product_sha256: str,
    style: str = "realistic",
    product_from: str = "photo",
    product_text: str = "",
    text_model: str = "",
    notes: str = "",
    keep_same: str | None = None,
    cast: str = "",
    people: list[tuple[str, InputImage, str]] = (),
    in_photo: list[str] = (),
    world: str | None = None,
    headcount: int = 0,
    background: str = "",
    product_use: str = "",
) -> PlannedRender:
    """`keep_same` is set in a continuous shot (D30): then the picture is also the scene's first moment
    as the continuity check wrote it, with what stays the same in every scene. A shot after a cut
    (D32) opens on its own picture, so it never gets the shot before's moment (that made collages).

    `cast` is how the people in this shot look, from the cast sheet; `people` is (name, picture,
    sha256) of each one's first picture, sent as more reference photos so the same person comes back
    in every shot (strategy plan A4; the owner's hoodie test, 27 Nov 2026: a new face in every shot).
    `in_photo` names the people who are the person in the product photo: that photo is their
    reference, so no other picture of them is sent (A4).

    D37: `people` are the cast portraits (one per person, made first), so every person in the shot has
    their own face. With a cast sheet `world` is set: the shot's place, light and look from the sheet,
    in place of the story's notes and "same in every scene" (those name people and shots that are not
    in this one). `headcount` is how many people the shot has, said once.

    `product_from` is "photo" (the user's product photo is reference photo 1), "picture" (no photo:
    this ad's first picture is) or "text" (no photo and no picture yet: made from `product_text`
    by `text_model`, with no input picture)."""
    if product is None:
        product_from, model, people, in_photo = "text", text_model or model, [], []  # made from words only
    # An edit of "What happens" after the writer (D37): the user's words, not the writer's old picture text.
    prompt = scene.description.strip() if scene.edited else (scene.image_prompt.strip() or scene.description.strip())
    if cast.strip():
        count = {1: "one person", 2: "two people", 3: "three people"}.get(headcount, f"{headcount} people")
        prompt += (f" Exactly {count} in this shot: " if headcount else " People in this shot: ") + cast.strip()
        prompt += "" if prompt.endswith(".") else "."
    if background.strip():
        behind = " behind them" if headcount else ""  # a shot with no main person has no "them"
        prompt += f" Only in the background, small and out of focus{behind}: {background.strip()}."
    for name in in_photo:
        prompt += (
            f" Reference photo 1 also shows {name}: keep exactly the same person (face, skin tone, hair, age and"
            " build), in this shot's own place, pose and light."
        )
    for n, (name, _, _) in enumerate(people, start=2):
        prompt += (
            f" Reference photo {n} is a portrait of {name}: keep exactly the same person (face, skin tone, hair, age"
            " and build). Take only the person from it, never its background, pose, light or framing."
        )
    if world is not None:
        if keep_same is not None and scene.starts.strip() and scene.join == "flow":
            prompt += " First moment of the shot: " + scene.starts.strip()
        if world.strip():
            prompt += " Place and look: " + world.strip()
    elif keep_same is not None:
        if scene.starts.strip() and scene.join == "flow":
            prompt += " First moment of the shot: " + scene.starts.strip()
        if keep_same.strip():
            prompt += " Same in every scene: " + keep_same.strip()
    if notes.strip():  # with a sheet, only notes the user changed after the scenes were written (D37)
        prompt += " Style and world for the whole ad: " + notes.strip()
    if product_use.strip():
        prompt += " The product in use: " + product_use.strip().rstrip(".") + "."
    line = {"photo": FIDELITY, "picture": FROM_FIRST, "text": FROM_TEXT}[product_from]
    prompt += line.format(product=product_text.strip().rstrip(".") or "as in the brief")
    prompt += " " + IMAGE_STYLE.get(style, IMAGE_STYLE["realistic"])
    arguments = {
        "prompt": prompt,
        "num_images": 1,
        "aspect_ratio": aspect_ratio,
        "output_format": "jpeg",
        "seed": seed,
    }
    settings = {"aspect_ratio": aspect_ratio, "output_format": "jpeg", "num_images": 1}
    if people:
        settings["people"] = [sha for _, _, sha in people]
    key = cache_key(model=model, prompt=prompt, seed=seed, input_sha256=product_sha256, settings=settings)
    return PlannedRender(
        request=MediaRequest(
            kind="image",
            model=model,
            arguments=arguments,
            input_image=product,
            image_field="image_urls",
            extra_images=[img for _, img, _ in people],
        ),
        cache_key=key,
        usage=Usage(images=1),
    )


def character_reference(person) -> str:
    """Where a person's look comes from in the pictures (strategy plan A4): the product photo when
    they are the person in it, else their first picture alone, made in the ad (no extra picture)."""
    return "product_photo" if getattr(person, "in_photo", False) else "first_picture"


def cast_line(card, sheet) -> str:
    """How the people in a shot look, from the cast sheet: "P1 (the creator): <look>; wears <clothes>"."""
    if card is None or sheet is None:
        return ""
    by_id = {p.id: p for p in sheet.people}
    lines = []
    for pid in card.who.ids:
        p = by_id.get(pid)
        if p is None or p.role != "main":
            continue  # background people are said as a group (D38)
        bits = [
            x
            for x in (p.look.value.strip(), f"wears {p.clothes.value.strip()}" if p.clothes.value.strip() else "")
            if x
        ]
        lines.append(
            f"{pid} ({p.label or 'a person'}): " + "; ".join(bits) if bits else f"{pid} ({p.label or 'a person'})"
        )
    return ". ".join(lines)


def plan_extend_image(
    *, model: str, aspect_ratio: str, seed: int, placed: InputImage, placed_sha256: str
) -> PlannedRender:
    """Extend an own picture (already placed on its blurred copy at the ad's shape) to the full frame."""
    arguments = {
        "prompt": EXTEND,
        "num_images": 1,
        "aspect_ratio": aspect_ratio,
        "output_format": "jpeg",
        "seed": seed,
    }
    key = cache_key(
        model=model,
        prompt=EXTEND,
        seed=seed,
        input_sha256=placed_sha256,
        settings={"aspect_ratio": aspect_ratio, "output_format": "jpeg", "num_images": 1},
    )
    return PlannedRender(
        request=MediaRequest(
            kind="image", model=model, arguments=arguments, input_image=placed, image_field="image_urls"
        ),
        cache_key=key,
        usage=Usage(images=1),
    )


_WORD = re.compile(r"[a-z]{4,}")


def shot_light(card, sheet) -> str:
    """The sheet's time and light for this shot. A sheet that lists one light per place ("varied:
    daytime for the apartment, night for the backyard and tent") gives each shot only its own part
    (the projector test, 30 Nov 2026: every shot got the whole list)."""
    light = sheet.time_light.value.strip()
    body = re.sub(r"^\s*(?:varied|varies|various|mixed|mix)\s*:\s*", "", light, flags=re.I)
    parts = [p.strip() for p in re.split(r"[;,]", body) if p.strip()]
    per_place = [p for p in parts if re.search(r"\sfor\s", p, re.I)]
    if card is None or len(per_place) < 2:
        return light
    here = set(_WORD.findall(f"{card.place_change.value} {card.text.value} {card.action.value}".lower()))
    hit = [
        p for p in per_place if set(_WORD.findall(re.split(r"\sfor\s", p, maxsplit=1, flags=re.I)[1].lower())) & here
    ]
    return "; ".join(hit) if hit else light


def product_use_line(card, sheet) -> str:
    """How the product works and faces in use, for a shot it is in (the sheet's product_use)."""
    if sheet is None or card is None or "product" not in card.who.ids:
        return ""
    return sheet.product_use.value.strip()


def world_line(card, sheet) -> str:
    """The shot's place, light and look from the cast and world sheet (D37): no people in it."""
    if sheet is None:
        return ""
    place = (card.place_change.value.strip() if card is not None else "") or sheet.place.value.strip()
    bits = [place, shot_light(card, sheet), sheet.look.value.strip()]
    return ". ".join(b.rstrip(".") for b in bits if b)


def person_line(person) -> str:
    """ "P2 (the teammate): <look>; wears <clothes>" for a portrait."""
    clothes = person.clothes.value.strip()
    bits = [x for x in (person.look.value.strip(), f"wears {clothes}" if clothes else "") if x]
    return f"{person.id} ({person.label or 'a person'}): " + "; ".join(bits)


def plan_person_image(*, model: str, person, aspect_ratio: str, seed: int, style: str = "realistic") -> PlannedRender:
    """One person's portrait (D37), from their cast card alone: no product, no place. Each person gets
    their own seed, so two people with similar words still get different faces."""
    look = IMAGE_STYLE.get(style, IMAGE_STYLE["realistic"])
    prompt = PORTRAIT.format(who=person_line(person).rstrip(".")) + " " + look
    arguments = {"prompt": prompt, "num_images": 1, "aspect_ratio": aspect_ratio, "output_format": "jpeg", "seed": seed}
    settings = {"aspect_ratio": aspect_ratio, "output_format": "jpeg", "num_images": 1, "portrait": True}
    key = cache_key(model=model, prompt=prompt, seed=seed, input_sha256="", settings=settings)
    return PlannedRender(
        request=MediaRequest(
            kind="image", model=model, arguments=arguments, input_image=None, image_field="image_urls"
        ),
        cache_key=key,
        usage=Usage(images=1),
    )


def background_line(card, sheet) -> str:
    """The shot's background people as a group (D38): no face of their own, small and out of focus."""
    if card is None or sheet is None:
        return ""
    by_id = {p.id: p for p in sheet.people}
    names = [by_id[i].label or "people" for i in card.who.ids if i in by_id and by_id[i].role == "background"]
    return ", ".join(dict.fromkeys(n for n in names if n))
