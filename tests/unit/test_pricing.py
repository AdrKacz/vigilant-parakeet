"""Lock-in unit tests for cost estimation (pure functions, no network)."""
from prospector.pricing import USD_TO_EUR, estimate, tier_for


def test_tier_mapping():
    assert tier_for("gpt-realtime") == "pro"
    assert tier_for("gpt-realtime-mini") == "basic"
    assert tier_for("something-unknown") == "pro"  # safe default


def test_native_estimate_uses_llm_audio_output_meter():
    # Default voice is native (openai) -> output audio bills on "LLM Audio Output" (0.064 Pro).
    cost = estimate("gpt-realtime", audio_in=100, audio_out=200, text_in=1000, text_out=50)
    expected_usd = (100 * 0.032 + 200 * 0.064 + 1000 * 0.004 + 50 * 0.016) / 1000.0
    assert cost.usd == expected_usd
    assert cost.eur == expected_usd * USD_TO_EUR
    assert (cost.audio_in, cost.audio_out, cost.text_in, cost.text_out) == (100, 200, 1000, 50)


def test_azure_voice_uses_standard_speech_meter():
    # An Azure standard voice (e.g. DragonHD) bills output on "Standard Speech Audio Output"
    # (0.031 Pro) — cheaper than native audio, so overriding to it lowers the estimate.
    native = estimate("gpt-realtime", 100, 200, 1000, 50, voice_type="openai")
    azure = estimate("gpt-realtime", 100, 200, 1000, 50, voice_type="azure-standard")
    expected_azure = (100 * 0.032 + 200 * 0.031 + 1000 * 0.004 + 50 * 0.016) / 1000.0
    assert azure.usd == expected_azure
    assert azure.usd < native.usd


def test_cloned_voice_is_priciest_output():
    # A cloned voice (Custom Speech Audio Output) costs more than a standard Azure voice.
    azure = estimate("gpt-realtime", 0, 1000, 0, 0, voice_type="azure-standard")
    cloned = estimate("gpt-realtime", 0, 1000, 0, 0, voice_type="azure-custom")
    assert cloned.usd > azure.usd


def test_basic_is_cheaper_than_pro():
    args = dict(audio_in=1000, audio_out=1000, text_in=1000, text_out=1000)
    assert estimate("gpt-realtime-mini", **args).usd < estimate("gpt-realtime", **args).usd


def test_zero_usage_is_free():
    assert estimate("gpt-realtime", 0, 0, 0, 0).usd == 0.0
