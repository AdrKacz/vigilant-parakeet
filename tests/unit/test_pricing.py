"""Lock-in unit tests for cost estimation (pure functions, no network)."""
from prospector.pricing import USD_TO_EUR, estimate, tier_for


def test_tier_mapping():
    assert tier_for("gpt-realtime") == "pro"
    assert tier_for("gpt-realtime-mini") == "basic"
    assert tier_for("something-unknown") == "pro"  # safe default


def test_pro_estimate_matches_rates():
    cost = estimate("gpt-realtime", audio_in=100, audio_out=200, text_in=1000, text_out=50)
    # (100*0.032 + 200*0.031 + 1000*0.004 + 50*0.016) / 1000
    expected_usd = (3.2 + 6.2 + 4.0 + 0.8) / 1000.0
    assert cost.usd == expected_usd
    assert cost.eur == expected_usd * USD_TO_EUR
    assert (cost.audio_in, cost.audio_out, cost.text_in, cost.text_out) == (100, 200, 1000, 50)


def test_basic_is_cheaper_than_pro():
    args = dict(audio_in=1000, audio_out=1000, text_in=1000, text_out=1000)
    assert estimate("gpt-realtime-mini", **args).usd < estimate("gpt-realtime", **args).usd


def test_zero_usage_is_free():
    assert estimate("gpt-realtime", 0, 0, 0, 0).usd == 0.0
