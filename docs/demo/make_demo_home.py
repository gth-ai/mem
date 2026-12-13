#!/usr/bin/env python3
"""Build a fictional home folder for screenshots of mem (no real data).

    python3 docs/demo/make_demo_home.py /tmp/mem-demo --lang en
    HOME=/tmp/mem-demo MEM_PORT=7799 python3 bin/mem ui

Creates four projects, about twenty linked memories, sessions of Claude Code,
Codex and Gemini CLI spread over the last month, and handoff notes.
"""
import json
import os
import re
import subprocess
import sys
import time
import uuid

ROOT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else "/tmp/mem-demo")
LANG = sys.argv[sys.argv.index("--lang") + 1] if "--lang" in sys.argv else "en"
FR = LANG == "fr"
MEM = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "bin", "mem")
NOW = time.time()
DAY = 86400


def tr(en, fr):
    return fr if FR else en


def slug(path):
    return re.sub(r"[^A-Za-z0-9]", "-", path)


def iso(ts):
    return time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(ts))


def write(path, text, mtime=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    if mtime:
        os.utime(path, (mtime, mtime))


def jl(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


CODE = os.path.join(ROOT, "code")
PROJECTS = {p: os.path.join(CODE, p) for p in ("acme-api", "photo-app", "docs-site", "infra")}

# (stem, title, description, type, links, age in days)
MEMORIES = {
    "acme-api": [
        ("api-database-port", tr("Database port", "Port de la base"), tr("Postgres runs on port 5433 locally, not 5432", "Postgres tourne sur le port 5433 en local, pas 5432"), "project", ["deploy-pipeline"], 40),
        ("deploy-pipeline", tr("Deploy pipeline", "Chaîne de déploiement"), tr("Deploys go through `make deploy`, staging first, then production", "On déploie avec `make deploy`, d'abord en préproduction puis en production"), "project", ["staging-access", "api-database-port"], 3),
        ("staging-access", tr("Staging access", "Accès à la préproduction"), tr("Staging credentials live in the team password manager, vault Acme", "Les accès de préproduction sont dans le gestionnaire de mots de passe de l'équipe, coffre Acme"), "reference", ["deploy-pipeline"], 25),
        ("auth-decision", tr("Auth decision", "Choix pour l'authentification"), tr("JWT with 15 minute tokens, refresh token in an httpOnly cookie", "JWT de 15 minutes, jeton de rafraîchissement dans un cookie httpOnly"), "project", ["api-rate-limits"], 12),
        ("api-rate-limits", tr("Rate limits", "Limites de débit"), tr("100 requests per minute per key, enforced in middleware", "100 requêtes par minute et par clé, appliquées dans le middleware"), "project", ["auth-decision", "deploy-pipeline"], 2),
        ("flaky-test-orders", tr("Flaky orders test", "Test des commandes instable"), tr("test_orders_concurrency fails on CI about once in ten runs", "test_orders_concurrency échoue en CI environ une fois sur dix"), "project", ["ci-cache", "deploy-pipeline"], 6),
        ("ci-cache", tr("CI cache", "Cache de la CI"), tr("CI cache is keyed on the lockfile hash", "Le cache de la CI dépend de l'empreinte du fichier de verrouillage"), "reference", ["deploy-pipeline"], 70),
    ],
    "photo-app": [
        ("image-pipeline", tr("Image pipeline", "Traitement des images"), tr("Thumbnails are made by a worker, never during upload", "Les vignettes sont faites par un worker, jamais pendant l'envoi"), "project", ["storage-bucket", "api-rate-limits"], 9),
        ("storage-bucket", tr("Storage bucket", "Stockage des originaux"), tr("Originals go to the private bucket photo-originals", "Les originaux vont dans le bucket privé photo-originals"), "project", ["image-pipeline", "backup-schedule"], 30),
        ("ios-build", tr("iOS build", "Build iOS"), tr("Needs Xcode 17; run pod install after every pull", "Il faut Xcode 17 ; lancer pod install après chaque pull"), "project", ["design-tokens"], 110),
        ("design-tokens", tr("Design tokens", "Jetons de design"), tr("Colors come from tokens.json, never hard-coded", "Les couleurs viennent de tokens.json, jamais en dur"), "project", ["docs-style"], 18),
    ],
    "docs-site": [
        ("docs-style", tr("Docs style", "Style de la doc"), tr("Sentence case headings, short paragraphs, no jargon", "Titres en minuscules, paragraphes courts, pas de jargon"), "feedback", ["design-tokens"], 20),
        ("docs-deploy", tr("Docs deploy", "Publication de la doc"), tr("A push to main publishes the site in about two minutes", "Un push sur main publie le site en deux minutes environ"), "project", ["deploy-pipeline", "docs-style"], 4),
        ("search-index", tr("Search index", "Index de recherche"), tr("The search index is rebuilt every night", "L'index de recherche est reconstruit chaque nuit"), "project", ["docs-deploy", "restore-runbook"], 45),
    ],
    "infra": [
        ("backup-schedule", tr("Backup schedule", "Sauvegardes"), tr("Nightly backups at 03:00, kept 30 days", "Sauvegarde chaque nuit à 3 h, gardée 30 jours"), "project", ["restore-test", "storage-bucket"], 15),
        ("restore-test", tr("Restore test", "Test de restauration"), tr("Last full restore test passed in November", "Le dernier test de restauration complet a réussi en novembre"), "project", ["backup-schedule"], 35),
        ("dns-records", tr("DNS records", "Enregistrements DNS"), tr("DNS records are managed in Terraform, not by hand", "Les enregistrements DNS sont gérés dans Terraform, pas à la main"), "reference", ["deploy-pipeline"], 95),
    ],
    "global": [
        ("short-answers", tr("Short answers", "Réponses courtes"), tr("Sam prefers short answers and one question at a time", "Sam préfère des réponses courtes et une question à la fois"), "feedback", ["docs-style"], 8),
        ("commit-style", tr("Commit style", "Style des commits"), tr("Conventional commits, imperative mood, no footer", "Commits conventionnels, à l'impératif, sans pied de message"), "feedback", ["docs-style"], 60),
        ("machine-setup", tr("Machine setup", "Installation de la machine"), tr("Homebrew, Python 3.12, Node 22, Docker Desktop", "Homebrew, Python 3.12, Node 22, Docker Desktop"), "user", [], 50),
    ],
}

# (agent, project, age in hours, requests, answer)
SESSIONS = [
    ("claude", "acme-api", 2, [tr("Add rate limiting to the public API", "Ajoute une limite de débit à l'API publique"), tr("Make it 100 per minute per key", "Mets 100 par minute et par clé")], tr("Rate limiting is in place in the middleware, with tests. Next: a load test on staging.", "La limite est en place dans le middleware, avec des tests. Ensuite : un test de charge en préproduction.")),
    ("codex", "acme-api", 20, [tr("Review the auth module before the release", "Relis le module d'authentification avant la sortie")], tr("Two issues fixed: token expiry was off by one minute, and refresh did not rotate.", "Deux problèmes corrigés : l'expiration avait une minute d'écart et le rafraîchissement ne changeait pas le jeton.")),
    ("gemini", "acme-api", 52, [tr("Why does test_orders_concurrency fail on CI?", "Pourquoi test_orders_concurrency échoue en CI ?")], tr("It races on the shared fixture; I isolated it per test.", "Il y a une course sur la fixture partagée ; je l'ai isolée par test.")),
    ("claude", "acme-api", 140, [tr("Set up the deploy pipeline", "Mets en place la chaîne de déploiement")], tr("make deploy now targets staging first.", "make deploy vise maintenant la préproduction d'abord.")),
    ("codex", "acme-api", 300, [tr("Migrate the orders table", "Migre la table des commandes")], tr("Migration written and tested on a copy.", "Migration écrite et testée sur une copie.")),
    ("claude", "photo-app", 5, [tr("Thumbnails are slow on upload", "Les vignettes ralentissent l'envoi")], tr("Moved thumbnail generation to the worker queue.", "La génération des vignettes passe par la file du worker.")),
    ("gemini", "photo-app", 30, [tr("Check the iOS build on Xcode 17", "Vérifie le build iOS sous Xcode 17")], tr("Builds after pod install; one deprecated API to replace.", "Le build passe après pod install ; une API dépréciée à remplacer.")),
    ("codex", "photo-app", 75, [tr("Use design tokens for the new screens", "Utilise les jetons de design pour les nouveaux écrans")], tr("All colors now come from tokens.json.", "Toutes les couleurs viennent de tokens.json.")),
    ("claude", "photo-app", 200, [tr("Where are the originals stored?", "Où sont stockés les originaux ?")], tr("In the private bucket photo-originals.", "Dans le bucket privé photo-originals.")),
    ("gemini", "docs-site", 9, [tr("Rewrite the getting started page", "Réécris la page de démarrage")], tr("Shorter, sentence case headings, one example per step.", "Plus courte, titres en minuscules, un exemple par étape.")),
    ("claude", "docs-site", 28, [tr("The search misses new pages", "La recherche ne trouve pas les nouvelles pages")], tr("The nightly index job was skipped; it runs again now.", "La reconstruction nocturne avait sauté ; elle tourne de nouveau.")),
    ("codex", "docs-site", 120, [tr("Publish the changelog", "Publie le journal des modifications")], tr("Published; it went live two minutes after the push.", "Publié ; en ligne deux minutes après le push.")),
    ("claude", "infra", 48, [tr("Test a full restore", "Teste une restauration complète")], tr("Restore completed in 18 minutes, all checks passed.", "Restauration faite en 18 minutes, toutes les vérifications passent.")),
    ("claude", "infra", 400, [tr("Move DNS to Terraform", "Passe le DNS dans Terraform")], tr("All records imported; manual edits are no longer needed.", "Tous les enregistrements sont importés ; plus de modification à la main.")),
    ("gemini", "infra", 260, [tr("Schedule nightly backups", "Programme les sauvegardes de nuit")], tr("Backups run at 03:00 and are kept 30 days.", "Sauvegarde à 3 h, gardée 30 jours.")),
    ("claude", "acme-api", 500, [tr("Pick an auth approach", "Choisis une méthode d'authentification")], tr("JWT with short tokens and a refresh cookie.", "JWT courts et cookie de rafraîchissement.")),
    ("codex", "infra", 600, [tr("Audit open ports", "Vérifie les ports ouverts")], tr("Only 22, 80 and 443 are open.", "Seuls 22, 80 et 443 sont ouverts.")),
]

HANDOFFS = [
    ("acme-api", "claude", tr("Rate limiter merged. Next: load test on staging with 200 req/min. Blocker: staging DB is small.", "Limite de débit fusionnée. Ensuite : test de charge en préproduction à 200 req/min. Point bloquant : la base de préproduction est petite.")),
    ("photo-app", "claude", tr("Thumbnails moved to the worker. Next: retry policy for failed jobs.", "Vignettes passées au worker. Ensuite : relance des tâches en échec.")),
    ("docs-site", "gemini", tr("Getting started rewritten. Next: screenshots for steps 3 and 4.", "Page de démarrage réécrite. Ensuite : captures pour les étapes 3 et 4.")),
]


def build():
    if os.path.exists(ROOT):
        sys.exit("%s exists; remove it first" % ROOT)
    for d in (".claude", ".codex", ".gemini/config"):
        os.makedirs(os.path.join(ROOT, d))
    write(os.path.join(ROOT, ".gemini", "settings.json"), "{}\n")
    write(os.path.join(ROOT, ".codex", "hooks.json"), '{"hooks": {}}\n')
    for p in PROJECTS.values():
        os.makedirs(p)
    projects_dir = os.path.join(ROOT, ".claude", "projects")

    for proj, mems in MEMORIES.items():
        mdir = os.path.join(projects_dir, slug(ROOT if proj == "global" else PROJECTS[proj]), "memory")
        index = []
        for stem, title, desc, kind, links, age in mems:
            body = desc + "."
            if links:
                body += "\n\n" + tr("See also: ", "Voir aussi : ") + ", ".join("[[%s]]" % l for l in links) + "."
            text = "---\nname: %s\ndescription: %s\nmetadata:\n  type: %s\n  %s: claude\n  date: %s\n---\n\n%s\n" % (
                stem, json.dumps(desc, ensure_ascii=False), kind, tr("author", "auteur"),
                time.strftime("%Y-%m-%d", time.localtime(NOW - age * DAY)), body)
            write(os.path.join(mdir, stem + ".md"), text, NOW - age * DAY)
            index.append("- [%s](%s.md)%s%s" % (title, stem, tr(": ", " : "), desc))
        write(os.path.join(mdir, "MEMORY.md"), "\n".join(index) + "\n", NOW - min(m[5] for m in mems) * DAY)

    for n, (agent, proj, hours, asks, answer) in enumerate(SESSIONS):
        cwd, end = PROJECTS[proj], NOW - hours * 3600
        start = end - 25 * 60
        sid = str(uuid.uuid5(uuid.NAMESPACE_URL, "mem-demo-%d" % n))
        if agent == "claude":
            lines = []
            for i, a in enumerate(asks):
                lines.append(jl({"type": "user", "cwd": cwd, "sessionId": sid, "timestamp": iso(start + i * 300),
                                 "message": {"role": "user", "content": a}}))
            lines.append(jl({"type": "assistant", "cwd": cwd, "sessionId": sid, "timestamp": iso(end),
                             "message": {"role": "assistant", "content": [{"type": "text", "text": answer}]}}))
            lines.append(jl({"type": "ai-title", "aiTitle": asks[0], "sessionId": sid}))
            write(os.path.join(projects_dir, slug(cwd), sid + ".jsonl"), "\n".join(lines) + "\n", end)
        elif agent == "codex":
            day = time.strftime("%Y/%m/%d", time.localtime(start))
            lines = [jl({"timestamp": iso(start), "type": "session_meta", "payload": {
                "id": sid, "cwd": cwd, "originator": "codex_cli_rs", "source": "cli", "thread_source": "user"}})]
            for i, a in enumerate(asks):
                lines.append(jl({"timestamp": iso(start + i * 300), "type": "response_item", "payload": {
                    "type": "message", "role": "user", "content": [{"type": "input_text", "text": a}]}}))
            lines.append(jl({"timestamp": iso(end), "type": "response_item", "payload": {
                "type": "message", "role": "assistant", "content": [{"type": "output_text", "text": answer}]}}))
            name = "rollout-%s-%s.jsonl" % (time.strftime("%Y-%m-%dT%H-%M-%S", time.localtime(start)), sid)
            write(os.path.join(ROOT, ".codex", "sessions", day, name), "\n".join(lines) + "\n", end)
        else:
            tmp = os.path.join(ROOT, ".gemini", "tmp", "p%02d" % n)
            write(os.path.join(tmp, ".project_root"), cwd)
            lines = [jl({"sessionId": sid, "kind": "main", "startTime": iso(start)})]
            for i, a in enumerate(asks):
                lines.append(jl({"type": "user", "content": a, "timestamp": iso(start + i * 300)}))
            lines.append(jl({"type": "gemini", "content": answer, "timestamp": iso(end)}))
            write(os.path.join(tmp, "chats", "session-%s.jsonl" % sid), "\n".join(lines) + "\n", end)

    env = dict(os.environ, HOME=ROOT, USERPROFILE=ROOT, MEM_LANG=LANG, MEM_PORT=os.environ.get("MEM_PORT", "7799"), MEM_NO_UI="1")
    env.pop("MEM_HUB", None)
    subprocess.run([sys.executable, MEM, "install", "--lang", LANG, "--name", "Sam"], env=env, check=True,
                   stdout=subprocess.DEVNULL)
    for proj, agent, note in HANDOFFS:
        idx = next(i for i, row in enumerate(SESSIONS) if row[:2] == (agent, proj))
        subprocess.run([sys.executable, MEM, "handoff", note, "--id", str(uuid.uuid5(uuid.NAMESPACE_URL, "mem-demo-%d" % idx))], cwd=PROJECTS[proj], check=True,
                       env=dict(env, MEM_AGENT=agent), stdout=subprocess.DEVNULL)
    def checkpoint(proj, *args):
        subprocess.run([sys.executable, MEM, *args], cwd=PROJECTS[proj], check=True,
                       env=dict(env, MEM_AGENT="demo", MEM_SESSION_ID="demo"), stdout=subprocess.DEVNULL)

    def session(n):
        return str(uuid.uuid5(uuid.NAMESPACE_URL, "mem-demo-%d" % n))

    checkpoint("acme-api", "thread", "api", "--link", session(15), "--link", session(1),
               "--goal", tr("Protect the public API", "Protéger l’API publique"),
               "--decision", tr("Rotate refresh tokens", "Renouveler les jetons à chaque utilisation"))
    checkpoint("acme-api", "handoff", "--thread", "api", "--id", session(0),
               "--done", tr("Rate limiting in middleware", "Limite de débit dans le middleware"),
               "--files", "middleware.py", "--next", tr("Load test on staging", "Test de charge en préproduction"))
    checkpoint("photo-app", "thread", "photos", "--link", session(5), "--status", "waiting",
               "--blocker", tr("Waiting for sample images", "En attente des images de test"))
    checkpoint("docs-site", "thread", "docs", "--link", session(9), "--status", "done")
    checkpoint("acme-api", "add", "Release", "--desc", "v1")
    checkpoint("acme-api", "add", "Release", "--desc", "v2", "--update")
    print("Demo home ready: %s" % ROOT)


if __name__ == "__main__":
    build()
