# Gotchas

Lessons from two hand-built product videos, each of which hit these problems for real. Re-read this file before the storyboard is final and at every later gate. Each lesson is a rule, then the reason.

## Planning and facts

1. Keep one facts file and trace every claim to it.
   Why: an unsourced line is how an invented feature ends up in a published video.
2. Refresh facts from the live source (site, repository, release notes), never from memory.
   Why: products change between videos, and a stale fact is a public error.
3. Write down words the product must never be called, and check the script for them.
   Why: one wrong label in a voice-over is easy to miss and hard to take back.

## Storyboard and narration

4. Write persuasive commentary, not captions read aloud.
   Why: a voice repeating on-screen text adds nothing the viewer cannot already read.
5. Rephrase acronyms and symbols into natural speech instead of spelling them.
   Why: a voice reads letters flatly and the line sounds robotic.
6. Keep narration text free of anything a voice could read aloud: no stage directions, no bracketed tags, no fact IDs.
   Why: the voice speaks whatever it is given, including your notes.
7. What is written is spoken is shown: every action or shortcut a cue names must appear on screen inside that cue's window.
   Why: a cue that describes something not yet visible makes the video feel wrong even if each part is accurate.
8. Let the last element of a scene enter at least a second before the scene exits.
   Why: an element that arrives as its scene leaves renders half-seen or blank.

## Voice and timing

9. Measure each cue's audio length separately, not across the whole narration.
    Why: errors accumulate over a long track, and only per-cue timings let you place each cue on its visual.
10. Fix a mispronounced word by rewording the line, not by respelling the word.
    Why: odd spellings fix one voice and break the captions and every other voice.
11. Read the engine's pronunciation or transcript output once per take for mispronunciations.
    Why: a wrong pronunciation sounds fine on a quick listen and obvious to every viewer later.
12. Reuse the same narration file, byte for byte, in every cut of the same video; confirm with a checksum.
    Why: regenerating per format gives subtly different timing between cuts.
13. When a cue does not fit, adjust in this order: the cue's anchor offset, a hold on the last frame, then the scene, never the footage speed.
    Why: retiming footage breaks the link between what is shown and what is said.

## Composition and render

14. Start every scene except the opening one hidden.
    Why: a scene that begins visible paints over the opening and over earlier scenes.
15. Keep the music ducked through the final line of narration.
    Why: a recover-up tween can overwrite the final duck-down, and the music swells over the voice.
16. Loop a music bed that is shorter than the video, and start the fade-out 1.5 s before the end.
    Why: a bed that ends early leaves silence, and a late fade clips the last note.
17. Pin the composition engine version, and run its check to zero errors before any render.
    Why: output changes between engine versions, and a lint error is cheaper to fix than a bad render.
18. Measure the final file's loudness and never assume a level.
    Why: the same composition measured about 3 LU louder under a newer engine version, so anything assumed from an old render is wrong; normalize once, on the final mix, to avoid doing it twice.
19. Copy render output with absolute paths and a file newer than the render's start.
    Why: a relative copy after changing directory can silently fail and leave a stale file.

## Review and delivery

20. Extract frames from the final encoded file and look at them every time.
    Why: automated checks and text searches passed twice on videos that were visibly wrong.
21. Check on-screen data for personal names, hostnames, emails and tokens, and use neutral stand-ins.
    Why: the video is made to be shared, and a leaked name cannot be recalled.
22. Gate delivery on measured specs: codec, resolution, frame rate, file size, loudness and blank frames.
    Why: platforms reject or recompress files that miss their limits, and blank frames hide in good-looking encodes.
23. Pause for the user's sign-off on the first cut before building other formats.
    Why: a rejected look discovered after the second cut doubles the rework.
24. Never overwrite a published file; give each revision a new name.
    Why: published files are cached by viewers and networks, so replacing bytes under the same name serves stale video.

## VM recording

25. Check the first frames of every take for dialogs, notifications and permission prompts.
    Why: a stray banner in a recorded take ruins it, and the recorder will not notice.
26. Run an unrecorded pass first when an app builds a cache on first use.
    Why: the first open draws placeholder tiles that look broken on video.
27. Check state after each scripted beat, and plan for up to three takes.
    Why: recorded takes sometimes lose one input, and later beats then act on the wrong screen.
28. Cut between beats, on whole frames, never inside an action.
    Why: a cut mid-gesture looks like a glitch, and a fractional frame drifts the sync.
29. Treat a sync gap between the input log and the video as a reason to stop and investigate, not an offset to widen.
    Why: a widened tolerance hides a real recording fault that then shows up on screen.
30. Touch only machines you created; keep one clone running at a time; stop processes by PID, never by name.
    Why: a shared host runs other work, and a name match can kill something that is not yours.
31. Keep hands off the VM window during a take, and keep that window on the current Space with the display awake.
    Why: host keystrokes and mouse motion over the Tart window go to the guest, and a window on another Space or a sleeping display records nothing useful.
32. Run a session or a hold in the background and wait for its completion notice.
    Why: a foreground call that times out is killed before its cleanup runs, which leaves a clone and a lock behind.
33. Never boot the golden VM for a take; every take is a throwaway clone of it.
    Why: a booted golden drifts (caches, updates, window state) and no later take can be compared with the first, and the take's config hash check would fail.
34. Read the recorder's result from its report file (`take.json`), not from the process exit alone.
    Why: the report holds the first frame time the sync gate needs and a status that says whether the recorder was denied, which a bare exit code hides.

