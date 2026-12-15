"""Minutes & resources desk for the NAMHC Sitebuilder.

Served by editor.py at http://localhost:8020/__editor/desk. It edits two pages
that are lists more than prose:

  Stay Informed   add a month's minutes (PDF into files/minutes/, a line in
                  the year list, and the text into the minutes search), replace
                  or remove a month.
  Resources       add, edit, reorder and remove partner logos and the two lists
                  of PDFs (Resource materials, Meeting and presentation materials).

Every change goes through the Sitebuilder's own change log, so Undo, Changes,
Publish to staging and Go live work the same as for text edits.
Uses only the Python standard library (the minutes search text also needs
pdftotext and pdfplumber; without them a month waits in minutes-pending.json).
"""
import base64, datetime, html, os, re, shutil, struct, subprocess, sys, tempfile

E = None  # the editor module (editor.py), set by setup()
HERE = os.path.dirname(os.path.abspath(__file__))
STAY = "stay-informed/index.html"
RES = "resources/index.html"
MJSON = "stay-informed/search/minutes.json"
MJSON_INDEX = "stay-informed/search/minutes-index.json"
MAX_MB = 25

MINUTE_LI = re.compile(
    r'<li><a href="\.\./files/minutes/(\d{4}-\d\d-\d\d)-namhc-minutes\.pdf"[^>]*>([^<]*)</a>'
    r'(?: <a class="mtag"[^>]*>[^<]*</a>)? <span class="kind">PDF</span></li>')
# Meeting materials on Stay Informed: one <li data-date="YYYY-MM-DD"> per file, grouped by meeting on the page.
MAT_LI = re.compile(r'<li data-date="(\d{4}-\d\d-\d\d)">(.*?)</li>', re.S)
MAT_START = '<div class="mat-groups">'
MAT_END = '</div><!-- /mat-groups -->'
LOGO_LI = re.compile(
    r'<li><a href="([^"]+)" target="_blank" rel="noopener"><img src="([^"]+)" width="(\d+)" height="(\d+)" alt="" loading="lazy">([^<]*)</a></li>')
FILE_LI = re.compile(r'<li><a href="([^"]+)"( target="_blank" rel="noopener")?>([^<]*)</a> <span class="kind">([^<]*)</span></li>')
# Resource materials on Resources: grouped by need, each with a source/month line and a one-line description.
CAT_LI = re.compile(r'<li data-cat="([^"]*)"><a href="([^"]+)"( target="_blank" rel="noopener")?>([^<]*)</a> <span class="kind">([^<]*)</span>'
                    r'(?:<span class="res-meta">([^<]*)</span>)?(?:<span class="res-desc">([^<]*)</span>)?</li>')
CAT_START = '<div class="res-groups">'
CAT_END = '</div><!-- /res-groups -->'
NEW_TAB = ' target="_blank" rel="noopener"'  # every file link opens in a new tab
FILE_KINDS = {".pdf": "PDF", ".docx": "Word", ".pptx": "PowerPoint", ".xlsx": "Excel"}
LOGO_KINDS = {".png", ".jpg", ".svg"}
# A slide from the featured presentation sits beside the latest-meeting card (2026-12-15).
SLIDES = "assets/img/meetings"
SLIDE_W = 1080


def setup(editor):
    global E
    E = editor


def tools():
    sys.path.insert(0, os.path.join(HERE, "tools"))
    import build_minutes
    return build_minutes


def bad(msg):
    raise E.Problem(msg)


def upload(d, key="data"):
    data = d.get(key)
    if not data:
        return None
    try:
        raw = base64.b64decode(data.split(",")[-1])
    except Exception:
        bad("The file could not be read. Try choosing it again.")
    if len(raw) > MAX_MB * 1024 * 1024:
        bad("That file is over %d MB. Make it smaller and try again." % MAX_MB)
    return raw


def save_bytes(rel, raw):
    p = os.path.join(E.ROOT, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as f:
        f.write(raw)


def remove_file(rel):
    p = os.path.join(E.ROOT, rel)
    if os.path.exists(p):
        os.remove(p)


def referenced(rel, after=None):
    """Is files/x.pdf (or an image) still linked from any page? after = {page: html not yet re-read}."""
    after = after or {}
    name = rel.split("/", 1)[1] if "/" in rel else rel
    for page in E.all_html():
        text = after[page] if page in after else E.read(page)
        if name in text:
            return True
    return False


def slug(text):
    s = re.sub(r"[^a-z0-9]+", "-", html.unescape(text).lower()).strip("-")
    return s[:70].strip("-") or "file"


def unique(folder, stem, ext, keep=None):
    rel = "%s/%s%s" % (folder, stem, ext)
    n = 2
    while os.path.exists(os.path.join(E.ROOT, rel)) and rel != keep:
        rel = "%s/%s-%d%s" % (folder, stem, n, ext)
        n += 1
    return rel


def text_in(value, label, limit=200):
    v = E.norm(value)
    if not v:
        bad("Please fill in the %s." % label)
    if len(v) > limit:
        bad("The %s is too long." % label)
    return v


# ================================================================ minutes
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August",
          "September", "October", "November", "December"]


def minute_label(date):
    y, m, d = (int(x) for x in date.split("-"))
    return "%s %d, %d minutes" % (MONTHS[m - 1], d, y)


def minutes_region(src):
    """From the latest-meeting card (or the first year, on an older page) to the last year."""
    sec = src.find('<section class="alt" id="minutes">')
    a = src.find('<details class="year"', sec)
    card = src.find('<div class="latest-minutes', sec)
    if 0 <= card < a:
        a = card
    b = src.rfind("</details>", sec, src.find("</section>", sec)) + len("</details>")
    if sec < 0 or a < 0 or b < a:
        bad("The minutes list on the Stay Informed page has an unexpected layout. Ask Claude to look at it.")
    return a, b


def minutes_entries(src):
    a, b = minutes_region(src)
    seen, out = set(), []
    for m in MINUTE_LI.finditer(src[a:b]):
        if m.group(1) not in seen:
            seen.add(m.group(1))
            out.append({"date": m.group(1), "label": minute_label(m.group(1))})
    return out


def featured_topic(date):
    """'Featured Presentation – <topic and presenters>' from the minutes search text, if it is there."""
    try:
        for m in tools().load_json()["meetings"]:
            if m["date"] == date:
                for s in m.get("sections", []):
                    h = re.sub(r"^\s*\d+\.\s*", "", s.get("heading", ""))
                    mm = re.match(r"featured presentation\s*[–—:-]\s*(.+)", h, re.I)
                    if mm:
                        return mm.group(1).strip()
    except Exception:
        pass
    return ""


def long_date(d):
    y, m, day = (int(x) for x in d.split("-"))
    return "%s %d, %d" % (MONTHS[m - 1], day, y)


def render_minutes(entries, mats=None):
    """Latest-meeting card, then one list per year (only the newest year open), short date labels."""
    mats = mats or {}
    entries = sorted(entries, key=lambda e: e["date"], reverse=True)
    years = {}
    for e in entries:
        years.setdefault(e["date"][:4], []).append(e)
    out = []
    if entries:
        d = entries[0]["date"]
        y, m, day = (int(x) for x in d.split("-"))
        topic = featured_topic(d)
        pic = slide_size(d)
        ind = ""
        out.append('        <div class="latest-minutes">')
        out.append(ind + '          <p class="eyebrow">Latest meeting</p>')
        out.append(ind + "          <h3>%s %d, %d</h3>" % (MONTHS[m - 1], day, y))
        if topic:
            out.append(ind + '          <p class="latest-topic"><strong>Featured presentation:</strong> %s</p>' % html.escape(topic, quote=False))
        extra = ""
        if len(mats.get(d, [])) == 1 and not mats[d][0].get("fixed"):
            it = mats[d][0]
            extra = ' <a class="btn btn-quiet" href="%s"%s>View the presentation</a>' % (html.escape(it["href"]), NEW_TAB)
        elif mats.get(d):
            extra = ' <a class="btn btn-quiet" href="#materials-%s">Presentation materials</a>' % d
        out.append(ind + '          <p class="latest-action"><a class="btn" href="../files/minutes/%s-namhc-minutes.pdf" target="_blank" rel="noopener">Read the minutes <span class="kind">PDF</span></a>%s</p>' % (d, extra))
        out.append("        </div>")
        if pic:
            # Beside the heading, intro and card (a grid in site.css); under the card on phones.
            deck = deck_for(d, mats)
            href, tab = (html.escape(deck["href"]), NEW_TAB) if deck else ("#materials-%s" % d, "")
            what = ("the " + html.escape(topic.split(" \u2013 ")[0].split(" - ")[0], quote=True) + " presentation") if topic else "the presentation"
            # Starts with the tag's visible words, so the spoken name matches what people see.
            label = "Featured presentation: " + (("open " + what + " (new tab)") if deck else "see the presentation materials")
            out.append('        <a class="latest-slide" href="%s"%s aria-label="%s"><img src="../%s" width="%d" height="%d" alt="Slide from %s"><span class="slide-tag" aria-hidden="true">Featured presentation</span></a>'
                       % (href, tab, label, slide_rel(d), pic[0], pic[1], what))
    for i, (year, items) in enumerate(sorted(years.items(), reverse=True)):
        out.append('        <details class="year"%s>' % (" open" if i < 1 else ""))
        out.append("          <summary>%s meeting minutes</summary>" % year)
        out.append('          <ul class="files minutes-list">')
        for e in items:
            yy, mo, dd = (int(x) for x in e["date"].split("-"))
            tag = (' <a class="mtag" href="#materials-%s" aria-label="Materials from %s">Materials</a>' % (e["date"], long_date(e["date"]))
                   if mats.get(e["date"]) else "")
            out.append('            <li><a href="../files/minutes/%s-namhc-minutes.pdf" target="_blank" rel="noopener" aria-label="%s, PDF">%s %d</a>%s <span class="kind">PDF</span></li>'
                       % (e["date"], minute_label(e["date"]), MONTHS[mo - 1], dd, tag))
        out.append("          </ul>")
        out.append("        </details>")
    return "\n".join(out).lstrip()


def slide_rel(date):
    return "%s/%s.jpg" % (SLIDES, date)


def slide_size(date):
    p = os.path.join(E.ROOT, slide_rel(date))
    if not os.path.exists(p):
        return None
    with open(p, "rb") as f:
        return image_size(f.read(), ".jpg")


def deck_for(date, mats=None):
    """The meeting's presentation on this Mac: its first PDF, else its first PowerPoint."""
    files = [it for it in (mats if mats is not None else materials_by_date(E.read(STAY))).get(date, []) if not it.get("external")]
    for ext in (".pdf", ".pptx"):
        for it in files:
            if it["href"].lower().endswith(ext):
                return it
    return None


def tool(name):
    for p in (shutil.which(name), "/opt/homebrew/bin/" + name, "/usr/local/bin/" + name, "/usr/bin/" + name):
        if p and os.path.exists(p):
            return p
    return None


def deck_pages(path):
    """How many slides a PDF has (None if this Mac cannot tell)."""
    info = tool("pdfinfo")
    if path.lower().endswith(".pdf") and info:
        try:
            out = subprocess.run([info, path], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=30).stdout.decode("utf-8", "replace")
            m = re.search(r"^Pages:\s+(\d+)", out, re.M)
            return int(m.group(1)) if m else None
        except Exception:
            return None
    return None


def make_slide(date, deck_rel, page=1):
    """Draw one slide of the meeting's presentation as a small JPEG beside the latest-meeting card.
    Uses pdftoppm (any slide of a PDF); without it, macOS can still draw slide 1 (sips for a PDF,
    Quick Look for a PowerPoint). Raises Problem when it cannot."""
    src = os.path.join(E.ROOT, deck_rel)
    out = os.path.join(E.ROOT, slide_rel(date))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    pdf = src.lower().endswith(".pdf")
    tmp = tempfile.mkdtemp(prefix="namhc-slide-")
    try:
        def run(args):
            return subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=120).returncode == 0
        ok = False
        if pdf and tool("pdftoppm"):
            base = os.path.join(tmp, "s")
            ok = run([tool("pdftoppm"), "-f", str(page), "-l", str(page), "-singlefile", "-jpeg",
                      "-jpegopt", "quality=72,progressive=y", "-scale-to-x", str(SLIDE_W), "-scale-to-y", "-1", src, base])
            ok = ok and os.path.exists(base + ".jpg") and shutil.move(base + ".jpg", out)
        elif page != 1:
            bad("This Mac can only draw slide 1. Ask Claude to use slide %d." % page)
        elif pdf and tool("sips"):
            ok = run([tool("sips"), "-s", "format", "jpeg", "-s", "formatOptions", "72", "--resampleWidth", str(SLIDE_W), src, "--out", out])
        elif tool("qlmanage") and tool("sips"):
            run([tool("qlmanage"), "-t", "-s", str(SLIDE_W), "-o", tmp, src])
            png = [f for f in os.listdir(tmp) if f.endswith(".png")]
            ok = bool(png) and run([tool("sips"), "-s", "format", "jpeg", "-s", "formatOptions", "72",
                                    "--resampleWidth", str(SLIDE_W), os.path.join(tmp, png[0]), "--out", out])
        if not ok or not slide_size(date):
            if os.path.exists(out):
                os.remove(out)
            bad("This Mac could not draw a picture of that presentation.")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def auto_slide(date, before):
    """After a presentation is added: draw its slide 1 if the meeting has no picture yet. Returns a note."""
    if slide_size(date):
        return ""
    deck = deck_for(date)
    if not deck:
        return ""
    rel = slide_rel(date)
    before.setdefault(rel, None)
    try:
        make_slide(date, os.path.normpath(os.path.join("stay-informed", deck["href"])).replace(os.sep, "/"))
        return " Slide 1 of the presentation now sits beside the latest-meeting card; pick another slide on the Minutes tab."
    except E.Problem:
        return ""


def slide_state():
    """The picture beside the latest-meeting card, for the Minutes tab."""
    src = E.read(STAY)
    entries = minutes_entries(src)
    if not entries:
        return None
    d = max(e["date"] for e in entries)
    deck = deck_for(d, materials_by_date(src))
    path = os.path.join(E.ROOT, os.path.normpath(os.path.join("stay-informed", deck["href"]))) if deck else None
    return {"date": d, "label": minute_label(d), "has": bool(slide_size(d)), "img": "/" + slide_rel(d),
            "deck": html.unescape(deck["title"]) if deck else None, "pages": deck_pages(path) if path else None,
            "can_pick": bool(deck and deck["href"].lower().endswith(".pdf") and tool("pdftoppm"))}


def api_slide_set(d):
    st = slide_state()
    if not st or st["date"] != (d.get("date") or ""):
        bad("The latest meeting changed. Reload this page.")
    deck = deck_for(st["date"])
    if not deck:
        bad("Add the presentation under Meeting materials first (Resources tab).")
    try:
        page = int(d.get("page") or 1)
    except ValueError:
        page = 1
    if page < 1 or (st["pages"] and page > st["pages"]):
        bad("The presentation has %s slides." % (st["pages"] or "fewer"))
    rel = slide_rel(st["date"])
    before = E.snapshot([STAY, rel])
    make_slide(st["date"], os.path.normpath(os.path.join("stay-informed", deck["href"])).replace(os.sep, "/"), page)
    E.write(STAY, refresh_minutes(E.read(STAY)))
    E.record("slide", before, {"kind": "slide", "page": "Stay informed", "old": "", "new": "Slide %d" % page,
                               "note": "picture beside the latest meeting (%s)" % st["label"]})
    return {"ok": True, "message": "Slide %d now sits beside the latest meeting." % page}


def api_slide_remove(d):
    st = slide_state()
    if not st or not st["has"]:
        bad("There is no picture to take away.")
    rel = slide_rel(st["date"])
    before = E.snapshot([STAY, rel])
    remove_file(rel)
    E.write(STAY, refresh_minutes(E.read(STAY)))
    E.record("slide", before, {"kind": "slide", "page": "Stay informed", "old": "picture", "new": "(none)",
                               "note": "no picture beside the latest meeting (%s)" % st["label"]})
    return {"ok": True, "message": "The latest meeting now shows without a picture."}


def write_minutes(src, entries):
    a, b = minutes_region(src)
    src = src[:a] + render_minutes(entries, materials_by_date(src)) + src[b:]
    E.write(STAY, refresh_materials(src, {e["date"] for e in entries}))


# ------------------------------------------------ resource materials by need (Resources)
def catalog_region(src):
    a = src.find(CAT_START)
    if a < 0:
        return None
    a += len(CAT_START)
    b = src.find(CAT_END, a)
    return (a, b) if b >= 0 else None


def catalog_items(src):
    r = catalog_region(src)
    if not r:
        return []
    out = []
    for raw in re.findall(r'<li data-cat=.*?</li>', src[r[0]:r[1]], re.S):
        m = CAT_LI.fullmatch(raw.strip())
        if not m:
            out.append({"raw": raw.strip(), "fixed": True, "cat": "Other"})
            continue
        href = html.unescape(m.group(2))
        out.append({"cat": html.unescape(m.group(1)), "href": href, "external": href.startswith(("http://", "https://")),
                    "title": html.unescape(m.group(4)), "kindlabel": m.group(5),
                    "meta": html.unescape(m.group(6) or ""), "desc": html.unescape(m.group(7) or "")})
    return out


def render_catalog(items):
    """One block per need, in the order the needs first appear; items keep their order inside a need."""
    cats = {}
    for it in items:
        cats.setdefault(it.get("cat") or "Other", []).append(it)
    out = [""]
    for cat, its in cats.items():
        out.append('          <div class="res-group">')
        out.append("            <h3>%s</h3>" % html.escape(cat, quote=False))
        out.append('            <ul class="res-list">')
        for it in its:
            if it.get("fixed"):
                out.append("              " + it["raw"])
                continue
            meta = '<span class="res-meta">%s</span>' % html.escape(it["meta"], quote=False) if it.get("meta") else ""
            desc = '<span class="res-desc">%s</span>' % html.escape(it["desc"], quote=False) if it.get("desc") else ""
            out.append('              <li data-cat="%s"><a href="%s"%s>%s</a> <span class="kind">%s</span>%s%s</li>'
                       % (html.escape(it["cat"]), html.escape(it["href"]), NEW_TAB, html.escape(it["title"], quote=False),
                          html.escape(it["kindlabel"], quote=False), meta, desc))
        out.append("            </ul>")
        out.append("          </div>")
    return "\n".join(out) + "\n        "


# ------------------------------------------------ meeting materials (Stay Informed)
def materials_region(src):
    a = src.find(MAT_START)
    if a < 0:
        return None
    a += len(MAT_START)
    b = src.find(MAT_END, a)
    return (a, b) if b >= 0 else None


def materials_items(src):
    r = materials_region(src)
    if not r:
        return []
    out = []
    for m in MAT_LI.finditer(src[r[0]:r[1]]):
        it = item_of("files", "<li>%s</li>" % m.group(2))
        it["date"] = m.group(1)
        out.append(it)
    return out


def materials_by_date(src):
    out = {}
    for it in materials_items(src):
        out.setdefault(it["date"], []).append(it)
    return out


def render_materials(items, minute_dates):
    """Materials grouped by meeting (newest first), one fold per year (newest open), each with its minutes link."""
    groups = {}
    for it in sorted(items, key=lambda it: it["date"], reverse=True):
        groups.setdefault(it["date"], []).append(it)
    years = {}
    for d in groups:
        years.setdefault(d[:4], []).append(d)
    out = [""]
    for i, (year, dates) in enumerate(sorted(years.items(), reverse=True)):
        out.append('        <details class="year"%s>' % (" open" if i < 1 else ""))
        out.append("          <summary>%s meeting materials</summary>" % year)
        for d in dates:
            out.append('          <div class="mat-meeting" id="materials-%s">' % d)
            link = ('<a class="mat-minutes" href="../files/minutes/%s-namhc-minutes.pdf" target="_blank" rel="noopener">Minutes <span class="kind">PDF</span></a>' % d
                    if d in minute_dates else '<span class="mat-minutes">Minutes not posted yet</span>')
            out.append('            <div class="mat-head"><h3>%s</h3> %s</div>' % (long_date(d), link))
            out.append('            <ul class="files">')
            for it in groups[d]:
                inner = render_item("files", it)[len("<li>"):-len("</li>")]
                out.append('              <li data-date="%s">%s</li>' % (d, inner))
            out.append("            </ul>")
            out.append("          </div>")
        out.append("        </details>")
    return "\n".join(out) + "\n        "


def refresh_materials(src, minute_dates=None):
    r = materials_region(src)
    if not r:
        return src
    if minute_dates is None:
        minute_dates = {e["date"] for e in minutes_entries(src)}
    return src[:r[0]] + render_materials(materials_items(src), minute_dates) + src[r[1]:]


def refresh_minutes(src):
    """Re-draw the minutes list (Materials tags, latest card) after the materials changed."""
    a, b = minutes_region(src)
    return src[:a] + render_minutes(minutes_entries(src), materials_by_date(src)) + src[b:]


def minutes_state():
    bm = tools()
    src = E.read(STAY)
    try:
        in_search = {m["date"] for m in bm.load_json()["meetings"]}
    except Exception:
        in_search = set()
    pending = set(bm.load_pending())
    return [{"date": e["date"], "label": e["label"], "in_search": e["date"] in in_search,
             "pending": e["date"] in pending} for e in minutes_entries(src)]


def api_minutes_add(d):
    date = (d.get("date") or "").strip()
    try:
        datetime.date.fromisoformat(date)
    except ValueError:
        bad("Please choose the meeting date.")
    raw = upload(d)
    if not raw or raw[:5] != b"%PDF-":
        bad("Please choose the minutes as a PDF file.")
    bm = tools()
    rel = "files/minutes/%s-namhc-minutes.pdf" % date
    replacing = os.path.exists(os.path.join(E.ROOT, rel))
    before = E.snapshot([STAY, MJSON, MJSON_INDEX, rel, os.path.relpath(bm.PENDING, E.ROOT), slide_rel(date)])
    save_bytes(rel, raw)
    src = E.read(STAY)
    entries = [e for e in minutes_entries(src) if e["date"] != date]
    entries.append({"date": date, "label": minute_label(date)})
    note, pending = "", bm.load_pending()
    try:
        entry, problem = bm.meeting_entry(date, os.path.join(E.ROOT, rel))
    except Exception as ex:
        entry, problem = None, "this Mac cannot read PDF text yet (%s)" % ex.__class__.__name__
    if entry:
        data = bm.load_json()
        data["meetings"] = [m for m in data["meetings"] if m["date"] != date] + [entry]
        bm.save_json(data)
        bm.save_pending([p for p in pending if p != date])
        note = "Added to the minutes search (%d sections)." % len(entry["sections"])
        if problem:
            note += " Check: " + problem
    else:
        bm.save_pending(pending + [date])
        note = ("Not in the minutes search yet: %s. The PDF and the list are done; "
                "ask Claude to add the waiting months to the search." % problem)
    note += auto_slide(date, before)
    write_minutes(src, entries)
    E.record("minutes", before, {"kind": "minutes", "page": "Stay informed",
                                 "old": "(replaced the PDF)" if replacing else "",
                                 "new": minute_label(date), "note": note})
    return {"ok": True, "message": ("Replaced " if replacing else "Added ") + minute_label(date) + ". " + note}


def api_minutes_remove(d):
    date = (d.get("date") or "").strip()
    bm = tools()
    src = E.read(STAY)
    entries = minutes_entries(src)
    if date not in {e["date"] for e in entries}:
        bad("That month is not in the list. Reload this page.")
    rel = "files/minutes/%s-namhc-minutes.pdf" % date
    before = E.snapshot([STAY, MJSON, MJSON_INDEX, rel, os.path.relpath(bm.PENDING, E.ROOT)])
    write_minutes(src, [e for e in entries if e["date"] != date])
    data = bm.load_json()
    data["meetings"] = [m for m in data["meetings"] if m["date"] != date]
    bm.save_json(data)
    bm.save_pending([p for p in bm.load_pending() if p != date])
    if not referenced(rel):
        remove_file(rel)
    E.record("minutes", before, {"kind": "minutes", "page": "Stay informed", "old": minute_label(date),
                                 "new": "(removed)", "note": "PDF, list line and search text removed"})
    return {"ok": True, "message": "Removed %s." % minute_label(date)}


# ================================================================ resources
LIST_PAGES = (RES, STAY)  # pages whose lists the desk edits
PAGE_NAMES = {RES: "Resources", STAY: "Stay Informed"}


def read_pages():
    return {pg: E.read(pg) for pg in LIST_PAGES}


def resource_lists(srcs):
    """The editable lists: logo groups on Resources, then file lists by section id on any list page."""
    out = []
    src = srcs[RES]
    part = src.find('id="partners"')
    end = src.find("</section>", part)
    for m in re.finditer(r'<h[23][^>]*>([^<]*)</h[23]>\s*<ul class="logos">(.*?)</ul>', src[part:end], re.S):
        out.append({"id": "logos-%d" % len(out), "kind": "logos", "title": html.unescape(m.group(1)),
                    "page": RES, "s": part + m.start(2), "e": part + m.end(2)})
    for sid in ("resource-materials", "meeting-materials"):
        for pg in LIST_PAGES:
            src = srcs[pg]
            a = src.find('id="%s"' % sid)
            if a < 0:
                continue
            b = src.find("</section>", a)
            r = materials_region(src) if sid == "meeting-materials" else catalog_region(src)
            h = re.search(r'<h2[^>]*>([^<]*)</h2>', src[a:b])
            if r and h and a < r[0] < b:
                out.append({"id": sid, "kind": "meetings" if sid == "meeting-materials" else "catalog",
                            "title": html.unescape(h.group(1)), "page": pg, "s": r[0], "e": r[1]})
                break
            m = re.search(r'<h2[^>]*>([^<]*)</h2>.*?<ul class="files">(.*?)</ul>', src[a:b], re.S)
            if m:
                out.append({"id": sid, "kind": "files", "title": html.unescape(m.group(1)),
                            "page": pg, "s": a + m.start(2), "e": a + m.end(2)})
            break
    for L in out:
        src = srcs[L["page"]]
        if L["kind"] == "meetings":
            L["items"] = materials_items(src)
        elif L["kind"] == "catalog":
            L["items"] = catalog_items(src)
        else:
            L["items"] = [item_of(L["kind"], t) for t in re.findall(r"<li>.*?</li>", src[L["s"]:L["e"]], re.S)]
    return out


def item_of(kind, raw):
    m = (LOGO_LI if kind == "logos" else FILE_LI).fullmatch(raw.strip())
    if not m:
        return {"raw": raw, "fixed": True}
    if kind == "logos":
        return {"url": html.unescape(m.group(1)), "img": m.group(2), "w": int(m.group(3)), "h": int(m.group(4)),
                "name": html.unescape(m.group(5))}
    href = html.unescape(m.group(1))
    return {"href": href, "external": href.startswith(("http://", "https://")), "title": html.unescape(m.group(3)),
            "kindlabel": m.group(4)}


def render_item(kind, it):
    if it.get("fixed"):
        return it["raw"]
    if kind == "logos":
        return ('<li><a href="%s" target="_blank" rel="noopener"><img src="%s" width="%d" height="%d" alt="" loading="lazy">%s</a></li>'
                % (html.escape(it["url"]), html.escape(it["img"]), it["w"], it["h"], html.escape(it["name"], quote=False)))
    # Files and web links both open in a new tab (Daniel, 2026-12-15).
    return ('<li><a href="%s"%s>%s</a> <span class="kind">%s</span></li>'
            % (html.escape(it["href"]), NEW_TAB,
               html.escape(it["title"], quote=False), html.escape(it["kindlabel"], quote=False)))


def write_lists(srcs, lists, changed_ids):
    """Write the changed lists back; returns every list page's HTML after the change."""
    srcs = dict(srcs)
    for pg in LIST_PAGES:
        edits = []
        for L in lists:
            if L["id"] in changed_ids and L["page"] == pg:
                if L["kind"] == "meetings":
                    body = render_materials(L["items"], {e["date"] for e in minutes_entries(srcs[pg])})
                elif L["kind"] == "catalog":
                    body = render_catalog(L["items"])
                else:
                    body = "".join("\n          " + render_item(L["kind"], it) for it in L["items"]) + "\n        "
                edits.append((L["s"], L["e"], body))
        if edits:
            src = srcs[pg]
            for s, e, body in sorted(edits, reverse=True):
                src = src[:s] + body + src[e:]
            if pg == STAY:
                src = refresh_minutes(src)
            E.write(pg, src)
            srcs[pg] = src
    return srcs


def pages_of(lists, ids):
    return sorted({L["page"] for L in lists if L["id"] in ids})


def find_list(lists, lid):
    for L in lists:
        if L["id"] == lid:
            return L
    bad("That list was not found. Reload this page.")


def check_item(L, idx, expect):
    if not (0 <= idx < len(L["items"])):
        bad("That entry was not found. Reload this page.")
    it = L["items"][idx]
    if it.get("fixed"):
        bad("This entry has a layout the desk does not edit. Use the Sitebuilder on the page, or ask Claude.")
    key = it.get("name") or it.get("title")
    if expect is not None and key != expect:
        bad("The page changed since this list was loaded. Reload this page and try again.")
    return it


def resources_state():
    out = []
    for L in resource_lists(read_pages()):
        out.append({"id": L["id"], "kind": L["kind"], "title": L["title"], "page": PAGE_NAMES[L["page"]],
                    "items": [{k: v for k, v in it.items() if k != "raw"} for it in L["items"]]})
    return out


def image_size(raw, ext):
    try:
        if ext == ".png" and raw[:8] == b"\x89PNG\r\n\x1a\n":
            return struct.unpack(">II", raw[16:24])
        if ext == ".jpg" and raw[:3] == b"\xff\xd8\xff":
            i = 2
            while i < len(raw) - 9:
                if raw[i] != 0xFF:
                    i += 1
                    continue
                marker = raw[i + 1]
                if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                    h, w = struct.unpack(">HH", raw[i + 5:i + 9])
                    return w, h
                i += 2 + struct.unpack(">H", raw[i + 2:i + 4])[0]
        if ext == ".svg":
            t = raw[:4000].decode("utf-8", "replace")
            if "<svg" not in t or re.search(r"<script|on\w+\s*=", t, re.I):
                return None
            vb = re.search(r'viewBox="\s*[-\d.]+[ ,]+[-\d.]+[ ,]+([\d.]+)[ ,]+([\d.]+)', t)
            if vb:
                return float(vb.group(1)), float(vb.group(2))
            w, h = re.search(r'\bwidth="([\d.]+)', t), re.search(r'\bheight="([\d.]+)', t)
            if w and h:
                return float(w.group(1)), float(h.group(1))
    except Exception:
        return None
    return None


def save_logo(raw, filename, name):
    ext = os.path.splitext(filename or "")[1].lower().replace(".jpeg", ".jpg")
    if ext not in LOGO_KINDS:
        bad("Logos can be PNG, JPG or SVG files.")
    if len(raw) > 3 * 1024 * 1024:
        bad("That logo is over 3 MB. Please use a smaller file.")
    size = image_size(raw, ext)
    if not size:
        bad("That logo file could not be read. Try saving it again as PNG.")
    w, h = size
    rel = unique("assets/img/partners", slug(name), ext)
    if ext != ".svg":
        raw, w, h = shrink_logo(raw, ext, w, h)
    scale = min(1.0, LOGO_BOX[0] / w, LOGO_BOX[1] / h)
    save_bytes(rel, raw)
    return rel, max(1, int(round(w * scale))), max(1, int(round(h * scale)))


LOGO_BOX = (360.0, 120.0)  # tiles show logos 56px tall: twice that keeps them sharp on retina screens


def shrink_logo(raw, ext, w, h):
    """Scale a PNG/JPG logo down to LOGO_BOX, if Pillow is installed on this Mac; otherwise keep it as sent."""
    try:
        from PIL import Image
        import io
    except Exception:
        return raw, w, h
    try:
        im = Image.open(io.BytesIO(raw))
        im.load()
        s = min(1.0, LOGO_BOX[0] / im.width, LOGO_BOX[1] / im.height)
        if s >= 1.0:
            return raw, w, h
        im = im.resize((max(1, round(im.width * s)), max(1, round(im.height * s))), Image.LANCZOS)
        out = io.BytesIO()
        if ext == ".png":
            im.save(out, "PNG", optimize=True)
        else:
            im.convert("RGB").save(out, "JPEG", quality=85, optimize=True, progressive=True)
        return out.getvalue(), im.width, im.height
    except Exception:
        return raw, w, h


def api_res_save(d):
    srcs = read_pages()
    lists = resource_lists(srcs)
    L = find_list(lists, d.get("list"))
    idx = int(d.get("index", -1))
    new = idx < 0
    raw = upload(d)
    touched = [L["page"]]
    if d.get("to") and d.get("to") != L["id"]:
        touched = pages_of(lists, {L["id"], d.get("to")}) or touched
    old_file = None
    if L["kind"] == "logos":
        name = text_in(d.get("name"), "organization's name", 120)
        url = (d.get("url") or "").strip()
        if not re.match(r"^https?://[^\s\"<>]+\.[^\s\"<>]+$", url):
            bad("Please give the organization's web address, starting with https://")
        it = {} if new else dict(check_item(L, idx, d.get("expect")))
        if new and not raw:
            bad("Please choose the organization's logo.")
        before = None
        if raw:
            before_rels = touched
            rel, w, h = save_logo(raw, d.get("filename"), name)
            before = E.snapshot(before_rels + [rel])
            before[rel] = None
            if not new:
                old_file = os.path.normpath(os.path.join("resources", it["img"])).replace(os.sep, "/")
                before[old_file] = open(os.path.join(E.ROOT, old_file), "rb").read() if os.path.exists(os.path.join(E.ROOT, old_file)) else None
            it.update({"img": "../" + rel, "w": w, "h": h})
        it.update({"name": name, "url": url})
        label = name
    else:
        title = text_in(d.get("title"), "title", 160)
        it = {} if new else dict(check_item(L, idx, d.get("expect")))
        url = (d.get("url") or "").strip()
        before = None
        if raw:
            ext = os.path.splitext(d.get("filename") or "")[1].lower()
            if ext not in FILE_KINDS:
                bad("Materials can be PDF, Word, PowerPoint or Excel files.")
            if ext == ".pdf" and raw[:5] != b"%PDF-":
                bad("That file does not look like a PDF.")
            keep = None
            if not new and not it.get("external"):
                old_file = os.path.normpath(os.path.join("resources", it["href"])).replace(os.sep, "/")
                if old_file.endswith(ext):
                    keep = old_file
            rel = keep or unique("files/materials", slug(title), ext)
            before = E.snapshot(touched + [rel] + ([old_file] if old_file and old_file != rel else []))
            save_bytes(rel, raw)
            if old_file == rel:
                old_file = None
            it.update({"href": "../" + rel, "external": False, "kindlabel": FILE_KINDS[ext]})
        elif url:
            if not re.match(r"^https?://[^\s\"<>]+\.[^\s\"<>]+$", url):
                bad("A web link must start with https://")
            if not new and not it.get("external"):
                old_file = os.path.normpath(os.path.join("resources", it["href"])).replace(os.sep, "/")
            it.update({"href": url, "external": True, "kindlabel": "Link"})
        elif new:
            bad("Please choose a file, or give a web link.")
        it["title"] = title
        if L["kind"] == "meetings":
            date = (d.get("date") or "").strip()
            try:
                datetime.date.fromisoformat(date)
            except ValueError:
                bad("Please choose the date of the meeting where this was presented.")
            it["date"] = date
        if L["kind"] == "catalog":
            it["cat"] = text_in(d.get("cat"), "group (for example Housing, food and basic needs)", 60)
            it["meta"] = E.norm(d.get("meta") or "")[:80]
            it["desc"] = E.norm(d.get("desc") or "")[:240]
        label = title
    if before is None:
        before = E.snapshot(touched + ([old_file] if old_file else []))
    if L["kind"] == "catalog" and (new or L["items"][idx].get("cat") != it["cat"]):
        # Put it first in its group (a new group goes last), so the groups keep their order.
        if not new:
            del L["items"][idx]
        same = [i for i, x in enumerate(L["items"]) if x.get("cat") == it["cat"]]
        L["items"].insert(same[0] if same else len(L["items"]), it)
    elif new:
        pos = "top" if L["kind"] != "logos" else d.get("pos", "end")
        L["items"].insert(0 if pos == "top" else len(L["items"]), it)
    else:
        L["items"][idx] = it
    ids = {L["id"]}
    to = d.get("to")
    if to and to != L["id"]:
        T = find_list(lists, to)
        if T["kind"] != L["kind"]:
            bad("An entry can only move to a list of the same kind.")
        L["items"].remove(it)
        T["items"].append(it)
        ids.add(T["id"])
    slide_note = ""
    if L["kind"] == "meetings" and raw and not slide_size(it["date"]) and it["href"].lower().endswith((".pdf", ".pptx")):
        rel_deck = it["href"][3:]
        before.setdefault(slide_rel(it["date"]), None)
        try:
            make_slide(it["date"], rel_deck)
            slide_note = " Slide 1 now sits beside the meeting's card when it is the latest; pick another slide on the Minutes tab."
        except E.Problem:
            pass
    html_after = write_lists(srcs, lists, ids)
    if old_file and not referenced(old_file, html_after):
        remove_file(old_file)
    E.record("resource", before, {"kind": "resource", "page": PAGE_NAMES[L["page"]], "old": "" if new else (d.get("expect") or ""),
                                  "new": label, "note": ("added to " if new else "updated in ") + L["title"]})
    return {"ok": True, "message": ("Added " if new else "Saved ") + label + "." + slide_note}


def api_res_remove(d):
    srcs = read_pages()
    lists = resource_lists(srcs)
    L = find_list(lists, d.get("list"))
    idx = int(d.get("index", -1))
    it = check_item(L, idx, d.get("expect"))
    path = it.get("img") or ("" if it.get("external") else it.get("href"))
    rel = os.path.normpath(os.path.join("resources", path)).replace(os.sep, "/") if path else None
    before = E.snapshot([L["page"]] + ([rel] if rel else []))
    del L["items"][idx]
    html_after = write_lists(srcs, lists, {L["id"]})
    kept = ""
    if rel:
        if referenced(rel, html_after):
            kept = " (its file stays: another list still links to it)"
        else:
            remove_file(rel)
    label = it.get("name") or it.get("title")
    E.record("resource", before, {"kind": "resource", "page": PAGE_NAMES[L["page"]], "old": label, "new": "(removed)",
                                  "note": "from " + L["title"]})
    return {"ok": True, "message": "Removed %s%s." % (label, kept)}


def api_res_move(d):
    srcs = read_pages()
    lists = resource_lists(srcs)
    L = find_list(lists, d.get("list"))
    idx = int(d.get("index", -1))
    it = check_item(L, idx, d.get("expect"))
    j = idx + (-1 if d.get("dir") == "up" else 1)
    if not (0 <= j < len(L["items"])):
        return {"ok": True, "message": "Already at the %s." % ("top" if j < 0 else "bottom")}
    before = E.snapshot([L["page"]])
    L["items"][idx], L["items"][j] = L["items"][j], L["items"][idx]
    write_lists(srcs, lists, {L["id"]})
    label = it.get("name") or it.get("title")
    E.record("resource", before, {"kind": "resource", "page": PAGE_NAMES[L["page"]], "old": label,
                                  "new": "moved " + ("up" if j < idx else "down"), "note": L["title"]})
    return {"ok": True, "message": "Moved %s %s." % (label, "up" if j < idx else "down")}


def api_res_reorder(d):
    """Put a whole list in a new order (drag and drop in the desk)."""
    srcs = read_pages()
    lists = resource_lists(srcs)
    L = find_list(lists, d.get("list"))
    names = [it.get("name") or it.get("title") or it.get("raw") for it in L["items"]]
    order = d.get("order") or []
    if sorted(order) != sorted(names) or len(set(names)) != len(names):
        bad("The page changed since this list was loaded. Reload this page and try again.")
    if order == names:
        return {"ok": True, "message": "Nothing moved."}
    before = E.snapshot([L["page"]])
    L["items"] = [L["items"][names.index(n)] for n in order]
    write_lists(srcs, lists, {L["id"]})
    moved = d.get("moved") or ""
    E.record("resource", before, {"kind": "resource", "page": PAGE_NAMES[L["page"]], "old": moved or L["title"],
                                  "new": "new position", "note": L["title"]})
    return {"ok": True, "message": ("Moved %s." % moved) if moved else "New order saved."}


def state():
    st = E.git_status()
    return {"minutes": minutes_state(), "slide": slide_state(), "resources": resources_state(),
            "changed": len(st["changed"]), "can_undo": st["can_undo"]}


ACTIONS = {"minutes_add": api_minutes_add, "minutes_remove": api_minutes_remove,
           "res_save": api_res_save, "res_remove": api_res_remove, "res_move": api_res_move,
           "res_reorder": api_res_reorder, "slide_set": api_slide_set, "slide_remove": api_slide_remove}
