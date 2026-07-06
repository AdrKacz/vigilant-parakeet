"""Configuration loaded from environment / .env."""
from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


@dataclass
class Settings:
    endpoint: str
    api_key: str | None
    region: str
    model: str
    voice: str

    @classmethod
    def load(cls) -> "Settings":
        endpoint = os.environ.get("AZURE_VOICELIVE_ENDPOINT", "").strip().rstrip("/")
        if not endpoint:
            raise SystemExit(
                "AZURE_VOICELIVE_ENDPOINT is not set. Copy .env.example to .env and fill it in."
            )
        return cls(
            endpoint=endpoint,
            api_key=os.environ.get("AZURE_VOICELIVE_API_KEY", "").strip() or None,
            region=os.environ.get("AZURE_VOICELIVE_REGION", "francecentral").strip(),
            model=os.environ.get("PROSPECTOR_MODEL", "gpt-realtime").strip(),
            voice=os.environ.get(
                "PROSPECTOR_VOICE", "fr-FR-Vivienne:DragonHDOmniLatestNeural"
            ).strip(),
        )

    def credential(self):
        """Return an Azure credential: API key if provided, else `az login` token."""
        if self.api_key:
            from azure.core.credentials import AzureKeyCredential

            return AzureKeyCredential(self.api_key)
        from azure.identity.aio import DefaultAzureCredential

        return DefaultAzureCredential()
