<div align="center">

<img src="docs/img/logo.svg" width="88" alt="">

# mem

**Une seule mémoire pour tous les agents de code d'une machine.**

Claude Code, Codex, Antigravity, Gemini CLI, Grok, Hermes, OpenClaw : passer de l'un à l'autre sans rien réexpliquer.

<a href="README.md">English</a> | <b>Français</b>

<a href="https://github.com/gth-ai/mem/actions/workflows/test.yml"><img src="https://github.com/gth-ai/mem/actions/workflows/test.yml/badge.svg" alt="tests"></a>
<a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-1d5c58" alt="MIT license"></a>
<img src="https://img.shields.io/badge/python-3.9%2B-1d5c58" alt="Python 3.9+">
<img src="https://img.shields.io/badge/dependencies-none-1d5c58" alt="aucune dépendance">
<img src="https://img.shields.io/badge/plateforme-macOS%20%7C%20Linux%20%7C%20Windows-555" alt="macOS, Linux et Windows">
<img src="https://img.shields.io/badge/langues-fran%C3%A7ais%20%7C%20anglais-555" alt="français et anglais">

<br><br>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/network-memories-fr-dark.png">
  <img src="docs/img/network-memories-fr-light.png" alt="Réseau des mémoires qui se renvoient les unes aux autres" width="760">
</picture>

<sub>La vue Réseau du hub : les mémoires et les renvois <code>[[nom]]</code> qui les relient.</sub>

</div>

J'utilise plusieurs agents de code sur la même machine : Claude Code, Codex, Antigravity, Gemini CLI, Grok, Hermes, OpenClaw. Chacun garde sa propre mémoire et son propre historique ; passer de l'un à l'autre voulait dire tout réexpliquer. `mem` règle ça. Tous les agents lisent et écrivent la même mémoire en Markdown, et n'importe lequel reprend là où un autre s'est arrêté, dans le même dossier, sans me redemander le contexte.

- **Une mémoire, des fichiers simples.** Les mémoires sont des fichiers Markdown avec un court en-tête. Elles restent là où chaque agent les écrit déjà ; `mem` les relie et les indexe dans `~/.agents/memory`.
- **Reprendre un travail.** Une session par identifiant ou sujet, ou plusieurs sessions reliées dans un fil nommé. Les décisions et les prochaines étapes indiquent leur source.
- **Tous les agents sont au courant.** `mem install` ajoute un court bloc de consignes aux instructions globales de chaque agent, un hook de démarrage là où l'agent en accepte un, et un serveur MCP en lecture seule pour les agents sans terminal.
- **Un hub local pour tout voir.** `mem ui` ouvre une page en lecture seule sur `127.0.0.1` : les mémoires, l'activité des agents sur une même ligne de temps, un réseau de qui travaille où et des mémoires qui se renvoient les unes aux autres, l'état des branchements, les notes de relais.
- **Local par défaut.** Python 3.9 ou plus récent, bibliothèque standard. La synchronisation facultative passe par un dossier privé que tu choisis.
- **En français ou en anglais** : messages, consignes écrites aux agents et page.

## Nouveautés de la v2.0

Retrouve une conversation par son sujet, relie-la à une session d’un autre agent et consulte les décisions dans le hub. Vérifie les contradictions possibles, compare deux versions et restaure une fiche. Tu peux aussi synchroniser les éléments choisis entre deux machines.

**[Guide v2.0 et mise à jour](docs/v2.fr.md)** · [Historique des changements](CHANGELOG.md)

![Fil de démonstration entre Claude Code et Codex](docs/img/threads-fr.png)

## Le hub en images

Toutes les captures viennent d'un hub fictif construit par [`docs/demo/make_demo_home.py`](docs/demo/make_demo_home.py).

<table>
<tr>
<td width="50%" valign="top">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/overview-fr-dark.png">
  <img src="docs/img/overview-fr-light.png" alt="Aperçu : ce que contient la mémoire et comment les agents se relaient">
</picture>

<sub>Aperçu : ce que contient la mémoire et comment les agents se relaient</sub>

</td>
<td width="50%" valign="top">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/activity-fr-dark.png">
  <img src="docs/img/activity-fr-light.png" alt="Activité : les sessions de tous les agents sur une même ligne de temps">
</picture>

<sub>Activité : les sessions de tous les agents sur une même ligne de temps</sub>

</td>
</tr>
<tr>
<td width="50%" valign="top">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/memories-fr-dark.png">
  <img src="docs/img/memories-fr-light.png" alt="Mémoires : lecture, renvois cliquables, chemin du fichier">
</picture>

<sub>Mémoires : lecture, renvois cliquables, chemin du fichier</sub>

</td>
<td width="50%" valign="top">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/network-agents-fr-dark.png">
  <img src="docs/img/network-agents-fr-light.png" alt="Réseau : qui travaille où, et les dossiers partagés par plusieurs agents">
</picture>

<sub>Réseau : qui travaille où, et les dossiers partagés par plusieurs agents</sub>

</td>
</tr>
</table>

## Installer

```sh
git clone https://github.com/gth-ai/mem.git ~/.agents/mem
python3 ~/.agents/mem/bin/mem install --lang fr --name "Ton prénom"
```

Sous Windows (PowerShell) :

```powershell
git clone https://github.com/gth-ai/mem.git $HOME\.agents\mem
py $HOME\.agents\mem\bin\mem install --lang fr --name "Ton prénom"
```

`--name` sert aux consignes (« Sam ne doit jamais avoir à répéter... ») ; par défaut, « l'utilisateur ». `mem install` crée le lien `~/.local/bin/mem` vers le script (sous Windows, il y écrit `mem.cmd` et `mem`, comme le fait npm) : `~/.local/bin` doit être dans le `PATH`. Ensuite, pour tout vérifier :

```sh
mem doctor
```

Relancer `mem install` est sans danger : la commande n'ajoute que ce qui manque et ne met à jour que ce qui a vieilli.

**Codex** demande qu'un humain approuve chaque hook une fois : ouvrir Codex, choisir « Review hooks », touche `t` sur `mem hook codex`. `mem doctor` signale quand c'est encore à faire.

## Utiliser

```
mem                     contexte du dossier courant (mémoires + dernier travail de n'importe quel agent)
mem resume              reprendre le travail qu'un autre agent a laissé ici (un fil à la fois)
mem search <mots>       chercher dans toutes les mémoires de tous les projets
mem show <nom>          lire une mémoire
mem add "<titre>" --desc "<une ligne>" --body "<détail>"   mémoriser un fait durable (--global : valable partout)
mem handoff "<état, prochaine étape, points bloquants>"     laisser une note avant de changer d'agent
mem thread              lister les fils nommés du projet
mem resume --thread NOM reprendre la fiche et la dernière conversation liée
mem search --sessions MOTS    chercher aussi dans les conversations
mem audit               repérer les fiches à vérifier
mem history NOM         afficher les versions
mem restore NOM VERSION prévisualiser la restauration
mem sync --help         choisir les éléments à échanger
mem sessions            sessions récentes, tous agents, tous projets
mem ui                  ouvrir le hub dans le navigateur
mem doctor              vérifier chaque branchement
mem uninstall           montrer ce que l'installation a ajouté ; --yes le retire
```

Ce que voit un autre agent quand il reprend le travail dans un dossier (`mem resume`, sur le hub de démonstration) :

```
# Reprise : ~/code/acme-api

## Note de relais laissée il y a 12 min par Claude Code

Limite de débit fusionnée. Ensuite : test de charge en préproduction à 200 req/min. Point bloquant : la base de préproduction est petite.

## Fil repris : le plus récent de ce dossier

### Claude Code, aujourd'hui 11:01 : « Ajoute une limite de débit à l'API publique »

Dernières demandes de l'utilisateur (la plus récente en dernier) :
- Ajoute une limite de débit à l'API publique
- Mets 100 par minute et par clé

Dernière réponse de l'agent :

> La limite est en place dans le middleware, avec des tests. Ensuite : un test de charge en préproduction.

## Autres fils dans ce dossier (non chargés : titres seulement)

- hier 17:01 · Codex · « Relis le module d'authentification avant la sortie » · id 96a94cb2
```

En pratique, ce sont les agents qui lancent ces commandes : le bloc de consignes leur dit de consulter la mémoire avant de supposer quoi que ce soit, de lancer `mem resume` quand on dit « continue » ou qu'on arrive d'un autre agent, et de noter les faits durables avec `mem add`. `mem add` refuse un texte qui ressemble à un secret (clé, jeton) : la mémoire dit où trouver un secret, jamais le secret lui-même.

## Ce que `mem install` modifie

Seuls les agents présents sur la machine sont touchés. Chaque fichier modifié a une copie dans `~/.agents/memory/.backups/`, sauf les fichiers qui peuvent contenir des jetons (réglages de Gemini, Hermes, OpenClaw), modifiés sur place et jamais copiés.

| Agent | Consignes | Contexte au démarrage | Autre |
|---|---|---|---|
| Claude Code | bloc dans `~/.claude/CLAUDE.md` | hook `SessionStart` dans `~/.claude/settings.json` | sa mémoire automatique est le dépôt principal |
| Codex | bloc dans `~/.codex/AGENTS.md` | hook `SessionStart` dans `~/.codex/hooks.json` (à approuver une fois) | comptes Orca aussi, s'il y en a |
| Antigravity | règle `~/.gemini/config/rules/memoire-partagee.md` | hook dans `~/.gemini/config/hooks.json` | |
| Gemini CLI | bloc court dans `GEMINI.md`, si le fichier existe | hook dans `~/.gemini/settings.json` | serveur MCP `memoire-partagee` en lecture seule, déclaré de confiance |
| Grok | règle `~/.grok/rules/memoire-partagee.md` | hook au premier outil appelé | règles d'autorisation dans `~/.grok/config.toml` pour les commandes de lecture (`mem context`, `search`, `show`, `resume`, `sessions`, `list`) ; `mem add` et `mem handoff` restent soumis à confirmation |
| Hermes, OpenClaw | | | serveur MCP `memoire-partagee` en lecture seule |
| Agents qui lisent des skills | | | skill dans `~/.agents/skills/memoire-partagee` |

Les blocs sont encadrés par les marqueurs `memoire-partagee:begin` et `memoire-partagee:end` : le reste de chaque fichier n'est jamais touché. Le serveur MCP n'offre que des outils de lecture (`memoire_chercher`, `memoire_lire`, et `memoire_reprise` pour les agents qui reprennent un travail).

## Désinstaller

```sh
mem uninstall          # liste tout ce que l'installation a ajouté, sans rien changer
mem uninstall --yes    # le retire
```

Cela retire les blocs, les règles, les hooks, les entrées MCP, les règles d'autorisation de Grok, le skill et le lien `mem`, et arrête la page. Les mémoires restent dans les dossiers de chaque agent, et le hub `~/.agents/memory` aussi (index, notes de relais, réglages) : supprimer ce dossier pour l'effacer. Codex garde la trace de l'approbation du hook dans son `config.toml` ; elle reste sans effet une fois le hook retiré.

## Réglages

`mem install --lang` et `--name` écrivent `~/.agents/memory/config.json` :

```json
{ "lang": "fr", "user": "Sam" }
```

Clé facultative : `"no_em_dash": true` remplace les tirets cadratins par des deux-points dans les notes que `mem` écrit. Les variables d'environnement l'emportent sur le fichier : `MEM_LANG` (`fr` ou `en`), `MEM_USER`, `MEM_HUB` (un autre dossier de hub), `MEM_PORT` (port de la page, 7717 par défaut), `MEM_NO_UI=1` (ne pas lancer la page depuis les hooks de démarrage).

## La page

`mem ui` sert le hub sur `http://127.0.0.1:7717/`. Elle n'écoute que sur cette machine, refuse toute requête adressée à un autre nom d'hôte, est en lecture seule et n'ouvre que les mémoires présentes dans l'index. Elle se relance seule au démarrage d'une session Claude Code, Antigravity ou Gemini CLI ; `mem ui --stop` l'arrête pour de bon.

## État

Les [tests de régression](tests/test_mem.py) couvrent les fils, les recherches, les versions et deux machines simulées.

Je m'en sers tous les jours sous macOS avec les agents cités plus haut. À chaque envoi sur GitHub, [`tests/smoke.py`](tests/smoke.py) tourne sous macOS, Linux et Windows avec Python 3.9 et 3.12 : il construit le hub de démonstration, puis vérifie install, doctor, resume, search, add, handoff, le hook de démarrage lancé tel qu'il est écrit dans les réglages de Claude Code (cmd et bash sous Windows), le serveur MCP tel qu'il est déclaré, la commande `mem` depuis cmd, PowerShell et bash, la page, et uninstall. Sous Linux et Windows, cela prouve que mem fonctionne avec des fichiers rangés comme il s'y attend ; je n'y utilise pas d'agents au quotidien, donc l'endroit où chaque agent range ses fichiers sur ces systèmes est moins éprouvé que sous macOS. Les agents changent souvent le format de leurs fichiers : si `mem doctor` signale un problème après la mise à jour d'un agent, ouvrir une issue.

## Licence

MIT, voir [LICENSE](LICENSE).
