"""HTTP client for koreax.de with dynamic Next-Action discovery, live exchange rate, and image caching."""

import asyncio
import hashlib
import io
import json
import logging
import os
import re
import time
from pathlib import Path
from typing import Any, Optional

import httpx
from PIL import Image

from urllib.parse import quote

from .constants import MODEL_GROUP_ALIASES, SORT_OPTIONS, resolve_drivetrain, resolve_option_codes
from .models import KoreaxCachedImage, KoreaxCarDetail, KoreaxCarSummary
from .parser import (
    parse_accident_record,
    parse_detail_html,
    parse_facets_response,
    parse_inspection_report,
    parse_search_response,
)
from .pricing import DEFAULT_PRICING_CONFIG, PricingConfig, api_price_to_final_eur, extract_pricing_config_from_js
from .query_builder import build_encar_query


class KoreaxApiError(Exception):
    def __init__(self, error_type: str, message: str, status_code: Optional[int] = None):
        super().__init__(message)
        self.error_type = error_type
        self.message = message
        self.status_code = status_code

logger = logging.getLogger("koreax-mcp.client")

DEFAULT_CACHE_DIR = os.environ.get("KOREAX_CACHE_DIR", os.path.expanduser("~/.cache/koreax-mcp"))
SITE_BASE = "https://koreax.de"
CATALOG_URL = f"{SITE_BASE}/catalog"

# Fallback defaults (overridden dynamically from live JS chunks on startup)
FALLBACK_R4_ACTION = "de1b13640e918cf04b4bc9f2aa663779d915a900"
FALLBACK_ZJ_ACTION = "d8026f764b93f1f723b6b56e8a398366df7b720f"


class KoreaxClient:
    """Async client for koreax.de using dynamic Next.js Server Actions + SSR detail pages."""

    def __init__(
        self,
        cache_dir: Optional[str] = None,
        min_request_interval: float = 0.7,
        timeout: float = 25.0,
    ):
        self.cache_dir = Path(cache_dir or DEFAULT_CACHE_DIR)
        self.images_dir = self.cache_dir / "images"
        self.images_dir.mkdir(parents=True, exist_ok=True)
        self.min_request_interval = min_request_interval
        self.timeout = httpx.Timeout(connect=10.0, read=timeout, write=10.0, pool=10.0)
        self._last_request_ts = 0.0
        self._rate_lock = asyncio.Lock()
        self._r4_action: Optional[str] = None
        self._zj_action: Optional[str] = None
        self._exchange_rate: Optional[float] = None
        self._pricing_config: PricingConfig = DEFAULT_PRICING_CONFIG
        self._rate_fetched_at: float = 0.0
        self._facets_cache: dict[str, tuple[float, dict[str, Any]]] = {}
        self._headers = {
            "User-Agent": (
                "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
            ),
            "Accept-Language": "de-DE,de;q=0.9,en;q=0.8",
        }

    async def _throttle(self) -> None:
        async with self._rate_lock:
            now = time.monotonic()
            elapsed = now - self._last_request_ts
            if elapsed < self.min_request_interval:
                await asyncio.sleep(self.min_request_interval - elapsed)
            self._last_request_ts = time.monotonic()

    async def _get(self, url: str, headers: Optional[dict[str, str]] = None) -> httpx.Response:
        await self._throttle()
        hdrs = {**self._headers, **(headers or {})}
        async with httpx.AsyncClient(headers=hdrs, timeout=self.timeout, follow_redirects=True) as client:
            resp = await client.get(url)
            resp.raise_for_status()
            return resp

    async def _post_action(self, action_id: str, payload: Any) -> httpx.Response:
        await self._throttle()
        hdrs = {
            **self._headers,
            "Accept": "text/x-component",
            "Content-Type": "text/plain;charset=UTF-8",
            "Next-Action": action_id,
            "Origin": SITE_BASE,
            "Referer": CATALOG_URL,
        }
        async with httpx.AsyncClient(headers=hdrs, timeout=self.timeout, follow_redirects=True) as client:
            resp = await client.post(CATALOG_URL, content=json.dumps(payload).encode("utf-8"))
            return resp

    async def refresh_metadata(self, force: bool = False) -> tuple[str, str, float]:
        """Discover live Next-Action hashes (R4, Zj) and exchangeRate from /catalog SSR & chunks."""
        now = time.monotonic()
        if (
            not force
            and self._r4_action
            and self._zj_action
            and self._exchange_rate
            and (now - self._rate_fetched_at) < 1800
        ):
            return self._r4_action, self._zj_action, self._exchange_rate

        resp = await self._get(CATALOG_URL)
        html = resp.content.decode("utf-8", errors="replace")

        # Extract exchangeRate embedded in /catalog SSR
        unesc = html.replace('\\"', '"')
        m_rate = re.search(r'"exchangeRate":([\d.]+)', unesc)
        if m_rate:
            self._exchange_rate = float(m_rate.group(1))
        elif not self._exchange_rate:
            self._exchange_rate = 1435.97

        # Extract chunk URLs and locate action hashes (R4/Zj) + live pricing constants
        chunks = list(dict.fromkeys(re.findall(r"(/_next/static/chunks/[^\"']+\.js)", html)))
        found_r4 = None
        found_zj = None
        found_pricing: Optional[PricingConfig] = None

        # Prioritize likely chunks first (9805, 558, catalog), then fall back to remaining chunks
        prioritized = [c for c in chunks if ("9805" in c or "558" in c or "catalog" in c)]
        rest = [c for c in chunks if c not in prioritized]
        for c in prioritized + rest:
            if any(skip in c for skip in ("framework", "polyfills", "main-app", "webpack")):
                continue
            if found_r4 and found_zj and found_pricing:
                break
            js = (await self._get(f"{SITE_BASE}{c}")).content.decode("utf-8", errors="replace")
            if not (found_r4 and found_zj) and "R4:function" in js and "Zj:function" in js:
                m_exports = re.search(
                    r"R4:function\(\)\{return ([a-zA-Z0-9_$]+)\}.*?Zj:function\(\)\{return ([a-zA-Z0-9_$]+)\}",
                    js,
                )
                if m_exports:
                    r4_var, zj_var = m_exports.group(1), m_exports.group(2)
                    m_r4 = re.search(rf'\b{re.escape(r4_var)}=\(0,[a-zA-Z0-9_$]+\.\$\)\("([a-f0-9]{{40}})"\)', js)
                    m_zj = re.search(rf'\b{re.escape(zj_var)}=\(0,[a-zA-Z0-9_$]+\.\$\)\("([a-f0-9]{{40}})"\)', js)
                    if m_r4:
                        found_r4 = m_r4.group(1)
                    if m_zj:
                        found_zj = m_zj.group(1)
            if not found_pricing:
                parsed_cfg = extract_pricing_config_from_js(js)
                if parsed_cfg:
                    found_pricing = parsed_cfg

        self._r4_action = found_r4 or FALLBACK_R4_ACTION
        self._zj_action = found_zj or FALLBACK_ZJ_ACTION
        if found_pricing:
            self._pricing_config = found_pricing
        self._rate_fetched_at = time.monotonic()
        return self._r4_action, self._zj_action, self._exchange_rate

    async def _call_r4(self, payload: dict[str, Any]) -> tuple[str, float]:
        r4_id, _, rate = await self.refresh_metadata()
        resp = await self._post_action(r4_id, [payload])
        if resp.status_code in (404, 400, 500):
            r4_id, _, rate = await self.refresh_metadata(force=True)
            resp = await self._post_action(r4_id, [payload])
        resp.raise_for_status()
        return resp.content.decode("utf-8", errors="replace"), rate

    async def _call_zj(self, query: str, facet: str = "manufacturer") -> str:
        _, zj_id, _ = await self.refresh_metadata()
        resp = await self._post_action(zj_id, [query, facet])
        if resp.status_code in (404, 400, 500):
            _, zj_id, _ = await self.refresh_metadata(force=True)
            resp = await self._post_action(zj_id, [query, facet])
        resp.raise_for_status()
        return resp.content.decode("utf-8", errors="replace")

    async def get_facets(
        self,
        manufacturers: Optional[list[str]] = None,
        model_group: Optional[str] = None,
        generations: Optional[list[str]] = None,
        configurations: Optional[list[str]] = None,
    ) -> dict[str, Any]:
        """Fetch live facet tree (manufacturers, models, generations, trims, fuels, colors, options)."""
        _, _, rate = await self.refresh_metadata()
        effective_model = model_group
        if manufacturers and len(manufacturers) == 1 and model_group:
            root_facets = (await self.get_facets(manufacturers=manufacturers)).get("facets", {})
            mg_list = root_facets.get("ModelGroup", [])
            effective_model = self._match_facet_value(mg_list, model_group, strict=True, context_label="Modellreihe")

        query = build_encar_query(
            manufacturers=manufacturers,
            model_group=effective_model,
            generations=generations,
            configurations=configurations,
            exchange_rate=rate,
            pricing_config=self._pricing_config,
        )
        now = time.monotonic()
        cached = self._facets_cache.get(query)
        if cached and (now - cached[0]) < 300:
            return cached[1]
        raw = await self._call_zj(query, "manufacturer")
        parsed = parse_facets_response(raw)
        self._facets_cache[query] = (now, parsed)
        return parsed

    @staticmethod
    def _match_facet_value(
        facet_entries: list[dict[str, Any]],
        user_val: str,
        strict: bool = False,
        context_label: str = "Wert",
    ) -> str:
        """Resolve an English/German label, alias (e.g. '1er'), OR Korean value from live facets."""
        u = user_val.strip()
        ul = u.lower()
        # 1. Exact value or label match
        for f in facet_entries:
            if f["value"] == u or f["value"].lower() == ul:
                return f["value"]
        for f in facet_entries:
            if f["label"].lower() == ul:
                return f["value"]
        # 2. Known German aliases (e.g. '1er' -> '1-Series', '1시리즈')
        alias_cands = [a.lower() for a in MODEL_GROUP_ALIASES.get(ul, [])]
        if alias_cands:
            for f in facet_entries:
                if f["value"].lower() in alias_cands or f["label"].lower() in alias_cands:
                    return f["value"]
        # 3. Substring match
        for f in facet_entries:
            if ul in f["label"].lower() or ul in f["value"].lower():
                return f["value"]
        if strict and facet_entries:
            avail = [f"{f['label']} ({f['value']})" for f in facet_entries[:15]]
            raise ValueError(
                f"Unbekannte(r) {context_label} '{user_val}'. Verfügbar u. a.: {', '.join(avail)}"
            )
        return u

    async def search(
        self,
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
    ) -> dict[str, Any]:
        """Run full KoreaX catalog search and filter strictly by German road-ready estimated EUR price."""
        if sort_by not in SORT_OPTIONS:
            raise ValueError(f"Ungültiges sort_by '{sort_by}'. Erlaubt: {', '.join(SORT_OPTIONS.keys())}")
        if page < 1:
            raise ValueError(f"Ungültige Seitenzahl page={page} (muss >= 1 sein).")
        if page_size < 1 or page_size > 40:
            raise ValueError(f"Ungültige page_size={page_size} (erlaubt: 1..40).")
        if max_deep_candidates < 1 or max_deep_candidates > 40:
            raise ValueError(f"Ungültiges max_deep_candidates={max_deep_candidates} (erlaubt: 1..40).")
        if options:
            resolve_option_codes(options, strict=True)

        _, _, rate = await self.refresh_metadata()

        # Check minimum possible final EUR price at MIN_API_PRICE before querying R4
        min_possible = api_price_to_final_eur(
            self._pricing_config.min_api_price, rate, self._pricing_config
        ).get("final_price_eur")
        if max_price_eur is not None and min_possible is not None and max_price_eur < min_possible:
            return {
                "total_hits": 0,
                "portal_raw_hits": 0,
                "page": page,
                "page_size": page_size,
                "raw_count": 0,
                "returned_count": 0,
                "price_currency": "EUR (geschätzter Endpreis zugelassen in Deutschland; unverbindlich)",
                "filter_notes": [
                    f"KoreaX listet keine Fahrzeuge unter ca. {min_possible} EUR geschätztem Endpreis "
                    f"(Mindest-Basispreis {self._pricing_config.min_api_price} * 10k KRW)."
                ],
                "results": [],
            }

        # Resolve English/German model, generation, configuration, detail_config labels via live facets
        effective_model = model_group
        effective_includes = model_includes
        effective_gens = generations
        effective_confs = configurations
        effective_details = detail_configs

        if manufacturers and len(manufacturers) == 1 and (
            model_group or model_includes or excluded_models or generations or configurations or detail_configs
        ):
            facets = (await self.get_facets(manufacturers=manufacturers)).get("facets", {})
            mg_list = facets.get("ModelGroup", [])
            if model_group:
                effective_model = self._match_facet_value(mg_list, model_group, strict=True, context_label="Modellreihe")
            if model_includes:
                effective_includes = [
                    self._match_facet_value(mg_list, m, strict=True, context_label="Modellreihe")
                    for m in model_includes
                ]
            if excluded_models and not effective_model and not effective_includes:
                excl_resolved = {self._match_facet_value(mg_list, m).lower() for m in excluded_models}
                effective_includes = [f["value"] for f in mg_list if f["value"].lower() not in excl_resolved]

            if effective_model and (generations or configurations or detail_configs):
                f_m = (await self.get_facets(manufacturers=manufacturers, model_group=effective_model)).get("facets", {})
                gen_list = f_m.get("Model", [])
                if generations:
                    effective_gens = [
                        self._match_facet_value(gen_list, g, strict=True, context_label="Generation")
                        for g in generations
                    ]
                if configurations or detail_configs:
                    f_g = (
                        await self.get_facets(
                            manufacturers=manufacturers,
                            model_group=effective_model,
                            generations=effective_gens,
                        )
                    ).get("facets", {})
                    if configurations:
                        conf_list = f_g.get("BadgeGroup", [])
                        effective_confs = [
                            self._match_facet_value(conf_list, c, strict=True, context_label="Konfiguration")
                            for c in configurations
                        ]
                    if detail_configs:
                        f_c = (
                            await self.get_facets(
                                manufacturers=manufacturers,
                                model_group=effective_model,
                                generations=effective_gens,
                                configurations=effective_confs,
                            )
                        ).get("facets", {})
                        det_list = f_c.get("Badge", [])
                        effective_details = [
                            self._match_facet_value(det_list, d, strict=True, context_label="Detail-Trim")
                            for d in detail_configs
                        ]

        use_deep = deep_filter and (min_ps is not None or max_ps is not None or bool(drivetrains))

        query = build_encar_query(
            manufacturers=manufacturers,
            model_group=effective_model,
            model_includes=effective_includes,
            generations=effective_gens,
            configurations=effective_confs,
            detail_configs=effective_details,
            category=category,
            year_from=year_from,
            year_to=year_to,
            mileage_from=mileage_from,
            mileage_to=mileage_to,
            min_price_eur=min_price_eur,
            max_price_eur=max_price_eur,
            exchange_rate=rate,
            pricing_config=self._pricing_config,
            fuel_type=fuel_type,
            transmissions=transmissions,
            drivetrains=None if use_deep else drivetrains,
            color=color,
            seat_colors=seat_colors,
            options=options,
        )

        sort_field, reverse_order = SORT_OPTIONS[sort_by]
        limit = page_size
        offset = (page - 1) * limit

        payload: dict[str, Any] = {
            "query": query,
            "sort": sort_field,
            "offset": offset,
            "limit": max_deep_candidates if use_deep else limit,
            "excludeReserved": exclude_reserved,
        }
        if frame_clean:
            payload["frameClean"] = True
        if no_damage_cost:
            payload["noDamageCost"] = True
        if no_repairs:
            payload["noRepairs"] = True
        if max_damage_eur is not None:
            payload["maxDamageEur"] = int(max_damage_eur)
        if not use_deep:
            if min_ps is not None:
                payload["minPs"] = int(min_ps)
            if max_ps is not None:
                payload["maxPs"] = int(max_ps)
        if max_owners is not None:
            payload["maxOwners"] = int(max_owners)
        if min_seats is not None:
            payload["minSeats"] = int(min_seats)
        if max_seats is not None:
            payload["maxSeats"] = int(max_seats)
        if model_search and model_search.strip():
            payload["modelSearch"] = model_search.strip()

        def _passes_price(it: KoreaxCarSummary) -> bool:
            if min_price_eur is None and max_price_eur is None:
                return True
            if it.final_price_eur is None:
                return False
            if min_price_eur is not None and it.final_price_eur < min_price_eur:
                return False
            if max_price_eur is not None and it.final_price_eur > max_price_eur:
                return False
            return True

        # Global ascending sort via tail-offset on descending sort fields (Year / ModifiedDate)
        if reverse_order:
            probe_payload = {**payload, "offset": 0, "limit": 1}
            probe_raw, rate = await self._call_r4(probe_payload)
            total, _ = parse_search_response(probe_raw, exchange_rate=rate, pricing_config=self._pricing_config)
            req_limit = payload["limit"]
            tail_offset = max(0, total - page * req_limit)
            tail_limit = max(0, min(req_limit, total - (page - 1) * req_limit))
            if tail_limit <= 0:
                items = []
                raw_count = 0
            else:
                tail_payload = {**payload, "offset": tail_offset, "limit": tail_limit}
                raw, rate = await self._call_r4(tail_payload)
                _, parsed_items = parse_search_response(raw, exchange_rate=rate, pricing_config=self._pricing_config)
                raw_count = len(parsed_items)
                items = [it for it in reversed(parsed_items) if _passes_price(it)]
        else:
            raw, rate = await self._call_r4(payload)
            total, parsed_items = parse_search_response(raw, exchange_rate=rate, pricing_config=self._pricing_config)
            raw_count = len(parsed_items)
            items = [it for it in parsed_items if _passes_price(it)]

            # Refill up to 2 extra raw pages if strict EUR price post-filter left page underfilled
            if (
                not use_deep
                and (min_price_eur is not None or max_price_eur is not None)
                and len(items) < limit
                and (offset + raw_count) < total
            ):
                extra_off = offset + raw_count
                for _ in range(2):
                    if len(items) >= limit or extra_off >= total:
                        break
                    ref_raw, rate = await self._call_r4({**payload, "offset": extra_off, "limit": limit})
                    _, ref_items = parse_search_response(ref_raw, exchange_rate=rate, pricing_config=self._pricing_config)
                    if not ref_items:
                        break
                    extra_off += len(ref_items)
                    raw_count += len(ref_items)
                    for it in ref_items:
                        if _passes_price(it):
                            items.append(it)
                            if len(items) >= limit:
                                break

        filter_notes: list[str] = []
        deep_filter_info: Optional[dict[str, Any]] = None

        if use_deep:
            candidates = items[:max_deep_candidates]
            wanted_drives = {resolve_drivetrain(d).upper() for d in (drivetrains or []) if d and d.strip()}
            matched_deep: list[KoreaxCarSummary] = []
            for cand in candidates:
                try:
                    det = await self.get_detail(cand.car_id, include_history=False)
                except Exception:
                    continue
                if min_ps is not None and (det.power_ps is None or det.power_ps < min_ps):
                    continue
                if max_ps is not None and (det.power_ps is None or det.power_ps > max_ps):
                    continue
                if wanted_drives and (not det.drivetrain or det.drivetrain.upper() not in wanted_drives):
                    continue
                matched_deep.append(cand)
            deep_filter_info = {
                "enabled": True,
                "checked_candidates": len(candidates),
                "total_portal_candidates": total,
                "matched_count": len(matched_deep),
                "truncated": total > len(candidates),
            }
            items = matched_deep[:limit]
            if deep_filter_info["truncated"]:
                filter_notes.append(
                    f"deep_filter hat {len(candidates)} von {total} Portal-Kandidaten über Detailseiten (vehicleSpecs) "
                    f"nachgeprüft; weitere Treffer außerhalb dieses Fensters möglich."
                )

        if frame_clean and not (no_damage_cost and no_repairs):
            filter_notes.append(
                "frame_clean prüft nur tragende Rahmenteile/Struktur, NICHT Unfallfreiheit "
                "(Außenteil-Reparaturen oder Versicherungsschäden können trotzdem vorliegen)."
            )
        if not use_deep and (min_ps is not None or max_ps is not None or drivetrains):
            filter_notes.append(
                "PS- und Antriebsfilter wirken auf den Suchindex (R4); Fahrzeuge ohne dort indizierten "
                "PS-/Antriebswert werden ausgeblendet. Für Nachprüfung über Detaildaten deep_filter=True setzen."
            )
        if min_price_eur is not None or max_price_eur is not None:
            filter_notes.append(
                f"portal_raw_hits ({total}) ist der Rohzähler des Suchindex (KRW-Näherung); "
                "results enthält ausschließlich exakt geprüfte EUR-Endpreistreffer."
            )

        return {
            "total_hits": total,
            "portal_raw_hits": total,
            "page": page,
            "page_size": limit,
            "raw_count": raw_count,
            "returned_count": len(items),
            "price_currency": "EUR (geschätzter Endpreis zugelassen in Deutschland; unverbindlich)",
            "deep_filter_info": deep_filter_info,
            "filter_notes": filter_notes,
            "results": items,
        }

    async def _get_encar_json(self, url: str) -> Optional[dict[str, Any]]:
        try:
            resp = await self._get(
                url,
                headers={
                    "Accept": "application/json",
                    "Origin": SITE_BASE,
                    "Referer": f"{SITE_BASE}/",
                },
            )
            return resp.json()
        except Exception as exc:
            logger.debug("Encar readside Abruf fehlgeschlagen (%s): %s", url, exc)
            return None

    async def get_detail(self, car_id: str, include_history: bool = True) -> KoreaxCarDetail:
        cid = str(car_id).strip()
        if not cid.isdigit():
            raise KoreaxApiError("invalid_car_id", f"Ungültige car_id '{car_id}' (erwartet numerische Fahrzeug-ID).")

        await self.refresh_metadata()
        try:
            resp = await self._get(f"{CATALOG_URL}/{cid}")
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 404:
                raise KoreaxApiError("not_found", f"Fahrzeug {cid} nicht gefunden (HTTP 404).", 404) from exc
            raise KoreaxApiError(
                "upstream_error",
                f"KoreaX Upstream-Fehler beim Laden von {cid}: HTTP {exc.response.status_code}",
                exc.response.status_code,
            ) from exc
        except httpx.RequestError as exc:
            raise KoreaxApiError("upstream_error", f"Netzwerkfehler zu koreax.de: {exc}") from exc

        html = resp.content.decode("utf-8", errors="replace")
        detail = parse_detail_html(
            html,
            car_id=cid,
            pricing_config=self._pricing_config,
            include_history=include_history,
        )
        if not detail:
            raise KoreaxApiError("not_found", f"Fahrzeug {cid} nicht gefunden oder ungültige Detailseite.", 404)
        if not include_history:
            return detail

        vid = detail.vehicle_id or detail.car_id
        rate = detail.exchange_rate_used or self._exchange_rate or 1435.97

        # Fallback to Encar readside API only if not already embedded in koreax.de SSR
        if detail.inspection_report is None:
            insp_json = await self._get_encar_json(f"https://api.encar.com/v1/readside/inspection/vehicle/{vid}")
            if insp_json:
                detail.inspection_report = parse_inspection_report(insp_json)
                if detail.inspection_report.vin and not detail.vin:
                    detail.vin = detail.inspection_report.vin
                detail.history_sources.inspection_status = "available"
                detail.history_sources.inspection_source = "encar_readside_api"
                detail.history_sources.inspection_date = (insp_json.get("master") or {}).get("registrationDate")
            else:
                detail.history_sources.inspection_status = "unavailable"

        if detail.accident_history is None and detail.vehicle_no:
            rec_url = f"https://api.encar.com/v1/readside/record/vehicle/{vid}/open?vehicleNo={quote(detail.vehicle_no)}"
            rec_json = await self._get_encar_json(rec_url)
            if rec_json:
                detail.accident_history = parse_accident_record(rec_json, exchange_rate=rate)
                detail.history_sources.record_status = "available"
                detail.history_sources.record_source = "encar_readside_api"
                detail.history_sources.record_date = rec_json.get("regDate")
            else:
                detail.history_sources.record_status = "unavailable"

        return detail

    async def cache_image(
        self,
        car_id: str,
        image_url: str,
        category: str = "",
        max_dim: int = 1280,
        quality: int = 85,
        base_url: Optional[str] = None,
    ) -> KoreaxCachedImage:
        digest = hashlib.sha256(image_url.encode("utf-8")).hexdigest()[:12]
        out_dir = self.images_dir / str(car_id)
        out_dir.mkdir(parents=True, exist_ok=True)
        fname = f"img_{digest}.jpg"
        out_path = out_dir / fname

        if out_path.is_file() and out_path.stat().st_size > 100:
            with Image.open(out_path) as existing:
                w, h = existing.size
        else:
            resp = await self._get(image_url, headers={"Referer": f"{CATALOG_URL}/{car_id}"})
            img = Image.open(io.BytesIO(resp.content))
            if img.mode != "RGB":
                img = img.convert("RGB")
            w, h = img.size
            if max(w, h) > max_dim:
                scale = max_dim / float(max(w, h))
                img = img.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.Resampling.LANCZOS)
                w, h = img.size
            img.save(str(out_path), format="JPEG", quality=quality, optimize=True)

        http_url = f"{base_url.rstrip('/')}/images/{car_id}/{fname}" if base_url else None
        return KoreaxCachedImage(
            image_id=digest,
            filename=fname,
            category=category,
            width=w,
            height=h,
            size_bytes=out_path.stat().st_size,
            local_path=str(out_path),
            http_url=http_url,
            source_url=image_url,
        )
