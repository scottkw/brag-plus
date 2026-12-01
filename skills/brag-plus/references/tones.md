# Tones

Preset names and field headings adapted from /brag (MIT); see CREDITS.md. All prose and example lines below are original.

Pick one preset, or take the user's own words (freeform) and map them onto the nearest preset. The preset sets the narration pace, scene rhythm, transitions and audio feel for the whole video. Every number here is a starting point that the owner can retune, so treat the values as defaults, not laws. Example lines are about Tidy, a fictional to-do app.

Scaling rule shared by all presets: scene count is about the preset's 30 s scene count times seconds/30, rounded, never fewer than 3; seconds per scene stay inside the preset's range. There is no length cap. Narration characters are the preset's chars/s times the target seconds. Music slot names refer to the tags in `${CLAUDE_SKILL_DIR}/references/audio.md`; SFX names are Kenney filenames (CC0) bundled under `assets/sfx/`.

## default

**Energy:** Friendly and confident. The product is the hero and the joke budget is small: a smile, never a wink at the camera.

**Narration voice:** Second person ("you"), plain spoken, sentences of 6 to 14 words. Skip superlatives and filler like "simply" or "just". Delivery is warm and even, with a short pause after the hook and before the outro.

**Narration budget:** about 13 characters per second, so about 390 characters for 30 s.

**Typography:** Sentence case, medium weight headlines, a clear three-step size scale (headline, label, caption). Monospace only for commands or code.

**Pacing:** 30 s cut: 6 scenes of 4 to 6 s. Scales per the shared rule above.

**Hook / Highlight / Outro:** Hook: state the viewer's daily annoyance in one line. Highlight: one feature, one benefit, one proof on screen. Outro: the name and one next step.
- Hook: "Your to-do list should not need a to-do list."
- Highlight: "Drag a task to Today and Tidy sorts the rest of the week around it."
- Outro: "Tidy. Less list, more done."

**Transitions:** Crossfade, 0.4 s.

**Music + SFX:** Prefer the upbeat slot. Bed 0.30, ducked to 0.10 under narration. Light SFX: drop_002 on UI actions, drop_001 on a completed task, impactSoft_medium_000 on the outro.

**Mode fit:** Mock-up: clean recreated views with one accent colour. Screenshots: slow push-ins on the part the cue names. VM footage: trim to the single action being narrated.

**When to use / When to avoid:** Use it when the user has no strong preference or the audience is broad. Avoid it when the brand already has a distinct loud or dry personality.

## polished

**Energy:** Calm, premium and unhurried. Earnest throughout; the feeling is craft, not comedy.

**Narration voice:** Third person or "we", smooth sentences of 10 to 18 words, no exclamation marks, no slang. Delivery is slow and low, with generous pauses between scenes.

**Narration budget:** about 11 to 12 characters per second, so about 340 to 360 characters for 30 s.

**Typography:** Light or regular weight, wide letter-spacing on small labels, large headline against a lot of empty space. Monospace nearly never.

**Pacing:** 30 s cut: 5 scenes of 5 to 7 s. Scales per the shared rule above.

**Hook / Highlight / Outro:** Hook: a quiet observation about how the product feels. Highlight: one detail shown close up. Outro: the name alone, held.
- Hook: "Some days deserve a calmer place to plan."
- Highlight: "Every task keeps its own space, so nothing crowds the one in front of you."
- Outro: "Tidy. Plan with room to think."

**Transitions:** Slow crossfade, 0.7 s.

**Music + SFX:** Prefer the cinematic slot (calm tag). Quiet bed, about 0.22 ducked to 0.08. Soft impacts only: impactSoft_medium_001 for a reveal, nothing on routine clicks.

**Mode fit:** Mock-up: generous margins and soft shadows. Screenshots: crop tightly and let the image breathe. VM footage: slow the cursor path, trim idle time hard.

**When to use / When to avoid:** Use it for design-led or premium products and for hero loops that sit quietly on a page. Avoid it for tools whose appeal is speed or humor.

## yc-parody

**Energy:** Deadly serious about a small thing. The joke is the earnest startup-pitch delivery itself, with no wink and no laugh.

**Narration voice:** First person plural ("we"), flat and declarative, sentences of 5 to 12 words, big claims stated as simple facts, each one tied to a real fact in facts.md. Avoid actual buzzword soup; one grand phrase per scene is enough. Delivery is monotone and steady, with no rising inflection.

**Narration budget:** about 13 characters per second, so about 390 characters for 30 s.

**Typography:** Bold sans-serif, big numerals, the occasional slide-deck bullet. Monospace for any "metrics" panel.

**Pacing:** 30 s cut: 6 scenes of 4 to 6 s. Scales per the shared rule above.

**Hook / Highlight / Outro:** Hook: a problem sized absurdly large. Highlight: the feature phrased as a breakthrough. Outro: a calm ask.
- Hook: "Every year, people lose hours to the wrong task order. We fixed that."
- Highlight: "Tidy sorts by what is due. This is a real approach."
- Outro: "Tidy. We are building the future of Tuesday."

**Transitions:** Hard cut, or a 0.15 s dissolve.

**Music + SFX:** Prefer the upbeat slot, kept low: bed 0.20 ducked to 0.08. Sparse SFX: click_004 on a number appearing, select_008 on a slide change.

**Mode fit:** Mock-up: slide-style frames with a big number. Screenshots: boxed callouts. VM footage: short clips framed like a demo-day screen share.

**When to use / When to avoid:** Use it for developer or founder audiences who know the genre. Avoid it for audiences outside startup culture, or when claims cannot be backed by facts.

## chaotic

**Energy:** Fast, loud, maximal. The video behaves as if it drank four coffees, and the joke is the pace.

**Narration voice:** Second person, clipped fragments of 3 to 8 words, rhetorical questions, one caps-free shout per video at most. Delivery is quick with almost no gaps, and the last line drops to a normal volume for contrast.

**Narration budget:** about 15 characters per second, so about 450 characters for 30 s.

**Typography:** Heavy weight, tight tracking, huge words that fill the frame, mixed sizes within one line. Monospace for glitch accents.

**Pacing:** 30 s cut: 10 to 12 scenes of 2 to 3 s, never above 4 s. Scales per the shared rule above.

**Hook / Highlight / Outro:** Hook: interrupt something. Highlight: one feature per burst, stacked quickly. Outro: a short, breathless sign-off.
- Hook: "Forty tabs. Nine lists. One brain. Stop."
- Highlight: "Add it. Drag it. Done. Tidy did the rest."
- Outro: "Tidy. Go. Now. Bye."

**Transitions:** Flash and zoom cuts, 0.1 to 0.2 s.

**Music + SFX:** Prefer the bright slot, hot: bed 0.38 ducked to 0.14. Dense SFX: glitch_002 on a jump cut, drop_002 and select_008 on actions, impactGeneric_light_000 on emphasis. error_005 only as a gag.

**Mode fit:** Mock-up: stacked fast views and exaggerated zooms. Screenshots: rapid crops of several screens. VM footage: sped-up segments, but keep every on-screen action readable.

**When to use / When to avoid:** Use it for playful consumer products and short social cuts. Avoid it for anything security-, health- or finance-related, and for long runtimes where the pace will tire viewers.

## deadpan

**Energy:** Dry, minimal, understated. The humor, if any, comes from saying less than the visuals suggest.

**Narration voice:** Third person, very short sentences of 4 to 9 words, no adjectives that sell. State what is on screen. Delivery is flat and slow, with long silences allowed.

**Narration budget:** about 10 characters per second, so about 300 characters for 30 s.

**Typography:** Small, regular weight, lower-case friendly, lots of negative space. Monospace for the occasional literal label.

**Pacing:** 30 s cut: 4 to 5 scenes of 6 to 8 s. Scales per the shared rule above.

**Hook / Highlight / Outro:** Hook: a plain statement. Highlight: the feature, named once. Outro: the name, no slogan.
- Hook: "This is a list."
- Highlight: "You add a task. It appears. That is the feature."
- Outro: "Tidy."

**Transitions:** Long hold into a 0.9 s fade.

**Music + SFX:** Very low bed, about 0.12 ducked to 0.05, or no music. Use the cinematic slot when there is a bed. At most one SFX in the whole video, such as bong_001 on the final card.

**Mode fit:** Mock-up: plain, almost bare views. Screenshots: uncropped, held steady. VM footage: real-time, no speed-up.

**When to use / When to avoid:** Use it for tools with a self-aware audience or when the product speaks for itself. Avoid it when the video must explain a lot or the viewer needs energy to keep watching.

## cinematic

**Energy:** Trailer-grade and dramatic. Earnest and big, with a build toward one reveal.

**Narration voice:** Third person or an unseen "you", short setups followed by one longer payoff line, sentences of 5 to 16 words, present tense. Avoid cliches such as "in a world". Delivery is low and measured, with a held beat before the reveal.

**Narration budget:** about 11 characters per second, so about 330 characters for 30 s.

**Typography:** Wide-tracked capitals for titles, thin weight, centered, high contrast on dark. Monospace never.

**Pacing:** 30 s cut: 5 scenes of 5 to 7 s. Scales per the shared rule above.

**Hook / Highlight / Outro:** Hook: a low, tense observation. Highlight: build toward the click moment. Outro: the title card.
- Hook: "Somewhere between the first task and the last, the day gets away."
- Highlight: "Then one gesture changes the order of everything."
- Outro: "TIDY."

**Transitions:** Scale-in crossfade, 0.8 s, with a gentle 0.95 to 1.0 scale.

**Music + SFX:** Prefer the cinematic slot, with a swell into the reveal: bed 0.30 ducked to 0.10. impactSoft_heavy_000 or impactBell_heavy_000 on the reveal and impactBell_heavy_003 on the title card.

**Mode fit:** Mock-up: dark theme, dramatic lighting on one panel. Screenshots: slow push-ins with a vignette. VM footage: trimmed hard to the single decisive action, with slow camera drift.

**When to use / When to avoid:** Use it for launches, big announcements and hero loops with a strong click moment. Avoid it for small utilities where the drama would be unearned.

## app-store

**Energy:** Bright, clear and benefit-first. Earnest and efficient, the way a store preview shows a feature and its payoff.

**Narration voice:** Second person, one feature then one benefit per sentence, sentences of 8 to 14 words, concrete verbs. No irony. Delivery is upbeat and crisp, with a small lift on each benefit.

**Narration budget:** about 13 characters per second, so about 390 characters for 30 s.

**Typography:** Bold rounded headline, one short caption per scene, a consistent accent colour. Monospace avoided.

**Pacing:** 30 s cut: 6 scenes of 4 to 6 s, one feature per scene. Scales per the shared rule above.

**Hook / Highlight / Outro:** Hook: the single biggest benefit. Highlight: the feature name, the action, the result. Outro: a call to download.
- Hook: "Plan your whole week in one swipe."
- Highlight: "Add a due date, and Tidy reminds you at the right time."
- Outro: "Get Tidy and finish more today."

**Transitions:** Slide or wipe, 0.35 to 0.45 s.

**Music + SFX:** Prefer the bright slot, clean: bed 0.28 ducked to 0.10. select_008 and drop_002 on UI actions, switch_002 on a toggle, switch_006 on a new screen.

**Mode fit:** Mock-up: device frame with tidy UI and one callout. Screenshots: device-framed with a short caption. VM footage: tight on the action, cursor visible, no desktop clutter.

**When to use / When to avoid:** Use it for mobile or consumer apps with clear features. Avoid it for tools with one subtle feature or a developer-only audience.

## freeform

Use this when the user describes a tone in their own words ("warm, a bit sarcastic, like a late-night host").

- Keep the user's tone words verbatim in plan.md. Do not paraphrase them.
- Choose the nearest preset above and use it for pacing, structure, transitions and audio; state in plan.md which preset was the base and why in one sentence.
- Where the user's words contradict the base preset, the user's words win for voice and typography; the base preset still sets the scene count, transitions and audio numbers.
- Write narration, hook, highlight and outro lines fresh for the user's tone; do not reuse the example lines above.
