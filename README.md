# Behind the Veil — Who Were You?

An interactive demographic thought experiment. *If you could be born as any human
who has ever lived — every life one equally likely ticket — who would you most
likely be?*

The short answer, and the whole site's argument: **a subsistence farmer, born
around the year 190 CE, somewhere in monsoon Asia — likely to bury half your
children and never learn to read.**

## What's here

- **The reckoning** — the cumulative share of all 117 billion humans ever born,
  showing that ~47% were born before 1 CE and ~70% before 1200.
- **An atlas of the odds** — a real Natural Earth map shaded by each region's
  share of living humanity, scrubbable across 12,000 years.
- **The ten most likely lives** — the top (region × era) cells, ranked.
- **Cast the lot** — draw a real, probability-weighted random life from the urn
  of history, as many times as you like.

## How it's built

```
model/build_model.py   # the model: one readable script, no dependencies
site/                   # the static site (deploy this folder)
  index.html
  css/style.css
  js/{map,app}.js
  data/model.json       # emitted by build_model.py
  data/world.geojson    # Natural Earth 110m, region-tagged, emitted by build_model.py
```

Rebuild the data:

```bash
python model/build_model.py
```

Run locally:

```bash
cd site && python -m http.server 8000   # then open http://localhost:8000
```

## Method, in brief

1. **How many** were born in each slice of history → Population Reference Bureau
   (Haub & Kaneda, 2022), which fixes the 117.0 billion total and the
   births-per-period table.
2. **Where** → period totals split across regions using the Maddison Project
   (1 CE–present) and Biraben / McEvedy & Jones / HYDE (deep past).
3. **What life** → split across social class using the economic-history record,
   where ~80% of pre-industrial people farmed.

The total ever born and the thinness of the modern slice are firm. The deep-past
regional and class splits rest on uncertain estimates and should be read as
well-reasoned approximations. Full sourcing is on the page.

## Deploy

Static — point any host at `site/`. For Netlify: `netlify deploy --prod`
(config in `netlify.toml`), or drag the `site/` folder onto
[app.netlify.com/drop](https://app.netlify.com/drop).
