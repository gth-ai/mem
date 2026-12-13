"use strict";
// Interface locale du hub de mémoire partagée. Lecture seule : tout vient de `mem ui`.

const state = { overview: null, store: "tous", mem: null, query: "", results: null,
                days: 14, agent: "tous", sessions: null, open: {}, home: "", stats: null, statDays: 30,
                net: null, netDays: 30, netStore: "tous" };
const $ = (sel, el) => (el || document).querySelector(sel);

function h(tag, attrs, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "class") el.className = v;
    else if (k === "text") el.textContent = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const kid of kids.flat()) {
    if (kid === null || kid === undefined || kid === false) continue;
    el.append(kid.nodeType ? kid : document.createTextNode(String(kid)));
  }
  return el;
}

async function api(path, params) {
  const url = new URL(path, location.origin);
  for (const [k, v] of Object.entries(params || {})) url.searchParams.set(k, v);
  const r = await fetch(url, { cache: "no-store" });
  if (!r.ok) throw new Error(t("Lecture impossible (", "Cannot read (") + r.status + ")");
  return r.json();
}

function tilde(p) { return state.home && p && p.startsWith(state.home) ? "~" + p.slice(state.home.length) : (p || ""); }

function ago(ts) {
  if (!ts) return t("jamais", "never");
  const s = Date.now() / 1000 - ts;
  if (s < 90) return t("à l'instant", "just now");
  if (s < 3600) return t("il y a " + Math.round(s / 60) + " min", Math.round(s / 60) + " min ago");
  if (s < 86400) return t("il y a " + Math.round(s / 3600) + " h", Math.round(s / 3600) + " h ago");
  if (s < 2 * 86400) return t("hier", "yesterday");
  if (s < 30 * 86400) return t("il y a " + Math.round(s / 86400) + " j", Math.round(s / 86400) + " days ago");
  return new Date(ts * 1000).toLocaleDateString(LOCALE, { year: "numeric", month: "short", day: "numeric" });
}

let toastTimer = 0;
function toast(msg) {
  const box = $("#toast");
  box.textContent = msg; box.hidden = false;
  clearTimeout(toastTimer); toastTimer = setTimeout(() => { box.hidden = true; }, 1800);
}
async function copy(text, what) {
  try { await navigator.clipboard.writeText(text); toast((what || t("Texte", "Text")) + t(" copié", " copied")); }
  catch (e) { toast(t("Copie impossible", "Copy failed")); }
}
function copyButton(text, what) {
  return h("button", { class: "ghost", type: "button", onclick: () => copy(text, what) }, t("Copier", "Copy"));
}

// ───────── rendu Markdown, construit en nœuds (jamais de HTML injecté) ─────────

function inline(text, parent) {
  const re = /(`[^`]+`)|(\*\*(?:`[^`]*`|[^*])+\*\*)|(\[\[[^\]]+\]\])|(\[[^\]]+\]\([^)\s]+\))/g;
  let last = 0, m;
  while ((m = re.exec(text))) {
    if (m.index > last) parent.append(text.slice(last, m.index));
    const tok = m[0];
    if (m[1]) parent.append(h("code", { text: tok.slice(1, -1) }));
    else if (m[2]) parent.append(inline(tok.slice(2, -2), h("strong")));
    else if (m[3]) parent.append(wikilink(tok.slice(2, -2)));
    else {
      const mm = /^\[([^\]]+)\]\(([^)\s]+)\)$/.exec(tok);
      if (/^https?:\/\//i.test(mm[2])) parent.append(h("a", { href: mm[2], target: "_blank", rel: "noopener noreferrer", text: mm[1] }));
      else if (/\.md$/i.test(mm[2])) parent.append(wikilink(mm[2].replace(/^.*\//, "").replace(/\.md$/i, ""), mm[1]));
      else parent.append(mm[1]);
    }
    last = m.index + tok.length;
  }
  if (last < text.length) parent.append(text.slice(last));
  return parent;
}

function wikilink(name, label) {
  const target = findByStem(name);
  if (!target) return document.createTextNode(label || name);
  return h("button", { class: "wikilink", type: "button", title: t("Ouvrir cette mémoire", "Open this memory"), onclick: () => openMemory(target.path) }, label || name);
}

function findByStem(name) {
  if (!state.overview) return null;
  const key = name.trim().toLowerCase();
  let near = null, any = null;
  for (const s of state.overview.stores) for (const m of s.memories) {
    if (m.stem.toLowerCase() !== key) continue;
    if (state.mem && s.memories.some(x => x.path === state.mem)) near = near || m;
    any = any || m;
  }
  return near || any;
}

function stripFrontmatter(text) {
  if (!text.startsWith("---")) return text;
  const end = text.indexOf("\n---", 3);
  return end === -1 ? text : text.slice(end + 4).replace(/^\n+/, "");
}

function markdown(text) {
  const root = h("div", { class: "md" });
  const lines = text.replace(/\r/g, "").replace(/<!--[\s\S]*?-->/g, "").split("\n");
  let i = 0, para = [], list = null;
  const flush = () => { if (para.length) { root.append(inline(para.join(" "), h("p"))); para = []; } };
  const endList = () => { list = null; };
  while (i < lines.length) {
    const line = lines[i];
    if (/^\s*```/.test(line)) {
      flush(); endList();
      const buf = []; i++;
      while (i < lines.length && !/^\s*```/.test(lines[i])) buf.push(lines[i++]);
      i++;
      root.append(h("pre", {}, h("code", { text: buf.join("\n") })));
      continue;
    }
    let m;
    if ((m = /^(#{1,6})\s+(.*)$/.exec(line))) {
      flush(); endList();
      root.append(inline(m[2].replace(/\s+#+\s*$/, ""), h("h" + Math.min(m[1].length + 1, 5))));
    } else if (/^\s*([-*_])(\s*\1){2,}\s*$/.test(line)) {
      flush(); endList(); root.append(h("hr"));
    } else if ((m = /^(\s*)([-*+]|\d+[.)])\s+(.*)$/.exec(line))) {
      flush();
      const ordered = /\d/.test(m[2]);
      if (!list || list.dataset.o !== String(ordered)) { list = h(ordered ? "ol" : "ul", { "data-o": String(ordered) }); root.append(list); }
      const depth = Math.min(Math.floor(m[1].replace(/\t/g, "  ").length / 2), 3);
      list.append(inline(m[3], h("li", { class: depth ? "i" + depth : null })));
    } else if (/^\s*>/.test(line)) {
      flush(); endList();
      const buf = [];
      while (i < lines.length && /^\s*>/.test(lines[i])) buf.push(lines[i++].replace(/^\s*>\s?/, ""));
      root.append(inline(buf.join(" "), h("blockquote")));
      continue;
    } else if (/^\s*\|.*\|\s*$/.test(line) && i + 1 < lines.length && /^\s*\|[\s:|-]+\|\s*$/.test(lines[i + 1])) {
      flush(); endList();
      const cells = l => l.trim().replace(/^\||\|$/g, "").split("|").map(c => c.trim());
      const table = h("table", {}, h("thead", {}, h("tr", {}, cells(line).map(c => inline(c, h("th"))))));
      const body = h("tbody");
      i += 2;
      while (i < lines.length && /^\s*\|.*\|\s*$/.test(lines[i])) body.append(h("tr", {}, cells(lines[i++]).map(c => inline(c, h("td")))));
      table.append(body);
      root.append(h("div", { class: "tablewrap" }, table));
      continue;
    } else if (!line.trim()) {
      flush(); endList();
    } else if (list && /^\s{2,}\S/.test(line) && list.lastChild) {
      list.lastChild.append(" "); inline(line.trim(), list.lastChild);
    } else {
      endList(); para.push(line.trim());
    }
    i++;
  }
  flush();
  return root;
}

// ───────── vue Mémoires ─────────

const GROUPS = [["global", t("Partout", "Everywhere")], ["projets", t("Projets", "Projects")], ["agents", t("Mémoires propres aux agents", "Agents' own memories")]];

function allMemories() {
  const out = [];
  for (const s of state.overview.stores) for (const m of s.memories) out.push(Object.assign({ store: s.label }, m));
  return out.sort((a, b) => b.mtime - a.mtime);
}

function renderStores() {
  const box = $("#stores");
  box.replaceChildren();
  const button = (key, label, n, title) => h("button", { class: "store", type: "button", title: title || null,
    "aria-pressed": String(state.store === key && !state.query),
    onclick: () => { state.store = key; state.query = ""; $("#q").value = ""; state.results = null; renderStores(); renderList(); } },
    h("span", { text: label }), h("span", { class: "n", text: String(n) }));
  box.append(button("tous", t("Toutes les mémoires", "All memories"), state.overview.total));
  for (const [key, title] of GROUPS) {
    const stores = state.overview.stores.filter(s => s.group === key);
    if (!stores.length) continue;
    box.append(h("h2", { text: title }));
    for (const s of stores) box.append(button(s.label, s.label === "global" ? t("Mémoires globales", "Global memories") : s.label, s.memories.length, tilde(s.real || s.dir)));
  }
}

function memoryItem(m, withStore) {
  return h("button", { class: "item", type: "button", "aria-current": String(state.mem === m.path), onclick: () => openMemory(m.path) },
    h("span", { class: "t", text: m.title }),
    m.desc && m.desc !== m.title ? h("span", { class: "d", text: m.desc }) : null,
    (m.excerpt || []).map(x => h("span", { class: "x", text: x })),
    h("span", { class: "meta" },
      withStore ? h("span", { class: "chip", text: m.store }) : null,
      m.type ? h("span", { class: "chip", text: typeName(m.type) }) : null,
      m.author ? h("span", { class: "chip agent " + m.author.toLowerCase(), text: agentName(m.author) }) : null,
      h("span", { text: t("modifiée ", "modified ") + ago(m.mtime) })));
}

function renderList() {
  const box = $("#list");
  box.replaceChildren();
  let items, title, sub, withStore = true;
  if (state.query) {
    items = state.results || [];
    title = t(t("Recherche : « ", "Search: “") + state.query + " »", "Search: “" + state.query + "”");
    sub = state.results ? plural(items.length, t("résultat", "result"), t("résultats", "results")) + t(" · conversations sur 30 jours", " · conversations over 30 days") : t("recherche en cours", "searching");
  } else if (state.store === "tous") {
    items = allMemories(); title = t("Toutes les mémoires", "All memories"); sub = t("les plus récemment modifiées d'abord", "most recently modified first");
  } else {
    const s = state.overview.stores.find(x => x.label === state.store);
    items = s ? s.memories.slice().sort((a, b) => b.mtime - a.mtime) : [];
    title = s && s.label === "global" ? t("Mémoires globales", "Global memories") : state.store;
    sub = s ? tilde(s.dir) : ""; withStore = false;
  }
  box.append(h("div", { class: "listhead" }, h("strong", { text: title }), h("span", { text: sub })));
  if (!items.length) box.append(h("div", { class: "empty", text: state.query ? t("Aucun résultat.", "No results.") : t("Aucune mémoire ici.", "No memory here.") }));
  for (const m of items) {
    if (m.kind === "session") {
      box.append(h("button", { class: "item", type: "button", onclick: () => {
        state.mem = null;
        document.body.classList.add("reading");
        const detail = h("div", { class: "inner detail" });
        $("#reader").replaceChildren(h("button", { class: "ghost back", type: "button", onclick: closeReader },
          t("Retour", "Back")), detail);
        fillSession(m, detail);
      } }, h("span", { class: "t", text: m.title }), h("span", { class: "d", text: tilde(m.cwd) }),
      h("span", { class: "meta" }, h("span", { class: "chip", text: t("Conversation", "Conversation") }),
      h("span", { class: "chip agent " + m.agent, text: m.label }), ago(m.last))));
    } else box.append(memoryItem(m, withStore));
  }
}

function readerWelcome() {
  const o = state.overview;
  $("#reader").replaceChildren(h("div", { class: "inner empty" },
    h("h1", { text: t("Une seule mémoire pour tous les agents", "One memory for every agent") }),
    h("p", { text: o.total + t(" mémoires dans ", " memories in ") + o.stores.length + t(" dossiers. Les fichiers restent là où chaque agent les écrit ; le hub les relie et les indexe.", " folders. The files stay where each agent writes them; the hub links and indexes them.") }),
    h("p", { text: t("Choisis une mémoire à gauche, ou cherche un mot dans la barre du haut.", "Pick a memory on the left, or search for a word in the top bar.") }),
    h("div", { class: "pathrow" }, h("code", { text: tilde(o.hub) }), copyButton(o.hub, t("Chemin du hub", "Hub path")))));
}

async function openMemory(path) {
  state.mem = path;
  document.body.classList.add("reading");
  if (currentView() !== "memoires") location.hash = "#memoires";
  renderList();
  const box = $("#reader");
  try {
    const m = await api("/api/memory", { path });
    if (state.mem !== path) return;
    const store = state.overview.stores.find(s => s.memories.some(x => x.path === path));
    const inner = h("div", { class: "inner" },
      h("button", { class: "ghost back", type: "button", onclick: closeReader }, t("Retour à la liste", "Back to the list")),
      h("h1", { text: m.title }),
      m.desc && m.desc !== m.title ? h("p", { class: "desc", text: m.desc }) : null,
      h("div", { class: "meta" },
        store ? h("span", { class: "chip", text: store.label }) : null,
        m.type ? h("span", { class: "chip", text: typeName(m.type) }) : null,
        m.author ? h("span", { class: "chip agent " + m.author.toLowerCase(), text: t("notée par ", "noted by ") + agentName(m.author) }) : null,
        h("span", { text: t("modifiée ", "modified ") + ago(m.mtime) })),
      h("div", { class: "pathrow" }, h("code", { text: tilde(m.path) }), copyButton(m.path, t("Chemin", "Path"))),
      versionPanel(m), markdown(stripFrontmatter(m.text)));
    box.replaceChildren(inner);
    box.scrollTop = 0;
  } catch (e) {
    box.replaceChildren(h("div", { class: "inner empty", text: t("Cette mémoire n'est plus lisible : ", "This memory can no longer be read: ") + e.message }));
  }
}

function closeReader() { document.body.classList.remove("reading"); }

let searchTimer = 0;
function onSearch() {
  const q = $("#q").value.trim();
  state.query = q;
  clearTimeout(searchTimer);
  if (!q) { state.results = null; renderStores(); renderList(); return; }
  if (currentView() !== "memoires") location.hash = "#memoires";
  closeReader();
  state.results = null; renderStores(); renderList();
  searchTimer = setTimeout(async () => {
    try { const r = await api("/api/search", { q }); if (r.q === state.query) { state.results = r.results; renderList(); } }
    catch (e) { toast(e.message); }
  }, 160);
}

// ───────── vue Activité ─────────

const AGENTS = [["tous", t("Tous les agents", "All agents")], ["claude", "Claude Code"], ["codex", "Codex"], ["agy", "Antigravity"], ["grok", "Grok"], ["gemini", "Gemini CLI"]];

function renderFilters() {
  const box = $("#act-filters");
  box.replaceChildren();
  for (const [key, label] of AGENTS) box.append(h("button", { class: "toggle", type: "button", "aria-pressed": String(state.agent === key),
    onclick: () => { state.agent = key; renderFilters(); renderSessions(); } }, label));
  box.append(h("span", { class: "sep" }));
  for (const d of [7, 14, 30]) box.append(h("button", { class: "toggle", type: "button", "aria-pressed": String(state.days === d),
    onclick: () => { state.days = d; loadSessions(); } }, d + t(" jours", " days")));
}

async function loadSessions() {
  renderFilters();
  $("#sessions").replaceChildren(h("div", { class: "empty", text: t("Lecture des historiques des agents", "Reading the agents' histories") }));
  try { state.sessions = (await api("/api/sessions", { days: state.days })).sessions; renderSessions(); }
  catch (e) { $("#sessions").replaceChildren(h("div", { class: "empty", text: e.message })); }
}

function renderSessions() {
  const box = $("#sessions");
  const rows = (state.sessions || []).filter(s => state.agent === "tous" || s.agent === state.agent);
  if (!rows.length) { box.replaceChildren(h("div", { class: "empty", text: t("Aucune session sur cette période.", "No session in this period.") })); return; }
  const card = h("div", { class: "card" });
  for (const s of rows) {
    const key = s.agent + ":" + s.id;
    const detail = h("div", { class: "detail", hidden: !state.open[key] });
    const item = h("div", { class: "session" },
      h("button", { type: "button", "aria-expanded": String(!!state.open[key]), onclick: () => toggleSession(s, detail, item) },
        h("span", {}, h("span", { class: "chip agent " + s.agent, text: s.label })),
        h("span", {}, h("span", { class: "ti", text: s.title }), h("span", { class: "cwd", text: tilde(s.cwd) })),
        h("span", { class: "when", text: ago(s.last) })),
      detail);
    if (state.open[key]) fillSession(s, detail);
    card.append(item);
  }
  box.replaceChildren(card);
}

function toggleSession(s, detail, item) {
  const key = s.agent + ":" + s.id;
  state.open[key] = !state.open[key];
  detail.hidden = !state.open[key];
  $("button", item).setAttribute("aria-expanded", String(state.open[key]));
  if (state.open[key] && !detail.childNodes.length) fillSession(s, detail);
}

async function fillSession(s, detail) {
  detail.replaceChildren(h("p", { class: "hint", text: t("Lecture de la session", "Reading the session") }));
  try {
    const d = await api("/api/session", { agent: s.agent, id: s.id });
    const kids = [];
    if (d.users.length) kids.push(h("h3", { text: t("Dernières demandes", "Latest requests") }), h("ol", {}, d.users.map(u => h("li", { text: u.text }))));
    if (d.answer) kids.push(h("h3", { text: t("Dernière réponse de l'agent", "Latest answer from the agent") }), h("div", { class: "answer" }, markdown(d.answer)));
    if (!d.users.length && !d.answer) kids.push(h("p", { class: "hint", text: t("Aucun échange lisible dans cette session.", "No readable exchange in this session.") }));
    kids.push(h("h3", { text: t("Reprendre", "Resume") }),
      h("div", { class: "cmd" }, h("code", { text: d.resume }), copyButton(d.resume, t("Commande", "Command"))),
      h("div", { class: "cmd" }, h("code", { text: d.native }), copyButton(d.native, t("Commande", "Command"))));
    if (d.artifacts && d.artifacts.length) kids.push(h("h3", { text: t("Documents de travail", "Working documents") }),
      h("ol", {}, d.artifacts.map(a => h("li", {}, h("code", { text: tilde(a) })))));
    detail.replaceChildren(...kids);
  } catch (e) { detail.replaceChildren(h("p", { class: "hint", text: e.message })); }
}

// ───────── vues Agents et Relais ─────────

async function loadAgents() {
  const box = $("#agents");
  try {
    const d = await api("/api/agents");
    setHealth(d.healthy);
    const stats = h("div", { class: "stats" }, d.activity.map(a => h("div", { class: "card stat" },
      h("div", { class: "k", text: a.agent }), h("div", { class: "v", text: String(a.count) }),
      h("div", { class: "s", text: t("sessions sur 30 jours, dernière ", "sessions over 30 days, latest ") + ago(a.last) }))));
    const groups = [];
    for (const r of d.rows) { let g = groups.find(x => x.name === r.group); if (!g) groups.push(g = { name: r.group, rows: [] }); g.rows.push(r); }
    box.replaceChildren(stats, ...groups.map(g => h("div", { class: "card group" }, h("h2", { text: g.name }),
      g.rows.map(r => h("div", { class: "row" },
        h("span", { class: "a", text: r.agent }), h("span", { class: "h", text: r.how }),
        h("span", { class: "state " + (r.ok === true ? "ok" : r.ok === false ? "bad" : ""), text: r.state }),
        h("code", { text: tilde(r.path) }))))),
      h("p", { class: "hint" }, t("Pour remettre un branchement en place : ", "To restore a connection: "), h("code", { text: "mem install" }),
        t(". Pour le détail de ce qui a été vérifié agent par agent : ", ". For what was checked agent by agent: "), h("code", { text: tilde(state.overview ? state.overview.hub + "/README.md" : "README.md") }), "."));
  } catch (e) { box.replaceChildren(h("div", { class: "empty", text: e.message })); }
}

function setHealth(ok) {
  const p = $("#health");
  p.className = "pill " + (ok ? "ok" : "warn");
  p.textContent = ok ? t("Tout est en place", "Everything in place") : t("À vérifier", "Needs checking");
}

async function loadRelais() {
  const box = $("#relais");
  try {
    const d = await api("/api/handoffs");
    if (!d.notes.length) {
      box.replaceChildren(h("div", { class: "card empty" }, t("Aucune note de relais pour l'instant. Un agent en laisse une avec ", "No handoff note yet. An agent leaves one with "),
        h("code", { text: t("mem handoff \"état, prochaine étape, points bloquants\"", "mem handoff \"state, next step, blockers\"") }), "."));
      return;
    }
    box.replaceChildren(h("div", { class: "card" }, d.notes.map(n => h("div", { class: "note" },
      h("div", { class: "meta" }, h("span", { class: "chip agent " + n.agent.toLowerCase().split(" ")[0], text: n.agent }), h("span", { text: ago(n.ts) }), n.session && h("code", { text: n.session.slice(0,8) })),
      h("div", { class: "w", text: tilde(n.where) }), h("p", { text: n.text })))));
  } catch (e) { box.replaceChildren(h("div", { class: "empty", text: e.message })); }
}

// ───────── vue Aperçu : chiffres et graphes ─────────

const TYPE_LABEL = { project: t("Projet", "Project"), feedback: t("Consigne de travail", "Working instruction"), reference: t("Référence", "Reference"), user: t("Profil", "Profile"), "": t("Sans type", "No type") };
function typeName(k) { return TYPE_LABEL[k] ? TYPE_LABEL[k].toLowerCase() : k; }
function agentName(k) { const a = AGENTS.find(([key]) => key === String(k).toLowerCase()); return a ? a[1] : k; }
const SERIES = { claude: "s1", codex: "s2", agy: "s3", grok: "s4", gemini: "s5" };   // la couleur suit l'agent, jamais son rang
const DAY = 86400;

function tile(label, value, sub) {
  return h("div", { class: "card stat" }, h("div", { class: "k", text: label }),
    h("div", { class: "v", text: HubCharts.fmt(value) }), sub ? h("div", { class: "s", text: sub }) : null);
}

function shortDay(iso) { const d = new Date(iso + "T12:00:00"); return d.getDate() + " " + d.toLocaleDateString(LOCALE, { month: "short" }).replace(".", ""); }
function longDay(iso) { return new Date(iso + "T12:00:00").toLocaleDateString(LOCALE, { weekday: "long", day: "numeric", month: "long" }); }

function showStore(label) { state.store = label; state.query = ""; $("#q").value = ""; state.results = null; location.hash = "#memoires"; renderStores(); renderList(); }

function renderMemoryCharts() {
  if (!state.overview) return;
  const mems = allMemories(), now = Date.now() / 1000;
  const week = mems.filter(m => now - m.mtime < 7 * DAY).length;
  const old = mems.filter(m => now - m.mtime > 90 * DAY).length;
  $("#ov-tiles-mem").replaceChildren(
    tile(t("Mémoires", "Memories"), state.overview.total, t("dans ", "in ") + state.overview.stores.length + t(" dossiers", " folders")),
    tile(t("Modifiées depuis 7 jours", "Changed in the last 7 days"), week, t("ajouts et mises à jour confondus", "additions and updates together")),
    tile(t("Sans changement depuis 3 mois", "Unchanged for 3 months"), old, t("à relire : sont-elles encore vraies ?", "worth rereading: are they still true?")));

  const stores = state.overview.stores.map(s => ({ label: s.label === "global" ? t("Mémoires globales", "Global memories") : s.label, full: tilde(s.real || s.dir),
    value: s.memories.length, onClick: () => showStore(s.label) })).sort((a, b) => b.value - a.value);
  const top = stores.slice(0, 10), rest = stores.slice(10);
  if (rest.length) top.push({ label: t("Autres (", "Others (") + rest.length + t(" dossiers)", " folders)"), full: rest.length + t(" autres dossiers", " other folders"), value: rest.reduce((a, r) => a + r.value, 0) });
  HubCharts.rankedBars($("#ch-stores"), { title: t("Où sont les mémoires", "Where the memories are"), subtitle: t("Nombre de mémoires par dossier ; cliquer un nom ouvre le dossier", "Memories per folder; click a name to open the folder"),
    labelHeader: t("Dossier", "Folder"), valueHeader: t("Mémoires", "Memories"), rows: top });

  const types = {};
  for (const m of mems) types[m.type || ""] = (types[m.type || ""] || 0) + 1;
  HubCharts.rankedBars($("#ch-types"), { title: t("Ce qu'elles retiennent", "What they hold"), subtitle: t("Mémoires par nature", "Memories by kind"),
    labelHeader: t("Nature", "Kind"), valueHeader: t("Mémoires", "Memories"),
    rows: Object.entries(types).map(([k, v]) => ({ label: TYPE_LABEL[k] || k, value: v })).sort((a, b) => b.value - a.value) });

  // semaines (du lundi au dimanche) de la dernière modification, sur 16 semaines
  const monday = new Date(); monday.setHours(0, 0, 0, 0); monday.setDate(monday.getDate() - ((monday.getDay() + 6) % 7));
  const cats = [];
  for (let i = 15; i >= 0; i--) {
    const start = new Date(monday); start.setDate(start.getDate() - 7 * i);
    const end = new Date(start); end.setDate(end.getDate() + 7);
    const n = mems.filter(m => m.mtime * 1000 >= start.getTime() && m.mtime * 1000 < end.getTime()).length;
    const lab = start.getDate() + " " + start.toLocaleDateString(LOCALE, { month: "short" }).replace(".", "");
    cats.push({ label: lab, long: t("Semaine du ", "Week of ") + start.toLocaleDateString(LOCALE, { day: "numeric", month: "long" }), values: { n: n } });
  }
  HubCharts.columns($("#ch-weeks"), { title: t("Fraîcheur des mémoires", "Freshness of the memories"), subtitle: t("Mémoires dont la dernière modification tombe dans la semaine, sur 16 semaines", "Memories last changed in each week, over 16 weeks"),
    catHeader: t("Semaine", "Week"), cats: cats, series: [{ key: "n", label: t("Mémoires", "Memories"), cls: "s1" }] });
}

function renderActivityFilters() {
  const box = $("#ov-filters");
  box.replaceChildren();
  for (const d of [7, 14, 30, 90]) box.append(h("button", { class: "toggle", type: "button", "aria-pressed": String(state.statDays === d),
    onclick: () => { state.statDays = d; loadStats(); } }, d + t(" jours", " days")));
}

function renderActivityCharts() {
  const d = state.stats;
  if (!d) return;
  const active = d.agents.filter(a => d.totals[a.key] > 0).map(a => a.label);
  $("#ov-tiles-act").replaceChildren(
    tile(t("Sessions d'agents", "Agent sessions"), d.sessions, active.length ? active.join(", ") : t("aucun agent sur la période", "no agent in this period")),
    tile(t("Passages d'un agent à l'autre", "Handovers between agents"), d.handover_total, t("dans un même dossier, d'une session à la suivante", "in the same folder, from one session to the next")),
    tile(t("Dossiers travaillés à plusieurs agents", "Folders worked on by several agents"), d.shared_folders, t("sur ", "over ") + d.days + t(" jours", " days")));

  HubCharts.columns($("#ch-days"), { title: t("Sessions par jour", "Sessions per day"), subtitle: t("Une session compte le jour de sa dernière activité", "A session counts on the day of its last activity"),
    catHeader: t("Jour", "Day"), emptyText: t("Aucune session sur cette période.", "No session in this period."),
    cats: d.per_day.map(x => ({ label: shortDay(x.day), long: longDay(x.day), values: x.counts })),
    series: d.agents.map(a => ({ key: a.key, label: a.label, cls: SERIES[a.key] })) });

  HubCharts.rankedBars($("#ch-handovers"), { title: t("Relais entre agents", "Handovers between agents"), subtitle: t("Qui reprend le travail de qui, dans un même dossier", "Who picks up whose work, in the same folder"),
    labelHeader: t("Passage", "Handover"), valueHeader: t("Passages", "Handovers"), emptyText: t("Aucun passage d'un agent à l'autre sur cette période.", "No handover between agents in this period."),
    rows: d.handovers.map(x => ({ label: x.from + " → " + x.to, value: x.count })) });

  HubCharts.rankedBars($("#ch-folders"), { title: t("Dossiers les plus travaillés", "Most worked folders"), subtitle: t("Sessions par dossier de travail, tous agents confondus", "Sessions per working folder, all agents together"),
    labelHeader: t("Dossier", "Folder"), valueHeader: "Sessions", share: false, emptyText: t("Aucune session sur cette période.", "No session in this period."),
    rows: d.folders.map(f => { const p = tilde(f.path), parts = p.split("/").filter(Boolean);
      return { label: p === "~" ? t("~ (dossier personnel)", "~ (home folder)") : parts[parts.length - 1], full: p, value: f.count, note: f.agents.join(", ") }; }) });
}

const ACT_BOXES = ["#ov-tiles-act", "#ch-days", "#ch-handovers", "#ch-folders"];
async function loadStats(quiet) {
  if (!quiet) { renderActivityFilters(); for (const id of ACT_BOXES) $(id).style.opacity = state.stats ? "0.5" : ""; }   // on garde le rendu précédent pendant la relecture
  try {
    const days = state.statDays, d = await api("/api/stats", { days: days }), sig = JSON.stringify(d);
    if (days === state.statDays && !(quiet && sig === state.statSig)) { state.stats = d; state.statSig = sig; renderActivityCharts(); }
  } catch (e) { if (!quiet) $("#ch-days").replaceChildren(h("div", { class: "chartempty", text: e.message })); }
  if (!quiet) for (const id of ACT_BOXES) $(id).style.opacity = "";
}

function loadApercu() { renderMemoryCharts(); loadStats(); }

// ───────── réseau : qui travaille où, quelles mémoires se renvoient l'une à l'autre ─────────

function cut(text, n) { return text.length > n ? text.slice(0, n - 1).trimEnd() + "…" : text; }
function folderName(p) { const tp = tilde(p); if (tp === "~") return t("~ (dossier personnel)", "~ (home folder)"); const parts = tp.split("/").filter(Boolean); return parts[parts.length - 1] || t; }
function storeName(label) { return label === "global" ? t("Mémoires globales", "Global memories") : label; }
function plural(n, one, many) { return HubCharts.fmt(n) + " " + ((LANG === "en" ? n !== 1 : n > 1) ? many : one); }   // 0 : singulier en français, pluriel en anglais

function renderNetFilters() {
  const box = $("#net-filters");
  box.replaceChildren();
  for (const d of [7, 14, 30, 90]) box.append(h("button", { class: "toggle", type: "button", "aria-pressed": String(state.netDays === d),
    onclick: () => { state.netDays = d; loadReseau(); } }, d + t(" jours", " days")));
}

function renderAgentNetwork() {
  const d = state.net;
  if (!d) return;
  const fmt = HubCharts.fmt, active = d.agents.filter(a => a.sessions > 0);
  const label = Object.fromEntries(d.agents.map(a => [a.key, a.label]));
  const nodes = [], links = [];
  const seen = {};
  for (const f of d.folders) seen[folderName(f.path)] = (seen[folderName(f.path)] || 0) + 1;
  const shortName = p => {            // deux dossiers de même nom : on ajoute le dossier parent pour les distinguer
    const name = folderName(p), parts = tilde(p).split("/").filter(Boolean);
    return seen[name] > 1 && parts.length > 1 ? parts[parts.length - 2] + "/" + name : name;
  };
  for (const a of active) {
    const where = d.folders.filter(f => f.by[a.key]).length;
    nodes.push({ id: "a:" + a.key, cls: SERIES[a.key], r: 11 + Math.sqrt(a.sessions) * 1.1, label: a.label, show: true, strong: true, mass: 3,
      aria: a.label + " : " + plural(a.sessions, "session", "sessions") + t(" dans ", " in ") + plural(where, t("dossier", "folder"), t("dossiers", "folders")),
      tip: () => ({ head: a.label, rows: [{ key: SERIES[a.key].replace("s", "k"), label: "Sessions", value: fmt(a.sessions) }, { label: t("Dossiers", "Folders"), value: fmt(where) }] }) });
  }
  for (const f of d.folders) {
    const keys = d.agents.map(a => a.key).filter(k => f.by[k]), shared = keys.length > 1;
    nodes.push({ id: "f:" + f.path, cls: shared ? "shared" : "folder", r: 5 + Math.sqrt(f.sessions) * 1.5, label: cut(shortName(f.path), 28), show: true,
      onClick: f.store ? () => showStore(f.store) : null,
      aria: tilde(f.path) + " : " + keys.map(k => label[k] + " " + fmt(f.by[k])).join(", ") + (f.store ? t(". Ouvrir ses mémoires.", ". Open its memories.") : ""),
      tip: () => ({ head: tilde(f.path),
        rows: keys.map(k => ({ key: SERIES[k].replace("s", "k"), label: label[k], value: plural(f.by[k], "session", "sessions") }))
          .concat(f.store ? [{ label: t("Mémoires du dossier (cliquer pour les ouvrir)", "Memories of the folder (click to open them)"), value: fmt(f.memories) }] : [{ label: t("Aucune mémoire pour ce dossier", "No memory for this folder"), value: "" }]),
        total: shared ? { label: "Total", value: plural(f.sessions, "session", "sessions") } : null }) });
    for (const k of keys) links.push({ s: "a:" + k, t: "f:" + f.path, w: Math.min(7, 1 + Math.sqrt(f.by[k]) * 0.9).toFixed(1), cls: "c" + SERIES[k].slice(1) });
  }
  const sharedCount = d.folders.filter(f => Object.keys(f.by).length > 1).length;
  const more = d.folders_total > d.folders.length ? t(" Les ", " The ") + d.folders.length + t(" dossiers les plus travaillés sur ", " most worked folders out of ") + d.folders_total + "." : "";
  HubCharts.network($("#ch-net-agents"), {
    key: "agents:" + d.days + ":" + nodes.map(n => n.id).join("|"), height: 420,
    title: t("Qui travaille où", "Who works where"),
    subtitle: t("Un trait relie un agent à un dossier où il a eu des sessions, d'autant plus épais qu'elles sont nombreuses. ", "A line links an agent to a folder where it had sessions, thicker when there are more of them. ") +
      plural(sharedCount, t("dossier est partagé", "folder is shared"), t("dossiers sont partagés", "folders are shared")) + t(" par plusieurs agents sur ", " by several agents over ") + d.days + t(" jours.", " days.") + more,
    emptyText: t("Aucune session d'agent sur cette période.", "No agent session in this period."),
    legend: active.map(a => ({ cls: SERIES[a.key].replace("s", "k") + " round", label: a.label }))
      .concat([{ cls: "kfolder round", label: t("Dossier d'un seul agent", "Folder of a single agent") }, { cls: "kshared round", label: t("Dossier partagé", "Shared folder") }]),
    nodes: active.length ? nodes : [], links: links,
    table: () => HubCharts.dataTable([t("Dossier", "Folder")].concat(active.map(a => a.label), ["Total", t("Mémoires", "Memories")]),
      d.folders.map(f => [tilde(f.path)].concat(active.map(a => f.by[a.key] || 0), [f.sessions, f.memories])))
  });
}

function renderMemoryNetwork() {
  const d = state.net;
  if (!d) return;
  const fmt = HubCharts.fmt, m = d.memories;
  if (state.netStore !== "tous" && !m.stores.some(s => s.label === state.netStore)) state.netStore = "tous";
  const sel = state.netStore;
  const pick = $("#net-store");
  pick.replaceChildren(h("option", { value: "tous" }, t("Tous les dossiers (", "All folders (") + m.nodes.length + ")"),
    ...m.stores.slice().sort((a, b) => storeName(a.label).localeCompare(storeName(b.label), "fr")).map(s => h("option", { value: s.label }, storeName(s.label) + " (" + s.count + ")")));
  pick.value = sel;
  pick.onchange = () => { state.netStore = pick.value; renderMemoryNetwork(); };

  const mems = m.nodes.filter(n => sel === "tous" || n.store === sel), ids = new Set(mems.map(n => n.id));
  const byId = new Map(m.nodes.map(n => [n.id, n]));
  const refs = m.links.filter(l => ids.has(l.s) && ids.has(l.t));
  const near = new Map();
  for (const l of refs) { for (const [a, b] of [[l.s, l.t], [l.t, l.s]]) { if (!near.has(a)) near.set(a, []); near.get(a).push(b); } }
  const deg = id => (near.get(id) || []).length;
  const linked = mems.filter(n => deg(n.id)).length;
  const broken = m.unresolved.filter(u => sel === "tous" || u.store === sel);
  $("#net-tiles").replaceChildren(
    tile(t("Mémoires reliées", "Linked memories"), linked, t("sur ", "over ") + fmt(mems.length) + t(", par ", ", through ") + plural(refs.length, t("renvoi", "link"), t("renvois", "links"))),
    tile(t("Mémoires isolées", "Isolated memories"), mems.length - linked, t("aucun renvoi vers une autre mémoire, ni depuis une autre", "no link to another memory, nor from one")),
    tile(t("Renvois sans cible", "Links without a target"), broken.length, t("le nom entre crochets ne correspond à aucune mémoire", "the name in brackets matches no memory")));

  // Seules les mémoires reliées entrent dans le réseau ; les isolées sont rangées à part, sans le déformer.
  const all = sel === "tous";
  const nodes = [], links = [];
  for (const n of mems) {
    const k = deg(n.id);
    nodes.push({ id: n.id, cls: "mem", r: 4 + Math.min(6, k * 0.8), label: cut(n.title, 30), show: !all || k >= 4, store: n.store,
      onClick: () => openMemory(n.id), aria: n.title + t(", dossier ", ", folder ") + storeName(n.store) + " : " + plural(k, t("renvoi", "link"), t("renvois", "links")) + t(". Ouvrir.", ". Open."),
      tip: () => ({ head: n.title + " (" + storeName(n.store) + ")",
        rows: (near.get(n.id) || []).slice(0, 6).map(id => ({ key: "kmem", label: cut(byId.get(id).title, 38), value: "" }))
          .concat(k > 6 ? [{ label: t("et ", "and ") + (k - 6) + t(" autres", " more"), value: "" }] : []),
        total: { label: k ? t("Reliée à", "Linked to") : t("Aucun renvoi", "No link"), value: k ? plural(k, t("mémoire", "memory"), t("mémoires", "memories")) : "" } }) });
  }
  for (const l of refs) links.push({ s: l.s, t: l.t, w: 1.6 });

  HubCharts.network($("#ch-net-mem"), {
    key: "mem:" + sel + ":" + nodes.length + ":" + links.length, height: all ? 640 : 440,
    isolatedAside: true, asideCompact: all, isolatedLabel: t("Sans renvoi (", "No link (") + (mems.length - linked) + ")",
    group: all ? n => storeName(n.store) : null,
    title: all ? t("Les mémoires et leurs renvois", "Memories and their links") : (sel === "global" ? t("Les mémoires globales", "Global memories") : t("Les mémoires de ", "Memories of ") + sel) + t(" et leurs renvois", " and their links"),
    subtitle: t("Un trait est un renvoi [[nom]] écrit dans une mémoire", "A line is a [[name]] link written in a memory") + (all ? t(" ; le nom au-dessus d'un groupe est son dossier", "; the name above a group is its folder") : "") +
      t(". Survoler un point montre ses voisins, cliquer l'ouvre.", ". Hover a point to show its neighbours, click to open it."),
    emptyText: t("Aucune mémoire dans ce dossier.", "No memory in this folder."),
    legend: [{ cls: "kmem round", label: t("Mémoire (plus grosse si plus reliée)", "Memory (bigger when more linked)") }, { cls: "kline", label: t("Renvoi entre deux mémoires", "Link between two memories") }],
    nodes: nodes, links: links,
    table: () => HubCharts.dataTable([t("Mémoire", "Memory"), t("Renvois", "Links")], mems.slice().sort((a, b) => deg(b.id) - deg(a.id) || a.title.localeCompare(b.title, "fr"))
      .map(n => [n.title + " (" + storeName(n.store) + ")", deg(n.id)]))
  });

  const box = $("#net-broken");
  box.replaceChildren();
  if (broken.length) {
    const list = h("ul");
    for (const u of broken.slice().sort((a, b) => a.store.localeCompare(b.store, "fr"))) {
      const from = byId.get(u.from);
      list.append(h("li", null, h("button", { type: "button", onclick: () => openMemory(u.from) }, from ? from.title : u.from), " (" + storeName(u.store) + t(") renvoie à ", ") links to "), h("code", { text: "[[" + u.name + "]]" })));
    }
    box.append(h("details", { class: "card broken" }, h("summary", { text: t("Voir les ", "See the ") + plural(broken.length, t("renvoi sans cible", "link without a target"), t("renvois sans cible", "links without a target")) }), list));
  }
}

async function loadReseau(quiet) {
  // quiet : relecture automatique. On ne redessine que si quelque chose a changé, pour ne pas faire bouger le réseau sous les yeux.
  const boxes = ["#ch-net-agents", "#net-tiles", "#ch-net-mem"];
  if (!quiet) { renderNetFilters(); for (const id of boxes) $(id).style.opacity = state.net ? "0.5" : ""; }
  try {
    const days = state.netDays, d = await api("/api/network", { days: days }), sig = JSON.stringify(d);
    if (days === state.netDays && !(quiet && sig === state.netSig)) { state.net = d; state.netSig = sig; renderAgentNetwork(); renderMemoryNetwork(); }
  } catch (e) { if (!quiet) $("#ch-net-agents").replaceChildren(h("div", { class: "chartempty", text: e.message })); }
  if (!quiet) for (const id of boxes) $(id).style.opacity = "";
}

// ───────── navigation ─────────

const statuses = {active: t("En cours","Active"), waiting: t("En attente","Waiting"), done: t("Terminé","Done")};
const fieldLabels = {goal:t("Objectif","Goal"), decision:t("Décisions","Decisions"), done:t("Terminé","Completed"),
  doing:t("En cours","In progress"), files:t("Fichiers","Files"), next:t("Prochaine étape","Next step"),
  blocker:t("Blocages","Blockers"), note:"Note"};
let workStatus = "";

function threadCard(row) {
  const cmd = "mem resume --thread " + row.name;
  const head = h("header", {}, h("div", {}, h("h2",{text: row.name}), h("small",{text:tilde(row.root)})),
    h("span", {class: "phase " + row.status, text:statuses[row.status]}));
  const sources = h("div", {class:"sources"});
  const path = h("ol",{class:"journey"},row.sessions.map(s =>
    h("li",{},h("button",{class:"ghost",type:"button",title:s.title,onclick:()=>{
      sources.hidden = false;
      fillSession(s, sources);
    }},h("span",{class:"chip agent "+s.agent,text:agentName(s.agent)}), " ",s.id.slice(0,8)))));
  const data = h("dl");
  for (const [key,label] of Object.entries(fieldLabels)) {
    const entries = row.fields[key] || [];
    if (!entries.length) continue;
    data.append(h("dt",{text:label}),h("dd",{},entries.map(entry => {
      const ref = row.sessions.find(x=>x.id === entry.source);
      return h("div",{},entry.value," ",ref ? h("button",{type:"button",class:"reference", title:ref.title,onclick:()=>{
        sources.hidden = false;
        fillSession(ref,sources);
      },text:agentName(ref.agent)+" · "+ref.id.slice(0,8)}) : h("small",{text:agentName(entry.agent)}));
    })));
  }
  sources.className = "detail";
  sources.hidden = true;
  const updates = h("details", {class:"journal"}, h("summary",{text:t("Historique du fil","Thread history")}),
    row.updates.slice().reverse().map(event => h("div",{class:"note"}, h("small",{text:agentName(event.agent)+" · "+ago(event.ts)+" · "+statuses[event.status]}),
      Object.entries(event.fields).map(([key,value]) => h("p",{},h("strong",{text: fieldLabels[key]}),"  ",value)))));
  return h("article",{class:"card work-card"},head,path,sources,data,updates,
    h("footer",{},h("code",{text:cmd}),copyButton(cmd,t("Commande","Command"))));
}

async function loadWork() {
  const box = $("#work");
  try {
    const {threads} = await api("/api/work");
    const order = Object.keys(statuses);
    threads.sort((a,b)=>order.indexOf(a.status)-order.indexOf(b.status));
    const render = () => {
      $("#work-filters").replaceChildren(...Object.entries({"":t("Tous","All"),...statuses}).map(([key,label])=>
        h("button",{class:"toggle",type:"button","aria-pressed":String(workStatus===key),
          onclick:()=>{workStatus=key; render();}},label+" · "+threads.filter(r=>!key||r.status===key).length)));
      const visible = threads.filter(r=>!workStatus||r.status===workStatus);
      box.replaceChildren(...visible.map(threadCard));
      if (!visible.length) box.append(h("div",{class:"card empty"},
        threads.length ? t("Aucun fil à cette étape.","No threads in this state.") :
          t("Relie la première session depuis le dossier du projet.","Link the first session from your project folder."),
        !threads.length ? h("p",{},h("code",{text:"mem thread app --link ID"})) : null));
    };
    render();
  } catch(e) {box.textContent = e.message;}
}

async function loadAudit() {
  const box = $("#audit");
  const names = {conflict:t("Contradictions possibles","Possible contradictions"),duplicate:t("Doublons","Duplicates"),
    similar:t("Contenu similaire","Similar content"), stale:t("À revalider","Review dates"),
    broken:t("Renvois sans cible","Broken links"), ambiguous:t("Renvois ambigus","Ambiguous links")};
  try {
    const {items} = await api("/api/audit");
    const link = path => h("button",{type:"button",class:"reference",title:tilde(path),onclick:()=>openMemory(path),
      text:path.split(/[\\/]/).pop()});
    box.replaceChildren();
    for (const [kind,label] of Object.entries(names)) {
      const group = items.filter(row=>row.kind===kind);
      if (!group.length) continue;
      box.append(h("section",{class:"card work-card"},h("h2",{text:label+" · "+group.length}),
        group.map(item=>h("div",{class:"finding"},link(item.path),item.other?link(item.other):null,
          h("span",{text:item.detail||""})))));
    }
    if (!items.length) box.append(h("div",{class:"card empty",text:t("Aucun signalement.","Nothing to review.")}));
  } catch(e) {box.textContent = e.message;}
}

function versionPanel(memory) {
  if (!memory.versions.length) return null;
  const select = title => h("select",{"aria-label":title},memory.versions.map((r,i)=>
    h("option",{value:r.id,text:"#"+(memory.versions.length-i)+" · "+new Date(r.ts*1000).toLocaleString(LOCALE)})));
  const left = select(t("Version initiale","From revision")), right = select(t("Version finale","To revision"));
  left.selectedIndex = Math.min(1,memory.versions.length-1);
  right.prepend(h("option",{value:"",text:t("Version actuelle","Current version")}));
  right.value="";
  const output=h("pre",{class:"changes","aria-live":"polite"});
  const render = async () => {
    const pair = [left.value,right.value];
    try {
      const res = await api("/api/diff",{path:memory.path,left:pair[0],right:pair[1]});
      if (left.value!==pair[0] || right.value!==pair[1]) return;
      output.replaceChildren(...(res.diff || t("Versions identiques","Identical versions")).split("\n").map(line =>
        h("span",{class:line.startsWith("+")?"added":line.startsWith("-")?"removed":"",text:line+"\n"})));
    } catch(e) {output.textContent=e.message;}
  };
  left.onchange = right.onchange = render;
  const panel = h("details",{class:"versions"},h("summary",{text:t("Comparer les versions","Compare versions")+" · "+memory.versions.length}),
    h("div",{class:"version-pick"},left," → ",right),output);
  panel.ontoggle = () => {if (panel.open) render();};
  return panel;
}

const VIEWS = ["fils", "qualite", "apercu", "reseau", "memoires", "activite", "agents", "relais"];
function currentView() { const v = location.hash.replace("#", ""); return VIEWS.includes(v) ? v : "apercu"; }

function showView() {
  const v = currentView();
  for (const name of VIEWS) $("#view-" + name).hidden = name !== v;
  for (const a of document.querySelectorAll(".tabs a")) {
    if (a.dataset.view === v) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
  }
  if (v !== "memoires") closeReader();
  if (v === "fils") loadWork();
  if (v === "qualite") loadAudit();
  if (v === "apercu") loadApercu();
  if (v === "reseau") loadReseau();
  if (v === "activite") loadSessions();
  if (v === "agents") loadAgents();
  if (v === "relais") loadRelais();
}

async function loadOverview() {
  state.overview = await api("/api/overview");
  state.home = state.overview.home;
  $("#counts").textContent = state.overview.total + t(" mémoires, ", " memories, ") + state.overview.stores.length + t(" dossiers", " folders");
  if (state.store !== "tous" && !state.overview.stores.some(s => s.label === state.store)) state.store = "tous";
  renderStores(); renderList();
  if (!state.mem) readerWelcome();
}

async function refreshAll(announce) {
  try {
    await loadOverview();
    if (state.query) onSearch();
    const v = currentView();
    if (v === "fils") loadWork(); else if (v === "qualite") loadAudit(); else if (v === "apercu") { if (!$("#view-apercu").hidden) loadApercu(); } else if (v === "reseau") loadReseau(); else if (v === "activite") loadSessions(); else if (v === "agents") loadAgents(); else if (v === "relais") loadRelais();
    if (v !== "agents") api("/api/agents").then(d => setHealth(d.healthy)).catch(() => {});
    if (announce) toast(t("Hub relu", "Hub reloaded"));
  } catch (e) {
    $("#counts").textContent = t("interface arrêtée : relancer mem ui", "interface stopped: run mem ui again");
    if (announce) toast(e.message);
  }
}

$("#q").addEventListener("input", onSearch);
$("#refresh").addEventListener("click", () => refreshAll(true));
window.addEventListener("hashchange", showView);
window.addEventListener("focus", () => {  // au retour sur l'onglet : relire le hub sans déranger la lecture en cours
  loadOverview().catch(() => {});
  api("/api/agents").then(d => setHealth(d.healthy)).catch(() => {});
});
// Mise à jour automatique des graphes (Aperçu et Réseau) : au retour sur l'onglet, puis toutes les minutes tant que la page est visible.
// Rien ne se redessine si les données n'ont pas changé, ni pendant qu'un point est survolé ou qu'un menu est ouvert.
const AUTO_MS = 60000;
async function autoRefresh() {
  if (document.hidden) return;
  if (document.querySelector(".plot.net.focus") || !$("#tip").hidden || (document.activeElement && document.activeElement.tagName === "SELECT")) return;
  const v = currentView();
  if (v !== "apercu" && v !== "reseau") return;
  try {
    const before = state.overview ? JSON.stringify(state.overview.stores) : "";
    await loadOverview();
    if (v === "reseau") await loadReseau(true);
    else { if (JSON.stringify(state.overview.stores) !== before) renderMemoryCharts(); await loadStats(true); }
  } catch (e) { /* l'interface est arrêtée : le bandeau le dit déjà */ }
}
setInterval(autoRefresh, AUTO_MS);
window.addEventListener("focus", autoRefresh);
document.addEventListener("visibilitychange", autoRefresh);
let resizeTimer = 0;
window.addEventListener("resize", () => {  // les graphes se redessinent à la largeur disponible
  clearTimeout(resizeTimer);
  resizeTimer = setTimeout(() => { if (currentView() === "apercu") { renderMemoryCharts(); renderActivityCharts(); }
    else if (currentView() === "reseau") { renderAgentNetwork(); renderMemoryNetwork(); } }, 150);
});
document.addEventListener("keydown", e => {
  if (e.key === "/" && document.activeElement !== $("#q") && !e.metaKey && !e.ctrlKey) { e.preventDefault(); $("#q").focus(); }
  else if (e.key === "Escape") {
    if (document.activeElement === $("#q") && $("#q").value) { $("#q").value = ""; onSearch(); }
    else closeReader();
  }
});

$("#q").value = "";
refreshAll(false).then(showView);
