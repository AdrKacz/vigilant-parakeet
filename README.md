# vigilant-parakeet

> Your own SD, that scales to thousands of accounts in seconds.

An AI voice agent that phones prospects **in French**, holds a natural sales conversation
in the salesperson's tone, and books an appointment. This repository starts with the
foundation: a **local command-line tool** that runs one prospecting conversation over your
laptop's microphone and speakers, so you can validate the idea before wiring up real
telephony and batch campaigns.

It uses [Azure AI Voice Live](https://learn.microsoft.com/azure/ai-services/speech-service/voice-live)
— a single WebSocket that streams speech in and speech out (speech-to-text, an LLM, and
text-to-speech, managed for you) with built-in voice-activity detection and barge-in.

## Why it is built this way

- **Speech-to-speech, not a chatbot.** Real prospecting is a live, interruptible phone
  conversation. Voice Live handles turn-taking, interruptions and French speech natively,
  so the agent feels like a person, not an IVR.
- **The voice is a config value.** By default the agent speaks with a **native gpt-realtime
  voice** (`marin`): the model generates the audio itself, which is the most natural and
  lowest-latency option. The same field also accepts an expressive **Azure** voice (e.g.
  DragonHD) and later a *cloned* voice, with no code change (see [Custom voice](#custom-voice-status)).
- **Local first.** A CLI with `mic` mode (talk to it) and `file` mode (feed a recorded
  utterance) lets you iterate in seconds and test end-to-end against the real service with
  no telephony.
- **Measure real cost.** Voice Live is billed per token. Every call prints the real token
  usage the service reports and a euro estimate, so budgeting is based on data, not guesses.

## How it works

```mermaid
flowchart LR
    subgraph Inputs
        P[product brief]
        N[prospect notes]
        R[global call requirements]
    end
    P & N & R --> C[context builder<br/>French instructions]

    subgraph Local["prospector CLI"]
        C --> S[session runner]
        MIC[mic / recorded WAV] --> S
        S --> SPK[speaker / WAV out]
        S --> COST[transcript + tokens + cost + latency]
    end

    S <-->|WebSocket, PCM 24 kHz| VL[(Azure Voice Live<br/>STT · LLM · TTS)]
```

Each turn: the prospect speaks → Azure's **multilingual** semantic VAD (tuned for French)
detects the end of the turn → the LLM (primed with the product brief, prospect notes and
call requirements) decides what to say → the chosen voice speaks the reply (by default the
native **marin** voice). To sound human it writes with lively punctuation and can drop in
non-verbal cues — a short laugh, a sigh — that the voice renders as real sounds. Playback
runs on a background task, so if the prospect talks over the agent it stops within a few
hundred milliseconds (barge-in) instead of stalling. The agent opens the call with a short
greeting.

## Prerequisites

- **Python 3.10+**
- **ffmpeg** (provides `ffmpeg` and `ffplay`, used for microphone capture and playback):
  `brew install ffmpeg` on macOS.
- An **Azure AI Foundry / AI Services resource** with Voice Live available. Voice Live's
  native speech-to-speech is offered in a few regions only; in the EU that means
  **France Central**, **Sweden Central** or **UK South** (North Europe / Ireland does not
  offer Voice Live). France Central is a good low-latency choice for Europe.

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e .

cp .env.example .env   # then fill in your resource endpoint and key
```

`.env` values:

| Variable | Meaning |
| --- | --- |
| `AZURE_VOICELIVE_ENDPOINT` | Resource endpoint, e.g. `https://<name>.cognitiveservices.azure.com` |
| `AZURE_VOICELIVE_API_KEY`  | Resource key. Leave empty to use `az login` instead. |
| `AZURE_VOICELIVE_REGION`   | Region, e.g. `francecentral` (used to list voices). |
| `PROSPECTOR_MODEL`         | Voice Live model. `gpt-realtime` (Pro) or `gpt-realtime-mini` (cheaper). |
| `PROSPECTOR_VOICE`         | The agent voice. Defaults to the native `marin`. A bare native name (`marin`, `cedar`, …) uses the model's own audio; anything else (e.g. `fr-FR-Vivienne:DragonHDOmniLatestNeural`) is an Azure voice. See `prospector voices`. |

## Usage

List the French voices available on your resource:

```bash
prospector voices
```

Hear the same line spoken by several voices and pick one by ear (native vs Azure):

```bash
prospector preview --voices marin,cedar,fr-FR-Vivienne:DragonHDOmniLatestNeural
```

Native gpt-realtime voices (`marin`, `cedar`, …) are the most natural and lowest-latency and
speak French accurately; Azure voices (like DragonHD) are the path used for a cloned voice
(see [Custom voice](#custom-voice-status)). Override any call with `--voice`.

Run a live conversation over your microphone (press Ctrl-C to end). Use headphones — with
open laptop speakers the agent's own voice bleeds into the microphone:

```bash
prospector call \
  --product examples/product.md \
  --prospect examples/prospect.md \
  --requirements examples/requirements.md \
  --audio mic
```

Run without a microphone by feeding a recorded prospect utterance and saving the agent's
audio (this is exactly what the end-to-end test does). Generate a prospect line with
`prospector say`, then play it into a call:

```bash
prospector say "Oui allô, bonjour, c'est à quel sujet ?" --output prospect.wav
prospector call \
  --product examples/product.md \
  --prospect examples/prospect.md \
  --requirements examples/requirements.md \
  --audio file --input prospect.wav --output agent.wav
```

`--input` accepts any audio file (a real recording works too); `prospector say` just gives
you one without a microphone.

Record a short sample of your **own** voice to clone it — read `voices/script.fr.md` aloud in
a quiet room and press Ctrl-C when done. The clip is saved under `voices/` (git-ignored):

```bash
prospector record --output voices/yourname.wav
```

See `voices/README.md` for how to turn that sample into a cloned voice.

Useful options: `--voice` (override the voice), `--model`, `--identity` (how the agent
introduces itself), `--research` (paste pre-call company research), `--max-seconds` (mic
mode cap). See `prospector call --help`.

The three context files are plain markdown/text and drive everything:

- **product** — what you sell and the goal of the call (kept stable to save time).
- **prospect** — notes about this specific number/company.
- **requirements** — global rules for every call (target duration, tone, info to collect).

## Cost

Voice Live is billed per token (tiered by model: `gpt-realtime` = Pro, `gpt-realtime-mini`
= Basic). The tool prints the real token usage the service returns plus a labelled euro
estimate at the end of every call, so budgeting is based on data. The output-audio meter
depends on the voice: a **native** voice bills on *LLM Audio Output*, a **standard Azure**
voice on *Standard Speech Audio Output* (about half the rate), and a **cloned** voice on
*Custom Speech Audio Output* (~1.8× the standard rate). **Measured** on the Pro tier with the
native default, a short two-turn exchange (~11 s of agent speech) cost about **€0.026** —
extrapolated, roughly **€3–4 per hour** of active conversation on the native voice (about
**€2–3** with a standard Azure voice). So a couple of hours of testing a month is a few euros.
The estimate uses public retail rates; the token counts the service returns are the source of
truth.

## Custom voice status

The product's goal is to speak in the **salesperson's own cloned voice** — premade voices are
only a stopgap for this play-test. By default the agent currently speaks with a **native
gpt-realtime voice** (`marin`): the most natural and lowest-latency premade option, and
French-accurate (it scored 100/100 on Azure's French pronunciation assessment). Native voices
**cannot be cloned**, so they are a placeholder, not the destination.

Cloning a voice is **zero-shot**: a provider turns a short reference clip into a usable voice in
seconds — there is **no model fine-tuning and no GPU**. Record your consented sample with
`prospector record` (read `voices/script.fr.md`), then create an instant clone in a
clone-capable provider's playground (see `voices/README.md`). Two routes are tracked and
compared in the GitHub Issues: a **self-serve third-party clone** (instant, French, needs a
small cascade) and Azure **Personal Voice** (drops into this same pipeline as a config value,
billed on the custom-speech meter, but access is gated by Microsoft approval). Whichever voice
is used, the agent introduces itself **honestly** by default (it never claims to be a human),
keeping it aligned with the providers' terms and the EU AI Act.

## Testing

This project is validated **end-to-end against the real service first**; unit tests only
lock in behaviour that already works (see `AGENTS.md`).

```bash
pip install -e ".[dev]"

pytest tests/unit           # fast, no network
pytest tests/e2e            # calls the real Azure service (needs .env; costs a few cents)
```

The end-to-end test synthesizes a French prospect utterance, runs a real call, and checks
the agent replies in French, understands the prospect, and reports usage. It skips itself
automatically when Azure credentials are absent.

## What's next

Independent next steps are tracked as GitHub Issues on this repository.

## License

GPL-3.0-or-later. See [LICENSE](LICENSE).
