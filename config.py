"""Configuració: llegeix el .env (clau de l'API i model)."""
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / ".env")

MODEL = os.environ.get("MODEL", "claude-sonnet-5-5")
# Umbral de confiança per sota del qual una factura queda per revisar
CONFIANCA_MINIMA = float(os.environ.get("CONFIANCA_MINIMA", "0.85"))
# Si el model declina una petició (stop_reason "refusal"), l'API la torna a fer amb el model de reserva per defecte.
FALLBACK_BETA = "server-side-fallback-2026-07-01"


def te_clau() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"))
