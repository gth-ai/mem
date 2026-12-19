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
  function session(row) {
    const labels = {idle:t("En attente","Idle"),running:t("En cours","Running"),
      stopped:t("Arrêtée","Stopped"),error:t("Erreur","Error"),completed:t("Terminée","Completed")};
    return h("div", {class:"aside-row"}, h("div", {}, h("strong", {text:row.title}),
      h("small", {text:(labels[row.status] || row.status) + " · " + ago(Date.parse(row.updatedAt)/1000)})),
      copyButton(row.id, t("Identifiant","Session ID")));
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
  });
  return {lookup, share};
})();
