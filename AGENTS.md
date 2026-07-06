# Working method for agents

How to work in this repository. This file is **only** about *how* to work — not what the
project does or how to run it (that lives in `README.md`).

## Testing philosophy — end-to-end first

- **Prove it works end-to-end before writing any unit test.** Run the real thing against
  the real service, with nothing mocked. An end-to-end pass is what tells you the design is
  correct.
- **Unit tests come only after**, to *lock in* behaviour that is already proven to work.
  They are not a way to discover whether something works. Do not write them first.
- Keep end-to-end tests runnable and un-mocked. They may need real credentials and may cost
  a little money; that is expected and is the point.
- To test real-time behaviour (turn-taking, barge-in) without a human in the loop, **inject a
  scripted input source in place of the microphone** and drive the real service. Substitute
  only the input device — exactly like file mode, everything else stays un-mocked — so you can
  measure things like interruption latency deterministically.

## Verify, don't assume

- Verify every assumption with a quick experiment, a code probe, or an authoritative source
  before you rely on it. Do not guess API shapes, prices, region availability, or model
  behaviour — check them.
- Treat vendor docs as fallible, especially for fast-moving services: they can be ambiguous
  or out of date. A 60-second live probe against the real endpoint beats a doc note — more
  than once here a capability the docs implied was unavailable worked fine when tried.
- For prices, region/feature availability, and subscription entitlements, go to
  machine-readable ground truth, not third-party summaries: the **Azure Retail Prices API**
  (`prices.azure.com/api/retail/prices`) for exact meter rates, the Speech **supported-regions
  tables** for per-feature availability (it differs sharply feature to feature — e.g. a region
  can have native speech-to-speech but not voice cloning), and `az account show` for the
  actual subscription. An external audit here got both the pricing *unit* and region
  availability wrong; these sources settled it.
- The right **meter** depends on configuration, not just the tier. Reply audio, for example,
  bills on a different meter for a native model voice, a standard Azure voice, or a cloned
  voice — roughly a 2x spread. Estimate against the meter the current config actually bills,
  or the euro figure drifts silently when a default changes.
- When results are surprising or unclear, stop and dig in until there is no grey area.

## Judging subjective quality (e.g. voice naturalness)

- Some qualities the product depends on are subjective. For voice "humanness", automated
  MOS/naturalness models were measured here to only flag *gross* defects (obvious robotic
  speech) while failing to separate good modern neural voices — and they can even penalise
  the expressive delivery we actually want. Don't trust a single automated score to pick a
  "better" voice, and don't ship a heavy model just to produce one.
- Judge such qualities with **human A/B listening** plus **objective, decision-relevant
  measurements** (latency, cost) and provider reputation. Capture short comparable samples
  (same text, same format) so a human can compare them directly.

## Explore gated or uncertain paths, and measure

- When a requirement may be blocked (legal, regional, access-gated) or when there are
  several plausible designs, explore more than one path and **measure** instead of arguing
  from first principles. Prefer real numbers (latency, cost) over opinions.
- Pick the simplest option that meets the constraints. Do not add code, abstractions, or
  infrastructure that the current problem does not require.
- Lean on managed cloud services for the hard AI pieces (speech, LLM, voice) rather than
  self-hosting or fine-tuning models locally — the laptop is for development only, and the
  real engineering problem is the conversation harness (turn-taking, barge-in, saying the
  right thing), not reproducing frontier speech models.
- **Know which class of model you are reaching for.** Speech *understanding* (ASR — turning
  speech into text, e.g. an "audio" model that transcribes and answers questions) is a
  different thing from speech *generation* (TTS, and voice cloning). A model marketed for
  "voice" or "audio" may only do one of them — verify before planning around it.
- **Voice cloning is zero-shot inference, not training.** A modern clone is produced from a
  few seconds to a minute of clean reference audio through a provider's API, in seconds — no
  GPU, no fine-tune. (Only "professional/studio" voices need long recordings and real
  training.) Reach for a managed instant-clone API before considering self-hosting a model.

## Latency is usually a concurrency bug, not the language

- Before blaming the implementation language for latency, **measure the harness's own
  overhead**. Here it added ~10 ms to a whole reply — negligible next to network and model
  time — so Python stayed.
- A "slow, robotic" feel came instead from a **blocking call inside the event loop**: awaiting
  audio playback to drain sat on the same coroutine that had to notice the prospect
  interrupting, so barge-in lagged by over a second. The fix was to move the blocking work to
  its own task (a queue plus a background writer), not to change languages. Keep anything that
  can block off the path that must stay responsive.

## Own the outcome

- If something fails — a tool, the service, or code from an earlier session — treat it as
  yours to investigate and fix. Don't route around a failure without understanding it.

## Repository hygiene — the repo holds only the present truth

- The repository must reflect only what is true and in use *now* on this branch. No dead
  code, no leftover artefacts, no commented-out alternatives, no references to issues or
  past/future plans inside the code or docs.
- Anything hypothetical, historical, or planned belongs elsewhere: **git history** keeps the
  past for free, and **GitHub Issues** hold the roadmap and anything speculative.
- Nothing important may live only on a local machine. If a piece of knowledge helps future
  work, put it in the repository (usually `README.md` or this file). Leave no notes, scratch
  files, or state behind when the work is ready for review.
- Keep a **single source of truth** for defaults and config. Don't repeat a default in both
  the code and an example/config file — they drift silently (a stale `.env.example` default
  once overrode a fixed code default here). Show such values as commented reference only.
- Keep `README.md` and this file up to date **the moment** something changes, so the next
  session never needs to be told the same thing twice.

## Issues are self-contained

- Each issue must be solvable and mergeable on its own, in a single pull request, with no
  overlap and no required follow-up. Do not split work into dependent sub-issues.
