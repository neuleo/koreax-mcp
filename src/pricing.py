"""Dynamic KoreaX private-buyer final EUR price calculator (road-ready in Germany)."""

import math
import re
from typing import Any, Optional

from pydantic import BaseModel, Field

from .constants import RESERVED_PRICES


class PricingConfig(BaseModel):
    min_api_price: int = 850
    price_on_request_port_eur: int = 100_000
    surcharge_rate: float = 0.006121
    surcharge_base: float = 19.32
    first_percentage: float = 0.10
    second_percentage: float = 0.19
    flat_surcharge: float = 2000.0
    port_to_registration_eur: int = 2300
    low_price_tiers: list[dict[str, float]] = Field(
        default_factory=lambda: [
            {"up_to_eur": 15_000.0, "extra_eur": 1000.0},
            {"up_to_eur": 20_000.0, "extra_eur": 500.0},
        ]
    )
    reserved_prices: list[int] = Field(default_factory=lambda: list(RESERVED_PRICES))
    source: str = "defaults"

    @property
    def import_multiplier(self) -> float:
        return (1.0 + self.first_percentage) * (1.0 + self.second_percentage)


DEFAULT_PRICING_CONFIG = PricingConfig()


def _parse_js_number(raw: str) -> float:
    return float(raw.strip())


def _extract_exported_var_value(js_text: str, export_key: str) -> Optional[str]:
    """Find minified local variable name for export_key (e.g. 'Dh') and return its assignment RHS."""
    m_exp = re.search(rf"\b{re.escape(export_key)}:function\(\)\{{return\s+([a-zA-Z0-9_$]+)\}}", js_text)
    if not m_exp:
        return None
    var_name = m_exp.group(1)
    # Search in let/var/comma-separated declarations after exports
    m_assign = re.search(
        rf"(?:let|var|const|,)\s*{re.escape(var_name)}\s*=\s*(\[[^\]]+\]|[\d.eE+-]+)(?=[,;}}])",
        js_text,
    )
    return m_assign.group(1).strip() if m_assign else None


def extract_pricing_config_from_js(js_text: str) -> Optional[PricingConfig]:
    """Extract live pricing & fee constants from KoreaX frontend JS bundle."""
    if "FIRST_PERCENTAGE" not in js_text or "LOW_PRICE_TIERS" not in js_text:
        return None

    cfg_data: dict[str, Any] = DEFAULT_PRICING_CONFIG.model_dump()

    m_fx = re.search(r"\{RATE:([\d.eE+-]+),BASE:([\d.eE+-]+)\}", js_text)
    if m_fx:
        cfg_data["surcharge_rate"] = _parse_js_number(m_fx.group(1))
        cfg_data["surcharge_base"] = _parse_js_number(m_fx.group(2))

    m_hg = re.search(
        r"\{FIRST_PERCENTAGE:([\d.eE+-]+),SECOND_PERCENTAGE:([\d.eE+-]+),FLAT_SURCHARGE:([\d.eE+-]+),LOW_PRICE_TIERS:\[(.*?)\]\}",
        js_text,
    )
    if m_hg:
        cfg_data["first_percentage"] = _parse_js_number(m_hg.group(1))
        cfg_data["second_percentage"] = _parse_js_number(m_hg.group(2))
        cfg_data["flat_surcharge"] = _parse_js_number(m_hg.group(3))
        tiers_raw = m_hg.group(4)
        tiers: list[dict[str, float]] = []
        for mt in re.finditer(r"\{UP_TO_EUR:([\d.eE+-]+),EXTRA_EUR:([\d.eE+-]+)\}", tiers_raw):
            tiers.append(
                {
                    "up_to_eur": _parse_js_number(mt.group(1)),
                    "extra_eur": _parse_js_number(mt.group(2)),
                }
            )
        if tiers:
            cfg_data["low_price_tiers"] = tiers

    if (dh_raw := _extract_exported_var_value(js_text, "Dh")) is not None:
        cfg_data["port_to_registration_eur"] = int(round(_parse_js_number(dh_raw)))
    if (nu_raw := _extract_exported_var_value(js_text, "NU")) is not None:
        cfg_data["min_api_price"] = int(round(_parse_js_number(nu_raw)))
    if (jb_raw := _extract_exported_var_value(js_text, "jB")) is not None:
        cfg_data["price_on_request_port_eur"] = int(round(_parse_js_number(jb_raw)))
    if (vk_raw := _extract_exported_var_value(js_text, "Vk")) is not None and vk_raw.startswith("["):
        nums = [int(x) for x in re.findall(r"\d+", vk_raw)]
        if nums:
            cfg_data["reserved_prices"] = nums

    cfg_data["source"] = "live_js"
    return PricingConfig(**cfg_data)


def _apply_surcharge_and_round(base_eur: float, cfg: PricingConfig) -> int:
    raw = base_eur * cfg.import_multiplier + cfg.flat_surcharge
    adjusted = raw
    tier = next((t for t in cfg.low_price_tiers if raw <= t["up_to_eur"]), None)
    if tier:
        adjusted += tier["extra_eur"]
    for t in cfg.low_price_tiers:
        if raw > t["up_to_eur"]:
            adjusted = max(adjusted, t["up_to_eur"] + t["extra_eur"])
    return 100 * math.ceil(round(100.0 * adjusted) / 100.0 / 100.0)


def api_price_to_final_eur(
    api_price: Optional[float],
    exchange_rate: float,
    config: Optional[PricingConfig] = None,
) -> dict:
    """
    Convert KoreaX/Encar price (10,000 KRW units) to the exact final private-buyer EUR price
    ready for registration in Germany (port price + handling/TÜV/registration).
    """
    cfg = config or DEFAULT_PRICING_CONFIG
    if api_price is None:
        return {"final_price_eur": None, "price_status": "price_on_request"}
    try:
        p_int = int(round(float(api_price)))
    except (TypeError, ValueError):
        return {"final_price_eur": None, "price_status": "price_on_request"}

    if p_int in cfg.reserved_prices:
        return {"final_price_eur": None, "price_status": "reserved_placeholder"}
    if not exchange_rate or exchange_rate <= 0 or p_int <= 0:
        return {"final_price_eur": None, "price_status": "price_on_request"}

    base_eur = round(10_000.0 * float(api_price) / exchange_rate)
    if base_eur <= 0:
        return {"final_price_eur": None, "price_status": "price_on_request"}

    fx_fee = round(cfg.surcharge_rate * base_eur + cfg.surcharge_base)
    port_eur = _apply_surcharge_and_round(base_eur + fx_fee, cfg)
    if port_eur >= cfg.price_on_request_port_eur:
        return {
            "final_price_eur": None,
            "port_price_eur": None,
            "port_to_registration_eur": None,
            "price_status": "price_on_request_over_100k",
        }

    return {
        "final_price_eur": port_eur + cfg.port_to_registration_eur,
        "port_price_eur": port_eur,
        "port_to_registration_eur": cfg.port_to_registration_eur,
        "price_status": "estimated_final_eur",
    }


def final_eur_to_api_price(
    final_eur: float,
    exchange_rate: float,
    config: Optional[PricingConfig] = None,
) -> int:
    """Inverse conversion: German road-ready final EUR target -> API price (10,000 KRW units)."""
    cfg = config or DEFAULT_PRICING_CONFIG
    if not exchange_rate or exchange_rate <= 0 or final_eur <= 0:
        return cfg.min_api_price
    port_target = max(0.0, float(final_eur) - cfg.port_to_registration_eur)
    tier = next((t for t in cfg.low_price_tiers if port_target <= t["up_to_eur"] + t["extra_eur"]), None)
    adjusted = port_target - tier["extra_eur"] if tier else port_target
    o = max(0.0, (adjusted - cfg.flat_surcharge) / cfg.import_multiplier)
    a = max(0.0, (o - cfg.surcharge_base) / (1.0 + cfg.surcharge_rate))
    return max(0, round(a * exchange_rate / 10_000.0))
