# Roadmap

The milestone plan is in [docs/plan/ugc-v2-full-plan.md](docs/plan/ugc-v2-full-plan.md) §17. This file holds what comes after it.

## Now
- **M1** ✅ secure base and first pipeline leg (merged and live, 19 Nov 2026).
- **M2** ✅ full ads (merged and live, 28 Nov 2026, PR #5). Done: CI on current actions and a ruleset on `main` (D23); campaign brief, brand kit and the testimonial rule (D25); compose, voice and music (D26); the user-steered storyboard, pictures then video, 1–5 scenes, video length, continuous shot and style notes (D27–D29); every scene flows into the next, also with own pictures (D30); the prompt-to-ad strategy, all 6 phases (D31–D33: one fixed structure, the scene splitter, "AI's guess" marks, clips built within a budget with the user's words kept, up to 3 quick questions, story first, free cuts up to 20 shots, the same person in every shot, ads with no product photo); themes; cost per step and History; Sentry and the API docs page; the cleanup cron and "delete my data" (D34); README and repo presentation; the deploy with real-AI live checks. Before M2: a landing refresh in the v1 look (D24, PR #4).
- **After M2 (28–29 Nov 2026):** the live API wakes in about 15 s and the page waits (PR #6); the worker has 4 GB for the final edit; the README shows a real ad from the live site with its video (PRs #7, #8; D35). Optional: one more README sample ad with a different product.
- **Before 6 Jan 2027:** replace the voice model (OpenAI shuts `gpt-4o-mini-tts` down; D26).
- Then: M3 judge + Hook Lab + Post Kit, M4 measured public MVP, then v2.1 (M5–M6).

## Later extras
- Product photo studio
- Talking presenter
- Shareable permalink
- Before/after slider
- Weekly summary PDF
- Google and YouTube CSV presets for the Performance page
- Signed content credentials (C2PA)
- Post scheduling and publishing (needs each platform's API review and a small due-posts queue on the same cron)
- Competitor ad tracker
- Social content calendar
- Comment and review sentiment
- Budget reallocation suggestions
- Live ad-platform APIs
- Email and subject-line writer
- Digital Fairness Act follow-up (M5 adds the "watching" line)
- Upload your own voice recording instead of the AI voice (asked about on 20 Nov 2026; not chosen for now)
- Pin each clip's last frame to the next scene's picture with Kling's end-frame input (separate-shots mode)

## Insights (future section)
- Performance aggregates by hook formula, theme and platform
- Creative-fatigue alerts
- "Your CTR vs typical for this theme" benchmarks
- A cross-user hook library (needs user consent)
- Possible paid ladder: usage tiers, higher-quality presets, batch volume, longer retention and history, API access, direct posting

## Future list (not in v2)
Paste a shop link, virtual creators, many languages, direct posting to TikTok/Instagram, match-data graphics, content calendar, loop-friendly cut, seasonal overlays, hook generation from competitor transcripts, native model audio.

## Future ideas
- **Design Lab (v3, not planned):** a conversational re-creation studio. Chat with ads already made ("change the hook", "make it more cinematic"), choose the model per re-creation from the model matrix, see the real cost estimate before confirming, attach reference images, and pick canvas ratio and resolution. Placeholder only: no design, tasks or milestones.
