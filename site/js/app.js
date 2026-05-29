/* =========================================================================
   app.js — orchestration for Behind the Veil.
   Loads the model + map, animates the count, draws the cumulative chart,
   renders the top-10 and the "cast the lot" draw, and wires scroll reveals.
   ========================================================================= */
(function () {
  "use strict";

  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];

  let MODEL = null;

  document.addEventListener("DOMContentLoaded", boot);

  async function boot() {
    heroStarfield();
    try {
      const [model, world] = await Promise.all([
        fetch("data/model.json").then(r => r.json()),
        fetch("data/world.geojson").then(r => r.json()),
      ]);
      MODEL = model;
      initCounts();
      initChart(model);
      initReversalStats(model);
      initAtlas(model, world);
      initTop10(model);
      initLot(model);
      initLifeGrid(model);
      initSources(model);
      initReveals();
    } catch (err) {
      console.error("Failed to load model:", err);
      const r = $("#reversalStats");
      if (r) r.textContent = "Could not load the model data.";
    }
  }

  /* ---- year / number formatting ------------------------------------- */
  const yearLabel = y => y < 0 ? Math.abs(y).toLocaleString() + " BCE"
    : (y <= 1 ? "1 CE" : y + " CE");
  const pctLabel = v => (v < 1 ? v.toFixed(2) : v.toFixed(1)) + "%";

  function humanBig(n) {
    if (n >= 1e9) return (n / 1e9).toFixed(n >= 1e10 ? 0 : 1) + " billion";
    if (n >= 1e6) return (n / 1e6).toFixed(0) + " million";
    return Math.round(n).toLocaleString();
  }

  /* =====================================================================
     Count-up big numbers
     ===================================================================== */
  function initCounts() {
    $$(".num[data-count]").forEach(el => {
      const target = parseFloat(el.dataset.count);
      const dec = +(el.dataset.decimals || 0);
      const suffix = el.dataset.suffix || "";
      const obs = new IntersectionObserver((ents, o) => {
        ents.forEach(e => {
          if (!e.isIntersecting) return;
          o.disconnect();
          const dur = 1800, t0 = performance.now();
          const fmt = v => (dec ? v.toFixed(dec) : Math.round(v).toLocaleString()) + suffix;
          (function tick(now) {
            const p = Math.min(1, (now - t0) / dur);
            const e2 = 1 - Math.pow(1 - p, 3);
            el.textContent = fmt(target * e2);
            if (p < 1) requestAnimationFrame(tick);
            else el.textContent = fmt(target);
          })(t0);
        });
      }, { threshold: 0.6 });
      obs.observe(el);
    });
  }

  /* =====================================================================
     History scale: piecewise-linear so each era gets comparable room
     ===================================================================== */
  function makeHistScale(range0, range1) {
    const anchors = [-10000, -3000, -1000, 1, 500, 1000, 1500, 1700, 1850, 1950, 2022];
    const n = anchors.length - 1;
    return function (year) {
      year = Math.max(anchors[0], Math.min(anchors[n], year));
      for (let i = 0; i < n; i++) {
        if (year <= anchors[i + 1]) {
          const f = (year - anchors[i]) / (anchors[i + 1] - anchors[i]);
          const p = (i + f) / n;
          return range0 + p * (range1 - range0);
        }
      }
      return range1;
    };
  }

  /* =====================================================================
     Cumulative-births chart
     ===================================================================== */
  function initChart(model) {
    const host = $("#cumChart");
    const W = host.clientWidth || 800, H = host.clientHeight || 400;
    const m = { t: 28, r: 24, b: 42, l: 46 };
    const iw = W - m.l - m.r, ih = H - m.t - m.b;

    const data = model.cumulative.filter(d => d.year >= -10000);
    const x = makeHistScale(0, iw);
    const y = v => ih - (v / 100) * ih;

    const svg = d3.select(host).append("svg").attr("viewBox", `0 0 ${W} ${H}`);
    const g = svg.append("g").attr("transform", `translate(${m.l},${m.t})`);

    // gradient
    const defs = svg.append("defs");
    const grad = defs.append("linearGradient").attr("id", "cumGrad")
      .attr("x1", 0).attr("y1", 0).attr("x2", 0).attr("y2", 1);
    grad.append("stop").attr("offset", "0%").attr("stop-color", "#e0a64e").attr("stop-opacity", .42);
    grad.append("stop").attr("offset", "100%").attr("stop-color", "#e0a64e").attr("stop-opacity", .02);

    // y grid + labels
    const gg = g.append("g").attr("class", "grid");
    [0, 25, 50, 75, 100].forEach(v => {
      gg.append("line").attr("x1", 0).attr("x2", iw).attr("y1", y(v)).attr("y2", y(v));
      gg.append("text").attr("class", "ax-y").attr("x", -10).attr("y", y(v))
        .attr("text-anchor", "end").attr("dominant-baseline", "middle")
        .attr("font-family", "var(--mono)").attr("font-size", 11).attr("fill", "#7d7058")
        .text(v + "%");
    });

    // x ticks
    const xticks = [-10000, -3000, -1000, 1, 1000, 1500, 1800, 1950, 2022];
    const ax = g.append("g").attr("class", "axis");
    xticks.forEach(t => {
      ax.append("text").attr("x", x(t)).attr("y", ih + 24).attr("text-anchor", "middle")
        .attr("font-family", "var(--mono)").attr("font-size", 11).attr("fill", "#7d7058")
        .text(t < 0 ? (Math.abs(t) >= 1000 ? (Math.abs(t) / 1000) + "k BCE" : Math.abs(t) + " BCE")
          : (t <= 1 ? "1 CE" : t));
    });

    // area + curve
    const area = d3.area().x(d => x(d.year)).y0(ih).y1(d => y(d.cum_pct))
      .curve(d3.curveMonotoneX);
    const line = d3.line().x(d => x(d.year)).y(d => y(d.cum_pct))
      .curve(d3.curveMonotoneX);

    const areaPath = g.append("path").datum(data).attr("class", "area").attr("d", area);
    const curvePath = g.append("path").datum(data).attr("class", "curve").attr("d", line);

    // draw-on animation
    const L = curvePath.node().getTotalLength();
    curvePath.attr("stroke-dasharray", `${L} ${L}`).attr("stroke-dashoffset", L);
    areaPath.attr("opacity", 0);
    const obs = new IntersectionObserver((ents, o) => {
      ents.forEach(e => {
        if (!e.isIntersecting) return; o.disconnect();
        curvePath.transition().duration(2200).ease(d3.easeCubicInOut).attr("stroke-dashoffset", 0);
        areaPath.transition().delay(400).duration(1600).attr("opacity", 1);
        annos.transition().delay(1600).duration(800).style("opacity", 1);
      });
    }, { threshold: 0.4 });
    obs.observe(host);

    // annotations
    const H1 = model.headline;
    const marks = [
      { year: H1.median_birth_year, pct: 50, label: `Half of everyone — by ${yearLabel(H1.median_birth_year)}`, big: true },
      { year: 1200, pct: H1.pct_before_1200, label: `${Math.round(H1.pct_before_1200)}% before 1200` },
      { year: 1950, pct: 100 - H1.pct_after_1950, label: `${Math.round(100 - H1.pct_after_1950)}% before 1950` },
    ];
    const annos = g.append("g").style("opacity", 0);
    marks.forEach(mk => {
      const px = x(mk.year), py = y(mk.pct);
      annos.append("line").attr("class", "anno-line").attr("x1", px).attr("x2", px).attr("y1", py).attr("y2", ih);
      annos.append("circle").attr("class", "anno-dot").attr("cx", px).attr("cy", py).attr("r", mk.big ? 5 : 3.5);
      const tx = px < iw - 150 ? px + 10 : px - 10;
      const anch = px < iw - 150 ? "start" : "end";
      annos.append("text").attr("class", "anno-text").attr("x", tx).attr("y", py - 12)
        .attr("text-anchor", anch).text(mk.label);
    });

    $("#cumCaption").textContent =
      "Cumulative share of all 117 billion humans ever born, from the dawn of farming to today. " +
      "The curve starts at " + Math.round(model.cumulative.find(d => d.year === -10000).cum_pct) +
      "% because that share had already lived and died during the long Paleolithic.";
  }

  function initReversalStats(model) {
    const H = model.headline;
    const items = [
      [Math.round(H.pct_before_1ce) + "%", "born before the year 1 CE"],
      [Math.round(H.pct_before_1200) + "%", "born before 1200 CE"],
      [H.pct_after_1950.toFixed(1) + "%", "born after 1950"],
      [yearLabel(H.median_birth_year), "the median human's birth year"],
    ];
    $("#reversalStats").innerHTML = items.map(([b, s]) =>
      `<div class="si"><b>${b}</b><span>${s}</span></div>`).join("");
  }

  /* =====================================================================
     Atlas
     ===================================================================== */
  function initAtlas(model, world) {
    window.Atlas.init(model, world, {
      map: $("#map"), tip: $("#mapTip"),
      slider: $("#timeSlider"), ticks: $("#sliderTicks"),
      play: $("#playBtn"), legend: $("#legend"),
      year: $("#roYear"), era: $("#roEra"), pop: $("#roPop"),
      born: $("#roBorn"), work: $("#roWork"), leader: $("#roLeader"),
    });
  }

  /* =====================================================================
     Top 10
     ===================================================================== */
  function initTop10(model) {
    const host = $("#ranks");
    const maxPct = model.top10[0].pct;
    host.innerHTML = model.top10.map(t => {
      const st = t.stats;
      const mini = [
        `<b>${humanBig(st.people_like_you)}</b> people`,
        `${Math.round(st.child_mortality * 100)}% of children died young`,
        `lived to ~${st.life_exp}`,
        `${Math.round(st.literacy * 100)}% could read`,
        `${Math.round(st.farmer_share * 100)}% farmed`,
      ].join('<span class="dot">·</span>');
      return `<li class="rank will-reveal" style="--rest:${100 - 90 * t.pct / maxPct}%">
        <div class="r-num">${String(t.rank).padStart(2, "0")}</div>
        <div class="r-body">
          <div class="r-tag">${t.region_name}<span class="dot">·</span>${t.era_name}</div>
          <h3 class="r-head">${t.headline}</h3>
          <p class="r-scene">${t.scene}</p>
          <div class="r-mini">${mini}</div>
        </div>
        <div class="r-pct"><span class="pn">${t.pct.toFixed(1)}%</span><span class="pl">of all humans</span></div>
        <div class="r-bar"><i></i></div>
      </li>`;
    }).join("");

    // light the bars when each row enters
    const obs = new IntersectionObserver((ents) => {
      ents.forEach(e => { if (e.isIntersecting) e.target.classList.add("lit"); });
    }, { threshold: 0.3 });
    $$(".rank", host).forEach(el => obs.observe(el));
  }

  /* =====================================================================
     Cast the lot — weighted random life
     ===================================================================== */
  function initLot(model) {
    const btn = $("#castBtn");
    const tally = { total: 0, buckets: {} };
    const BUCKETS = {
      forager: "Foragers", farmer: "Farmers", herder: "Herders & nomads",
      artisan: "Artisans & laborers", laborer: "Artisans & laborers",
      laborer_slave: "Artisans & laborers", industrial_worker: "Artisans & laborers",
      services: "Town & trade", merchant: "Town & trade",
      soldier: "Soldiers", clergy: "Clergy & scribes", scribe_priest: "Clergy & scribes",
      elite: "Nobility & elite",
    };

    btn.addEventListener("click", () => {
      btn.classList.add("rolling");
      // brief shuffle for tactility
      let flips = 0;
      const shuffle = setInterval(() => {
        flashCard(model, draw(model));
        if (++flips > 6) {
          clearInterval(shuffle);
          const life = draw(model);
          renderLife(model, life);
          tally.total++;
          const b = BUCKETS[life.cls] || "Other";
          tally.buckets[b] = (tally.buckets[b] || 0) + 1;
          renderTally(tally);
          btn.classList.remove("rolling");
          btn.textContent = "Cast again";
        }
      }, 70);
    });
  }

  function draw(model) {
    const era = weighted(model.eras, e => e.pct);
    const region = weightedEntries(era.region_shares);
    const cls = weightedEntries(era.class_dist);
    // pick a birth year within the era, weighted toward higher population
    const pts = model.timeline.filter(f => f.year >= era.start && f.year < era.end);
    let year;
    if (pts.length) {
      const f = weighted(pts, p => p.pop);
      year = f.year + Math.floor((Math.random() - 0.5) * 60);
    } else year = Math.round((era.start + era.end) / 2);
    return { era, region, cls, year };
  }

  function weighted(arr, w) {
    const tot = arr.reduce((s, x) => s + w(x), 0);
    let r = Math.random() * tot;
    for (const x of arr) { r -= w(x); if (r <= 0) return x; }
    return arr[arr.length - 1];
  }
  function weightedEntries(obj) {
    const arr = Object.entries(obj);
    const tot = arr.reduce((s, [, v]) => s + v, 0);
    let r = Math.random() * tot;
    for (const [k, v] of arr) { r -= v; if (r <= 0) return k; }
    return arr[arr.length - 1][0];
  }

  const CLASS_NOUN = {
    forager: "a hunter-gatherer", farmer: "a farmer", herder: "a herder",
    artisan: "an artisan", laborer: "a landless laborer",
    laborer_slave: "an unfree laborer", merchant: "a trader",
    soldier: "a soldier", clergy: "a cleric", scribe_priest: "a scribe",
    elite: "one of the noble few", industrial_worker: "a factory worker",
    services: "a town worker",
  };

  function composeScene(model, era, regionId, cls) {
    const ep = model.era_profile[era.id], rp = model.region_profile[regionId];
    if (cls === "forager")
      return `You live in a small band in ${rp.place}, ${ep.years}. Your world is ${ep.world.replace(/^the /, "")}: ${ep.tech}. You know every plant and animal within a day's walk.`;
    if (cls === "farmer" || cls === "herder")
      return `Your life is ${rp.scene}: ${rp.crop}. ${cap(ep.world)} surrounds you, and almost everyone you will ever meet works the land, as their parents did.`;
    return `You are ${CLASS_NOUN[cls] || "a worker"} in ${rp.place}, ${ep.years}. Beyond your door, ${rp.scene} stretches to the horizon — and almost everyone around you farms it.`;
  }
  const cap = s => s.charAt(0).toUpperCase() + s.slice(1);

  function renderLife(model, life) {
    const { era, region, cls, year } = life;
    const rp = model.region_profile[region];
    const L = era.life;
    const regionName = model.regions.find(r => r.id === region).name;
    const share = era.region_shares[region] * (era.class_dist[cls] || 0);
    const count = model.meta.total_ever * (era.pct / 100) * share;

    $("#lcEmpty").hidden = true;
    const c = $("#lcContent"); c.hidden = false;
    // re-trigger entrance animation
    c.style.animation = "none"; void c.offsetWidth; c.style.animation = "";

    $("#lcEyebrow").textContent = `${regionName} · ${era.name} · born ${yearLabel(year)}`;
    $("#lcTitle").innerHTML = `You are <em>${CLASS_NOUN[cls] || "a worker"}</em>.`;
    $("#lcScene").textContent = composeScene(model, era, region, cls);
    $("#lcStats").innerHTML = [
      ["Born", yearLabel(year)],
      ["Place", rp.place.replace(/^the /, "")],
      ["Children lost", Math.round(L.child_mortality * 100) + "%"],
      ["Life expectancy", "~" + L.life_exp + " yrs"],
      ["Could read", L.literacy < 0.01 ? "almost no one" : Math.round(L.literacy * 100) + "%"],
    ].map(([k, v]) => `<div class="ls"><dt>${k}</dt><dd>${v}</dd></div>`).join("");
    $("#lcCoda").textContent =
      `Roughly ${humanBig(count)} people were born into much the same life — one of them, now, is you.`;
  }

  // lightweight flicker during the shuffle
  function flashCard(model, life) {
    const regionName = model.regions.find(r => r.id === life.region).name;
    $("#lcEmpty").hidden = true;
    const c = $("#lcContent"); c.hidden = false;
    $("#lcEyebrow").textContent = `${regionName} · ${life.era.name}`;
    $("#lcTitle").innerHTML = `You are <em>${CLASS_NOUN[life.cls] || "a worker"}</em>.`;
  }

  function renderTally(tally) {
    const box = $("#tally"); box.hidden = false;
    $("#tallyN").textContent = tally.total;
    const order = ["Foragers", "Farmers", "Herders & nomads", "Artisans & laborers",
      "Town & trade", "Soldiers", "Clergy & scribes", "Nobility & elite", "Other"];
    const max = Math.max(...Object.values(tally.buckets), 1);
    $("#tallyBars").innerHTML = order.filter(k => tally.buckets[k]).map(k => {
      const n = tally.buckets[k];
      return `<div class="tb"><span>${k}</span>
        <span class="tbar"><i style="width:${100 * n / max}%"></i></span>
        <span class="tn">${n}</span></div>`;
    }).join("");
  }

  /* =====================================================================
     Shape of a life
     ===================================================================== */
  function initLifeGrid(model) {
    const H = model.headline;
    const cards = [
      { fig: Math.round(H.pct_farmer_or_forager) + "<em>%</em>", h: "Worked for food",
        p: "Across all of history, four in five people farmed, foraged, or herded. Idle hands were a luxury almost no one had." },
      { fig: "~45<em>%</em>", h: "Children buried",
        p: "For most of the past, nearly half of all children died before the age of five. Grief was a constant, expected companion." },
      { fig: "~30<em>yrs</em>", h: "Life expectancy",
        p: "Life expectancy at birth hovered around thirty — dragged down by those lost infants. Survive childhood, and you might see sixty." },
      { fig: "&lt;10<em>%</em>", h: "Could read",
        p: "Writing existed for five thousand years as the tool of a tiny elite. The overwhelming majority never read a single word." },
    ];
    $("#lifeGrid").innerHTML = cards.map(c =>
      `<div class="lf will-reveal"><div class="lf-fig">${c.fig}</div><h4>${c.h}</h4><p>${c.p}</p></div>`).join("");
  }

  /* =====================================================================
     Sources
     ===================================================================== */
  function initSources(model) {
    $("#sources").innerHTML = model.sources.map(s =>
      `<li><span class="s-label">${s.label}</span>
        <span class="s-cite">${s.cite} — <a href="${s.url}" target="_blank" rel="noopener">source ↗</a></span>
        <span class="s-note">${s.note}</span></li>`).join("");
  }

  /* =====================================================================
     Scroll reveals
     ===================================================================== */
  function initReveals() {
    const obs = new IntersectionObserver((ents, o) => {
      ents.forEach(e => {
        if (!e.isIntersecting) return;
        e.target.classList.add("in-view");
        e.target.classList.remove("will-reveal");
        o.unobserve(e.target);
      });
    }, { threshold: 0.12, rootMargin: "0px 0px -8% 0px" });
    $$(".band h2, .band .body, .will-reveal, .bignum, .stat-strip, .chart-figure")
      .forEach(el => { el.classList.add("will-reveal"); obs.observe(el); });
  }

  /* =====================================================================
     Hero starfield — faint drifting "deep time" motes
     ===================================================================== */
  function heroStarfield() {
    const cv = $("#heroCanvas");
    if (!cv) return;
    const ctx = cv.getContext("2d");
    let w, h, stars, raf;
    const reduce = matchMedia("(prefers-reduced-motion:reduce)").matches;
    function size() {
      const r = cv.parentElement.getBoundingClientRect();
      w = cv.width = r.width * devicePixelRatio;
      h = cv.height = r.height * devicePixelRatio;
      const n = Math.min(150, Math.floor(r.width * r.height / 9000));
      stars = Array.from({ length: n }, () => ({
        x: Math.random() * w, y: Math.random() * h,
        r: Math.random() * 1.4 * devicePixelRatio + 0.3,
        a: Math.random() * 0.5 + 0.1,
        vy: (Math.random() * 0.12 + 0.02) * devicePixelRatio,
        tw: Math.random() * Math.PI * 2,
      }));
    }
    function frame() {
      ctx.clearRect(0, 0, w, h);
      for (const s of stars) {
        s.y += s.vy; s.tw += 0.02;
        if (s.y > h) s.y = 0;
        const a = s.a * (0.6 + 0.4 * Math.sin(s.tw));
        ctx.beginPath();
        ctx.fillStyle = `rgba(224,176,108,${a})`;
        ctx.arc(s.x, s.y, s.r, 0, Math.PI * 2); ctx.fill();
      }
      raf = requestAnimationFrame(frame);
    }
    size();
    if (reduce) { frame(); cancelAnimationFrame(raf); }
    else frame();
    addEventListener("resize", () => { cancelAnimationFrame(raf); size(); if (!reduce) frame(); });
  }

})();
