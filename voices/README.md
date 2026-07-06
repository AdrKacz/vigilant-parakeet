# Voice samples

This folder holds the short recordings used to **clone a salesperson's voice**. The clone is
what the agent will eventually speak with, so the product sounds like the real person.

Recordings are **never committed**: `*.wav` is git-ignored. Keep them here on your machine
(a dozen or so is plenty for now). Only this file and the reading script are tracked.

## How cloning works (no training, no GPU)

Modern voice cloning is **zero-shot**: a provider takes a few seconds to a minute of clean
reference audio and can immediately speak new text in that voice. There is **no model
fine-tuning** to run and no GPU to rent — it is inference from your sample through the
provider's API. You record once, create the clone once, and reuse it.

## 1. Record your sample

Read `script.fr.md` aloud in a **quiet room**, at a **natural, warm pace** — the same energy
you'd use on a real prospecting call (the clone copies your delivery, so a flat read gives a
flat voice). Use a decent microphone and avoid long pauses.

```bash
prospector record --output voices/yourname.wav
```

This captures **mono, 48 kHz** audio (up to 90 s; press Ctrl-C when you finish the script).
Listen back and re-record if there is noise, clipping, or dead air at the ends. Trim the very
start/end silence if needed (Audacity, or the provider's playground, will do it).

To pick a specific microphone, list devices with
`ffmpeg -f avfoundation -list_devices true -i ""` and set `PROSPECTOR_AUDIO_INPUT` (e.g. `:1`).

## 2. Create the clone

Upload the `.wav` to your TTS provider's **instant-clone playground** (for example Cartesia or
ElevenLabs — both clone from a short clip, self-serve, and support French). Create the clone,
listen to it read a test sentence, and keep the returned **voice id** private (it goes in
`.env`, not in git). The provider comparison and the choice of provider live in the GitHub
Issues.

## Consent (required)

Only record a voice you have **explicit consent** to clone. `script.fr.md` opens with a spoken
consent sentence — keep it in the recording as your consent artefact. In every call the agent
**discloses that it is the salesperson's AI assistant**; it never claims to be a human. This
keeps the tool aligned with the providers' terms and the EU AI Act.
