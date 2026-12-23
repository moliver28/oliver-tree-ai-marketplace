#!/usr/bin/env python3
"""Fetch the runtime-only W3 labeled fixture pool (issue #298).

The W3 FP bench (fp_bench_w3.py) reads this pool only at run time through
--fixture-pool. Corpus text is NEVER committed to the repository: this script
writes the documents and the manifest into the user-side fixtures area
(default ~/.hermes/state/humanizer-bench/fixtures, override with
HUMANIZER_BENCH_FIXTURES), and the repository carries only this script, the
manifest FORMAT documentation, and the bench results.

Human side (non-AI-register prose, windowed to a fixed length so every doc is
evaluable):
  - Project Gutenberg public-domain prose (gutenberg.org), 14 books across
    expository/analytical, memoir and one novel;
  - US government public-domain pages (NPS, NWS, EPA);
  - UK government pages under the Open Government Licence v3.0 (gov.uk);
  - Wikipedia articles (CC BY-SA 4.0; title + URL attribution recorded).

Every document record carries source URL, license, fetch date, sha256 of the
written file (and of the raw fetched bytes), word count, and the extraction
note. Windows are paragraph-aligned and deterministic: the same URL and the
same window rule give the same excerpt.

Run: python3.11 references/humanizer/fetch_fixture_pool.py
     [--fixtures-dir DIR] [--only ID[,ID...]] [--syn-ai-only]
"""
import argparse
import datetime
import hashlib
import html.parser
import json
import os
import pathlib
import re
import sys
import time
import urllib.parse
import urllib.request

DEFAULT_DIR = pathlib.Path.home() / ".hermes" / "state" / "humanizer-bench" / "fixtures"
UA = ("humanizer-bench-fixture-fetch/1.0 (local research bench; "
      "https://github.com/moliver28/ai-marketplace)")
GUTENBERG = "https://www.gutenberg.org/cache/epub/%d/pg%d.txt"
WIKI_API = ("https://en.wikipedia.org/w/api.php?action=query&prop=extracts"
            "&explaintext=1&format=json&redirects=1&titles=%s")

# (id, kind, ref, title, license)
SOURCES = [
    ("gutenberg-twain-innocents-abroad", "gutenberg", 3176,
     "Mark Twain, The Innocents Abroad", "public domain (Project Gutenberg eBook)"),
    ("gutenberg-austen-persuasion", "gutenberg", 105,
     "Jane Austen, Persuasion", "public domain (Project Gutenberg eBook)"),
    ("gutenberg-james-pragmatism", "gutenberg", 5116,
     "William James, Pragmatism", "public domain (Project Gutenberg eBook)"),
    ("gutenberg-dewey-democracy-education", "gutenberg", 852,
     "John Dewey, Democracy and Education", "public domain (Project Gutenberg eBook)"),
    ("gutenberg-veblen-leisure-class", "gutenberg", 833,
     "Thorstein Veblen, The Theory of the Leisure Class",
     "public domain (Project Gutenberg eBook)"),
    ("gutenberg-washington-up-from-slavery", "gutenberg", 2376,
     "Booker T. Washington, Up from Slavery", "public domain (Project Gutenberg eBook)"),
    ("gutenberg-dubois-souls", "gutenberg", 408,
     "W. E. B. Du Bois, The Souls of Black Folk", "public domain (Project Gutenberg eBook)"),
    ("gutenberg-adams-education", "gutenberg", 229,
     "Henry Adams, The Education of Henry Adams", "public domain (Project Gutenberg eBook)"),
    ("gutenberg-thoreau-walden", "gutenberg", 205,
     "Henry David Thoreau, Walden", "public domain (Project Gutenberg eBook)"),
    ("gutenberg-darwin-beagle", "gutenberg", 944,
     "Charles Darwin, The Voyage of the Beagle", "public domain (Project Gutenberg eBook)"),
    ("gutenberg-chesterton-whats-wrong", "gutenberg", 1717,
     "G. K. Chesterton, What's Wrong with the World",
     "public domain (Project Gutenberg eBook)"),
    ("gutenberg-james-varieties", "gutenberg", 621,
     "William James, The Varieties of Religious Experience",
     "public domain (Project Gutenberg eBook)"),
    ("gutenberg-addams-hull-house", "gutenberg", 1545,
     "Jane Addams, Twenty Years at Hull House", "public domain (Project Gutenberg eBook)"),
    ("gutenberg-douglass-narrative", "gutenberg", 23,
     "Frederick Douglass, Narrative of the Life of Frederick Douglass",
     "public domain (Project Gutenberg eBook)"),
    ("gov-nps-yellowstone-geology", "html",
     "https://www.nps.gov/yell/learn/nature/geology.htm",
     "US National Park Service, Yellowstone geology", "public domain (US Government work)"),
    ("gov-nps-olympic-geology", "html",
     "https://www.nps.gov/olym/learn/nature/geology.htm",
     "US National Park Service, Olympic geology", "public domain (US Government work)"),
    ("gov-nps-glacier-glaciers", "html",
     "https://www.nps.gov/grte/learn/nature/glaciers.htm",
     "US National Park Service, Glacier glaciers", "public domain (US Government work)"),
    ("gov-nps-yosemite-geology", "html",
     "https://www.nps.gov/yose/learn/nature/geology.htm",
     "US National Park Service, Yosemite geology", "public domain (US Government work)"),
    ("gov-nws-hurricane-safety", "html", "https://www.weather.gov/safety/hurricane",
     "US National Weather Service, hurricane safety", "public domain (US Government work)"),
    ("gov-nws-tornado-safety", "html", "https://www.weather.gov/safety/tornado",
     "US National Weather Service, tornado safety", "public domain (US Government work)"),
    ("gov-nws-flood-safety", "html", "https://www.weather.gov/safety/flood",
     "US National Weather Service, flood safety", "public domain (US Government work)"),
    ("gov-nps-yellowstone-wildlife", "html",
     "https://www.nps.gov/yell/learn/nature/wildlife.htm",
     "US National Park Service, Yellowstone wildlife", "public domain (US Government work)"),
    ("gov-nws-heat-safety", "html", "https://www.weather.gov/safety/heat",
     "US National Weather Service, heat safety", "public domain (US Government work)"),
    ("gov-nws-lightning-safety", "html", "https://www.weather.gov/safety/lightning",
     "US National Weather Service, lightning safety", "public domain (US Government work)"),
    ("gov-epa-climate-change", "html", "https://www.epa.gov/climate-change",
     "US Environmental Protection Agency, Climate Change", "public domain (US Government work)"),
    ("gov-uk-ccra-2022", "html",
     "https://www.gov.uk/government/publications/uk-climate-change-risk-assessment-2022",
     "UK Climate Change Risk Assessment 2022",
     "Open Government Licence v3.0 (Crown copyright)"),
    ("wiki-photography", "wiki", "Photography", "Wikipedia, Photography",
     "CC BY-SA 4.0 (Wikipedia)"),
    ("wiki-history-bicycle", "wiki", "History of the bicycle",
     "Wikipedia, History of the bicycle", "CC BY-SA 4.0 (Wikipedia)"),
    ("wiki-radiocarbon-dating", "wiki", "Radiocarbon dating",
     "Wikipedia, Radiocarbon dating", "CC BY-SA 4.0 (Wikipedia)"),
    ("wiki-semiconductor", "wiki", "Semiconductor", "Wikipedia, Semiconductor",
     "CC BY-SA 4.0 (Wikipedia)"),
    ("wiki-atmospheric-pressure", "wiki", "Atmospheric pressure",
     "Wikipedia, Atmospheric pressure", "CC BY-SA 4.0 (Wikipedia)"),
    ("wiki-coffee", "wiki", "Coffee", "Wikipedia, Coffee", "CC BY-SA 4.0 (Wikipedia)"),
    ("wiki-jazz", "wiki", "Jazz", "Wikipedia, Jazz", "CC BY-SA 4.0 (Wikipedia)"),
    ("wiki-honey-bee", "wiki", "Honey bee", "Wikipedia, Honey bee",
     "CC BY-SA 4.0 (Wikipedia)"),
    ("wiki-roman-aqueduct", "wiki", "Roman aqueduct", "Wikipedia, Roman aqueduct",
     "CC BY-SA 4.0 (Wikipedia)"),
    ("wiki-printing-press", "wiki", "Printing press", "Wikipedia, Printing press",
     "CC BY-SA 4.0 (Wikipedia)"),
    ("wiki-tea", "wiki", "Tea", "Wikipedia, Tea", "CC BY-SA 4.0 (Wikipedia)"),
    ("wiki-lighthouse", "wiki", "Lighthouse", "Wikipedia, Lighthouse",
     "CC BY-SA 4.0 (Wikipedia)"),
]

TARGET_WORDS = 900        # window length: every doc is evaluable by a wide margin
GUTENBERG_START = 1200   # skip front matter/title pages before windowing
HTML_START = 0
WIKI_START = 0


def _ssl_context():
    """Honor SSL_CERT_FILE, else use certifi when installed (macOS/python.org
    builds ship no system roots the interpreter trusts)."""
    import ssl
    if os.environ.get("SSL_CERT_FILE"):
        return ssl.create_default_context()
    try:
        import certifi
    except ImportError:
        return ssl.create_default_context()
    return ssl.create_default_context(cafile=certifi.where())


def fetch(url, tries=3):
    last = None
    ctx = _ssl_context()
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=60, context=ctx) as r:
                raw = r.read()
                ctype = r.headers.get("Content-Type", "")
                final = r.geturl()
            if raw.startswith(b"%PDF") or "application/pdf" in ctype:
                raise SystemExit("not text (PDF): %s" % final)
            return raw, final
        except Exception as exc:  # noqa: BLE001 - retry then report
            last = exc
            time.sleep(2 * (i + 1))
    raise SystemExit("fetch failed: %s: %s" % (url, last))


class _MainText(html.parser.HTMLParser):
    """Minimal HTML-to-paragraphs: skip chrome, prefer main/article content."""
    SKIP = {"script", "style", "noscript", "svg", "nav", "header", "footer",
            "aside", "form", "button", "iframe", "template"}
    BLOCK = {"p", "div", "section", "article", "main", "h1", "h2", "h3", "h4",
             "h5", "h6", "li", "br", "tr", "td", "th", "blockquote", "dd", "dt",
             "pre"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.skip = 0
        self.main_depth = 0
        self.all_parts = []
        self.main_parts = []
        self.buf = []

    def _flush(self):
        text = re.sub(r"\s+", " ", " ".join(self.buf)).strip()
        if text:
            self.all_parts.append(text)
            if self.main_depth:
                self.main_parts.append(text)
        self.buf = []

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skip += 1
        if tag in ("main", "article"):
            self.main_depth += 1
        if tag in self.BLOCK:
            self._flush()

    def handle_endtag(self, tag):
        if tag in self.SKIP and self.skip:
            self.skip -= 1
        if tag in ("main", "article") and self.main_depth:
            self.main_depth -= 1
        if tag in self.BLOCK:
            self._flush()

    def handle_data(self, data):
        if not self.skip:
            self.buf.append(data)

    def paragraphs(self):
        self._flush()
        return self.main_parts if self.main_parts else self.all_parts


def gutenberg_paragraphs(raw):
    text = raw.decode("utf-8-sig", errors="replace")
    start = re.search(r"\*\*\* ?START OF (?:THE|THIS) PROJECT GUTENBERG EBOOK", text)
    end = re.search(r"\*\*\* ?END OF (?:THE|THIS) PROJECT GUTENBERG EBOOK", text)
    lo = start.end() if start else 0
    hi = end.start() if end and end.start() > lo else len(text)
    return [re.sub(r"\s+", " ", p).strip()
            for p in re.split(r"\n\s*\n", text[lo:hi]) if p.strip()]


def html_paragraphs(raw):
    parser = _MainText()
    parser.feed(raw.decode("utf-8", errors="replace"))
    return parser.paragraphs()


def wiki_paragraphs(title):
    url = WIKI_API % urllib.parse.quote(title)
    time.sleep(3)  # Wikimedia robot policy: pace the API calls
    raw, final = fetch(url)
    obj = json.loads(raw.decode("utf-8"))
    page = next(iter(obj["query"]["pages"].values()))
    if "extract" not in page:
        raise SystemExit("no Wikipedia extract for %r (%s)" % (title, final))
    paras = []
    for p in page["extract"].split("\n"):
        p = re.sub(r"\s+", " ", p).strip()
        if p and not p.startswith("=="):
            paras.append(p)
    return paras, final


def split_long(paragraphs, max_words=300):
    """Split oversized paragraphs on sentence boundaries so a page with no
    block markup still yields a bounded window."""
    out = []
    for p in paragraphs:
        if len(p.split()) <= max_words:
            out.append(p)
            continue
        chunk = []
        for sent in re.split(r"(?<=[.!?])\s+", p):
            chunk.append(sent)
            if len(" ".join(chunk).split()) >= max_words:
                out.append(" ".join(chunk))
                chunk = []
        if chunk:
            out.append(" ".join(chunk))
    return out


def window(paragraphs, start_words, target_words):
    """Paragraph-aligned deterministic window; returns (paras, start, end)."""
    paragraphs = split_long(paragraphs)
    counts = [len(p.split()) for p in paragraphs]
    total = sum(counts)
    start = 0
    acc = 0
    while start < len(paragraphs) and acc + counts[start] <= start_words:
        acc += counts[start]
        start += 1
    out, got, i = [], 0, start
    while i < len(paragraphs) and got < target_words:
        out.append(paragraphs[i])
        got += counts[i]
        i += 1
    return out, acc, min(total, acc + got)


def doc_rel_path(doc_id, side):
    sub = "human" if side == "human" else "syn-ai"
    return pathlib.Path(sub) / (doc_id.split("/", 1)[-1] + ".txt")


def check_only_ids(only):
    """Reject unknown --only source ids loudly; known ids pass unchanged."""
    known = {s[0] for s in SOURCES}
    unknown = sorted(only - known)
    if unknown:
        raise SystemExit("unknown --only source id(s): %s (not among the %d known "
                         "source ids in SOURCES)" % (", ".join(unknown), len(known)))


def write_doc(fixtures, doc_id, side, source, license_, title, paras, note,
              raw_sha, fetched):
    rel = doc_rel_path(doc_id, side)
    path = fixtures / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    body = "\n\n".join(paras).strip() + "\n"
    data = body.encode("utf-8")
    path.write_bytes(data)
    return {
        "id": doc_id,
        "side": side,
        "path": rel.as_posix(),
        "title": title,
        "source": source,
        "license": license_,
        "fetched": fetched,
        "sha256": hashlib.sha256(data).hexdigest(),
        "source_sha256": raw_sha,
        "words": len(body.split()),
        "extraction": note,
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--fixtures-dir", default=os.environ.get(
        "HUMANIZER_BENCH_FIXTURES", str(DEFAULT_DIR)))
    ap.add_argument("--only", default="", help="comma-separated source ids")
    ap.add_argument("--syn-ai-only", action="store_true",
                    help="register syn-ai/ docs only; fetch no human sources")
    args = ap.parse_args()
    only = {s for s in args.only.split(",") if s}
    check_only_ids(only)
    fixtures = pathlib.Path(args.fixtures_dir).expanduser()
    fixtures.mkdir(parents=True, exist_ok=True)
    fetched = datetime.date.today().isoformat()
    manifest_path = fixtures / "manifest.json"
    old_docs = []
    if manifest_path.exists():
        old_docs = json.loads(manifest_path.read_text(encoding="utf-8")).get("docs", [])
    old_by_id = {d["id"]: d for d in old_docs}

    entries = []
    for doc_id, kind, ref, title, license_ in SOURCES:
        if args.syn_ai_only or (only and doc_id not in only):
            if doc_id in old_by_id:
                entries.append(old_by_id[doc_id])
            continue
        target = fixtures / doc_rel_path(doc_id, "human")
        prev = old_by_id.get(doc_id)
        if target.exists():
            if not target.is_file():
                raise SystemExit("refusing to overwrite existing non-file path %s" % target)
            digest = hashlib.sha256(target.read_bytes()).hexdigest()
            if prev is not None and prev.get("sha256") == digest:
                entries.append(prev)
                print("skip (sha match) %-36s %4d words  %s" % (
                    doc_id, prev.get("words", 0), digest[:12]))
                continue
            raise SystemExit(
                "refusing to overwrite existing file %s: its sha256 %s does not match "
                "the manifest record for %s (%s). Delete that file to force a refetch."
                % (target, digest, doc_id,
                   (prev or {}).get("sha256", "no manifest record")))
        if kind == "gutenberg":
            url = GUTENBERG % (ref, ref)
            raw, final = fetch(url)
            paras = gutenberg_paragraphs(raw)
            win, a, b = window(paras, GUTENBERG_START, TARGET_WORDS)
            note = ("paragraph window words %d..%d of the Gutenberg body "
                    "(project header/footer stripped)" % (a, b))
        elif kind == "wiki":
            paras, final = wiki_paragraphs(ref)
            win, a, b = window(paras, WIKI_START, TARGET_WORDS)
            note = ("plain-text extract, paragraph window words %d..%d "
                    "(headings dropped)" % (a, b))
        else:
            raw, final = fetch(ref)
            paras = html_paragraphs(raw)
            win, a, b = window(paras, HTML_START, TARGET_WORDS)
            note = ("main-content HTML text, paragraph window words %d..%d"
                    % (a, b))
        if sum(len(p.split()) for p in win) < 120:
            raise SystemExit("%s: window is under 120 words" % doc_id)
        entries.append(write_doc(fixtures, doc_id, "human", final, license_,
                                 title, win, note,
                                 hashlib.sha256(raw).hexdigest(), fetched))
        print("fetched %-42s %4d words  %s" % (
            doc_id, entries[-1]["words"], entries[-1]["sha256"][:12]))

    # Synthetic-AI docs are authored in the fixtures area by the build agent;
    # register any present file so one manifest describes both sides.
    syn_dir = fixtures / "syn-ai"
    syn = []
    if syn_dir.is_dir():
        for p in sorted(syn_dir.glob("*.txt")):
            data = p.read_bytes()
            digest = hashlib.sha256(data).hexdigest()
            doc_id = "syn-ai/" + p.stem
            prev = old_by_id.get(doc_id, {})
            same = bool(prev) and prev.get("sha256") == digest
            if same:
                # Byte-identical rerun: keep the prior build date in both the
                # source line and fetched so they cannot disagree across days.
                build_date = prev.get("fetched", fetched)
                source = prev.get("source") or (
                    "synthetic, generated by agent build %s" % build_date)
            else:
                build_date = fetched
                source = "synthetic, generated by agent build %s" % fetched
            syn.append({
                "id": doc_id,
                "side": "ai",
                "path": p.relative_to(fixtures).as_posix(),
                "title": prev.get("title", "synthetic AI-register variant " + p.stem),
                "source": source,
                "license": "synthetic, repository-authored (no third-party text)",
                "fetched": build_date,
                "sha256": digest,
                "source_sha256": None,
                "words": len(data.decode("utf-8").split()),
                "extraction": "authored AI-register prose (uniform rhythm, "
                              "formulaic transitions, hedged attribution, "
                              "listy scaffolding, marketing polish)",
            })

    docs = entries + syn
    manifest = {
        "schema_version": 1,
        "generator": "references/humanizer/fetch_fixture_pool.py",
        "created": fetched,
        "note": ("runtime-only fixture pool for the W3 FP bench (issue #298); "
                 "corpus text is never committed to the repository"),
        "window_target_words": TARGET_WORDS,
        "docs": docs,
    }
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print("\nmanifest: %s" % manifest_path)
    print("docs: %d (human %d, synthetic-AI %d)" % (
        len(docs), sum(1 for d in docs if d["side"] == "human"),
        sum(1 for d in docs if d["side"] == "ai")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
