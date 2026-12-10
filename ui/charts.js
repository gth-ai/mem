"use strict";
// Graphes du hub : barres classées, colonnes empilées, infobulle commune, vue tableau.
// Tout est construit en nœuds (jamais de HTML injecté) ; les couleurs viennent des variables CSS.

// Langue de l'interface : celle de la page (`<html lang>`), fixée par `mem ui` selon la configuration du hub.
const LANG = document.documentElement.lang === "en" ? "en" : "fr";
const LOCALE = LANG === "en" ? "en-CA" : "fr-CA";
const t = (fr, en) => (LANG === "en" ? en : fr);
(function translatePage() {           // textes fixes de index.html : attributs data-en, data-en-placeholder, data-en-title, data-en-aria-label
  if (LANG !== "en") return;
  for (const el of document.querySelectorAll("[data-en]")) el.textContent = el.dataset.en;
  for (const [attr, key] of [["placeholder", "enPlaceholder"], ["title", "enTitle"], ["aria-label", "enAriaLabel"]])
    for (const el of document.querySelectorAll("[data-en-" + attr + "]")) el.setAttribute(attr, el.dataset[key]);
})();

const SVG_NS = "http://www.w3.org/2000/svg";

function svgEl(tag, attrs, ...kids) {
  const el = document.createElementNS(SVG_NS, tag);
  for (const [k, v] of Object.entries(attrs || {})) if (v !== null && v !== undefined && v !== false) el.setAttribute(k, v);
  for (const kid of kids.flat()) if (kid !== null && kid !== undefined && kid !== false) el.append(kid.nodeType ? kid : document.createTextNode(String(kid)));
  return el;
}

function htmlEl(tag, cls, text) {
  const el = document.createElement(tag);
  if (cls) el.className = cls;
  if (text !== undefined && text !== null) el.textContent = String(text);
  return el;
}

const fmt = n => Number(n).toLocaleString(LOCALE);

// ───────── infobulle (une seule, partagée) ─────────

const Tip = {
  el: null,
  show(head, rows, total, x, y) {
    const box = this.el || (this.el = document.getElementById("tip"));
    box.replaceChildren();
    if (head) box.append(htmlEl("div", "th", head));
    for (const r of rows) {
      const row = htmlEl("div", "tr");
      const key = htmlEl("i", r.key || "");
      const val = htmlEl("b", null, r.value);
      row.append(key, htmlEl("span", null, r.label), val);
      box.append(row);
    }
    if (total) { const row = htmlEl("div", "tr tt"); row.append(htmlEl("span", null, total.label), htmlEl("b", null, total.value)); box.append(row); }
    box.hidden = false;
    const w = box.offsetWidth, hgt = box.offsetHeight;
    let left = x + 14, top = y + 14;
    if (left + w > window.innerWidth - 8) left = x - w - 14;
    if (top + hgt > window.innerHeight - 8) top = y - hgt - 14;
    box.style.left = Math.max(8, left) + "px";
    box.style.top = Math.max(8, top) + "px";
  },
  hide() { if (this.el) this.el.hidden = true; }
};

function bindTip(node, make) {
  node.addEventListener("pointermove", e => { const d = make(); Tip.show(d.head, d.rows, d.total, e.clientX, e.clientY); });
  node.addEventListener("pointerleave", () => Tip.hide());
  node.addEventListener("focus", () => { const d = make(), r = node.getBoundingClientRect(); Tip.show(d.head, d.rows, d.total, r.left + r.width / 2, r.top); });
  node.addEventListener("blur", () => Tip.hide());
}

// ───────── carte de graphe : titre, sous-titre, bascule graphe / tableau ─────────

function chartCard(box, opts) {
  box.replaceChildren();
  const head = htmlEl("div", "charthead");
  const titles = htmlEl("div");
  titles.append(htmlEl("h3", null, opts.title));
  if (opts.subtitle) titles.append(htmlEl("p", null, opts.subtitle));
  head.append(titles);
  const body = htmlEl("div", "chartbody");
  box.append(head, body);
  let asTable = box.dataset.table === "1";
  const draw = () => {
    body.replaceChildren();
    if (opts.empty) { body.append(htmlEl("div", "chartempty", opts.empty)); return; }
    if (asTable) { const wrap = htmlEl("div", "tablebox"); wrap.append(opts.table()); body.append(wrap); }
    else opts.plot(body);
  };
  if (!opts.empty) {
    const toggle = htmlEl("button", "ghost", asTable ? t("Graphe", "Chart") : t("Tableau", "Table"));
    toggle.type = "button";
    toggle.setAttribute("aria-pressed", String(asTable));
    toggle.title = t("Afficher les chiffres en tableau", "Show the figures as a table");
    toggle.addEventListener("click", () => {
      asTable = !asTable; box.dataset.table = asTable ? "1" : "0";
      toggle.textContent = asTable ? t("Graphe", "Chart") : t("Tableau", "Table"); toggle.setAttribute("aria-pressed", String(asTable));
      draw();
    });
    head.append(toggle);
  }
  draw();
}

function dataTable(headers, rows) {
  const table = htmlEl("table", "datatable");
  const thead = htmlEl("thead"), tr = htmlEl("tr");
  headers.forEach((hd, i) => tr.append(htmlEl("th", i ? "n" : null, hd)));
  thead.append(tr);
  const tbody = htmlEl("tbody");
  for (const r of rows) {
    const row = htmlEl("tr");
    r.forEach((c, i) => row.append(htmlEl("td", i ? "n" : null, typeof c === "number" ? fmt(c) : c)));
    tbody.append(row);
  }
  table.append(thead, tbody);
  return table;
}

// ───────── barres horizontales classées (une teinte, valeur au bout) ─────────

function rankedBars(box, opts) {
  const rows = opts.rows.filter(r => r.value > 0);
  const max = Math.max(1, ...rows.map(r => r.value));
  const sum = rows.reduce((a, r) => a + r.value, 0);
  chartCard(box, {
    title: opts.title, subtitle: opts.subtitle,
    empty: rows.length ? null : (opts.emptyText || t("Rien à montrer pour l'instant.", "Nothing to show yet.")),
    table: () => dataTable([opts.labelHeader || t("Élément", "Item"), opts.valueHeader || t("Nombre", "Count")], rows.map(r => [r.full || r.label, r.value])),
    plot: body => {
      const grid = htmlEl("div", "hbars");
      for (const r of rows) {
        let lab;
        if (r.onClick) { lab = htmlEl("button", "lab", r.label); lab.type = "button"; lab.addEventListener("click", r.onClick); }
        else lab = htmlEl("span", "lab", r.label);
        lab.title = r.full || r.label;
        const track = htmlEl("div", "track");
        track.tabIndex = 0;
        track.setAttribute("role", "img");
        track.setAttribute("aria-label", (r.full || r.label) + " : " + fmt(r.value));
        const bar = htmlEl("div", "bar");
        bar.style.width = "calc((100% - 52px) * " + (r.value / max).toFixed(4) + ")";   // 52 px réservés au chiffre : les barres restent proportionnelles
        track.append(bar, htmlEl("span", "num", fmt(r.value)));
        bindTip(track, () => ({ head: r.full || r.label, rows: [{ key: "k1", label: opts.valueHeader || t("Nombre", "Count"), value: fmt(r.value) }]
          .concat(r.note ? [{ label: r.note, value: "" }] : []),
          total: opts.share === false ? null : { label: t("Part du total", "Share of total"), value: Math.round(100 * r.value / sum) + " %" } }));
        grid.append(lab, track);
      }
      body.append(grid);
    }
  });
}

// ───────── colonnes (empilées si plusieurs séries) ─────────

function niceTicks(v) {          // graduations rondes : pas de 1, 2 ou 5 (fois dix), cinq intervalles au plus
  v = Math.max(v, 4);
  const pow = Math.pow(10, Math.floor(Math.log10(v)));
  for (const step of [pow / 10, pow / 5, pow / 2, pow, 2 * pow, 5 * pow]) {
    if (step < 1) continue;
    const n = Math.ceil(v / step);
    if (n <= 5) return Array.from({ length: n + 1 }, (_, i) => i * step);
  }
  return [0, v];
}

function roundedTop(x, y, w, hgt, r) {
  r = Math.min(r, w / 2, hgt);
  return "M" + x + "," + (y + hgt) + "V" + (y + r) + "Q" + x + "," + y + " " + (x + r) + "," + y +
    "H" + (x + w - r) + "Q" + (x + w) + "," + y + " " + (x + w) + "," + (y + r) + "V" + (y + hgt) + "Z";
}

function columns(box, opts) {
  const cats = opts.cats, series = opts.series;
  const totals = cats.map(c => series.reduce((a, s) => a + (c.values[s.key] || 0), 0));
  const any = totals.some(t => t > 0);
  chartCard(box, {
    title: opts.title, subtitle: opts.subtitle,
    empty: any ? null : (opts.emptyText || t("Aucune donnée sur cette période.", "No data for this period.")),
    table: () => dataTable([opts.catHeader].concat(series.map(s => s.label), series.length > 1 ? ["Total"] : []),
      cats.map((c, i) => [c.long].concat(series.map(s => c.values[s.key] || 0), series.length > 1 ? [totals[i]] : [])).reverse()),
    plot: body => {
      if (series.length > 1) {
        const legend = htmlEl("div", "legend");
        for (const s of series) { const item = htmlEl("span"); item.append(htmlEl("i", s.cls.replace("s", "k")), document.createTextNode(s.label)); legend.append(item); }
        body.append(legend);
      }
      const W = Math.max(280, body.clientWidth), H = 210, m = { l: 30, r: 10, t: 16, b: 24 };
      const iw = W - m.l - m.r, ih = H - m.t - m.b;
      const ticks = niceTicks(Math.max(...totals)), ymax = ticks[ticks.length - 1];
      const y = v => m.t + ih - (v / ymax) * ih;
      const band = iw / cats.length, bw = Math.max(2, Math.min(24, band - 2));
      const plot = svgEl("svg", { class: "plot", viewBox: "0 0 " + W + " " + H, height: H, role: "group", "aria-label": opts.title });
      for (const v of ticks) {
        const yy = Math.round(y(v)) + 0.5;
        plot.append(svgEl("line", { class: v ? "grid" : "axis", x1: m.l, x2: W - m.r, y1: yy, y2: yy }),
          svgEl("text", { x: m.l - 6, y: yy + 3.5, "text-anchor": "end" }, fmt(v)));
      }
      const every = Math.max(1, Math.ceil(cats.length * 46 / iw));
      const peak = totals.indexOf(Math.max(...totals)), last = cats.length - 1;
      cats.forEach((c, i) => {
        const x = m.l + i * band + (band - bw) / 2;
        let acc = 0;
        const present = series.filter(s => (c.values[s.key] || 0) > 0);
        present.forEach((s, j) => {
          const v = c.values[s.key], y1 = y(acc + v), y0 = y(acc);
          const top = j === present.length - 1;
          const hgt = Math.max(1, y0 - y1 - (top ? 0 : 2));          // 2 px de surface entre deux segments
          const yy = y0 - hgt;
          plot.append(top ? svgEl("path", { class: s.cls, d: roundedTop(x, yy, bw, hgt, 4) })
                          : svgEl("rect", { class: s.cls, x: x, y: yy, width: bw, height: hgt }));
          acc += v;
        });
        if ((i === peak || i === last) && totals[i] > 0)             // étiquettes directes : le sommet et le dernier point
          plot.append(svgEl("text", { class: "val", x: x + bw / 2, y: y(totals[i]) - 5, "text-anchor": "middle" }, fmt(totals[i])));
        if ((cats.length - 1 - i) % every === 0)
          plot.append(svgEl("text", { x: m.l + i * band + band / 2, y: H - 7, "text-anchor": "middle" }, c.label));
        const hit = svgEl("rect", { class: "hit", x: m.l + i * band, y: m.t, width: band, height: ih, tabindex: 0, role: "img",
          "aria-label": c.long + " : " + series.map(s => s.label + " " + fmt(c.values[s.key] || 0)).join(", ") });
        bindTip(hit, () => ({ head: c.long,
          rows: series.map(s => ({ key: s.cls.replace("s", "k"), label: s.label, value: fmt(c.values[s.key] || 0) })),
          total: series.length > 1 ? { label: "Total", value: fmt(totals[i]) } : null }));
        plot.append(hit);
      });
      body.append(plot);
    }
  });
}

// ───────── réseau : nœuds et liens ─────────

function seeded(seed) {           // tirage reproductible : le même réseau se dessine toujours pareil
  let a = seed >>> 0;
  return () => { a = a + 0x6D2B79F5 | 0; let t = Math.imul(a ^ a >>> 15, 1 | a); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };
}

function forceLayout(nodes, links, ratio) {
  // Placement par forces (Fruchterman-Reingold) : les nœuds se repoussent, les liens rapprochent,
  // une légère gravité garde les groupes isolés dans le cadre. Renvoie des positions dans [0,1]².
  const n = nodes.length;
  if (!n) return [];
  const rnd = seeded(n * 7919 + links.length * 31);
  const W = Math.max(1, ratio), H = 1, k = 0.85 * Math.sqrt(W * H / n);
  const pos = nodes.map((nd, i) => { const a = i * 2.399963, r = 0.42 * Math.sqrt((i + 0.5) / n);
    return { x: W / 2 + r * W * Math.cos(a) + (rnd() - 0.5) * 0.01, y: H / 2 + r * H * Math.sin(a) + (rnd() - 0.5) * 0.01 }; });
  const index = new Map(nodes.map((nd, i) => [nd.id, i]));
  const E = links.map(l => [index.get(l.s), index.get(l.t), l.pull || 1]).filter(e => e[0] !== undefined && e[1] !== undefined);
  const iters = n > 150 ? 280 : 340;
  let temp = W / 6;
  const dx = new Float64Array(n), dy = new Float64Array(n);
  for (let it = 0; it < iters; it++) {
    dx.fill(0); dy.fill(0);
    for (let i = 0; i < n; i++) for (let j = i + 1; j < n; j++) {
      let ux = pos[i].x - pos[j].x, uy = pos[i].y - pos[j].y, d2 = ux * ux + uy * uy;
      if (d2 < 1e-9) { ux = (rnd() - 0.5) * 1e-3; uy = (rnd() - 0.5) * 1e-3; d2 = ux * ux + uy * uy; }
      const f = k * k * (nodes[i].mass || 1) * (nodes[j].mass || 1) / d2;
      dx[i] += ux * f; dy[i] += uy * f; dx[j] -= ux * f; dy[j] -= uy * f;
    }
    for (const [a, b, pull] of E) {
      const ux = pos[a].x - pos[b].x, uy = pos[a].y - pos[b].y, f = Math.sqrt(ux * ux + uy * uy) / k * pull;
      dx[a] -= ux * f; dy[a] -= uy * f; dx[b] += ux * f; dy[b] += uy * f;
    }
    for (let i = 0; i < n; i++) {
      dx[i] += (W / 2 - pos[i].x) * 0.22; dy[i] += (H / 2 - pos[i].y) * 0.22 * W;   // gravité, plus forte sur le petit côté
      const d = Math.sqrt(dx[i] * dx[i] + dy[i] * dy[i]) || 1e-9, step = Math.min(d, temp);
      pos[i].x += dx[i] / d * step; pos[i].y += dy[i] / d * step;
    }
    temp *= 0.985;
  }
  let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
  for (const p of pos) { x0 = Math.min(x0, p.x); x1 = Math.max(x1, p.x); y0 = Math.min(y0, p.y); y1 = Math.max(y1, p.y); }
  return pos.map(p => ({ x: x1 > x0 ? (p.x - x0) / (x1 - x0) : 0.5, y: y1 > y0 ? (p.y - y0) / (y1 - y0) : 0.5 }));
}

function network(box, opts) {
  const nodes = opts.nodes, links = opts.links;
  chartCard(box, {
    title: opts.title, subtitle: opts.subtitle,
    empty: nodes.length ? null : (opts.emptyText || t("Rien à relier pour l'instant.", "Nothing to connect yet.")),
    table: opts.table,
    plot: body => {
      if (opts.legend) {
        const legend = htmlEl("div", "legend");
        for (const l of opts.legend) { const item = htmlEl("span"); item.append(htmlEl("i", l.cls), document.createTextNode(l.label)); legend.append(item); }
        body.append(legend);
      }
      const W = Math.max(280, body.clientWidth), H = opts.height || 460, pad = 30;
      const plot = svgEl("svg", { class: "plot net", viewBox: "0 0 " + W + " " + H, height: H, role: "group", "aria-label": opts.title });
      // les points sans aucun lien vont dans une colonne à part : ils ne déforment pas le réseau et se comptent d'un coup d'œil
      const tied = new Set();
      for (const l of links) { tied.add(l.s); tied.add(l.t); }
      const all = nodes.map((nd, i) => i);
      const aside = opts.isolatedAside ? all.filter(i => !tied.has(nodes[i].id)) : [];
      const core = opts.isolatedAside ? all.filter(i => tied.has(nodes[i].id)) : all;
      const pts = nodes.map(nd => ({ x: 0, y: 0, r: nd.r, right: false, aside: false }));
      let x0 = pad, asideLabels = true;
      if (aside.length) {
        const rowH = 22, top = pad + 14, rows = Math.max(1, Math.floor((H - top - pad / 2) / rowH));
        const cols = Math.ceil(aside.length / rows), room = core.length ? (W - 2 * pad) * 0.42 : W - 2 * pad;
        let colW = opts.asideCompact ? 20 : 210;
        if (opts.asideCompact) asideLabels = false;
        else if (cols * colW > room) { colW = Math.max(22, Math.floor(room / cols)); asideLabels = colW >= 150; }
        aside.forEach((i, n) => { pts[i].x = pad + Math.floor(n / rows) * colW + 6; pts[i].y = top + (n % rows) * rowH + 6; pts[i].aside = true; });
        if (core.length) x0 = pad + cols * colW + 24;
        plot.append(svgEl("text", { class: "cap", x: pad, y: pad - 6 }, opts.isolatedLabel || t("Sans lien", "Unlinked")));
      }
      if (core.length) {
        if (!box._lay || box._lay.key !== opts.key) box._lay = { key: opts.key,
          pos: forceLayout(core.map(i => nodes[i]), links, (W - pad - x0) / (H - 2 * pad)) };
        box._lay.pos.forEach((p, n) => { const q = pts[core[n]]; q.x = x0 + p.x * (W - pad - x0); q.y = pad + p.y * (H - 2 * pad); });
        for (let pass = 0; pass < 10; pass++)                        // deux points ne se recouvrent pas : 2 px d'écart au moins
          for (let a = 0; a < core.length; a++) for (let b = a + 1; b < core.length; b++) {
            const p = pts[core[a]], q = pts[core[b]], ux = q.x - p.x, uy = q.y - p.y, d = Math.sqrt(ux * ux + uy * uy) || 0.01, min = p.r + q.r + 2;
            if (d < min) { const push = (min - d) / 2; p.x -= ux / d * push; p.y -= uy / d * push; q.x += ux / d * push; q.y += uy / d * push; }
          }
        for (const i of core) { const p = pts[i]; p.x = Math.min(W - pad / 2, Math.max(x0 - pad / 2, p.x)); p.y = Math.min(H - pad / 2, Math.max(pad / 2, p.y)); p.right = p.x > x0 + (W - x0) * 0.66; }
      }
      // noms : les plus importants d'abord ; un nom qui en chevaucherait un autre attend le survol
      const shown = new Set(), boxes = [];
      const index = new Map(nodes.map((nd, i) => [nd.id, i]));
      const caps = svgEl("g");
      if (opts.group && core.length) {                               // chaque groupe de points reliés porte le nom de ce qu'il a en commun
        const root = new Map(core.map(i => [i, i]));
        const find = i => { while (root.get(i) !== i) { root.set(i, root.get(root.get(i))); i = root.get(i); } return i; };
        for (const l of links) { const a = index.get(l.s), b = index.get(l.t); if (root.has(a) && root.has(b)) root.set(find(a), find(b)); }
        const comps = new Map();
        for (const i of core) { const r = find(i); if (!comps.has(r)) comps.set(r, []); comps.get(r).push(i); }
        for (const members of [...comps.values()].sort((a, b) => b.length - a.length)) {
          const names = new Set(members.map(i => opts.group(nodes[i])));
          if (names.size !== 1) continue;
          const text = [...names][0], w = text.length * 6.7;
          const cx = Math.min(W - pad / 2 - w / 2, Math.max(x0 - pad / 2 + w / 2, members.reduce((a, i) => a + pts[i].x, 0) / members.length));
          const cy = Math.max(12, Math.min(...members.map(i => pts[i].y - pts[i].r)) - 9);
          const bx = { x1: cx - w / 2 - 3, x2: cx + w / 2 + 3, y1: cy - 11, y2: cy + 4 };
          if (boxes.some(o => bx.x1 < o.x2 && bx.x2 > o.x1 && bx.y1 < o.y2 && bx.y2 > o.y1)) continue;
          boxes.push(bx);
          caps.append(svgEl("text", { class: "cap", x: cx.toFixed(1), y: cy.toFixed(1), "text-anchor": "middle" }, text));
        }
      }
      const order = all.filter(i => nodes[i].label && (pts[i].aside ? asideLabels : nodes[i].show))
        .sort((a, b) => (pts[b].aside - pts[a].aside) || ((nodes[b].strong ? 1 : 0) - (nodes[a].strong ? 1 : 0)) || (nodes[b].r - nodes[a].r));
      for (const i of order) {
        const p = pts[i], w = nodes[i].label.length * (nodes[i].strong ? 6.9 : 6.3), xa = p.right ? p.x - p.r - 5 - w : p.x + p.r + 5;
        const bx = { x1: xa - 3, x2: xa + w + 3, y1: p.y - 8, y2: p.y + 8 };
        if (boxes.some(o => bx.x1 < o.x2 && bx.x2 > o.x1 && bx.y1 < o.y2 && bx.y2 > o.y1)) continue;
        boxes.push(bx); shown.add(i);
      }
      const gl = svgEl("g"), gn = svgEl("g"), gt = svgEl("g");   // liens, puis points, puis noms : un nom n'est jamais caché par un point
      const near = nodes.map(() => ({ nodes: new Set(), lines: [] }));
      for (const l of links) {
        const a = index.get(l.s), b = index.get(l.t);
        if (a === undefined || b === undefined) continue;
        const line = svgEl("line", { class: "lk " + (l.cls || ""), x1: pts[a].x.toFixed(1), y1: pts[a].y.toFixed(1), x2: pts[b].x.toFixed(1), y2: pts[b].y.toFixed(1), "stroke-width": l.w || 1 });
        gl.append(line);
        near[a].nodes.add(b); near[b].nodes.add(a); near[a].lines.push(line); near[b].lines.push(line);
      }
      const els = nodes.map((nd, i) => {
        const p = pts[i];
        const g = svgEl("g", { class: "nd", tabindex: 0, role: nd.onClick ? "button" : "img", "aria-label": nd.aria || nd.label });
        g.append(svgEl("circle", { class: nd.cls, cx: p.x.toFixed(1), cy: p.y.toFixed(1), r: nd.r }));
        g._label = nd.label ? svgEl("text", { class: "lb " + (shown.has(i) ? "" : "hid ") + (nd.strong ? "val" : ""), x: (p.right ? p.x - nd.r - 5 : p.x + nd.r + 5).toFixed(1), y: (p.y + 3.5).toFixed(1),
          "text-anchor": p.right ? "end" : "start" }, nd.label) : null;
        if (g._label) gt.append(g._label);
        if (nd.onClick) {
          g.dataset.click = "1";
          g.addEventListener("click", nd.onClick);
          g.addEventListener("keydown", e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); nd.onClick(); } });
        }
        if (nd.tip) bindTip(g, nd.tip);
        return g;
      });
      els.forEach((g, i) => {                                         // survol : le point, ses voisins et leurs liens ressortent
        const group = () => [g].concat([...near[i].nodes].map(j => els[j]));
        const on = () => { plot.classList.add("focus");
          for (const e of group()) { e.classList.add("on"); if (e._label) e._label.classList.add("on"); }
          if (g._label) { g._label.classList.add("me"); gt.append(g._label); }
          for (const l of near[i].lines) l.classList.add("on"); };
        const off = () => { plot.classList.remove("focus");
          for (const e of group()) { e.classList.remove("on"); if (e._label) e._label.classList.remove("on"); }
          if (g._label) g._label.classList.remove("me");
          for (const l of near[i].lines) l.classList.remove("on"); };
        g.addEventListener("pointerenter", on); g.addEventListener("pointerleave", off);
        g.addEventListener("focus", on); g.addEventListener("blur", off);
        gn.append(g);
      });
      plot.append(gl, gn, caps, gt);
      body.append(plot);
    }
  });
}

window.HubCharts = { rankedBars, columns, network, dataTable, fmt };
