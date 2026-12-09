"""Parsers for KoreaX Next.js Server Action responses (R4, Zj) and detail SSR HTML."""

import json
import re
from typing import Any, Optional

from .constants import (
    COLORS_KR_TO_DE,
    DRIVETRAINS,
    FUELS_KR_TO_DE,
    MANUFACTURERS_KR_TO_EN,
    MODELS_KR_TO_EN,
    SEAT_COLORS_KR_TO_DE,
    TRANSMISSIONS_KR_TO_DE,
    translate_option_code,
)
from .models import KoreaxCarDetail, KoreaxCarSummary, KoreaxPhotoRef
from .pricing import PricingConfig, api_price_to_final_eur

ENCAR_PIC_BASE = "https://ci.encar.com"
DETAIL_URL_BASE = "https://koreax.de/catalog"


def format_first_registration(year_val: Any) -> Optional[str]:
    if year_val is None:
        return None
    s = str(int(year_val)) if isinstance(year_val, (int, float)) else str(year_val).strip()
    if len(s) >= 6:
        return f"{s[4:6]}/{s[:4]}"
    if len(s) == 4:
        return s
    return s or None


def translate_manufacturer(kr: str) -> str:
    return MANUFACTURERS_KR_TO_EN.get(kr, kr)


def translate_model(kr: str) -> str:
    if kr in MODELS_KR_TO_EN:
        return MODELS_KR_TO_EN[kr]
    out = kr
    out = re.sub(r"(\S)시리즈", r"\1 Series", out)
    out = re.sub(r"(\S)클래스", r"\1-Klasse", out)
    return out


def translate_fuel(kr: str) -> str:
    return FUELS_KR_TO_DE.get(kr, kr)


def translate_transmission(kr: str) -> str:
    return TRANSMISSIONS_KR_TO_DE.get(kr, kr)


def translate_color(kr: str) -> str:
    return COLORS_KR_TO_DE.get(kr, kr)


def parse_rsc_json(raw_text: str) -> dict[str, Any]:
    """Extract the primary JSON object from Next.js Server Action text/x-component stream."""
    for line in raw_text.splitlines():
        if line.startswith("1:"):
            return json.loads(line[2:])
    # Fallback: try finding first '{'
    idx = raw_text.find("{")
    if idx != -1:
        return json.loads(raw_text[idx:])
    raise ValueError("Keine JSON-Payload in Server-Action-Antwort gefunden.")


def parse_search_response(
    raw_text: str,
    exchange_rate: float,
    pricing_config: Optional[PricingConfig] = None,
) -> tuple[int, list[KoreaxCarSummary]]:
    """Parse R4 Server Action payload into (total_count, list[KoreaxCarSummary])."""
    data = parse_rsc_json(raw_text)
    total = int(data.get("Count") or 0)
    results = data.get("SearchResults") or []
    items: list[KoreaxCarSummary] = []

    for row in results:
        car_id = str(row.get("Id") or "").strip()
        if not car_id:
            continue
        mfr_kr = str(row.get("Manufacturer") or "")
        model_kr = str(row.get("Model") or "")
        badge = str(row.get("Badge") or "")
        fuel_kr = str(row.get("FuelType") or "")
        ev_type = row.get("EvType")
        year_raw = row.get("Year")
        mileage = row.get("Mileage")
        cond = row.get("Condition") or []
        photos = row.get("Photos") or []
        thumb = None
        if photos and isinstance(photos[0], dict) and photos[0].get("location"):
            thumb = f"{ENCAR_PIC_BASE}{photos[0]['location']}"
        elif row.get("Photo"):
            thumb = f"{ENCAR_PIC_BASE}{row['Photo']}001.jpg"

        price_info = api_price_to_final_eur(row.get("Price"), exchange_rate, pricing_config)

        items.append(
            KoreaxCarSummary(
                car_id=car_id,
                manufacturer=translate_manufacturer(mfr_kr),
                model=translate_model(model_kr),
                badge=badge,
                year_raw=int(year_raw) if year_raw is not None else None,
                first_registration=format_first_registration(year_raw),
                mileage_km=int(mileage) if mileage is not None else None,
                fuel_type=translate_fuel(fuel_kr),
                ev_type=str(ev_type) if ev_type else None,
                final_price_eur=price_info["final_price_eur"],
                price_status=price_info["price_status"],
                has_inspection="Inspection" in cond,
                has_record="Record" in cond,
                thumbnail_url=thumb,
                detail_url=f"{DETAIL_URL_BASE}/{car_id}",
            )
        )

    return total, items


def parse_facets_response(raw_text: str) -> dict[str, Any]:
    """Parse Zj iNav facet tree into clean bilingual dictionaries."""
    data = parse_rsc_json(raw_text)
    total_count = int(data.get("Count") or 0)
    nodes = (data.get("iNav") or {}).get("Nodes") or []

    parsed: dict[str, list[dict[str, Any]]] = {}

    def walk(node_list: list[dict[str, Any]]) -> None:
        for node in node_list:
            name = node.get("Name") or ""
            facets = node.get("Facets") or []
            if name and name != "CarType":
                entries: list[dict[str, Any]] = []
                for f in facets:
                    val = str(f.get("Value") or "")
                    label_en = f.get("DisplayValueEn") or f.get("DisplayValue") or val
                    if name == "Manufacturer":
                        label_en = translate_manufacturer(val) if val in MANUFACTURERS_KR_TO_EN else label_en
                    elif name == "FuelType":
                        label_en = translate_fuel(val)
                    elif name == "Transmission":
                        label_en = translate_transmission(val)
                    elif name == "Drivetrain":
                        label_en = DRIVETRAINS.get(val, val)
                    elif name == "Color":
                        label_en = translate_color(val)
                    elif name == "SeatColor":
                        label_en = SEAT_COLORS_KR_TO_DE.get(val, val)
                    elif name == "Options":
                        label_en = translate_option_code(val) or label_en

                    entries.append(
                        {
                            "value": val,
                            "label": label_en,
                            "count": int(f.get("Count") or 0),
                        }
                    )
                parsed[name] = entries

            for f in facets:
                refs = (f.get("Refinements") or {}).get("Nodes")
                if refs:
                    walk(refs)

    walk(nodes)
    return {"total_count": total_count, "facets": parsed}


def _extract_balanced_json(text: str, start_brace: int) -> Optional[str]:
    depth = 0
    in_str = False
    esc = False
    for idx in range(start_brace, len(text)):
        ch = text[idx]
        if esc:
            esc = False
            continue
        if ch == "\\" and in_str:
            esc = True
            continue
        if ch == '"':
            in_str = not in_str
            continue
        if not in_str:
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    return text[start_brace : idx + 1]
    return None


def parse_detail_html(
    html: str,
    car_id: str,
    pricing_config: Optional[PricingConfig] = None,
) -> Optional[KoreaxCarDetail]:
    """Extract embedded SSR initialData & initialRate from koreax.de/catalog/<id>."""
    if not html or len(html) < 500:
        return None

    unescaped = html.replace('\\"', '"')
    rate_match = re.search(r'"initialRate":([\d.]+)', unescaped)
    exchange_rate = float(rate_match.group(1)) if rate_match else 1435.97

    marker = '"initialData":{'
    idx = unescaped.find(marker)
    if idx == -1:
        return None

    json_str = _extract_balanced_json(unescaped, idx + len('"initialData":'))
    if not json_str:
        return None

    try:
        initial_data = json.loads(json_str)
    except json.JSONDecodeError:
        return None

    car = initial_data.get("car") or {}
    spec = car.get("spec") or {}
    cat = car.get("category") or {}
    ad = car.get("advertisement") or {}
    manage = car.get("manage") or {}
    raw_opts = car.get("options") or {}

    mfr_kr = str(cat.get("manufacturerName") or "")
    model_kr = str(cat.get("modelGroupName") or cat.get("modelName") or "")
    badge = str(cat.get("gradeName") or cat.get("gradeDetailName") or "")
    mfr = translate_manufacturer(mfr_kr)
    model = translate_model(model_kr)

    title_m = re.search(r"<title>(.*?)</title>", html, re.S | re.I)
    title = re.sub(r"\s*\|\s*KoreaX\s*$", "", title_m.group(1)).strip() if title_m else f"{mfr} {model} {badge}".strip()

    price_info = api_price_to_final_eur(ad.get("price"), exchange_rate, pricing_config)

    # Options
    option_codes: list[str] = []
    if isinstance(raw_opts, dict):
        for val in raw_opts.values():
            if isinstance(val, list):
                option_codes.extend(str(x) for x in val)
    elif isinstance(raw_opts, list):
        option_codes = [str(x) for x in raw_opts]
    option_codes = list(dict.fromkeys(option_codes))
    option_labels = [translate_option_code(c) or c for c in option_codes]

    # Photos (deduplicate by path, preserve order, skip redundant THUMBNAIL duplicates if OUTER/INNER exists)
    photos: list[KoreaxPhotoRef] = []
    seen_paths: set[str] = set()
    for p in car.get("photos") or []:
        path = p.get("path") or ""
        if not path or path in seen_paths:
            continue
        seen_paths.add(path)
        photos.append(
            KoreaxPhotoRef(
                index=len(photos) + 1,
                category=str(p.get("type") or ""),
                source_url=f"{ENCAR_PIC_BASE}{path}",
            )
        )

    year_month = cat.get("yearMonth") or cat.get("formYear")

    return KoreaxCarDetail(
        car_id=str(car_id),
        title=title,
        url=f"{DETAIL_URL_BASE}/{car_id}",
        manufacturer=mfr,
        model=model,
        badge=badge,
        first_registration=format_first_registration(year_month),
        mileage_km=int(spec["mileage"]) if spec.get("mileage") is not None else None,
        fuel_type=translate_fuel(str(spec.get("fuelName") or "")),
        transmission=translate_transmission(str(spec.get("transmissionName") or "")),
        body_type=str(spec.get("bodyName") or ""),
        color=translate_color(str(spec.get("colorName") or "")),
        seat_count=int(spec["seatCount"]) if spec.get("seatCount") is not None else None,
        power_ps=int(spec["powerPs"]) if spec.get("powerPs") is not None else None,
        power_kw=int(spec["powerKw"]) if spec.get("powerKw") is not None else None,
        displacement_cc=int(spec["displacementCc"]) if spec.get("displacementCc") is not None else None,
        final_price_eur=price_info["final_price_eur"],
        price_status=price_info["price_status"],
        exchange_rate_used=exchange_rate,
        view_count=manage.get("viewCount"),
        first_advertised=manage.get("firstAdvertisedDateTime"),
        last_modified=manage.get("modifyDateTime"),
        options=option_labels,
        option_codes=option_codes,
        photos=photos,
    )
