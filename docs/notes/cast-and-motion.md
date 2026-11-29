# Different people, meaningful motion (design note)

Status: **built and tested on mock** (29 Nov 2026), not deployed yet. Decision: [D37](../../DECISIONS.md).

## Why: the Volt Ignite ad (29 Nov 2026, job `3994e563`, 2.51 EUR)

The owner's 8-shot ad with two players came out with clones and motion with no meaning. The job's data shows why:

| What the owner saw | Cause in the code |
| --- | --- |
| The teammate has the lead's face (0:09) | Only a person seen **alone** in an earlier shot gets a face reference. The teammate was never alone, so the picture model got one face (the lead's) for two people and used it twice. |
| Three women with one face (0:18), in a shot written for one | Every picture and clip also gets the story's whole "style and world" text, which mentions the teammate. The picture model added people and gave them the only face it had. |
| The teammate is missing from the clip text | "In shot" is cut to fit the clip's room; the second person was cut first. |
| Scene 7 edited to "holding the ball", but she juggles | The picture prompt is the writer's text; the owner's edit of "What happens" reached the clip but not the picture. |
| Rushed, meaningless motion | Each 3 s shot got a three-step camera and action plan, and "only the first 3 seconds are used: fit every beat in them". |

## What changes

1. **A card for every person.** The slot filler gives each person age, hair (colour and style), skin tone, build, one feature that sets them apart, and clothes. The story's words win; what the story leaves out is filled in and marked "AI's guess" (editable under "Cast and world"). A code check finds two people who would look alike (same hair colour and clothes) and asks once more; if they still match, the storyboard says so.
2. **A reference picture for every person** (recorded as picture renders numbered 101 and up, so the live database needs no change), plus a clean cut with its own picture for any shot where someone joins. Before the shot pictures, one plain portrait per person who appears in a made picture (waist-up, plain grey background, even light, no product), each with its own seed so two people never share a face. About 0.04 EUR each, in the price. A person who is in the product photo keeps that photo as their reference.
3. **Each shot's text stands alone** (from the owner's Seedance prompt guide: "context isolation"). A picture and a clip get only the people in that shot, each with their reference ("image 2 is P1, image 3 is P2") and a short description, and "exactly N people" in the shot. The story's raw notes are no longer pasted into every shot; with a cast and world sheet, place, light and look come from the sheet. The people in a shot are never cut for room.
4. **One action with a reason per clip.** A shot gets one visible action with its end state ("she lifts the can and drinks; ends with the can lowered, label to camera"), sized to its seconds: one action for up to 3 s, up to 3 beats for 5 s, 5 for 10 s; at most one camera move, with a reason. A shot of 3 s or less gets no time marks and no "fit every beat" line. A longer writer's timeline is left out in code and the shot's end moment is used instead.
5. **Your edit reaches the picture too.** When "What happens" is changed after the writer, the picture and the clip use your words (the writer's picture and motion text for that shot are set aside).

## Then: main and background people, the acting line (D38)

- Each person is **main** (acts or matters to the story, at most 4) or **background** (only needs to be there). Only main people get a card, a portrait and "exactly N people"; background people are one line: "only in the background, small and out of focus". Switched on the page under Cast and world.
- Each scene gets an **acting line** for its main people: what they want in this moment and what their eyes do about it, a task, never facial choreography (the core of the owner's acting guide; its full block is for dialogue scenes and too long for a 3-5 s clip), plus "Gaze engaged in the task, natural blinking, never a frozen stare."

## Not changed

The video model (Kling) still takes one starting picture, so the faces must be right in that picture: that is why the references go to the picture step. The end card, voiceover and length rules stay as they are.

## Tests

- Unit tests for each point: the distinct-cast check, the portrait plan (seeds, no product), references per shot, no other people's words in a shot, the beat count, and edited text used.
- A mock end-to-end ad with two people.
- Then one small paid ad with two people, with the owner's go and limit.
