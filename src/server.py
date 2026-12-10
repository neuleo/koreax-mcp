"""
KoreaX MCP Server (koreax.de).
Provides complete vehicle search across all KoreaX/Encar filters with strict
German road-ready final EUR pricing (all taxes, customs, shipping & fees included),
live hierarchical facet discovery, full SSR detail extraction, cached gallery JPEGs
for AI visual tools, and SQLite cron monitoring.
"""

import argparse
import base64
import json
import logging
import os
import re
import sys
from pathlib import Path
from typing import Optional

from mcp.server.mcpserver import MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ImageContent, TextContent
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse

from .client import DEFAULT_CACHE_DIR, KoreaxApiError, KoreaxClient
from .constants import (
    BODY_CATEGORIES,
    COLORS_KR_TO_DE,
    DRIVETRAINS,
    FUELS_KR_TO_DE,
    MANUFACTURERS_KR_TO_EN,
    MODEL_GROUP_ALIASES,
    OPTIONS_CATALOG,
    SEAT_COLORS_KR_TO_DE,
    SORT_OPTIONS,
    TRANSMISSIONS_KR_TO_DE,
    VALID_IMAGE_CATEGORIES,
)
from .cron_cache import KoreaxCronCache
from .models import KoreaxCachedImage

logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] [%(levelname)s] [%(name)s] %(message)s",
    stream=sys.stderr,
)
logger = logging.getLogger("koreax-mcp")

CACHE_DIR = Path(os.environ.get("KOREAX_CACHE_DIR", DEFAULT_CACHE_DIR))
IMAGES_DIR = CACHE_DIR / "images"
IMAGES_DIR.mkdir(parents=True, exist_ok=True)
PUBLIC_BASE_URL = os.environ.get("KOREAX_PUBLIC_BASE_URL", "").strip()

client = KoreaxClient(cache_dir=str(CACHE_DIR))
cron_cache = KoreaxCronCache(db_path=str(CACHE_DIR / "cron_cache.db"))

app = MCPServer("koreax-mcp")

_SAFE_SEG_RE = re.compile(r"^[A-Za-z0-9_.-]+$")


@app.custom_route("/images/{car_id}/{filename}", methods=["GET"])
async def serve_cached_image(request: Request):
    """Serve cached vehicle gallery JPEGs over HTTP for external vision tools."""
    car_id = request.path_params.get("car_id", "")
    filename = request.path_params.get("filename", "")

    if not (
        _SAFE_SEG_RE.match(car_id)
        and _SAFE_SEG_RE.match(filename)
        and filename.lower().endswith(".jpg")
    ):
        return JSONResponse({"error": "Invalid image path"}, status_code=400)

    target = (IMAGES_DIR / car_id / filename).resolve()
    base = IMAGES_DIR.resolve()
    if not str(target).startswith(str(base) + os.sep) or not target.is_file():
        return JSONResponse({"error": "Image not found"}, status_code=404)

    return FileResponse(str(target), media_type="image/jpeg")


@app.tool()
async def koreax_search(
    manufacturers: Optional[list[str]] = None,
    model_group: Optional[str] = None,
    model_includes: Optional[list[str]] = None,
    excluded_models: Optional[list[str]] = None,
    generations: Optional[list[str]] = None,
    configurations: Optional[list[str]] = None,
    detail_configs: Optional[list[str]] = None,
    model_search: Optional[str] = None,
    category: Optional[str] = None,
    year_from: Optional[int] = None,
    year_to: Optional[int] = None,
    mileage_from: Optional[int] = None,
    mileage_to: Optional[int] = None,
    min_price_eur: Optional[float] = None,
    max_price_eur: Optional[float] = None,
    fuel_type: Optional[str] = None,
    transmissions: Optional[list[str]] = None,
    drivetrains: Optional[list[str]] = None,
    color: Optional[str] = None,
    seat_colors: Optional[list[str]] = None,
    options: Optional[list[str]] = None,
    min_ps: Optional[int] = None,
    max_ps: Optional[int] = None,
    min_seats: Optional[int] = None,
    max_seats: Optional[int] = None,
    max_owners: Optional[int] = None,
    frame_clean: bool = False,
    no_damage_cost: bool = False,
    no_repairs: bool = False,
    max_damage_eur: Optional[float] = None,
    exclude_reserved: bool = True,
    sort_by: str = "newest",
    page: int = 1,
    page_size: int = 20,
    deep_filter: bool = False,
    max_deep_candidates: int = 20,
) -> str:
    """
    Durchsucht koreax.de nach Fahrzeugen mit sämtlichen Filtern.
    Alle Preise (min_price_eur, max_price_eur, final_price_eur) sind geschätzte
    deutsche Privatpersonen-Endpreise in EUR (ca.-Schätzung zum Wechselkurs inkl.
    KoreaX-Importkalkulation & ca. 2.300 EUR Hafen-bis-Zulassung; unverbindlich bis
    Kaufvertrag; zzgl. 99 EUR Pflicht-Check vor Ort, der beim Kauf angerechnet wird).

    Argumente:
    - manufacturers: Marken (z. B. ['BMW'], ['Mercedes-Benz', 'Audi'], ['Tesla'], ['Genesis']).
    - model_group: Modellreihe bei Einzelmarke (z. B. '1er', '5er', 'Model S', 'G80').
    - model_includes / excluded_models: Bestimmte Modelle einschließen oder ausschließen.
    - generations / configurations / detail_configs: Generation, Motor/Linie oder Detail-Trim (aus koreax_list_filter_options).
    - model_search: Freitextsuche über Modellnamen/Trims.
    - category: Karosseriekategorie: 'kompakt', 'limousine', 'oberklasse', 'sportwagen', 'suv'.
    - year_from / year_to: Baujahr von/bis (z. B. 2018 / 2024).
    - mileage_from / mileage_to: Kilometerstand von/bis in km.
    - min_price_eur / max_price_eur: Geschätzter deutscher Endpreis in EUR.
    - fuel_type: 'Benzin', 'Diesel', 'Hybrid', 'Elektro', 'LPG', 'CNG', 'Wasserstoff'.
    - transmissions: ['Automatik'], ['Schaltgetriebe'], ['DCT'], ['CVT'], ['Halbautomatik'].
    - drivetrains: ['AWD'] (Allrad), ['FWD'], ['RWD'] (Suchindex-Filter; einzelne Fahrzeuge ohne Index-Wert fehlen ggf.).
    - color / seat_colors: Außen- und Sitzfarbe (z. B. 'Schwarz', 'Weiß', 'Braun').
    - options: Ausstattung als Code oder Name (z. B. ['Sitzheizung', 'Schiebedach', 'LED-Scheinwerfer']). Ungültige Werte führen zu Fehler.
    - min_ps / max_ps: Leistung in PS (Suchindex-Filter).
    - min_seats / max_seats: Sitzplätze (von/bis).
    - max_owners: Maximale Vorbesitzerzahl.
    - frame_clean: True = NUR tragende Rahmenteile/Struktur ohne Befund im Suchindex (WICHTIG: Rahmen ohne Befund ≠ unfallfrei! Für Schadensfreiheit zusätzlich no_damage_cost=True und no_repairs=True nutzen).
    - no_damage_cost: True = 0 EUR dokumentierte Versicherungsschäden.
    - no_repairs: True = keine Blech-/Rahmenreparaturen im Inspektionsbericht.
    - max_damage_eur: Maximale dokumentierte Schadenssumme in EUR.
    - exclude_reserved: True blendet Platzhalterpreise (111/222/9999) aus.
    - sort_by: 'newest', 'oldest', 'price_asc', 'price_desc', 'year_desc', 'year_asc', 'mileage_asc', 'mileage_desc'.
    - page / page_size: Paginierung (page >= 1, page_size 1..40).
    - deep_filter: True prüft bei PS-/Antriebsfiltern bis zu max_deep_candidates Treffer über Detailseiten (vehicleSpecs) nach, falls der Suchindex PS/Antrieb nicht indiziert hat.
    - max_deep_candidates: Maximale Kandidatenprüfung bei deep_filter=True (1..40, Standard 20).
    """
    try:
        res = await client.search(
            manufacturers=manufacturers,
            model_group=model_group,
            model_includes=model_includes,
            excluded_models=excluded_models,
            generations=generations,
            configurations=configurations,
            detail_configs=detail_configs,
            model_search=model_search,
            category=category,
            year_from=year_from,
            year_to=year_to,
            mileage_from=mileage_from,
            mileage_to=mileage_to,
            min_price_eur=min_price_eur,
            max_price_eur=max_price_eur,
            fuel_type=fuel_type,
            transmissions=transmissions,
            drivetrains=drivetrains,
            color=color,
            seat_colors=seat_colors,
            options=options,
            min_ps=min_ps,
            max_ps=max_ps,
            min_seats=min_seats,
            max_seats=max_seats,
            max_owners=max_owners,
            frame_clean=frame_clean,
            no_damage_cost=no_damage_cost,
            no_repairs=no_repairs,
            max_damage_eur=max_damage_eur,
            exclude_reserved=exclude_reserved,
            sort_by=sort_by,
            page=page,
            page_size=page_size,
            deep_filter=deep_filter,
            max_deep_candidates=max_deep_candidates,
        )
    except ValueError as exc:
        return json.dumps({"error_type": "validation_error", "error": str(exc)}, ensure_ascii=False)
    except Exception as exc:
        return json.dumps({"error_type": "upstream_error", "error": str(exc)}, ensure_ascii=False)

    return json.dumps(
        {
            **res,
            "results": [r.model_dump() for r in res["results"]],
        },
        ensure_ascii=False,
        indent=2,
    )


@app.tool()
async def koreax_list_filter_options(
    manufacturers: Optional[list[str]] = None,
    model_group: Optional[str] = None,
    generations: Optional[list[str]] = None,
    configurations: Optional[list[str]] = None,
) -> str:
    """
    Fragt live die verfügbaren Filter-Facetten inkl. aktueller Fahrzeuganzahl ab:
    - Ohne Argumente: alle 65+ Marken, Kraftstoffe, Getriebe, Antriebe, Farben, Sitzfarben, Karosseriekategorien & Ausstattungscodes.
    - Mit manufacturers=['BMW']: liefert zusätzlich alle verfügbaren Modellreihen (ModelGroup).
    - Mit model_group / generations / configurations: liefert tieferliegende Generationen (Model), Ausstattungslinien (BadgeGroup) und Trims (Badge).
    """
    try:
        facets_data = await client.get_facets(
            manufacturers=manufacturers,
            model_group=model_group,
            generations=generations,
            configurations=configurations,
        )
    except ValueError as exc:
        return json.dumps({"error_type": "validation_error", "error": str(exc)}, ensure_ascii=False)
    except Exception as exc:
        return json.dumps({"error_type": "upstream_error", "error": str(exc)}, ensure_ascii=False)

    return json.dumps(
        {
            "total_matching_cars": facets_data["total_count"],
            "pricing_config": client._pricing_config.model_dump(),
            "facets": facets_data["facets"],
            "supported_body_categories": list(BODY_CATEGORIES.keys()),
            "supported_sort_options": list(SORT_OPTIONS.keys()),
            "model_group_aliases": MODEL_GROUP_ALIASES,
            "options_catalog": OPTIONS_CATALOG,
            "static_aliases": {
                "manufacturers": MANUFACTURERS_KR_TO_EN,
                "fuels": FUELS_KR_TO_DE,
                "transmissions": TRANSMISSIONS_KR_TO_DE,
                "drivetrains": DRIVETRAINS,
                "colors": COLORS_KR_TO_DE,
                "seat_colors": SEAT_COLORS_KR_TO_DE,
            },
        },
        ensure_ascii=False,
        indent=2,
    )


@app.tool()
async def koreax_get_car_details(car_id: str, include_history: bool = True) -> str:
    """
    Ruft Fahrzeugdetails zu einer car_id von koreax.de ab:
    geschätzter deutscher Endpreis inkl. Aufschlüsselung (price_breakdown),
    Leistung (PS/kW), Hubraum, Antrieb, Laufleistung, Erstzulassung, VIN, Farbe,
    Sitzplätze, strukturierte Ausstattungsliste ({code, title, category}) auf Deutsch,
    kategorisierte Foto-URLs sowie (bei include_history=True) die Schadens- und
    Inspektionshistorie samt explizitem Quellen-/Verfügbarkeitsstatus (history_sources).
    Hinweis: Fehlende Berichte bedeuten NICHT Unfallfreiheit.
    """
    try:
        detail = await client.get_detail(car_id=car_id, include_history=include_history)
    except KoreaxApiError as exc:
        return json.dumps(
            {"error_type": exc.error_type, "status_code": exc.status_code, "error": exc.message},
            ensure_ascii=False,
        )
    except Exception as exc:
        return json.dumps({"error_type": "upstream_error", "error": str(exc)}, ensure_ascii=False)
    return json.dumps(detail.model_dump(), ensure_ascii=False, indent=2)


@app.tool()
async def koreax_get_car_images(
    car_id: str,
    categories: Optional[list[str]] = None,
    offset: int = 0,
    max_images: int = 8,
    include_mcp_images: bool = True,
) -> list[TextContent | ImageContent]:
    """
    Lädt Fahrzeugfotos (OUTER, INNER, OPTION, THUMBNAIL) von koreax.de/Encar in den
    lokalen Cache und liefert sie mit Pagination (offset/has_more/next_offset)
    sowohl als HTTP-URL (/images/...) als auch direkt als MCP ImageContent.

    Argumente:
    - car_id: Numerische Fahrzeug-ID (z. B. '43252748').
    - categories: Optional Filter aus ['OUTER', 'INNER', 'OPTION', 'THUMBNAIL'] (Standard: OUTER, INNER, OPTION). Ungültige Werte führen zu Fehler.
    - offset: Start-Index (0-basiert) für Pagination über alle Fotos.
    - max_images: Maximale Anzahl Bilder pro Abruf (1..20, Standard 8).
    - include_mcp_images: True hängt Base64-JPEGs direkt als MCP ImageContent an.
    """
    if offset < 0:
        return [
            TextContent(
                type="text",
                text=json.dumps({"error_type": "validation_error", "error": f"Ungültiges offset={offset} (muss >= 0 sein)."}),
            )
        ]
    if max_images < 1 or max_images > 20:
        return [
            TextContent(
                type="text",
                text=json.dumps({"error_type": "validation_error", "error": f"Ungültiges max_images={max_images} (erlaubt: 1..20)."}),
            )
        ]

    wanted_cats: set[str]
    if categories is not None:
        normalized = [str(c).upper().strip() for c in categories if str(c).strip()]
        invalid = [c for c in normalized if c not in VALID_IMAGE_CATEGORIES]
        if not normalized or invalid:
            return [
                TextContent(
                    type="text",
                    text=json.dumps(
                        {
                            "error_type": "validation_error",
                            "error": f"Ungültige Bildkategorie(n): {invalid or categories}.",
                            "allowed_categories": sorted(VALID_IMAGE_CATEGORIES),
                        },
                        ensure_ascii=False,
                    ),
                )
            ]
        wanted_cats = set(normalized)
    else:
        wanted_cats = {"OUTER", "INNER", "OPTION"}

    try:
        detail = await client.get_detail(car_id=car_id, include_history=False)
    except KoreaxApiError as exc:
        return [
            TextContent(
                type="text",
                text=json.dumps({"error_type": exc.error_type, "status_code": exc.status_code, "error": exc.message}, ensure_ascii=False),
            )
        ]
    except Exception as exc:
        return [
            TextContent(type="text", text=json.dumps({"error_type": "upstream_error", "error": str(exc)}, ensure_ascii=False))
        ]

    selected = [p for p in detail.photos if p.category.upper() in wanted_cats]
    total_available = len(selected)
    sliced = selected[offset : offset + max_images]
    has_more = (offset + len(sliced)) < total_available
    next_offset = (offset + len(sliced)) if has_more else None

    base_url = PUBLIC_BASE_URL or None
    cached: list[KoreaxCachedImage] = []

    for pref in sliced:
        try:
            ci = await client.cache_image(
                car_id=str(car_id),
                image_url=pref.source_url,
                category=pref.category,
                base_url=base_url,
            )
            cached.append(ci)
        except Exception as exc:
            logger.warning("Konnte Bild %s nicht cachen: %s", pref.source_url, exc)

    payload = {
        "car_id": str(car_id),
        "title": detail.title,
        "final_price_eur": detail.final_price_eur,
        "price_is_estimate": True,
        "total_available": total_available,
        "offset": offset,
        "returned_images": len(cached),
        "has_more": has_more,
        "next_offset": next_offset,
        "http_route_template": f"/images/{car_id}/<filename>",
        "images": [c.model_dump() for c in cached],
    }

    blocks: list[TextContent | ImageContent] = [
        TextContent(type="text", text=json.dumps(payload, ensure_ascii=False, indent=2))
    ]
    if include_mcp_images:
        for ci in cached:
            b64 = base64.b64encode(Path(ci.local_path).read_bytes()).decode("ascii")
            blocks.append(ImageContent(type="image", data=b64, mimeType="image/jpeg"))
    return blocks


@app.tool()
async def koreax_check_new_listings(
    job_id: str,
    manufacturers: Optional[list[str]] = None,
    model_group: Optional[str] = None,
    excluded_models: Optional[list[str]] = None,
    category: Optional[str] = None,
    year_from: Optional[int] = None,
    year_to: Optional[int] = None,
    mileage_from: Optional[int] = None,
    mileage_to: Optional[int] = None,
    min_price_eur: Optional[float] = None,
    max_price_eur: Optional[float] = None,
    fuel_type: Optional[str] = None,
    transmissions: Optional[list[str]] = None,
    drivetrains: Optional[list[str]] = None,
    options: Optional[list[str]] = None,
    min_ps: Optional[int] = None,
    max_ps: Optional[int] = None,
    frame_clean: bool = False,
    no_damage_cost: bool = False,
    no_repairs: bool = False,
    max_damage_eur: Optional[float] = None,
    page_size: int = 40,
    max_pages_to_scan: int = 1,
    auto_mark: bool = True,
) -> str:
    """
    Cronjob-Tool für Hermes: Prüft ein Suchprofil auf koreax.de gegen den SQLite-Cache
    und meldet neue Fahrzeuge sowie Endpreis-Änderungen (geschätzter EUR-Endpreis).
    Über max_pages_to_scan (1..10, à bis zu page_size Fahrzeuge) lässt sich das
    überwachte Fenster erweitern; coverage_complete zeigt, ob der gesamte Bestand
    abgedeckt wurde.
    """
    if page_size < 1 or page_size > 40:
        return json.dumps(
            {"error_type": "validation_error", "error": f"Ungültige page_size={page_size} (erlaubt: 1..40)."},
            ensure_ascii=False,
        )
    if max_pages_to_scan < 1 or max_pages_to_scan > 10:
        return json.dumps(
            {"error_type": "validation_error", "error": f"Ungültiges max_pages_to_scan={max_pages_to_scan} (erlaubt: 1..10)."},
            ensure_ascii=False,
        )

    all_results = []
    total_hits = 0
    pages_actually_scanned = 0
    filter_notes: list[str] = []

    try:
        for p in range(1, max_pages_to_scan + 1):
            res = await client.search(
                manufacturers=manufacturers,
                model_group=model_group,
                excluded_models=excluded_models,
                category=category,
                year_from=year_from,
                year_to=year_to,
                mileage_from=mileage_from,
                mileage_to=mileage_to,
                min_price_eur=min_price_eur,
                max_price_eur=max_price_eur,
                fuel_type=fuel_type,
                transmissions=transmissions,
                drivetrains=drivetrains,
                options=options,
                min_ps=min_ps,
                max_ps=max_ps,
                frame_clean=frame_clean,
                no_damage_cost=no_damage_cost,
                no_repairs=no_repairs,
                max_damage_eur=max_damage_eur,
                sort_by="newest",
                page=p,
                page_size=page_size,
            )
            pages_actually_scanned += 1
            if p == 1:
                total_hits = res["total_hits"]
                filter_notes = res.get("filter_notes", [])
            batch = res["results"]
            raw_count = res.get("raw_count", len(batch))
            if raw_count == 0:
                break
            all_results.extend(batch)
            if (p * page_size) >= total_hits or raw_count < page_size:
                break
    except ValueError as exc:
        return json.dumps({"error_type": "validation_error", "error": str(exc)}, ensure_ascii=False)
    except Exception as exc:
        return json.dumps({"error_type": "upstream_error", "error": str(exc)}, ensure_ascii=False)

    # Deduplicate across pages preserving order
    deduped = list({c.car_id: c for c in all_results}.values())
    diff = cron_cache.diff_and_update(job_id=job_id, items=deduped, auto_mark=auto_mark)
    stats = cron_cache.get_job_stats(job_id)

    scanned_count = len(deduped)
    coverage_complete = scanned_count >= total_hits
    has_price_filter = min_price_eur is not None or max_price_eur is not None
    raw_hint = " (Portal-Rohzähler = KRW-Näherung)" if has_price_filter else ""
    coverage_warning = (
        None
        if coverage_complete
        else (
            f"Es wurden nur {scanned_count} von {total_hits}{raw_hint} Fahrzeugen "
            f"(neueste {max_pages_to_scan} Seite(n)) geprüft. Ältere Inserate oder Preisänderungen "
            f"außerhalb dieses Fensters werden nicht erfasst – ggf. Suchfilter verfeinern oder max_pages_to_scan erhöhen."
        )
    )

    return json.dumps(
        {
            "job_id": job_id,
            "total_matching_now": total_hits,
            "portal_raw_hits": total_hits,
            "scanned_latest": scanned_count,
            "pages_scanned": pages_actually_scanned,
            "coverage_complete": coverage_complete,
            "coverage_warning": coverage_warning,
            "filter_notes": filter_notes,
            "new_count": len(diff["new"]),
            "price_changed_count": len(diff["price_changed"]),
            "new": diff["new"],
            "price_changed": diff["price_changed"],
            "cache_stats": stats,
        },
        ensure_ascii=False,
        indent=2,
    )


@app.tool()
def koreax_reset_cron_job(job_id: str) -> str:
    """Setzt den SQLite-Cache eines Cronjobs (job_id) zurück."""
    deleted = cron_cache.reset_job(job_id)
    return json.dumps({"job_id": job_id, "deleted_entries": deleted}, ensure_ascii=False)


def main() -> None:
    parser = argparse.ArgumentParser(description="KoreaX MCP Server")
    parser.add_argument(
        "--transport",
        choices=["stdio", "sse", "streamable-http"],
        default="stdio",
        help="MCP Transportmodus (Standard: stdio)",
    )
    parser.add_argument("--host", default="0.0.0.0", help="Bind-Host für HTTP/SSE")
    parser.add_argument("--port", type=int, default=8088, help="Port für HTTP/SSE")
    args = parser.parse_args()

    global PUBLIC_BASE_URL
    if not PUBLIC_BASE_URL and args.transport in ("sse", "streamable-http"):
        PUBLIC_BASE_URL = f"http://localhost:{args.port}"

    logger.info("Starte koreax-mcp (%s) auf %s:%s", args.transport, args.host, args.port)
    if args.transport == "stdio":
        app.run(transport="stdio")
    else:
        allowed_hosts_env = os.environ.get("KOREAX_ALLOWED_HOSTS", "").strip()
        if allowed_hosts_env:
            ts = TransportSecuritySettings(
                enable_dns_rebinding_protection=True,
                allowed_hosts=[h.strip() for h in allowed_hosts_env.split(",") if h.strip()],
            )
        else:
            ts = TransportSecuritySettings(enable_dns_rebinding_protection=False)
        stateless = os.environ.get("KOREAX_STATELESS_HTTP", "").strip().lower() in ("1", "true", "yes")
        app.run(
            transport=args.transport,
            host=args.host,
            port=args.port,
            stateless_http=stateless,
            transport_security=ts,
        )


if __name__ == "__main__":
    main()
