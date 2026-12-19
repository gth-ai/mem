"""Compare an excerpt locally with one already open Aside tab. No navigation."""
from datetime import datetime, timezone
import hashlib
import json
import re
import unicodedata

from . import aside


# Deliberately narrower than a browser URL parser. No arbitrary URL from a note
# may trigger a request, a login, a redirect or a visit to a local service.
_URL = re.compile(
    r"https://(?P<host>(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63})"
    r"(?P<path>/[a-z0-9._~/-]*)?", re.ASCII | re.IGNORECASE)
_LOCAL = {"localhost", "local", "localdomain", "internal", "home", "lan", "corp",
          "test", "invalid", "example", "onion", "arpa", "alt", "intranet"}
_PRIVATE = re.compile(
    r"(?:^|[./_-])(?:token|password|passwd|secret|api[-_]?key|bearer|oauth|reset|invite|login|logout)(?:[./_-]|$)"
    r"|(?:sk-|ghp_|github_pat_|AKIA|AIza|xox[baprs]-|eyJ)[a-z0-9_-]{12,}", re.I)
_MAX_TEXT = 120000
_MARKER = "MEM_WEB_PROOF_29 "
_REASONS = {"not-open", "ambiguous", "changed", "editable", "too-large", "empty"}


def public_url(url):
    """Return a conservative canonical URL or an empty string. No DNS lookup."""
    if not isinstance(url, str) or len(url) > 512:
        return ""
    match = _URL.fullmatch(url)
    if not match:
        return ""
    host = match["host"].lower()
    path = match["path"] or "/"
    if (len(host) > 253 or host.rsplit(".", 1)[-1] in _LOCAL or "localhost" in host.split(".")
            or any(label.startswith("xn--") for label in host.split("."))
            or "//" in path or {".", ".."}.intersection(path.split("/"))
            or _PRIVATE.search(host + path)):
        return ""
    return "https://" + host + path


# A borrowed tab is detached by closeTab. Never open a new tab or navigate the
# existing one. No prompt, quote or other note content is sent to Aside.
_SCRIPT = """
const wanted = __URL__;
const candidates = async () => (await listBrowserTabs()).filter(
  t => t.url === wanted && !t.incognito && !t.isIncognito && !t.private);
const readTab = async () => {
  const tabsFound = await candidates();
  if (!tabsFound.length) return {reason:"not-open"};
  if (tabsFound.length !== 1 || !tabsFound[0].targetId) return {reason:"ambiguous"};
  const id = tabsFound[0].targetId;
  const tab = await attachBrowserTab(id);
  try {
    if (tab.url() !== wanted) return {reason:"changed"};
    const editable = () => tab.evaluate(() =>
      Array.from(document.querySelectorAll('textarea, [contenteditable=true], [role=textbox], input[type=password]'))
        .some(node => node.getClientRects().length > 0));
    if (await editable()) return {reason:"editable"};
    const text = await tab.locator("body").innerText({timeout:4000});
    if (!text.trim()) return {reason:"empty"};
    if (text.length > __MAX__) return {reason:"too-large"};
    const after = await candidates();
    if (after.length !== 1 || after[0].targetId !== id || tab.url() !== wanted)
      return {reason:"changed"};
    if (await editable()) return {reason:"editable"};
    return {url:wanted, text};
  } finally {
    await closeTab(tab);
  }
};
console.log(__MARKER__ + JSON.stringify(await readTab()));
""".replace("__MAX__", str(_MAX_TEXT)).replace("__MARKER__", json.dumps(_MARKER))


def _command(url):
    return ["repl", "--host", "local", "--json", "--agent", "other",
            "--title", "mem source", _SCRIPT.replace("__URL__", json.dumps(url))]


def valid_command(argv):
    """The transport may run this one REPL program with a validated URL."""
    if len(argv) != 9 or not isinstance(argv[-1], str) or len(argv[-1]) > len(_SCRIPT) + 512:
        return False
    match = re.match(r'\nconst wanted = "([^"\n]+)";\n', argv[-1])
    return bool(match and public_url(match[1]) == match[1] and argv == _command(match[1]))


def _read(url):
    output = aside.run(_command(url), timeout=25)
    run = output.get("run") if isinstance(output, dict) else None
    if not isinstance(run, dict) or run.get("error") or not isinstance(run.get("content"), list):
        return None, "malformed"
    lines = [line[len(_MARKER):] for part in run["content"]
             if isinstance(part, dict) and part.get("type") == "text" and isinstance(part.get("text"), str)
             for line in part["text"].split("\n") if line.startswith(_MARKER)]
    if len(lines) != 1:
        return None, "malformed"
    data = json.loads(lines[0])
    if isinstance(data, dict):
        if set(data) == {"reason"} and data["reason"] in _REASONS:
            return None, data["reason"]
        if set(data) == {"url", "text"} and data["url"] == url and isinstance(data["text"], str):
            if len(data["text"]) > _MAX_TEXT:
                return None, "too-large"
            text = _normalize(data["text"])
            if text and "\ufffd" not in text:
                return text, ""
    return None, "malformed"


def _normalize(value):
    return " ".join(unicodedata.normalize("NFC", value).split())


def check(url, quote):
    """A literal match in the displayed text is neither a fact check nor a grant."""
    def result(status, reason="", fingerprint=""):
        return {"status": status, "reason": reason, "fingerprint": fingerprint,
                "url": url if fingerprint else "",
                "checkedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}

    url = public_url(url)
    if not url:
        return result("unavailable", "invalid-url")
    quote = _normalize(quote) if isinstance(quote, str) and len(quote) <= 2000 else ""
    if not (8 <= len(quote) <= 500 and quote.isprintable() and any(c.isalnum() for c in quote)):
        return result("unavailable", "invalid-quote")
    try:
        text, reason = _read(url)
        if not text:
            return result("unavailable", reason)
        digest = "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()
    except aside.AsideError as exc:
        reason = exc.code if exc.code in ("timeout", "busy", "too-large") else "aside-unavailable"
        return result("unavailable", reason)
    except (ValueError, RecursionError, TypeError):
        return result("unavailable", "malformed")
    # Do not silently match a prefix of a number or a word.
    pattern = (r"(?<!\w)" if quote[0].isalnum() else "") + re.escape(quote)
    if quote[0].isdigit():
        pattern = r"(?<!\d[.,])" + pattern
    if quote[-1].isalnum():
        pattern += r"(?!\w)"
    if quote[-1].isdigit():
        pattern += r"(?![.,]\d)"
    return result("matches" if re.search(pattern, text) else "missing", fingerprint=digest)


def sources(note):
    """Take only whole links from the current source field or body."""
    urls = []
    for text in (note["qualification"]["source"], note["body"]):
        for candidate in re.findall(r"https://[^\s<>\"'()\[\]]+", text):
            url = public_url(candidate)
            if url and url not in urls:
                urls.append(url)
                if len(urls) == 10:
                    return urls
    return urls


def evidence(note, url, quote):
    """Never label the note verified. A match is only a dated observation."""
    from . import history
    if (not public_url(url) or public_url(url) not in sources(note)
            or not isinstance(quote, str) or not quote.strip() or quote.strip() not in note["body"]):
        raise ValueError("invalid-evidence")
    result = check(url, quote)
    result.update(revision=history.digest(note["text"]), quoteHash=history.digest(_normalize(quote)))
    return result
