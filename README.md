# Borough / Area Boundary KML Generator

Converts ONS administrative boundary data into KML outlines you can open
in Google Earth or Google My Maps. Works for London boroughs, UK councils,
wards, parliamentary constituencies, and more.

Two modes:
- **Online** — searches the ONS directly, no file download needed
- **File** — reads a GeoJSON file you've already downloaded from ONS

---

## What you need

**Python 3** — check with `python3 --version`. Install from
[python.org/downloads](https://www.python.org/downloads/) if needed
(Windows: tick "Add Python to PATH").

**Online mode** also needs an internet connection.

---

## Online mode — easiest, no download needed

Just run:

```
python3 borough_kml.py --online
```

It asks two questions:
1. What type of boundary? (councils, wards, constituencies, counties)
2. Which areas? (press Enter for all, or type names separated by commas)

Then it fetches the data from ONS and saves the KML automatically.

### One-liner examples

```
python3 borough_kml.py --online --type councils --search "Westminster, Camden, Hackney"
python3 borough_kml.py --online --type wards --search "Soho, Marylebone"
python3 borough_kml.py --online --type constituencies --search "Cities of London"
python3 borough_kml.py --online --type counties --search "Greater London"
```

### Boundary types

| `--type` value | What it covers |
|---|---|
| `councils` | London Boroughs & all UK Local Authority Districts |
| `wards` | Electoral Wards across the UK |
| `constituencies` | Westminster Parliamentary Constituencies |
| `counties` | Counties and Unitary Authorities |

Searching is **case-insensitive and partial** — `south` will match Southwark,
South Kensington, Southampton, etc.

---

## File mode — if you've already downloaded a boundary file

Run with no arguments and choose option 2:

```
python3 borough_kml.py
```

Or directly:

```
python3 borough_kml.py boundaries.geojson output.kml
python3 borough_kml.py boundaries.geojson output.kml --filter "Westminster, Camden"
python3 borough_kml.py boundaries.geojson output.kml --list
```

`--list` prints every area name in the file without creating any output —
useful for checking spellings before filtering.

To get a boundary file for file mode:
1. Go to [geoportal.statistics.gov.uk](https://geoportal.statistics.gov.uk)
2. Search for e.g. `Local Authority Districts Boundaries UK BGC`
3. Click Download → GeoJSON

---

## Options

| Flag | What it does |
|---|---|
| `--online` | Use ONS API instead of a local file |
| `--type` | Boundary type for online mode (see table above) |
| `--search "A, B"` | Area names to fetch in online mode |
| `--filter "A, B"` | Area names to filter in file mode |
| `--list` | Print all area names in the file (file mode only) |
| `--fill` | Fill polygons with semi-transparent colour (default: outline only) |
| `--colour RRGGBB` | Outline colour as hex (default: `FF0000` = red) |

---

## Opening the output

Open the `.kml` file in:
- **Google Earth (web)**: [earth.google.com](https://earth.google.com) →
  Projects → Import KML
- **Google Earth Pro (desktop)**: File → Open
- **Google My Maps**: [mymaps.google.com](https://www.google.com/maps/d) →
  Create a map → Import

---

## Troubleshooting

- **"command not found: python3"** — try `python` instead, or reinstall Python with "Add to PATH" ticked.
- **"Could not reach ONS API"** — check your internet connection. The ONS servers are at `services1.arcgis.com`.
- **No matching areas found** — try a shorter search term; partial matches work so `west` will match `Westminster`.
- **File not found** — check the path is correct and that the file is `.geojson` format, not `.zip` or `.shp`.
- **Slow response / large results** — wards and constituencies cover thousands of areas. Use `--search` to narrow down.

---

## Data licence

ONS boundary data is released under the
[Open Government Licence](https://www.nationalarchives.gov.uk/doc/open-government-licence/).
Contains OS data © Crown copyright and database right 2024.
