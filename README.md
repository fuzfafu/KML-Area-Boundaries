# Borough & Area Boundary KML Generator

Draw official boundary outlines for any UK borough, council area, ward,
or constituency and open them in Google Earth or Google My Maps.

Data comes live from the ONS (Office for National Statistics) — the same
source used for official government maps. No paid data, no sign-up.

---

## Before you start

You need **Python 3** installed. Check by opening a terminal and typing:

```
python3 --version
```

If nothing comes up, download it from [python.org/downloads](https://www.python.org/downloads/).
On Windows, tick **"Add Python to PATH"** during setup.

For the online mode (recommended) you also need an internet connection.

---

## How to run it

Open a terminal in the folder containing `borough_kml.py` and type:

```
python3 borough_kml.py --online
```

It will ask two questions:

**1. What type of boundary?**
```
Boundary type — pick a number:
  1. Local Authority Districts / London Boroughs
  2. Electoral Wards
  3. Westminster Parliamentary Constituencies
  4. Counties and Unitary Authorities
```

For London boroughs, pick **1**.

**2. Which areas?**
```
Which areas do you want?
  Press Enter to include EVERYTHING in the file,
  or type names separated by commas — partial matches work:
  > Westminster, Camden, Hackney
```

Press Enter to get all areas, or type the ones you want. You don't need to
spell them out in full — `south` will match Southwark, Southampton, South
Kensington, and so on.

The KML file is saved in the same folder automatically.

---

## Example prompts

### "I want the outline of a single London borough"

```
python3 borough_kml.py --online --type councils --search "Hackney"
```

Saves: `councils_Hackney_boundaries.kml`

---

### "I want outlines of several boroughs at once"

```
python3 borough_kml.py --online --type councils --search "Westminster, Camden, Islington, Hackney"
```

Saves: `councils_Westminster_Camden_Islington_boundaries.kml`

---

### "I want all 32 London boroughs"

```
python3 borough_kml.py --online
```

Choose option **1** (Local Authority Districts), then when asked which areas,
type:

```
> City of London, Barking, Barnet, Bexley, Brent, Bromley, Camden, Croydon, Ealing, Enfield, Greenwich, Hackney, Hammersmith, Haringey, Harrow, Havering, Hillingdon, Hounslow, Islington, Kensington, Kingston, Lambeth, Lewisham, Merton, Newham, Redbridge, Richmond, Southwark, Sutton, Tower Hamlets, Waltham Forest, Wandsworth, Westminster
```

Or just press **Enter** to get every local authority district in the UK and
filter it down in Google Earth later.

---

### "I want the boundary for a parliamentary constituency"

```
python3 borough_kml.py --online --type constituencies --search "Cities of London"
```

---

### "I want ward boundaries within a borough"

```
python3 borough_kml.py --online --type wards --search "Soho, Marylebone, Knightsbridge"
```

---

### "I want all council areas in a county"

```
python3 borough_kml.py --online --type councils --search "Surrey"
```

This will match any council whose name contains "Surrey" — including
Surrey Heath, Elmbridge (Surrey), etc.

---

## Output

The program creates one KML file, named automatically after what you
searched for. For example:

```
councils_Westminster_Camden_boundaries.kml
```

Open it in:
- **Google Earth (web)**: [earth.google.com](https://earth.google.com) →
  Projects → Import KML
- **Google Earth Pro (desktop)**: File → Open
- **Google My Maps**: [mymaps.google.com](https://www.google.com/maps/d) →
  Create a new map → Import

---

## File mode (if you've already downloaded a boundary file)

You don't have to use the live API. If you've downloaded a boundary GeoJSON
from [geoportal.statistics.gov.uk](https://geoportal.statistics.gov.uk),
you can use it directly:

```
python3 borough_kml.py
```

Choose option **2** (File) and enter the path to your downloaded file.

Or in one line:
```
python3 borough_kml.py boundaries.geojson output.kml --filter "Westminster, Camden"
```

To see all area names in a downloaded file before filtering:
```
python3 borough_kml.py boundaries.geojson output.kml --list
```

---

## Options at a glance

| What you want | How to do it |
|---|---|
| Interactive (asks you everything) | `python3 borough_kml.py --online` |
| One specific area | `--search "Hackney"` |
| Several areas | `--search "Camden, Hackney, Islington"` |
| All areas (careful — can be large) | Leave search blank, press Enter |
| Boroughs / councils | `--type councils` |
| Wards | `--type wards` |
| Constituencies | `--type constituencies` |
| Counties | `--type counties` |
| Blue outline instead of red | `--colour 0000FF` |
| Filled polygons | `--fill` |
| List all names in a local file | `--list` |

---

## Downloading a boundary file for offline use

If you want to work without an internet connection, or process many areas
at once quickly:

1. Go to [geoportal.statistics.gov.uk](https://geoportal.statistics.gov.uk)
2. Search for the area type you need, for example:
   - `Local Authority Districts Boundaries UK BGC` — all UK councils
   - `Wards Boundaries UK BGC` — all UK wards
3. Click **Download** → **GeoJSON**
4. Use it with file mode (see above)

The `BGC` version (Generalised, clipped to coastline) is the best choice
for mapping — it's accurate but much smaller than the full-resolution version.

---

## Troubleshooting

**"command not found: python3"**
Try `python` instead. If that also fails, reinstall Python from
[python.org](https://www.python.org/downloads/) and tick "Add to PATH".

**No areas come back / "No matching areas found"**
- Check your spelling — but note that partial matches work, so `west` would
  find Westminster
- Try a shorter search term
- Make sure the boundary type matches what you're looking for — wards and
  boroughs are different datasets

**The program is slow fetching wards**
There are thousands of wards across the UK. If you're only after a few, be
specific with your search term (e.g. `"Soho"` rather than leaving it blank).
Borough/council lookups are much faster.

**"Could not reach ONS API"**
Check your internet connection. If you're behind a corporate firewall, you
may need to whitelist `services1.arcgis.com`.

**I need a format other than KML**
The KML file can be imported into most GIS tools (QGIS, ArcGIS) which can
then export to other formats. Google My Maps can also export to KML.

---

## About the data

All boundary data comes from the ONS Open Geography Portal and is released
under the [Open Government Licence](https://www.nationalarchives.gov.uk/doc/open-government-licence/).
Contains OS data © Crown copyright and database right 2024.

## Sharing this program

Send the recipient `borough_kml.py` and this README. No other files needed —
the boundary data is fetched live from ONS when the program runs.
