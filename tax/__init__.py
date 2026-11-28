"""Motor fiscal: codi determinista, sense IA. Les mateixes dades donen sempre el mateix resultat."""
from decimal import ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")


def d(x) -> Decimal:
    """Converteix a Decimal sense errors de coma flotant (via str)."""
    if x is None:
        return Decimal("0")
    if isinstance(x, Decimal):
        return x
    return Decimal(str(x))


def money(x) -> Decimal:
    """Arrodoneix a cèntims (mig cap amunt, com fa l'AEAT)."""
    return d(x).quantize(CENT, rounding=ROUND_HALF_UP)
