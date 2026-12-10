# mem

**Une seule mémoire pour tous les agents de code d'une machine.**

[English](README.md)

J'utilise plusieurs agents de code sur la même machine : Claude Code, Codex, Antigravity, Gemini CLI, Grok, Hermes, OpenClaw. Chacun garde sa propre mémoire et son propre historique ; passer de l'un à l'autre voulait dire tout réexpliquer. `mem` règle ça. Tous les agents lisent et écrivent la même mémoire en Markdown, et n'importe lequel reprend là où un autre s'est arrêté, dans le même dossier, sans me redemander le contexte.

- **Une mémoire, des fichiers simples.** Les mémoires sont des fichiers Markdown avec un court en-tête. Elles restent là où chaque agent les écrit déjà ; `mem` les relie et les indexe dans `~/.agents/memory`.
- **Reprendre un travail.** `mem resume` lit les historiques locaux de tous les agents et donne les dernières demandes et réponses d'un fil, quel que soit l'agent qui l'a mené, avec la note de relais laissée pour le suivant.
- **Tous les agents sont au courant.** `mem install` ajoute un court bloc de consignes aux instructions globales de chaque agent, un hook de démarrage là où l'agent en accepte un, et un serveur MCP en lecture seule pour les agents sans terminal.
- **Un hub local pour tout voir.** `mem ui` ouvre une page en lecture seule sur `127.0.0.1` : les mémoires, l'activité des agents sur une même ligne de temps, un réseau de qui travaille où et des mémoires qui se renvoient les unes aux autres, l'état des branchements, les notes de relais.
- **Rien ne sort de la machine.** Aucun appel réseau, aucune dépendance : un seul fichier Python (3.9 ou plus, bibliothèque standard) et quelques fichiers statiques pour la page.
- **En français ou en anglais** : messages, consignes écrites aux agents et page.

## Installer

```sh
git clone https://github.com/gth-ai/mem.git ~/.agents/mem
python3 ~/.agents/mem/bin/mem install --lang fr --name "Ton prénom"
```

`--name` sert aux consignes (« Sam ne doit jamais avoir à répéter... ») ; par défaut, « l'utilisateur ». `mem install` crée le lien `~/.local/bin/mem` vers le script : `~/.local/bin` doit être dans le `PATH`. Ensuite, pour tout vérifier :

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
mem sessions            sessions récentes, tous agents, tous projets
mem ui                  ouvrir le hub dans le navigateur
mem doctor              vérifier chaque branchement
mem uninstall           montrer ce que l'installation a ajouté ; --yes le retire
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

Je m'en sers tous les jours sous macOS avec les agents cités plus haut. Linux devrait fonctionner pour l'essentiel (mêmes chemins, la page s'ouvre dans le navigateur par défaut), mais je ne l'ai pas testé ; Windows n'est pas pris en charge. Les agents changent souvent le format de leurs fichiers : si `mem doctor` signale un problème après la mise à jour d'un agent, ouvrir une issue.

## Licence

MIT, voir [LICENSE](LICENSE).
