"use strict";
// No background polling, no keypress queries. Data from Aside is rendered as text.
const AsideBridge = (() => {
  const btn = (label, onclick, extra = "") => h("button", {type:"button", class:"ghost " + extra, onclick}, label);
  const paragraph = text => h("p", {text});
  function dialog(title, ...kids) {
    const box = h("dialog", {class:"ctl-dialog aside-dialog", "aria-label":title},
      h("h2", {}, title), ...kids);
    box.append(h("div", {class:"ctl-footer"}, btn(t("Fermer","Close"), () => box.close(), "dismiss")));
    box.onclose = () => box.remove();
    document.body.append(box);
    box.showModal();
    return box;
  }
  async function request(action, args = {}) {
    const response = await postMemory("/api/aside", {action, ...args});
    const result = await response.json();
    if (!response.ok) throw Error(result.error || "failed");
    return result;
  }
  async function run(button, area, job) {
    if (button.disabled) return;
    button.disabled = true;
    area.textContent = t("Vérification…","Checking…");
    try {
      const content = await job();
      if (area.isConnected) area.replaceChildren(...content);
    } catch (e) {
      area.textContent = e.message === "invalid" ?
        t("Vérifie l’extrait, la version et les données sensibles.","Check the excerpt, revision and sensitive data.") :
        t("Aside indisponible. Vérifie que le navigateur et sa commande locale sont disponibles.",
          "Aside unavailable. Check the browser and local CLI.");
    } finally { button.disabled = false; }
  }
  function actionBox(row, operation) {
    const label = {resume:t("Reprendre","Resume"),steer:t("Réorienter","Redirect"),stop:t("Arrêter","Stop")}[operation];
    const field = h("textarea", {maxlength:1000,rows:4,"aria-label":t("Message","Message")});
    const status = h("div", {"aria-live":"polite"});
    const prompt = operation === "stop" ?
      t("Interrompre la tâche en cours ? L’historique sera conservé.","Interrupt the current task? Its history will remain.") :
      t("Écris une consigne sans donnée sensible. Elle sera transmise au modèle d’Aside. La session conserve ses droits existants.",
        "Write an instruction without sensitive data. It goes to Aside’s model under the session’s existing permissions.");
    const review = btn(t("Vérifier la cible","Review target"), async () => {
      if (review.disabled) return;
      review.disabled = true;
      field.disabled = true;
      status.textContent = t("Vérification…","Checking…");
      try {
        const plan = await request("preview", {id:row.id, updated:row.updatedAt, operation, message:field.value.trim()});
        if (!box.open) return;
        const submit = btn(t("Confirmer","Confirm") + " · " + label, async () => {
          if (submit.disabled) return;
          submit.disabled = true;
          status.textContent = t("Envoi en cours…","Sending…");
          try {
            await request("confirm", {token:plan.token});
            status.textContent = t("Commande reçue par Aside.","Aside acknowledged the command.");
            $("#aside-load").click();
          } catch (e) {
            status.textContent = ["stale","account","expired","busy","unavailable"].includes(e.message) ?
              t("Action annulée. Actualise les sessions.","Action cancelled. Refresh the sessions.") :
              t("Résultat incertain. Vérifie dans Aside avant de réessayer.","Outcome unknown. Check Aside before retrying.");
          }
        }, operation === "stop" ? "ctl-apply ctl-risk aside-confirm" : "aside-allow aside-confirm");
        review.replaceWith(submit);
        status.textContent = t("Confirmation valable 60 secondes.","Confirmation expires in 60 seconds.");
        if (plan.message) field.value = plan.message;
        target.textContent = plan.title + " · " + plan.id;
      } catch (e) {
        status.textContent = t("Vérifie le message et actualise les sessions. Rien n’a été envoyé.",
          "Check the message and refresh the session list. Nothing was sent.");
        field.disabled = false;
        review.disabled = false;
      }
    }, "aside-preview");
    const target = h("strong", {text:row.title + " · " + row.id});
    const box = dialog(label + " · Aside", target, paragraph(prompt), operation !== "stop" && field, status, review);
  }
  function buttons(row) {
    const tools = h("div", {class:"ctl-buttons"});
    if (row.status === "idle") tools.append(btn(t("Reprendre","Resume"), () => actionBox(row,"resume"),"aside-resume"));
    if (row.status === "running") tools.append(
      btn(t("Réorienter","Redirect"), () => actionBox(row,"steer"),"aside-steer"),
      btn(t("Arrêter","Stop"), () => actionBox(row,"stop"),"ctl-stop aside-stop"));
    tools.append(btn(t("Créer un relais","Save handoff"), () => capture("Aside / session " + row.id, row.title), "aside-handoff"));
    tools.append(copyButton(row.id,t("Identifiant","Session ID")));
    return tools;
  }
  function session(row) {
    const labels = {idle:t("En attente","Idle"),running:t("En cours","Running"),
      stopped:t("Arrêtée","Stopped"),error:t("Erreur","Error"),completed:t("Terminée","Completed")};
    return h("div", {class:"aside-row"}, h("div", {}, h("strong", {text:row.title}),
      h("small", {text:(labels[row.status] || row.status) + " · " + ago(Date.parse(row.updatedAt)/1000)})),
      buttons(row));
  }
  function listSessions(e) {
    const area = $("#aside-sessions");
    run(e.currentTarget, area, async () => {
      const {sessions} = await request("sessions");
      return sessions.length ? sessions.map(session) : [paragraph(t("Aucune session visible.","No visible sessions."))];
    });
  }
  function capture(source, excerpt) {
    const folder = h("select", {"aria-label":t("Destination","Destination")},
      h("option", {value:""}, t("Choisir un dossier…","Choose a folder…")),
      state.overview.stores.filter(s => ["projets","global"].includes(s.group))
        .map(s => h("option", {value:s.dir, text:storeName(s.label)})));
    const field = h("textarea", {rows:5,maxlength:900,"aria-label":t("Observation","Observation")});
    field.value = excerpt;
    const status = h("div", {"aria-live":"polite"});
    const save = btn(t("Enregistrer dans mem","Save to mem"), () => {
      if (!folder.value || !field.value.trim()) return;
      run(save, status, async () => {
        const row = await request("capture", {folder:folder.value, text:field.value, source});
        box.close();
        await loadOverview();
        await openMemory(row.path);
        return [];
      });
    }, "aside-allow");
    const box = dialog(t("Nouvelle observation","New observation"), h("strong", {text:source}),
      paragraph(t("Garde le passage utile sans données privées. La fiche sera datée et marquée à vérifier.",
        "Keep only what matters, without private data. The dated note will be marked unverified.")),
      folder, field, status, save);
  }
  function lookup(query) {
    const area = h("div", {class:"aside-results","aria-live":"polite"});
    const button = btn(t("Chercher aussi dans Aside","Also search Aside"), () => run(button, area, async () => {
      const {results} = await request("search", {query});
      return results.length ? results.map(row => h("div", {class:"aside-hit"},
        h("strong", {text:row.title}), paragraph(row.text), h("small", {text:"Aside · " + row.source}),
        btn(t("Garder dans mem","Save to mem"), () => capture("Aside / " + row.source, row.text), "aside-save"))) : [paragraph(t("Aucun résultat dans Aside.","No Aside results."))];
    }), "aside-search");
    return h("div", {class:"aside-lookup"}, button, area);
  }
  function webCheck(note) {
    const text = stripFrontmatter(note.text).trim();
    const urls = note.webSources || [];
    const field = h("textarea", {rows:4, maxlength:500, "aria-label":t("Extrait exact","Exact quote")});
    field.value = text.split("\n")[0].slice(0,500);
    const source = h("select", {"aria-label":"Source"},urls.map(url => h("option", {value:url,text:url})));
    const status = h("div", {"aria-live":"polite"});
    function show(result, previous) {
      const labels = {
        matches:t("Extrait retrouvé dans l’onglet ouvert","Excerpt found in the open tab"),
        missing:t("Extrait absent du texte visible","Excerpt absent from visible text"),
        unavailable:t("Comparaison impossible","Cannot compare")
      };
      const reasons = {
        "not-open":t("Ouvre la source dans Aside puis réessaie.","Open the source in Aside and retry."),
        ambiguous:t("Plusieurs onglets ont la même adresse.","Multiple tabs have this address."),
        editable:t("Un formulaire ou un éditeur est ouvert.","The page contains a form or editor."),
        changed:t("L’onglet a changé pendant le contrôle.","The tab changed during the check."),
        "invalid-quote":t("Utilise un extrait de 8 à 500 caractères.","Use a quote of 8 to 500 characters.")
      };
      status.replaceChildren(h("strong", {text:(previous ? t("Dernier contrôle · ","Last check · ") : "") + labels[result.status]}),
        paragraph(new Date(result.checkedAt).toLocaleString(LOCALE)),
        paragraph(result.url || reasons[result.reason] || t("Vérifie l’onglet et la connexion à Aside.","Check the tab and the Aside connection.")));
      if (result.fingerprint) status.append(h("details", {}, h("summary", {text:t("Empreintes","Fingerprints")}),
        paragraph(t("Page · ","Page · ") + result.fingerprint),
        paragraph(t("Passage · ","Quote · ") + result.quoteHash), paragraph(t("Fiche · ","Note · ") + result.revision)));
    }
    if (note.webEvidence) show(note.webEvidence,true);
    function reset() { status.replaceChildren(); }
    source.onchange = field.oninput = reset;
    const check = btn(t("Comparer avec l’onglet ouvert","Compare with open tab"), async () => {
      if (check.disabled) return;
      const quote = field.value.trim();
      if (quote.length < 8 || !text.includes(quote)) {
        status.textContent = t("Choisis un passage exact de la fiche, de 8 à 500 caractères.","Select an exact passage of 8 to 500 characters from the note.");
        return;
      }
      check.disabled = field.disabled = source.disabled = true;
      status.textContent = t("Comparaison en cours…","Comparing…");
      try {
        const result = await request("verify", {path:note.path, revision:note.revision, url:source.value, quote});
        note.webEvidence = result.fingerprint ? result : null;
        show(result,false);
      } catch (e) { status.textContent = t("Rouvre la fiche et vérifie sa source.","Reopen the note and check its source."); }
      finally { check.disabled = field.disabled = source.disabled = false; }
    }, "aside-allow aside-compare");
    dialog(t("Vérifier la source avec Aside","Check source with Aside"),
      paragraph(t("La comparaison porte sur le texte visible dans un seul onglet déjà ouvert. Elle ne valide pas la fiche et ne recharge pas la page.",
        "This checks visible text in one already open tab. It does not verify the note or reload the page.")),
      source, field, check, status);
  }
  function share(note) {
    const text = h("textarea", {rows:6, maxlength:900, "aria-label":t("Extrait partagé","Shared excerpt")});
    text.value = stripFrontmatter(note.text).trim().slice(0, 900);
    const status = h("div", {"aria-live":"polite"});
    const send = btn(t("Autoriser cet extrait","Allow this excerpt"), () => {
      const excerpt = text.value.trim();
      text.disabled = true;
      run(send, status, async () => {
        await request("share", {path:note.path, revision:note.revision, text:excerpt});
        box.close();
        toast(t("Extrait disponible pour Aside","Excerpt available to Aside"));
        return [];
      }).finally(() => { text.disabled = false; });
    }, "aside-allow");
    const box = dialog(t("Partager avec Aside","Share with Aside"), h("strong", {text:note.title}),
      paragraph(t("Garde un passage exact de la fiche, 900 caractères maximum. Retire toute information privée. Le modèle d’Aside pourra lire ce passage.",
        "Keep an exact passage of up to 900 characters. Remove any private data. Aside’s model can read this excerpt.")), text,
      paragraph(t("Cet extrait remplace le partage précédent. Toute modification de la fiche suspend l’accès. Retrait dans Agents.",
        "This replaces the previous share. Editing the memory suspends access. Revoke in Agents.")), status, send);
  }
  function shared(e) {
    const area = $("#aside-shares");
    run(e.currentTarget, area, async () => {
      const data = await request("shares");
      if (!data.shares.length) return [paragraph(t("Aucun extrait partagé.","No shared excerpts."))];
      return data.shares.map(row => {
        const remove = btn(t("Retirer","Revoke"), async () => {
          remove.disabled = true;
          try {
            await request("revoke", {id:row.id});
            $("#aside-manage").click();
          } catch (e) { remove.disabled = false; toast(t("Vérifie les partages.","Check current shares.")); }
        }, "aside-revoke");
        return h("div", {class:"aside-row"}, h("div", {}, h("strong", {text:row.file}),
          paragraph(row.text || t("Accès suspendu. Rouvre la fiche.","Access suspended. Reopen the note."))), remove);
      });
    });
  }
  document.addEventListener("DOMContentLoaded", () => {
    $("#aside-load").onclick = listSessions;
    $("#aside-manage").onclick = shared;
    $("#aside-probe").onclick = e => run(e.currentTarget, $("#aside-status"), async () => {
      const {read} = await request("probe");
      return [paragraph(read ?
        t("Recherche et lecture MCP réussies. La connexion du chat se vérifie dans Aside.","MCP search and read passed. Check the chat connection in Aside.") :
        t("Le serveur répond. Aucun extrait actif à lire.","Server responding. No active excerpt to read."))];
    });
  });
  return {lookup, share, webCheck};
})();
