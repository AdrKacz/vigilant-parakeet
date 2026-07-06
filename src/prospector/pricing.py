"""Cost estimation from real token usage reported by Voice Live.

Rates are USD per 1,000 tokens, taken from the Azure Retail Prices API for the
"Voice Live API" meters (https://prices.azure.com/api/retail/prices). For our
config (native gpt-realtime input + a standard Azure voice for output):

  audio_in           -> "LLM Audio Input" meter   (model hears audio natively; no separate STT)
  audio_out_standard -> "Standard Speech Audio Output" meter (a standard Azure voice renders the reply)
  text_in / text_out -> "LLM Text" meters         (instructions + generated text)

A cloned Personal Voice would instead bill output on the "Custom Speech Audio
Output" meter (~1.8x the standard rate); add that when cloning lands.

The token counts returned by the service are the source of truth; the euro figure
here is a labelled estimate.
"""
from __future__ import annotations

from dataclasses import dataclass

# tier -> USD / 1K tokens (Pro = gpt-realtime family; Basic = the -mini family, "Std" meters)
_RATES = {
    "pro": {"audio_in": 0.032, "audio_out_standard": 0.031, "text_in": 0.004, "text_out": 0.016},
    "basic": {"audio_in": 0.011, "audio_out_standard": 0.026, "text_in": 0.00066, "text_out": 0.00264},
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


def estimate(model: str, audio_in: int, audio_out: int, text_in: int, text_out: int) -> Cost:
    """Estimate cost from token counts (summed across the call's turns)."""
    rates = _RATES[tier_for(model)]
    usd = (
        audio_in * rates["audio_in"]
        + audio_out * rates["audio_out_standard"]
        + text_in * rates["text_in"]
        + text_out * rates["text_out"]
    ) / 1000.0
    return Cost(audio_in, audio_out, text_in, text_out, usd, usd * USD_TO_EUR)
