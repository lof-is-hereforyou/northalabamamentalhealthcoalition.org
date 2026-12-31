#!/usr/bin/env python3
"""NAMHC Sitebuilder: the North Alabama Mental Health Coalition site editor.

A copy of the LOF Sitebuilder (littleorangefish.org/_editor/editor.py, 2026-12-14)
with this site's settings. Fixes to one usually belong in both.

A small local program: it serves the site from this folder's parent at
http://localhost:8020 and lets you click text to edit it, click photos to
replace them, change where a link goes, and add or remove links in body text. Saving writes straight into the page's HTML file, changing only
the words or image you touched. Publishing commits and pushes with git.

Uses only the Python standard library. Nothing here is part of the public
site; the GitHub Pages workflow leaves this folder out of the upload.

  python3 _editor/editor.py            start the editor
  python3 _editor/editor.py --check    run the pre-publish checks and exit
"""
import base64, html, json, mimetypes, os, re, signal, subprocess, sys, threading, time, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PORT = 8020
WORK_BRANCH = "staging"
LIVE_BRANCH = "main"
SHARED = ("crisis", "header", "footer")
PRIVATE_TOP = {".git", "_editor", "notes"}
LOG_PATH = os.path.join(ROOT, ".git", "namhc-editor-log.json")
LOCK = threading.Lock()


def disk_build():
    """A stamp for the editor's own files as they are on disk right now."""
    try:
        return str(int(max(os.path.getmtime(os.path.join(HERE, n)) for n in ("editor.py", "overlay.js", "overlay.css", "desk.py", "desk.html", "tools/build_minutes.py"))))
    except OSError:
        return "?"


BUILD = disk_build()  # the version this running editor was started from
UNDO = []  # list of {"label": str, "files": {relpath: bytes|None}, "log_len": int}

mimetypes.add_type("image/webp", ".webp")
mimetypes.add_type("font/woff2", ".woff2")

# ----------------------------------------------------------------- HTML scanning
TOKEN = re.compile(
    r"<!--.*?-->|<script\b.*?</script\s*>|<style\b.*?</style\s*>|<![^>]*>|</?[a-zA-Z][^>]*>",
    re.S | re.I)
ATTR = re.compile(r'([a-zA-Z_:][-a-zA-Z0-9_:.]*)\s*=\s*"([^"]*)"')
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def norm(s):
    return re.sub(r"\s+", " ", s or "").strip()


def digits(s):
    return re.sub(r"\D", "", s or "")


def region_of(stack):
    if any("data-built" in el["attrs"] for el in stack):
        return None  # written from other files when the site is published (see policies/README.md)
    for el in stack:
        cls = el["attrs"].get("class", "").split()
        if el["name"] == "aside" and "crisis" in cls:
            return "crisis"
        if el["name"] == "header" and "site-header" in cls:
            return "header"
        if el["name"] == "footer" and "site-footer" in cls:
            return "footer"
        if el["name"] == "main":
            return "main"
    return None


def scan(src):
    """Find every editable text run, image and link in a page, with exact source positions."""
    texts, imgs, links, stack, problems = [], [], [], [], []
    regions = {}
    counts = {}
    pos = 0

    def emit_text(a, b):
        raw = src[a:b]
        if not raw.strip():
            return
        region = region_of(stack)
        if region is None:
            return
        s = a + (len(raw) - len(raw.lstrip()))
        e = b - (len(raw) - len(raw.rstrip()))
        n = counts.get(("t", region), 0)
        counts[("t", region)] = n + 1
        link = None
        for el in reversed(stack):
            if el["name"] == "a" and "href" in el["attrs"]:
                link = {"s": el["s"], "e": el["e"], "href": el["attrs"]["href"]}
                break
        texts.append({"key": "%s:%d" % (region, n), "s": s, "e": e, "region": region, "link": link})

    for m in TOKEN.finditer(src):
        if m.start() > pos:
            emit_text(pos, m.start())
        tok = m.group(0)
        pos = m.end()
        low = tok[:8].lower()
        if tok.startswith("<!") or low.startswith("<script") or low.startswith("<style"):
            continue
        if tok.startswith("</"):
            name = re.match(r"</\s*([a-zA-Z0-9]+)", tok).group(1).lower()
            idx = None
            for i in range(len(stack) - 1, -1, -1):
                if stack[i]["name"] == name:
                    idx = i
                    break
            if idx is None:
                problems.append("Unexpected closing tag </%s>" % name)
                continue
            if idx != len(stack) - 1:
                problems.append("Tag <%s> closed out of order" % stack[-1]["name"])
            el = stack[idx]
            del stack[idx:]
            if el.get("region_root"):
                regions[el["region_root"]] = (el["s"], m.end())
            continue
        name = re.match(r"<\s*([a-zA-Z0-9]+)", tok).group(1).lower()
        attrs = dict((k.lower(), v) for k, v in ATTR.findall(tok))
        el = {"name": name, "attrs": attrs, "s": m.start(), "e": m.end()}
        if name == "img":
            region = region_of(stack)
            if region is not None:
                n = counts.get(("i", region), 0)
                counts[("i", region)] = n + 1
                imgs.append({"key": "%s:%d" % (region, n), "s": m.start(), "e": m.end(),
                             "region": region, "attrs": attrs})
            else:
                imgs.append({"key": None, "s": m.start(), "e": m.end(), "region": None, "attrs": attrs})
        if name == "a" and "href" in attrs:
            region = region_of(stack)
            if region is not None:
                n = counts.get(("a", region), 0)
                counts[("a", region)] = n + 1
                links.append({"key": "%s:%d" % (region, n), "s": m.start(), "e": m.end(),
                              "region": region, "attrs": attrs})
        if name in VOID or tok.rstrip().endswith("/>"):
            continue
        before = region_of(stack)
        stack.append(el)
        after = region_of(stack)
        if after is not None and before is None:
            el["region_root"] = after
    if pos < len(src):
        emit_text(pos, len(src))
    for el in stack:
        problems.append("Tag <%s> is never closed" % el["name"])
    return {"texts": texts, "imgs": imgs, "links": links, "regions": regions, "problems": problems}


def set_attr(tag, name, value):
    value = html.escape(value, quote=True)
    pat = re.compile(r'(\s%s\s*=\s*")[^"]*(")' % re.escape(name), re.I)
    if pat.search(tag):
        return pat.sub(lambda m: m.group(1) + value + m.group(2), tag, count=1)
    close = "/>" if tag.rstrip().endswith("/>") else ">"
    return tag[: tag.rstrip().rfind(close)].rstrip() + ' %s="%s"%s' % (name, value, close)


def remove_attr(tag, name):
    return re.sub(r'\s+%s\s*=\s*"[^"]*"' % re.escape(name), "", tag, count=1, flags=re.I)


def apply_edits(src, edits):
    for s, e, rep in sorted(edits, key=lambda x: -x[0]):
        src = src[:s] + rep + src[e:]
    return src


# ----------------------------------------------------------------- files
def rel_ok(rel):
    rel = rel.replace("\\", "/").lstrip("/")
    parts = [p for p in rel.split("/") if p]
    if not parts or any(p in ("..", ".") for p in parts) or parts[0] in PRIVATE_TOP:
        return None
    if parts[-1].endswith((".command", ".py")) or parts[-1].startswith(".git"):
        return None
    return "/".join(parts)


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


def write(rel, text):
    with open(os.path.join(ROOT, rel), "w", encoding="utf-8", newline="") as f:
        f.write(text)


def all_html():
    out = []
    for base, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if not (base == ROOT and d in PRIVATE_TOP) and not d.startswith(".")]
        for f in files:
            if f.endswith(".html"):
                out.append(os.path.relpath(os.path.join(base, f), ROOT).replace(os.sep, "/"))
    return sorted(out)


def full_pages():
    """Pages that carry the shared crisis bar, header and footer."""
    return [p for p in all_html() if 'class="site-header"' in read(p)]


def page_label(rel):
    if rel == "index.html":
        return "Home"
    if rel == "404.html":
        return "Not-found page"
    return rel.replace("/index.html", "").replace("-", " ").strip("/").capitalize()


# ----------------------------------------------------------------- change log and undo
def load_log():
    try:
        with open(LOG_PATH, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []


def save_log(log):
    try:
        with open(LOG_PATH, "w", encoding="utf-8") as f:
            json.dump(log, f)
    except Exception:
        pass


def snapshot(rels):
    files = {}
    for rel in rels:
        p = os.path.join(ROOT, rel)
        files[rel] = open(p, "rb").read() if os.path.exists(p) else None
    return files


def record(label, files_before, entry):
    log = load_log()
    UNDO.append({"label": label, "files": files_before, "log_len": len(log)})
    del UNDO[:-50]
    entry["time"] = time.strftime("%H:%M")
    log.append(entry)
    save_log(log)


# ----------------------------------------------------------------- git
def git(*args):
    try:
        p = subprocess.run(["git"] + list(args), cwd=ROOT, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, timeout=120)
        return p.returncode, p.stdout.decode("utf-8", "replace").strip()
    except Exception as ex:
        return 1, str(ex)


def git_status():
    code, branch = git("rev-parse", "--abbrev-ref", "HEAD")
    _, por = git("status", "--porcelain")
    changed = [l[3:] for l in por.splitlines() if l.strip()]
    code2, ahead = git("rev-list", "--count", "origin/%s..HEAD" % WORK_BRANCH)
    code3, live_behind = git("rev-list", "--count", "origin/%s..origin/%s" % (LIVE_BRANCH, WORK_BRANCH))
    return {
        "branch": branch if code == 0 else "?",
        "changed": changed,
        "unpushed": int(ahead) if code2 == 0 and ahead.isdigit() else 0,
        "live_behind": int(live_behind) if code3 == 0 and live_behind.isdigit() else 0,
        "log": load_log(),
        "can_undo": bool(UNDO),
        "pages": len(full_pages()),
        "build": BUILD,
        "disk_build": disk_build(),
    }


# ----------------------------------------------------------------- pre-publish checks
def normalize_shared(block):
    block = re.sub(r'\s+aria-current="page"', "", block)
    block = re.sub(r'((?:href|src)=")(?:(?:\.\./)+|\./|/)(?!/)', r"\1", block)
    return block


def run_checks():
    """Return a list of {"level": "error"|"warn", "page": str, "msg": str}."""
    out = []

    def err(page, msg):
        out.append({"level": "error", "page": page, "msg": msg})

    pages = full_pages()
    scans = {}
    for p in all_html():
        src = read(p)
        if "data-lof-" in src or "__editor" in src:
            err(p, "Editor markup was saved into this page. Ask Claude to clean it.")
        sc = scan(src)
        scans[p] = (src, sc)
        for prob in sc["problems"]:
            err(p, "HTML structure problem: %s." % prob)
        # links and images resolve
        base = os.path.dirname(p)
        for m in re.finditer(r'(?:href|src)="([^"]*)"', src):
            url = m.group(1)
            if not url or url.startswith(("http://", "https://", "mailto:", "tel:", "sms:", "#", "data:")):
                continue
            path = url.split("#")[0].split("?")[0]
            if not path:
                continue
            target = os.path.normpath(os.path.join(ROOT, path.lstrip("/")) if path.startswith("/")
                                      else os.path.join(ROOT, base, path))
            if os.path.isdir(target):
                target = os.path.join(target, "index.html")
            if not os.path.exists(target):
                err(p, 'Broken link or missing file: "%s".' % url)
        # images have descriptions
        for im in sc["imgs"]:
            a = im["attrs"]
            if "alt" not in a:
                err(p, 'Image "%s" has no description (alt) attribute.' % a.get("src", "?"))
            elif "/photos/" in a.get("src", "") and not a["alt"].strip():
                err(p, 'Photo "%s" needs a description for screen readers.' % os.path.basename(a.get("src", "")))
        # phone links dial the number they show
        for t in sc["texts"]:
            link = t["link"]
            if not link or not link["href"].startswith(("tel:", "sms:")):
                continue
            shown = digits(html.unescape(src[t["s"]:t["e"]]))
            dial = digits(link["href"])
            if shown and shown != dial and "1" + shown != dial:
                err(p, 'Phone link shows "%s" but dials %s.' % (norm(src[t["s"]:t["e"]]), dial))

    # crisis bar present and shared blocks identical
    ref = {}
    for p in pages:
        src, sc = scans[p]
        if "crisis" not in sc["regions"]:
            err(p, "The crisis bar is missing from this page.")
        elif 'href="tel:988"' not in src[sc["regions"]["crisis"][0]:sc["regions"]["crisis"][1]]:
            err(p, "The crisis bar no longer links to 988.")
        for region in SHARED:
            if region not in sc["regions"]:
                if region != "crisis":
                    err(p, "The shared %s is missing from this page." % region)
                continue
            a, b = sc["regions"][region]
            block = normalize_shared(src[a:b])
            if region not in ref:
                ref[region] = (p, block)
            elif block != ref[region][1]:
                err(p, "The %s does not match the one on %s." % (
                    {"crisis": "crisis bar", "header": "header", "footer": "footer"}[region],
                    page_label(ref[region][0])))
    if not pages:
        err("", "No pages with the standard header were found.")
    return out


# ----------------------------------------------------------------- serving pages for editing
def render_for_edit(rel):
    src = read(rel)
    if 'class="site-header"' not in src:
        return src  # redirect stubs: serve untouched
    sc = scan(src)
    edits = []
    for t in sc["texts"]:
        extra = ""
        if t["link"]:
            scheme = t["link"]["href"].split(":")[0]
            if scheme in ("tel", "sms", "mailto"):
                extra = ' data-lof-link="%s"' % scheme
        if t["region"] in SHARED:
            extra += ' data-lof-shared="1"'
        edits.append((t["s"], t["e"], '<span data-lof-t="%s"%s>%s</span>' % (t["key"], extra, src[t["s"]:t["e"]])))
    for im in sc["imgs"]:
        if im["region"] == "main":
            tag = src[im["s"]:im["e"]]
            edits.append((im["s"], im["e"], set_attr(tag, "data-lof-i", im["key"])))
    for ln in sc["links"]:
        if ln["region"] == "crisis":
            continue  # crisis bar links are protected
        tag = set_attr(src[ln["s"]:ln["e"]], "data-lof-a", ln["key"])
        if ln["region"] in SHARED:
            tag = set_attr(tag, "data-lof-ashared", "1")
        edits.append((ln["s"], ln["e"], tag))
    out = apply_edits(src, edits)
    inject = ('<link rel="stylesheet" href="/__editor/overlay.css">\n'
              '<script src="/__editor/overlay.js" data-page="%s"></script>\n' % html.escape(rel))
    i = out.lower().rfind("</body>")
    return out[:i] + inject + out[i:] if i >= 0 else out + inject


# ----------------------------------------------------------------- API actions
class Problem(Exception):
    pass


def derive_href(href, old, new):
    scheme = href.split(":")[0]
    if scheme in ("tel", "sms"):
        od, nd = digits(old), digits(new)
        if not nd or nd == od:
            return None
        if scheme == "sms":
            return "sms:" + nd
        if len(nd) == 10:
            return "tel:+1" + nd
        if len(nd) == 11 and nd[0] == "1":
            return "tel:+" + nd
        return "tel:" + nd
    if scheme == "mailto":
        rest = href[len("mailto:"):]
        addr, _, query = rest.partition("?")
        if norm(old) == addr and EMAIL.match(new):
            return "mailto:" + new + ("?" + query if query else "")
    return None


def api_text(d):
    page = rel_ok(d.get("page", ""))
    key, old, new = d.get("key", ""), norm(d.get("old")), norm(d.get("new"))
    if not page or not os.path.exists(os.path.join(ROOT, page)):
        raise Problem("That page was not found.")
    if not new:
        raise Problem("Text can't be left empty. Removing a piece of the page is a structural change; ask Claude.")
    region = key.split(":")[0]
    pages = full_pages() if region in SHARED else [page]
    plan, bad, new_href = {}, [], None
    for p in pages:
        src = read(p)
        t = dict((x["key"], x) for x in scan(src)["texts"]).get(key)
        if not t or norm(html.unescape(src[t["s"]:t["e"]])) != old:
            bad.append(page_label(p))
            continue
        edits = [(t["s"], t["e"], html.escape(new, quote=False))]
        if t["link"]:
            h = derive_href(t["link"]["href"], old, new)
            if h and h != t["link"]["href"]:
                new_href = h
                edits.append((t["link"]["s"], t["link"]["e"], set_attr(src[t["link"]["s"]:t["link"]["e"]], "href", h)))
        plan[p] = apply_edits(src, edits)
    if bad:
        if region in SHARED:
            raise Problem("Not saved. This shared text is different on: %s. The pages are out of sync; ask Claude to fix them." % ", ".join(bad))
        raise Problem("Not saved. This page changed on disk since it was loaded. Reload the page and try again.")
    before = snapshot(plan.keys())
    for p, text in plan.items():
        write(p, text)
    where = "all %d pages" % len(plan) if region in SHARED else page_label(page)
    record("text edit", before, {"kind": "text", "page": where, "old": old, "new": new,
                                 "note": ("link now " + new_href) if new_href else ""})
    msg = "Saved on %s." % where if region in SHARED else "Saved."
    if new_href:
        msg += " Link updated to %s." % new_href
    return {"ok": True, "message": msg, "href": new_href, "shared": region in SHARED}


# ---- links
PHONE = re.compile(r"^\+?[\d\s().-]+$")
DOMAIN = re.compile(r"^[a-z0-9-]+(\.[a-z0-9-]+)+([/?#]\S*)?$", re.I)
SCHEMED = ("http://", "https://", "mailto:", "tel:", "sms:")


def canon_href(page, href):
    """A link's destination in one comparable form: full address, or /site/path."""
    href = html.unescape(href or "")
    if href.lower().startswith(SCHEMED) or href.startswith("#"):
        return href
    path, sep, frag = href.partition("#")
    if path.startswith("/"):
        full = path
    else:
        full = "/" + os.path.join(os.path.dirname(page), path).replace(os.sep, "/")
    out = os.path.normpath(full).replace(os.sep, "/")
    if path.endswith("/") or path == "":
        out = out.rstrip("/") + "/"
    return out + sep + frag


def internal_href(page, rel, is_dir, frag):
    tail = (rel + "/" if is_dir else rel) if rel else ""
    if page == "404.html":
        h = "/" + tail          # the not-found page can appear at any depth
    else:
        h = "../" * page.count("/") + tail
    return h + ("#" + frag if frag else "")


def phone_href(scheme, value):
    nd = digits(value)
    if scheme == "sms":
        return "sms:" + nd
    if len(nd) == 10:
        return "tel:+1" + nd
    if len(nd) == 11 and nd[0] == "1":
        return "tel:+" + nd
    return "tel:" + nd


def resolve_dest(value, old_href):
    """Turn what was typed into a destination. Returns a dict describing it."""
    v = (value or "").strip()
    if not v:
        raise Problem("Type where the link should go, or pick a page.")
    if re.search(r'["<>]', v):
        raise Problem('A link can\'t contain the characters " < or >.')
    low = v.lower()
    old_scheme = old_href.split(":")[0].lower() if ":" in old_href else ""
    if low.startswith(("http://", "https://")):
        if re.search(r"\s", v) or "." not in urlparse(v).netloc:
            raise Problem("That web address doesn't look complete. Copy it from the browser's address bar.")
        return {"kind": "web", "href": v}
    if low.startswith("mailto:") or EMAIL.match(v):
        addr = v[7:] if low.startswith("mailto:") else v
        addr, _, query = addr.partition("?")
        if not EMAIL.match(addr):
            raise Problem("That email address doesn't look complete.")
        if not query and old_scheme == "mailto":
            query = old_href.partition("?")[2]      # keep an existing subject line
        return {"kind": "mailto", "href": "mailto:" + addr + ("?" + query if query else ""), "addr": addr}
    if low.startswith(("tel:", "sms:")) or (PHONE.match(v) and len(digits(v)) >= 3):
        scheme = low[:3] if low.startswith(("tel:", "sms:")) else ("sms" if old_scheme == "sms" else "tel")
        num = v[4:] if low.startswith(("tel:", "sms:")) else v
        if not PHONE.match(num) or len(digits(num)) < 3:
            raise Problem("That phone number doesn't look complete.")
        return {"kind": scheme, "href": phone_href(scheme, num)}
    if v.startswith("#"):
        if not re.match(r"^#[A-Za-z][-\w:.]*$", v):
            raise Problem("That section name isn't valid.")
        return {"kind": "anchor", "href": v, "frag": v[1:]}
    if v.startswith("/"):
        path, _, frag = v.partition("#")
        if "?" in path or re.search(r"\s", v):
            raise Problem("A page on this site is written like /resources/ with no spaces or question marks.")
        rel = path.strip("/")
        if rel and not rel_ok(rel):
            raise Problem("That part of the site can't be linked to.")
        fs = os.path.join(ROOT, rel)
        is_dir = os.path.isdir(fs)
        target = os.path.join(fs, "index.html") if is_dir else fs
        if not os.path.isfile(target):
            raise Problem('There is no page or file at "%s" on this site. Pick one from the list.' % path)
        if frag:
            body = read(os.path.relpath(target, ROOT).replace(os.sep, "/")) if target.endswith(".html") else ""
            if not re.search(r'\sid="%s"' % re.escape(frag), body):
                raise Problem('The page "%s" has no section called "%s".' % (path, frag))
        return {"kind": "page", "rel": rel, "is_dir": is_dir, "frag": frag,
                "show": "/" + (rel + "/" if is_dir and rel else rel) + ("#" + frag if frag else "")}
    if DOMAIN.match(v):
        return {"kind": "web", "href": "https://" + v}
    raise Problem("That doesn't look like a web address, an email address, a phone number or a page on this site. "
                  "A web address looks like https://example.org and a page on this site looks like /resources/.")


def api_link(d):
    page = rel_ok(d.get("page", ""))
    key = d.get("key", "")
    if not page or not os.path.exists(os.path.join(ROOT, page)):
        raise Problem("That page was not found.")
    region = key.split(":")[0]
    if region == "crisis":
        raise Problem("Links in the crisis bar are protected. Ask Claude if one needs to change.")
    old_canon = canon_href(page, d.get("old", ""))
    dest = resolve_dest(d.get("new"), html.unescape(d.get("old", "")))
    if dest["kind"] == "anchor":
        if region in SHARED:
            raise Problem("A link in the header or footer can't point to a section of one page. Use a page address like /sponsors/#become.")
        if not re.search(r'\sid="%s"' % re.escape(dest["frag"]), read(page)):
            raise Problem('This page has no section called "%s".' % dest["frag"])
    pages = full_pages() if region in SHARED else [page]
    plan, bad, this_href, label = {}, [], None, ""
    for p in pages:
        src = read(p)
        sc = scan(src)
        ln = dict((x["key"], x) for x in sc["links"]).get(key)
        if not ln or canon_href(p, ln["attrs"]["href"]) != old_canon:
            bad.append(page_label(p))
            continue
        old_href = html.unescape(ln["attrs"]["href"])
        inside = [norm(html.unescape(src[t["s"]:t["e"]])) for t in sc["texts"] if t["link"] and t["link"]["s"] == ln["s"]]
        if p == page:
            label = " ".join(inside)[:80]
        scheme = old_href.split(":")[0]
        if scheme in ("tel", "sms"):
            dial = digits(old_href)
            if any(digits(t) and (digits(t) == dial or "1" + digits(t) == dial) for t in inside):
                raise Problem("This link shows its phone number. Click the number itself and change it there; the link follows the number shown.")
        if scheme == "mailto":
            addr = old_href[7:].partition("?")[0]
            if addr in inside and dest.get("addr") != addr:
                raise Problem("This link shows its email address. Click the address itself and change it there; the link follows the address shown.")
        new_href = internal_href(p, dest["rel"], dest["is_dir"], dest["frag"]) if dest["kind"] == "page" else dest["href"]
        tag = set_attr(src[ln["s"]:ln["e"]], "href", new_href)
        if new_tab(dest):
            tag = set_attr(set_attr(tag, "target", "_blank"), "rel", "noopener")
        elif old_href.lower().startswith(("http://", "https://")) or new_tab({"href": old_href.partition("#")[0]}):
            tag = remove_attr(remove_attr(tag, "target"), "rel")
        if p == page:
            this_href = new_href
        plan[p] = apply_edits(src, [(ln["s"], ln["e"], tag)])
    if bad:
        if region in SHARED:
            raise Problem("Not saved. This shared link is different on: %s. The pages are out of sync; ask Claude to fix them." % ", ".join(bad))
        raise Problem("Not saved. This page changed on disk since it was loaded. Reload the page and try again.")
    new_show = dest["show"] if dest["kind"] == "page" else dest["href"]
    if all(read(p) == text for p, text in plan.items()):
        raise Problem("That is where the link already goes.")
    before = snapshot(plan.keys())
    for p, text in plan.items():
        write(p, text)
    where = "all %d pages" % len(plan) if region in SHARED else page_label(page)
    record("link change", before, {"kind": "link", "page": where, "old": old_canon, "new": new_show,
                                   "note": label or "(image link)"})
    msg = "Link saved on %s." % where if region in SHARED else "Link saved."
    if dest["kind"] == "web":
        msg += " It opens in a new tab."
    return {"ok": True, "message": msg, "href": this_href, "external": dest["kind"] == "web",
            "was_external": html.unescape(d.get("old", "")).lower().startswith(("http://", "https://"))}


# ---- add and remove links in body text
ENTITY = re.compile(r"&(?:#\d+|#[xX][0-9a-fA-F]+|[A-Za-z][A-Za-z0-9]*);|.", re.S)


def unescape_map(raw):
    """The words of a text run as a reader sees them, with where each character sits in the source."""
    chars, pos = [], []
    for m in ENTITY.finditer(raw):
        for ch in html.unescape(m.group(0)):
            chars.append(ch)
            pos.append(m.start())
    pos.append(len(raw))
    return "".join(chars), pos


def api_addlink(d):
    page = rel_ok(d.get("page", ""))
    key, run = d.get("key", ""), d.get("run", "")
    if not page or not os.path.exists(os.path.join(ROOT, page)):
        raise Problem("That page was not found.")
    if key.split(":")[0] != "main":
        raise Problem("Links can be added in the body of a page. The crisis bar, header and footer are shared and protected; ask Claude to change those.")
    try:
        a, b = int(d.get("start")), int(d.get("end"))
    except (TypeError, ValueError):
        raise Problem("Select the words to link first.")
    src = read(page)
    t = dict((x["key"], x) for x in scan(src)["texts"]).get(key)
    if not t:
        raise Problem("Not saved. This page changed on disk since it was loaded. Reload the page and try again.")
    raw = src[t["s"]:t["e"]]
    text, pos = unescape_map(raw)
    if text != run:
        raise Problem("Not saved. This page changed on disk since it was loaded. Reload the page and try again.")
    if t["link"]:
        raise Problem("These words are already part of a link. Point at the link and choose Change link.")
    if not (0 <= a < b <= len(text)):
        raise Problem("Select the words to link first.")
    while a < b and text[a].isspace():
        a += 1
    while b > a and text[b - 1].isspace():
        b -= 1
    if a >= b:
        raise Problem("Select the words to link first.")
    if (0 < a < len(text) and pos[a] == pos[a - 1]) or (b < len(text) and pos[b] == pos[b - 1]):
        raise Problem("That selection cuts through a special character. Select slightly different words.")
    sel = text[a:b]
    dest = resolve_dest(d.get("new"), "")
    if dest["kind"] == "anchor" and not re.search(r'\sid="%s"' % re.escape(dest["frag"]), src):
        raise Problem('This page has no section called "%s".' % dest["frag"])
    new_href = internal_href(page, dest["rel"], dest["is_dir"], dest["frag"]) if dest["kind"] == "page" else dest["href"]
    if dest["kind"] in ("tel", "sms"):
        dial, shown = digits(new_href), digits(sel)
        if shown and shown != dial and "1" + shown != dial:
            raise Problem("These words show a phone number that is not the one the link would dial. Select words without a number, or use the same number.")
    tag = '<a href="%s"%s>' % (html.escape(new_href, quote=True), ' target="_blank" rel="noopener"' if new_tab(dest) else "")
    new_raw = raw[:pos[a]] + tag + raw[pos[a]:pos[b]] + "</a>" + raw[pos[b]:]
    before = snapshot([page])
    write(page, src[:t["s"]] + new_raw + src[t["e"]:])
    new_show = dest["show"] if dest["kind"] == "page" else dest["href"]
    record("add link", before, {"kind": "link", "page": page_label(page), "old": "(no link)", "new": new_show,
                                "note": sel[:80]})
    msg = "Link added."
    if dest["kind"] == "web":
        msg += " It opens in a new tab."
    return {"ok": True, "message": msg}


def api_unlink(d):
    page = rel_ok(d.get("page", ""))
    key = d.get("key", "")
    if not page or not os.path.exists(os.path.join(ROOT, page)):
        raise Problem("That page was not found.")
    if key.split(":")[0] != "main":
        raise Problem("Only links in the body of a page can be removed here. The crisis bar, header and footer are shared and protected; ask Claude.")
    src = read(page)
    ln = dict((x["key"], x) for x in scan(src)["links"]).get(key)
    if not ln or canon_href(page, ln["attrs"]["href"]) != canon_href(page, d.get("old", "")):
        raise Problem("Not saved. This page changed on disk since it was loaded. Reload the page and try again.")
    if re.search(r"\bbtn\b|button", ln["attrs"].get("class", "")):
        raise Problem("This link is styled as a button. Removing it changes the design; ask Claude.")
    close = src.lower().find("</a>", ln["e"])
    inner = src[ln["e"]:close] if close >= 0 else ""
    if close < 0 or re.search(r"<(img|svg|picture|a)\b", inner, re.I) or not norm(re.sub(r"<[^>]*>", "", inner)):
        raise Problem("This link wraps a picture or other design element. Removing it changes the design; ask Claude.")
    label = norm(html.unescape(re.sub(r"<[^>]*>", "", inner)))
    before = snapshot([page])
    write(page, src[:ln["s"]] + inner + src[close + 4:])
    record("remove link", before, {"kind": "link", "page": page_label(page), "old": canon_href(page, d.get("old", "")),
                                   "new": "(no link)", "note": label[:80]})
    return {"ok": True, "message": "Link removed. The words stay on the page."}


def site_pages():
    out = []
    for p in full_pages():
        if p == "404.html":
            continue
        path = "/" + (p[: -len("index.html")] if p.endswith("index.html") else p)
        out.append({"path": path, "label": page_label(p)})
    return out


def api_image(d):
    page = rel_ok(d.get("page", ""))
    key, alt = d.get("key", ""), norm(d.get("alt"))
    if not page or not os.path.exists(os.path.join(ROOT, page)):
        raise Problem("That page was not found.")
    src = read(page)
    im = dict((x["key"], x) for x in scan(src)["imgs"] if x["key"]).get(key)
    if not im or im["attrs"].get("src", "") != d.get("old_src", ""):
        raise Problem("Not saved. This page changed on disk since it was loaded. Reload the page and try again.")
    old_src = im["attrs"]["src"]
    if "/photos/" in old_src and not alt:
        raise Problem("Please describe the photo in a few words. Screen readers read this aloud.")
    tag = src[im["s"]:im["e"]]
    touched = [page]
    new_src = old_src
    data = d.get("data")
    if data:
        raw = base64.b64decode(data.split(",")[-1])
        if raw[:3] != b"\xff\xd8\xff" or len(raw) > 6 * 1024 * 1024:
            raise Problem("That image could not be used. Try a JPG or PNG under 6 MB.")
        folder, fname = os.path.split(old_src)
        stem = re.sub(r"-\d{6}-\d{6}$", "", os.path.splitext(fname)[0])
        new_name = "%s-%s.jpg" % (stem, time.strftime("%y%m%d-%H%M%S"))
        new_src = folder + "/" + new_name
        img_rel = os.path.normpath(os.path.join(os.path.dirname(page), new_src.lstrip("/")) if not new_src.startswith("/")
                                   else new_src.lstrip("/")).replace(os.sep, "/")
        if not rel_ok(img_rel) or not img_rel.startswith("assets/"):
            raise Problem("Images can only be saved inside the assets folder.")
        touched.append(img_rel)
        before = snapshot(touched)
        with open(os.path.join(ROOT, img_rel), "wb") as f:
            f.write(raw)
        tag = set_attr(tag, "src", new_src)
    else:
        before = snapshot(touched)
    tag = set_attr(tag, "alt", alt)
    write(page, apply_edits(src, [(im["s"], im["e"], tag)]))
    record("image", before, {"kind": "image", "page": page_label(page),
                             "old": os.path.basename(old_src),
                             "new": os.path.basename(new_src) if data else "(same photo)",
                             "note": 'description: "%s"' % alt})
    return {"ok": True, "message": "Photo replaced." if data else "Description saved.", "src": new_src, "alt": alt}


def api_undo(d):
    if not UNDO:
        raise Problem("Nothing to undo. Undo only covers changes made since the editor was started.")
    op = UNDO.pop()
    for rel, content in op["files"].items():
        p = os.path.join(ROOT, rel)
        if content is None:
            if os.path.exists(p):
                os.remove(p)
        else:
            with open(p, "wb") as f:
                f.write(content)
    save_log(load_log()[: op["log_len"]])
    return {"ok": True, "message": "Undid the last change. Reloading."}


def api_discard(d):
    code, out = git("checkout", "--", ".")
    if code != 0:
        raise Problem("Could not discard: " + out)
    git("clean", "-fd", "--", "assets", "files")
    del UNDO[:]
    save_log([])
    return {"ok": True, "message": "All unpublished changes were discarded. Reloading."}


def sync_with_github(branch):
    """Bring in commits that are on GitHub but not on this Mac (for example the
    CNAME file GitHub adds when a custom domain is saved), so a push is never
    rejected. Uses a normal merge; on a conflict nothing is changed."""
    code, out = git("fetch", "origin")
    if code != 0:
        raise Problem("Could not reach GitHub to check for newer work. Check the internet connection and try again.\n\n" + out)
    code, n = git("rev-list", "--count", "HEAD..origin/%s" % branch)
    if code != 0 or not n.isdigit() or int(n) == 0:
        return ""
    code, out = git("merge", "--no-edit", "-m", "Bring in changes made on GitHub (%s)" % branch, "origin/%s" % branch)
    if code != 0:
        git("merge", "--abort")
        raise Problem("GitHub has %s change(s) on %s that clash with the edits on this Mac. Nothing was published. Ask Claude to sort this out.\n\n%s" % (n, branch, out))
    return "Brought in %s change(s) made on GitHub (%s)." % (n, branch)


def api_publish(d):
    st = git_status()
    if st["branch"] != WORK_BRANCH:
        raise Problem('The working copy is on branch "%s", not "%s". Ask Claude to sort this out before publishing.' % (st["branch"], WORK_BRANCH))
    errors = [c for c in run_checks() if c["level"] == "error"]
    if errors:
        raise Problem("Checks failed; nothing was published.")
    note = norm(d.get("note")) or "Content edits"
    steps = []
    if st["changed"]:
        code, out = git("add", "-A")
        code, out = git("commit", "-m", note)
        steps.append(out)
        if code != 0:
            raise Problem("Could not save a version (git commit failed):\n" + out)
    elif not st["unpushed"]:
        raise Problem("There is nothing new to publish.")
    steps.append(sync_with_github(WORK_BRANCH))
    code, out = git("push", "origin", WORK_BRANCH)
    steps.append(out)
    if code != 0:
        raise Problem("Your changes are saved as a version on this Mac, but the push to GitHub failed:\n" + out)
    del UNDO[:]
    save_log([])
    return {"ok": True, "message": "Published to staging.", "detail": "\n".join(steps)}


def api_golive(d):
    if d.get("confirm") != "GO LIVE":
        raise Problem('Type GO LIVE exactly to confirm.')
    st = git_status()
    if st["branch"] != WORK_BRANCH or st["changed"] or st["unpushed"]:
        raise Problem("Publish your changes to staging first. Go live only promotes what is already on staging.")
    errors = [c for c in run_checks() if c["level"] == "error"]
    if errors:
        raise Problem("Checks failed; nothing went live.")
    # The live branch can gain commits on GitHub itself (Pages adds CNAME when the
    # custom domain is saved). Merge those into staging first and push staging,
    # so the push to live is a plain fast-forward.
    note = sync_with_github(LIVE_BRANCH)
    if note:
        code, out = git("push", "origin", WORK_BRANCH)
        if code != 0:
            raise Problem("Go live stopped: staging could not be updated on GitHub. Nothing went live.\n\n" + out)
    code, out = git("push", "origin", "%s:%s" % (WORK_BRANCH, LIVE_BRANCH))
    if code != 0:
        raise Problem("Go live failed; the public site did not change. Ask Claude to look at it.\n\n" + out)
    git("branch", "-f", LIVE_BRANCH, WORK_BRANCH)
    git("fetch", "origin")
    return {"ok": True, "message": "The live branch now matches staging." + (" " + note if note else ""), "detail": out}


def new_tab(dest):
    """Web links and links to files (PDF, Word, PowerPoint, Excel) open in a new tab."""
    if dest.get("kind") == "web":
        return True
    return bool(re.search(r"\.(pdf|docx?|pptx?|xlsx?)$", dest.get("rel") or dest.get("href") or "", re.I))


ACTIONS = {"text": api_text, "image": api_image, "link": api_link, "addlink": api_addlink, "unlink": api_unlink, "undo": api_undo, "discard": api_discard,
           "publish": api_publish, "golive": api_golive}

# The Minutes & resources desk (desk.py, desk.html): list editing for Stay Informed and Resources.
sys.path.insert(0, HERE)
import desk as _desk  # noqa: E402
_desk.setup(sys.modules[__name__])
ACTIONS.update(_desk.ACTIONS)


# ----------------------------------------------------------------- HTTP server
class Handler(BaseHTTPRequestHandler):
    server_version = "LOFEditor/1"

    def log_message(self, fmt, *args):
        pass

    def local_only(self):
        host = (self.headers.get("Host") or "").split(":")[0]
        return host in ("localhost", "127.0.0.1")

    def send(self, code, body, ctype="text/html; charset=utf-8", extra=None):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def send_json(self, obj, code=200):
        self.send(code, json.dumps(obj), "application/json")

    def do_GET(self):
        if not self.local_only():
            return self.send(403, "Local use only.")
        path = unquote(urlparse(self.path).path)
        if path.startswith("/__editor/"):
            name = path[len("/__editor/"):]
            if name in ("overlay.js", "overlay.css"):
                with open(os.path.join(HERE, name), "rb") as f:
                    return self.send(200, f.read(), "text/css" if name.endswith(".css") else "application/javascript")
            if name == "desk":
                with open(os.path.join(HERE, "desk.html"), "rb") as f:
                    return self.send(200, f.read())
            if name == "api/desk":
                with LOCK:
                    return self.send_json(_desk.state())
            if name == "api/status":
                with LOCK:
                    return self.send_json(git_status())
            if name == "api/pages":
                with LOCK:
                    return self.send_json({"pages": site_pages()})
            if name == "api/check":
                with LOCK:
                    return self.send_json({"results": run_checks()})
            return self.send(404, "Not found")
        rel = path.lstrip("/")
        fs = os.path.join(ROOT, rel)
        if os.path.isdir(fs):
            if not path.endswith("/"):
                return self.send(301, "", extra={"Location": path + "/"})
            rel = (rel + "index.html") if rel else "index.html"
        rel = rel_ok(rel)
        if not rel or not os.path.isfile(os.path.join(ROOT, rel)):
            nf = os.path.join(ROOT, "404.html")
            return self.send(404, render_for_edit("404.html") if os.path.exists(nf) else "Not found")
        if rel.endswith(".html"):
            with LOCK:
                return self.send(200, render_for_edit(rel))
        with open(os.path.join(ROOT, rel), "rb") as f:
            return self.send(200, f.read(), mimetypes.guess_type(rel)[0] or "application/octet-stream")

    do_HEAD = do_GET

    def do_POST(self):
        if not self.local_only() or self.headers.get("X-LOF-Editor") != "1":
            return self.send(403, "Forbidden")
        path = urlparse(self.path).path
        name = path[len("/__editor/api/"):] if path.startswith("/__editor/api/") else ""
        action = ACTIONS.get(name)
        if not action:
            return self.send(404, "Not found")
        try:
            n = int(self.headers.get("Content-Length") or 0)
            data = json.loads(self.rfile.read(n).decode("utf-8") or "{}")
            with LOCK:
                result = action(data)
            self.send_json(result)
        except Problem as p:
            self.send_json({"ok": False, "message": str(p)})
        except Exception as ex:
            self.send_json({"ok": False, "message": "Unexpected error: %s" % ex})


def running_build():
    """The build stamp of whatever editor already answers on the port, or None."""
    try:
        from urllib.request import urlopen
        with urlopen("http://127.0.0.1:%d/__editor/api/status" % PORT, timeout=20) as r:
            return json.loads(r.read().decode("utf-8")).get("build")
    except Exception:
        return None


def stop_old_editor():
    """Stop an older editor.py holding the port. Never touches any other program."""
    try:
        out = subprocess.run(["lsof", "-nP", "-tiTCP:%d" % PORT, "-sTCP:LISTEN"],
                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=10).stdout.decode()
    except Exception:
        return False
    stopped = False
    for pid in [int(x) for x in out.split() if x.isdigit()]:
        if pid == os.getpid():
            continue
        try:
            cmd = subprocess.run(["ps", "-p", str(pid), "-o", "command="], stdout=subprocess.PIPE,
                                 timeout=10).stdout.decode()
            if "editor.py" not in cmd:
                print("Port %d is in use by another program: %s" % (PORT, cmd.strip()))
                continue
            os.kill(pid, signal.SIGTERM)
            stopped = True
        except Exception:
            pass
    return stopped


def main():
    if "--check" in sys.argv:
        results = run_checks()
        for r in results:
            print("%s  %s  %s" % (r["level"].upper(), r["page"] or "-", r["msg"]))
        print("%d problem(s) on %d pages." % (len(results), len(full_pages())))
        sys.exit(1 if any(r["level"] == "error" for r in results) else 0)
    code, branch = git("rev-parse", "--abbrev-ref", "HEAD")
    if code == 0 and branch != WORK_BRANCH:
        _, por = git("status", "--porcelain")
        if not por.strip():
            git("checkout", WORK_BRANCH)
    url = "http://localhost:%d/" % PORT
    try:
        server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    except OSError:
        if running_build() == BUILD:
            print("The editor is already running. Opening it.")
            webbrowser.open(url)
            return
        print("An older copy of the editor is still running. Replacing it with the current version.")
        server = None
        if stop_old_editor():
            for _ in range(20):
                try:
                    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
                    break
                except OSError:
                    time.sleep(0.25)
        if server is None:
            print("Could not replace it. Close every other Terminal window running the editor")
            print("(or restart the Mac), then double-click edit.command again.")
            return
    print("NAMHC Sitebuilder (North Alabama Mental Health Coalition site editor)")
    print("  Editing: %s" % ROOT)
    print("  Open:    %s" % url)
    print("  Close this window to stop the editor.")
    if "--no-open" not in sys.argv:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
