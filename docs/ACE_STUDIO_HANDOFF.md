# ACE Studio Handoff

## Role split

Use each component for what it does best.

```text
ACE-Step
  arrangement, full-song generation, seed exploration, reference-driven ideas

pymss + MelBandRoformer4StemFTLarge
  local drums / bass / other / vocals separation

DAW
  timing edits, replacement instruments, routing, mix, effects, mastering

ACE Studio
  AI Vocal, vocal arrangement, selected AI instruments/layers, video/MV work
```

The Workbench intentionally does not automate undocumented ACE Studio internal
operations. It opens the application and Finder folder; the final import is a
manual drag-and-drop action.

## Export package

```text
00_mix.wav
00_mix_original.wav
01_drums.wav
02_bass.wav
03_other.wav
04_vocals.wav
prompt.txt
lyrics.txt
manifest.json
README_IMPORT.txt
```

`00_mix_original.wav` is the exact ACE-Step download. `00_mix.wav` and all
numbered stems are standardized for DAW placement.

## DAW import

1. Create a project at 44.1kHz.
2. Select `01_drums.wav` through `04_vocals.wav` together.
3. Place all files at bar 1 / time 0.
4. Do not allow the DAW to tempo-stretch automatically unless intended.
5. Compare the four-stem sum against `00_mix.wav`.
6. Keep `00_mix_original.wav` muted as a reference.
7. Save the DAW project outside `output/`; output folders may be regenerated.

Suggested track order:

```text
01 Drums
02 Bass
03 Other
04 Vocals
00 Generated Mix (muted reference)
```

## ACE Studio patterns

### Replace the generated lead vocal

1. Import drums, bass, and other.
2. Keep generated vocals muted or on a reference track.
3. Copy `lyrics.txt` into the ACE Vocal workflow.
4. Rebuild melody/phrasing as MIDI or with ACE tools.
5. Export the new vocal to the DAW.

### Preserve a useful generated vocal texture

1. Import all four stems.
2. Treat `04_vocals.wav` as a texture/reference.
3. Build the controlled lead vocal in ACE Studio.
4. Blend or replace in the DAW while checking phase and intelligibility.

### Use ACE credits selectively

Keep bulk ideation and separation local. Spend ACE Studio cloud credits on
stages where they add value:

- difficult vocal generation,
- a missing arrangement layer,
- video composition,
- final MV experiments.

This avoids paying cloud inference for every discarded song idea.

## Manifest use

`manifest.json` records:

- project and candidate IDs;
- generation profile and model;
- user request and exact ACE parameters;
- ACE task/result metadata including seed when returned;
- selected separation alias;
- audio contract;
- SHA-256 for export files.

Archive it with the DAW project. It is more reliable than relying on a prompt
copied from browser history.

## Limitations

- Source separation is not access to original multitracks. Leakage and
  reconstruction errors remain.
- A separated stem may not null perfectly against the original.
- ACE Studio may interpret imported tempo or length independently.
- The Workbench does not generate an ACE Studio project file.
- The Workbench does not guarantee rights to a reference recording or generated
  result. Verify usage rights before distribution.
