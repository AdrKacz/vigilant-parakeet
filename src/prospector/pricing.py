"""Cost estimation from real token usage reported by Voice Live.

Rates are USD per 1,000 tokens, taken from the Azure Retail Prices API for the
"Voice Live API" meters (https://prices.azure.com/api/retail/prices, productName
"Azure Speech"). The model hears the prospect natively, so input audio always bills
on "LLM Audio Input"; text bills on "LLM Text". The *output* audio meter depends on
which voice renders the reply:

  openai (native marin/cedar) -> "LLM Audio Output" meter      (the model speaks; default)
  azure-standard (e.g. DragonHD) -> "Standard Speech Audio Output" meter (Azure TTS renders it)
  azure-custom / azure-personal (cloned) -> "Custom Speech Audio Output" meter (~1.8x standard)

The token counts returned by the service are the source of truth; the euro figure
here is a labelled estimate.
"""
from __future__ import annotations

from dataclasses import dataclass

# tier -> USD / 1K tokens (Pro = gpt-realtime family; Basic = the -mini family, "Std" meters).
# Output-audio rates are keyed by voice type so the estimate matches the meter actually billed.
_RATES = {
    "pro": {
        "audio_in": 0.032, "text_in": 0.004, "text_out": 0.016,
        "openai": 0.064, "azure-standard": 0.031, "azure-custom": 0.055, "azure-personal": 0.055,
    },
    "basic": {
        "audio_in": 0.011, "text_in": 0.00066, "text_out": 0.00264,
        "openai": 0.022, "azure-standard": 0.026, "azure-custom": 0.05, "azure-personal": 0.05,
    },
}

_MODEL_TIER = {
    "gpt-realtime": "pro",
    "gpt-4o-realtime-preview": "pro",
    "gpt-4o": "pro",
    "gpt-4.1": "pro",
    "gpt-realtime-mini": "basic",
    "gpt-4o-mini-realtime-preview": "basic",
    "gpt-4o-mini": "basic",
}

# USD -> EUR. Static, clearly an approximation; override in one place if needed.
USD_TO_EUR = 0.92


def tier_for(model: str) -> str:
    return _MODEL_TIER.get(model, "pro")


@dataclass
class Cost:
    audio_in: int
    audio_out: int
    text_in: int
    text_out: int
    usd: float
    eur: float


def estimate(
    model: str, audio_in: int, audio_out: int, text_in: int, text_out: int,
    voice_type: str = "openai",
) -> Cost:
    """Estimate cost from token counts (summed across the call's turns).

    `voice_type` selects the output-audio meter (see module docstring). It defaults
    to "openai" because the default voice is a native gpt-realtime voice.
    """
    rates = _RATES[tier_for(model)]
    audio_out_rate = rates.get(voice_type, rates["openai"])
    usd = (
        audio_in * rates["audio_in"]
        + audio_out * audio_out_rate
        + text_in * rates["text_in"]
        + text_out * rates["text_out"]
    ) / 1000.0
    return Cost(audio_in, audio_out, text_in, text_out, usd, usd * USD_TO_EUR)
