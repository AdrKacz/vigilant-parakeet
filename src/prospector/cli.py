"""Command-line interface: `prospector call`, `say`, `record`, `preview` and `voices`."""
from __future__ import annotations

import argparse
import asyncio
import json
import urllib.request
from pathlib import Path

from .audio import play_pcm, read_wav_as_pcm, record_wav, require_ffmpeg, write_pcm_as_wav
from .config import Settings
from .context import DEFAULT_IDENTITY, build_instructions
from .pricing import estimate
from .session import CallResult, parse_voice, run_file_call, run_mic_call, run_preview_line
from .tts import DEFAULT_PROSPECT_VOICE, synth


async def _do_call(args, settings: Settings, model: str, voice: str, instructions: str) -> CallResult:
    if args.audio == "mic":
        return await run_mic_call(settings, model, voice, instructions, args.max_seconds)
    prospect_pcm = await read_wav_as_pcm(args.input) if args.input else None
    result = await run_file_call(settings, model, voice, instructions, prospect_pcm)
    if args.output and result.agent_pcm:
        await write_pcm_as_wav(args.output, result.agent_pcm)
    return result


def _report(result: CallResult, model: str, voice: str, output: str | None) -> None:
    print("\n=== Résumé de l'appel ===")
    print(f"modèle: {model} | voix: {voice}")
    if result.user_transcript:
        print(f"prospect: {result.user_transcript}")
    if result.agent_transcript:
        print(f"agent: {result.agent_transcript}")
    if result.first_audio_latency_ms:
        lat = result.first_audio_latency_ms
        print(f"latence 1er audio: {min(lat):.0f}-{max(lat):.0f} ms (n={len(lat)})")
    cost = estimate(
        model, result.audio_in, result.audio_out, result.text_in, result.text_out,
        voice_type=parse_voice(voice)["type"],
    )
    if any((result.audio_in, result.audio_out, result.text_in, result.text_out)):
        print(f"tokens audio in/out: {cost.audio_in}/{cost.audio_out} | texte in/out: {cost.text_in}/{cost.text_out}")
        print(f"coût estimé: ${cost.usd:.4f} (~{cost.eur:.4f} EUR)")
    if output and result.agent_pcm:
        print(f"audio agent écrit dans: {output}")


def cmd_call(args) -> None:
    settings = Settings.load()
    model = args.model or settings.model
    voice = args.voice or settings.voice
    instructions = build_instructions(
        args.product, args.prospect, args.requirements, args.research or "", args.identity
    )
    result = asyncio.run(_do_call(args, settings, model, voice, instructions))
    _report(result, model, voice, args.output)


_PREVIEW_TEXT = (
    "Bonjour Monsieur Bernard ! Je me permets de vous appeler au sujet de la facturation "
    "électronique qui devient obligatoire l'an prochain. Vous auriez deux petites minutes ?"
)


def cmd_preview(args) -> None:
    settings = Settings.load()
    audio_ok = True
    try:
        require_ffmpeg()
    except SystemExit:
        audio_ok = False
    voices = [v.strip() for v in args.voices.split(",") if v.strip()]
    for voice in voices:
        print(f"\n▶ {voice}")
        pcm = asyncio.run(run_preview_line(settings, settings.model, voice, args.text))
        if args.output_dir:
            path = f"{args.output_dir.rstrip('/')}/preview_{voice.replace(':', '_').replace('/', '_')}.wav"
            asyncio.run(write_pcm_as_wav(path, pcm))
            print(f"  écrit: {path}")
        if audio_ok:
            asyncio.run(play_pcm(pcm))
    if not audio_ok and not args.output_dir:
        print("\n(ffplay introuvable : relancez avec --output-dir pour écrire les .wav.)")


def cmd_say(args) -> None:
    settings = Settings.load()
    args.output.write_bytes(synth(settings, args.text, args.voice))
    print(f"écrit: {args.output}")


def cmd_record(args) -> None:
    require_ffmpeg()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    print(f"● Enregistrement ({args.seconds}s max) → {args.output}")
    print("  Lisez voices/script.fr.md à voix haute, ton naturel et posé. Ctrl-C pour arrêter.")
    asyncio.run(record_wav(str(args.output), args.seconds))
    print(f"✓ écrit : {args.output}")
    print("  Écoutez-le, puis créez un clone dans le playground de votre fournisseur (voices/README.md).")


def cmd_voices(args) -> None:
    settings = Settings.load()
    if not settings.api_key:
        raise SystemExit("`voices` needs AZURE_VOICELIVE_API_KEY set in .env.")
    url = f"https://{settings.region}.tts.speech.microsoft.com/cognitiveservices/voices/list"
    req = urllib.request.Request(url, headers={"Ocp-Apim-Subscription-Key": settings.api_key})
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.load(resp)
    fr = sorted(
        (v for v in data if v.get("Locale", "").startswith("fr-")),
        key=lambda v: v["ShortName"],
    )
    for v in fr:
        print(f"{v['ShortName']:<32} {v.get('Gender', ''):<7} {v.get('LocalName', '')}")
    print(f"\n{len(fr)} voix françaises sur {settings.region}.")
    print(
        "\nVoix natives gpt-realtime (les plus naturelles, --voice <nom>) : "
        "marin, cedar, alloy, ash, ballad, coral, echo, sage, shimmer, verse."
    )


def main() -> None:
    parser = argparse.ArgumentParser(prog="prospector", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    call = sub.add_parser("call", help="Run one prospecting conversation.")
    call.add_argument("--product", required=True, help="Path to the product brief (markdown/text).")
    call.add_argument("--prospect", required=True, help="Path to the prospect notes (markdown/text).")
    call.add_argument("--requirements", help="Path to global call requirements (markdown/text).")
    call.add_argument("--research", default="", help="Optional pre-call company research text.")
    call.add_argument("--identity", default=DEFAULT_IDENTITY, help="How the agent introduces itself.")
    call.add_argument("--audio", choices=("mic", "file"), default="mic", help="Audio backend.")
    call.add_argument("--input", help="file mode: prospect utterance audio (any format).")
    call.add_argument("--output", help="file mode: write the agent audio to this .wav.")
    call.add_argument("--model", help="Override the Voice Live model.")
    call.add_argument("--voice", help="Override the voice (see `prospector voices`).")
    call.add_argument("--max-seconds", type=int, default=120, help="mic mode: max call duration.")
    call.set_defaults(func=cmd_call)

    voices = sub.add_parser("voices", help="List French voices available on the resource.")
    voices.set_defaults(func=cmd_voices)

    say = sub.add_parser(
        "say", help="Synthesize a French line to a .wav (e.g. a prospect utterance for file mode)."
    )
    say.add_argument("text", help="French text to speak.")
    say.add_argument("--output", type=Path, required=True, help="Write the .wav here.")
    say.add_argument("--voice", default=DEFAULT_PROSPECT_VOICE, help="Azure voice short name.")
    say.set_defaults(func=cmd_say)

    record = sub.add_parser(
        "record", help="Record a clean voice sample to clone (see voices/README.md)."
    )
    record.add_argument(
        "--output", type=Path, required=True, help="Write the .wav here, e.g. voices/arthur.wav."
    )
    record.add_argument(
        "--seconds", type=int, default=90, help="Max recording length (Ctrl-C to stop early)."
    )
    record.set_defaults(func=cmd_record)

    preview = sub.add_parser(
        "preview", help="Hear the same line across voices to pick one (A/B by ear)."
    )
    preview.add_argument(
        "--voices",
        default="marin,cedar,fr-FR-Vivienne:DragonHDOmniLatestNeural",
        help="Comma-separated voices to compare (native: marin/cedar/… ; Azure: locale-Name:Model).",
    )
    preview.add_argument("--text", default=_PREVIEW_TEXT, help="French line to speak.")
    preview.add_argument("--output-dir", help="Also write each sample as a .wav here.")
    preview.set_defaults(func=cmd_preview)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
