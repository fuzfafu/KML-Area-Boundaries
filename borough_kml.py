#!/usr/bin/env python3
"""
borough_kml.py — Convert administrative boundary data into KML outlines
you can open in Google Earth or Google My Maps.

Works in two modes:

  ONLINE MODE  — searches the ONS Open Geography Portal API directly.
                 No file download needed. Requires an internet connection.

  FILE MODE    — reads a GeoJSON boundary file you've already downloaded
                 from the ONS portal. Works offline.

------------------------------------------------------------------------
QUICKEST WAY TO RUN (online, no file download needed)
------------------------------------------------------------------------
    python3 borough_kml.py --online

It will ask you to pick a boundary type (councils, wards, constituencies,
etc.) and which areas you want, then fetch and convert them automatically.

One-liner examples:
    python3 borough_kml.py --online --type councils --search "Westminster, Camden"
    python3 borough_kml.py --online --type wards    --search "Soho, Marylebone"
    python3 borough_kml.py --online --type constituencies --search "Cities of London"

------------------------------------------------------------------------
FILE MODE (if you already have a downloaded GeoJSON)
------------------------------------------------------------------------
    python3 borough_kml.py

Or:
    python3 borough_kml.py boundaries.geojson output.kml
    python3 borough_kml.py boundaries.geojson output.kml --filter "Westminster"
    python3 borough_kml.py boundaries.geojson output.kml --list

------------------------------------------------------------------------
BOUNDARY TYPES (--type flag)
------------------------------------------------------------------------
  councils          Local Authority Districts / London Boroughs (UK)
  wards             Electoral Wards (UK)
  constituencies    Westminster Parliamentary Constituencies (UK)
  counties          Counties & Unitary Authorities (England & Wales)

------------------------------------------------------------------------
"""

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

# ---------------------------------------------------------------------------
# ONS ArcGIS API — confirmed endpoints and their name fields
# All use the services1.arcgis.com/ESMARspQHYMw9BZ9 host.
# ---------------------------------------------------------------------------

BASE = "https://services1.arcgis.com/ESMARspQHYMw9BZ9/arcgis/rest/services"

BOUNDARY_TYPES = {
    "councils": {
        "label": "Local Authority Districts / London Boroughs",
        "endpoint": f"{BASE}/Local_Authority_Districts_December_2024_Boundaries_UK_BGC/FeatureServer/0/query",
        "name_field": "LAD24NM",
        "code_field": "LAD24CD",
    },
    "wards": {
        "label": "Electoral Wards",
        "endpoint": f"{BASE}/Wards_May_2024_Boundaries_UK_BGC/FeatureServer/0/query",
        "name_field": "WD24NM",
        "code_field": "WD24CD",
    },
    "constituencies": {
        "label": "Westminster Parliamentary Constituencies",
        "endpoint": f"{BASE}/Westminster_Parliamentary_Constituencies_July_2024_Boundaries_UK_BGC/FeatureServer/0/query",
        "name_field": "PCON24NM",
        "code_field": "PCON24CD",
    },
    "counties": {
        "label": "Counties and Unitary Authorities",
        "endpoint": f"{BASE}/Counties_and_Unitary_Authorities_December_2024_Boundaries_UK_BGC/FeatureServer/0/query",
        "name_field": "CTYUA24NM",
        "code_field": "CTYUA24CD",
    },
}

# ArcGIS FeatureServer caps results per request; we page through in batches.
PAGE_SIZE = 50
REQUEST_TIMEOUT = 30  # seconds per HTTP request


# ---------------------------------------------------------------------------
# Colour helpers  (KML uses aabbggrr order)
# ---------------------------------------------------------------------------

DEFAULT_OUTLINE_HEX = "FF0000"
DEFAULT_FILL_ALPHA  = "4d"


def hex_to_kml(hex_rgb, alpha="ff"):
    hex_rgb = hex_rgb.strip("#").upper()
    if len(hex_rgb) != 6 or not all(c in "0123456789ABCDEF" for c in hex_rgb):
        raise ValueError(f"Colour must be 6 valid hex digits (e.g. FF0000), got: {hex_rgb}")
    r, g, b = hex_rgb[0:2], hex_rgb[2:4], hex_rgb[4:6]
    return f"{alpha}{b}{g}{r}".lower()


# ---------------------------------------------------------------------------
# KML building  (shared between file and online modes)
# ---------------------------------------------------------------------------

def kml_header(outline_hex, fill):
    kml_line = hex_to_kml(outline_hex, alpha="ff")
    kml_fill = hex_to_kml(outline_hex, alpha=DEFAULT_FILL_ALPHA)
    fill_flag = "1" if fill else "0"
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<kml xmlns="http://www.opengis.net/kml/2.2">
<Document>
<name>Area Boundaries</name>
<Style id="areaStyle">
  <LineStyle><color>{kml_line}</color><width>2</width></LineStyle>
  <PolyStyle><color>{kml_fill}</color><fill>{fill_flag}</fill><outline>1</outline></PolyStyle>
</Style>
"""


def kml_footer():
    return "</Document>\n</kml>\n"


def escape(text):
    return (str(text)
            .replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;"))


def ring_to_kml(ring):
    return " ".join(f"{float(p[0]):.6f},{float(p[1]):.6f},0" for p in ring)


def polygon_placemark(name, rings):
    outer = rings[0]
    holes = "".join(
        f"    <innerBoundaryIs><LinearRing>"
        f"<coordinates>{ring_to_kml(h)}</coordinates>"
        f"</LinearRing></innerBoundaryIs>\n"
        for h in rings[1:]
    )
    return (
        f"<Placemark><name>{escape(name)}</name><styleUrl>#areaStyle</styleUrl>\n"
        f"  <Polygon>\n"
        f"    <outerBoundaryIs><LinearRing>"
        f"<coordinates>{ring_to_kml(outer)}</coordinates>"
        f"</LinearRing></outerBoundaryIs>\n"
        f"{holes}  </Polygon>\n</Placemark>\n"
    )


def multipolygon_placemark(name, polygons):
    polys = ""
    for rings in polygons:
        outer = rings[0]
        holes = "".join(
            f"      <innerBoundaryIs><LinearRing>"
            f"<coordinates>{ring_to_kml(h)}</coordinates>"
            f"</LinearRing></innerBoundaryIs>\n"
            for h in rings[1:]
        )
        polys += (
            f"    <Polygon>\n"
            f"      <outerBoundaryIs><LinearRing>"
            f"<coordinates>{ring_to_kml(outer)}</coordinates>"
            f"</LinearRing></outerBoundaryIs>\n"
            f"{holes}    </Polygon>\n"
        )
    return (
        f"<Placemark><name>{escape(name)}</name><styleUrl>#areaStyle</styleUrl>\n"
        f"  <MultiGeometry>\n{polys}  </MultiGeometry>\n</Placemark>\n"
    )


def feature_to_kml(name, geom):
    geom_type = geom.get("type")
    coords    = geom.get("coordinates")
    if not coords:
        return None
    if geom_type == "Polygon":
        return polygon_placemark(name, coords)
    if geom_type == "MultiPolygon":
        return multipolygon_placemark(name, coords)
    return None


def features_to_kml_string(features, name_field_or_fn, outline_hex, fill):
    """
    Build a full KML string from a list of GeoJSON features.
    name_field_or_fn: either a string (property key) or a callable(feature)->str.
    """
    parts = [kml_header(outline_hex, fill)]
    included = skipped = 0

    for feature in features:
        geom = (feature or {}).get("geometry") or {}
        if geom.get("type") not in ("Polygon", "MultiPolygon"):
            skipped += 1
            continue

        props = feature.get("properties") or {}
        if callable(name_field_or_fn):
            name = name_field_or_fn(props) or f"Area {included + skipped + 1}"
        else:
            name = str(props.get(name_field_or_fn) or "").strip() or f"Area {included + skipped + 1}"

        kml = feature_to_kml(name, geom)
        if kml:
            parts.append(kml)
            included += 1
        else:
            skipped += 1

    parts.append(kml_footer())
    if skipped:
        print(f"  Skipped {skipped} feature(s) with no usable polygon geometry.")
    return "".join(parts), included


# ---------------------------------------------------------------------------
# ONS API — fetching with pagination
# ---------------------------------------------------------------------------

def _build_where(name_field, search_terms):
    """
    Build an ArcGIS SQL WHERE clause for partial name matching.
    Empty search_terms returns 1=1 (all records).
    """
    if not search_terms:
        return "1=1"
    clauses = []
    for t in search_terms:
        safe_t = t.replace("'", "''")
        clauses.append(f"UPPER({name_field}) LIKE UPPER('%{safe_t}%')")
    return " OR ".join(clauses)


def _fetch_page(endpoint, params):
    """Fetch one page from the ArcGIS FeatureServer and return parsed JSON."""
    url = endpoint + "?" + urllib.parse.urlencode(params)
    try:
        with urllib.request.urlopen(url, timeout=REQUEST_TIMEOUT) as resp:
            raw = resp.read()
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"HTTP {e.code} from ONS API: {e.reason}")
    except urllib.error.URLError as e:
        raise RuntimeError(
            f"Could not reach ONS API ({e.reason}).\n"
            "Check your internet connection."
        )
    try:
        return json.loads(raw)
    except json.JSONDecodeError as e:
        raise RuntimeError(f"ONS API returned invalid JSON: {e}")


def fetch_from_ons(btype_key, search_terms):
    """
    Query the ONS ArcGIS API for the given boundary type and search terms.
    Pages through all results and returns a list of GeoJSON features.
    """
    cfg        = BOUNDARY_TYPES[btype_key]
    endpoint   = cfg["endpoint"]
    name_field = cfg["name_field"]
    where      = _build_where(name_field, search_terms)

    features   = []
    offset     = 0
    page_num   = 0

    print(f"  Querying ONS API for {cfg['label']} ...")

    while True:
        page_num += 1
        params = {
            "where":          where,
            "outFields":      f"{name_field},{cfg['code_field']}",
            "outSR":          "4326",      # WGS84 — standard lat/lon
            "returnGeometry": "true",
            "f":              "geojson",
            "resultOffset":   offset,
            "resultRecordCount": PAGE_SIZE,
        }

        data = _fetch_page(endpoint, params)

        # ArcGIS may return an error object with HTTP 200
        if "error" in data:
            err = data["error"]
            raise RuntimeError(
                f"ONS API error {err.get('code', '?')}: {err.get('message', data)}"
            )

        batch = data.get("features") or []
        features.extend(batch)

        fetched = len(batch)
        print(f"  Page {page_num}: received {fetched} feature(s)"
              f" (total so far: {len(features)})")

        # If we got fewer than a full page, we're done
        if fetched < PAGE_SIZE:
            break

        offset += PAGE_SIZE
        time.sleep(0.1)   # be polite to the ONS servers

    return features, name_field


def count_on_ons(btype_key, search_terms):
    """Return just the count of matching features (fast, no geometry)."""
    cfg      = BOUNDARY_TYPES[btype_key]
    where    = _build_where(cfg["name_field"], search_terms)
    params = {
        "where":       where,
        "returnCountOnly": "true",
        "f":           "json",
    }
    data = _fetch_page(cfg["endpoint"], params)
    if "error" in data:
        return None
    return data.get("count")


# ---------------------------------------------------------------------------
# Output path helpers
# ---------------------------------------------------------------------------

def default_output_path(input_path):
    folder = os.path.dirname(os.path.abspath(input_path))
    base   = os.path.splitext(os.path.basename(input_path))[0]
    return os.path.join(folder, f"{base}_boundaries.kml")


def online_output_path(btype_key, search_terms):
    safe_terms = "_".join(t.replace(" ", "-") for t in search_terms[:3]) if search_terms else "all"
    return f"{btype_key}_{safe_terms}_boundaries.kml"


# ---------------------------------------------------------------------------
# File mode — GeoJSON reading (unchanged from original)
# ---------------------------------------------------------------------------

NAME_FIELD_CANDIDATES = [
    "LAD25NM","LAD24NM","LAD23NM","LAD22NM","LAD21NM","LAD20NM",
    "LB24NM","LB23NM","LBN",
    "WD25NM","WD24NM","WD23NM","WD22NM","WD21NM",
    "PCON25NM","PCON24NM","PCON23NM","PCON22NM",
    "CTY24NM","CTY23NM","CTY22NM",
    "CTYUA24NM","CTYUA23NM","CTYUA22NM",
    "RGN24NM","RGN23NM","RGN22NM","RGN21NM",
    "NAME","name","Name",
]


def detect_name_field(properties):
    for candidate in NAME_FIELD_CANDIDATES:
        if candidate in properties:
            return candidate
    for key in properties:
        if key.upper().endswith("NM") or key.lower() == "name":
            return key
    return None


def load_geojson(path):
    with open(path, encoding="utf-8-sig") as f:
        try:
            data = json.load(f)
        except json.JSONDecodeError as e:
            raise ValueError(f"Couldn't parse GeoJSON: {e}")
    if not isinstance(data, dict):
        raise ValueError("GeoJSON file must be a JSON object at the top level.")
    top_type = data.get("type")
    if top_type == "FeatureCollection":
        return data.get("features") or []
    if top_type == "Feature":
        return [data]
    raise ValueError(
        f"Expected a FeatureCollection or Feature, got type '{top_type}'.\n"
        "Make sure you downloaded the GeoJSON version from the ONS portal."
    )


def get_name_from_props(props, cache):
    if not cache["detected"]:
        cache["field"]    = detect_name_field(props)
        cache["detected"] = True
        if cache["field"]:
            print(f"  (Using '{cache['field']}' as the area name field)")
    field = cache["field"]
    return str(props.get(field) or "").strip() if field else ""


def matches_filter(name, filter_terms):
    if not filter_terms:
        return True
    nl = name.lower()
    return any(t.strip().lower() in nl for t in filter_terms)


def file_features_to_kml(features, filter_terms, outline_hex, fill):
    cache = {"field": None, "detected": False}
    parts = [kml_header(outline_hex, fill)]
    included = skipped_geom = skipped_filter = 0

    for i, feature in enumerate(features, start=1):
        geom = (feature or {}).get("geometry") or {}
        if geom.get("type") not in ("Polygon", "MultiPolygon"):
            skipped_geom += 1
            continue
        props = feature.get("properties") or {}
        name  = get_name_from_props(props, cache) or f"Area {i}"
        if not matches_filter(name, filter_terms):
            skipped_filter += 1
            continue
        kml = feature_to_kml(name, geom)
        if kml:
            parts.append(kml)
            included += 1
        else:
            skipped_geom += 1

    parts.append(kml_footer())
    if skipped_geom:
        print(f"  Skipped {skipped_geom} feature(s) with no usable polygon geometry.")
    if skipped_filter:
        print(f"  {skipped_filter} area(s) excluded by filter.")
    return "".join(parts), included, skipped_filter


def list_file_areas(features):
    cache = {"field": None, "detected": False}
    names = []
    for f in features:
        geom = (f or {}).get("geometry") or {}
        if geom.get("type") not in ("Polygon", "MultiPolygon"):
            continue
        name = get_name_from_props(f.get("properties") or {}, cache)
        if name:
            names.append(name)
    return sorted(names)


# ---------------------------------------------------------------------------
# Interactive helpers
# ---------------------------------------------------------------------------

BOUNDARY_TYPE_MENU = [
    ("councils",       "Local Authority Districts / London Boroughs"),
    ("wards",          "Electoral Wards"),
    ("constituencies", "Westminster Parliamentary Constituencies"),
    ("counties",       "Counties and Unitary Authorities"),
]


def pick_boundary_type():
    print("\nBoundary type — pick a number:")
    for i, (key, label) in enumerate(BOUNDARY_TYPE_MENU, 1):
        print(f"  {i}. {label}")
    while True:
        raw = input("\n> ").strip()
        if raw.isdigit() and 1 <= int(raw) <= len(BOUNDARY_TYPE_MENU):
            return BOUNDARY_TYPE_MENU[int(raw) - 1][0]
        # Also accept the key name directly
        if raw.lower() in BOUNDARY_TYPES:
            return raw.lower()
        print(f"  Please enter a number between 1 and {len(BOUNDARY_TYPE_MENU)}.")


def interactive_online():
    print("=== Borough / Area Boundary KML Generator — Online Mode ===")
    print("Fetches boundaries live from ONS. Internet connection required.\n")

    btype = pick_boundary_type()

    print("\nWhich areas do you want?")
    print("  Press Enter to fetch ALL (may be slow for wards/constituencies),")
    print("  or type names separated by commas — partial matches work:")
    raw = input("  > ").strip()
    search_terms = [t.strip() for t in raw.split(",") if t.strip()] if raw else []

    # Warn if fetching everything for a large dataset
    if not search_terms and btype in ("wards", "constituencies"):
        print(f"\n  Warning: fetching all {BOUNDARY_TYPES[btype]['label']} "
              f"could return thousands of areas and take a few minutes.")
        confirm = input("  Continue? [y/N]: ").strip().lower()
        if confirm not in ("y", "yes"):
            print("  Cancelled. Try adding a filter to narrow it down.")
            sys.exit(0)

    out_path = online_output_path(btype, search_terms)
    return btype, search_terms, out_path


def interactive_file():
    print("=== Borough / Area Boundary KML Generator — File Mode ===\n")
    while True:
        path = input("Path to your ONS boundary GeoJSON file: ").strip().strip('"')
        if os.path.isfile(path):
            break
        print(f"  Couldn't find '{path}'. Check the path and try again.\n")

    print("\nWhich areas to include?")
    print("  Press Enter for ALL, or type comma-separated names:")
    raw = input("  > ").strip()
    filter_terms = [t.strip() for t in raw.split(",") if t.strip()] if raw else []
    return path, filter_terms, default_output_path(path)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="Convert ONS administrative boundary data into KML outlines.",
        epilog="""
ONLINE MODE (no file download needed):
  python3 borough_kml.py --online
  python3 borough_kml.py --online --type councils --search "Westminster, Camden"
  python3 borough_kml.py --online --type wards --search "Soho"
  python3 borough_kml.py --online --type constituencies --search "Hackney"

Boundary types: councils, wards, constituencies, counties

FILE MODE (use a downloaded ONS GeoJSON):
  python3 borough_kml.py boundaries.geojson output.kml
  python3 borough_kml.py boundaries.geojson output.kml --filter "Camden"
  python3 borough_kml.py boundaries.geojson output.kml --list
""",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    # Mode flag
    parser.add_argument("--online", action="store_true",
                        help="Fetch boundaries live from the ONS API (no file needed)")

    # Online-mode options
    parser.add_argument("--type", choices=list(BOUNDARY_TYPES.keys()),
                        help="Boundary type for online mode")
    parser.add_argument("--search",
                        help='Area names to search for, comma-separated, e.g. "Westminster, Camden"')

    # File-mode positional args
    parser.add_argument("input_geojson", nargs="?",
                        help="Path to an ONS boundary GeoJSON file (file mode)")
    parser.add_argument("output_kml", nargs="?",
                        help="Output KML file path (default: auto-named)")

    # Shared options
    parser.add_argument("--filter", dest="filter_str", default="",
                        help="(file mode) Comma-separated area names to include")
    parser.add_argument("--list", action="store_true",
                        help="(file mode) Print all area names in the file, then exit")
    parser.add_argument("--fill", action="store_true",
                        help="Fill polygons with semi-transparent colour (default: outline only)")
    parser.add_argument("--colour", default=DEFAULT_OUTLINE_HEX,
                        help=f"Outline colour as RRGGBB hex (default: {DEFAULT_OUTLINE_HEX})")
    args = parser.parse_args()

    # Validate colour early
    try:
        hex_to_kml(args.colour)
    except ValueError as e:
        print(f"Error: {e}")
        sys.exit(1)

    # ----------------------------------------------------------------
    # ONLINE MODE
    # ----------------------------------------------------------------
    if args.online or args.type or args.search:

        if args.input_geojson or args.filter_str or args.list:
            print("Error: --online/--type/--search cannot be combined with file-mode arguments.")
            sys.exit(1)

        # Interactive or fully CLI?
        if args.type and args.search is not None:
            btype        = args.type
            search_terms = [t.strip() for t in args.search.split(",") if t.strip()]
            out_path     = args.output_kml or online_output_path(btype, search_terms)
        elif args.type and args.search is None:
            # Type given but no search — prompt for areas only
            print(f"Boundary type: {BOUNDARY_TYPES[args.type]['label']}")
            print("\nWhich areas? (Enter for all, or comma-separated names):")
            raw = input("  > ").strip()
            search_terms = [t.strip() for t in raw.split(",") if t.strip()] if raw else []
            btype    = args.type
            out_path = args.output_kml or online_output_path(btype, search_terms)
        else:
            btype, search_terms, out_path = interactive_online()
            if args.output_kml:
                out_path = args.output_kml

        print(f"\nBoundary type : {BOUNDARY_TYPES[btype]['label']}")
        if search_terms:
            print(f"Searching for : {', '.join(search_terms)}")
        else:
            print("Fetching      : all areas")

        try:
            features, name_field = fetch_from_ons(btype, search_terms)
        except RuntimeError as e:
            print(f"\nError: {e}")
            sys.exit(1)

        if not features:
            print("\nNo matching areas found.")
            if search_terms:
                print("Tip: check spelling, or try a shorter partial name.")
            sys.exit(1)

        print(f"\nBuilding KML for {len(features)} area(s)...")
        kml_content, included = features_to_kml_string(
            features, name_field, args.colour, args.fill
        )

        with open(out_path, "w", encoding="utf-8") as f:
            f.write(kml_content)

        print(f"\nDone! Saved {included} boundary outline(s) to:")
        print(f"  {os.path.abspath(out_path)}")
        print("Open this file in Google Earth or Google My Maps.\n")
        return

    # ----------------------------------------------------------------
    # FILE MODE
    # ----------------------------------------------------------------
    if args.input_geojson is None:
        # Offer a mode choice interactively if no arguments at all
        print("=== Borough / Area Boundary KML Generator ===\n")
        print("How would you like to get boundary data?")
        print("  1. Online — fetch live from ONS (internet required)")
        print("  2. File   — use a GeoJSON file I've already downloaded")
        choice = input("\n> ").strip()
        if choice == "1":
            btype, search_terms, out_path = interactive_online()
            if args.output_kml:
                out_path = args.output_kml
            print(f"\nBoundary type : {BOUNDARY_TYPES[btype]['label']}")
            if search_terms:
                print(f"Searching for : {', '.join(search_terms)}")
            try:
                features, name_field = fetch_from_ons(btype, search_terms)
            except RuntimeError as e:
                print(f"\nError: {e}")
                sys.exit(1)
            if not features:
                print("\nNo matching areas found.")
                sys.exit(1)
            print(f"\nBuilding KML for {len(features)} area(s)...")
            kml_content, included = features_to_kml_string(
                features, name_field, args.colour, args.fill
            )
            with open(out_path, "w", encoding="utf-8") as f:
                f.write(kml_content)
            print(f"\nDone! Saved {included} boundary outline(s) to:")
            print(f"  {os.path.abspath(out_path)}")
            print("Open this file in Google Earth or Google My Maps.\n")
            return
        else:
            input_path, filter_terms, out_path = interactive_file()
    else:
        input_path   = args.input_geojson
        if not os.path.isfile(input_path):
            print(f"Error: file not found: {input_path}")
            sys.exit(1)
        filter_terms = [t.strip() for t in args.filter_str.split(",") if t.strip()]
        out_path     = args.output_kml or default_output_path(input_path)

    print(f"\nReading {input_path} ...")
    try:
        features = load_geojson(input_path)
    except ValueError as e:
        print(f"Error: {e}")
        sys.exit(1)

    if not features:
        print("No features found in the GeoJSON file.")
        sys.exit(1)

    print(f"Found {len(features)} feature(s) in file.")

    if args.list:
        names = list_file_areas(features)
        if names:
            print(f"\n{len(names)} area(s) found:\n")
            for n in names:
                print(f"  {n}")
        else:
            print("No named polygon features found.")
        sys.exit(0)

    if filter_terms:
        print(f"Filtering to: {', '.join(filter_terms)}")
    else:
        print("No filter — including all areas.")

    kml_content, included, _ = file_features_to_kml(
        features, filter_terms, args.colour, args.fill
    )

    if included == 0:
        print("\nNo matching areas found.")
        if filter_terms:
            print("Tip: run with --list to see all available names in the file.")
        sys.exit(1)

    with open(out_path, "w", encoding="utf-8") as f:
        f.write(kml_content)

    print(f"\nDone! Saved {included} boundary outline(s) to:")
    print(f"  {os.path.abspath(out_path)}")
    print("Open this file in Google Earth or Google My Maps.\n")


if __name__ == "__main__":
    main()
