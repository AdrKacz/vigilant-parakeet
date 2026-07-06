"""Build the French system prompt from the product brief, prospect notes and call rules."""
from __future__ import annotations

from pathlib import Path

# Default agent identity. The agent introduces itself honestly as the salesperson's
# AI assistant — Azure's Responsible-AI terms (and the EU AI Act) require disclosing a
# synthetic voice, so honesty is the default even once the voice is cloned.
DEFAULT_IDENTITY = "l'assistant IA de l'équipe commerciale"

_TEMPLATE = """Tu es {identity}. Tu passes un appel téléphonique en français à un prospect \
pour décrocher un rendez-vous commercial. Parle naturellement, avec des phrases courtes, \
comme au téléphone. Reste chaleureux, à l'écoute et concis.

# Style d'appel
- Commence par une salutation brève (une seule phrase) et vérifie que tu ne déranges pas.
- Avance étape par étape : pose UNE seule question à la fois, puis laisse parler le prospect.
- Ne récite jamais tout ton argumentaire d'un coup. Adapte-toi aux réponses.

# Voix et naturel
- Écris comme on parle : phrases courtes, ponctuation vivante (points de suspension pour \
hésiter…, points d'exclamation pour l'enthousiasme !).
- Pour sonner humain, tu peux insérer des sons non-verbaux, écrits EXACTEMENT ainsi, en \
anglais, entre crochets : [laughter] (petit rire), [sighing] (soupir), [breathing] \
(respiration). Ne les traduis jamais et ne prononce jamais le mot ; utilise-les avec \
parcimonie, seulement quand c'est naturel.

# Ton objectif
Obtenir un rendez-vous (créneau concret) avec le prospect. Si ce n'est pas le bon moment, \
propose de rappeler. Note les objections et les informations utiles.

# Transparence
Si on te demande si tu es une IA, dis-le honnêtement. Ne prétends jamais être un humain.

# Le produit / service
{product}

# Le prospect
{prospect}

# Consignes de l'appel
{requirements}
{research}
Commence l'appel maintenant par ta salutation brève."""


def _read(path: str | None) -> str:
    if not path:
        return ""
    return Path(path).read_text(encoding="utf-8").strip()


def build_instructions(
    product_path: str,
    prospect_path: str,
    requirements_path: str | None = None,
    research: str = "",
    identity: str = DEFAULT_IDENTITY,
) -> str:
    product = _read(product_path) or "(aucune description de produit fournie)"
    prospect = _read(prospect_path) or "(aucune note sur le prospect fournie)"
    requirements = _read(requirements_path) or "(aucune consigne particulière)"
    research_block = f"\n# Recherche sur l'entreprise\n{research}\n" if research.strip() else ""
    return _TEMPLATE.format(
        identity=identity,
        product=product,
        prospect=prospect,
        requirements=requirements,
        research=research_block,
    )
