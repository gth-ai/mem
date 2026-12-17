"use strict";
// Les sessions et les services restent distincts. Les actions se trouvent dans Controls.
const Live = (() => {
  const root = document.getElementById("view-direct");
  const el = id => document.getElementById("live-" + id);
  const pressures = { normal: t("Normale", "Normal"), warn: t("Élevée", "High"),
    critical: t("Critique", "Critical"), unknown: t("Inconnue", "Unknown") };
  const states = { active: t("Activité récente", "Recent activity"), idle: t("Peu d’activité", "Low activity"),
    unknown: t("En observation", "Observing"), suspect: t("À vérifier", "Needs review") };
  const origins = { hook: t("Session confirmée au démarrage", "Session confirmed at startup"),
    file: t("Session reconnue par ses données locales", "Session identified from local metadata"),
    process: t("Détecté sur cet ordinateur", "Detected on this computer") };
  const names = { hermes: "Hermes", openclaw: "OpenClaw", orca: "Orca",
    model: t("Modèle local", "Local model"), orbstack: "OrbStack" };
  const number = new Intl.NumberFormat(LOCALE, { maximumFractionDigits: 1 });
  const clock = new Intl.DateTimeFormat(LANG === "fr" ? "fr-FR" : LOCALE, { hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false });
  const when = ts => clock.format(new Date(ts * 1000));
  const dateTime = ts => new Date(ts * 1000).toLocaleString(LOCALE);
  const cpu = n => !Number.isFinite(n) ? "–" :
    (n > 0 && n < .1 ? "< " + number.format(.1) : number.format(n)) + t(" %", "%");
  const pressure = value => pressures[value] || pressures.unknown;
  const groupKey = g => "process-" + g.pid + "-" + g.start;
  const groupName = g => names[g.agent] || agentName(g.agent) || g.processes?.find(p => p.pid === g.pid)?.name || t("Outil", "Tool");
  let sessions = [], background = [], cores = 0, busy = false, ready = false, timer;
  let scope = {kind:"agent"}, pending;

  function memory(n) {
    if (!Number.isFinite(n)) return "–";
    if (!n) return t("0 octet", "0 bytes");
    const power = Math.max(0, Math.min(3, Math.floor(Math.log2(n) / 10)));
    return number.format(n / 1024 ** power) + " " + t(["o", "Kio", "Mio", "Gio"], ["B", "KiB", "MiB", "GiB"])[power];
  }

  const mainProcess = g => g.processes.find(p => p.pid === g.pid) || g.processes[0] || {};
  const modelName = g => ({ "llama-server":"llama.cpp", "LM Studio":"LM Studio", "Ollama":"Ollama", "ollama":"Ollama" })[mainProcess(g).name] || names.model;
  const nameOf = g => g.app || (g.kind === "unassigned" ? family(mainProcess(g).name) :
    g.agent === "model" ? modelName(g) : g.kind === "shared" && g.agent === "claude" ? "Claude" : groupName(g));
  const project = g => g.project === "~" ? t("Dossier personnel", "Home folder") : g.project;
  const share = g => Number.isFinite(g.cpu) && cores ? cpu(g.cpu / cores) : "–";
  const trigger = (text, onclick) => h("button", {class:"live-link", type:"button", onclick}, text);
  const title = g => g.title || [project(g), t("Session ouverte à ", "Session started at ") + when(g.start)].filter(Boolean).join(" · ");

  function family(name) {
    switch (name) {
      case "MCP": return t("Connexions aux outils", "Tool connections");
      case "codedb": case "rg": return t("Recherche dans le code", "Code search");
      case "node_repl": case "codex-code-mode-host": case "python": case "bun": case "node": case "nodejs":
      case "ruby": case "deno": case "java": return t("Exécution de scripts", "Script execution");
      case "login": case "bash": case "zsh": case "fish": case "sh": case "ssh": return t("Terminaux", "Terminals");
      case "uv": case "uvx": case "npm": case "npx": case "cargo": case "go": case "make": case "docker":
      case "git": return t("Outils de développement", "Development tools");
      default: return t("Composants internes", "Internal components");
    }
  }

  // Regrouper uniquement les services et outils. Deux sessions d’un agent restent indépendantes.
  function services(groups) {
    const apps = new Map();
    for (const g of groups) {
      const key = g.kind + "-" + nameOf(g);
      if (!apps.has(key)) apps.set(key, {...g, members:[], processes:[], rss:0, cpu:0});
      const app = apps.get(key);
      app.members.push(g);
      app.processes.push(...g.processes);
      app.rss += g.rss;
      app.cpu += g.cpu;
      app.last = Math.max(app.last || 0, g.last || 0);
      if (g.state === "suspect") app.state = "suspect";
    }
    return [...apps.values()].sort((a,b) => b.rss - a.rss);
  }

  function role(g) {
    if (g.kind === "unassigned") return g.state === "suspect"
      ? t("Cet outil semble avoir perdu sa session. Vérifie son origine avant de le fermer.", "This tool may have lost its session. Check what started it before closing it.")
      : t("Aucune session identifiée. Cet outil peut encore servir à une autre application.", "No linked session. Another application may still rely on this tool.");
    switch (g.agent) {
      case "orca": return t("Orca héberge des terminaux et des agents. Quitter l’application peut interrompre plusieurs sessions.",
        "Orca hosts terminals and agents. Quitting the app can interrupt several sessions.");
      case "orbstack": return t("OrbStack héberge les conteneurs Docker et les machines Linux. Vérifie les tâches en cours dans OrbStack avant de l’arrêter.",
        "OrbStack runs Docker containers and Linux machines. Check running tasks in OrbStack before stopping it.");
      case "model": return t("Ce service exécute des modèles d’IA sur cet ordinateur. Son arrêt peut interrompre les réponses en cours.",
        "This service runs local AI models. Stopping it can interrupt replies in progress.");
      case "openclaw": case "hermes": return t("Cette passerelle relie les agents aux messageries et aux outils. Son arrêt peut interrompre ces échanges.",
        "This gateway connects agents to messaging services and tools. Stopping it may break those connections.");
      default: return t("L’application peut servir à plusieurs conversations. La quitter risque d’interrompre les autres tâches.",
        "Several conversations can use this app. Quitting it may interrupt other tasks.");
    }
  }

  function stats(d) {
    const m = d.system;
    const problem = m.pressure === "warn" || m.pressure === "critical";
    const groups = [...sessions, ...background];
    const heavy = groups.sort((a,b) => b.rss - a.rss)[0];
    const active = groups.sort((a,b) => b.cpu - a.cpu)[0];
    const metric = (label, value) => h("div", {}, h("small", {}, label), h("strong", {}, value));
    const peak = (g, text) => h("div", {class:"live-peak"},
      h("span", {}, h("strong", {}, g.kind === "agent" ? nameOf(g) + " · " + title(g) : nameOf(g)), text),
      h("a", {class:"live-link", href:route("direct", {pid:g.pid, start:g.start})},
        g.kind === "agent" ? t("Voir la session →", "View session →") : t("Voir le détail →", "View details →")));
    const highCpu = cores && active && active.cpu / cores >= 10;
    replace(el("stats"),
      h("div", {class:"live-machine"},
        h("div", {}, h("small", {}, t("Pression mémoire", "Memory pressure")),
          h("strong", {class:"state " + (problem ? "bad" : m.pressure === "normal" ? "ok" : "")}, pressure(m.pressure))),
        metric(t("Mémoire utilisée", "Memory in use"), memory(m.ram_used) + (m.ram_total ? " / " + memory(m.ram_total) : "")),
        metric(t("Mémoire sur disque", "Swap on disk"), memory(m.swap_used)),
        metric(t("Processeur", "CPU"), cpu(m.cpu))),
      problem && h("p", {class:"live-warning"}, t("Vérifie les tâches les plus gourmandes. Ferme uniquement celles dont le travail est sauvegardé.",
        "Check the most demanding tasks. Only stop one after saving your work.")),
      heavy && peak(heavy, t(" utilise le plus de mémoire parmi les éléments suivis", " uses the most memory among monitored items") +
        " (" + memory(heavy.rss) + ")." + (highCpu && active === heavy ?
          t(" Sa part du processeur atteint ", " Its CPU share is ") + share(active) + "." : "")),
      highCpu && active !== heavy && peak(active, t(" utilise ", " uses ") + share(active) + t(" du processeur.", " of the CPU.")));
  }

  function largest(g) {
    return g ? [groupName(g), g.project, "PID " + g.pid, memory(g.rss)].filter(Boolean).join(" · ") : "–";
  }

  function history(d) {
    const box = el("history"), rows = d.history;
    box.hidden = !rows.length;
    if (box.hidden) return;
    // Préserver le défilement du tableau pendant les relevés.
    const table = $(".tablebox", box);
    const top = table?.scrollTop || 0, left = table?.scrollLeft || 0, focus = box.contains(document.activeElement);
    const first = rows[0].ts, end = rows[rows.length - 1].ts;
    const key = [first, end, rows.length, d.system.ram_total].join("-");
    if (box.dataset.points === key) return;
    if (box.matches(":hover")) Tip.hide();
    box.dataset.points = key;
    const series = [[t("Mémoire utilisée", "Memory in use"), "ram_used", "kmem"], [t("Mémoire sur disque", "Swap on disk"), "swap_used", "k2"]];
    chartCard(box, {
      title: t("Historique de la machine", "System history"),
      subtitle: t("Dernières 24 heures", "Last 24 hours") + " · " + plural(rows.length, t("relevé", "sample"), t("relevés", "samples")),
      empty: first === end ? t("La courbe apparaîtra au deuxième relevé.", "The chart will appear after the next sample.") : "",
      table: () => dataTable([t("Date et heure", "Date and time"), t("Pression", "Pressure"), t("Mémoire", "Memory"), t("Sur disque", "On disk"), t("Processeur", "CPU"), "Agents", t("Outils", "Helpers"), t("Mémoire des groupes", "Group memory"), t("Agent le plus gourmand", "Highest memory use by agent")],
        rows.slice().reverse().map(r => [dateTime(r.ts), pressure(r.pressure), memory(r.ram_used), memory(r.swap_used), cpu(r.cpu), r.count, r.tools ?? "–", memory(r.rss), largest(r.largest)])),
      plot(body) {
        const max = rows.reduce((n, r) => Math.max(n, r.ram_used || 0, r.swap_used || 0), d.system.ram_total || 1);
        const plot = svgEl("svg", {class:"live-graph", viewBox:"0 0 1000 80", preserveAspectRatio:"none", "aria-hidden":true});
        const x = ts => (1000 * (ts - first) / (end - first)).toFixed(2);
        const legend = h("div", {class:"legend"}, series.map(([name, , style]) => h("span", {}, h("i", {class:style}), name)));
        for (const level of ["warn", "critical"]) {
          const hits = rows.filter(r => r.pressure === level);
          if (!hits.length) continue;
          legend.append(h("span", {}, h("i", {class:"pressure-" + level}), pressure(level)));
          plot.append(svgEl("path", {d:hits.map(r => "M" + x(r.ts) + ",0v80").join(""),
            class:"band-" + level, "vector-effect":"non-scaling-stroke"}));
        }
        // Interrompre les courbes aux périodes sans mesure (veille ou arrêt du collecteur).
        for (const [, field, style] of series) {
          let path = "", prev = 0;
          for (const r of rows) {
            if (!Number.isFinite(r[field])) { prev = 0; continue; }
            const y = 78 - 76 * r[field] / max;
            path += (prev && r.ts - prev <= 90 ? "L" : "M") + x(r.ts) + "," + y.toFixed(2);
            prev = r.ts;
          }
          plot.append(svgEl("path", {d:path, class:style, "vector-effect":"non-scaling-stroke"}));
        }
        plot.addEventListener("pointermove", e => {
          const b = plot.getBoundingClientRect();
          const ts = first + (end - first) * (e.clientX - b.left) / b.width;
          const r = rows.reduce((a, v) => Math.abs(v.ts - ts) < Math.abs(a.ts - ts) ? v : a);
          if (Math.abs(r.ts - ts) > 90) return Tip.hide();
          Tip.show(dateTime(r.ts), series.map(([label, field, key]) => ({label, key, value:memory(r[field])})),
            {label:t("Pression", "Pressure"), value:pressure(r.pressure)}, e.clientX, e.clientY);
        });
        plot.addEventListener("pointerleave", () => Tip.hide());
        const times = h("div", {class:"live-times"}, h("span", {}, when(first)), h("span", {}, when(end)));
        body.append(legend, h("div", {class:"live-series"}, h("span", {}, memory(max)), h("span", {}, "0"), plot, times));
      }
    });
    if ($(".tablebox", box)) $(".tablebox", box).scrollTo(left, top);
    if (focus) $("button", box)?.focus({preventScroll:true});
  }

  function alerts(rows, count) {
    const box = el("alerts"), prev = $("details", box);
    if (!rows.length) { box.replaceChildren(); return; }
    const titles = {accumulation:t("Beaucoup d’outils ouverts", "Many tools running"),
      pressure:t("Pression mémoire élevée", "High memory pressure"), critical:t("Pression mémoire critique", "Critical memory pressure"),
      growth:t("Forte hausse de la mémoire utilisée", "Memory use spike"), orphan:t("Outil possiblement abandonné", "Possibly abandoned tool")};
    const focus = box.contains(document.activeElement), top = $("ul", box)?.scrollTop || 0;
    const summary = plural(count || rows.length, t("alerte", "alert"), t("alertes", "alerts")) + (count > rows.length ? t(" · 100 dernières", " · latest 100") : "") + " · " + titles[rows[0].code] + " · " + dateTime(rows[0].ts);
    box.replaceChildren(h("details", {class:"card broken", open:prev?.open}, h("summary", {}, summary),
      h("ul", {}, rows.map(r => h("li", {}, [dateTime(r.ts), titles[r.code], r.agent && groupName(r), r.project, r.pid && "PID " + r.pid,
        r.code === "accumulation" ? plural(r.tools, t("outil", "helper"), t("outils", "helpers")) : r.pid ? memory(r.rss) : t("Sur disque ", "On disk ") + memory(r.swap_used)].filter(Boolean).join(" · "))))));
    if (focus) $("summary", box).focus({preventScroll:true});
    $("ul", box).scrollTop = top;
  }

  function detail(g) {
    const families = new Map();
    const roots = new Set((g.members || [g]).map(member => member.pid));
    for (const p of g.processes) {
      const label = roots.has(p.pid) ? nameOf(g) : family(p.name);
      const row = families.get(label) || { label, count:0, rss:0 };
      row.count += 1;
      row.rss += p.rss;
      families.set(label, row);
    }
    const rows = [...families.values()].sort((a,b) => b.rss - a.rss);
    const description = [g.kind === "agent" && origins[g.source], t("Ouverture le ", "Started ") + dateTime(g.start)];
    const table = h("details", {class:"live-technical"},
      h("summary", {}, t("Détails techniques", "Technical details"), " · ",
        plural(g.processes.length, t("processus", "process"), t("processus", "processes"))));
    table.addEventListener("toggle", () => {
      if (!table.open || $(".tablebox", table)) return;
      if (g.sid) table.append(h("p", {}, t("Identifiant de session ", "Session ID "), h("code", {}, g.sid)));
      table.append(h("div", {class:"tablebox", tabindex:"0", role:"region", "aria-label":t("Ressources par processus", "Process resources")},
        dataTable([t("Processus", "Process"), "PID", t("Parent", "Parent PID"), t("Mémoire", "Memory"), t("Part du processeur", "CPU share")],
          [...g.processes].sort((a,b) => b.rss - a.rss).map(p =>
            [p.name === "other" ? t("Autre composant", "Other component") : p.name, String(p.pid), String(p.ppid), memory(p.rss), share(p)]))));
    });
    return h("div", {class:"live-detail"},
      h("p", {}, description.filter(Boolean).join(" · ")),
      h("ul", {class:"live-family"}, rows.map(row => h("li", {}, h("span", {}, row.label,
        row.count > 1 && h("small", {}, " × " + fmt(row.count))), h("strong", {}, memory(row.rss))))), table);
  }

  function activity(g) {
    if (g.activity) return t("Dernier échange ", "Last exchange ") + ago(g.activity);
    if (g.last) return t("Dernier signe d’activité ", "Last active ") + ago(g.last);
    return t("Ouverte ", "Opened ") + ago(g.start);
  }

  // Only contact the local Docker daemon on demand. Keep the result through
  // resource refreshes, without starting another polling loop.
  let docker;
  function containers(g) {
    const key = groupKey(g);
    if (docker?.key !== key) docker = {key};
    const state = docker;
    function draw() {
      const {box, items, busy, error} = state;
      const toggle = trigger(busy ? t("Lecture en cours…", "Reading…") :
        state.open ? t("Masquer les conteneurs", "Hide containers") : t("Voir les conteneurs", "View containers"), () => {
          state.open = !state.open;
          if (state.open && !items) read();
          else draw();
        });
      toggle.disabled = !!busy;
      toggle.setAttribute("aria-expanded", String(!!state.open));
      const focus = box.contains(document.activeElement);
      box.replaceChildren(toggle);
      if (focus) toggle.focus({preventScroll:true});
      if (!state.open || busy) return;
      if (error) box.append(h("p", {role:"alert"}, t("Lecture indisponible. Vérifie Docker dans OrbStack.", "Cannot read containers. Check Docker in OrbStack.")));
      else if (!items?.length) box.append(h("p", {}, t("Aucun conteneur en cours.", "No running containers.")));
      else {
        const rows = items.map(c => {
          let label = "";
          if (/^gitea[-_]act[-_]runner/i.test(c.name)) label = t("Vérifications automatiques Gitea", "Automated Gitea checks");
          else if (/(^|[-_])postgres(?:ql)?([-_]|$)/i.test(c.name)) label = t("Base de données", "Database");
          return h("li", {}, h("span", {}, label || c.name, label && h("small", {}, c.name)),
            h("strong", {}, memory(c.rss)), h("strong", {}, share(c)));
        });
        box.append(h("p", {}, t("Lecture à ", "Read at ") + when(state.ts) +
          t(" · Les mesures Docker excluent une partie de la mémoire de la machine virtuelle. Mise en cache pendant 30 secondes.",
            " · Docker omits some virtual machine memory. Cached for 30 seconds.")),
          h("div", {class:"live-docker-grid"}, h("span", {}, t("Conteneur", "Container")), h("span", {}, t("Mémoire", "Memory")), h("span", {}, t("Processeur", "CPU"))),
          h("ul", {}, rows));
      }
      box.append(trigger(t("Actualiser les conteneurs", "Refresh containers"), read));
    }
    async function read() {
      if (state.busy) return;
      state.busy = true;
      state.error = false;
      draw();
      try {
        const r = await fetch("/api/monitor/containers", {mode:"same-origin", cache:"no-store", headers:{"X-Mem-View":"containers"}});
        if (!r.ok) throw new Error();
        state.items = (await r.json()).items;
        state.ts = Date.now()/1000;
      } catch { state.error = true; }
      finally { state.busy = false; draw(); }
    }
    const scroll = state.box?.querySelector("ul")?.scrollTop;
    state.box = h("div", {class:"live-docker"});
    draw();
    if (scroll && $("ul", state.box)) $("ul", state.box).scrollTop = scroll;
    return state.box;
  }

  function card(g) {
    const agent = g.kind === "agent";
    const base = g.members?.find(m => m.app) || g.members?.[0] || g;
    const label = agent ? title(g) : nameOf(g);
    const info = h("details", {class:"live-more"}, h("summary", {},
      t("Voir les ressources", "Resource details"), h("span", {class:"visually-hidden"}, " · " + label)));
    info.addEventListener("toggle", () => {
      if (info.open && !$(".live-detail", info)) info.append(detail(g));
    });
    const cost = (value, unit) => h("div", {}, h("strong", {}, value), h("small", {}, unit));
    const matching = agent ? [] : sessions.filter(s => matches(s, "agent", g.agent));
    const links = agent ? HubLinks.links(g) : matching.length && g.kind === "shared" ?
      h("a", {class:"live-link", href:route("direct", {agent:g.agent})}, t("Voir les sessions", "View sessions") + " (" + matching.length + ")") : null;
    // Use only the memory folder resolved by the hub. The displayed project
    // name can be a basename shared by several unrelated directories.
    if (agent && g.store && links) {
      const check = t("Avant d’agir", "Before acting");
      links.append(h("button", {class:"ghost live-check", type:"button", "aria-haspopup":"dialog",
        "aria-label":check + " · " + storeName(g.store),
        title:t("Choisir une fiche dans ", "Choose a memory in ") + storeName(g.store),
        onclick:() => openCheckPicker({folder:g.store})}, check));
    }
    const folder = g.title && project(g) || (!g.project && g.store && storeName(g.store));
    const meta = [g.host, activity(g)].filter(Boolean).join(" · ");
    const id = groupKey(base);
    return h("article", {class:"card live-group", id, "aria-labelledby":id + "-title"},
      h("div", {class:"live-overview"},
        h("div", {class:"live-task"},
          agent && h("div", {class:"live-meta"},
            h("span", {class:"chip agent " + g.agent}, groupName(g)),
            folder && h("strong", {class:"live-project"}, folder),
            h("span", {class:"state " + (g.state === "active" ? "ok" : g.state === "suspect" ? "bad" : "")}, states[g.state])),
          h("h3", {id:id + "-title"}, label),
          h("p", {}, agent ? meta : role(g))),
        h("div", {class:"live-cost"}, cost(memory(g.rss), t("Mémoire", "Memory")), cost(share(g), t("Processeur", "CPU")))),
      h("div", {class:"live-buttons"}, g.agent === "orbstack" ? containers(base) : links, g.kind !== "unassigned" && Controls.buttons(base)),
      info);
  }

  function replace(box, ...elements) {
    // Les rafraîchissements conservent le volet, le défilement et le focus au clavier.
    const key = node => node.closest(".live-group") || box;
    const ctrl = "a,button,summary,[tabindex]";
    const old = document.activeElement;
    const index = box.contains(old) ? [...key(old).querySelectorAll(ctrl)].indexOf(old) : -1;
    const id = index >= 0 && key(old).id;
    const open = new Map([...box.querySelectorAll(".live-more[open]")].map(e => {
      const table = $(".tablebox", e);
      return [key(e).id, {technical:!!$(".live-technical[open]", e), top:table?.scrollTop || 0, left:table?.scrollLeft || 0}];
    }));
    box.replaceChildren(...elements.filter(Boolean));
    for (const [id, position] of open) {
      const row = document.getElementById(id);
      if (!row) continue;
      const detail = $(".live-more", row);
      detail.open = true;
      detail.dispatchEvent(new Event("toggle"));
      if (position.technical) {
        const more = $(".live-technical", row);
        more.open = true;
        more.dispatchEvent(new Event("toggle"));
        $(".tablebox", row).scrollTo(position.left, position.top);
      }
    }
    const next = id && document.getElementById(id)?.querySelectorAll(ctrl)[index];
    if (next && next.dataset.action === old.dataset.action && next.tagName === old.tagName)
      next.focus({preventScroll:true});
  }

  function matches(g, field, value) {
    if (field === "pid") return (g.members || [g]).some(p => groupKey(p) === value);
    if (field === "agent" && value === "orca") return g.host === "Orca";
    return g[field] === value;
  }

  function select(kind, field = "", value = "") {
    scope = {kind, field, value};
    el("query").value = "";
    el("sort").value = kind === "agent" ? "recent" : "rss";
    if (location.hash.startsWith("#direct?") && !field) window.history.replaceState(null, "", "#direct");
  }

  function renderList() {
    const box = el("list"), sort = el("sort").value;
    const query = el("query").value.trim().toLowerCase();
    const {kind, field, value} = scope;
    for (const button of el("kind").querySelectorAll("button")) {
      const key = button.dataset.kind;
      const count = key === "agent" ? sessions.length : background.filter(g => g.kind === key).length;
      button.setAttribute("aria-pressed", String(key === kind));
      button.hidden = !count && key === "unassigned" && key !== kind;
      $("span:last-child", button).textContent = fmt(count);
    }
    const rows = [...sessions, ...background].filter(g => g.kind === kind && (!field || matches(g, field, value)) &&
      (!query || [nameOf(g), title(g), project(g), g.store, g.host, g.sid, g.pid].join(" ").toLowerCase().includes(query) ||
        g.processes.some(p => (p.name + " " + p.pid).toLowerCase().includes(query))));
    const recent = g => g.activity || g.last || g.start;
    rows.sort((a,b) => (sort === "recent" ? Number(!!b.session) - Number(!!a.session) || recent(b) - recent(a)
      : sort === "start" ? a.start - b.start : b[sort] - a[sort]) || a.pid - b.pid);
    el("selection").hidden = !field;
    if (field) {
      const label = field === "agent" ? names[value] || agentName(value) : field === "store" ? storeName(value) :
        field === "sid" ? t("Conversation sélectionnée", "Selected conversation") : t("Sélection en direct", "Live selection");
      el("selection").replaceChildren(h("span", {}, label),
        trigger(t("Tout afficher", "Show all"), () => { select(kind); renderList(); }));
    }
    if (!rows.length) {
      const empty = field === "pid" && !query ? t("Cet élément n’est plus présent dans le dernier relevé.", "This item is no longer in the latest sample.") :
        field || query ? t("Aucun résultat pour ces filtres.", "No matches for these filters.") :
        kind === "agent" ? t("Aucun agent ouvert détecté.", "No open agents detected.") : t("Aucun élément détecté.", "No items detected.");
      replace(box, h("div", {class:"card empty"}, empty));
      return;
    }
    const message = kind === "shared" ? t("Ces applications peuvent servir à plusieurs tâches. Gère-les directement dans leur interface.",
      "Several tasks may rely on these apps. Manage them in their own windows.") :
      kind === "unassigned" ? t("L’agent qui a lancé ces outils est inconnu. L’arrêt depuis le hub est désactivé.",
        "Their original agent is unknown. Stopping these tools from the hub is disabled.") : "";
    replace(box, message && h("p", {class:"hint"}, message), ...rows.map(card));
    if (field === "pid" && pending) $(".live-more", box).open = true;
  }

  function focus(pid, start) {
    const value = groupKey({pid, start});
    navigate("pid", value);
  }

  function filter(field, value) {
    if (value == null) navigate("agent", field);
    else navigate(field, value);
  }

  function navigate(field, value) {
    pending = {field, value};
    if (ready && !root.hidden && (field !== "pid" || [...sessions, ...background].some(g => matches(g, field, value)))) updateSelection();
    load();
  }

  function updateSelection() {
    if (pending) {
      const {field, value} = pending;
      const app = field === "pid" && background.find(g => matches(g, field, value));
      select(app ? app.kind : "agent", field, value);
    }
    renderList();
    if (pending) el("groups").scrollIntoView({block:"start"});
    pending = null;
  }

  function render(d) {
    const stale = d.ts && Date.now() / 1000 - d.ts > Math.max(60, d.interval * 3);
    ready = d.supported && d.running && d.ts && !stale;
    const status = el("status"), msg = el("message");
    status.className = "pill " + (ready ? "ok" : d.enabled ? "warn" : "");
    const label = ready ? t("Relevé à ", "Updated at ") + when(d.ts) :
      d.running ? t("En attente", "Waiting") : t("Suivi arrêté", "Monitor off");
    if (status.textContent !== label) status.textContent = label;
    replace(el("actions"), Controls.monitor(d));
    msg.hidden = !!ready;
    el("stats").hidden = el("groups").hidden = !ready;
    if (ready) {
      cores = d.system.cores;
      sessions = d.groups.filter(g => g.kind === "agent");
      background = services(d.groups.filter(g => g.kind !== "agent"));
      stats(d);
      el("tools").textContent = Number.isFinite(d.system.tools)
        ? plural(d.system.tools, t("outil auxiliaire suivi", "helper tracked"), t("outils auxiliaires suivis", "helpers tracked")) +
          t(" parmi Node.js, MCP, node_repl et codedb.", " across Node.js, MCP, node_repl and codedb.")
        : "";
      updateSelection();
    } else {
      msg.className = "card note";
      if (!d.supported) msg.textContent = t("Le suivi des processus est indisponible sur ce système.", "Process monitoring is unavailable on this system.");
      else if (d.running) msg.textContent = d.ts ? t("Dernier relevé reçu le ", "Last sample received on ") + dateTime(d.ts)
        : t("En attente du premier relevé.", "Waiting for the first sample.");
      else msg.textContent = d.enabled ? t("Le dernier relevé n’est plus à jour. Relance le suivi pour vérifier les sessions.", "This sample is out of date. Restart monitoring to check sessions.")
        : t("Active le suivi pour voir les sessions en cours et leur consommation sur cet ordinateur.", "Start monitoring to see running sessions and their resource use on this computer.");
    }
    replace(el("recent"), Controls.recent(d));
    alerts(d.alerts, d.alert_count);
    history(d);
    HubLinks.update(d);
  }

  async function load() {
    clearTimeout(timer);
    if (busy || document.hidden || root.hidden) return;
    busy = true;
    let delay = 15000;
    try {
      const d = await api("/api/monitor");
      delay = Math.max(5, d.interval || 15) * 1000;
      if (!root.hidden) render(d);
    } catch (e) {
      ready = false;
      el("status").className = "pill warn";
      el("status").textContent = t("Relevé indisponible", "Sample unavailable");
      el("stats").hidden = el("groups").hidden = true;
      el("message").hidden = false;
      el("message").textContent = t("Impossible de lire les mesures. Nouvel essai automatique.", "Cannot read measurements. Retrying automatically.");
      el("actions").replaceChildren();
      el("recent").replaceChildren();
      HubLinks.update(null);
    } finally {
      busy = false;
      if (!root.hidden && !document.hidden) timer = setTimeout(load, delay);
    }
  }
  el("query").addEventListener("input", renderList);
  el("sort").addEventListener("change", renderList);
  for (const button of el("kind").querySelectorAll("button")) {
    button.addEventListener("click", () => { select(button.dataset.kind); renderList(); });
  }
  window.addEventListener("hashchange", () => {
    if (location.hash === "#direct") { pending = null; select("agent"); root.scrollTop = 0; }
  });
  document.addEventListener("visibilitychange", load);
  return {load, filter, focus, memory, cpu, pressure};
})();
