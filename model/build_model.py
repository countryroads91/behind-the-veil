#!/usr/bin/env python3
"""
The Veil of Ignorance — demographic model.

Question: if you were equally likely to be ANY human who has ever been born,
what era, place, and social condition would you most likely be born into?

Each human who ever lived counts once, so the probability mass is the
distribution of BIRTHS across (era x region x social class). This script:

  1. Reproduces the births-per-period totals from the Population Reference
     Bureau (Haub & Kaneda, "How Many People Have Ever Lived on Earth?", 2022),
     which fix how many people were born in each slice of history.
  2. Splits each period across world regions using regional population series
     (Maddison Project 2023 for 1 CE-present; Biraben 1980, McEvedy & Jones 1978
     and HYDE for the deep past).
  3. Splits each region/era across social class using the economic-history
     consensus that 80-90% of all pre-industrial people were farmers.
  4. Ranks the (era, region) cells to produce the top conditions, and emits
     everything the website needs as model.json. Also writes a trimmed,
     region-tagged world map (world.geojson) from Natural Earth geometry.

All assumptions are explicit and listed in SOURCES at the bottom.
"""

import json, math, os

HERE = os.path.dirname(os.path.abspath(__file__))
SITE = os.path.join(HERE, "..", "site")
DATA = os.path.join(SITE, "data")

# ---------------------------------------------------------------------------
# 1. PRB / Haub-Kaneda (2022) benchmark table.
#    (year, population_at_year, births_per_1000_used, births_between_benchmarks)
#    Source: Population Reference Bureau, 2022. Total = 117,020,448,575.
# ---------------------------------------------------------------------------
# segment = (t0, pop0, t1, pop1, births_in_segment)
SEGMENTS = [
    (-190000, 2,             -50000, 2_000_000,     7_856_100_000),
    (-50000,  2_000_000,     -8000,  5_000_000,     1_137_789_769),
    (-8000,   5_000_000,      1,     300_000_000,   46_025_332_354),
    (1,       300_000_000,    1200,  450_000_000,   26_591_343_000),
    (1200,    450_000_000,    1650,  500_000_000,   12_782_002_453),
    (1650,    500_000_000,    1750,  795_000_000,   3_171_931_513),
    (1750,    795_000_000,    1850,  1_265_000_000, 4_046_240_009),
    (1850,    1_265_000_000,  1900,  1_656_000_000, 2_900_237_856),
    (1900,    1_656_000_000,  1950,  2_499_000_000, 3_390_198_215),
    (1950,    2_499_000_000,  2000,  6_149_000_000, 6_064_994_884),
    (2000,    6_149_000_000,  2010,  6_986_000_000, 1_364_003_405),
    (2010,    6_986_000_000,  2022,  7_963_500_000, 1_690_275_115),
]
TOTAL_EVER = sum(s[4] for s in SEGMENTS)  # 117,020,448,575


def pop_at(t):
    """World population at year t (exponential within each PRB segment)."""
    if t <= SEGMENTS[0][0]:
        return SEGMENTS[0][1]
    if t >= SEGMENTS[-1][2]:
        return SEGMENTS[-1][3]
    for (t0, p0, t1, p1, _b) in SEGMENTS:
        if t0 <= t <= t1:
            p0 = max(p0, 1)
            r = math.log(p1 / p0) / (t1 - t0)
            return p0 * math.exp(r * (t - t0))
    return SEGMENTS[-1][3]


def integral_pop(a, b):
    """Person-years lived between years a and b (piecewise exponential)."""
    total = 0.0
    for (t0, p0, t1, p1, _b) in SEGMENTS:
        lo, hi = max(a, t0), min(b, t1)
        if hi <= lo:
            continue
        p0 = max(p0, 1)
        r = math.log(p1 / p0) / (t1 - t0)
        if abs(r) < 1e-12:
            total += p0 * (hi - lo)
        else:
            total += p0 / r * (math.exp(r * (hi - t0)) - math.exp(r * (lo - t0)))
    return total


def births_between(a, b):
    """Number of people BORN between years a and b.

    Within each PRB segment the crude birth rate is constant, so births are
    proportional to person-years; we allocate each segment's published birth
    total to the sub-interval by its share of the segment's person-years.
    This reproduces the PRB period totals exactly while allowing finer slicing.
    """
    total = 0.0
    for (t0, p0, t1, p1, bir) in SEGMENTS:
        lo, hi = max(a, t0), min(b, t1)
        if hi <= lo:
            continue
        seg_full = integral_pop(t0, t1)
        seg_part = integral_pop(lo, hi)
        total += bir * (seg_part / seg_full)
    return total


# ---------------------------------------------------------------------------
# 2. Regions and regional population SHARE anchors through time.
#    Shares are fractions of world population at the anchor year, linearly
#    interpolated between anchors. Grounded in Maddison (1 CE+), Biraben and
#    McEvedy & Jones (pre-1 CE); the deep-past values are deliberately rounded
#    because the underlying estimates are uncertain (see SOURCES / uncertainty).
# ---------------------------------------------------------------------------
# Hand-tinted antique-map palette, tuned to read on warm vellum.
REGIONS = [
    ("east_asia",    "East Asia",                 "#b1492b"),
    ("south_asia",   "South Asia",                "#bf8a2c"),
    ("sea",          "Southeast Asia",            "#8a8b3f"),
    ("mena",         "Middle East & N. Africa",   "#8a5d76"),
    ("europe",       "Europe",                    "#4d6a86"),
    ("ssa",          "Sub-Saharan Africa",        "#46724f"),
    ("central_asia", "Central Asia & the Steppe", "#9c7b46"),
    ("americas",     "The Americas",              "#2f7d72"),
    ("oceania",      "Oceania",                   "#7d6a88"),
]
REGION_IDS = [r[0] for r in REGIONS]

# year -> {region: share}  (need not sum to 1; normalized below)
SHARE_ANCHORS = {
    -10000: dict(east_asia=.17, south_asia=.12, sea=.15, mena=.09, europe=.08,
                 ssa=.22, central_asia=.06, americas=.09, oceania=.02),
    -3000:  dict(east_asia=.21, south_asia=.16, sea=.11, mena=.17, europe=.09,
                 ssa=.13, central_asia=.04, americas=.07, oceania=.02),
    -1000:  dict(east_asia=.24, south_asia=.22, sea=.08, mena=.15, europe=.11,
                 ssa=.10, central_asia=.03, americas=.06, oceania=.01),
    1:      dict(east_asia=.28, south_asia=.30, sea=.07, mena=.11, europe=.16,
                 ssa=.04, central_asia=.02, americas=.018, oceania=.004),
    1000:   dict(east_asia=.24, south_asia=.27, sea=.08, mena=.12, europe=.13,
                 ssa=.07, central_asia=.035, americas=.05, oceania=.005),
    1500:   dict(east_asia=.26, south_asia=.26, sea=.07, mena=.07, europe=.18,
                 ssa=.09, central_asia=.03, americas=.035, oceania=.005),
    1700:   dict(east_asia=.28, south_asia=.25, sea=.07, mena=.05, europe=.18,
                 ssa=.10, central_asia=.025, americas=.02, oceania=.005),
    1820:   dict(east_asia=.41, south_asia=.20, sea=.045, mena=.034, europe=.22,
                 ssa=.06, central_asia=.018, americas=.029, oceania=.004),
    1900:   dict(east_asia=.27, south_asia=.20, sea=.07, mena=.035, europe=.25,
                 ssa=.08, central_asia=.02, americas=.09, oceania=.004),
    1950:   dict(east_asia=.27, south_asia=.21, sea=.07, mena=.04, europe=.22,
                 ssa=.09, central_asia=.02, americas=.13, oceania=.005),
    2000:   dict(east_asia=.25, south_asia=.24, sea=.09, mena=.06, europe=.12,
                 ssa=.11, central_asia=.012, americas=.14, oceania=.005),
}
ANCHOR_YEARS = sorted(SHARE_ANCHORS)


def _norm(d):
    s = sum(d.values())
    return {k: v / s for k, v in d.items()}


def shares_at(t):
    """Interpolated, normalized region shares at year t."""
    if t <= ANCHOR_YEARS[0]:
        return _norm(SHARE_ANCHORS[ANCHOR_YEARS[0]])
    if t >= ANCHOR_YEARS[-1]:
        return _norm(SHARE_ANCHORS[ANCHOR_YEARS[-1]])
    for i in range(len(ANCHOR_YEARS) - 1):
        a, b = ANCHOR_YEARS[i], ANCHOR_YEARS[i + 1]
        if a <= t <= b:
            f = (t - a) / (b - a)
            da, db = SHARE_ANCHORS[a], SHARE_ANCHORS[b]
            return _norm({k: da[k] + f * (db[k] - da[k]) for k in REGION_IDS})
    return _norm(SHARE_ANCHORS[ANCHOR_YEARS[-1]])


# ---------------------------------------------------------------------------
# 3. Eras (place AND time, vivid + differentiated) and their social structure.
# ---------------------------------------------------------------------------
ERAS = [
    ("paleo",      "Paleolithic",                  -190000, -10000),
    ("neo",        "Neolithic",                    -10000,  -3000),
    ("bronze",     "Bronze Age",                   -3000,   -1200),
    ("classical",  "Iron Age & Classical Antiquity", -1200,  500),
    ("medieval",   "Post-Classical / Medieval",     500,    1500),
    ("earlymod",   "Early Modern",                  1500,   1800),
    ("industrial", "Industrial Age",                1800,   1950),
    ("modern",     "Modern Era",                    1950,   2022),
]

# Representative class mix per era (fractions). Pre-industrial agriculture
# share follows the 80-90% consensus; later eras shift to industry/services.
CLASS_DIST = {
    "paleo":      {"forager": 1.0},
    "neo":        {"farmer": .55, "forager": .40, "artisan": .05},
    "bronze":     {"farmer": .80, "herder": .07, "artisan": .05,
                   "soldier": .03, "merchant": .02, "scribe_priest": .02, "elite": .01},
    "classical":  {"farmer": .80, "herder": .05, "artisan": .06, "laborer_slave": .03,
                   "soldier": .025, "merchant": .02, "scribe_priest": .015, "elite": .01},
    "medieval":   {"farmer": .82, "artisan": .07, "herder": .03, "merchant": .03,
                   "soldier": .02, "clergy": .02, "elite": .01},
    "earlymod":   {"farmer": .78, "artisan": .09, "laborer": .05, "merchant": .03,
                   "soldier": .02, "clergy": .015, "elite": .015},
    "industrial": {"farmer": .58, "industrial_worker": .20, "laborer": .10,
                   "services": .08, "merchant": .03, "elite": .01},
    "modern":     {"farmer": .42, "services": .33, "industrial_worker": .22,
                   "merchant": .02, "elite": .01},
}

# Life conditions per era (representative figures; ranges in SOURCES).
LIFE = {
    "paleo":      dict(child_mortality=.49, life_exp=27, literacy=0.00),
    "neo":        dict(child_mortality=.49, life_exp=26, literacy=0.00),
    "bronze":     dict(child_mortality=.46, life_exp=27, literacy=0.01),
    "classical":  dict(child_mortality=.45, life_exp=28, literacy=0.08),
    "medieval":   dict(child_mortality=.44, life_exp=30, literacy=0.10),
    "earlymod":   dict(child_mortality=.40, life_exp=33, literacy=0.20),
    "industrial": dict(child_mortality=.30, life_exp=40, literacy=0.45),
    "modern":     dict(child_mortality=.06, life_exp=66, literacy=0.83),
}

# Vivid descriptors used to compose portraits (top-10 and the dice roll).
ERA_PROFILE = {
    "paleo":     dict(years="before about 10,000 BCE",
                      tech="stone tools, fire, no farming, no metal, no writing",
                      world="a world with no cities, no states and no permanent fields"),
    "neo":       dict(years="roughly 10,000-3000 BCE",
                      tech="the first farms, mud-brick villages, pottery and tame animals",
                      world="the first settled villages, before kings or writing"),
    "bronze":    dict(years="roughly 3000-1200 BCE",
                      tech="bronze tools, irrigation, the first cities, temples and god-kings",
                      world="the first cities and god-kings of the great river valleys"),
    "classical": dict(years="roughly 1200 BCE-500 CE",
                      tech="the iron plough, coined money, roads and the first great empires",
                      world="the age of Han China, Maurya India, Persia and Rome"),
    "medieval":  dict(years="roughly 500-1500 CE",
                      tech="manors and water mills, world religions, dynasties and walled towns",
                      world="the age of Tang and Song China, the Caliphates, Delhi and feudal Europe"),
    "earlymod":  dict(years="roughly 1500-1800",
                      tech="gunpowder empires, ocean trade, printing - and still mostly the plough",
                      world="the age of Ming and Qing China, Mughal India and the Ottomans"),
    "industrial":dict(years="roughly 1800-1950",
                      tech="steam, railways, factories and the first fall in child mortality",
                      world="the age of empires, factories and the first crowded cities"),
    "modern":    dict(years="1950 to today",
                      tech="antibiotics, the Green Revolution, electricity and megacities",
                      world="the age of vaccines, cities and falling birth rates"),
}

REGION_PROFILE = {
    "east_asia":    dict(place="East Asia",
                         scene="a rice paddy in a monsoon river valley - the Yellow River or the Yangzi",
                         crop="rice in the south, millet and wheat in the north"),
    "south_asia":   dict(place="South Asia, the Indian subcontinent",
                         scene="a village of mud and thatch on the Ganges or Indus plain",
                         crop="monsoon rice, wheat, millet and pulses"),
    "sea":          dict(place="Southeast Asia",
                         scene="a wet-rice terrace above a tropical river delta or island shore",
                         crop="wet rice, taro, fish from the river and sea"),
    "mena":         dict(place="the Middle East & North Africa",
                         scene="an irrigated field along the Nile, the Tigris or a desert oasis",
                         crop="irrigated wheat, barley, dates and olives"),
    "europe":       dict(place="Europe",
                         scene="an open field of wheat and rye at the edge of the forest",
                         crop="wheat, rye, barley and the labor of oxen"),
    "ssa":          dict(place="Sub-Saharan Africa",
                         scene="a savanna farmstead of sorghum and millet, with cattle nearby",
                         crop="sorghum, millet, yams and herds of cattle"),
    "central_asia": dict(place="Central Asia and the steppe",
                         scene="a felt tent on the open grassland, with horses and herds",
                         crop="herds of sheep, horses and the trade of the caravan roads"),
    "americas":     dict(place="the Americas",
                         scene="a maize field in Mesoamerica, the Andes or a river-valley village",
                         crop="maize, beans, squash and potatoes"),
    "oceania":      dict(place="Oceania",
                         scene="a garden island in the Pacific or a foraging band in Australia",
                         crop="taro, yam, breadfruit and the catch of the sea"),
}

# A handful of hand-written headlines for the cells most likely to rank top.
HEADLINES = {
    ("classical", "south_asia"): "A farmer on the Ganges plain, in the age of the first Indian empires",
    ("classical", "east_asia"):  "A peasant in the rice and millet fields of early imperial China",
    ("medieval", "south_asia"):  "A villager in medieval India, between monsoon and harvest",
    ("medieval", "east_asia"):   "A rice farmer in Tang or Song China",
    ("classical", "mena"):       "A farmer of the Nile or the Fertile Crescent, in the age of Rome and Persia",
    ("classical", "europe"):     "A farmer in the fields of the Roman and post-Roman world",
    ("medieval", "europe"):      "A serf on a manor in medieval Europe",
    ("earlymod", "east_asia"):   "A peasant in Ming or Qing China, when one land held a third of humanity",
    ("earlymod", "south_asia"):  "A cultivator in Mughal-era India",
    ("bronze", "east_asia"):     "A farmer in Bronze Age China, under the first god-kings",
    ("bronze", "south_asia"):    "A farmer of the Indus and early Ganges world",
    ("bronze", "mena"):          "A farmer in the first cities of Sumer and Egypt",
    ("medieval", "mena"):        "A farmer in the medieval Islamic world",
    ("classical", "sea"):        "A wet-rice farmer in early Southeast Asia",
    ("industrial", "south_asia"):"A peasant in colonial-era South Asia",
    ("industrial", "east_asia"): "A farmer in 19th-century China",
    ("paleo", "ssa"):            "A forager in Paleolithic Africa, humanity's first and longest home",
    ("paleo", "east_asia"):      "A hunter-gatherer in Paleolithic Asia",
}


def compose_scene(era, region, cls):
    ep, rp = ERA_PROFILE[era], REGION_PROFILE[region]
    if cls == "forager":
        return (f"You are a hunter-gatherer in {rp['place']}, {ep['years']}. "
                f"You live in a small band in {ep['world']}: {ep['tech']}. "
                f"You know every plant and animal for a day's walk in any direction.")
    if cls in ("farmer", "herder"):
        return (f"You are born into a farming family in {rp['place']}, {ep['years']} - "
                f"{ep['world']}. Your life is {rp['scene']}: {rp['crop']}. "
                f"Almost everyone you will ever meet farms the land, as their parents did.")
    role = {
        "artisan": "an artisan's family - a potter, weaver or smith",
        "laborer": "a laboring family with no land of its own",
        "laborer_slave": "an unfree household, bound as a laborer or slave",
        "merchant": "a trading family in a market town",
        "soldier": "a soldier's household",
        "clergy": "a religious household",
        "scribe_priest": "the rare literate household of a scribe or priest",
        "elite": "a landowning or noble family - the fortunate few percent",
        "industrial_worker": "a factory-working family",
        "services": "a town family working in trade and services",
    }.get(cls, "a working family")
    return (f"You are born into {role} in {rp['place']}, {ep['years']} - {ep['world']}. "
            f"Beyond your door, {rp['scene']} stretches to the horizon, "
            f"and almost everyone around you farms it.")


# ---------------------------------------------------------------------------
# 4. Compute era births, region cells, top-10, curves, draw distribution.
# ---------------------------------------------------------------------------
def era_region_shares(t0, t1, step=None):
    """Birth-weighted average region shares across an era."""
    span = t1 - t0
    if step is None:
        step = max(10, span // 120)
    acc = {r: 0.0 for r in REGION_IDS}
    wsum = 0.0
    y = t0
    while y < t1:
        y2 = min(y + step, t1)
        w = births_between(y, y2)
        s = shares_at((y + y2) / 2)
        for r in REGION_IDS:
            acc[r] += w * s[r]
        wsum += w
        y = y2
    return {r: acc[r] / wsum for r in REGION_IDS} if wsum else shares_at((t0 + t1) / 2)


def build():
    # Era births + per-era region shares + cells.
    eras_out, cells = [], []
    for (eid, name, t0, t1) in ERAS:
        b = births_between(t0, t1)
        rshares = era_region_shares(t0, t1)
        dom = max(CLASS_DIST[eid], key=CLASS_DIST[eid].get)
        eras_out.append(dict(id=eid, name=name, start=t0, end=t1,
                             births=b, pct=100 * b / TOTAL_EVER,
                             region_shares=rshares,
                             class_dist=CLASS_DIST[eid],
                             dominant_class=dom, life=LIFE[eid]))
        for r in REGION_IDS:
            cells.append(dict(era=eid, era_name=name, region=r,
                              births=b * rshares[r],
                              pct=100 * b * rshares[r] / TOTAL_EVER))

    cells.sort(key=lambda c: -c["births"])
    region_name = {r[0]: r[1] for r in REGIONS}

    # Top-10 vivid portraits.
    top10 = []
    for i, c in enumerate(cells[:10]):
        eid, rid = c["era"], c["region"]
        cls = "forager" if eid == "paleo" else "farmer"
        if eid == "neo" and CLASS_DIST["neo"]["forager"] > CLASS_DIST["neo"]["farmer"]:
            cls = "forager"
        head = HEADLINES.get((eid, rid),
                             f"A {'forager' if cls=='forager' else 'farmer'} in {region_name[rid]}, {ERA_PROFILE[eid]['years']}")
        L = LIFE[eid]
        top10.append(dict(
            rank=i + 1, era=eid, era_name=c["era_name"], region=rid,
            region_name=region_name[rid], cls=cls,
            pct=c["pct"], births=c["births"], headline=head,
            scene=compose_scene(eid, rid, cls),
            stats=dict(
                child_mortality=L["child_mortality"], life_exp=L["life_exp"],
                literacy=L["literacy"],
                farmer_share=CLASS_DIST[eid].get("farmer", CLASS_DIST[eid].get("forager", 0)),
                people_like_you=c["births"]),
        ))

    # Cumulative "% of all humans ever born already born by year Y".
    cum_years = ([-190000, -100000, -50000, -25000, -10000, -8000, -5000, -3000, -2000, -1000,
                  -500, -250, 1, 250, 500, 750, 1000, 1200, 1400, 1500, 1600, 1650, 1700,
                  1750, 1800, 1850, 1900, 1950, 1970, 1990, 2000, 2010, 2022])
    cumulative = [dict(year=y, cum_pct=100 * births_between(-190000, y) / TOTAL_EVER,
                       pop=pop_at(y)) for y in cum_years]

    # Dense timeline for the map slider (population + region shares per year).
    tl_years = list(range(-10000, 0, 250)) + list(range(0, 1500, 100)) + \
        list(range(1500, 1800, 50)) + list(range(1800, 1950, 25)) + \
        list(range(1950, 2023, 10)) + [2022]
    tl_years = sorted(set(tl_years))
    timeline = []
    for y in tl_years:
        s = shares_at(y)
        timeline.append(dict(year=y, pop=pop_at(y), shares=s, work=work_label(y),
                             cum_pct=100 * births_between(-190000, y) / TOTAL_EVER,
                             era=next(e[0] for e in ERAS if e[2] <= y < e[3])
                                 if y < 2022 else "modern"))

    # Global odds: class, "born before year", region, era.
    global_class = {}
    for e in eras_out:
        for k, v in e["class_dist"].items():
            global_class[k] = global_class.get(k, 0) + e["births"] * v
    global_class = {k: 100 * v / TOTAL_EVER for k, v in
                    sorted(global_class.items(), key=lambda x: -x[1])}
    farmerish = sum(v for k, v in global_class.items()
                    if k in ("farmer", "forager", "herder"))

    region_totals = {}
    for c in cells:
        region_totals[c["region"]] = region_totals.get(c["region"], 0) + c["pct"]
    region_totals = dict(sorted(region_totals.items(), key=lambda x: -x[1]))

    headline_facts = dict(
        total_ever=TOTAL_EVER,
        pct_before_1ce=100 * births_between(-190000, 1) / TOTAL_EVER,
        pct_before_1200=100 * births_between(-190000, 1200) / TOTAL_EVER,
        pct_before_1500=100 * births_between(-190000, 1500) / TOTAL_EVER,
        pct_before_1800=100 * births_between(-190000, 1800) / TOTAL_EVER,
        pct_after_1950=100 * births_between(1950, 2022) / TOTAL_EVER,
        pct_alive_2022=6.8,
        pct_farmer_or_forager=farmerish,
        pct_agrarian_or_forager=farmerish,
        median_birth_year=median_birth_year(),
    )

    model = dict(
        meta=dict(
            total_ever=TOTAL_EVER,
            note="Births distributed by PRB/Haub-Kaneda (2022) period totals, "
                 "split across regions with Maddison/Biraben/McEvedy-Jones/HYDE, "
                 "and across class with the economic-history record.",
        ),
        regions=[dict(id=r[0], name=r[1], color=r[2]) for r in REGIONS],
        eras=eras_out,
        cells=cells,
        top10=top10,
        cumulative=cumulative,
        timeline=timeline,
        global_class=global_class,
        region_totals=region_totals,
        headline=headline_facts,
        era_profile=ERA_PROFILE,
        region_profile=REGION_PROFILE,
        life=LIFE,
        class_dist=CLASS_DIST,
        sources=SOURCES,
    )
    return model


def work_label(year):
    """Year-accurate description of how most people lived (for the map readout)."""
    if year <= -9000:  return "hunter-gatherers"
    if year <= -6500:  return "foragers & first farmers"
    if year <= -3000:  return "early farmers"
    if year < 1800:    return "farmers"
    if year < 1950:    return "farmers & laborers"
    return "farmers, workers & city dwellers"


def median_birth_year():
    """Year by which half of all humans who ever lived had been born."""
    lo, hi = -190000, 2022
    target = TOTAL_EVER / 2
    for _ in range(80):
        mid = (lo + hi) / 2
        if births_between(-190000, mid) < target:
            lo = mid
        else:
            hi = mid
    return round((lo + hi) / 2)


# ---------------------------------------------------------------------------
# 5. Region-tag the Natural Earth map and trim it.
# ---------------------------------------------------------------------------
SUBREGION_TO_REGION = {
    "Eastern Asia": "east_asia",
    "Southern Asia": "south_asia",
    "South-Eastern Asia": "sea",
    "Central Asia": "central_asia",
    "Western Asia": "mena",
    "Northern Africa": "mena",
    "Eastern Africa": "ssa", "Middle Africa": "ssa",
    "Western Africa": "ssa", "Southern Africa": "ssa",
    "Eastern Europe": "europe", "Northern Europe": "europe",
    "Southern Europe": "europe", "Western Europe": "europe",
    "Northern America": "americas", "Central America": "americas",
    "Caribbean": "americas", "South America": "americas",
    "Australia and New Zealand": "oceania", "Melanesia": "oceania",
    "Micronesia": "oceania", "Polynesia": "oceania",
}
# Historical-fidelity overrides by country NAME.
NAME_OVERRIDE = {
    "Iran": "mena", "Afghanistan": "central_asia", "Turkey": "mena",
    "Mongolia": "central_asia", "Kazakhstan": "central_asia",
}


def tag_map():
    raw_path = os.path.join(DATA, "_ne_raw.geojson")
    if not os.path.exists(raw_path):
        # Intermediate source already consumed; world.geojson exists. Skip re-tag.
        existing = os.path.join(DATA, "world.geojson")
        if os.path.exists(existing):
            return len(json.load(open(existing, encoding="utf-8"))["features"])
        raise SystemExit("Missing _ne_raw.geojson and world.geojson; re-download Natural Earth source.")
    raw = json.load(open(raw_path, encoding="utf-8"))
    feats = []
    for f in raw["features"]:
        p = f["properties"]
        name = p.get("NAME")
        sub = p.get("SUBREGION")
        if sub in ("Antarctica", "Seven seas (open ocean)"):
            continue
        region = NAME_OVERRIDE.get(name) or SUBREGION_TO_REGION.get(sub)
        if not region:
            continue
        feats.append(dict(type="Feature", geometry=f["geometry"],
                          properties=dict(name=name, region=region)))
    out = dict(type="FeatureCollection", features=feats)
    json.dump(out, open(os.path.join(DATA, "world.geojson"), "w", encoding="utf-8"),
              separators=(",", ":"))
    return len(feats)


SOURCES = [
    dict(label="People ever born, by period",
         cite="Population Reference Bureau - Haub, C. & Kaneda, T. (2022), "
              "\"How Many People Have Ever Lived on Earth?\"",
         url="https://www.prb.org/news/how-many-people-have-ever-lived-on-earth/",
         note="Source for the 117.0 billion total and the births-per-period table."),
    dict(label="Regional population, 1 CE-present",
         cite="Maddison Project Database 2023 (Bolt & van Zanden)",
         url="https://www.rug.nl/ggdc/historicaldevelopment/maddison/",
         note="Regional population series used for the post-1 CE regional split."),
    dict(label="World population by region (deep past)",
         cite="Biraben, J-N. (1980); McEvedy, C. & Jones, R. (1978), "
              "Atlas of World Population History; HYDE 3.x (Klein Goldewijk et al.)",
         url="https://en.wikipedia.org/wiki/Estimates_of_historical_world_population",
         note="Basis for pre-1 CE regional shares. These deep-past estimates are "
              "genuinely uncertain and are rounded accordingly."),
    dict(label="Share of people in farming",
         cite="Cambridge Group for the History of Population & Social Structure (CAMPOP); "
              "economic-history consensus",
         url="https://www.campop.geog.cam.ac.uk/blog/2024/12/12/agriculture/",
         note="80-90% of people in pre-industrial societies worked the land."),
    dict(label="Child mortality & life expectancy",
         cite="Volk & Atkinson (2013); Our World in Data, child mortality & life expectancy",
         url="https://ourworldindata.org/child-mortality",
         note="~40-50% of children died before age 5 for most of history; "
              "life expectancy at birth ~25-35 years."),
    dict(label="Historical literacy",
         cite="Buringh & van Zanden (2009); Our World in Data, literacy",
         url="https://ourworldindata.org/literacy",
         note="Literacy was below ~10-15% for most of history and near zero among peasants."),
    dict(label="Map geometry",
         cite="Natural Earth (public domain), 1:110m Admin-0 countries",
         url="https://www.naturalearthdata.com/",
         note="Country outlines, grouped into world regions for the map."),
]


if __name__ == "__main__":
    nfeat = tag_map()
    model = build()
    out_path = os.path.join(DATA, "model.json")
    json.dump(model, open(out_path, "w", encoding="utf-8"), separators=(",", ":"))

    # Console summary / sanity checks.
    print(f"map: {nfeat} country features tagged")
    print(f"total ever born: {TOTAL_EVER:,}  (check: {births_between(-190000,2022):,.0f})")
    print(f"median human born in year: {model['headline']['median_birth_year']}")
    print(f"% born before 1 CE: {model['headline']['pct_before_1ce']:.1f}")
    print(f"% born before 1200: {model['headline']['pct_before_1200']:.1f}")
    print(f"% after 1950: {model['headline']['pct_after_1950']:.1f}")
    print(f"% farmer/forager/herder: {model['headline']['pct_farmer_or_forager']:.1f}")
    print("\nEra weights:")
    for e in model["eras"]:
        print(f"  {e['name']:34s} {e['pct']:5.1f}%  dom={e['dominant_class']}")
    print("\nTop 10 (era x region):")
    for t in model["top10"]:
        print(f"  {t['rank']:2d}. {t['pct']:4.1f}%  {t['era_name']:32s} {t['region_name']}")
    print("\nRegion totals (all eras):")
    for r, p in model["region_totals"].items():
        print(f"  {r:14s} {p:5.1f}%")
