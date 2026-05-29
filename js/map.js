/* =========================================================================
   map.js — the deep-time atlas.
   A real Natural Earth basemap (geoNaturalEarth1) whose regions are shaded
   by their share of living humanity, scrubbable across 12,000 years.
   Exposes window.Atlas.init(model, world, els).
   ========================================================================= */
(function () {
  "use strict";

  const VB_W = 960, VB_H = 480;

  const Atlas = {
    init(model, world, els) {
      this.model = model;
      this.frames = model.timeline;             // [{year,pop,shares,cum_pct,era}]
      this.regions = model.regions;             // [{id,name,color}]
      this.colorOf = Object.fromEntries(model.regions.map(r => [r.id, r.color]));
      this.nameOf = Object.fromEntries(model.regions.map(r => [r.id, r.name]));
      this.eraName = Object.fromEntries(model.eras.map(e => [e.id, e.name]));
      this.els = els;
      this.idx = 0;
      this.playing = false;

      this._drawMap(world);
      this._buildTicks();
      this._buildLegend();
      this._wire();
      this.setFrame(0);
    },

    _drawMap(world) {
      const svg = d3.select(this.els.map)
        .attr("viewBox", `0 0 ${VB_W} ${VB_H}`)
        .attr("preserveAspectRatio", "xMidYMid meet");
      svg.selectAll("*").remove();

      const projection = d3.geoNaturalEarth1()
        .fitExtent([[8, 8], [VB_W - 8, VB_H - 8]], { type: "Sphere" });
      const path = d3.geoPath(projection);

      // ocean sphere + graticule for the cartographic feel
      svg.append("path").attr("class", "sphere").attr("d", path({ type: "Sphere" }));
      svg.append("path").attr("class", "graticule")
        .attr("d", path(d3.geoGraticule10()));

      const tip = this.els.tip;
      const self = this;
      this.countries = svg.append("g").selectAll("path")
        .data(world.features)
        .join("path")
        .attr("class", "country")
        .attr("d", path)
        .attr("fill", d => self.colorOf[d.properties.region] || "#333")
        .attr("data-region", d => d.properties.region)
        .on("mousemove", function (ev, d) {
          const rid = d.properties.region;
          const fr = self.frames[self.idx];
          const share = (fr.shares[rid] || 0) * 100;
          tip.hidden = false;
          tip.innerHTML = `<b>${self.nameOf[rid]}</b> · ${share.toFixed(1)}% of humanity` +
            `<br>${d.properties.name} · ${self._yearLabel(fr.year)}`;
          const r = self.els.map.getBoundingClientRect();
          tip.style.left = (ev.clientX - r.left) + "px";
          tip.style.top = (ev.clientY - r.top) + "px";
        })
        .on("mouseleave", () => { tip.hidden = true; });
    },

    _buildTicks() {
      const marks = [-10000, -3000, -1000, 1, 1000, 1500, 1800, 1900, 2000];
      const host = this.els.ticks;
      host.innerHTML = "";
      const n = this.frames.length - 1;
      marks.forEach(y => {
        // nearest frame index for this year
        let bi = 0, bd = Infinity;
        this.frames.forEach((f, i) => { const d = Math.abs(f.year - y); if (d < bd) { bd = d; bi = i; } });
        const span = document.createElement("span");
        span.style.left = (100 * bi / n) + "%";
        span.textContent = this._yearLabel(y, true);
        host.appendChild(span);
      });
    },

    _buildLegend() {
      const host = this.els.legend;
      host.innerHTML = "";
      // order legend by all-era totals if available
      const order = this.model.region_totals
        ? Object.keys(this.model.region_totals) : this.regions.map(r => r.id);
      order.forEach(id => {
        const li = document.createElement("div");
        li.className = "li";
        li.innerHTML = `<span class="sw" style="background:${this.colorOf[id]}"></span>${this.nameOf[id]}`;
        host.appendChild(li);
      });
    },

    _wire() {
      const slider = this.els.slider;
      slider.max = this.frames.length - 1;
      slider.addEventListener("input", () => { this.stop(); this.setFrame(+slider.value); });
      this.els.play.addEventListener("click", () => this.toggle());
    },

    setFrame(i) {
      i = Math.max(0, Math.min(this.frames.length - 1, i));
      this.idx = i;
      const fr = this.frames[i];

      // per-frame relative shading: brightest = the leading region that year
      const maxShare = Math.max(...Object.values(fr.shares));
      this.countries.attr("opacity", d => {
        const s = fr.shares[d.properties.region] || 0;
        return 0.16 + 0.84 * Math.pow(s / maxShare, 0.7);
      });

      // slider position + fill
      const pct = 100 * i / (this.frames.length - 1);
      this.els.slider.value = i;
      this.els.slider.style.setProperty("--fill", pct + "%");

      this._updateReadout(fr);
    },

    _updateReadout(fr) {
      const e = this.els;
      e.year.textContent = this._yearLabel(fr.year);
      e.era.textContent = this.eraName[fr.era] || "";
      e.pop.textContent = this._popLabel(fr.pop);
      e.born.textContent = fr.cum_pct.toFixed(1) + "%";
      e.work.textContent = fr.work || "farmers";

      // top-3 regions leaderboard for this year
      const ranked = Object.entries(fr.shares).sort((a, b) => b[1] - a[1]).slice(0, 3);
      e.leader.innerHTML = ranked.map(([id, s]) =>
        `<div class="lr"><span class="sw" style="background:${this.colorOf[id]}"></span>` +
        `${this.nameOf[id]}<b>${(s * 100).toFixed(0)}%</b></div>`).join("");
    },

    toggle() { this.playing ? this.stop() : this.play(); },
    play() {
      this.playing = true;
      this.els.play.classList.add("playing");
      this.els.play.querySelector(".play-icon").textContent = "❙❙";
      this.els.play.querySelector(".play-label").textContent = "Pause";
      if (this.idx >= this.frames.length - 1) this.setFrame(0);
      const step = () => {
        if (!this.playing) return;
        if (this.idx >= this.frames.length - 1) { this.stop(); return; }
        this.setFrame(this.idx + 1);
        this._timer = setTimeout(step, this.idx > this.frames.length - 14 ? 150 : 95);
      };
      step();
    },
    stop() {
      this.playing = false;
      clearTimeout(this._timer);
      this.els.play.classList.remove("playing");
      this.els.play.querySelector(".play-icon").textContent = "▶";
      this.els.play.querySelector(".play-label").textContent = "Play through history";
    },

    _yearLabel(y, short) {
      if (y < 0) return short ? (Math.abs(y) / 1000 >= 1 ? (Math.abs(y) / 1000) + "k BCE" : Math.abs(y) + " BCE")
        : Math.abs(y).toLocaleString() + " BCE";
      if (y === 0 || y === 1) return "1 CE";
      return short ? (y >= 1000 ? y : y + "") : y + " CE";
    },
    _popLabel(p) {
      if (p >= 1e9) return (p / 1e9).toFixed(2) + " billion";
      if (p >= 1e6) return (p / 1e6).toFixed(0) + " million";
      return Math.round(p).toLocaleString();
    },
  };

  window.Atlas = Atlas;
})();
