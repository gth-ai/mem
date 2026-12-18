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
- **Un hub local.** `mem ui` réunit sur `127.0.0.1` les mémoires, l’activité des agents, les liens entre projets, l’état des branchements et les notes de relais. Active le [suivi en direct](#sessions-en-direct) pour voir quelles sessions consomment des ressources et gérer les sessions compatibles sur macOS.
- **Local par défaut.** Python 3.9 ou plus récent, bibliothèque standard. La synchronisation facultative passe par un dossier privé que tu choisis.
- **En français ou en anglais** : messages, consignes écrites aux agents et page.

## Nouveautés de la v2.6.0

**Un seul rappel au démarrage.** Si Codex charge deux fois le même hook au même instant, mem filtre le doublon. Quand plusieurs conversations partagent ton dossier personnel, choisis le sujet avant de relire une réponse.

Utilise `mem doctor --instructions` pour repérer les conflits de configuration et `mem install --dry-run` pour prévisualiser la mise à jour sans rien écrire.

### Vérifier une fiche

Le bouton **Avant d’agir** reste visible dans la barre du hub, quelle que soit la vue. Choisis une fiche de projet ou une fiche globale, indique l’usage prévu et précise la cible si nécessaire. Le hub te dit quoi vérifier sans modifier la fiche ni déclencher d’action.

![Le bouton Avant d’agir dans la barre du hub et sur chaque note de relais](docs/img/handoffs-fr.jpg)

Une règle vérifiée en préproduction s’applique-t-elle en production ? Dans le hub, choisis **Modifier** et saisis `production`. Dans le terminal, la commande équivalente pour la fiche du guide est `mem check seuil-v2 --use modify --target production`.

L’origine, sa révision et le périmètre restent facultatifs. La reprise courte tient en 900 caractères. Le contrôle se fait à la demande, sans service supplémentaire. Un avis ne vaut jamais autorisation.

**[Guide v2.6.0 et mise à jour](docs/v2.fr.md)** · [Exemple complet](docs/v2.fr.md#vérifier-une-décision-avant-dagir) · [Historique des changements](CHANGELOG.md)

## Suivre un travail sur plusieurs agents

Retrouve une conversation par son sujet, relie-la à une session d’un autre agent et consulte les décisions dans le hub. Vérifie les contradictions possibles, compare deux versions et restaure une fiche. Tu peux aussi synchroniser les éléments choisis entre deux machines.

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
mem resume --brief      reprise courte et source, sans fil obligatoire
mem resume              afficher le contexte laissé ici par un autre agent (un fil à la fois)
mem search <mots>       chercher dans toutes les mémoires de tous les projets
mem show <nom>          lire une mémoire
mem add "<titre>" --desc "<une ligne>" --body "<détail>"   mémoriser un fait durable (--global : valable partout)
mem handoff "<état, prochaine étape, points bloquants>"     laisser une note avant de changer d'agent
mem thread              lister les fils nommés du projet
mem resume --thread NOM afficher la fiche et la dernière conversation liée
mem search --sessions MOTS    chercher aussi dans les conversations
mem check NOM --use modify --target staging   vérifier une règle avant de modifier un service
mem review NOM --state disputed     contester une fiche
mem thread FIL --decision-ref NOM   suivre une décision
mem audit               repérer les fiches à vérifier
mem history NOM         afficher les versions
mem restore NOM VERSION prévisualiser la restauration
mem sync --help         choisir les éléments à échanger
mem sessions            sessions récentes, tous agents, tous projets
mem ui                  ouvrir le hub dans le navigateur
mem monitor             afficher le dernier relevé local sur macOS ou Linux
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

En pratique, ce sont les agents qui lancent ces commandes : le bloc de consignes leur dit de consulter la mémoire avant de supposer quoi que ce soit, de réutiliser le contexte pertinent et de lancer `mem resume --brief` si besoin, et de noter les faits durables avec `mem add`. `mem add` refuse un texte qui ressemble à un secret (clé, jeton) : la mémoire dit où trouver un secret, jamais le secret lui-même.

## Sessions en direct

Sur macOS et Linux, ouvre `mem ui` et choisis **En direct → Activer le suivi**, ou lance `mem monitor start`. Un collecteur local par hub relève les processus de ton compte toutes les 15 secondes. Le suivi continue si tu fermes la page ou lances `mem ui --stop`. Après un redémarrage, le prochain hook compatible relance le collecteur si le suivi est activé. **Arrêter le suivi** et **Relancer le suivi** agissent uniquement sur le collecteur. Sous Windows, les autres fonctions de mem restent disponibles.

**Aperçu** affiche le nombre de sessions ouvertes, le CPU, la pression mémoire, la RAM et le swap. Depuis Activité, les résultats de recherche, Fils ou Relais, clique sur **En direct** pour retrouver la session correspondante. Des liens depuis Agents et les vues du projet mènent aussi aux groupes concernés. Depuis **En direct**, ouvre la conversation, le fil lié, les mémoires ou le réseau du projet quand ils sont disponibles. Déplie **Voir les ressources** pour examiner la consommation des processus enfants.

```sh
mem monitor                     # dernier relevé et PID de chaque groupe
mem monitor inspect 1234        # détails des processus du groupe
mem monitor history -n 30       # trente derniers points
mem monitor history -n 5 --json # y compris les groupes de chaque point
mem monitor alerts              # alertes des dernières 24 heures
mem monitor start --quiet       # garder les alertes dans le hub sans notification macOS
mem monitor stop                # arrêter le suivi et sa relance
mem monitor stop --purge        # arrêter et effacer aussi les relevés
```

**Périmètre.** Le compteur indique les groupes d’agents en ligne de commande détectés. Les services partagés peuvent héberger plusieurs conversations et apparaissent à part, tout comme certains outils isolés. La détection dépend des lanceurs et des droits de lecture. Un hook ou des métadonnées locales de Claude Code, Codex ou Antigravity peuvent identifier une conversation. Un nom de dossier seul ne suffit pas.

**OrbStack sur macOS.** Dans **Services partagés**, choisis **Voir les conteneurs** pour afficher le nom, la mémoire et la part du processeur de chaque conteneur actif. Le hub consulte uniquement le socket Docker local d’OrbStack. Le hub garde les résultats en mémoire pendant 30 secondes et les exclut de l’historique. Les totaux de Docker omettent une partie de la mémoire de la machine virtuelle.

**CPU et mémoire.** Le hub affiche la part du processeur à l’échelle de la machine. Le terminal et le JSON comptent 100 % par cœur logique pour les processus et les groupes. Sur huit cœurs, 200 % dans le terminal correspondent à 25 % dans le hub. Le CPU global va toujours de 0 à 100 % et nécessite deux relevés. Pour chaque processus, mem utilise l’estimation de `ps` sur macOS. Sous Linux, il mesure la différence entre deux relevés ou, à défaut, la moyenne depuis le lancement. La somme de la mémoire résidente (RSS) peut compter plusieurs fois des pages partagées. macOS indique directement la pression mémoire. mem estime la RAM utilisée d’après les pages anonymes, câblées et compressées. Sous Linux, une mémoire disponible de 10 % ou moins indique une pression élevée, et de 5 % ou moins une pression critique.

**Alertes.** Le hub signale immédiatement une pression critique, une pression élevée pendant deux minutes, une hausse d’au moins 1 Gio de RSS en cinq minutes pour un agent, au moins 200 processus auxiliaires suivis (Node.js, MCP, node_repl et codedb) pendant cinq minutes, ou un outil isolé rattaché au PID 1 et calme depuis trente minutes. Le même signal est limité à une fois par demi-heure par groupe. Les notifications locales dépendent des autorisations macOS et omettent les noms de projets et de sessions. **Peu d’activité** indique cinq minutes sous 1 % d’un cœur sans changement de processus ni nouveau hook. L’agent peut encore attendre une réponse ou un service distant.

**Confidentialité.** Le collecteur met à jour le dernier relevé sur disque à chaque mesure. Il ajoute un point à l’historique chaque minute et lors des alertes, sur 24 heures glissantes pendant la collecte. Le cache dans `~/.agents/memory/.cache/monitor/` ou `$MEM_HUB/.cache/monitor/` inclut les identifiants de session disponibles, noms de dossiers, types de processus, PID, mesures et heures. Les arguments de certains lanceurs sont examinés en mémoire. Les relevés excluent les commandes, variables d’environnement, chemins complets, titres et messages des conversations. Le hub local retrouve les titres et les chemins pour l’affichage. `mem sync` exclut le cache. Après l’arrêt, l’historique reste sur disque jusqu’à l’expiration des anciens points à la reprise du suivi ou jusqu’à `mem monitor stop --purge`.

### Commandes de session sur macOS

**Dans le hub**, **Arrêter** et **Relancer** peuvent interrompre une tâche en cours. Vérifie l’aperçu et sauvegarde ton travail avant de confirmer. **Relancer** attend la fin de l’agent, puis demande la reprise de la conversation enregistrée dans Terminal. **Reprendre dans Terminal** est aussi disponible depuis Activité pour certaines sessions fermées. Les commandes en cours et les données non sauvegardées ne sont pas restaurées. Consulte [les agents compatibles et les vérifications](docs/v2.fr.md#gérer-les-sessions-sur-macos).

**Dans le terminal**, `mem monitor close 1234` propose un aperçu uniquement pour une session identifiée par un hook et calme depuis au moins 30 minutes. Après vérification et sauvegarde, utilise la commande indiquée avec `--saved --confirm` sous deux minutes. Les deux interfaces revérifient la cible et envoient SIGTERM au seul processus racine. mem ne ferme jamais de session automatiquement. `mem resume` affiche le contexte sans lancer d’agent.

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

Les blocs sont encadrés par les marqueurs `memoire-partagee:begin` et `memoire-partagee:end` : le reste de chaque fichier n'est jamais touché. Le serveur MCP n'offre que des outils de lecture (`memoire_chercher`, `memoire_lire`, `memoire_verifier`, et `memoire_reprise` pour les agents qui reprennent un travail).

## Désinstaller

```sh
mem uninstall          # liste tout ce que l'installation a ajouté, sans rien changer
mem uninstall --yes    # le retire
```

Cela retire les blocs, les règles, les hooks, les entrées MCP, les règles d’autorisation de Grok, le skill et le lien `mem`, et arrête la page. Si le suivi est activé, la désinstallation l’arrête et supprime ses relevés. Si tu l’as déjà arrêté, lance `mem monitor stop --purge` avant de désinstaller pour effacer l’historique conservé.

Les mémoires restent dans les dossiers de chaque agent. Le dossier du hub `~/.agents/memory` conserve l’index, les notes de relais et les réglages. Tu peux supprimer ce dossier pour les effacer. Codex garde la trace de l’approbation du hook dans son `config.toml`. Elle reste sans effet une fois le hook retiré.

## Réglages

`mem install --lang` et `--name` écrivent `~/.agents/memory/config.json` :

```json
{ "lang": "fr", "user": "Sam" }
```

Clé facultative : `"no_em_dash": true` remplace les tirets cadratins par des deux-points dans les notes que `mem` écrit. Les variables d'environnement l'emportent sur le fichier : `MEM_LANG` (`fr` ou `en`), `MEM_USER`, `MEM_HUB` (un autre dossier de hub), `MEM_PORT` (port de la page, 7717 par défaut), `MEM_NO_UI=1` (ne pas lancer la page depuis les hooks de démarrage).

## La page

`mem ui` sert le hub sur `http://127.0.0.1:7717/` par défaut. Le serveur écoute uniquement sur cette machine et accepte `127.0.0.1` et `localhost`. Utilise-le sur une machine de confiance car il n’y a pas d’authentification séparée. Tu peux réviser une mémoire de projet après aperçu et confirmation. Le serveur contrôle l’origine et la version. Les commandes de session exigent une requête de même origine, un aperçu et une confirmation à usage unique sous 90 secondes. Le serveur choisit la commande et le dossier de travail. `mem ui --stop` arrête le serveur web et désactive sa relance par les hooks jusqu’au prochain `mem ui`.

## État

Les [tests de régression](tests/test_mem.py) couvrent les fils, les recherches, les versions et deux machines simulées.

Je m'en sers tous les jours sous macOS avec les agents cités plus haut. À chaque envoi sur GitHub, [`tests/smoke.py`](tests/smoke.py) tourne sous macOS, Linux et Windows avec Python 3.9 et 3.12 : il construit le hub de démonstration, puis vérifie install, doctor, resume, search, add, handoff, le hook de démarrage lancé tel qu'il est écrit dans les réglages de Claude Code (cmd et bash sous Windows), le serveur MCP tel qu'il est déclaré, la commande `mem` depuis cmd, PowerShell et bash, la page, et uninstall. Sous Linux et Windows, cela prouve que mem fonctionne avec des fichiers rangés comme il s'y attend ; je n'y utilise pas d'agents au quotidien, donc l'endroit où chaque agent range ses fichiers sur ces systèmes est moins éprouvé que sous macOS. Les agents changent souvent le format de leurs fichiers : si `mem doctor` signale un problème après la mise à jour d'un agent, ouvrir une issue.

## Licence

MIT, voir [LICENSE](LICENSE).
