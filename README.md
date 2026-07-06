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
- **The voice is a config value.** Today the agent uses a high-definition, expressive
  French neural voice (Azure **DragonHD**). The same field later accepts a *cloned* voice
  with no code change (see [Custom voice](#custom-voice-status)).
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
call requirements) decides what to say → the DragonHD voice speaks the reply. To sound
human it writes with lively punctuation and can drop in non-verbal cues — a short laugh, a
sigh — that the voice renders as real sounds. If the prospect talks over the agent, the
agent stops instantly (barge-in). The agent opens the call with a short greeting.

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
| `PROSPECTOR_VOICE`         | A French voice (see `prospector voices`). Defaults to the DragonHD voice `fr-FR-Vivienne:DragonHDOmniLatestNeural`. |

## Usage

List the French voices available on your resource:

```bash
prospector voices
```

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
estimate at the end of every call, so budgeting is based on data. **Measured** on the Pro
tier, a ~33 s exchange cost about **€0.03** — roughly **€2–3 per hour** of active
conversation, so a couple of hours of testing a month is a few euros. A cloned voice renders
output on a pricier meter (~1.8× the audio-output part), so expect ~€3–4/hour there. The
estimate uses public retail rates; the token counts the service returns are the source of
truth.

## Custom voice status

The agent currently speaks with a **high-definition, expressive standard voice** (Azure
DragonHD) — no approval needed. The product's aim is to speak in the **salesperson's own
cloned voice**. There are two routes, tracked and compared in the GitHub Issues: Azure
**Personal Voice** (drops into this same pipeline as a config value, but access is gated by
Microsoft approval) and a **self-serve third-party clone** (instant from a short sample, but
it needs a small cascade). Whichever voice is used, the agent introduces itself **honestly**
by default (it never claims to be a human), keeping it aligned with the providers' terms and
the EU AI Act.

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
