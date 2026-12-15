#!/usr/bin/env python3
"""Minutes text for the coalition site's minutes search (stay-informed/search/).

Copied from littleorangefish.org/_editor/tools/build_minutes.py (2026-12-15);
the reading and structuring code is the same, so fixes to one belong in both.
The Sitebuilder's Minutes desk calls parse() when a PDF is added. If this Mac
lacks pdftotext or pdfplumber, the desk lists the meeting as "not yet in the
search" and this script adds it later:

  python3 _editor/tools/build_minutes.py --pending

Original notes:
Build namhc/minutes.json for the coalition minutes explorer.

Reads the coalition's own minutes (PDF or Word) from a folder laid out as
<year>/<YYYY-MM-DD> NAMHC Minutes.(pdf|docx) and writes plain text sections.
Each section may carry "k", one letter per paragraph: p paragraph, h sub-heading,
b bulleted item (c and d: second and third level), n numbered item. Needs pdftotext, python-docx and pdfplumber.
Nothing is summarised or reworded: the output is the minutes' own text.

Left out on purpose: attendee lists, email addresses and phone numbers,
meeting transcripts, and any meeting after --through (the last meeting whose
minutes are published on the coalition website).

  python3 _editor/tools/build_minutes.py "<minutes folder>" --through 2026-09-08
"""
import json, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
PHONE = re.compile(r"(?<!\d)(?:1[-.\s])?(?:\(\d{3}\)[-.\s]*|\d{3}[-.\s])\d{3}[-.\s]\d{4}(?!\d)")
NUM_HEAD = re.compile(r"^\d{1,2}\.\s*\S")
BOLD_FONT = re.compile(r"bold|black|heavy|semibold|demi", re.I)

# How the parts fit together
# --------------------------
# read_pdf / read_docx turn a file into "blocks": {"text", "bold" (share of the text
# that is bold, 0..1), "kind" ("p" paragraph, "b"/"c"/"d" bulleted item by level, "n" numbered item)}.
# structure() then cuts the blocks into sections. Headings are the lines the minutes
# themselves print in bold; nothing is guessed from wording.


def _norm(t):
    return re.sub(r"\W+", "", t).lower()


def clean(t):
    t = EMAIL.sub("[email in the official minutes]", t)
    t = PHONE.sub("[phone number in the official minutes]", t)
    return re.sub(r"\s+", " ", t).strip()


# ---------- PDF ----------

def pdf_line_facts(path):
    """Per printed line: how much of it is bold, where it ends, and how wide the next
    line's first word is (a line that had room for that word ends its paragraph)."""
    import pdfplumber
    out = []
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            words = page.extract_words(extra_attrs=["fontname"], x_tolerance=2, y_tolerance=3)
            rows = []
            for w in sorted(words, key=lambda w: (w["top"], w["x0"])):
                if rows and abs(w["top"] - rows[-1][0]["top"]) < 4:
                    rows[-1].append(w)
                else:
                    rows.append([w])
            for row in rows:
                row.sort(key=lambda w: w["x0"])
                body = [w for w in row if w["text"] not in ("•", "", "o")] or row
                n = sum(len(w["text"]) for w in body)
                nb = sum(len(w["text"]) for w in body if BOLD_FONT.search(w["fontname"]))
                out.append({"norm": _norm(" ".join(w["text"] for w in row)), "bold": nb / max(n, 1),
                            "x0": row[0]["x0"], "x1": row[-1]["x1"], "first": body[0]["x1"] - body[0]["x0"]})
    right = sorted(l["x1"] for l in out)[int(len(out) * 0.97)] if out else 0
    for k, l in enumerate(out):
        nxt = out[k + 1]["first"] if k + 1 < len(out) else 9999
        l["ends"] = right - l["x1"] > nxt + 4
    return out


STOP_END = re.compile(r"\b(the|a|an|of|and|or|to|in|for|on|with|at|by|from|that|is|are|was|were)$", re.I)
PDF_BULLET = re.compile(r"^(?:[•▪●◦]|o)\s+(?=\S)")


def read_pdf(path):
    try:
        facts = pdf_line_facts(path)
    except Exception as e:  # pdfplumber missing or the file is unusual
        print(" * %s: no layout information (%s); headings may be missed" % (os.path.basename(path), e))
        facts = []
    where = {}
    for k, f in enumerate(facts):
        where.setdefault(f["norm"], []).append(k)
    # -raw keeps the printed lines as they are: bullets stay with their items and a
    # hyphen at the end of a line is not swallowed (plain pdftotext turns "551-" / "4431" into "5514431")
    txt = subprocess.run(["pdftotext", "-raw", path, "-"], stdout=subprocess.PIPE).stdout.decode("utf-8", "replace")
    lines, ptr, pending = [], 0, ""
    unmatched, started = 0, False
    for raw in txt.replace("\f", "\n").split("\n"):
        t = raw.strip()
        if not t:
            lines.append(None)
            continue
        n = _norm(t)
        fact = None
        if not started and re.match(r"^(\d+\.\s*)?Welcome\b", t, re.I):
            started = True  # the attendee list above is in columns and is dropped anyway
            ptr = next((k for k in where.get(n, ()) if facts[k]["bold"] >= 0.75), ptr)
        ahead = [k for k in where.get(n, ()) if k >= ptr] if started else []
        piece = False
        if started and ptr < len(facts) and n and facts[ptr]["norm"].startswith(pending + n) and facts[ptr]["norm"] != n:
            # pdftotext breaks a printed line after a raised "th" or "rd": this is one piece of it
            pending += n
            fact, piece = facts[ptr], pending != facts[ptr]["norm"]
            if not piece:
                pending, ptr = "", ptr + 1
        elif ahead and (ahead[0] - ptr <= 60 or len(where[n]) == 1):
            fact, ptr, pending = facts[ahead[0]], ahead[0] + 1, ""
        else:
            pending = ""
        unmatched += started and fact is None
        line = {"text": t, "bold": fact["bold"] if fact else 0.0, "ends": fact["ends"] if fact else None, "start": None}
        if piece:
            line["ends"] = False
        m = PDF_BULLET.match(t)
        if m:
            line["start"], line["text"], line["x0"] = "b", t[m.end():], fact["x0"] if fact else None
        elif NUM_HEAD.match(t) and line["bold"] < 0.75:
            line["start"] = "n"
        lines.append(line)
    # how far a bullet is indented gives its level
    stops = []
    for x in sorted(l["x0"] for l in lines if l and l.get("x0") is not None):
        if not stops or x - stops[-1] > 8:
            stops.append(x)
    for l in lines:
        if l and l.get("x0") is not None:
            l["start"] = "bcd"[min(sum(1 for x in stops if x < l["x0"] - 8), 2)]
    read_pdf.unmatched = unmatched
    # join printed lines into paragraphs
    blocks, cur = [], None
    for line in lines:
        if line is None:
            if cur is not None and cur["_ends"] is None:
                cur = None  # no layout facts for the last line: a blank line ends the paragraph
            continue
        if line["bold"] >= 0.75 and not line["start"]:
            if cur is not None and cur["_head"] and line["text"][0].islower():
                cur["text"] += " " + line["text"]  # a heading that runs onto a second line
            else:
                cur = {"text": line["text"], "bold": line["bold"], "kind": "p", "_head": True, "_ends": True}
                blocks.append(cur)
            continue
        if cur is not None and not cur["_head"] and not re.search(r"\w", line["text"]):
            cur["text"] += line["text"]  # punctuation left on a line of its own
            continue
        if cur is not None and not cur["_head"] and cur["_ends"] and not line["start"] and line["text"][0].islower() \
                and (not re.search(r"[.!?:;]$", cur["text"]) or STOP_END.search(cur["text"])) and not re.match(r"https?:|www\.", line["text"]) \
                and cur["text"] not in ("Next Meeting",):
            cur["_ends"] = False  # a short line inside a narrow block (a photo caption), not the end of a paragraph
        if cur is None or cur["_head"] or line["start"] or cur["_ends"] or re.match(r"^Next Meeting$", line["text"]):
            cur = {"text": line["text"], "bold": line["bold"], "kind": line["start"] or "p", "_head": False, "_ends": None}
            blocks.append(cur)
        elif re.search(r"\w-$", cur["text"]) or (line["text"][0] in ",.;:)" and re.search(r"\d(st|nd|rd|th)$", cur["text"])):
            cur["text"] += line["text"]  # a word or number broken at its hyphen, or punctuation after "20th"
        else:
            cur["text"] += " " + line["text"]
        ends = line["ends"]
        if ends is None:  # fall back to the look of the line
            ends = line["text"].endswith((".", "!", "?", ":")) and len(line["text"]) < 85
        if ends and STOP_END.search(line["text"]) and not line["start"]:
            ends = False  # "... on behalf of the": the sentence carries on
        cur["_ends"] = ends or line["text"] == "Next Meeting"
    return blocks


# ---------- Word ----------

def _roman(n):
    out = ""
    for v, s in ((1000, "m"), (900, "cm"), (500, "d"), (400, "cd"), (100, "c"), (90, "xc"), (50, "l"), (40, "xl"), (10, "x"), (9, "ix"), (5, "v"), (4, "iv"), (1, "i")):
        while n >= v:
            out += s
            n -= v
    return out


W_NS = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}


def _xp(el, path):
    from lxml import etree
    return etree._Element.xpath(el, path, namespaces=W_NS)


class Numbering:
    """Word keeps list numbers and bullets outside the text. This works them out."""

    def __init__(self, doc):
        try:
            self.el = doc.part.numbering_part.element
        except Exception:
            self.el = None
        self.counts, self.seen = {}, set()

    def _numpr(self, p):
        pPr = p._p.pPr
        if pPr is not None and pPr.numPr is not None:
            return pPr.numPr
        st = p.style
        while st is not None:
            spPr = st.element.pPr
            if spPr is not None and spPr.numPr is not None:
                return spPr.numPr
            st = st.base_style
        return None

    def label(self, p):
        """Returns (kind, label): ("b", "") for a bullet, ("n", "3.") for a number, (None, "") for neither."""
        numPr = self._numpr(p)
        if self.el is None or numPr is None or numPr.numId is None or numPr.numId.val == 0:
            return None, ""
        num_id = numPr.numId.val
        lvl = numPr.ilvl.val if numPr.ilvl is not None else 0
        num = _xp(self.el, './w:num[@w:numId="%d"]' % num_id)
        if not num:
            return None, ""
        abs_id = _xp(num[0], "./w:abstractNumId/@w:val")[0]
        levels = _xp(self.el, './w:abstractNum[@w:abstractNumId="%s"]/w:lvl' % abs_id)
        info = {}
        for lv in levels:
            k = int(_xp(lv, "./@w:ilvl")[0])
            info[k] = ((_xp(lv, "./w:numFmt/@w:val") or ["decimal"])[0], (_xp(lv, "./w:lvlText/@w:val") or ["%1."])[0],
                       int((_xp(lv, "./w:start/@w:val") or ["1"])[0]))
        if lvl not in info:
            return "bcd"[min(lvl, 2)], ""
        fmt, text, start = info[lvl]
        if fmt == "bullet":
            return "bcd"[min(lvl, 2)], ""
        counts = self.counts.setdefault(abs_id, {})
        if num_id not in self.seen:
            self.seen.add(num_id)
            for ov in _xp(num[0], "./w:lvlOverride"):
                so = _xp(ov, "./w:startOverride/@w:val")
                if so:
                    counts[int(_xp(ov, "./@w:ilvl")[0])] = int(so[0]) - 1
        counts[lvl] = counts.get(lvl, start - 1) + 1
        for deeper in [k for k in counts if k > lvl]:
            del counts[deeper]

        def fmt_one(k):
            f, n = info.get(k, ("decimal",))[0], counts.get(k, info.get(k, ("", "", 1))[2])
            if f == "lowerLetter":
                return chr(96 + (n - 1) % 26 + 1)
            if f == "upperLetter":
                return chr(64 + (n - 1) % 26 + 1)
            if f == "lowerRoman":
                return _roman(n)
            if f == "upperRoman":
                return _roman(n).upper()
            return str(n)
        return "n", re.sub(r"%(\d)", lambda m: fmt_one(int(m.group(1)) - 1), text)


def _style_bold(st):
    while st is not None:
        if st.font is not None and st.font.bold is not None:
            return st.font.bold
        st = st.base_style
    return False


def _bold_share(p):
    # a paragraph in a heading style is a heading even where its bold was switched off
    if p.style is not None and re.match(r"heading|title|topictitle", p.style.name.replace(" ", ""), re.I):
        return 1.0
    total = bold = 0
    for r in p.runs:
        n = len(r.text.replace(" ", "").replace("\t", "").replace("\n", ""))
        if not n:
            continue
        b = r.bold
        if b is None and r.style is not None and r.style.font is not None:
            b = r.style.font.bold
        if b is None:
            b = _style_bold(p.style)
        total += n
        bold += n if b else 0
    return bold / total if total else 0.0


def read_docx(path):
    import docx
    from docx.table import Table
    from docx.text.paragraph import Paragraph
    d = docx.Document(path)
    numbering = Numbering(d)
    blocks = []
    for child in d.element.body.iterchildren():
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "tbl":
            for row in Table(child, d).rows:
                cells, last = [], None
                for c in row.cells:
                    if c._tc is last:
                        continue  # a merged cell is reported once per column it spans
                    last = c._tc
                    if c.text.strip():
                        cells.append(re.sub(r"\s+", " ", c.text.strip()))
                if cells:
                    blocks.append({"text": " | ".join(cells), "bold": 0.0, "kind": "p", "table": True})
        elif tag == "p":
            p = Paragraph(child, d)
            if not p.text.strip():
                continue
            kind, label = numbering.label(p)
            text = p.text.strip()
            typed = PDF_BULLET.match(text) if not re.match(r"^o\s", text) else None
            if typed:
                kind, text = "b", text[typed.end():]  # a bullet typed as a character
            if label:
                text = label + " " + text
            blocks.append({"text": text, "bold": _bold_share(p), "kind": kind or "p"})
    return blocks


# ---------- sections ----------

def is_bold(b):
    return b["bold"] >= 0.75 and not b.get("table")


def structure(blocks):
    """Drop the title block and attendee list, then cut the rest into sections."""
    start = next((i for i, b in enumerate(blocks) if is_bold(b) and re.match(r"^(\d+\.\s*)?Welcome\b", b["text"], re.I)), None)
    if start is None:
        return None, "the Welcome heading was not found, so the attendee list could not be separated"
    blocks = blocks[start:]
    # From 2025 the agenda is numbered: those headings are the sections, and other bold
    # lines are sub-headings inside them. Before that every bold line is a topic.
    numbered = sum(1 for b in blocks if is_bold(b) and NUM_HEAD.match(b["text"])) >= 3
    sections, cur = [], None

    def add(text, kind):
        for part in text.split("\n"):
            if part.strip():
                cur["text"].append(clean(part))
                cur["k"] += kind

    for b in blocks:
        t = b["text"]
        first = t.split("\n")[0].strip()
        if is_bold(b) and b["kind"] not in ("b", "c", "d"):
            next_meeting = re.match(r"^Next Meeting\b", first, re.I)
            top = (NUM_HEAD.match(t) or next_meeting) if numbered else len(t) <= 160
            if top and len(t) <= 320:
                if next_meeting and "\n" in t:
                    cur = {"heading": clean(first), "text": [], "k": ""}
                    sections.append(cur)
                    add(t.split("\n", 1)[1], "p")
                else:
                    cur = {"heading": clean(t), "text": [], "k": ""}
                    sections.append(cur)
                continue
            if len(t) <= 160 and not t.rstrip().endswith("."):
                add(t, "h")
                continue
        add(t, b["kind"])
    return sections, None


def parse(path):
    blocks = read_pdf(path) if path.lower().endswith(".pdf") else read_docx(path)
    return structure(blocks)


HERE_ROOT = os.path.dirname(os.path.dirname(HERE))
MJSON = os.path.join(HERE_ROOT, "stay-informed", "search", "minutes.json")
# A small headings-only copy the minutes search shows first, while the full text loads.
MJSON_INDEX = os.path.join(HERE_ROOT, "stay-informed", "search", "minutes-index.json")
PENDING = os.path.join(os.path.dirname(HERE), "minutes-pending.json")


def pdf_href(date):
    return "../../files/minutes/%s-namhc-minutes.pdf" % date


def meeting_entry(date, path):
    """The search entry for one meeting, or (None, reason)."""
    sections, problem = parse(path)
    if sections is None:
        return None, problem or "no text found"
    for sec in sections:
        if set(sec.get("k", "")) <= {"p"}:
            sec.pop("k", None)
    return {"date": date, "pdf": pdf_href(date), "sections": sections}, problem


def load_json():
    with open(MJSON, encoding="utf-8") as fh:
        return json.load(fh)


def save_json(data):
    data["meetings"].sort(key=lambda m: m["date"])
    data["through"] = data["meetings"][-1]["date"] if data["meetings"] else None
    with open(MJSON, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, separators=(",", ":"))
    index = {"through": data["through"], "meetings": [
        {"date": m["date"], "pdf": m.get("pdf"), "sections": [{"heading": s.get("heading", ""), "text": []} for s in m.get("sections", [])]}
        for m in data["meetings"]]}
    with open(MJSON_INDEX, "w", encoding="utf-8") as fh:
        json.dump(index, fh, ensure_ascii=False, separators=(",", ":"))


def load_pending():
    try:
        with open(PENDING, encoding="utf-8") as fh:
            return sorted(set(json.load(fh)))
    except Exception:
        return []


def save_pending(dates):
    dates = sorted(set(dates))
    if dates:
        with open(PENDING, "w", encoding="utf-8") as fh:
            json.dump(dates, fh)
    elif os.path.exists(PENDING):
        os.remove(PENDING)


def main():
    if "--pending" not in sys.argv:
        print(__doc__)
        return
    data, left = load_json(), []
    for date in load_pending():
        path = os.path.join(HERE_ROOT, "files", "minutes", "%s-namhc-minutes.pdf" % date)
        if not os.path.exists(path):
            print("%s: the PDF is gone; dropped from the list" % date)
            continue
        try:
            entry, problem = meeting_entry(date, path)
        except Exception as ex:
            entry, problem = None, str(ex)
        if not entry:
            print("%s: still not readable (%s)" % (date, problem))
            left.append(date)
            continue
        data["meetings"] = [m for m in data["meetings"] if m["date"] != date] + [entry]
        print("%s: added to the search (%d sections)%s" % (date, len(entry["sections"]), "; check: " + problem if problem else ""))
    save_json(data)
    save_pending(left)


if __name__ == "__main__":
    main()
