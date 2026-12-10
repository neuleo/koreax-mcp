"""Parsers for KoreaX Next.js Server Action responses (R4, Zj) and detail SSR HTML."""

import json
import re
from typing import Any, Optional

from .constants import (
    ACCIDENT_TYPE_MAP,
    COLORS_KR_TO_DE,
    DRIVETRAINS,
    FUELS_KR_TO_DE,
    INSPECTION_PARTS_KR_TO_DE,
    INSPECTION_STATUS_KR_TO_DE,
    MANUFACTURERS_KR_TO_EN,
    MODELS_KR_TO_EN,
    OPTIONS_CATALOG,
    SEAT_COLORS_KR_TO_DE,
    TRANSMISSIONS_KR_TO_DE,
    translate_option_code,
)
from .models import (
    KoreaxAccidentEntry,
    KoreaxAccidentHistory,
    KoreaxBodyRepairPart,
    KoreaxCarDetail,
    KoreaxCarSummary,
    KoreaxHistorySources,
    KoreaxInspectionSummary,
    KoreaxOptionItem,
    KoreaxPhotoRef,
    KoreaxPriceBreakdown,
)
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
    include_history: bool = True,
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
    vehicle_specs = initial_data.get("vehicleSpecs") or {}

    mfr_kr = str(cat.get("manufacturerName") or "")
    model_kr = str(cat.get("modelGroupName") or cat.get("modelName") or "")
    badge = str(cat.get("gradeName") or cat.get("gradeDetailName") or "")
    mfr = translate_manufacturer(mfr_kr)
    model = translate_model(model_kr)

    title_m = re.search(r"<title>(.*?)</title>", html, re.S | re.I)
    title = re.sub(r"\s*\|\s*KoreaX\s*$", "", title_m.group(1)).strip() if title_m else f"{mfr} {model} {badge}".strip()

    price_info = api_price_to_final_eur(ad.get("price"), exchange_rate, pricing_config)
    price_breakdown = KoreaxPriceBreakdown(
        estimated_final_price_eur=price_info["final_price_eur"],
        port_price_eur=price_info.get("port_price_eur"),
        port_to_registration_eur=price_info.get("port_to_registration_eur"),
        price_status=price_info["price_status"],
    )

    # Options: support BOTH list[dict] (new SSR) and dict[str, list[str]] (legacy Encar shape)
    option_items: list[KoreaxOptionItem] = []
    option_codes: list[str] = []
    seen_codes: set[str] = set()

    def _add_opt(code: str, title_hint: Optional[str] = None, cat_hint: Optional[str] = None) -> None:
        c_str = str(code).strip()
        if not c_str or c_str in seen_codes:
            return
        seen_codes.add(c_str)
        option_codes.append(c_str)
        catalog_meta = OPTIONS_CATALOG.get(c_str)
        resolved_title = (
            (catalog_meta.get("de") if catalog_meta else None)
            or title_hint
            or f"Option {c_str}"
        )
        resolved_cat = (catalog_meta.get("category") if catalog_meta else None) or cat_hint or "other"
        option_items.append(KoreaxOptionItem(code=c_str, title=resolved_title, category=resolved_cat))

    if isinstance(raw_opts, dict):
        for val in raw_opts.values():
            if isinstance(val, list):
                for x in val:
                    if isinstance(x, dict):
                        _add_opt(x.get("code", ""), x.get("title"), x.get("category"))
                    else:
                        _add_opt(str(x))
    elif isinstance(raw_opts, list):
        for x in raw_opts:
            if isinstance(x, dict):
                _add_opt(x.get("code", ""), x.get("title"), x.get("category"))
            else:
                _add_opt(str(x))

    # Photos (deduplicate by path, preserve order)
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
    vehicle_id = car.get("vehicleId") or car_id
    vehicle_no = car.get("vehicleNo")

    # Technical specs: combine car.spec and initialData.vehicleSpecs
    power_ps_raw = spec.get("powerPs") or vehicle_specs.get("enginePowerHp")
    power_kw_raw = spec.get("powerKw") or vehicle_specs.get("enginePowerKw")
    torque_raw = vehicle_specs.get("torqueNm")
    disp_raw = spec.get("displacementCc") or spec.get("displacement")
    drivetrain_raw = vehicle_specs.get("driveType") or spec.get("drivetrain")

    # Parse embedded SSR inspection & insuranceRecord if requested
    history_sources = KoreaxHistorySources()
    accident_history = None
    inspection_report = None
    vin_val = car.get("vin")

    if include_history:
        ssr_insp = initial_data.get("inspection")
        if isinstance(ssr_insp, dict) and (ssr_insp.get("master") or ssr_insp.get("outers") is not None):
            inspection_report = parse_inspection_report(ssr_insp)
            if inspection_report.vin and not vin_val:
                vin_val = inspection_report.vin
            history_sources.inspection_status = "available"
            history_sources.inspection_source = "koreax_ssr"
            history_sources.inspection_date = (ssr_insp.get("master") or {}).get("registrationDate")

        ssr_rec = initial_data.get("insuranceRecord")
        if isinstance(ssr_rec, dict) and ssr_rec.get("openData") is not None:
            accident_history = parse_accident_record(ssr_rec, exchange_rate=exchange_rate)
            history_sources.record_status = "available"
            history_sources.record_source = "koreax_ssr"
            history_sources.record_date = ssr_rec.get("regDate")
    else:
        history_sources.inspection_status = "skipped_by_request"
        history_sources.record_status = "skipped_by_request"
        history_sources.note = (
            "Inspektions- und Schadenshistorie wegen include_history=False nicht geladen. "
            "Dies bedeutet NICHT Unfallfreiheit."
        )

    return KoreaxCarDetail(
        car_id=str(car_id),
        vehicle_id=str(vehicle_id) if vehicle_id else None,
        vehicle_no=str(vehicle_no) if vehicle_no else None,
        vin=vin_val,
        title=title,
        url=f"{DETAIL_URL_BASE}/{car_id}",
        manufacturer=mfr,
        model=model,
        badge=badge,
        first_registration=format_first_registration(year_month),
        mileage_km=int(spec["mileage"]) if spec.get("mileage") is not None else None,
        fuel_type=translate_fuel(str(spec.get("fuelName") or "")),
        transmission=translate_transmission(str(spec.get("transmissionName") or "")),
        drivetrain=str(drivetrain_raw) if drivetrain_raw else None,
        body_type=str(spec.get("bodyName") or ""),
        color=translate_color(str(spec.get("colorName") or "")),
        seat_count=int(spec["seatCount"]) if spec.get("seatCount") is not None else None,
        power_ps=int(round(float(power_ps_raw))) if power_ps_raw is not None else None,
        power_kw=int(round(float(power_kw_raw))) if power_kw_raw is not None else None,
        torque_nm=int(round(float(torque_raw))) if torque_raw is not None else None,
        displacement_cc=int(round(float(disp_raw))) if disp_raw is not None else None,
        final_price_eur=price_info["final_price_eur"],
        price_status=price_info["price_status"],
        price_breakdown=price_breakdown,
        exchange_rate_used=exchange_rate,
        view_count=manage.get("viewCount"),
        first_advertised=manage.get("firstAdvertisedDateTime"),
        last_modified=manage.get("modifyDateTime"),
        options=option_items,
        option_codes=option_codes,
        photos=photos,
        history_sources=history_sources,
        accident_history=accident_history,
        inspection_report=inspection_report,
    )


def _krw_to_eur(krw: Any, exchange_rate: float) -> Optional[int]:
    if krw is None or not exchange_rate or exchange_rate <= 0:
        return None
    try:
        return round(float(krw) / exchange_rate)
    except (TypeError, ValueError):
        return None


def parse_accident_record(rec: dict[str, Any], exchange_rate: float) -> KoreaxAccidentHistory:
    """Parse Encar /v1/readside/record/vehicle/... JSON into KoreaxAccidentHistory (amounts in EUR)."""
    uninsured: list[str] = []
    for k in ("notJoinDate1", "notJoinDate2", "notJoinDate3", "notJoinDate4", "notJoinDate5"):
        if rec.get(k):
            uninsured.append(str(rec[k]))

    accidents: list[KoreaxAccidentEntry] = []
    repair_sum_all_krw = 0
    benefit_sum_all_krw = 0
    for acc in sorted(rec.get("accidents") or [], key=lambda x: str(x.get("date") or ""), reverse=True):
        acc_type = ACCIDENT_TYPE_MAP.get(str(acc.get("type") or ""), f"Typ {acc.get('type')}")
        parts_krw = int(acc.get("partCost") or 0)
        labor_krw = int(acc.get("laborCost") or 0)
        painting_krw = int(acc.get("paintingCost") or 0)
        repair_sum_krw = parts_krw + labor_krw + painting_krw
        benefit_krw = int(acc.get("insuranceBenefit") or 0)

        repair_sum_all_krw += repair_sum_krw
        benefit_sum_all_krw += benefit_krw

        accidents.append(
            KoreaxAccidentEntry(
                date=str(acc.get("date") or ""),
                accident_type=acc_type,
                repair_cost_sum_eur=_krw_to_eur(repair_sum_krw, exchange_rate),
                insurance_benefit_eur=_krw_to_eur(benefit_krw, exchange_rate),
                parts_cost_eur=_krw_to_eur(parts_krw, exchange_rate),
                labor_cost_eur=_krw_to_eur(labor_krw, exchange_rate),
                painting_cost_eur=_krw_to_eur(painting_krw, exchange_rate),
            )
        )

    flood_cnt = int(rec.get("floodTotalLossCnt") or 0) + int(rec.get("floodPartLossCnt") or 0)
    comm_flag = bool((rec.get("government") or 0) or (rec.get("business") or 0) or (rec.get("loan") or 0))

    return KoreaxAccidentHistory(
        my_accident_count=int(rec.get("myAccidentCnt") or 0),
        other_accident_count=int(rec.get("otherAccidentCnt") or 0),
        my_accident_cost_eur=_krw_to_eur(rec.get("myAccidentCost"), exchange_rate),
        other_accident_cost_eur=_krw_to_eur(rec.get("otherAccidentCost"), exchange_rate),
        repair_cost_sum_total_eur=_krw_to_eur(repair_sum_all_krw, exchange_rate),
        insurance_benefit_sum_eur=_krw_to_eur(benefit_sum_all_krw, exchange_rate),
        owner_change_count=rec.get("ownerChangeCnt"),
        owner_change_dates=[str(d) for d in (rec.get("ownerChanges") or [])],
        total_loss_count=int(rec.get("totalLossCnt") or 0),
        flood_loss_count=flood_cnt,
        theft_count=int(rec.get("robberCnt") or 0),
        commercial_or_rental_flag=comm_flag,
        uninsured_periods=uninsured,
        accidents=accidents,
    )


def parse_inspection_report(insp: dict[str, Any]) -> KoreaxInspectionSummary:
    """Parse Encar /v1/readside/inspection/vehicle/... JSON into KoreaxInspectionSummary."""
    master = insp.get("master") or {}
    detail = master.get("detail") or {}

    usage_map = {"렌트": "Mietwagen", "영업용": "Gewerblich", "관용": "Behördenfahrzeug"}
    usage_history: list[str] = []
    for u in detail.get("usageChangeTypes") or []:
        title = str(u.get("title") or "")
        if title:
            usage_history.append(usage_map.get(title, title))

    parts: list[KoreaxBodyRepairPart] = []
    for outer in insp.get("outers") or []:
        t_obj = outer.get("type") or {}
        kr_part = str(t_obj.get("title") or "")
        de_part = INSPECTION_PARTS_KR_TO_DE.get(kr_part, kr_part)
        statuses = []
        for st in outer.get("statusTypes") or []:
            code = str(st.get("code") or "")
            st_title = str(st.get("title") or "")
            statuses.append(INSPECTION_STATUS_KR_TO_DE.get(code) or INSPECTION_STATUS_KR_TO_DE.get(st_title) or st_title or code)
        attrs = outer.get("attributes") or []
        parts.append(
            KoreaxBodyRepairPart(
                part_name=de_part,
                part_code=t_obj.get("code"),
                statuses=statuses,
                rank=attrs[0] if attrs else None,
            )
        )

    defects: list[str] = []

    def _walk_inners(nodes: list[dict[str, Any]], prefix: str = "") -> None:
        for node in nodes or []:
            label = str((node.get("type") or {}).get("title") or "")
            full_label = f"{prefix} / {label}".strip(" /") if prefix else label
            st = node.get("statusType") or {}
            st_code = str(st.get("code") or "")
            st_title = str(st.get("title") or "")
            # code '1' ('양호') or '4' ('해당없음') means OK / not applicable
            if st_code and st_code not in ("1", "4") and st_title not in ("양호", "없음", "해당없음"):
                desc = node.get("description")
                msg = f"{full_label}: {st_title}" + (f" ({desc})" if desc else "")
                defects.append(msg)
            _walk_inners(node.get("children") or [], full_label)

    _walk_inners(insp.get("inners") or [])

    return KoreaxInspectionSummary(
        vin=detail.get("vin"),
        motor_type=detail.get("motorType"),
        structural_frame_damage=master.get("accdient"),
        simple_repair=master.get("simpleRepair"),
        outer_body_repairs_count=len(parts),
        tuning=detail.get("tuning"),
        usage_history=usage_history,
        repaired_or_damaged_parts=parts,
        technical_defects=defects,
    )
