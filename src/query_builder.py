"""Encar / KoreaX query DSL builder matching frontend chunk 3905."""

from typing import Optional

from .constants import (
    BODY_CATEGORIES,
    resolve_color,
    resolve_drivetrain,
    resolve_fuel,
    resolve_manufacturer,
    resolve_option_codes,
    resolve_seat_color,
    resolve_transmission,
)
from .pricing import DEFAULT_PRICING_CONFIG, PricingConfig, final_eur_to_api_price


def _esc(val: str) -> str:
    return val.replace(".", "_.")


def _or_group(field: str, values: list[str]) -> str:
    if len(values) == 1:
        return f"{field}.{_esc(values[0])}."
    joined = "_.".join(f"{field}.{_esc(v)}." for v in values)
    return f"(Or.{joined})"


def build_encar_query(
    manufacturers: Optional[list[str]] = None,
    model_group: Optional[str] = None,
    model_includes: Optional[list[str]] = None,
    generations: Optional[list[str]] = None,
    configurations: Optional[list[str]] = None,
    detail_configs: Optional[list[str]] = None,
    category: Optional[str] = None,
    year_from: Optional[int] = None,
    year_to: Optional[int] = None,
    mileage_from: Optional[int] = None,
    mileage_to: Optional[int] = None,
    min_price_eur: Optional[float] = None,
    max_price_eur: Optional[float] = None,
    exchange_rate: float = 1435.97,
    pricing_config: Optional[PricingConfig] = None,
    fuel_type: Optional[str] = None,
    transmissions: Optional[list[str]] = None,
    drivetrains: Optional[list[str]] = None,
    color: Optional[str] = None,
    seat_colors: Optional[list[str]] = None,
    options: Optional[list[str]] = None,
) -> str:
    """Build exact Encar/KoreaX query string."""
    parts: list[str] = ["Hidden.N.", "SellType.일반.", "CarType.A."]

    resolved_mfrs = [resolve_manufacturer(m) for m in (manufacturers or []) if m and m.strip()]
    if len(resolved_mfrs) == 1:
        parts.append(f"Manufacturer.{_esc(resolved_mfrs[0])}.")
        if model_group:
            parts.append(f"ModelGroup.{_esc(model_group.strip())}.")
        elif model_includes:
            parts.append(_or_group("ModelGroup", [m.strip() for m in model_includes if m.strip()]))

        if generations:
            parts.append(_or_group("Model", [g.strip() for g in generations if g.strip()]))

        if not detail_configs and configurations:
            parts.append(_or_group("BadgeGroup", [c.strip() for c in configurations if c.strip()]))
        if detail_configs:
            parts.append(_or_group("Badge", [d.strip() for d in detail_configs if d.strip()]))
    elif len(resolved_mfrs) > 1:
        parts.append(_or_group("Manufacturer", resolved_mfrs))

    if year_from is not None or year_to is not None:
        yf = f"{int(year_from)}01" if year_from is not None else ""
        yt = f"{int(year_to)}12" if year_to is not None else ""
        parts.append(f"Year.range({yf}..{yt}).")

    if mileage_from is not None or mileage_to is not None:
        mf = str(int(mileage_from)) if mileage_from is not None else ""
        mt = str(int(mileage_to)) if mileage_to is not None else ""
        parts.append(f"Mileage.range({mf}..{mt}).")

    # Price filter in 10k KRW units (converted from German final EUR price)
    cfg = pricing_config or DEFAULT_PRICING_CONFIG
    api_min = cfg.min_api_price
    if min_price_eur is not None:
        # Leave small safety margin downward so boundary rounding never drops valid cars before local check
        api_min = max(cfg.min_api_price, final_eur_to_api_price(max(0.0, min_price_eur - 400), exchange_rate, cfg))
    if max_price_eur is not None:
        api_max = max(api_min, final_eur_to_api_price(max_price_eur + 400, exchange_rate, cfg))
        parts.append(f"Price.range({api_min}..{api_max}).")
    else:
        parts.append(f"Price.range({api_min}..).")

    if fuel_type and fuel_type.strip():
        parts.append(f"FuelType.{resolve_fuel(fuel_type)}.")

    if transmissions:
        trs = [resolve_transmission(t) for t in transmissions if t and t.strip()]
        if trs:
            parts.append(_or_group("Transmission", trs))

    if drivetrains:
        drs = [resolve_drivetrain(d) for d in drivetrains if d and d.strip()]
        if drs:
            parts.append(_or_group("Drivetrain", drs))

    if seat_colors:
        scs = [resolve_seat_color(s) for s in seat_colors if s and s.strip()]
        if scs:
            parts.append(_or_group("SeatColor", scs))

    if color and color.strip():
        parts.append(f"Color.{resolve_color(color)}.")

    if category and category.strip():
        cat_key = category.strip().lower()
        kr_cats = BODY_CATEGORIES.get(cat_key, [category.strip()])
        parts.append(_or_group("Category", kr_cats))

    if options:
        codes = resolve_option_codes(options)
        for code in codes:
            escaped_code = code.replace(")", "_)")
            parts.append(f"Options.{escaped_code}.")

    return "(And." + "_.".join(parts) + ")"
