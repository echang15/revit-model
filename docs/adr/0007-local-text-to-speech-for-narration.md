# ADR-0007: Narration is generated locally with Voicebox

- **Status:** Accepted (recorded retroactively)
- **Date:** 2026-12-15
- **Deciders:** project lead

## Context

Each walkthrough room has a narration script (`walkthrough/voiceover/*.txt`). The audio must be regenerated whenever scripts or the design change. The project lead also wanted the narration in their own cloned voice.

## Options considered

1. **Record narration by hand.** Most natural, but every script edit means re-recording.
2. **Cloud text-to-speech.** Fast and high quality, but scripts, and for voice cloning, voice samples, leave the machine, and it costs per use.
3. **Local text-to-speech (Voicebox):** an OpenAI-compatible endpoint at `127.0.0.1:17493`, with preset and cloned voice profiles.

## Decision

Narration is generated locally through Voicebox. `assemble.py` sends each script to `/v1/audio/speech` and regenerates only scripts that changed. `--voice=<profile>` picks the voice; the default is the project lead's cloned voice. Previous audio is kept in a subfolder per voice.

## Consequences

- **Good:** voice samples and scripts never leave the machine; no per-use cost; one command re-voices everything.
- **Bad / costs:**
  - On CPU it's slow: about 1.5 minutes per room for the cloned voice, about 17 minutes for all 11 rooms. Voicebox reports that a CUDA backend is available for the installed NVIDIA GPU.
  - Voicebox must be running. If it isn't, `assemble.py` warns and falls back to the existing audio.
- **Follow-ups:** enable the GPU backend if narration is regenerated often.

## Links

`walkthrough/assemble.py` (`voice_script`), `walkthrough/voiceover/`
