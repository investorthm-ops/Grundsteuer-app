#!/usr/bin/env python3
"""
Scraper fuer IHK Hessen Grundsteuer B Hebesaetze 2026.
Liest die HTML-Tabelle von der IHK Gießen-Friedberg-Seite
und schreibt die aktualisierten Grundsteuer B-Werte per 
Upsert in die Supabase-Datenbank.

Nutzung:
  python scripts/ihk_hessen_scraper.py
  python scripts/ihk_hessen_scraper.py --dry-run
"""

import argparse
import os
import re
import sys
import unicodedata
from pathlib import Path

import httpx
from bs4 import BeautifulSoup
from import_staging import (
    build_staging_rows,
    fetch_existing_municipalities as fetch_existing_for_staging,
    stage_import_run,
)

IHK_URL = (
    "https://www.ihk.de/giessen-friedberg/geschaeftsbereiche/recht-und-steuern/"
    "steuern/hebesatz-2025-7031788"
)
SUPABASE_URL = ""
SUPABASE_SERVICE_KEY = ""
IHK_DATENSTAND = "2026-01-01"  # Tabelle gilt "ab 01.01.2026"
BATCH_SIZE = 500
FETCH_PAGE_SIZE = 1000


def load_env():
    global SUPABASE_URL, SUPABASE_SERVICE_KEY
    env_path = Path(__file__).resolve().parent.parent / ".env.local"
    if env_path.exists():
        for line in env_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, val = line.partition("=")
            os.environ.setdefault(key.strip(), val.strip())
    SUPABASE_URL = os.environ.get("NEXT_PUBLIC_SUPABASE_URL", "")
    SUPABASE_SERVICE_KEY = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "")


def parse_rate(val: str):
    """Wandle deutschen Zahlenstring in Float (oder None)."""
    val = val.strip().replace("%", "").strip()
    if not val or val in ("-", "."):
        return None
    val_clean = val.replace(".", "")
    if "," in val:
        val_clean = val_clean.replace(",", ".")
    try:
        num = float(val_clean)
        if 0 <= num <= 5000:
            return round(num, 2)
    except (ValueError, TypeError):
        pass
    return None


def fetch_html() -> str:
    """Rufe IHK-Seite ab und gib HTML-Text zurueck."""
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/125.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "de,en-US;q=0.7,en;q=0.3",
    }
    resp = httpx.get(IHK_URL, headers=headers, follow_redirects=True, timeout=30)
    resp.raise_for_status()
    return resp.text


def parse_table(html: str) -> list[dict]:
    """Parse IHK HTML-Tabelle in Liste von {name, hebesatz_b, ...}."""
    soup = BeautifulSoup(html, "html.parser")
    table = soup.find("table")
    if not table:
        print("FEHLER: Keine Tabelle gefunden")
        return []

    rows = table.find_all("tr")
    if not rows:
        print("FEHLER: Keine Zeilen in Tabelle")
        return []

    results = []
    current_kreis = None
    for row in rows[1:]:  # Skip header row
        cells = row.find_all("td")
        if len(cells) < 3:
            continue

        # Section headers (Landkreis-Überschrift) haben <strong> in erster Zelle
        first = cells[0]
        if first.find("strong"):
            current_kreis = first.get_text(strip=True)
            continue

        name = first.get_text(strip=True)
        if not name:
            continue

        # Spalten: Name | Grundsteuer B ab 01.01.2026 | Gewerbesteuer (hier unbenutzt)
        hebesatz_b = parse_rate(cells[1].get_text(strip=True))
        if hebesatz_b is None:
            continue  # Zeile ohne Wert (z. B. Amöneburg) nicht importieren

        results.append({
            "name": name,
            "kreis": current_kreis,
            "hebesatz_b": hebesatz_b,
        })

    return results


def fetch_existing_municipalities() -> dict:
    """Holt alle bestehenden Gemeindenamen aus Supabase."""
    return fetch_existing_for_staging(SUPABASE_URL, SUPABASE_SERVICE_KEY, "Hessen")


# Manuelle Namenszuordnung von IHK-Kurzform zu DB-Langform
NAME_MAP = {
    'Frankfurt': 'Frankfurt am Main',
    'Offenbach': 'Offenbach am Main',
    'Heppenheim': 'Heppenheim (Bergstraße)',
    'Hirschhorn': 'Hirschhorn (Neckar)',
    'Münster': 'Münster (Hessen)',
    'Biebesheim': 'Biebesheim am Rhein',
    'Rüsselsheim': 'Rüsselsheim am Main',
    'Stockstadt': 'Stockstadt am Rhein',
    'Bad Homburg': 'Bad Homburg v. d. Höhe',
    'Königstein': 'Königstein im Taunus',
    'Kronberg': 'Kronberg im Taunus',
    'Oberursel': 'Oberursel (Taunus)',
    'Schmitten': 'Schmitten im Taunus',
    'Steinbach': 'Steinbach (Taunus)',
    'Bd Soden-Salmünster': 'Bad Soden-Salmünster',
    'Steinau a. d. Str.': 'Steinau an der Straße',
    'Bad Soden': 'Bad Soden am Taunus',
    'Flörsheim': 'Flörsheim am Main',
    'Hattersheim': 'Hattersheim am Main',
    'Hochheim': 'Hochheim am Main',
    'Hofheim': 'Hofheim am Taunus',
    'Kelkheim': 'Kelkheim (Taunus)',
    'Liederbach': 'Liederbach am Taunus',
    'Schwalbach': 'Schwalbach am Taunus',
    'Sulzbach': 'Sulzbach (Taunus)',
    'Fränk.-Crumbach': 'Fränkisch-Crumbach',
    'Höchst': 'Höchst i. Odw.',
    'Langen': 'Langen (Hessen)',
    'Mühlheim': 'Mühlheim am Main',
    'Eltville': 'Eltville am Rhein',
    'Rüdesheim': 'Rüdesheim am Rhein',
    'Friedberg': 'Friedberg (Hessen)',
    'Rosbach': 'Rosbach v. d. Höhe',
    'Heuchelheim': 'Heuchelheim a. d. Lahn',
    'Limburg': 'Limburg a. d. Lahn',
    'Selters': 'Selters (Taunus)',
    'Waldbrunn': 'Waldbrunn (Westerwald)',
    'Neustadt': 'Neustadt (Hessen)',
    'Weimar': 'Weimar (Lahn)',
    'Wetter': 'Wetter (Hessen)',
    'Lauterbach': 'Lauterbach (Hessen)',
    'Lautertal': 'Lautertal (Vogelsberg)',
    'Ehrenberg': 'Ehrenberg (Rhön)',
    'Gersfeld': 'Gersfeld (Rhön)',
    'Poppenhausen': 'Poppenhausen (Wasserkuppe)',
    'Tann': 'Tann (Rhön)',
    'Breitenbach': 'Breitenbach a. Herzberg',
    'Heringen': 'Heringen (Werra)',
    'Philippsthal': 'Philippsthal (Werra)',
    'Rotenburg': 'Rotenburg a. d. Fulda',
    'Borken': 'Borken (Hessen)',
    'Battenberg': 'Battenberg (Eder)',
    'Frankenberg': 'Frankenberg (Eder)',
    'Haina': 'Haina (Kloster)',
    'Hatzfeld': 'Hatzfeld (Eder)',
    'Willingen': 'Willingen (Upland)',
}

# Reichelsheim erscheint 2x (Odenwaldkreis + Wetteraukreis)
REICHELSHEIM_MAP = {
    'Odenwaldkreis': 'Reichelsheim (Odenwald)',
    'Wetteraukreis': 'Reichelsheim (Wetterau)',
}


def _norm(s: str) -> str:
    return (s.lower().replace(" ", "").replace("-", "")
            .replace("ß", "ss").replace("ä", "ae")
            .replace("ö", "oe").replace("ü", "ue"))


def build_update_rows(
    scraped: list[dict], existing: dict, force: bool = False
) -> tuple[list[dict], list[str], list[str]]:
    """Baue Upsert-Rows. Gib (rows, matched, unmatched) zurueck.
    
    Respektiert den Datenstand-Guard: Ueberschreibt ohne --force keine Records
    mit gleichem oder neuerem Datenstand.
    """
    rows = []
    matched_names = []
    unmatched_names = []
    skipped_datenstand = 0

    existing_keys = {name: data for name, data in existing.items()}

    for entry in scraped:
        name_raw = entry["name"]
        db_name = None

        if name_raw == "Reichelsheim":
            kreis = entry.get("kreis", "") or ""
            db_name = REICHELSHEIM_MAP.get(kreis)

        if db_name is None:
            db_name = NAME_MAP.get(name_raw)

        if db_name is None and name_raw in existing_keys:
            db_name = name_raw

        if db_name is None:
            n_name = _norm(name_raw)
            for full_name in existing:
                base = full_name.split(",")[0].strip()
                n_base = _norm(base)
                if n_name == n_base:
                    db_name = full_name
                    break

        if db_name is not None:
            # Datenstand-Guard: Nicht ueberschreiben, wenn gleicher/neuerer Stand existiert.
            old = existing_keys[db_name]
            old_datenstand = old.get("datenstand", "")
            if not force and old_datenstand >= IHK_DATENSTAND:
                skipped_datenstand += 1
                continue

            matched_names.append(db_name)
            rows.append({
                "name": db_name,
                "bundesland": "Hessen",
                "hebesatz_b": entry["hebesatz_b"],
                "datenstand": IHK_DATENSTAND,
                "quellenstatus": "bestaetigt",
                "quellenname": "IHK Gießen-Friedberg, Hebesätze 2026",
                "quellen_url": IHK_URL,
            })
        else:
            unmatched_names.append(f"{name_raw} (kreis={entry.get('kreis')})")

    if skipped_datenstand:
        print(f"   {skipped_datenstand} uebersprungen (gleicher/neuerer Datenstand)")

    return rows, matched_names, unmatched_names


BDST_PAGE = "https://www.steuerzahler-hessen.de/service-leistungen/kommunalsteuern/"
BDST_JAHR = IHK_DATENSTAND[:4]
_BDST_NUM = re.compile(r"^-?\d{1,3}(\.\d{3})+(,\d+)?$|^-?\d+(,\d+)?$")


def fetch_bdst_hebesaetze() -> tuple[dict[str, float], str]:
    """Grundsteuer-B-Liste des Bundes der Steuerzahler Hessen (PDF, alphabetisch) als {Name: Hebesatz}.

    Der BdSt ersetzt Listen gelegentlich durch korrigierte Fassungen ("..._neu.pdf"),
    deshalb wird der aktuelle Link von der Übersichtsseite gelesen.
    """
    import io
    import pdfplumber

    headers = {"User-Agent": "Mozilla/5.0 (GrundsteuerMonitor)"}
    page = httpx.get(BDST_PAGE, headers=headers, follow_redirects=True, timeout=30)
    page.raise_for_status()
    links = sorted(set(re.findall(
        rf'href="([^"]*/{BDST_JAHR}/[^"]*Grundsteuer_B_{BDST_JAHR}_alphabetisch[^"]*\.pdf)"', page.text
    )))
    if not links:
        raise RuntimeError(f"BdSt-Liste Grundsteuer B {BDST_JAHR} nicht gefunden auf {BDST_PAGE}")
    link = next((l for l in links if "_neu" in l), links[-1])
    url = httpx.URL(BDST_PAGE).join(link)
    pdf_resp = httpx.get(url, headers=headers, follow_redirects=True, timeout=60)
    pdf_resp.raise_for_status()

    result: dict[str, float] = {}
    with pdfplumber.open(io.BytesIO(pdf_resp.content)) as pdf:
        for pdf_page in pdf.pages:
            for line in (pdf_page.extract_text() or "").splitlines():
                toks = line.split()
                idx = next((i for i, t in enumerate(toks) if _BDST_NUM.match(t)), None)
                if idx:  # erste Zahl = Hebesatz; None/0 = Kopf- oder Leerzeile
                    result[" ".join(toks[:idx])] = float(toks[idx].replace(".", "").replace(",", "."))
    if len(result) < 300:  # Hessen hat ~420 Gemeinden; weniger heißt: Format geändert
        raise RuntimeError(f"BdSt-Liste unplausibel: nur {len(result)} Gemeinden gelesen ({url})")
    return result, str(url)


def _bdst_key(name: str) -> str:
    s = unicodedata.normalize("NFKD", name.split(",")[0]).encode("ascii", "ignore").decode().lower()
    s = s.replace("bad ", "bd").replace("bd ", "bd")
    return re.sub(r"[^a-z0-9]", "", s)


def find_bdst(bdst: dict[str, float], name: str) -> float | None:
    """Hebesatz zu einem DB-Namen. Der BdSt kürzt lange Namen ("Bd Soden-Salmstr"),
    daher ersatzweise der längste gemeinsame Namensanfang (mind. 6 Zeichen, eindeutig)."""
    key = _bdst_key(name)
    hits = [n for n in bdst if _bdst_key(n) == key]
    if hits:
        return bdst[hits[0]] if len(hits) == 1 else None

    def common(a: str, b: str) -> int:
        n = 0
        while n < min(len(a), len(b)) and a[n] == b[n]:
            n += 1
        return n

    scored = sorted(((common(key, _bdst_key(n)), n) for n in bdst), reverse=True)
    if scored and scored[0][0] >= 6 and (len(scored) == 1 or scored[0][0] > scored[1][0]):
        return bdst[scored[0][1]]
    return None


def unbestaetigte_zeilen(rows: list[dict], bdst: dict[str, float]) -> dict[str, str]:
    """{Gemeinde: Grund} für Zeilen, deren Grundsteuer B der BdSt nicht bestätigt (Toleranz < 1 Punkt)."""
    result = {}
    for row in rows:
        wert = find_bdst(bdst, row["name"])
        if wert is None:
            result[row["name"]] = "in der BdSt-Liste nicht eindeutig zuzuordnen"
        elif abs(wert - float(row["hebesatz_b"])) >= 1:
            result[row["name"]] = f"BdSt Hessen nennt {wert:g}, IHK {float(row['hebesatz_b']):g}"
    return result


def stage_to_import_pipeline(rows: list, unbestaetigt: dict[str, str]):
    existing = fetch_existing_municipalities()
    staging_rows = build_staging_rows(
        rows,
        existing,
        warning="Automatischer IHK-Scraper: vor Produktivuebernahme im Adminbereich freigeben.",
    )
    # Nicht vom BdSt bestätigte Werte nicht zur Freigabe anbieten (Admin kann nur ganze Läufe freigeben).
    for row in staging_rows:
        grund = unbestaetigt.get(row["name"])
        if grund and row["status"] != "error":
            row["status"] = "skipped"
            row["warnings"].append(
                f"Nicht freigegeben: {grund}. Vor Übernahme Satzung der Gemeinde prüfen."
            )
    run_id, errors = stage_import_run(
        SUPABASE_URL,
        SUPABASE_SERVICE_KEY,
        "IHK Gießen-Friedberg, Hebesätze 2026",
        IHK_URL,
        IHK_DATENSTAND,
        staging_rows,
    )
    if run_id:
        print(f"  Importlauf vorgemerkt: {run_id}")
    return len(staging_rows) - errors, errors


def main():
    parser = argparse.ArgumentParser(description="IHK Hessen Scraper")
    parser.add_argument("--dry-run", action="store_true", help="Nur anzeigen, nicht schreiben")
    parser.add_argument(
        "--force",
        action="store_true",
        help="Auch Datensätze mit gleichem oder neuerem Datenstand überschreiben",
    )
    args = parser.parse_args()

    load_env()

    print("IHK Hessen Scraper - Grundsteuer B 2026")
    print()

    # 1. HTML holen
    print("1. IHK-Seite abrufen...")
    html = fetch_html()
    print(f"   {len(html)} Bytes erhalten")

    # 2. Tabelle parsen
    print("2. Tabelle parsen...")
    scraped = parse_table(html)
    print(f"   {len(scraped)} Gemeinden aus Tabelle")

    if not scraped:
        print("FEHLER: Keine Daten aus Tabelle extrahiert")
        sys.exit(1)

    # 3. Bestehende Daten aus Supabase holen
    print("3. Bestehende Gemeinden aus Supabase abrufen...")
    existing = fetch_existing_municipalities()
    print(f"   {len(existing)} Gemeinden in DB")

    # 4. Matchen
    print("4. Matchen...")
    rows, matched, unmatched = build_update_rows(scraped, existing, force=args.force)
    print(f"   {len(matched)} gematcht, {len(unmatched)} ungematcht")

    if unmatched:
        print(f"\n   Ungematchte Namen ({len(unmatched)}):")
        for u in unmatched[:20]:
            print(f"     - {u}")
        if len(unmatched) > 20:
            print(f"     ... und {len(unmatched)-20} weitere")

    if not rows:
        print("Keine zu aktualisierenden Gemeinden")
        sys.exit(0)

    # 5. Gegenprüfung mit dem Bund der Steuerzahler Hessen (IHK-Liste enthält Fehler)
    print("5. Abgleich mit BdSt Hessen...")
    bdst, bdst_url = fetch_bdst_hebesaetze()
    unbestaetigt = unbestaetigte_zeilen(rows, bdst)
    print(f"   {len(bdst)} Gemeinden aus {bdst_url}")
    print(f"   {len(rows) - len(unbestaetigt)} bestaetigt, {len(unbestaetigt)} nicht bestaetigt (werden uebersprungen)")
    for name, grund in list(unbestaetigt.items())[:20]:
        print(f"     - {name}: {grund}")

    # 6. Schreiben
    if args.dry_run:
        print(f"\n6. DRY RUN: {len(rows)} Zeilen wuerden geschrieben, davon {len(unbestaetigt)} uebersprungen")
        for r in rows[:5]:
            print(f"   {r['name']}: B={r['hebesatz_b']}")
        if len(rows) > 5:
            print(f"   ... und {len(rows)-5} weitere")
    else:
        print(f"\n6. Importlauf vormerken ({len(rows)} Zeilen)...")
        written, errors = stage_to_import_pipeline(rows, unbestaetigt)
        print(f"\nFertig: {written} Zeilen vorgemerkt, {errors} Fehler")

    print("Done")


if __name__ == "__main__":
    main()
