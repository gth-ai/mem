#!/usr/bin/env python3
"""End-to-end check of mem on a fictional home folder, on macOS, Linux and Windows.

    python3 tests/smoke.py

Builds the demo hub in a temporary folder, then runs what an agent would run:
install, doctor, resume, search, add, handoff, the startup hook exactly as it was
written into the agent's settings, the MCP server as it was registered, the
`mem` command from the PATH, the page, and uninstall. Exits non-zero on any failure.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MEM = os.path.join(REPO, "bin", "mem")
DEMO = os.path.join(REPO, "docs", "demo", "make_demo_home.py")
WIN = os.name == "nt"
PORT = os.environ.get("MEM_SMOKE_PORT", "7795")
FAILED = []


def check(name, ok, detail=""):
    print("%s %s" % ("ok  " if ok else "FAIL", name))
    if not ok:
        FAILED.append(name)
        if detail:
            print("     " + str(detail).strip().replace("\n", "\n     ")[:3000])


def main():
    tmp = tempfile.mkdtemp(prefix="mem-smoke-")
    home = os.path.join(os.path.realpath(tmp), "home")
    # A stand-in `gemini` on the PATH: mem only registers its MCP server where Gemini CLI is installed.
    fake = os.path.join(os.path.realpath(tmp), "fakebin")
    os.makedirs(fake)
    with open(os.path.join(fake, "gemini.cmd" if WIN else "gemini"), "w") as fh:
        fh.write("@echo off\r\n" if WIN else "#!/bin/sh\n")
    if not WIN:
        os.chmod(os.path.join(fake, "gemini"), 0o755)
    env = dict(os.environ, HOME=home, USERPROFILE=home, MEM_LANG="en", MEM_PORT=PORT, MEM_NO_UI="1", PYTHONDONTWRITEBYTECODE="1",
               PATH=fake + os.pathsep + os.environ.get("PATH", ""))
    for k in ("MEM_SESSION_ID", "CODEX_THREAD_ID", "CODEX_SESSION_ID", "CLAUDE_CODE_SESSION_ID", "MEM_HUB", "PYTHONIOENCODING", "PYTHONUTF8"):
        env.pop(k, None)
    acme = os.path.join(home, "code", "acme-api")

    def run(argv, cwd=None, inp=None, shell=False, extra=None):
        e = dict(env, **(extra or {}))
        try:
            return subprocess.run(argv, cwd=cwd or home, input=inp, shell=shell, env=e, capture_output=True,
                                  text=True, encoding="utf-8", errors="replace", timeout=120)
        except subprocess.TimeoutExpired as ex:
            return subprocess.CompletedProcess(argv, 124, ex.stdout or "", "timeout")

    def mem(*args, cwd=None, inp=None):
        return run([sys.executable, MEM] + list(args), cwd=cwd, inp=inp)

    try:
        r = run([sys.executable, DEMO, home, "--lang", "en"], cwd=REPO)
        check("demo hub and install", r.returncode == 0 and os.path.isdir(acme), r.stdout + r.stderr)
        if r.returncode:
            return

        r = mem("install", "--lang", "en")
        settings = json.load(open(os.path.join(home, ".claude", "settings.json"), encoding="utf-8"))
        n = sum(1 for e in settings.get("hooks", {}).get("SessionStart", []) for h in e.get("hooks", [])
                if "hook claude" in h.get("command", ""))
        check("a second install changes nothing", r.returncode == 0 and n == 1, r.stdout + r.stderr)

        r = mem("doctor")
        last = [x for x in r.stdout.splitlines() if x.strip()][-1:] or [""]
        check("doctor says everything is in place", last[0].strip() == "Everything is in place.", r.stdout + r.stderr)

        r = mem("resume", cwd=acme)
        check("resume finds the thread and the handoff note",
              "Add rate limiting to the public API" in r.stdout and "Rate limiter merged" in r.stdout, r.stdout + r.stderr)

        r = mem("search", "deploy")
        check("search finds a project memory", "deploy-pipeline" in r.stdout, r.stdout + r.stderr)

        r = mem("add", "Smoke check", "--desc", "written by the smoke test, with accents: déjà vu", "--body", "ok",
                cwd=acme)
        r2 = mem("search", "smoke")
        check("add, then search finds it", r.returncode == 0 and "smoke-check" in r2.stdout, r.stdout + r.stderr + r2.stdout)

        import uuid
        r = mem("handoff", "Smoke handoff: next step is the release", "--id",
                str(uuid.uuid5(uuid.NAMESPACE_URL, "mem-demo-0")), cwd=acme)
        r2 = mem("resume", cwd=acme)
        check("handoff shows up in resume", r.returncode == 0 and "Smoke handoff" in r2.stdout, r.stdout + r.stderr + r2.stdout)

        # The startup hook, run exactly as written in Claude Code's settings, through the shell.
        settings = json.load(open(os.path.join(home, ".claude", "settings.json"), encoding="utf-8"))
        cmds = [h["command"] for e in settings.get("hooks", {}).get("SessionStart", []) for h in e.get("hooks", [])
                if "hook claude" in h.get("command", "")]
        check("Claude Code hook is installed", len(cmds) == 1, json.dumps(settings, indent=2))
        payload = json.dumps({"cwd": acme, "session_id": "smoke", "hook_event_name": "SessionStart"})
        shells = [("default shell", None)]
        if WIN and shutil.which("bash"):
            shells.append(("bash", shutil.which("bash")))
        for label, sh in shells:
            if not cmds:
                break
            r = run([sh, "-c", cmds[0]], inp=payload) if sh else run(cmds[0], inp=payload, shell=True)
            try:
                ctx = json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"]
            except Exception:
                ctx = ""
            check("hook command runs (%s)" % label, "Add rate limiting" in ctx, (cmds[0], r.stdout[:800], r.stderr))

        # The MCP server, run as registered for Gemini CLI.
        gs = json.load(open(os.path.join(home, ".gemini", "settings.json"), encoding="utf-8"))
        sv = (gs.get("mcpServers") or {}).get("memoire-partagee")
        check("Gemini MCP server is registered", bool(sv), json.dumps(gs, indent=2))
        if sv:
            msgs = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}},
                    {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                     "params": {"name": "memoire_chercher", "arguments": {"mots": "deploy"}}}]
            r = run([sv["command"]] + list(sv.get("args") or []), inp="".join(json.dumps(m) + "\n" for m in msgs))
            check("MCP server answers a search", "deploy-pipeline" in r.stdout, (sv, r.stdout[:800], r.stderr))

        # The `mem` command from the PATH, as an agent types it.
        bindir = os.path.join(home, ".local", "bin")
        path = bindir + os.pathsep + env.get("PATH", "")
        r = run("mem search deploy", shell=True, extra={"PATH": path})
        check("`mem` runs from the PATH", "deploy-pipeline" in r.stdout, (os.listdir(bindir) if os.path.isdir(bindir) else "no bin dir", r.stdout[:400], r.stderr))
        if WIN and shutil.which("bash"):
            r = run([shutil.which("bash"), "-c", "mem search deploy"], extra={"PATH": path})
            check("`mem` runs from the PATH (bash)", "deploy-pipeline" in r.stdout, (r.stdout[:400], r.stderr))

        # The command exactly as the instruction block tells agents to run it, in every shell at hand.
        block = open(os.path.join(home, ".claude", "CLAUDE.md"), encoding="utf-8").read()
        import re
        m = re.search(r"`([^`\s]+/mem(?:\.cmd)?)`", block)
        check("instruction block names the command", bool(m), block[:600])
        if m:
            cmd = m.group(1) + " search deploy"
            shells = [("default shell", None)]
            if WIN:
                shells += [(n, shutil.which(n)) for n in ("powershell", "bash") if shutil.which(n)]
            for label, sh in shells:
                argv = cmd if not sh else ([sh, "-NoProfile", "-Command", cmd] if label == "powershell" else [sh, "-c", cmd])
                r = run(argv, shell=sh is None)
                check("block command runs (%s)" % label, "deploy-pipeline" in r.stdout, (cmd, r.stdout[:300], r.stderr[:600]))

        r = mem("add", "Limit", "--desc", "Unconfirmed delay", "--kind", "hypothesis",
                "--source", "Trial 03", cwd=acme)
        check("save a hypothesis with its source", r.returncode == 0, r.stderr)

        # The page.
        r = mem("ui", "--no-open")
        body, ok = "", False
        for _ in range(40):
            try:
                body = urllib.request.urlopen("http://127.0.0.1:%s/api/overview" % PORT, timeout=3).read().decode("utf-8")
                ok = True
                break
            except Exception:
                time.sleep(0.5)
        check("page serves the overview", ok and "acme-api" in body and "photo-app" in body, (r.stdout, r.stderr, body[:400]))
        if ok:
            with urllib.request.urlopen("http://127.0.0.1:%s/" % PORT, timeout=5) as page:
                markup = page.read().decode("utf8")
            header = markup.partition("<header")[2].partition("</header>")[0]
            check("the shared header exposes the check and mobile navigation in both languages",
                  'id="before-acting"' in header and 'aria-haspopup="dialog"' in header
                  and 'data-en="Before acting">Avant d’agir' in header and 'id="view-select"' in header
                  and header.count('data-view="') == 9)
            from urllib.parse import urlencode
            def api(endpoint, **params):
                url = "http://127.0.0.1:%s/api/%s?%s" % (PORT, endpoint, urlencode(params))
                with urllib.request.urlopen(url, timeout=5) as res:
                    return json.load(res)

            matches = api("search", q="Unconfirmed")["results"]
            hypothesis = next(row for row in matches if row.get("stem") == "limit")
            detail = api("memory", path=hypothesis["path"])
            node = next(n for n in api("network")["memories"]["nodes"] if n["id"] == hypothesis["path"])
            check("hub shares the same review across search, reader and network",
                  detail["qualification"]["kind"] == "hypothesis" and
                  detail["qualification"]["source"] == "Trial 03" and
                  detail["qualification"] == hypothesis["qualification"] == node["qualification"])

            # Exercise the same local write boundary as the hub. Neither a stale
            # confirmation nor a cross-origin request can replace current content.
            from urllib.error import HTTPError
            base = "http://127.0.0.1:" + PORT
            def review(data, origin=base, endpoint="review"):
                request = urllib.request.Request(base + "/api/" + endpoint, json.dumps(data).encode(),
                                                 {"Origin": origin, "Content-Type": "application/json",
                                                  "X-Mem-Control": "1"})
                try:
                    with urllib.request.urlopen(request, timeout=5) as res:
                        reply = json.load(res)
                        return reply if endpoint == "check" else (res.status if reply.get("ok") else 0)
                except HTTPError as exc:
                    exc.close()
                    return exc.code

            monitor = api("monitor")
            check("reading live view keeps monitoring opt-in", monitor["enabled"] is False
                  and monitor["groups"] == [] and monitor["history"] == [])
            work = api("work")["threads"]
            check("hub shows named cross-agent work", any(len(x["sessions"]) == 3 for x in work))
            flags = api("audit")["items"]
            check("review finds the missing link without treating references as conflicts",
                  {r["kind"] for r in flags} == {"broken"}, flags)
            rows = api("search", q="Release")["results"]
            check("search combines memories and sessions", any(r.get("kind") == "session" for r in rows))
            path = next(r["path"] for r in rows if r.get("stem") == "release")
            versions = api("memory", path=path)["versions"]
            diff = api("diff", path=path, left=versions[-1]["id"])["diff"]
            check("hub shows revision diff", "-v1" in diff and "+v2" in diff)
            request = dict(path=detail["path"], revision=detail["revision"], source="Check 12",
                           kind="observation", state="verified", expires="", replacement="", replacement_revision="")
            check("hub restricts review writes to exact local requests",
                  detail["reviewable"] and review(request, "https://example.org") == 403
                  and review(dict(request, path=MEM)) == 409 and review(dict(request, source="")) == 409
                  and review(dict(request, kind="hypothesis")) == 409 and review(dict(request, extra="X")) == 409)
            check("confirming a reviewed revision succeeds only once", review(request) == 200 and review(request) == 409)
            current = api("memory", path=detail["path"])
            check("review updates the source and history", current["qualification"]["state"] == "verified"
                  and current["qualification"]["source"] == "Check 12"
                  and current["revision"] != detail["revision"] and len(current["versions"]) > len(detail["versions"]))
            check("hub rejects stale, foreign and unexpected check inputs",
                  review(dict(path=detail["path"], revision=detail["revision"], use="test", target=""),
                         endpoint="check") == 409
                  and review({}, "https://example.org", "check") == 403
                  and review(dict(request, evidence_file=MEM), endpoint="check") == 409)
            qualified = dict(request, revision=current["revision"], scope="staging", origin="ADR-18", source_revision="v1")
            check("review accepts provenance and rejects sensitive metadata",
                  review(dict(qualified, origin="sk-" + "z"*40)) == 409 and review(qualified) == 200)
            current = api("memory", path=detail["path"])
            query = dict(path=detail["path"], revision=current["revision"], use="modify", target="staging")
            check("before acting checks scope and freshness without mutating the note",
                  review(query, endpoint="check")["level"] == "verify"
                  and review(dict(query, use="explain", target=""), endpoint="check")["level"] == "context"
                  and review(dict(query, target="production"), endpoint="check")["level"] == "stop"
                  and review(dict(query, path=MEM), endpoint="check") == 409
                  and review(dict(query, observed_revision="v1"), endpoint="check") == 409
                  and api("memory", path=detail["path"])["revision"] == current["revision"])
            choice = current["choices"][0]
            replace = dict(request, revision=current["revision"], state="superseded", replacement=choice["name"],
                           replacement_revision=choice["revision"])
            check("replacement requires an unchanged destination",
                  review(dict(replace, replacement_revision="0"*64)) == 409 and review(replace) == 200
                  and api("memory", path=detail["path"])["qualification"]["target"].endswith(choice["name"]+".md"))
        r = mem("ui", "--stop")
        down = False
        for _ in range(20):
            try:
                urllib.request.urlopen("http://127.0.0.1:%s/api/ping" % PORT, timeout=2)
                time.sleep(0.5)
            except Exception:
                down = True
                break
        check("page stops", down, r.stdout + r.stderr)

        r = mem("uninstall", "--yes")
        left = open(os.path.join(home, ".claude", "settings.json"), encoding="utf-8").read() \
            if os.path.exists(os.path.join(home, ".claude", "settings.json")) else ""
        gleft = open(os.path.join(home, ".gemini", "settings.json"), encoding="utf-8").read()
        check("uninstall removes hooks, MCP entry and the command",
              r.returncode == 0 and "hook claude" not in left and "memoire-partagee" not in gleft
              and not any(n.startswith("mem") for n in (os.listdir(bindir) if os.path.isdir(bindir) else [])),
              r.stdout + r.stderr)
        r = mem("search", "deploy")
        check("memories are still there after uninstall", "deploy-pipeline" in r.stdout, r.stdout + r.stderr)
    finally:
        subprocess.run([sys.executable, MEM, "ui", "--stop"], env=env, capture_output=True)
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
    print("\n%s" % ("all checks passed" if not FAILED else "%d check(s) failed" % len(FAILED)))
    sys.exit(1 if FAILED else 0)
