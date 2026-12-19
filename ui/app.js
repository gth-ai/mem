"use strict";
// Interface locale du hub de mémoire partagée. Les actions confirmées passent par `mem ui`.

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

async function api(path, params, signal) {
  const url = new URL(path, location.origin);
  for (const [k, v] of Object.entries(params || {})) url.searchParams.set(k, v);
  const r = await fetch(url, { cache: "no-store", signal });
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
    onclick: () => showStore(key) },
    h("span", { text: label }), h("span", { class: "n", text: String(n) }));
  box.append(button("tous", t("Toutes les mémoires", "All memories"), state.overview.total));
  for (const [key, title] of GROUPS) {
    const stores = state.overview.stores.filter(s => s.group === key);
    if (!stores.length) continue;
    box.append(h("h2", { text: title }));
    for (const s of stores) box.append(button(s.label, s.label === "global" ? t("Mémoires globales", "Global memories") : s.label, s.memories.length, tilde(s.real || s.dir)));
  }
}

// The server resolves expiry and changes. Never infer verification from a source or a date.
const memoryKinds = {
  observation: t("Observation", "Observation"),
  hypothesis: t("Hypothèse", "Hypothesis"),
  decision: t("Décision", "Decision")
};
const reviewStates = {
  unverified: t("Non vérifiée", "Unverified"), verified: t("Vérifiée", "Verified"),
  disputed: t("Contestée", "Disputed"), retired: t("Retirée", "Retired"),
  superseded: t("Remplacée", "Superseded"), expired: t("Expirée", "Expired"),
  changed: t("À revérifier", "Check again"), invalid: t("Qualification invalide", "Invalid metadata")
};
const sourceDetails = [
  ["scope", t("Périmètre", "Scope"), t("Cible précise, par exemple staging", "Exact target, e.g. staging")],
  ["origin", t("Origine", "Origin"), t("Identifiant stable de la source initiale", "Stable ID of the original source")],
  ["source_revision", t("Révision de la source", "Source revision"), t("Référence courte, par exemple v3", "Short reference, e.g. v3")]
];

function qualificationLabel(q) {
  if (!q || ((!q.state || q.state === "unverified") && !q.kind && !q.source && !q.expires && !q.verified_on && !q.replacement)) return "";
  const kind = Object.hasOwn(memoryKinds, q.kind) ? memoryKinds[q.kind] : "";
  const status = q.state || "unverified";
  return [kind, Object.hasOwn(reviewStates, status) ? reviewStates[status] : reviewStates.invalid].filter(Boolean).join(" · ");
}

function qualificationBadge(q) {
  const text = qualificationLabel(q);
  if (!text) return null;
  const tone = q.state === "verified" ? "ok" : q.state === "unverified" && q.kind !== "hypothesis" ? "" : "warn";
  return h("span", {class:"qualification " + tone, text});
}

function qualificationDetails(q) {
  const badge = qualificationBadge(q);
  if (!badge && !q?.notice && !q?.target && !sourceDetails.some(([key]) => q?.[key])) return null;
  const field = (label, value) => value ? h("div", {}, h("dt", {text:label}), h("dd", {text:value})) : null;
  const notes = {
    changed: t("Le contenu a changé depuis sa vérification. Vérifie la source avant de réutiliser cette information.",
               "The content has changed since it was checked. Check the source before relying on it."),
    invalid: t("Contrôle les métadonnées du fichier Markdown avant de réutiliser cette information.",
               "Review the Markdown metadata before relying on this information.")
  };
  return h("div", {class:"qualification-details"}, badge,
    q.notice ? h("p", {class:"qualification-notice", text:q.notice}) :
      Object.hasOwn(notes, q.state) && h("p", {text:notes[q.state]}),
    q.target && h("button", {type:"button", class:"reference", onclick:() => openMemory(q.target)},
      t("Ouvrir la mémoire actuelle", "Open current memory")),
    h("dl", {}, field(t("Source", "Source"), q.source),
      sourceDetails.map(([key, label]) => field(label, q[key])),
      field(q.state === "verified" ? t("Vérifiée le", "Verified on") : t("Vérification passée", "Previous check"), q.verified_on),
      field(t("Échéance", "Expires"), q.expires), !q.target && field(t("Remplacée par", "Replaced by"), q.replacement)));
}

function postMemory(url, payload, signal) {
  return fetch(url, {
    method:"POST", mode:"same-origin", cache:"no-store", redirect:"error", signal,
    headers:{"Content-Type":"application/json", "X-Mem-Control":"1"}, body:JSON.stringify(payload)
  });
}

// Pick only from the existing overview. Ask the server for one exact, current note
// before showing its uses. Never search the session transcripts in this dialog.
function checkChoices(overview, folder) {
  const normalize = s => s.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();
  const stores = overview.stores.filter(s => s.group === "global" || s.group === "projets");
  const matches = folder ? stores.filter(s => s.real === folder || s.label === folder) : [];
  const items = stores.flatMap(s => s.memories.filter(m => m.qualification?.state !== "invalid").map(m => ({
    m, store:s, key:normalize([m.title, m.stem + ".md", s.label, storeName(s.label), m.desc].join(" "))
  }))).sort((a, b) => b.m.mtime - a.m.mtime);
  return {stores, selected:matches.length === 1 ? matches[0].dir : "",
    filter(dir, query) {
      const words = normalize(query).split(/\s+/).filter(Boolean);
      return items.filter(row => (!dir || row.store.dir === dir) && words.every(word => row.key.includes(word)));
    }};
}

function openCheckPicker({folder, memory} = {}) {
  if (document.querySelector(".ctl-dialog")) return;
  if (!state.overview) {
    toast(t("Les mémoires sont indisponibles. Actualise le hub.", "Memories unavailable. Refresh the hub."));
    return;
  }
  const opener = document.activeElement;
  const choices = checkChoices(state.overview, folder);
  const query = h("input", {type:"search", placeholder:t("Titre, fichier ou dossier", "Title, file or folder"),
    "aria-label":t("Chercher une mémoire", "Find a memory"), autocomplete:"off", spellcheck:"false"});
  const scope = h("select", {"aria-label":t("Dossier", "Folder")},
    h("option", {value:"", text:t("Tous les dossiers", "All folders")}),
    choices.stores.map(s => h("option", {value:s.dir, text:storeName(s.label)})));
  scope.value = choices.selected;
  const status = h("p", {role:"status", class:"picker-status"});
  const list = h("div", {class:"choice-list"});
  const fallback = h("p", {class:"picker-hint", hidden:!folder || !!choices.selected,
    text:t("Aucun dossier associé avec certitude. Choisis le dossier de la fiche.",
           "No exact folder match. Choose the folder containing the memory.")});
  const picker = h("section", {class:"check-choices"},
    h("h3", {text:t("Quelle mémoire veux-tu vérifier ?", "Which memory do you want to check?")}),
    fallback, h("div", {class:"choice-search"}, query, scope), status, list);
  const selected = h("div", {class:"chosen-memory"});
  const change = h("button", {class:"ghost", type:"button", onclick:choose},
    t("Changer de fiche", "Change memory"));
  const usages = [
    ["explain", t("Expliquer", "Explain")], ["test", t("Tester en isolation", "Test in isolation")],
    ["modify", t("Modifier", "Modify")], ["publish", t("Publier", "Publish")], ["delete", t("Supprimer", "Delete")]
  ];
  const use = h("fieldset", {class:"check-uses"}, h("legend", {text:t("Usage prévu", "Intended use")}),
    usages.map(([value, label]) => h("label", {}, h("input", {type:"radio", name:"use", value, required:true}),
      h("span", {text:label}))));
  const target = h("input", {type:"text", name:"target", maxlength:120, autocomplete:"off",
    placeholder:t("Par exemple production, sans secret", "E.g. production, without secrets")});
  const targetField = h("label", {class:"target-field", hidden:true}, t("Cible exacte", "Exact target"), target);
  const result = h("div", {role:"status", "aria-atomic":"true"});
  const ask = h("button", {type:"submit", class:"ctl-apply"}, t("Demander un avis", "Get guidance"));
  const form = h("form", {hidden:true, onsubmit:check},
    h("div", {class:"ctl-body"}, h("div", {class:"check-summary"}, selected, change),
      use, targetField, result),
    h("div", {class:"ctl-footer"}, ask));
  const dismiss = h("button", {type:"button", class:"ghost dismiss", onclick:() => box.close(),
    "aria-label":t("Fermer", "Close")}, "×");
  const box = h("dialog", {class:"ctl-dialog review-dialog before-dialog", "aria-labelledby":"check-heading",
    "aria-describedby":"check-intro"},
    h("div", {class:"check-head"}, h("h2", {id:"check-heading",text:t("Avant d’agir", "Before acting")}), dismiss),
    h("p", {id:"check-intro",text:t("Cet avis ne déclenche aucune action.", "This check does not perform any action.")}),
    picker, form);
  let pending, note;
  function reset() {
    pending?.abort();
    pending = null;
    ask.disabled = false;
    target.setCustomValidity("");
    result.replaceChildren();
  }
  function renderChoices() {
    reset();
    const rows = choices.filter(scope.value, query.value);
    list.replaceChildren();
    list.scrollTop = 0;
    status.textContent = rows.length ? plural(rows.length, t("fiche", "memory"), t("fiches", "memories")) :
      t("Aucune fiche trouvée.", "No memories found.");
    if (!rows.length && (query.value || scope.value)) {
      list.append(h("button", {type:"button", class:"ghost", onclick:() => {
        query.value = scope.value = "";
        choose();
      }}, t("Voir toutes les fiches", "Show all memories")));
    } else if (!rows.length) {
      list.append(h("p", {text:t("Ajoute une mémoire de projet ou une mémoire globale pour commencer.",
                                "Add a project or global memory to get started.")}));
    }
    for (const {m,store} of rows) {
      list.append(h("button", {type:"button", class:"choice", onclick:() => read(m.path)},
        h("span", {class:"choice-title", text:m.title}),
        h("span", {class:"choice-source", text:storeName(store.label) + " · " + m.stem + ".md"}),
        qualificationBadge(m.qualification)));
    }
  }
  function choose() {
    note = null;
    picker.hidden = false;
    form.hidden = true;
    form.reset();
    targetField.hidden = true;
    target.required = false;
    renderChoices();
    box.scrollTop = 0;
    query.focus();
  }
  async function read(path) {
    reset();
    const request = pending = new AbortController();
    status.textContent = t("Ouverture de la fiche…", "Opening memory…");
    try {
      const m = await api("/api/memory", {path}, request.signal);
      if (pending !== request || !box.open) return;
      if (m.path !== path || !m.reviewable || !m.revision) {
        status.textContent = t("Cette fiche est en lecture seule. Choisis une autre fiche.",
                               "This memory is read-only. Choose another one.");
        return;
      }
      showNote(m);
    } catch (e) {
      if (pending === request) status.textContent = t("Fiche indisponible. Actualise le hub ou choisis une autre fiche.",
                                                     "Memory unavailable. Refresh the hub or pick another memory.");
    }
  }
  function showNote(m) {
    reset();
    note = m;
    const store = choices.stores.find(s => s.memories.some(row => row.path === m.path));
    selected.replaceChildren(h("strong", {text:m.title}),
      h("small", {text:(store ? storeName(store.label) + " · " : "") + m.stem + ".md"}),
      h("small", {text:m.qualification?.scope ? t("Périmètre · ", "Scope · ") + m.qualification.scope : ""}));
    picker.hidden = true;
    form.hidden = false;
    box.scrollTop = 0;
    $("input", use).focus();
  }
  query.oninput = renderChoices;
  scope.onchange = () => { fallback.hidden = true; renderChoices(); };
  query.onkeydown = e => {
    if (e.key === "ArrowDown" || (e.key === "Enter" && !e.isComposing)) {
      e.preventDefault();
      $("button", list)?.focus();
    }
  };
  use.onchange = () => {
    reset();
    target.required = ["modify","publish","delete"].includes(form.elements.use.value);
    targetField.hidden = !target.required;
    target.value = "";
  };
  target.oninput = reset;
  const levels = {
    context:t("Pour information", "For context"), verify:t("À vérifier", "Check first"),
    stop:t("Point bloquant", "Stop"), matched:t("Relevés concordants", "Matching observations")
  };
  async function check(event) {
    event.preventDefault();
    if (pending || !box.open || !note) return;
    if (target.required && !target.value.trim()) {
      target.setCustomValidity(t("Précise la cible.", "Enter a target."));
      target.reportValidity();
      return;
    }
    const request = pending = new AbortController();
    ask.disabled = true;
    result.replaceChildren(h("p", {text:t("Vérification…", "Checking…")}));
    const unavailable = t("Avis indisponible. Rouvre la fiche et réessaie.", "Guidance unavailable. Reopen the memory and try again.");
    try {
      const response = await postMemory("/api/check", {path:note.path, revision:note.revision,
        use:form.elements.use.value, target:target.value.trim()}, request.signal);
      const data = await response.json();
      if (pending !== request || !box.open) return;
      if (!response.ok || data.error || !Object.hasOwn(levels, data.level) || !data.message) {
        result.replaceChildren(h("p", {class:"ctl-warning", text:data.error || unavailable}));
        return;
      }
      const warn = ["verify", "stop"].includes(data.level);
      result.replaceChildren(h("div", {class:warn ? "check-result ctl-warning" : "check-result"},
        h("strong", {text:levels[data.level]}),
        data.current && data.current !== note.stem && h("p", {text:t("Fiche actuelle · ", "Current memory · ") + data.current}),
        h("p", {text:data.message}), data.next && h("p", {text:data.next})));
    } catch (e) {
      if (pending === request && box.open) result.replaceChildren(h("p", {class:"ctl-warning", text:unavailable}));
    } finally {
      if (pending === request) {
        pending = null;
        ask.disabled = false;
        result.scrollIntoView({block:"nearest"});
      }
    }
  }
  const leave = () => box.close();
  window.addEventListener("hashchange", leave);
  box.addEventListener("close", () => {
    reset();
    window.removeEventListener("hashchange", leave);
    box.remove();
    if (!opener?.isConnected || !opener.getClientRects().length) $("#before-acting").focus();
  }, {once:true});
  document.body.append(box);
  box.showModal();
  if (memory?.reviewable && memory.revision) showNote(memory);
  else choose();
}

// Keep the exact revisions shown to the reviewer through the confirmation step.
function reviewMemory(m) {
  if (!m.reviewable || !m.revision || document.querySelector(".ctl-dialog")) return;
  const q = m.qualification || {}, choices = m.choices || [];
  const actions = {
    verified: t("Vérifier", "Verify"), disputed: t("Contester", "Dispute"),
    retired: t("Retirer", "Retire"), superseded: t("Remplacer", "Replace"),
    unverified: t("Retirer la validation", "Clear verification")
  };
  const option = (value, text) => h("option", {value, text});
  const field = (name, input) => h("label", {}, name, input);
  const select = (label, items) => h("select", {}, option("", label), Object.entries(items).map(([k,v]) => option(k,v)));
  const action = select(t("Choisir une action", "Choose an action"), actions);
  action.required = true;
  const kind = select(t("Non précisée", "Unspecified"), memoryKinds);
  if (Object.hasOwn(memoryKinds, q.kind)) kind.value = q.kind;
  const source = h("input", {type:"text", autocomplete:"off", maxlength:300, value:q.source || "",
    placeholder:t("Référence sans secret", "Reference without secrets")});
  const details = sourceDetails.map(([key, label, placeholder]) => ({
    key, label, input:h("input", {type:"text", name:key, autocomplete:"off", maxlength:120, placeholder,
      value:q[key] || "", "aria-describedby":"review-source-hint"})
  }));
  const expires = h("input", {type:"date", value:q.expires || "", "aria-describedby":"review-dates"});
  const replacement = h("select", {}, option("", t("Choisir une mémoire", "Choose a memory")),
    choices.map(c => option(c.name, c.title + " (" + c.name + ".md)")));
  const replaceField = field(t("Mémoire de remplacement dans ce dossier", "Replacement in this folder"), replacement);
  const noChoice = h("small", {text:t("Aucune mémoire de remplacement disponible dans ce dossier.",
                                      "No replacement is available in this folder.")});
  const sourceName = h("span");
  const fields = h("fieldset", {class:"review-fields"},
    field(t("Action", "Action"), action), field(t("Nature", "Kind"), kind),
    replaceField, noChoice, field(sourceName, source),
    field(t("Échéance", "Expiry"), expires),
    h("small", {id:"review-dates", text:t("Laisse la date vide pour supprimer l’échéance.", "Leave the date blank to clear expiry.")}),
    h("details", {open:details.some(d => d.input.value)},
      h("summary", {text:t("Périmètre et origine (facultatif)", "Scope and origin (optional)")}),
      h("small", {id:"review-source-hint", text:t("120 caractères par champ, sans secret.", "120 characters per field. Omit secrets.")}),
      details.map(d => field(d.label, d.input))));
  const heading = h("h2", {id:"review-heading", text:t("Réviser la fiche", "Review memory")});
  const cancel = h("button", {type:"button", class:"ghost", onclick:() => box.close()}, t("Annuler", "Cancel"));
  const next = h("button", {type:"button", class:"ctl-apply"}, t("Aperçu", "Preview"));
  const back = h("button", {type:"button", class:"ghost"}, t("Modifier", "Edit"));
  const save = h("button", {type:"button", class:"ctl-apply"}, t("Confirmer", "Confirm"));
  const footer = h("div", {class:"ctl-footer"}, cancel, next);
  const preview = h("div", {class:"review-preview", tabindex:"-1", hidden:true});
  const error = h("p", {class:"ctl-warning", role:"alert", hidden:true});
  const box = h("dialog", {class:"ctl-dialog review-dialog", "aria-labelledby":"review-heading"},
    heading, h("div", {class:"ctl-body"}, h("strong", {text:m.title}), h("small", {text:tilde(m.path)}),
      fields, preview, error), footer);
  let payload, saving = false;
  function configure() {
    const replace = action.value === "superseded";
    source.required = action.value === "verified";
    sourceName.textContent = source.required ? t("Source obligatoire", "Source required") : t("Source", "Source");
    replacement.required = replace;
    replaceField.hidden = !replace || !choices.length;
    noChoice.hidden = !replace || !!choices.length;
    next.disabled = replace && !choices.length;
    error.hidden = true;
  }
  action.onchange = configure;
  next.onclick = () => {
    const target = action.value === "superseded" && choices.find(c => c.name === replacement.value);
    kind.setCustomValidity(source.required && kind.value === "hypothesis" ?
      t("Une hypothèse doit changer de nature avant sa vérification.", "Change the kind before verifying a hypothesis.") : "");
    source.setCustomValidity(source.required && !source.value.trim() ? t("Indique une source.", "Provide a source.") : "");
    const today = new Date();
    today.setHours(0,0,0,0);
    expires.setCustomValidity(source.required && expires.value && new Date(expires.value + "T00:00:00") <= today ?
      t("Choisis une date future ou efface l’échéance.", "Choose a future date or clear expiry.") : "");
    if (![action, kind, source, expires, replacement, ...details.map(d => d.input)].every(control => control.reportValidity())) return;
    payload = {path:m.path, revision:m.revision, state:action.value, kind:kind.value,
      source:source.value.trim(), expires:expires.value,
      replacement:target ? target.name : "", replacement_revision:target ? target.revision : ""};
    for (const {key, input} of details) {
      if (input.value.trim() !== (q[key] || "")) payload[key] = input.value.trim();
    }
    // Preview the same inheritance rules as qualification.render without resending old evidence.
    const sourceChanged = payload.source !== (q.source || "");
    const after = {...q, ...payload};
    if (sourceChanged) after.origin = payload.origin || "";
    if (sourceChanged || Object.hasOwn(payload, "origin")) after.source_revision = payload.source_revision || "";
    const row = (name, value) => h("div", {}, h("dt", {text:name}), h("dd", {}, value));
    preview.replaceChildren(h("dl", {},
      row(t("Nouvel état", "New status"), reviewStates[payload.state]),
      row(t("Nature", "Kind"), memoryKinds[payload.kind] || t("Non précisée", "Unspecified")),
      row(t("Source", "Source"), payload.source || t("Aucune", "None")),
      details.filter(d => q[d.key] || after[d.key]).map(({key, label}) =>
        row(label, after[key] || h("span", {class:"qualification-notice", text:t("Suppression prévue", "Will be cleared")}))),
      row(t("Échéance", "Expiry"), payload.expires || t("Aucune", "None")),
      target && row(t("Remplacement", "Replacement"), target.title + " (" + target.name + ".md)")),
      h("p", {text:t("Les agents verront cette modification à la prochaine lecture. Le fichier reste dans son dossier.",
                     "Agents will see this change on their next read. The file stays in its folder.")}));
    fields.hidden = true;
    preview.hidden = false;
    error.hidden = true;
    heading.textContent = t("Confirmer la modification", "Confirm the change");
    footer.replaceChildren(cancel, back, save);
    preview.focus();
  };
  back.onclick = () => {
    payload = null;
    fields.hidden = false;
    preview.hidden = error.hidden = true;
    heading.textContent = t("Réviser la fiche", "Review memory");
    footer.replaceChildren(cancel, next);
    action.focus();
  };
  save.onclick = async () => {
    if (saving || !payload || !box.open) return;
    saving = save.disabled = cancel.disabled = back.disabled = true;
    error.hidden = true;
    save.textContent = t("Enregistrement…", "Saving…");
    try {
      const response = await postMemory("/api/review", payload);
      const result = await response.json();
      if (!response.ok || !result.ok) throw new Error(result.error || t("Modification refusée.", "Change refused."));
    } catch (e) {
      saving = save.disabled = cancel.disabled = back.disabled = false;
      save.textContent = t("Confirmer", "Confirm");
      error.textContent = e.message;
      error.hidden = false;
      back.focus();
      return;
    }
    box.close();
    await refreshAfterReview(m.path);
  };
  const leave = () => { if (!saving) box.close(); };
  window.addEventListener("hashchange", leave);
  box.addEventListener("cancel", e => { if (saving) e.preventDefault(); });
  box.addEventListener("close", () => { window.removeEventListener("hashchange", leave); box.remove(); }, {once:true});
  configure();
  document.body.append(box);
  box.showModal();
  action.focus();
}

async function refreshAfterReview(path) {
  try {
    await loadOverview();
    if (state.query) await searchMemories(state.query);
    if (currentView() === "memoires") {
      if (state.mem === path && document.body.classList.contains("reading")) {
        await openMemory(path);
        $("#reader .review-button")?.focus({preventScroll:true});
      }
    } else showView();
    toast(t("Fiche mise à jour", "Memory updated"));
  } catch (e) {
    toast(t("Fiche enregistrée. Actualise la page pour la relire.", "Memory saved. Refresh the page to read it."));
  }
}

function memoryItem(m, withStore) {
  return h("button", { class: "item", type: "button", "aria-current": String(state.mem === m.path), onclick: () => openMemory(m.path) },
    h("span", { class: "t", text: m.title }),
    qualificationBadge(m.qualification),
    m.qualification?.notice && h("span", {class:"qualification-notice", text:m.qualification.notice}),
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
  box.append(h("div", { class: "listhead" }, h("strong", { text: title }), h("span", { text: sub }),
    !withStore && HubLinks.badge("store", state.store)));
  if (state.query) box.append(AsideBridge.lookup(state.query));
  if (!items.length) box.append(h("div", { class: "empty", text: state.query ? t("Aucun résultat.", "No results.") : t("Aucune mémoire ici.", "No memory here.") }));
  for (const m of items) {
    if (m.kind === "session") {
      box.append(h("div", {class:"monitor-result"}, h("button", { class: "item", type: "button", onclick: () => {
        state.mem = null;
        document.body.classList.add("reading");
        const detail = h("div", { class: "inner detail" });
        $("#reader").replaceChildren(h("button", { class: "ghost back", type: "button", onclick: closeReader },
          t("Retour", "Back")), detail);
        fillSession(m, detail);
      } }, h("span", { class: "t", text: m.title }), h("span", { class: "d", text: tilde(m.cwd) }),
      h("span", { class: "meta" }, h("span", { class: "chip", text: t("Conversation", "Conversation") }),
      h("span", { class: "chip agent " + m.agent, text: m.label }), ago(m.last))), HubLinks.session(m)));
    } else box.append(memoryItem(m, withStore));
  }
}

function readerWelcome() {
  const o = state.overview;
  const project = !state.query && o.stores.find(s => s.label === state.store);
  if (project) {
    const path = project.real || project.dir;
    $("#reader").replaceChildren(h("div", {class:"inner empty"},
      h("h1", {text:storeName(project.label)}),
      h("p", {}, plural(project.memories.length, t("mémoire", "memory"), t("mémoires", "memories"))),
      h("div", {class:"monitor-links"}, HubLinks.badge("store", project.label),
        h("a", {class:"ghost", href:route("reseau", {store:project.label})}, t("Voir le réseau", "View network"))),
      h("div", {class:"pathrow"}, h("code", {text:tilde(path)}), copyButton(path, t("Chemin", "Path")))));
    return;
  }
  $("#reader").replaceChildren(h("div", { class: "inner empty" },
    h("h1", { text: t("Une seule mémoire pour tous les agents", "One memory for every agent") }),
    h("p", { text: o.total + t(" mémoires dans ", " memories in ") + o.stores.length + t(" dossiers. Les fichiers restent là où chaque agent les écrit ; le hub les relie et les indexe.", " folders. The files stay where each agent writes them; the hub links and indexes them.") }),
    h("p", { text: t("Choisis une mémoire à gauche, ou cherche un mot dans la barre du haut.", "Pick a memory on the left, or search for a word in the top bar.") }),
    h("div", { class: "pathrow" }, h("code", { text: tilde(o.hub) }), copyButton(o.hub, t("Chemin du hub", "Hub path")))));
}

let memoryRequest = 0, readerNote = null;

async function openMemory(path) {
  const request = ++memoryRequest;
  readerNote = null;
  state.mem = path;
  document.body.classList.add("reading");
  if (currentView() !== "memoires") location.hash = "#memoires";
  renderList();
  const box = $("#reader");
  try {
    const m = await api("/api/memory", { path });
    if (state.mem !== path || request !== memoryRequest) return;
    readerNote = m;
    const store = state.overview.stores.find(s => s.memories.some(x => x.path === path));
    const inner = h("div", { class: "inner" },
      h("button", { class: "ghost back", type: "button", onclick: closeReader }, t("Retour à la liste", "Back to the list")),
      h("h1", { text: m.title }),
      qualificationDetails(m.qualification),
      m.desc && m.desc !== m.title ? h("p", { class: "desc", text: m.desc }) : null,
      h("div", { class: "meta" },
        store ? h("span", { class: "chip", text: store.label }) : null,
        store && HubLinks.badge("store", store.label),
        m.type ? h("span", { class: "chip", text: typeName(m.type) }) : null,
        m.author ? h("span", { class: "chip agent " + m.author.toLowerCase(), text: t("notée par ", "noted by ") + agentName(m.author) }) : null,
        h("span", { text: t("modifiée ", "modified ") + ago(m.mtime) })),
      m.reviewable && m.revision ? h("div", {class:"review-actions"},
        h("button", {type:"button", class:"ghost check-button", "aria-haspopup":"dialog", onclick:() => openCheckPicker({memory:m})}, t("Avant d’agir", "Before acting")),
        m.webSources?.length > 0 && h("button", {type:"button", class:"ghost aside-web", onclick:() => AsideBridge.webCheck(m)}, t("Vérifier la source", "Check source")),
        h("button", {type:"button", class:"ghost aside-share", onclick:() => AsideBridge.share(m)}, t("Partager avec Aside", "Share with Aside")),
        h("button", {type:"button", class:"ghost review-button", onclick:() => reviewMemory(m)}, t("Réviser la fiche", "Review memory")),
        h("a", {href:"#qualite"}, t("Voir les signalements", "View review queue"))) :
        h("div", {class:"read-only-note"}, t("Lecture seule. Le contrôle s’applique aux fiches de projet et aux fiches globales compatibles.",
                                            "Read only. Checks are available for eligible project and global memories.")),
      h("div", { class: "pathrow" }, h("code", { text: tilde(m.path) }), copyButton(m.path, t("Chemin", "Path"))),
      versionPanel(m), markdown(stripFrontmatter(m.text)));
    box.replaceChildren(inner);
    box.scrollTop = 0;
  } catch (e) {
    if (state.mem !== path || request !== memoryRequest) return;
    box.replaceChildren(h("div", { class: "inner empty", text: t("Cette mémoire n'est plus lisible : ", "This memory can no longer be read: ") + e.message }));
  }
}

function closeReader() { document.body.classList.remove("reading"); }

let searchTimer = 0, searchRequest = 0;
async function searchMemories(q) {
  const request = ++searchRequest;
  const r = await api("/api/search", {q});
  if (request !== searchRequest || r.q !== state.query) return;
  state.results = r.results;
  renderList();
}
function onSearch() {
  if (currentView() === "memoires" && viewArgs().has("store")) history.replaceState(null, "", "#memoires");
  const q = $("#q").value.trim();
  state.query = q;
  clearTimeout(searchTimer);
  if (!q) { state.results = null; renderStores(); renderList(); return; }
  if (currentView() !== "memoires") location.hash = "#memoires";
  closeReader();
  state.results = null; renderStores(); renderList();
  searchTimer = setTimeout(async () => {
    try { await searchMemories(q); }
    catch (e) { toast(e.message); }
  }, 160);
}

// ───────── vue Activité ─────────

const AGENTS = [["tous", t("Tous les agents", "All agents")], ["claude", "Claude Code"], ["codex", "Codex"], ["agy", "Antigravity"], ["grok", "Grok"], ["gemini", "Gemini CLI"]];

function renderFilters() {
  const box = $("#act-filters");
  box.replaceChildren();
  for (const [key, label] of AGENTS) box.append(h("button", { class: "toggle", type: "button", "aria-pressed": String(state.agent === key),
    onclick: () => { state.agent = key; history.replaceState(null, "", key === "tous" ? "#activite" : route("activite", {agent:key})); renderFilters(); renderSessions(); } }, label));
  box.append(h("span", { class: "sep" }));
  for (const d of [7, 14, 30]) box.append(h("button", { class: "toggle", type: "button", "aria-pressed": String(state.days === d),
    onclick: () => { state.days = d; loadSessions(); } }, d + t(" jours", " days")));
}

async function loadSessions() {
  const box = $("#sessions"), args = viewArgs(), agent = args.get("agent"), id = args.get("id");
  const current = location.hash, days = state.days;
  if (id) {
    // Exact lookup also reaches sessions outside the latest 80 results.
    $("#act-filters").replaceChildren(h("a", {href:"#activite", class:"monitor-return"}, t("Toutes les sessions", "All sessions")));
    box.replaceChildren(h("p", {class:"hint", text:t("Lecture de la session", "Reading the session")}));
    $("#view-activite").scrollTop = 0;
    try {
      if (!Object.hasOwn(SERIES, agent)) throw new Error();
      const s = await api("/api/session", {agent, id});
      if (current !== location.hash) return;
      const detail = h("div", {class:"detail"});
      box.replaceChildren(h("article", {class:"card work-card"}, h("h2", {text:s.title}),
        h("div", {class:"meta"}, h("span", {class:"chip agent " + agent, text:s.label}),
          tilde(s.cwd), ago(s.last), HubLinks.session(s)), detail));
      renderSessionDetail(s, detail);
    } catch (e) {
      if (current === location.hash) box.replaceChildren(h("p", {class:"empty",
        text:t("Cette conversation n’est plus disponible.", "This conversation is no longer available.")}));
    }
    return;
  }
  state.agent = Object.hasOwn(SERIES, agent) ? agent : "tous";
  renderFilters();
  if (!state.sessions || !$(".session", box)) box.replaceChildren(h("div", { class:"empty", text:t("Lecture des historiques des agents", "Reading the agents' histories") }));
  try {
    const d = await api("/api/sessions", {days});
    if (days !== state.days || currentView() !== "activite" || viewArgs().has("id")) return;
    state.sessions = d.sessions; renderSessions();
  } catch (e) { if (current === location.hash && days === state.days) box.replaceChildren(h("div", { class:"empty", text:e.message })); }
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
      HubLinks.session(s), detail);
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
  const key = s.agent + ":" + s.id;
  detail.dataset.source = key;
  try {
    const d = await api("/api/session", { agent: s.agent, id: s.id });
    if (detail.dataset.source === key) renderSessionDetail(d, detail);
  } catch (e) { if (detail.dataset.source === key) detail.replaceChildren(h("p", { class: "hint", text: e.message })); }
}

function renderSessionDetail(d, detail) {
  const kids = [];
  if (d.users.length) kids.push(h("h3", { text: t("Dernières demandes", "Latest requests") }), h("ol", {}, d.users.map(u => h("li", { text: u.text }))));
  if (d.answer) kids.push(h("h3", { text: t("Dernière réponse de l'agent", "Latest answer from the agent") }), h("div", { class: "answer" }, markdown(d.answer)));
  if (!d.users.length && !d.answer) kids.push(h("p", { class: "hint", text: t("Aucun échange lisible dans cette session.", "No readable exchange in this session.") }));
  kids.push(h("h3", { text: t("Reprendre", "Resume") }),
    h("div", { class: "cmd" }, h("code", { text: d.resume }), copyButton(d.resume, t("Commande", "Command")),
      Controls.resumeButton(d)),
    d.native ? h("div", { class: "cmd" }, h("code", { text: d.native }), copyButton(d.native, t("Commande", "Command"))) :
      h("p", {class:"hint"}, t("La reprise directe de cette conversation n’est pas disponible.", "Direct resume is unavailable for this conversation.")));
  if (d.artifacts && d.artifacts.length) kids.push(h("h3", { text: t("Documents de travail", "Working documents") }),
    h("ol", {}, d.artifacts.map(a => h("li", {}, h("code", { text: tilde(a) })))));
  detail.replaceChildren(...kids);
}

// ───────── vues Agents et Relais ─────────

async function loadAgents() {
  const box = $("#agents");
  try {
    const d = await api("/api/agents");
    setHealth(d.healthy);
    const stats = h("div", { class: "stats" }, d.activity.map(a => h("div", { class: "card stat" },
      h("div", { class: "k", text: a.agent }), h("div", { class: "v", text: String(a.count) }),
      h("div", { class: "s", text: t("sessions sur 30 jours, dernière ", "sessions over 30 days, latest ") + ago(a.last) }),
      HubLinks.badge("agent", agentKey(a.agent)))));
    const groups = [];
    for (const r of d.rows) { let g = groups.find(x => x.name === r.group); if (!g) groups.push(g = { name: r.group, rows: [] }); g.rows.push(r); }
    box.replaceChildren(stats, ...groups.map(g => h("div", { class: "card group" }, h("h2", { text: g.name }),
      g.rows.map(r => h("div", { class: "row" },
        h("span", { class: "a" }, r.agent, ["Hermes", "OpenClaw"].includes(r.agent) && HubLinks.badge("agent", r.agent.toLowerCase())), h("span", { class: "h", text: r.how }),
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
      box.replaceChildren(h("div", { class:"empty", role:"status" },
        t("Aucun relais pour le moment. Pour laisser une note au prochain agent, utilise ",
          "No handoffs yet. To leave a note for the next agent, use "),
        h("code", { text:t("mem handoff \"état, prochaine étape, blocages\"", "mem handoff \"status, next step, blockers\"") }), "."));
      return;
    }
    const day = new Intl.DateTimeFormat(LOCALE, {day:"numeric", month:"short", year:"numeric"});
    const hour = new Intl.DateTimeFormat(LOCALE, {hour:"2-digit", minute:"2-digit"});
    box.replaceChildren(h("ol", {class:"handoffs", role:"list"}, d.notes.map(n => {
      const path = tilde(n.where);
      const project = path === "~" ? t("Dossier personnel", "Home folder")
        : path.split(/[\\/]/).filter(Boolean).pop() || path || t("Dossier inconnu", "Unknown folder");
      const date = new Date(n.ts * 1000);
      const agent = agentKey(n.agent);
      const check = t("Avant d’agir", "Before acting");
      return h("li", {class:"note"},
        n.ts ? h("time", {datetime:date.toISOString(), title:ago(n.ts)},
          h("span", {text:day.format(date)}), h("span", {text:hour.format(date)}))
          : h("span", {class:"undated", text:t("Sans date", "Undated")}),
        h("div", {class:"note-body"},
          h("div", {class:"note-heading"}, h("h2", {text:project}),
            h("span", {class:"chip agent " + (Object.hasOwn(SERIES, agent) ? agent : "other"),
              text:n.agent || t("Agent inconnu", "Unknown agent")}), HubLinks.session({agent, id:n.session})),
          h("p", {text:n.text}),
          h("div", {class:"note-source"}, path !== project && h("span", {text:path}),
            n.session && h("span", {title:n.session, text:"Session " + n.session.slice(0,8)}))),
        h("button", {type:"button", class:"ghost note-check", "aria-haspopup":"dialog",
          "aria-label":check + " · " + project,
          title:t("Choisir une fiche pour ", "Choose a memory for ") + project,
          onclick:() => openCheckPicker({folder:n.where})}, check));
    })));
  } catch {
    box.replaceChildren(h("div", {class:"empty", role:"status"},
      t("Impossible de charger les relais. ", "Could not load handoffs. "),
      h("button", {class:"ghost", type:"button", onclick:loadRelais}, t("Réessayer", "Retry"))));
  }
}

// ───────── vue Aperçu : chiffres et graphes ─────────

const TYPE_LABEL = { project: t("Projet", "Project"), feedback: t("Consigne de travail", "Working instruction"), reference: t("Référence", "Reference"), user: t("Profil", "Profile"), "": t("Sans type", "No type") };
function typeName(k) { return TYPE_LABEL[k] ? TYPE_LABEL[k].toLowerCase() : k; }
function agentName(k) { const a = AGENTS.find(([key]) => key === String(k).toLowerCase()); return a ? a[1] : k; }
function agentKey(label) { return AGENTS.find(([, name]) => name === label)?.[0] || label.toLowerCase(); }
const SERIES = { claude: "s1", codex: "s2", agy: "s3", grok: "s4", gemini: "s5" };   // la couleur suit l'agent, jamais son rang
const DAY = 86400;

function tile(label, value, sub) {
  return h("div", { class: "card stat" }, h("div", { class: "k", text: label }),
    h("div", { class: "v", text: HubCharts.fmt(value) }), sub ? h("div", { class: "s", text: sub }) : null);
}

function shortDay(iso) { const d = new Date(iso + "T12:00:00"); return d.getDate() + " " + d.toLocaleDateString(LOCALE, { month: "short" }).replace(".", ""); }
function longDay(iso) { return new Date(iso + "T12:00:00").toLocaleDateString(LOCALE, { weekday: "long", day: "numeric", month: "long" }); }

function showStore(label) {
  const target = route("memoires", {store:label});
  if (location.hash !== target) location.hash = target;
  else selectStore(label);
}

function selectStore(label) {
  if (!state.overview) return;
  if (state.store === label && !state.query && state.mem &&
      state.overview.stores.some(s => s.label === label && s.memories.some(m => m.path === state.mem))) return;
  const found = label === "tous" || state.overview.stores.some(s => s.label === label);
  state.store = found ? label : "tous";
  if (!found) toast(t("Dossier introuvable.", "Folder unavailable."));
  state.query = ""; $("#q").value = ""; state.results = null;
  clearTimeout(searchTimer);
  closeReader();
  state.mem = null;
  renderStores(); renderList(); readerWelcome();
  $("#list").scrollTop = $("#view-memoires").scrollTop = 0;
  $("#stores [aria-pressed=true]")?.scrollIntoView({block:"nearest", inline:"nearest"});
}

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
  HubLinks.network();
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
  pick.onchange = () => {
    state.netStore = pick.value;
    history.replaceState(null, "", pick.value === "tous" ? "#reseau" : route("reseau", {store:pick.value}));
    renderMemoryNetwork();
  };
  $("#net-scope").replaceChildren(...(sel === "tous" ? [] : [HubLinks.badge("store", sel)]));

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
    const status = [qualificationLabel(n.qualification), n.qualification?.notice].filter(Boolean).join(" · ");
    const heading = n.title + " (" + storeName(n.store) + ")" + (status ? " · " + status : "");
    nodes.push({ id: n.id, cls: "mem", r: 4 + Math.min(6, k * 0.8), label: cut(n.title, 30), show: !all || k >= 4, store: n.store,
      onClick: () => openMemory(n.id), aria: heading + ", " + plural(k, t("renvoi", "link"), t("renvois", "links")) + t(". Ouvrir.", ". Open."),
      tip: () => ({ head: heading,
        rows: (near.get(n.id) || []).slice(0, 6).map(id => ({ key: "kmem", label: cut(byId.get(id).title, 38), value: qualificationLabel(byId.get(id).qualification) }))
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
    table: () => HubCharts.dataTable([t("Mémoire", "Memory"), t("Qualification", "Review status"), t("Renvois", "Links")], mems.slice().sort((a, b) => deg(b.id) - deg(a.id) || a.title.localeCompare(b.title, "fr"))
      .map(n => [n.title + " (" + storeName(n.store) + ")", qualificationLabel(n.qualification), deg(n.id)]))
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
    if (days === state.netDays && !(quiet && sig === state.netSig)) {
      state.net = d; state.netSig = sig; renderAgentNetwork(); renderMemoryNetwork();
      if (!quiet && currentView() === "reseau" && viewArgs().get("store") === state.netStore) {
        $("#net-store").scrollIntoView({block:"center"});
      }
    }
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
    }},h("span",{class:"chip agent "+s.agent,text:agentName(s.agent)}), " ",s.id.slice(0,8)), HubLinks.session(s))));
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
  const box = $("#work"), routeKey = location.hash, focus = viewArgs().get("thread");
  try {
    const {threads} = await api("/api/work");
    if (routeKey !== location.hash) return;
    if (focus) {
      $("#work-filters").replaceChildren(h("a", {class:"monitor-return",href:"#fils"}, t("Tous les fils", "All threads")));
      const row = threads.find(r => r.key === focus);
      box.replaceChildren(row ? threadCard(row) : h("p", {class:"empty", text:t("Ce fil n’est plus disponible.", "This thread is no longer available.")}));
      $("#view-fils").scrollTop = 0;
      return;
    }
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
  } catch(e) {if (routeKey === location.hash) box.textContent = e.message;}
}

async function loadAudit() {
  const box = $("#audit");
  const names = {correction:t("Renvois à vérifier","References to review"), qualification:t("Informations à vérifier","Information to check"),
    conflict:t("Contradictions possibles","Possible contradictions"),duplicate:t("Doublons","Duplicates"),
    similar:t("Contenu similaire","Similar content"), stale:t("Échéance ou ancienneté","Expiry or age"),
    broken:t("Renvois sans cible","Broken links"), ambiguous:t("Renvois ambigus","Ambiguous links")};
  try {
    const {items} = await api("/api/audit");
    const folders = new Map((state.overview?.stores || []).flatMap(s => s.memories.map(m => [m.path, s.label])));
    const link = path => h("button",{type:"button",class:"reference",title:tilde(path),onclick:()=>openMemory(path),
      text:path.split(/[\\/]/).pop()});
    box.replaceChildren();
    for (const [kind,label] of Object.entries(names)) {
      const group = items.filter(row=>row.kind===kind);
      if (!group.length) continue;
      box.append(h("section",{class:"card work-card"},h("h2",{text:label+" · "+group.length}),
        group.map(item=>h("div",{class:"finding"},link(item.path),item.other?link(item.other):null,
          HubLinks.badge("store", folders.get(item.path)),
          item.other && folders.get(item.other) !== folders.get(item.path) && HubLinks.badge("store", folders.get(item.other)),
          kind === "qualification" ? qualificationBadge({state:item.detail}) : h("span",{text:item.detail||""})))));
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

const VIEWS = ["fils", "qualite", "apercu", "direct", "reseau", "memoires", "activite", "agents", "relais"];
function currentView() { const v = location.hash.slice(1).split("?")[0]; return VIEWS.includes(v) ? v : "apercu"; }
function viewArgs() { return new URLSearchParams(location.hash.split("?")[1] || ""); }
function route(view, params) { return "#" + view + "?" + new URLSearchParams(params); }

// Les vues historiques conservent leurs propres filtres et leur défilement.
// Un seul relevé léger alimente leurs liens, sans recharger les conversations.
const HubLinks = (() => {
  const index = new Map();
  let loading = false, lastRead = 0, timer;
  const sessionKey = (agent, sid) => agent + ":" + sid;
  function indexGroup(field, value, g) {
    if (!value) return;
    const key = field + ":" + value;
    if (!index.has(key)) index.set(key, []);
    index.get(key).push(g);
  }
  function decorate(a) {
    const {field, key, prefix} = a.dataset;
    const matches = index.get(field + ":" + key);
    a.hidden = !matches;
    if (!matches) { a.removeAttribute("href"); return; }
    const g = matches[0], single = matches.length === 1;
    const params = single ? {pid:g.pid, start:g.start} : field === "sid" ? {sid:g.sid} : {[field]:key};
    a.href = route("direct", params);
    a.title = (single ? [agentName(g.agent), g.title, Live.memory(g.rss)].filter(Boolean).join(" · ")
      : plural(matches.length, t("session", "session"), t("sessions", "sessions")));
    const label = prefix || (field === "sid" && single ? t("En direct", "Live") : matches.length + t(" en direct", " live"));
    if (a.textContent !== label) a.textContent = label;
    a.setAttribute("aria-label", label + " · " + a.title);
  }
  function badge(field, key, prefix) {
    if (!key) return null;
    const a = h("a", {class:"monitor-badge", "data-field":field, "data-key":key, "data-prefix":prefix});
    decorate(a);
    return a;
  }
  function session(s) { return s.id && s.agent ? badge("sid", sessionKey(s.agent, s.id)) : null; }
  function links(g) {
    const nav = h("div", {class:"monitor-links"});
    const link = (label, view, params) => nav.append(h("a", {class:"ghost", href:route(view, params)}, label));
    if (g.session && g.sid) link(t("Conversation", "Conversation"), "activite", {agent:g.agent, id:g.sid});
    else if (Object.hasOwn(SERIES, g.agent)) link(t("Activité · ", "Activity · ") + agentName(g.agent), "activite", {agent:g.agent});
    if (g.thread?.key) link(t("Fil · ", "Thread · ") + g.thread.name, "fils", {thread:g.thread.key});
    if (g.store) {
      link(t("Mémoires", "Memories"), "memoires", {store:g.store});
      link(t("Réseau", "Network"), "reseau", {store:g.store});
    }
    return nav.childElementCount ? nav : null;
  }
  function network() {
    const box = $("#net-now");
    const links = [];
    for (const f of state.net?.folders || []) {
      const matches = index.get("cwd:" + f.path);
      if (!matches) continue;
      // Never infer a match from a folder name or put an absolute path in the URL.
      if (f.store && matches.every(g => g.store === f.store)) links.push(badge("store", f.store, tilde(f.path)));
      else for (const g of matches) links.push(badge("pid", g.pid + "-" + g.start,
        tilde(f.path) + (matches.length > 1 ? " · PID " + g.pid : "")));
    }
    const key = JSON.stringify(links.map(a => [a.dataset.key, a.textContent]));
    if (key === box.dataset.key) return;
    box.dataset.key = key;
    box.hidden = !links.length;
    box.replaceChildren(h("strong", {}, t("Dossiers en direct", "Live folders")), ...links);
  }
  function update(data) {
    lastRead = Date.now();
    const ready = data?.supported && data.running && data.ts && lastRead / 1000 - data.ts <= Math.max(60, data.interval * 3);
    const groups = ready ? data.groups.filter(g => g.kind === "agent") : [];
    index.clear();
    for (const g of groups) {
      indexGroup("agent", g.agent, g);
      if (g.sid && g.session) indexGroup("sid", sessionKey(g.agent, g.sid), g);
      indexGroup("pid", g.pid + "-" + g.start, g);
      indexGroup("store", g.store, g);
      indexGroup("cwd", g.cwd, g);
    }
    for (const a of document.querySelectorAll("a.monitor-badge")) decorate(a);
    network();
    const count = $("#nav-now"), banner = $("#ov-now");
    const total = plural(groups.length, t("session ouverte", "open session"), t("sessions ouvertes", "open sessions"));
    const system = data?.system;
    const warning = ready && ["warn","critical"].includes(system.pressure);
    const pressure = ready ? t("Pression mémoire ", "Memory pressure · ") + Live.pressure(system.pressure).toLowerCase() : "";
    banner.classList.toggle("normal", !!ready && system.pressure === "normal");
    count.hidden = !ready;
    count.classList.toggle("warning", !!warning);
    count.textContent = String(groups.length);
    const unavailable = !data || data.enabled ? t("Relevé indisponible", "Sample unavailable") :
      data.supported ? t("Suivi désactivé", "Monitoring off") : t("Suivi non disponible", "Monitoring unavailable");
    count.parentNode.title = ready ? total + " · " + pressure : unavailable;
    count.parentNode.setAttribute("aria-label", t("En direct", "Live") + " · " + count.parentNode.title);
    banner.hidden = false;
    banner.classList.toggle("warning", !!warning);
    const metric = (name, value) => h("span", {}, name, " ", h("strong", {}, value));
    banner.replaceChildren(h("span", {class:"monitor-title"}, t("En direct", "Live")),
      ...(ready ? [h("strong", {}, total), metric(t("Processeur", "CPU"), Live.cpu(system.cpu)), metric(t("Mémoire", "Memory"), Live.memory(system.ram_used)),
        metric(t("Sur disque", "Swap"), Live.memory(system.swap_used)), h("span", {class:"monitor-pressure"}, pressure)]
        : [h("span", {}, unavailable)]),
      h("span", {class:"monitor-more"}, t("Voir le suivi →", "View monitor →")));
  }
  async function refresh() {
    clearTimeout(timer);
    if (loading || document.hidden || currentView() === "direct") return;
    const remaining = 15000 - (Date.now() - lastRead);
    if (remaining > 0 && remaining <= 15000) { timer = setTimeout(refresh, remaining); return; }
    loading = true;
    const before = lastRead;
    try {
      const d = await api("/api/monitor", {brief:1});
      if (lastRead === before && currentView() !== "direct") update(d);
    } catch (e) {
      if (lastRead === before && currentView() !== "direct") update(null);
    } finally { loading = false; timer = setTimeout(refresh, 15000); }
  }
  return {badge, session, links, network, update, refresh};
})();

function showView() {
  const v = currentView(), args = viewArgs();
  $("#view-select").value = v;
  for (const name of VIEWS) $("#view-" + name).hidden = name !== v;
  for (const a of document.querySelectorAll(".tabs a")) {
    if (a.dataset.view === v) {
      a.setAttribute("aria-current", "page");
    } else a.removeAttribute("aria-current");
  }
  if (v === "direct") {
    HubLinks.refresh();
    const pid = Number(args.get("pid")), start = Number(args.get("start"));
    if (Number.isSafeInteger(pid) && pid > 0 && Number.isSafeInteger(start) && start > 0) return Live.focus(pid, start);
    for (const field of ["agent","sid","store"]) if (args.get(field)) return Live.filter(field, args.get(field));
    return Live.load();
  }
  if (v === "memoires" && args.has("store")) selectStore(args.get("store"));
  if (v === "fils") loadWork();
  if (v === "qualite") loadAudit();
  if (v === "apercu") loadApercu();
  if (v === "reseau") { state.netStore = args.get("store") || "tous"; loadReseau(); }
  if (v === "activite") loadSessions();
  if (v === "agents") loadAgents();
  if (v === "relais") loadRelais();
  HubLinks.refresh();
}

async function loadOverview() {
  state.overview = await api("/api/overview");
  state.home = state.overview.home;
  $("#counts").textContent = state.overview.total + t(" mémoires, ", " memories, ") + state.overview.stores.length + t(" dossiers", " folders");
  if (state.store !== "tous" && !state.overview.stores.some(s => s.label === state.store)) state.store = "tous";
  renderStores(); renderList();
  if (!state.mem && !(state.query && $("#reader .detail"))) readerWelcome();
}

async function refreshAll(announce) {
  const initial = location.hash;
  if (currentView() === "direct") showView();
  try {
    await loadOverview();
    if (location.hash !== initial) return;
    const v = currentView();
    if (v === "memoires" && state.query && !viewArgs().has("store")) onSearch();
    if (v !== "direct") showView();
    if (announce && v === "memoires" && state.mem) await openMemory(state.mem);
    if (v !== "agents") api("/api/agents").then(d => setHealth(d.healthy)).catch(() => {});
    if (announce) toast(t("Hub relu", "Hub reloaded"));
  } catch (e) {
    $("#counts").textContent = t("interface arrêtée : relancer mem ui", "interface stopped: run mem ui again");
    if (announce) toast(e.message);
  }
}

// Use the same routes and translated labels at every width.
const viewIcons = {
  apercu: "M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z",
  direct: "M2 12h5l3-9 4 18 3-9h5",
  activite: "M3 11a9 9 0 1 1 2 7M3 5v6h6M12 7v5l3 2",
  fils: "M5 7v10M5 7a2.5 2.5 0 1 0 0-5 2.5 2.5 0 1 0 0 5M5 22a2.5 2.5 0 1 0 0-5 2.5 2.5 0 1 0 0 5M5 11c0 4 14 0 14 6M19 22a2.5 2.5 0 1 0 0-5 2.5 2.5 0 1 0 0 5",
  relais: "M3 7h17l-4-4m4 4-4 4m5 6H4l4-4m-4 4 4 4",
  memoires: "M3 4h5v16H3zM8 4h5v16H8zM14 5l4-1 4 15-4 1z",
  qualite: "M4 4h16v16H4zM8 12l3 3 5-6",
  reseau: "M5 9a3 3 0 1 0 0-6 3 3 0 1 0 0 6M19 9a3 3 0 1 0 0-6 3 3 0 1 0 0 6M12 21a3 3 0 1 0 0-6 3 3 0 1 0 0 6M8 6h8M6 9l4 6m8-6-4 6",
  agents: "M4 7h16v12H4zM12 3v4M2 11v4m20-4v4M9 11v2m6-2v2m-6 3h6"
};
for (const link of document.querySelectorAll(".tabs a")) {
  const view = link.dataset.view;
  $("#view-select").append(h("option", {value:view, text:link.textContent}));
  link.prepend(svgEl("svg", {"aria-hidden":"true", viewBox:"0 0 24 24"}, svgEl("path", {d:viewIcons[view]})));
}
$("#view-select").onchange = e => { location.hash = "#" + e.target.value; };
$("#before-acting").onclick = () => {
  const reading = currentView() === "memoires" && $("#reader").getClientRects().length > 0;
  const memory = reading && readerNote?.path === state.mem ? readerNote : null;
  const folder = currentView() === "memoires" && !state.query && state.store !== "tous" ? state.store : "";
  openCheckPicker({folder, memory});
};
$("#q").addEventListener("input", onSearch);
$("#refresh").addEventListener("click", () => refreshAll(true));
window.addEventListener("hashchange", showView);
document.addEventListener("visibilitychange", HubLinks.refresh);
window.addEventListener("focus", () => {  // au retour sur l'onglet : relire le hub sans déranger la lecture en cours
  if (!["apercu", "reseau"].includes(currentView())) loadOverview().catch(() => {});
  HubLinks.refresh();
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
  if (e.target.closest("dialog")) return;
  if (e.key === "/" && !e.target.matches("input, textarea, select") && !e.metaKey && !e.ctrlKey) { e.preventDefault(); $("#q").focus(); }
  else if (e.key === "Escape") {
    if (document.activeElement === $("#q") && $("#q").value) { $("#q").value = ""; onSearch(); }
    else closeReader();
  }
});

$("#q").value = "";
refreshAll(false);
