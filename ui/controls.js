"use strict";
// Buttons only submit identities. Commands, executable paths and permissions belong to the server.
const Controls = (() => {
  const titles = {
    stop: t("Arrêter la session", "Stop session"),
    restart: t("Relancer la session", "Restart session"),
    resume: t("Reprendre dans Terminal", "Resume in Terminal"),
    open: t("Ouvrir l’application", "Open application"),
    "start-monitor": t("Activer le suivi", "Start monitoring"),
    "stop-monitor": t("Arrêter le suivi", "Stop monitoring"),
    "restart-monitor": t("Relancer le suivi", "Restart monitoring")
  };
  const effects = {
    stop: t("L’agent recevra une demande d’arrêt. Les opérations en cours peuvent être interrompues. Les autres sessions restent ouvertes.",
            "The agent will receive a request to exit. Work in progress may be interrupted. Other sessions stay open."),
    restart: t("Après l’arrêt, la conversation enregistrée reprendra dans une nouvelle fenêtre de Terminal sur ce Mac. Les commandes en cours ne reprendront pas.",
               "After the agent exits, the saved conversation will reopen in a new Terminal window on this Mac. Running commands will not resume."),
    resume: t("Une nouvelle fenêtre de Terminal s’ouvrira sur ce Mac dans le dossier du projet, avec la conversation enregistrée.",
              "A new Terminal window will open on this Mac in the project folder with the saved conversation."),
    open: t("L’application s’ouvrira sur ce Mac. Ses services resteront en marche.",
            "This opens the app on this Mac. Its services will keep running."),
    "start-monitor": t("Le suivi local relèvera les ressources toutes les 15 secondes et gardera 24 heures d’historique.",
                       "The local monitor will sample resources every 15 seconds and retain 24 hours of history."),
    "stop-monitor": t("Les agents continueront de travailler. Les mesures et les alertes seront suspendues, l’historique sera conservé.",
                      "Agents will keep working. Sampling and alerts will stop. Existing history will be kept."),
    "restart-monitor": t("Seul le collecteur redémarrera. Les agents et les services continueront de fonctionner.",
                         "Only the collector will restart. Agents and services will keep running.")
  };
  async function post(step, data) {
    const res = await fetch("/api/control/" + step, {
      method:"POST", mode:"same-origin", cache:"no-store", redirect:"error",
      headers:{"Content-Type":"application/json", "X-Mem-Control":"1"}, body:JSON.stringify(data)
    });
    const result = await res.json();
    if (!res.ok) throw new Error(result.error || t("Requête refusée. Actualise la page.", "Request refused. Refresh the page."));
    return result;
  }

  function button(action, data, label) {
    return h("button", {type:"button", class:"ghost ctl-btn ctl-" + action, "data-action":action,
      onclick:e => { e.preventDefault(); e.stopPropagation(); review({action, ...data}); }}, label || titles[action]);
  }

  function review(request) {
    if (document.querySelector(".ctl-dialog")) return;
    const op = request.action, stopping = op === "stop" || op === "restart";
    let working = false;
    const title = h("h2", {id:"ctl-heading"}, titles[op]);
    const body = h("div", {class:"ctl-body"}, t("Vérification en cours…", "Checking…"));
    const cancel = h("button", {type:"button", class:"ghost", autofocus:true,
      onclick:() => box.close()}, t("Annuler", "Cancel"));
    const actions = h("div", {class:"ctl-footer"}, cancel);
    const box = h("dialog", {class:"ctl-dialog", "aria-labelledby":"ctl-heading"}, title, body, actions);
    function failure(error) {
      working = false;
      if (!box.open) return;
      title.textContent = t("Action non confirmée", "Action not confirmed");
      body.replaceChildren(h("p", {role:"alert"}, error.message));
      cancel.disabled = false;
      cancel.textContent = t("Fermer", "Close");
      actions.replaceChildren(cancel);
      cancel.focus();
      Live.load();
    }
    box.addEventListener("close", () => box.remove(), {once:true});
    box.addEventListener("cancel", e => { if (working) e.preventDefault(); });
    document.body.append(box);
    box.showModal();
    post("preview", request).then(d => {
      if (!box.open) return;
      const subject = [d.agent && agentName(d.agent), d.project === "~" ? t("Dossier personnel","Home folder") : d.project, d.app].filter(Boolean).join(" · ");
      body.replaceChildren(...[subject && h("strong", {}, subject),
        d.title && h("p", {class:"ctl-title"}, d.title),
        d.pid && h("small", {}, t("Processus ", "Process ") + d.pid),
        stopping && d.busy && h("p", {class:"ctl-warning"}, t("Cette session a travaillé récemment.", "This session has been active recently.")),
        h("p", {}, effects[op])].filter(Boolean));
      const saved = h("input", {type:"checkbox"});
      if (stopping) body.append(h("label", {class:"ctl-check"}, saved,
        t("J’ai vérifié et sauvegardé le travail à conserver.", "I reviewed and saved the work I want to keep.")));
      const apply = h("button", {type:"button", class:"ctl-apply" + (stopping ? " ctl-risk" : ""), disabled:stopping}, titles[op]);
      saved.onchange = () => { apply.disabled = !saved.checked; };
      apply.onclick = async () => {
        if (working || (stopping && !saved.checked)) return;
        working = apply.disabled = cancel.disabled = saved.disabled = true;
        apply.textContent = t("En cours…", "Working…");
        try {
          await post("confirm", {token:d.token, confirmed:true, saved:saved.checked});
          box.close();
          const message = {stop:t("Session arrêtée", "Session stopped"), restart:t("Session arrêtée, reprise demandée dans Terminal", "Stopped and requested resume in Terminal"),
            resume:t("Reprise demandée dans Terminal", "Resume requested in Terminal"),open:t("Ouverture demandée", "Opening requested"),
            "stop-monitor":t("Suivi arrêté","Monitoring stopped")};
          toast(message[op] || t("Suivi actif", "Monitoring active"));
          if (op === "resume" || (stopping && location.hash.startsWith("#direct?pid="))) location.hash = "#direct";
          Live.load();
          setTimeout(() => Live.load(), 1800);
        } catch (e) { failure(e); }
      };
      actions.append(apply);
    }).catch(failure);
  }

  function buttons(g) {
    const box = h("div", {class:"ctl-buttons"});
    const data = {pid:g.pid, start:g.start, sid:g.sid};
    if (g.kind === "shared" && g.app) box.append(button("open", data, t("Ouvrir ", "Open ") + g.app));
    if (g.kind === "agent") {
      if (g.can_restart) box.append(button("restart", data, t("Relancer", "Restart")));
      if (g.can_stop) box.append(button("stop", data, t("Arrêter", "Stop")));
      if (g.reason) box.append(h("small", {class:"ctl-reason"}, g.reason));
      else if (!g.can_restart && g.can_stop) box.append(h("small", {class:"ctl-reason"},
        t("L’historique ou la commande de reprise manque.", "No saved history or resume command is available.")));
    }
    return box;
  }

  function monitor(d) {
    const bar = h("div", {class:"ctl-buttons"});
    if (d.supported) {
      bar.append(button(d.running ? "restart-monitor" : "start-monitor", {}));
      if (d.enabled) bar.append(button("stop-monitor", {}));
    }
    return bar;
  }

  function resumeButton(s) {
    return s.can_resume ? button("resume", {agent:s.agent, sid:s.id}) : null;
  }

  function recent(d) {
    const box = h("div", {class:"ctl-recent"});
    if (d.recent?.length) {
      box.append(h("h2", {}, t("Sessions arrêtées depuis ce hub", "Sessions stopped from this hub")),
        ...d.recent.map(s => h("div", {class:"card"}, h("span", {}, h("strong", {}, s.title),
          h("small", {}, agentName(s.agent) + " · " + ago(s.stopped))), resumeButton(s))));
    }
    return box;
  }
  return {buttons, monitor, recent, resumeButton};
})();
