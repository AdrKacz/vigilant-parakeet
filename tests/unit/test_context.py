"""Lock-in unit tests for the French instruction builder (pure functions, no network)."""
from prospector.context import DEFAULT_IDENTITY, build_instructions


def _write(tmp_path, name, text):
    p = tmp_path / name
    p.write_text(text, encoding="utf-8")
    return str(p)


def test_includes_all_sources(tmp_path):
    product = _write(tmp_path, "p.md", "Super produit cloud")
    prospect = _write(tmp_path, "c.md", "Boulangerie à Lyon")
    reqs = _write(tmp_path, "r.md", "Rester bref")
    out = build_instructions(product, prospect, reqs)
    assert "Super produit cloud" in out
    assert "Boulangerie à Lyon" in out
    assert "Rester bref" in out
    assert DEFAULT_IDENTITY in out


def test_research_block_optional(tmp_path):
    product = _write(tmp_path, "p.md", "produit")
    prospect = _write(tmp_path, "c.md", "prospect")
    without = build_instructions(product, prospect)
    assert "Recherche sur l'entreprise" not in without
    with_research = build_instructions(product, prospect, research="Chiffre d'affaires 2M")
    assert "Recherche sur l'entreprise" in with_research
    assert "Chiffre d'affaires 2M" in with_research


def test_custom_identity(tmp_path):
    product = _write(tmp_path, "p.md", "produit")
    prospect = _write(tmp_path, "c.md", "prospect")
    out = build_instructions(product, prospect, identity="Marc, commercial chez Acme")
    assert "Marc, commercial chez Acme" in out


def test_paralinguistic_tokens_are_exact_english(tmp_path):
    # The voice only renders the exact English tokens; the prompt must ask for those and
    # tell the model not to translate or speak them. Locks in the naturalness guidance.
    product = _write(tmp_path, "p.md", "produit")
    prospect = _write(tmp_path, "c.md", "prospect")
    out = build_instructions(product, prospect)
    for token in ("[laughter]", "[sighing]", "[breathing]"):
        assert token in out
    assert "Ne les traduis jamais" in out
