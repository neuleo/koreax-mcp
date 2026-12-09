"""Exact KoreaX private-buyer final EUR price calculator (road-ready in Germany, incl. customs, VAT, shipping & registration)."""

import math
from typing import Optional

from .constants import RESERVED_PRICES

MIN_API_PRICE = 850  # 10k KRW units
PRICE_ON_REQUEST_PORT_EUR = 100_000
SURCHARGE_RATE = 0.006121
SURCHARGE_BASE = 19.32
FIRST_PERCENTAGE = 0.10  # 10% Zoll
SECOND_PERCENTAGE = 0.19  # 19% MwSt
IMPORT_MULTIPLIER = (1.0 + FIRST_PERCENTAGE) * (1.0 + SECOND_PERCENTAGE)  # 1.309
FLAT_SURCHARGE = 2000.0
PORT_TO_REGISTRATION_EUR = 2300  # Dh in 558: Transport ab Rotterdam, Datenblatt, TÜV, Codierung, Zulassung
LOW_PRICE_TIERS = [
    {"up_to_eur": 15_000.0, "extra_eur": 1000.0},
    {"up_to_eur": 20_000.0, "extra_eur": 500.0},
]


def _apply_surcharge_and_round(base_eur: float) -> int:
    raw = base_eur * IMPORT_MULTIPLIER + FLAT_SURCHARGE
    adjusted = raw
    tier = next((t for t in LOW_PRICE_TIERS if raw <= t["up_to_eur"]), None)
    if tier:
        adjusted += tier["extra_eur"]
    for t in LOW_PRICE_TIERS:
        if raw > t["up_to_eur"]:
            adjusted = max(adjusted, t["up_to_eur"] + t["extra_eur"])
    return 100 * math.ceil(round(100.0 * adjusted) / 100.0 / 100.0)


def api_price_to_final_eur(api_price: Optional[float], exchange_rate: float) -> dict:
    """
    Convert KoreaX/Encar price (10,000 KRW units) to the exact final private-buyer EUR price
    ready for registration in Germany (port price + 2.300 EUR handling/TÜV/registration).
    """
    if api_price is None:
        return {"final_price_eur": None, "price_status": "price_on_request"}
    try:
        p_int = int(round(float(api_price)))
    except (TypeError, ValueError):
        return {"final_price_eur": None, "price_status": "price_on_request"}

    if p_int in RESERVED_PRICES:
        return {"final_price_eur": None, "price_status": "reserved_placeholder"}
    if not exchange_rate or exchange_rate <= 0 or p_int <= 0:
        return {"final_price_eur": None, "price_status": "price_on_request"}

    base_eur = round(10_000.0 * float(api_price) / exchange_rate)
    if base_eur <= 0:
        return {"final_price_eur": None, "price_status": "price_on_request"}

    fx_fee = round(SURCHARGE_RATE * base_eur + SURCHARGE_BASE)
    port_eur = _apply_surcharge_and_round(base_eur + fx_fee)
    if port_eur >= PRICE_ON_REQUEST_PORT_EUR:
        return {"final_price_eur": None, "price_status": "price_on_request_over_100k"}

    return {
        "final_price_eur": port_eur + PORT_TO_REGISTRATION_EUR,
        "price_status": "final_eur",
    }


def final_eur_to_api_price(final_eur: float, exchange_rate: float) -> int:
    """Inverse conversion: German road-ready final EUR target -> API price (10,000 KRW units) for query."""
    if not exchange_rate or exchange_rate <= 0 or final_eur <= 0:
        return MIN_API_PRICE
    port_target = max(0.0, float(final_eur) - PORT_TO_REGISTRATION_EUR)
    tier = next((t for t in LOW_PRICE_TIERS if port_target <= t["up_to_eur"] + t["extra_eur"]), None)
    adjusted = port_target - tier["extra_eur"] if tier else port_target
    o = max(0.0, (adjusted - FLAT_SURCHARGE) / IMPORT_MULTIPLIER)
    a = max(0.0, (o - SURCHARGE_BASE) / (1.0 + SURCHARGE_RATE))
    return max(0, round(a * exchange_rate / 10_000.0))
