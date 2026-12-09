# 🚗 KoreaX MCP Server (`koreax-mcp`)

Ein nativer **Model Context Protocol (MCP) Server** für **[koreax.de](https://koreax.de/catalog)** (Fahrzeugimporte aus Südkorea) – mit **vollständiger Filterabdeckung**, Live-Facetten-Discovery, exaktem **deutschem Endpreis-Kalkulator (EUR)**, Galerie-Fotos für AI Visual Tools und SQLite-Cron-Monitoring.

---

## ✨ Highlights

* **Immer echte deutsche Privatpersonen-Endpreise (`EUR`):** Sämtliche Preisfilter (`min_price_eur` / `max_price_eur`) und Ausgaben (`final_price_eur`) nutzen die exakte KoreaX-Kalkulation für den zulassungsfertigen Endpreis in Deutschland (inkl. Export, Seefracht, 10 % Zoll, 19 % MwSt, Vermittlungsgebühr & 2.300 € Hafen-bis-Zulassung/TÜV).
* **Vollständige Filter- & Facetten-Abdeckung (`koreax_search` + `koreax_list_filter_options`):**
  * **65+ Marken** (Multi-Select, DE/EN → KR automatisch aufgelöst), **Modellreihen** (inkl. Ausschlussliste `excluded_models`), **Generationen**, **Konfigurationen** und **Detail-Trims**.
  * **Technische Filter:** Baujahr, Laufleistung (km), Kraftstoff, Getriebe, Antrieb (`AWD`/`FWD`/`RWD`), Karosserie (`kompakt`, `limousine`, `oberklasse`, `sportwagen`, `suv`), Außen- & Sitzfarbe, PS-Spanne, Sitzplätze, max. Vorbesitzer sowie **59+ Ausstattungsmerkmale** (z. B. `Sitzheizung`, `Schiebedach`, `LED-Scheinwerfer`).
  * **KoreaX-Qualitätsfilter:** `frame_clean` (rahmen-/unfallfrei), `no_damage_cost` (0 € Versicherungsschäden), `no_repairs` (keine Blechreparaturen), `max_damage_eur` und `exclude_reserved`.
* **Zukunftssicher bei Frontend-Deploys:** Ermittelt die aktuellen Next.js `Next-Action`-Hashes und den Live-Wechselkurs automatisch aus den `/catalog`-JS-Chunks.
* **Bilder für Hermes' Visual Tool (`koreax_get_car_images`):** Cached Encar-Fahrzeugfotos (`OUTER`, `INNER`, `OPTION`) lokal und liefert sie als MCP **`ImageContent`** + HTTP-URL (`/images/<car_id>/<file>.jpg`).
* **SQLite Cronjob-Tracker (`koreax_check_new_listings`):** Erkennt neue Inserate und Endpreis-Drops in EUR.

---

## 🛠 Verfügbare MCP-Tools

| Tool | Beschreibung |
| :--- | :--- |
| `koreax_search` | Vollständige Fahrzeugsuche mit allen Filtern, Endpreis in EUR, Sortierung und Paginierung. |
| `koreax_list_filter_options` | Live-Facetten-Browser (Marken, Modelle, Generationen, Trims, Kraftstoffe, Farben, Ausstattungscodes inkl. Trefferzahlen). |
| `koreax_get_car_details` | Vollständige SSR-Fahrzeugdaten (PS/kW, Hubraum, deutsche Ausstattungsliste, Endpreis EUR, Foto-URLs). |
| `koreax_get_car_images` | Cached Fotos lokal und liefert HTTP-URLs + native MCP `ImageContent`-Blöcke. |
| `koreax_check_new_listings` | Cron-Diffing (`new` & `price_changed` in EUR) ohne Duplikate. |
| `koreax_reset_cron_job` | Setzt den Cache einer `job_id` zurück. |

---

## 🚀 Installation & Inbetriebnahme (Docker + MCPHub)

### 1. Repository klonen

```bash
git clone https://github.com/neuleo/koreax-mcp.git /home/docker/koreax-mcp
cd /home/docker/koreax-mcp
```

### 2. Umgebungsvariablen (`docker-compose.yml`)

| Variable | Standard | Bedeutung |
| :--- | :--- | :--- |
| `KOREAX_CACHE_DIR` | `/data/cache` | Speicherort für `cron_cache.db` und gecachte JPEGs. |
| `KOREAX_PUBLIC_BASE_URL` | `http://localhost:8088` | Erreichbare Host-/Container-URL (z. B. `http://<host-ip>:8088`), damit Hermes' Visual Tool `/images/...` abrufen kann. |
| `KOREAX_ALLOWED_HOSTS` | *(leer = deaktiviert)* | Optional erlaubte `Host`-Header für DNS-Rebinding-Schutz. |
| `KOREAX_STATELESS_HTTP` | `false` | Optional `true`, falls MCPHub ohne Session-Bindung nach Container-Restarts laufen soll. |

### 3. Container starten & testen

```bash
cd /home/docker/koreax-mcp
docker compose up -d --build
```

Rauchtest auf Port `8088`:
```bash
curl -sS -i -X POST http://localhost:8088/mcp \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05","capabilities":{},"clientInfo":{"name":"healthcheck","version":"1.0"}}}'
```

### 4. Einbindung in MCPHub

* **Transport:** `streamable-http`
* **URL:** `http://<host-ip>:8088/mcp` (oder `http://koreax-mcp:8088/mcp` im selben Docker-Netzwerk)

```json
{
  "mcpServers": {
    "koreax-mcp": {
      "type": "streamable-http",
      "url": "http://<host-ip>:8088/mcp"
    }
  }
}
```

### 5. Lokal mit `uv`

```bash
cd /home/docker/koreax-mcp
uv sync
uv run python3 -m src.server --transport streamable-http --host 0.0.0.0 --port 8088
```

---

## 🧪 Tests

```bash
cd /home/docker/koreax-mcp
uv sync --extra dev
uv run pytest -v
```
