#!/usr/bin/env python3
"""Sestaví web „Ve jménu lilie“ z tabulky v Markdownu (data/casova-osa.md) a karet osob a míst.

Použití:
    python3 build.py                 # staging do dist/ (noindex + robots.txt Disallow)
    PRODUCTION=1 python3 build.py    # produkce bez noindex

Všechny záznamy jsou ve statickém HTML; JavaScript jen filtruje, rozbaluje a kopíruje.
"""
import argparse
import datetime
import html
import json
import os
import re
import shutil
from pathlib import Path
from urllib.parse import quote, urlparse

ROOT = Path(__file__).resolve().parent
SITE_URL = os.environ.get("SITE_URL", "https://sonyx9.github.io/skaut-osa/").rstrip("/") + "/"
EMAIL = "lukas.koula@skaut.cz"
# Režim podsložky na memoriaeloci.cz: CLEAN_URLS=1 → stránky jako osa/index.html, odkazy od kořene webu (BASE_PATH)
BASE_PATH = urlparse(SITE_URL).path or "/"
CLEAN = os.environ.get("CLEAN_URLS") == "1"
# HTML vložené do <head> (měření a cookie lišta ML) – soubor dodává repo memoriae-loci
HEAD_SNIPPET = Path(os.environ["HEAD_SNIPPET"]).read_text(encoding="utf-8") if os.environ.get("HEAD_SNIPPET") else ""
# HTML vložené na konec <body> (cookie lišta ML) – soubor dodává repo memoriae-loci
BODY_SNIPPET = Path(os.environ["BODY_SNIPPET"]).read_text(encoding="utf-8") if os.environ.get("BODY_SNIPPET") else ""
# V podsložce memoriaeloci.cz stačí odkazy od kořene (funguje i v lokálním náhledu)
ML_URL = "/" if CLEAN else "https://memoriaeloci.cz/"
# Přepínač projektů v liště ML – držet ve shodě se src/lib/projects.ts v repu memoriae-loci
ML_PROJECTS = [
    ("Kameny zmizelých", ML_URL + "projekty/kameny-zmizelych/"),
    ("Ve jménu lilie", None),
    ("Liberecké příběhy", ML_URL + "projekty/liberecke-pribehy/"),
    ("Zapomenutá místa", ML_URL + "projekty/zapomenuta-mista-liberec/"),
]
FORM_ACTION = "https://script.google.com/macros/s/[APPS_SCRIPT_ID]/exec"

LINES = {
    "cz-svaz": "Svaz junáků-skautů",
    "cz-soc": "Skauti-socialisté a Junáci volnosti",
    "de": "Pfadfinder (němečtí skauti)",
    "zid": "Židovští skauti",
    "kontext": "Kontext",
}
SHORT = {"cz-svaz": "Junák", "de": "Pfadfinder", "cz-soc": "Dělničtí", "zid": "Židovští", "kontext": "Kontext"}
LANE_NAMES = {"cz-svaz": "Junák (Svaz)", "de": "Pfadfinder", "cz-soc": "Dělničtí skauti", "zid": "Židovští skauti"}
VERIFY = {
    "✅": ("overeno", "ověřeno", "přečteno v originále pramene"),
    "📘": ("dp", "odborná práce", "převzato z diplomové či odborné práce"),
    "🤖": ("neovereno", "k ověření", "strojově vytěženo, čeká na kontrolu v prameni"),
    "❓": ("otevrene", "otevřené", "otevřená otázka, prameny si odporují nebo chybí"),
    "🗣️": ("pametnik", "vzpomínka", "ústní zdroj – vzpomínka pamětníka"),
    "🗣": ("pametnik", "vzpomínka", "ústní zdroj – vzpomínka pamětníka"),
}
DP = {"ne": "nové proti DP 2021", "rozpor": "rozpor s DP 2021"}
PREC = {"událost": "událost", "tisk": "dobový tisk", "rok": "rok"}
MONTHS_NOM = ["", "leden", "únor", "březen", "duben", "květen", "červen", "červenec",
              "srpen", "září", "říjen", "listopad", "prosinec"]
EMOJI = re.compile(r"[\U0001F300-\U0001FAFF☀-➿]️?")
# Příběhy zatím skryté – po napsání prvních článků přepnout na True
STORIES_LIVE = False
PREP_PANEL = ('<div class="st-prep"><span class="st-prep__k">Připravujeme</span>'
              '<h2>Máte článek nebo tip na příběh?</h2>'
              '<p>Výprava, oddíl, kronika nebo člověk, o kterém se na ose píše jen jedním řádkem. Pošlete nám text, fotky nebo jen tip, o čem psát – příběhy z nich připravujeme.</p>'
              '<a class="btn" href="doplnit.html?typ=pribeh">Poslat článek nebo tip <span class="arr">→</span></a></div>')
Y0 = 1911
BANS = [(1940, 1945), (1950, 1968), (1970, 1989)]  # [od, do) – Junák zakázán
RENEW = [1945, 1968, 1989]
CHAP_COLORS = [("#7a5230", "#f1e6d9"), ("#2a5a85", "#e1e9f2"), ("#73580c", "#f8eecd"),
               ("#2f6b3f", "#e3efe6"), ("#765a14", "#f3ead2"), ("#9c3b26", "#f6e3dd")]
PEN = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M4 20h4L19 9l-4-4L4 16v4z"/></svg>'
INFO = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#625d4f" stroke-width="2" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8h.01"/></svg>'
esc = lambda s: html.escape(str(s), quote=True)


# ---------- data ----------

def parse(path):
    rows = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not re.match(r"^\|\s*\d{4}", line):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 7:
            raise SystemExit(f"Řádek má málo sloupců: {line[:80]}")
        date, precision, line_key, text, source, verify, dp = cells[:7]
        if line_key not in LINES:
            raise SystemExit(f"Neznámá linka „{line_key}“: {line[:80]}")
        rows.append(dict(date=date, precision=precision, line=line_key, text=text,
                         source=source, verify=verify, dp=dp, y=int(date[:4])))
    rows.sort(key=lambda r: (r["date"] + "-00-00")[:10])
    return rows


def parse_cards(path):
    """Karty osob/míst: sekce '## Název' s odrážkami '- klíč: hodnota'."""
    cards, cur = [], None
    p = Path(path)
    if not p.exists():
        return cards
    for line in p.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            cur = {"name": line[3:].strip()}
            cards.append(cur)
        elif cur is not None:
            m = re.match(r"^-\s*([^:]+):\s*(.*)$", line)
            if m:
                cur[m.group(1).strip()] = m.group(2).strip()
    for c in cards:
        if not c.get("id") or not c.get("hledat"):
            raise SystemExit(f"Karta „{c['name']}“ nemá id nebo hledat.")
        c["re"] = re.compile(c["hledat"])
        c["events"] = []
    return cards


def strip_links(t):
    return re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", t)


def link_cards(rows, people, places):
    seen = {}
    for r in rows:
        k = seen[r["date"]] = seen.get(r["date"], 0) + 1
        r["id"] = f"e{r['date']}" + (f"-{k}" if k > 1 else "")
        plain = strip_links(r["text"])
        r["people"] = [c for c in people if c["re"].search(plain)]
        r["places"] = [c for c in places if c["re"].search(plain)]
        for c in r["people"] + r["places"]:
            c["events"].append(r)
        r["vkey"], r["vlabel"], r["vnote"] = VERIFY.get(r["verify"], VERIFY["🤖"])


def inline_md(s):
    """Escapuje text, převede [text](url) na odkaz a ❓ na štítek otevřené otázky."""
    s = html.escape(s, quote=False)
    s = re.sub(r"\[((?:[^\[\]]|\[[^\]]*\])+)\]\((https?://[^)\s]+)\)",
               r'<a href="\2" rel="noopener" target="_blank">\1</a>', s)
    s = s.replace("❓", '<strong class="q">Otevřené:</strong>')
    return EMOJI.sub("", s).strip()


def summary_text(t, n=280):
    """Text do řádku: bez otevřených otázek, zkrácený. Vrací (html, zkráceno?)."""
    main = t.split("❓")[0].strip().rstrip("(").strip()
    cut = main != t.strip() or "](" in main
    plain = strip_links(main)
    if len(plain) > n:
        plain = plain[:n].rsplit(" ", 1)[0].rstrip(",;:–- ") + "…"
        cut = True
    return html.escape(EMOJI.sub("", plain).strip(), quote=False), cut


CITE = re.compile(r"\b(DP|BP|SOČ|PN|Mareš|Zachariáš|Marečková|Krupauerová|Vít,|Vpřed|Stráž severu|Severák|[Kk]ronika|Drobečky|Paměť národa|web|archiv|DSC_|Muzeum|E-knihovna|Kultura a sport|nekrolog|rozhovor|Publikace|sborník|deník 20|protokol|Náčelník –|Náčelník, chronologie|OCR|KVK)|\.cz\b|\b(19|20)\d\d, s\. \d")
NOTE = re.compile(r"❓|dohledat|^\s*\?\s*$|ověřit")


def bio(text, fix=None):
    """Medailon jako článek: bez citací a pracovních poznámek v textu, rozdělený do odstavců. Vrací (odstavce, citace)."""
    cites = []

    def par(m):
        inner = m.group(1).strip()
        if NOTE.search(inner):
            return ""
        if CITE.search(inner):
            for c in re.split(r";\s*", inner):
                c = re.sub(r"^(podle|viz)\s+", "", c.strip(), flags=re.I)
                if c and c not in cites:
                    cites.append(c)
            return ""
        return m.group(0)
    t = text.replace("🤖", "").replace("📘", "").strip()
    t = re.sub(r"\s*\(([^()]*)\)", par, t)
    t = re.sub(r"\s*❓[^.]*\.?", "", t)
    t = re.sub(r"(^|(?<=[.!?]))\s*Zdroj:[^.]*(\.[^.]*?\d{4}[^.]*)*\.?\s*$", "", t)
    t = EMOJI.sub("", t)
    for a, b in (fix or []):
        t = t.replace(a, b)
    t = re.sub(r"\s+([.,;:])", r"\1", t)
    t = re.sub(r"\s{2,}", " ", t).strip()
    sents = re.split(r"(?<=[a-zěščřžýáíéůúňťď\)“\d]{3}[.!?])\s+(?=[A-ZŠČŘŽÝÁÍÉÚĽ0-9„])", t)
    paras, cur = [], ""
    for x in sents:
        x = x.strip()
        if not x:
            continue
        cur = (cur + " " + x).strip()
        if len(cur) >= 320:
            paras.append(cur)
            cur = ""
    if cur:
        if paras and len(cur) < 120:
            paras[-1] += " " + cur
        else:
            paras.append(cur)
    return paras, cites


def _acc_word(w, fem):
    if not w or w[0].islower() or w.endswith(".") or len(w) < 2:
        return w
    if fem:
        if w.endswith("á"):
            return w[:-1] + "ou"
        if w.endswith("a"):
            return w[:-1] + "u"
        if w.endswith("ie"):
            return w[:-1] + "i"
        return w
    if w.endswith("ý"):
        return w[:-1] + "ého"
    if w.endswith("í"):
        return w + "ho"
    if w.endswith("a"):
        return w[:-1] + "u"
    if w.endswith("o"):
        return w[:-1] + "a"
    if w.endswith("e"):
        return w + "ho"
    if w.endswith("ěk"):
        soft = {"n": "ň", "d": "ď", "t": "ť"}
        return w[:-3] + soft.get(w[-3], w[-3]) + "ka"
    if w.endswith("ek") and w[-3] not in "aeiouyáéíóúůý":
        return w[:-2] + "ka"
    if w.endswith("el") and w[-3] not in "aeiouyáéíóúůý":
        return w[:-2] + "la"
    if w[-1] in "ňťď":
        return w[:-1] + {"ň": "n", "ť": "t", "ď": "d"}[w[-1]] + "ě"
    if w[-1] in "šžčřcjz":
        return w + "e"
    return w + "a"


def accusative(name):
    """4. pád jména pro věty typu „Znali jste Karla Švehlu?“ (pravidla pro česká a německá jména v rejstříku)."""
    words = name.split()
    fem = any(re.search(r"(á|ová)$", x) for x in words[1:]) or (len(words) == 1 and name.endswith(("ová", "á")))
    return " ".join(_acc_word(x, fem) for x in words)


def date_short(r):
    p = r["date"].split("-")
    if len(p) == 3:
        return f"{int(p[2])}. {int(p[1])}. {p[0]}"
    if len(p) == 2:
        return f"{MONTHS_NOM[int(p[1])]} {p[0]}"
    return p[0]


def short_text(t, n=190):
    t = re.sub(r"❓.*$", "", strip_links(t)).strip()
    t = EMOJI.sub("", t).strip()
    if len(t) <= n:
        return t
    return t[:n].rsplit(" ", 1)[0].rstrip(",;:–- ") + "…"


def short_src(source, n=60):
    m = re.search(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", source)
    plain = EMOJI.sub("", strip_links(source)).strip()
    name = plain if len(plain) <= n else plain[:n].rsplit(" ", 1)[0].rstrip(",;:–- ") + "…"
    if m:
        return f'<a href="{esc(m.group(2))}" rel="noopener" target="_blank">{esc(name)}</a>'
    return esc(name)


def src_url(source):
    m = re.search(r"\]\((https?://[^)\s]+)\)", source)
    if not m:
        return None, None
    url = m.group(1)
    if "kramerius" in url or "ceskadigitalniknihovna" in url:
        label = "Otevřít v Krameriu"
    elif "ndk.cz" in url:
        label = "Otevřít v NDK"
    elif "mzk.cz" in url:
        label = "Otevřít v MZK"
    else:
        label = "Otevřít zdroj"
    return url, label


def pct(y, y1):
    return (y - Y0) / (y1 - Y0 + 1) * 100


def plural(n, one, few, many):
    return one if n == 1 else few if 1 < n < 5 else many


def is_ban(y):
    return any(a <= y < b for a, b in BANS)


# ---------- stavba ----------

def _clean(u):
    """osa.html#x → osa/#x, index.html → '' (jen v režimu CLEAN_URLS)."""
    m = re.match(r"([^?#]*)(.*)", u, re.S)
    p, rest = m.group(1), m.group(2)
    if p == "index.html":
        p = ""
    elif re.fullmatch(r"[\w-]+\.html", p):
        p = p[:-5] + "/"
    return p + rest


def _rel(u):
    return bool(u) and not re.match(r"(?:[a-z][a-z0-9+.-]*:|/|#|\?)", u, re.I)


def fix_links(doc):
    """V režimu CLEAN_URLS přepíše relativní odkazy na cesty od kořene (BASE_PATH) a .html na složky."""
    if not CLEAN:
        return doc

    def attr(m):
        k, u = m.group(1), m.group(2)
        if u.startswith(SITE_URL):
            return f'{k}="{SITE_URL}{_clean(u[len(SITE_URL):])}"'
        if _rel(u):
            return f'{k}="{BASE_PATH}{_clean(u)}"'
        return m.group(0)

    doc = re.sub(r'(?<![\w-])(href|src|action|data-copy)="([^"]*)"', attr, doc)
    doc = re.sub(r'(?<![\w-])srcset="([^"]*)"',
                 lambda m: 'srcset="' + ", ".join(BASE_PATH + x if _rel(x) else x for x in m.group(1).split(", ")) + '"', doc)
    return re.sub(re.escape(SITE_URL) + r"([\w-]+)\.html", lambda m: SITE_URL + ("" if m.group(1) == "index" else m.group(1) + "/"), doc)


def mlbar():
    """Tenká lišta Memoriae Loci nad hlavičkou: logo a přepínač projektů."""
    items = "".join(
        f'<li><a href="{SITE_URL}" aria-current="page">{esc(n)}</a></li>' if u is None else f'<li><a href="{u}">{esc(n)}</a></li>'
        for n, u in ML_PROJECTS)
    return f"""<div class="mlbar"><div class="mlbar__in">
<a class="mlbar__logo" href="{ML_URL}">Memoriae Loci</a>
<details class="mlbar__dd"><summary>Projekty</summary><ul>{items}<li class="mlbar__all"><a href="{ML_URL}projekty/">Všechny projekty</a></li></ul></details>
</div></div>
"""

class Site:
    def __init__(self, data, people_path, places_path, production):
        self.rows = parse(data)
        self.people = parse_cards(people_path)
        self.places = parse_cards(places_path)
        link_cards(self.rows, self.people, self.places)
        self.fe = json.loads((ROOT / "src" / "featured.json").read_text(encoding="utf-8"))
        self.production = production
        self.today = datetime.date.today()
        self.y1 = max(self.today.year, self.rows[-1]["y"])
        self.by_date = {}
        for r in self.rows:
            self.by_date.setdefault(r["date"], r)
        self.counts = {}
        for r in self.rows:
            self.counts[r["y"]] = self.counts.get(r["y"], 0) + 1
        self.periods = self.fe.get("periods", [])
        self.eras = []
        for i, er in enumerate(self.fe["eras"], 1):
            eps = [p for p in self.periods if p.get("era", 1) == i]
            erows = [x for p in eps for x in self.prows(p)]
            to = self.y1 if er["to"] == "dnes" else int(er["to"])
            self.eras.append(dict(er, n=i, periods=eps, rows=erows, y_from=int(er["from"]), y_to=to,
                                  label=f'{er["from"]} – {er["to"]}'))
        self.era_of = {}
        for e in self.eras:
            for r in e["rows"]:
                self.era_of[r["id"]] = e
        self.features = {}
        for d, f in self.fe.get("features", {}).items():
            r = self.find(d.split("#")[0], f.get("match"))
            if r:
                self.features[r["id"]] = f

    def find(self, date, match=None):
        for r in self.rows:
            if r["date"] == date and (not match or match in r["text"]):
                return r
        return None

    def prows(self, p):
        a = p.get("start", str(p["from"]))
        b = p.get("end", str(p["to"] + 1))
        return [r for r in self.rows if a <= r["date"] < b]

    # ----- obrázky -----
    def img(self, name, sizes, cls="", lazy=True, alt=None):
        im = self.fe["images"][name]
        load = ' loading="lazy" decoding="async"' if lazy else ' fetchpriority="high"'
        return (f'<img class="{cls}" src="img/{name}-1400.webp" srcset="img/{name}-700.webp 700w, img/{name}-1400.webp 1400w" '
                f'sizes="{sizes}" width="{im["w"]}" height="{im["h"]}" alt="{esc(alt if alt is not None else im["alt"])}"{load}>')

    def credit(self, name):
        c = self.fe["images"][name].get("credit", self.fe["credit"])
        return re.sub(r"[;,]?\s*❓.*$", "", c).strip().rstrip(";,") + ("" if c.rstrip().endswith((")", ".")) or "❓" in c else "")

    # ----- společné kousky -----
    def badge(self, r):
        return f'<span class="badge badge--{r["vkey"]}" title="{esc(r["vnote"])}">{r["vlabel"]}</span>'

    def upr(self, r):
        return f'<a class="upr" href="doplnit.html?z={r["id"]}" aria-label="Upřesnit záznam {esc(date_short(r))}">{PEN}Upřesnit</a>'

    def extras(self, f):
        out = ""
        if f.get("program"):
            out += (f'<div class="prog"><p>{esc(f.get("program_title", "Program"))}</p><ol>'
                    + "".join(f"<li>{esc(i)}</li>" for i in f["program"]) + "</ol></div>")
        if f.get("quote"):
            out += f'<blockquote class="quote"><p>„{esc(f["quote"])}“</p><footer>{esc(f.get("quote_src", ""))}</footer></blockquote>'
        return out

    def rec_more(self, r, with_img=True, full=False):
        """Rozbalený detail záznamu: zdroj, ověření, vazby, akce."""
        parts = [f'<p class="rec__full">{inline_md(r["text"])}</p>'] if full else []
        parts += [f'<p><strong>Zdroj:</strong> {inline_md(r["source"])}</p>',
                 f'<p><strong>Ověření:</strong> {r["vlabel"]} – {esc(r["vnote"])}'
                 + (f' · <span class="tag-dp">{DP[r["dp"]]}</span>' if r["dp"] in DP else "") + "</p>"]
        if r["precision"] == "tisk":
            parts.append('<p class="muted">Datum je datum zprávy v tisku, událost mohla proběhnout o něco dřív.</p>')
        elif r["precision"] == "rok":
            parts.append('<p class="muted">Přesné datum neznáme.</p>')
        rel = []
        if r["people"]:
            rel.append("<strong>Osoby:</strong> " + ", ".join(
                f'<a href="osobnost-{c["id"]}.html">{esc(c["name"])}</a>' for c in r["people"]))
        if r["places"]:
            rel.append("<strong>Místa:</strong> " + ", ".join(
                f'<a href="mapa.html#{c["id"]}">{esc(c["name"])}</a>' for c in r["places"]))
        if rel:
            parts.append("<p>" + " · ".join(rel) + "</p>")
        f = self.features.get(r["id"])
        if f and with_img:
            if f.get("img"):
                parts.append(f'<figure>{self.img(f["img"], "(min-width: 900px) 540px, 100vw")}'
                             f'<figcaption class="fig-cap" style="color:#625d4f">{esc(self.credit(f["img"]))}</figcaption></figure>')
            parts.append(self.extras(f))
        url, label = src_url(r["source"])
        acts = (f'<a class="pri" href="{esc(url)}" rel="noopener" target="_blank">{label}</a>' if url else "")
        acts += f'<a href="doplnit.html?z={r["id"]}">Doplnit / opravit</a>'
        acts += f'<a class="plain copy" href="osa.html#{r["id"]}" data-copy="{SITE_URL}osa.html#{r["id"]}">Kopírovat odkaz</a>'
        e = self.era_of.get(r["id"])
        if e:
            acts += f'<a class="plain" href="{e["href"]}#{r["id"]}">V epoše {e["label"]}</a>'
        parts.append(f'<div class="rec__acts">{acts}</div>')
        return f'<div class="rec__more">{"".join(parts)}</div>'

    def search_attr(self, r):
        plain = strip_links(f'{date_short(r)} {r["text"]} {r["source"]}')
        return esc(EMOJI.sub("", plain).lower())

    def data_attrs(self, r):
        return (f'data-l="{r["line"]}" data-v="{r["vkey"]}" data-y="{r["y"]}" '
                f'data-p="{r["precision"]}"')

    def mini(self, lo=None, hi=None, h=34, cls="mini__bars", href="index.html#osa"):
        mx = max(self.counts.values())
        spans = []
        for y in range(Y0, self.y1 + 1):
            c = self.counts.get(y, 0)
            on = lo is not None and lo <= y <= hi
            spans.append(f'<span{" class=on" if on else ""} style="height:{max(2, round(c / mx * h)) if c else 0}px"></span>')
        return f'<a class="{cls}" href="{href}" aria-label="Celá osa {Y0}–{self.y1}">{"".join(spans)}</a>'

    def bans(self, cls="ban"):
        return "".join(f'<span class="{cls} bars__ban" style="left:{pct(a, self.y1):.2f}%;width:{pct(b, self.y1) - pct(a, self.y1):.2f}%"></span>'
                       for a, b in BANS)

    def ticks(self, years=(1911, 1920, 1930, 1940, 1950, 1960, 1970, 1980, 1990, 2000, 2010)):
        ys = list(years) + [self.y1]
        return '<div class="ticks" aria-hidden="true">' + "".join(
            f'<span{" class=tm" if y in (1911, 1940, 1970, 2000, self.y1) else ""} style="left:{pct(y, self.y1):.2f}%">{y}</span>' for y in ys) + "</div>"

    # ----- stránka -----
    def page(self, name, title, desc, body, cur="", script="", head="", img=None, ld=None, crumbs=None, ptype="WebPage"):
        robots = "" if self.production else '<meta name="robots" content="noindex, nofollow">\n'
        full = title if "Ve jménu lilie" in title or len(title) > 48 else f"{title} – Ve jménu lilie"
        url = SITE_URL + ("" if name == "index.html" else name)
        im = img or self.fe["home"]["hero"]
        imurl = f"{SITE_URL}img/{im}-1400.webp"
        meta = self.fe["images"][im]
        graph = [
            {"@type": "Organization", "@id": SITE_URL + "#org", "name": "Memoriae Loci, z. ú.", "legalName": "Memoriae Loci, z. ú.",
             "url": SITE_URL, "logo": SITE_URL + "img/memoriae-loci.svg", "taxID": "21168415",
             "address": {"@type": "PostalAddress", "streetAddress": "Mlýnská 602/31", "postalCode": "460 01", "addressLocality": "Liberec", "addressCountry": "CZ"}},
            {"@type": "WebSite", "@id": SITE_URL + "#web", "url": SITE_URL, "name": "Ve jménu lilie",
             "alternateName": "Historie skautingu v Liberci", "inLanguage": "cs", "publisher": {"@id": SITE_URL + "#org"}},
            {"@type": ptype, "@id": url + "#page", "url": url, "name": full, "description": desc, "inLanguage": "cs",
             "isPartOf": {"@id": SITE_URL + "#web"}, "primaryImageOfPage": {"@type": "ImageObject", "url": imurl}}]
        if crumbs:
            items = [("Úvod", SITE_URL)] + [(n, SITE_URL + u) for n, u in crumbs]
            graph.append({"@type": "BreadcrumbList", "@id": url + "#crumbs", "itemListElement": [
                {"@type": "ListItem", "position": i + 1, "name": n, "item": u} for i, (n, u) in enumerate(items)]})
            graph[2]["breadcrumb"] = {"@id": url + "#crumbs"}
        for node in ld or []:
            graph.append(node)
            if node.get("@id", "").endswith("#main"):
                graph[2]["mainEntity"] = {"@id": node["@id"]}
        jsonld = json.dumps({"@context": "https://schema.org", "@graph": graph}, ensure_ascii=False).replace("</", "<\\/")
        self.sitemap.append(url)
        base_attr = f' data-base="{BASE_PATH}"' if CLEAN else ""
        doc = f"""<!DOCTYPE html>
<html lang="cs"{base_attr}>
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
{robots}<title>{esc(full)}</title>
<meta name="description" content="{esc(desc)}">
<link rel="canonical" href="{url}">
<meta name="theme-color" content="#ffffff">
<meta property="og:type" content="website">
<meta property="og:site_name" content="Ve jménu lilie">
<meta property="og:locale" content="cs_CZ">
<meta property="og:url" content="{url}">
<meta property="og:title" content="{esc(full)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:image" content="{imurl}">
<meta property="og:image:width" content="{meta["w"]}">
<meta property="og:image:height" content="{meta["h"]}">
<meta property="og:image:alt" content="{esc(meta["alt"])}">
<meta name="twitter:card" content="summary_large_image">
<script type="application/ld+json">{jsonld}</script>
<link rel="preload" href="fonts/barlow-condensed-latin-800-normal.woff2" as="font" type="font/woff2" crossorigin>
<link rel="icon" href="favicon.ico" sizes="32x32">
<link rel="icon" href="img/memoriae-loci.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="img/favicon-180.png">
<link rel="stylesheet" href="styles.css?v={self.ver}">
{HEAD_SNIPPET}{head}<script>document.documentElement.className+=" js"</script>
</head>
<body>
<a class="skip" href="#obsah">Přeskočit na obsah</a>
{self.header(cur)}
<main id="obsah">
{body}
</main>
{self.footer()}
<script src="app.js?v={self.ver}"></script>
{script}{BODY_SNIPPET}</body>
</html>
"""
        if "{{" in doc:
            raise SystemExit(f"{name}: zůstal nenahrazený zástupný text.")
        doc = re.sub(r"(\d{4})(\s?)–(\s?)dnes\b", lambda m: f"{m.group(1)}{m.group(2)}–{m.group(3)}{self.y1}", fix_links(doc))
        target = self.out / name
        if CLEAN and name not in ("index.html", "404.html"):
            target = self.out / name[:-5] / "index.html"
            target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(doc, encoding="utf-8")
        self.pages.append(name)

    def header(self, cur):
        items = [("osa", "Časová osa", "osa.html"), ("epochy", "Epochy", "epochy.html"), ("pribehy", "Příběhy", "pribehy.html"),
                 ("osobnosti", "Osobnosti", "osobnosti.html"), ("mapa", "Mapa míst", "mapa.html"), ("zdroje", "Zdroje", "zdroje.html")]
        nav = "".join(f'<a href="{h}"{" aria-current=page" if k == cur else ""}>{t}</a>' for k, t, h in items)
        return mlbar() + f"""<header class="sh">
<div class="sh__in">
<a class="brand" href="index.html"><img src="img/memoriae-loci.svg" alt="Memoriae Loci" width="40" height="42"><span class="brand__t"><span class="brand__n">Ve jménu lilie</span><span class="brand__s">Skauting v Liberci od roku {Y0} do roku {self.y1}</span></span></a>
<button class="menu-btn" type="button" aria-expanded="false" aria-controls="nav" aria-label="Menu"><svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#1d1d1b" stroke-width="2.2" aria-hidden="true"><path d="M3 6h18M3 12h18M3 18h18"/></svg></button>
<nav class="nav" id="nav" aria-label="Hlavní menu">{nav}<a class="nav__cta" href="doplnit.html"{" aria-current=page" if cur == "doplnit" else ""}>Doplnit</a></nav>
</div>
</header>"""

    def footer(self):
        # Právní odkazy jsou společné pro všechny projekty – vedou na stránky hlavního webu Memoriae Loci
        cookie_links = f'<a href="{ML_URL}zasady-cookies/">Zásady cookies</a><a href="#" data-cc-open>Nastavení cookies</a>' if BODY_SNIPPET else f'<a href="{ML_URL}zasady-cookies/">Zásady cookies</a>'
        eps = "".join(f'<li><a href="{e["href"]}"><b>{e["from"]}–{e["to"]}</b><span>{esc(e.get("short", e["title"]))}</span></a></li>' for e in self.eras)
        mx = max(self.counts.values())
        band = "".join(f'<span style="height:{max(2, round(self.counts.get(y, 0) / mx * 40)) if self.counts.get(y) else 0}px"></span>'
                       for y in range(Y0, self.y1 + 1))
        bans = "".join(f'<span class="ban" style="left:{pct(a, self.y1):.2f}%;width:{pct(b, self.y1) - pct(a, self.y1):.2f}%"></span>' for a, b in BANS)
        return f"""<footer class="sf">
<section class="sf__cta"><div class="sf__cta-in">
<div><h2>Víte víc?</h2><p>Máte fotky, kroniku oddílu, výtisk Neptun Times nebo vzpomínky na liberecký skauting? Každé doplnění projde ověřením a dostane zdroj.</p></div>
<div class="sf__cta-b"><a class="btn" href="doplnit.html">Doplnit nebo upřesnit</a><a class="btn btn--o" href="mailto:{EMAIL}">Napsat e-mail</a></div>
</div></section>
<section class="sf__main"><div class="sf__in">
<div class="sf__grid">
<div class="sf__about">
<a class="brand" href="index.html"><img src="img/memoriae-loci.svg" alt="Memoriae Loci" width="44" height="46"><span class="brand__t"><span class="brand__n">Ve jménu lilie</span><span class="brand__s">Skauting v Liberci od roku {Y0} do roku {self.y1}</span></span></a>
<p>Časová osa vzniká za podpory Krajské rady Junáka Libereckého kraje a Memoriae Loci, z. ú.</p>
<p>Autor: Mgr. Lukáš Koula – Soník, skaut střediska Mustang Liberec od roku 1996 a člen Krajské rady Junáka.</p>
</div>
<nav aria-label="Epochy"><h3>Epochy</h3><ul class="sf__ep">{eps}</ul></nav>
<nav aria-label="Procházet"><h3>Procházet</h3><ul>
<li><a href="osa.html">Celá časová osa</a></li><li><a href="pribehy.html">Příběhy</a></li><li><a href="osobnosti.html">Osobnosti</a></li>
<li><a href="mapa.html">Mapa míst</a></li><li><a href="zdroje.html#metodika">Jak osu tvoříme</a></li><li><a href="kontakt.html">Kontakt</a></li></ul></nav>
<div><h3>Značky ověření</h3><ul class="sf__marks">
<li><span class="badge badge--overeno">ověřeno</span><span>přečteno v originále</span></li>
<li><span class="badge badge--dp">odborná práce</span><span>převzato z diplomové či odborné práce</span></li>
<li><span class="badge badge--neovereno">k ověření</span><span>čeká na kontrolu ve zdroji</span></li></ul></div>
</div>
<div class="sf__band" aria-hidden="true">{bans}<div class="sf__band-row">{band}</div></div>
<div class="sf__bottom">
<span class="sf__links"><a href="kontakt.html">Kontakt</a><a href="{ML_URL}">Memoriae Loci</a><a href="{ML_URL}zasady-ochrany-osobnich-udaju/">Zásady ochrany osobních údajů</a>{cookie_links}<a href="#obsah">Nahoru ↑</a></span>
<span style="color:#e3dfd4"><strong>Provozovatel:</strong> Memoriae Loci, z. ú. · Mlýnská 602/31, 460 01 Liberec · IČO 21168415 · zapsáno v rejstříku ústavů u Krajského soudu v Ústí nad Labem, sp. zn. U 257</span>
<span>Web vytvořil <a href="https://lukaskoula.com/liberec/" rel="noopener">Lukáš Koula</a> © {self.today.year} <a href="{ML_URL}">Memoriae Loci, z. ú.</a> · {len(self.rows)} událostí · sestaveno {self.today.day}. {self.today.month}. {self.today.year}</span>
</div>
</div></section>
</footer>"""

    # ===== Úvod =====
    def build_home(self):
        fe, y1 = self.fe, self.y1
        h = fe["home"]
        stats = (f'<dl class="stats"><div><dt>událostí</dt><dd>{len(self.rows)}</dd></div><div><dt>epoch</dt><dd>{len(self.eras)}</dd></div>'
                 f'<div><dt>zákazy</dt><dd>{len(BANS)}</dd></div><div><dt>proudy skautingu</dt><dd>4</dd></div></dl>')
        hero = f"""<div class="wrap wrap--n"><section class="hero">
<div><p class="kicker">od roku {Y0} do roku {y1}</p><h1>Historie skautingu<br>v Liberci</h1>
<p class="hero__lead">{y1 - Y0 + 1 - 1} let libereckého skautingu – od Pfadfinderů barona Liebiega přes tři zákazy až po dnešní střediska. Každý záznam má dohledatelný zdroj.</p>{stats}</div>
<div class="hero__pics"><figure class="hero__main">{self.img(h["hero"], "(min-width: 900px) 560px, 100vw", lazy=False)}</figure>
{self.img(h["small"][0], "200px", "hero__s1")}{self.img(h["small"][1], "200px", "hero__s2")}
<span class="hero__tag">{esc(h["hero_tag"])}</span></div>
</section></div>"""
        # přehled
        mx = max(self.counts.values())
        bars = []
        for y in range(Y0, y1 + 1):
            c = self.counts.get(y, 0)
            hh = max(3, round(c / mx * 130)) if c else 0
            lab = f"{y}: {c} {plural(c, 'záznam', 'záznamy', 'záznamů')}"
            if c:
                bars.append(f'<a href="osa.html#r{y}" title="{lab}" aria-label="{lab}" style="height:{hh}px"></a>')
            else:
                bars.append(f'<span class="z" style="height:0"></span>')
        flags = ""
        for (a, b), ob in zip(BANS, RENEW):
            flags += f'<span class="flag flag--ban" style="left:{pct(a, y1):.2f}%">▼ zákaz {a}</span>'
            flags += f'<span class="obl" style="left:{pct(ob, y1):.2f}%"></span><span class="flag flag--ob" style="left:{pct(ob, y1):.2f}%">▲ obnova {ob}</span>'
        strip = ""
        for e in self.eras:
            span = e["y_to"] - e["y_from"] + (1 if e["n"] == len(self.eras) else 0)
            lab = e["label"]
            sub = f'{esc(e.get("short", ""))} · {len(e["rows"])}' if e.get("short") else str(len(e["rows"]))
            strip += f'<a href="{e["href"]}" style="flex:{max(span, 6)} 1 0"><b>{lab}</b><span>{sub}</span></a>'
        lanes = ""
        for k, nm in LANE_NAMES.items():
            ys = [r["y"] for r in self.rows if r["line"] == k]
            if not ys:
                continue
            a, b = min(ys), (y1 + 1 if k == "cz-svaz" else max(ys) + 1)
            segs = ""
            if k == "cz-svaz":
                cur = a
                for ba, bb in BANS:
                    if ba > cur:
                        segs += f'<span style="left:{pct(cur, y1):.2f}%;width:{pct(ba, y1) - pct(cur, y1):.2f}%;background:#2f6b3f"></span>'
                    segs += f'<span class="banl" style="left:{pct(ba, y1):.2f}%;width:{pct(bb, y1) - pct(ba, y1):.2f}%"></span>'
                    cur = bb
                segs += f'<span style="left:{pct(cur, y1):.2f}%;width:{pct(b, y1) - pct(cur, y1):.2f}%;background:#2f6b3f"></span>'
            else:
                segs = f'<span style="left:{pct(a, y1):.2f}%;width:{pct(b, y1) - pct(a, y1):.2f}%;background:var(--l-{k})"></span>'
            lanes += f'<div class="lane"><span>{nm}</span><div class="lane__t" style="height:{12 if k == "cz-svaz" else 10}px">{segs}</div></div>'
        overview = f"""<section class="overview" id="osa"><div class="wrap wrap--n">
<div class="sec-head" style="margin-bottom:28px"><div><p class="kicker">Celá osa na jeden pohled</p><h2 class="h2">{y1 - Y0} let v jednom pruhu</h2></div>
<div class="legend"><span><span style="width:10px;height:22px;background:#1d1d1b"></span>počet záznamů v roce</span><span><span class="ban" style="width:28px;height:22px;border:1px solid #8a8270"></span>Junák zakázán</span><span><span style="width:4px;height:22px;background:#f2c94c"></span>obnova Junáka</span></div></div>
<div class="overview__box">
<div class="bars" style="height:196px">{self.bans()}{flags}<div class="bars__row" style="height:140px">{"".join(bars)}</div></div>
{self.ticks()}
<div class="eras-strip">{strip}</div>
<div class="lanes"><p class="lanes__h">Proudy skautingu</p>{lanes}
<p class="lanes__note">Šrafovaně: Junák je zakázán, oddíly ale fungují dál – pod hlavičkou Pionýra, TOM a TJ nebo ilegálně. Klik na sloupec otevře rok, klik na pruh epochu.</p></div>
</div></div></section>"""
        cards = ""
        for e in self.eras:
            im = e.get("card_img") or e.get("img")
            cards += (f'<a class="era-card" href="{e["href"]}"><div class="era-card__img">{self.img(im, "(min-width: 900px) 380px, 100vw")}'
                      f'<span class="era-card__y">{e["from"]}–{e["to"]}</span></div><div><h3>{esc(e["title"])}</h3><p>{esc(e["lead"])}</p>'
                      f'<span class="era-card__n">{len(e["rows"])} záznamů · {len(e["periods"])} {plural(len(e["periods"]), "kapitola", "kapitoly", "kapitol")}</span>'
                      f'<span class="link-arrow">Otevřít epochu →</span></div></a>')
        epochs = f"""<div class="wrap wrap--n"><section style="padding:80px 0" class="era-sec">
<div class="sec-head"><h2 class="h2">{len(self.eras)} epoch</h2><div style="display:flex;gap:24px;align-items:center;flex-wrap:wrap"><p class="muted" style="margin:0;max-width:440px">Každá epocha má vlastní stránku s kapitolami, rokovou navigací a kontextem doby.</p><a class="btn" href="epochy.html">Prohlédnout epochy <span class="arr">→</span></a></div></div>
<div class="era-cards">{cards}</div></section></div>"""
        st = self.fe["stories"]
        pin = next(s for s in st if s.get("pinned"))
        side = [s for s in st if s.get("home")][:2]
        prow = self.find(pin["date"], pin.get("match"))
        big = (f'<a class="st-big" href="osa.html#{prow["id"]}">{self.img(pin["img"], "(min-width: 900px) 560px, 100vw")}'
               f'<span class="st-k">Vybrali jsme · {pin["years"]} · {esc(pin["meta"])}</span><h3>{esc(pin["title"])}</h3><p>{esc(pin["text"])}</p>'
               f'<span><span class="prep">Příběh připravujeme</span></span><span class="st-go">Záznam na ose →</span></a>')
        smalls = ""
        for s in side:
            r = self.find(s["date"], s.get("match"))
            pic = (f'<span class="st-small__img">{self.img(s["img"], "220px")}</span>' if s.get("img") else f'<span class="st-small__y">{s["date"][:4]}</span>')
            smalls += (f'<a class="st-small" href="osa.html#{r["id"]}">{pic}<span class="st-small__b">'
                       f'<span class="st-small__m"><b>Připravujeme</b> · {s["years"]} · {esc(s["meta"])}</span><span class="st-small__t">{esc(s["title"])}</span>'
                       f'<span class="st-small__p">{esc(s["text"])}</span><span class="st-go">Záznam na ose →</span></span></a>')
        stories = f"""<section class="stories-home"><div class="wrap wrap--n">
<div class="sec-head"><h2 class="h2">Příběhy</h2><a class="btn btn--y" href="pribehy.html">Projít všechny příběhy →</a></div>
<div class="sh-grid">{big}<div class="st-side">{smalls}</div></div></div></section>"""
        if not STORIES_LIVE:
            stories = f"""<section class="stories-home"><div class="wrap wrap--n">
<div class="sec-head"><h2 class="h2">Příběhy</h2></div>{PREP_PANEL}</div></section>"""
        self.page("index.html", f"Historie skautingu v Liberci od roku {Y0} – Ve jménu lilie",
                  f"Historie skautingu v Liberci od roku {Y0}: časová osa s {len(self.rows)} záznamy, šest epoch, osobnosti, mapa míst a zdroje.",
                  hero + overview + epochs + stories)

    # ===== Epochy – rozcestník =====
    def build_eras(self):
        strip = "".join(f'<a href="#ep{e["n"]}" style="flex:{max(e["y_to"] - e["y_from"], 6)} 1 0">{e["from"]}–{e["to"]}</a>' for e in self.eras)
        arts = ""
        for e in self.eras:
            slice_ = [self.counts.get(y, 0) for y in range(e["y_from"], e["y_to"] + 1)]
            mx = max(slice_ + [1])
            bars = "".join(f'<span style="height:{max(3, round(c / mx * 60)) if c else 0}px"></span>' for c in slice_)
            rng = lambda p: str(p["from"]) if p["from"] == p["to"] else f'{p["from"]} – {p["to"]}'
            ch = "".join(f'<li><a href="{e["href"]}#p{p["from"]}"><span>{rng(p)}</span><span>{esc(p["title"])}</span></a></li>'
                         for p in e["periods"])
            arts += f"""<article class="ep" id="ep{e["n"]}">
<div class="ep__img"><a href="{e["href"]}">{self.img(e["img"], "(min-width: 900px) 360px, 100vw")}</a></div>
<div><div class="ep__y">{e["label"]}</div><h2><a href="{e["href"]}">{esc(e["title"])}</a></h2><p class="ep__t">{esc(e["lead"])}</p><ol class="ep__ch">{ch}</ol></div>
<div class="ep__box"><div><div class="ep__bars" aria-hidden="true">{bars}</div><div class="ep__yy"><span>{e["from"]}</span><span>{self.y1 if e["to"] == "dnes" else e["to"]}</span></div></div>
<div class="ep__n"><b>{len(e["rows"])}</b><span>záznamů · {len(e["periods"])} {plural(len(e["periods"]), "kapitola", "kapitoly", "kapitol")}</span></div>
<div class="ep__btns"><a class="btn" href="{e["href"]}">Projít epochu <span class="arr">→</span></a><a class="btn btn--o btn--sm" href="doplnit.html?ep={e["n"]}">Doplnit k epoše</a></div></div>
</article>"""
        body = f"""<div class="wrap"><section class="page-head"><p class="kicker">od roku {Y0} do roku {self.y1}</p><h1 class="h1">Šest epoch</h1>
<p class="lead" style="margin-bottom:32px">Hranice epoch dělají zákazy a obnovy. Každá epocha má kapitoly – kratší úseky, ve kterých se dá číst jako v knize.</p>
<nav class="ep-strip" aria-label="Skok na epochu">{strip}</nav></section>
<div style="padding-bottom:80px">{arts}</div></div>"""
        self.page("epochy.html", f"Epochy libereckého skautingu {Y0}–{self.y1}", "Šest epoch libereckého skautingu od roku 1911: hranice dělají zákazy a obnovy Junáka.", body, "epochy", img=self.eras[1].get("img"), crumbs=[("Epochy", "epochy.html")], ptype="CollectionPage")

    # ===== Epocha – detail =====
    def row_html(self, r, extra=False):
        cls = "rec fi" + (" is-extra" if extra else "")
        note = '<small>zpráva v tisku</small>' if r["precision"] == "tisk" else ""
        t, cut = summary_text(r["text"])
        return (f'<div class="{cls}" id="{r["id"]}" {self.data_attrs(r)}><details><summary class="rec__row">'
                f'<span class="rec__d">{date_short(r)}{note}</span><span class="dot" data-l="{r["line"]}"></span>'
                f'<p class="rec__t">{t} <span class="tw" aria-hidden="true">{"celý text a zdroj" if cut else "zdroj"}</span></p>'
                f'<span class="slot"></span><span class="slot"></span></summary>{self.rec_more(r, full=cut)}</details>'
                f'<div class="rec__side rec__row">{self.badge(r)}{self.upr(r)}</div></div>')

    def key_html(self, r, p=None):
        f = self.features.get(r["id"], {})
        dark = bool(p and p.get("dark"))
        title = f.get("title") or ((p or {}).get("title") if dark else "")
        text = r["text"]
        imname = (p or {}).get("img") or f.get("img")
        url, label = src_url(r["source"])
        acts = (f'{self.badge(r)}'
                + (f'<a href="{esc(url)}" rel="noopener" target="_blank">{label}</a>' if url else f'<span class="muted">{short_src(r["source"], 50)}</span>')
                + f'<a href="osa.html#{r["id"]}">Na časové ose</a>{self.upr(r)}')
        more = (f'<details class="rec" style="border:0;margin-top:8px"><summary class="muted" style="font-size:14px;font-weight:600">Zdroj a podrobnosti</summary>'
                f'{self.rec_more(r, with_img=False)}</details>')
        ex = self.extras(f) if (f and (not p or p.get("extras") or f.get("program") or f.get("quote"))) else ""
        if dark:
            img = ""
            if imname:
                img = f'<figure style="margin:0">{self.img(imname, "200px")}</figure>'
            lead = img or '<div class="bancard__sq"></div>'
            return (f'<div class="bancard{" bancard--img" if img else ""} fi" id="{r["id"]}" {self.data_attrs(r)}>{lead}'
                    f'<div><p class="bancard__k">{date_short(r)} · zlom</p><h3>{esc(title)}</h3><p>{inline_md(text)}</p>'
                    f'<div class="bancard__act">{self.badge(r)}<a href="osa.html#{r["id"]}">Na časové ose</a>'
                    + (f'<a href="{esc(url)}" rel="noopener" target="_blank">{label}</a>' if url else "")
                    + f'<a href="doplnit.html?z={r["id"]}">Upřesnit</a></div>'
                    + (f'<p class="fig-cap">{esc(self.credit(imname))}</p>' if imname else "") + '</div></div>')
        fig = ""
        if imname:
            fig = f'<figure class="key__img" style="margin:0">{self.img(imname, "(min-width: 900px) 220px, 100vw")}<figcaption>{esc(self.credit(imname))}</figcaption></figure>'
        return (f'<div class="key{"" if fig else " key--noimg"} fi" id="{r["id"]}" {self.data_attrs(r)}>{fig}<div>'
                f'<p class="key__k"><span class="dot" data-l="{r["line"]}"></span><span style="color:var(--l-{r["line"]})">{date_short(r)}</span>'
                f'<span class="muted">{PREC.get(r["precision"], r["precision"])}</span></p>'
                f'{"<h3>" + esc(title) + "</h3>" if title else ""}<p class="key__t{"" if title else " key__t--big"}">{inline_md(text)}</p>{ex}<div class="key__act">{acts}</div>{more}</div></div>')

    def build_era(self, e, prev, nxt):
        eps = e["periods"]
        # kapitola podle roku: první rok kapitoly
        chap_start, keys = {}, {}
        for i, p in enumerate(eps):
            pr = self.prows(p)
            if not pr:
                continue
            chap_start.setdefault(pr[0]["y"], []).append((i, p))
            r = self.by_date.get(p["date"])
            if not r:
                raise SystemExit(f"Období {p['from']}: řádek s datem {p['date']} v ose není.")
            keys[r["id"]] = p
        period_of = {}
        for i, p in enumerate(eps):
            for r in self.prows(p):
                period_of[r["id"]] = i
        years = {}
        for r in e["rows"]:
            years.setdefault(r["y"], []).append(r)
        body_years = ""
        for y, rs in years.items():
            for i, p in chap_start.get(y, []):
                k, t = CHAP_COLORS[i % len(CHAP_COLORS)]
                rng = f'{p["from"]}' if p["from"] == p["to"] else f'{p["from"]} – {p["to"]}'
                n = len(self.prows(p))
                body_years += (f'<section class="chap ecols" id="p{p["from"]}" style="--k:{k};--kt:{t}"><span class="chap__n">Kapitola {i + 1}</span>'
                               f'<div><p class="chap__r">{rng} · {n} {plural(n, "záznam", "záznamy", "záznamů")}</p><h2>{esc(p["title"])}</h2><p>{esc(p.get("text", ""))}</p></div><span></span></section>')
            ci = period_of.get(rs[0]["id"], 0)
            k, t = CHAP_COLORS[ci % len(CHAP_COLORS)]
            main, ctx = [], []
            for r in rs:
                if r["id"] in keys or r["id"] in self.features:
                    main.append(("key", r))
                elif r["line"] == "kontext":
                    ctx.append(r)
                else:
                    main.append(("row", r))
            # klíčové nahoru
            main.sort(key=lambda x: 0 if x[0] == "key" else 1)
            html_rows, n_row = [], 0
            for kind, r in main:
                if kind == "key":
                    html_rows.append(self.key_html(r, keys.get(r["id"])))
                else:
                    n_row += 1
                    html_rows.append(self.row_html(r, extra=n_row > 6))
            more = ""
            n_ctx_extra = max(0, len(ctx) - 3)
            if n_row > 6 or n_ctx_extra:
                m = max(0, n_row - 6) + n_ctx_extra
                more = f'<button class="more-btn" type="button" data-more="{m}">Zobrazit {plural(m, "další", "další", "dalších")} {m} {plural(m, "záznam", "záznamy", "záznamů")} z roku {y}</button>'
            ctx_html = "".join(
                f'<div class="ctx fi{" is-extra" if j >= 3 else ""}" id="{r["id"]}" {self.data_attrs(r)}><p class="ctx__d">{date_short(r)} · kontext</p><p>{inline_md(r["text"])}</p>'
                f'<details class="rec" style="border:0"><summary class="muted" style="font-size:13px;font-weight:600;margin-top:6px">Zdroj</summary>{self.rec_more(r)}</details></div>'
                for j, r in enumerate(ctx))
            body_years += (f'<article class="eyear ecols fy" id="r{y}" style="--k:{k};--kt:{t}"><div class="eyear__y"><b>{y}</b>'
                           f'<span>{len(rs)} {plural(len(rs), "záznam", "záznamy", "záznamů")}</span></div>'
                           f'<div class="eyear__rows">{"".join(html_rows)}{more}</div><aside class="eyear__ctx" aria-label="Mezitím v roce {y}">{ctx_html}</aside></article>')
        tabs = ""
        for i, p in enumerate(eps):
            if not self.prows(p):
                continue
            k, t = CHAP_COLORS[i % len(CHAP_COLORS)]
            rng = f'{p["from"]}' if p["from"] == p["to"] else f'{p["from"]} – {p["to"]}'
            tabs += f'<a href="#p{p["from"]}" style="--k:{k};--kt:{t}"><span>Kapitola {i + 1} · {rng}</span><span>{esc(p["title"])}</span></a>'
        rail = ""
        ymax = max([len(v) for v in years.values()] + [1])
        for y in range(e["y_from"], e["y_to"] + 1):
            c = len(years.get(y, []))
            rail += (f'<a href="#r{y}"{"" if c else " class=empty"}><b>{y}</b><i style="height:{max(3, round(c / ymax * 22)) if c else 1}px"></i><small>{c}</small></a>'
                     if c else f'<a class="empty" aria-disabled="true"><b>{y}</b><i style="height:1px"></i><small>0</small></a>')
        lines_here = [k for k in LINES if any(r["line"] == k for r in e["rows"])]
        chips = "".join(f'<button class="chip" type="button" data-group="l" data-key="{k}" data-l="{k}" aria-pressed="false"><span class="dot" data-l="{k}"></span>{SHORT[k]}</button>' for k in lines_here)
        hz = e.get("hero") or {}
        main_img = hz.get("main") or e.get("img")
        thumbs = "".join(f'<a href="img/{n}-1400.webp" title="{esc(self.credit(n))}">{self.img(n, "160px")}</a>' for n in hz.get("small", []))
        fig = (f'<figure>{self.img(main_img, "(min-width: 900px) 520px, 100vw", lazy=False)}<figcaption>{esc(self.credit(main_img))}</figcaption>'
               + (f'<div class="ethumbs">{thumbs}</div>' if thumbs else "") + '</figure>') if main_img else ""
        ok = sum(r["vkey"] == "overeno" for r in e["rows"])
        navp = (f'<a href="{prev["href"]}">← {prev["label"]} {esc(prev["title"])}</a>' if prev else "") + \
               (f'<a href="{nxt["href"]}">{nxt["label"]} {esc(nxt["title"])} →</a>' if nxt else "")
        status = f'<p class="estatus"><strong>Stav zpracování:</strong> {esc(e["status_note"])}</p>' if e.get("status_note") else ""
        span = e["y_to"] - e["y_from"] + 1
        nexta = (f'<a class="next-ep" href="{nxt["href"]}"><span><small>Další epocha</small><b>{nxt["label"]} · {esc(nxt["title"])}</b></span><span>→</span></a>'
                 if nxt else '<a class="next-ep" href="epochy.html"><span><small>Zpět</small><b>Všechny epochy</b></span><span>→</span></a>')
        body = f"""<div class="mini"><div class="mini__in"><span class="mini__l">Celá osa <br>{Y0}–{self.y1}</span>{self.mini(e["y_from"], e["y_to"])}</div></div>
<section class="ehero"><div class="wrap"><div class="ehero__in">
<div><nav class="ehero__nav" aria-label="Sousední epochy">{navp}</nav>
<p class="kicker">Epocha {e["n"]} ze {len(self.eras)}</p><h1>{e["from"]} – {e["to"]}</h1><p class="ehero__t">{esc(e["title"])}</p>
<p class="ehero__lead">{esc(e.get("page_lead", e["lead"]))}</p>
<dl class="stats"><div><dt>záznamů</dt><dd>{len(e["rows"])}</dd></div><div><dt>{plural(len(eps), "kapitola", "kapitoly", "kapitol")}</dt><dd>{len(eps)}</dd></div><div><dt>let</dt><dd>{span}</dd></div><div><dt>ověřeno v prameni</dt><dd>{ok}</dd></div></dl></div>
{fig}</div>{status}<div style="height:32px"></div></div></section>
<nav class="tabs" aria-label="Kapitoly"><div class="wrap tabs__in">{tabs}</div></nav>
<div class="efilters" data-filter-controls><div class="wrap efilters__in">
<div class="toolbar"><label class="sr" for="q">Hledat v epoše</label><input id="q" class="search" type="search" placeholder="Hledat v epoše…" autocomplete="off">
<span class="sep"></span><button class="chip" type="button" data-all aria-pressed="true">Vše</button>{chips}<span class="sep"></span>
<button class="chip" type="button" data-only="overeno" aria-pressed="false">Jen ověřené</button><span class="grow"></span><span class="count-note" data-count></span></div>
<nav class="rail" aria-label="Roky">{rail}</nav></div></div>
<div class="wrap emain" data-filter>
<div class="ecols ecols--h" aria-hidden="true"><span>Rok</span><span>Liberec</span><span>Mezitím</span></div>
{body_years}
<p class="osa-empty" data-empty hidden>Tomu filtru nic neodpovídá. <button class="more-btn" type="button" data-reset>Zrušit filtr</button></p>
{nexta}
</div>"""
        et = f'Skauting v Liberci {e["from"]}–{e["to"]}: {e["title"]}'
        self.page(e["href"], et if len(et) <= 62 else f'Skauting v Liberci {e["from"]}–{e["to"]}', short_text(e.get("page_lead", e["lead"]), 158), body, "epochy",
                  img=main_img, crumbs=[("Epochy", "epochy.html"), (e["label"], e["href"])], ptype="CollectionPage")

    # ===== Časová osa =====
    def build_osa(self):
        y1 = self.y1
        mx = max(self.counts.values())
        bars = "".join(
            f'<span data-y="{y}" class="g" style="height:{max(3, round(self.counts.get(y, 0) / mx * 90)) if self.counts.get(y) else 0}px" title="{y}: {self.counts.get(y, 0)}"></span>'
            for y in range(Y0, y1 + 1))
        rail = ""
        for y in range(Y0, y1 + 1):
            c = self.counts.get(y, 0)
            lab = f'<i{" class=m" if y in (Y0, 1940, 1970, 2000, y1) else ""}>{y}</i>' if (y % 10 == 0 or y in (Y0, y1)) and not (y1 - y < 5 and y != y1) and not (y - Y0 < 5 and y != Y0) else ""
            cls = ("b " if is_ban(y) else "") + ("" if c else "z")
            if c:
                rail += f'<a href="#r{y}" data-y="{y}" class="{cls.strip()}" title="{y}: {c} {plural(c, "záznam", "záznamy", "záznamů")}">{lab}</a>'
            else:
                rail += f'<span data-y="{y}" class="{cls.strip()}" title="{y}: bez záznamu">{lab}</span>'
        chips = "".join(f'<button class="chip" type="button" data-group="l" data-key="{k}" data-l="{k}" aria-pressed="false"><span class="dot" data-l="{k}"></span>{SHORT[k]}</button>' for k in LINES)
        vchips = "".join(f'<button class="chip" type="button" data-group="v" data-key="{k}" aria-pressed="false">{lab}</button>'
                         for k, lab in (("overeno", "Ověřeno"), ("dp", "Odborná práce"), ("neovereno", "K ověření")))
        years = {}
        for r in self.rows:
            years.setdefault(r["y"], []).append(r)
        chapters = self.fe.get("chapters", {})
        out, prev_y = [], None
        for y, rs in years.items():
            if prev_y is not None and y - prev_y > 1:
                gap = [g for g in range(prev_y + 1, y)]
                if any(is_ban(g) for g in gap):
                    out.append(f'<section class="oyear oyear--ban"><div class="oyear__h"><h2>{gap[0]}{" – " + str(gap[-1]) if len(gap) > 1 else ""}</h2><span>skauting zakázán · bez záznamů</span></div></section>')
            prev_y = y
            ch = chapters.get(str(y))
            ban = is_ban(y)
            note = f'{len(rs)} {plural(len(rs), "záznam", "záznamy", "záznamů")}' + (" · Junák zakázán" if ban else "")
            rows_html = []
            for r in rs:
                t, cut = summary_text(r["text"])
                rows_html.append(
                    f'<div class="rec fi" id="{r["id"]}" {self.data_attrs(r)}><details><summary class="orow">'
                    f'<span class="orow__d">{date_short(r)}{"<small>zpráva v tisku</small>" if r["precision"] == "tisk" else ""}</span>'
                    f'<span class="orow__l" data-l="{r["line"]}"><span class="dot" data-l="{r["line"]}"></span>{SHORT[r["line"]]}</span>'
                    f'<p class="orow__t rec__t">{t}{" <span class=tw aria-hidden=true>celý text</span>" if cut else ""}</p><span class="slot"></span>'
                    f'<span class="slot"></span><span class="slot"></span></summary>{self.rec_more(r, full=cut)}</details>'
                    f'<div class="rec__side orow"><span class="orow__s">{short_src(r["source"])}</span>{self.badge(r)}{self.upr(r)}</div></div>')
            out.append(f'<section class="oyear fy{" oyear--ban" if ban else ""}" id="r{y}"><div class="oyear__h"><h2>{y}</h2><span>{note}</span>'
                       + (f'<span class="oyear__ch">{esc(ch["title"])}</span>' if ch else "") + f'</div>{"".join(rows_html)}</section>')
        body = f"""<div class="wrap">
<section class="osa-top"><div><p class="kicker">od roku {Y0} do roku {self.y1} · {len(self.rows)} záznamů</p><h1 class="h1" style="margin:0">Časová osa</h1></div>
<a class="btn btn--o btn--sm" href="epochy.html">Číst po epochách →</a></section>
<section class="osa-ov" aria-label="Přehled podle let">
<div class="bars" data-range>{self.bans()}<div class="bars__row">{bars}</div></div>{self.ticks()}
<p class="osa-ov__note"><span data-range-note>Klik na sloupec skočí na rok · táhnutím vyberete období · šrafovaně zákaz skautingu</span><button type="button" data-range-reset hidden>Zrušit výběr období</button></p>
</section>
<nav class="yrail" data-yrail aria-label="Skok na rok"><div class="yrail__in">{rail}</div></nav>
<div class="osa-tools" data-filter-controls><div class="toolbar">
<label class="sr" for="q">Hledat v ose</label><input id="q" class="search" type="search" placeholder="Hledat v {len(self.rows)} záznamech…" autocomplete="off">
<button class="chip" type="button" data-all aria-pressed="true">Vše</button>{chips}
<span class="sep"></span>{vchips}<span class="grow"></span><span class="count-note" data-count>Zobrazeny všechny záznamy ({len(self.rows)})</span>
</div></div>
<div data-filter style="padding-bottom:72px">
<div class="otable__h" aria-hidden="true"><span>Datum</span><span>Proud</span><span>Záznam</span><span>Zdroj</span><span>Ověření</span><span></span></div>
{"".join(out)}
<p class="osa-empty" data-empty hidden>Tomu filtru nic neodpovídá. <button class="more-btn" type="button" data-reset>Zrušit filtr</button></p>
<div class="osa-foot"><span>Kliknutím na záznam zobrazíte celý zdroj, ověření a souvislosti.</span><a href="zdroje.html#citace">Jak citovat záznam</a></div>
</div></div>"""
        body += ('<a class="totop" href="#obsah" aria-label="Zpět na začátek stránky" hidden>'
                 '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 19V5M5 12l7-7 7 7"/></svg></a>')
        self.page("osa.html", f"Časová osa skautingu v Liberci {Y0}–{self.y1}", f"Časová osa skautingu v Liberci od roku {Y0}: {len(self.rows)} záznamů se zdrojem a stavem ověření.", body, "osa", crumbs=[("Časová osa", "osa.html")], ptype="CollectionPage")

    # ===== Příběhy =====
    def build_stories(self):
        st = self.fe["stories"]
        pin = next(s for s in st if s.get("pinned"))
        pr = self.find(pin["date"], pin.get("match"))
        feat = (f'<a class="st-feat" href="osa.html#{pr["id"]}">{self.img(pin["img"], "(min-width: 900px) 760px, 100vw")}<div class="st-feat__b">'
                f'<span class="st-k">Vybrali jsme · {pin["years"]} · {esc(pin["meta"])}</span><h2>{esc(pin["title"])}</h2><p>{esc(pin["text"])}</p>'
                f'<span><span class="prep">Příběh připravujeme</span></span><span class="st-go">Záznam na ose →</span></div></a>')
        cards_l = []
        for s in st:
            if s is pin:
                continue
            r = self.find(s["date"], s.get("match"))
            e = self.era_of.get(r["id"]) if r else None
            k = len(cards_l)
            img = (f'<span class="st-card__img">{self.img(s["img"], "(min-width: 900px) 240px, 40vw")}<span class="st-card__y">{s["date"][:4]}</span></span>'
                   if s.get("img") else f'<span class="st-card__img st-card__img--y"><span class="st-card__y">{s["date"][:4]}</span></span>')
            cards_l.append(f'<a class="st-card{" is-more" if k >= 9 else ""}" href="osa.html#{r["id"]}" data-era="{e["n"] if e else ""}">{img}<span class="st-card__b">'
                           f'<span class="st-card__m">{s["years"]} · {esc(s["meta"])} <span class="prep">připravujeme</span></span>'
                           f'<span class="st-card__t">{esc(s["title"])}</span><span class="st-card__p">{esc(s["text"])}</span><span class="go">Záznam na ose →</span></span></a>')
        if not STORIES_LIVE:
            body = f"""<div class="wrap">
<section class="page-head"><p class="kicker">Za záznamy z osy</p><h1 class="h1">Příběhy</h1>
<p class="lead">Delší čtení o lidech, výpravách a věcech, které se do jednoho řádku osy nevejdou.</p></section>
{PREP_PANEL}
<div style="height:80px"></div></div>"""
            self.page("pribehy.html", "Příběhy libereckého skautingu – připravujeme", "Příběhy z historie libereckého skautingu připravujeme. Máte článek nebo tip na příběh? Pošlete nám ho.", body, "pribehy",
                      crumbs=[("Příběhy", "pribehy.html")], ptype="CollectionPage")
            return
        body = f"""<div class="wrap">
<section class="page-head"><p class="kicker">Za záznamy z osy</p><h1 class="h1">Příběhy</h1>
<p class="lead">Delší čtení o lidech, výpravách a věcech, které se do jednoho řádku osy nevejdou. Každý příběh bude odkazovat na své záznamy a zdroje. První příběhy právě píšeme – zatím vedou na záznamy na časové ose.</p></section>
{feat}
<div class="st-grid" data-stories>{"".join(cards_l)}</div>
{f'<div style="text-align:center;margin-top:32px"><button class="btn btn--o" type="button" data-more-stories>Načíst další příběhy ({len(cards_l) - 9})</button></div>' if len(cards_l) > 9 else ""}
<div class="st-note"><div><h2>Znáte příběh, který by sem patřil?</h2><p>Výprava, oddíl, kronika nebo člověk, o kterém se v osе píše jen jedním řádkem – napište nám.</p></div><a class="btn" href="doplnit.html">Navrhnout příběh</a></div>
<div style="height:80px"></div></div>"""
        self.page("pribehy.html", "Příběhy libereckého skautingu", "Příběhy z historie libereckého skautingu – vodní skauti, výpravy, zákazy i obnovy. Delší čtení za záznamy časové osy.", body, "pribehy",
                  img=pin["img"], crumbs=[("Příběhy", "pribehy.html")], ptype="CollectionPage")

    # ===== Osobnosti =====
    def person_years(self, c):
        ys = [int(x) for x in re.findall(r"\d{4}", c.get("období", ""))]
        if not ys:
            ys = [r["y"] for r in c["events"]] or [Y0]
        return min(ys), max(ys)

    def nick(self, c):
        n = c.get("přezdívka", "")
        return re.sub(r"\s*\(.*\)$", "", n)

    def mono(self, c):
        words = [w for w in re.split(r"[\s–-]+", c["name"]) if w[:1].isupper()]
        return "".join(w[0] for w in words[:2]) or c["name"][:1]

    def lifeline(self, c, axis_cls="ban--soft"):
        a, b = self.person_years(c)
        bans = "".join(f'<span class="{axis_cls}" style="left:{pct(x, self.y1):.2f}%;width:{pct(z, self.y1) - pct(x, self.y1):.2f}%"></span>' for x, z in BANS)
        return (f'<span class="life" role="img" aria-label="Působení {a}–{b}">{bans}<span class="life__axis"></span>'
                f'<span class="life__bar" data-l="{c.get("proud", "kontext")}" style="left:{pct(a, self.y1):.2f}%;width:{max(0.8, pct(b + 1, self.y1) - pct(a, self.y1)):.2f}%"></span></span>')

    def avatar(self, c, cls="mono"):
        im = self.fe.get("people_img", {}).get(c["id"])
        if im:
            return f'<img class="{cls}" src="img/{im}-700.webp" alt="" width="48" height="48" loading="lazy">'
        return f'<span class="{cls}" data-l="{c.get("proud", "kontext")}" aria-hidden="true">{esc(self.mono(c))}</span>'

    def build_people(self):
        groups = [("1911 – 1945 · Od Pfadfinderů po Mnichov", 0, 1945), ("1945 – 1970 · Obnova, zákaz a Pražské jaro", 1945, 1970),
                  (f"1970–{self.y1} · Pod hlavičkou TOM a po obnově", 1970, 9999)]
        pf = self.fe.get("person_featured")
        feat = ""
        if pf:
            c = next((p for p in self.people if p["id"] == pf["id"]), None)
            im = self.fe.get("people_img", {}).get(pf["id"])
            if c and im:
                feat = (f'<a class="os-feat" href="osobnost-{c["id"]}.html">{self.img(im, "120px")}<span class="os-feat__b"><span class="os-feat__k">Představujeme</span>'
                        f'<span class="os-feat__n">{esc(c["name"])}{" – " + esc(self.nick(c)) if self.nick(c) else ""}</span><span class="os-feat__p">{esc(pf["text"])}</span>'
                        f'<span class="os-feat__go">Celý medailon →</span></span></a>')
        ticks = "".join(f'<span style="left:{pct(y, self.y1):.2f}%">{y}</span>' for y in (Y0, 1940, 1970, 1989, self.y1))
        rows = ""
        for t, a, b in groups:
            ps = [c for c in self.people if a <= self.person_years(c)[0] < b]
            if not ps:
                continue
            ps.sort(key=lambda c: (self.person_years(c), c["name"]))
            rows += f'<h2 class="pgroup fy-h">{t}</h2>'
            for c in ps:
                ya, yb = self.person_years(c)
                nk = self.nick(c)
                s = esc(f'{c["name"]} {c.get("přezdívka", "")} {c.get("role", "")}'.lower())
                rows += (f'<a class="prow fi" id="{c["id"]}" href="osobnost-{c["id"]}.html" data-l="{c.get("proud", "kontext")}" data-s="{s}" data-y="{ya}" data-n="{len(c["events"])}" data-name="{esc(c["name"])}">'
                         f'<span class="prow__who">{self.avatar(c)}<span class="prow__nm"><span class="prow__n">{esc(c["name"])}</span>'
                         f'<span class="prow__s">{"„" + esc(nk) + "“ · " if nk else ""}{ya}{" – " + str(yb) if yb != ya else ""}</span></span></span>'
                         f'<span class="prow__r">{esc(c.get("role", ""))}</span>{self.lifeline(c)}<span class="prow__c" title="záznamů na ose">{len(c["events"])}</span></a>')
        lines_here = [k for k in LINES if any(c.get("proud") == k for c in self.people)]
        chips = "".join(f'<button class="chip" type="button" data-group="l" data-key="{k}" data-l="{k}" aria-pressed="false"><span class="dot" data-l="{k}"></span>{SHORT[k]}</button>' for k in lines_here)
        body = f"""<div class="wrap">
<section class="os-top"><div><p class="kicker">Rejstřík lidí na ose · dospělí ve veřejných rolích</p><h1 class="h1">Osobnosti</h1>
<p class="lead">Zakladatelé, vůdci oddílů a kapitáni – {len(self.people)} lidí. U každého vidíte, kdy působil a jak často se objevuje v pramenech. Každý má vlastní stránku s tím, co jsme o něm dohledali.</p></div>{feat}</section>
<div class="os-tools" data-filter-controls><div class="toolbar"><label class="sr" for="q">Hledat osobnost</label><input id="q" class="search" type="search" placeholder="Jméno, přezdívka nebo role…" autocomplete="off">
<button class="os-tog" type="button" aria-expanded="false" aria-controls="os-opts" data-os-tog>Filtrovat a řadit</button><div class="os-opts" id="os-opts">
<button class="chip" type="button" data-sort="doba" aria-pressed="true">Podle doby</button><button class="chip" type="button" data-sort="abc" aria-pressed="false">Podle abecedy</button><button class="chip" type="button" data-sort="n" aria-pressed="false">Nejvíc záznamů</button>
<span class="sep"></span><button class="chip" type="button" data-all aria-pressed="true">Všichni</button>{chips}</div><span class="grow"></span><span class="count-note" data-count></span></div></div>
<div data-filter data-people style="padding-bottom:80px">
<div class="ptable__h" aria-hidden="true"><span>Osobnost</span><span>Role</span><span class="life-ticks">{ticks}</span><span>Záznamů</span></div>
<div data-list>{rows}</div>
<p class="osa-empty" data-empty hidden>Nikoho takového v rejstříku nemáme. <button class="more-btn" type="button" data-reset>Zrušit filtr</button></p>
<p class="muted" style="font-size:14px;margin-top:24px">Popisy osobností vycházejí jen ze záznamů časové osy. Texty označené „ke kontrole“ sepsal Claude z osy a čekají na kontrolu.</p>
</div></div>"""
        self.page("osobnosti.html", "Osobnosti libereckého skautingu", f"Rejstřík {len(self.people)} osobností libereckého skautingu od roku 1911 – kdy působili a co o nich víme.", body, "osobnosti", img="charlie-90-leta", crumbs=[("Osobnosti", "osobnosti.html")], ptype="CollectionPage")
        for c in self.people:
            self.build_person(c)

    def build_person(self, c):
        ya, yb = self.person_years(c)
        l = c.get("proud", "kontext")
        im = self.fe.get("people_img", {}).get(c["id"])
        popis = c.get("popis", "")
        ai = "🤖" in popis
        paras, cites = bio(popis, self.fe.get("bio_fix", {}).get(c["id"]))
        popis = " ".join(paras)
        era = next((e for e in self.eras if e["y_from"] <= ya <= e["y_to"]), self.eras[0])
        nk = self.nick(c)
        fig = (f'<figure>{self.img(im, "300px", lazy=False)}<figcaption>{esc(self.credit(im))}</figcaption></figure>' if im
               else self.avatar(c, "mono"))
        ev = c["events"]
        recs = "".join(f'<li><a href="osa.html#{r["id"]}">{date_short(r)}</a><span>{inline_md(strip_links(r["text"]))}</span>{self.badge(r)}</li>' for r in ev)
        # místa a lidé ze stejných záznamů
        pl, pe = {}, {}
        for r in ev:
            for p in r["places"]:
                pl.setdefault(p["id"], [p, 0])[1] += 1
            for p in r["people"]:
                if p is not c:
                    pe.setdefault(p["id"], [p, 0])[1] += 1
        places = "".join(f'<li><a href="mapa.html#{p["id"]}"><strong>{esc(p["name"])}</strong> · {esc(p.get("typ", ""))}</a></li>'
                         for p, n in sorted(pl.values(), key=lambda x: -x[1])[:8])
        rel = "".join(f'<li><a href="osobnost-{p["id"]}.html">{esc(p["name"])}{" – " + esc(self.nick(p)) if self.nick(p) else ""}</a></li>'
                      for p, n in sorted(pe.values(), key=lambda x: -x[1])[:6])
        rel += f'<li><a href="{era["href"]}">Epocha {era["label"]} · {esc(era["title"])}</a></li>'
        srcs = list(cites)
        for r in ev:
            s = short_src(r["source"], 50)
            s = re.sub(r"<[^>]+>", "", s)
            if s not in srcs:
                srcs.append(s)
        n = len(ev)
        body = f"""<section class="ph"><div class="wrap">
<div class="ph__in{"" if im else " ph__in--noimg"}">{fig}
<div><p class="crumb"><a href="osobnosti.html">Osobnosti</a> / {era["label"]}</p>
<p class="ph__k" style="color:var(--l-{l})"><span class="dot" data-l="{l}"></span>{esc(SHORT[l])}{" · " + esc(c.get("role", "")) if c.get("role") else ""}</p>
<h1>{esc(c["name"])}</h1>{f'<p class="ph__nick">„{esc(nk)}“</p>' if nk else '<div style="height:20px"></div>'}
<dl><div><dt>Na ose</dt><dd>{ya}{" – " + str(yb) if yb != ya else ""}</dd></div><div><dt>Záznamů</dt><dd>{n}</dd></div><div><dt>Proud</dt><dd>{esc(SHORT[l])}</dd></div></dl></div></div>
<div class="ph__life">{self.lifeline(c, "ban")}<div class="ph__ticks"><span>{Y0}</span><span>1945</span><span>1970</span><span>1989</span><span>{self.y1}</span></div></div>
</div></section>
<div class="wrap"><div class="pmain">
<article><h2>Kdo to byl</h2><div class="prose">{"".join(f"<p>{inline_md(x)}</p>" for x in paras) if paras else "<p>Medailon zatím nemáme.</p>"}</div>
{'<p class="ai-note">Text sepsal Claude ze záznamů časové osy, čeká na kontrolu.</p>' if ai else ""}
<h2 style="margin-top:48px;margin-bottom:8px">Co jsme dohledali</h2><p class="muted" style="margin:0 0 16px">{n} {plural(n, "záznam", "záznamy", "záznamů")} na časové ose, ve kterých se objevuje.</p>
{f'<ol class="plist">{recs}</ol>' if recs else '<p>V časové ose zatím žádný záznam.</p>'}
<a class="btn btn--plain" href="osa.html?q={quote(c["name"].split()[-1])}" style="margin-top:16px">Hledat na časové ose →</a></article>
<aside class="aside">
{f'<div class="abox"><h2>Místa</h2><ul>{places}</ul></div>' if places else ""}
<div class="abox"><h2>Souvisí</h2><ul>{rel}</ul></div>
{f'<div class="sbox"><p style="font-weight:700;color:#111">Zdroje medailonu</p><p>{" · ".join(esc(s) for s in srcs[:10])}</p></div>' if srcs else ""}
<div class="ybox"><p class="ybox__h">{f"Znali jste {esc(accusative(c['name']))}?" if ya >= 1945 and len(c["name"].split()) > 1 else "Víte o této osobnosti víc?"}</p><p>Vzpomínky, fotky a dokumenty pomohou medailon doplnit.</p><a class="btn btn--plain" href="doplnit.html?o={c["id"]}">Doplnit medailon</a></div>
</aside></div></div>"""
        desc = short_text(f'{c["name"]}{" („" + nk + "“)" if nk else ""}, {c.get("role", "")}. {popis}' if c.get("role") else popis or c["name"], 155)
        url = f"osobnost-{c['id']}.html"
        person = {"@type": "Person", "@id": SITE_URL + url + "#main", "name": c["name"], "description": desc or c.get("role", ""),
                  "url": SITE_URL + url, "mainEntityOfPage": {"@id": SITE_URL + url + "#page"}}
        if nk:
            person["alternateName"] = nk
        if im:
            person["image"] = f"{SITE_URL}img/{im}-1400.webp"
        base = c["name"] + (f" – {nk}" if nk else "")
        title = next(t for t in (f"{base} · skauting v Liberci – Ve jménu lilie", f"{base} · skauting v Liberci", f"{base} – Ve jménu lilie", base) if len(t) <= 62)
        self.page(url, title, desc or c["name"], body, "osobnosti", img=im, ld=[person],
                  crumbs=[("Osobnosti", "osobnosti.html"), (c["name"], url)], ptype="ProfilePage")

    # ===== Mapa =====
    def build_map(self):
        mapped = [c for c in self.places if c.get("souřadnice")]
        unmapped = [c for c in self.places if not c.get("souřadnice")]
        def first_year(c):
            return min([r["y"] for r in c["events"]] or [Y0])
        pts = []
        for c in mapped:
            lat, lon = [float(x) for x in c["souřadnice"].split(",")]
            pts.append(dict(id=c["id"], name=c["name"], l=c.get("proud", "kontext"), typ=c.get("typ", ""), lat=lat, lon=lon,
                            approx=c.get("přesnost", "").startswith(("přibližně", "neurčeno")), n=len(c["events"]), y=first_year(c),
                            d=short_text(c.get("popis", ""), 160)))
        types = {}
        for c in self.places:
            types[c.get("typ", "jiné")] = types.get(c.get("typ", "jiné"), 0) + 1
        tchips = "".join(f'<button class="chip" type="button" data-type="{esc(t)}" aria-pressed="false">{esc(t)} · {n}</button>'
                         for t, n in sorted(types.items(), key=lambda x: -x[1]))
        def item(c):
            approx = c.get("přesnost", "").startswith(("přibližně", "neurčeno"))
            pin = "pin" + (" pin--none" if not c.get("souřadnice") else " pin--approx" if approx else "")
            evs = "".join(f'<li><a href="osa.html#{r["id"]}">{date_short(r)}</a> {esc(short_text(r["text"], 110))}</li>' for r in c["events"][:12])
            more = f'<p><a href="osa.html?q={quote(c["name"])}">všech {len(c["events"])} záznamů na ose</a></p>' if len(c["events"]) > 12 else ""
            ys = sorted({r["y"] for r in c["events"]})
            yl = (f"{ys[0]}" if len(ys) == 1 else f"{ys[0]} – {ys[-1]}") if ys else "bez záznamu"
            popis = EMOJI.sub("", c.get("popis", "")).strip()
            return (f'<li id="{c["id"]}" class="fi" data-type="{esc(c.get("typ", "jiné"))}" data-y="{first_year(c)}"><details><summary><span class="{pin}" data-l="{c.get("proud", "kontext")}"></span>'
                    f'<span class="mlist__n"><b>{esc(c["name"])}</b><span>{esc(c.get("typ", ""))} · {yl} · {len(c["events"])} zázn.</span></span></summary>'
                    f'<div class="mlist__d"><p>{inline_md(popis)}</p>' + (f'<p class="muted">Poloha: {esc(c.get("přesnost", ""))}</p>' if c.get("přesnost") else "")
                    + (f'<ol>{evs}</ol>{more}' if evs else "<p>V časové ose zatím žádný záznam.</p>")
                    + (f'<button type="button" data-fly="{c["id"]}">Ukázat na mapě</button>' if c.get("souřadnice") else "") + '</div></details></li>')
        mapped.sort(key=lambda c: (first_year(c), c["name"]))
        lst = "".join(item(c) for c in mapped)
        lst2 = "".join(item(c) for c in unmapped)
        n_approx = sum(1 for c in self.places if c.get("přesnost", "").startswith(("přibližně", "neurčeno")) or not c.get("souřadnice"))
        body = f"""<div class="wrap">
<section class="mtop"><p class="kicker">{len(self.places)} míst · {len(mapped)} na mapě</p><h1 class="h1">Mapa míst</h1><p class="lead">Heimy, klubovny, tábořiště a srazy ze záznamů časové osy.</p></section>
<div class="mmain" data-filter-controls style="align-items:stretch">
<div><div class="mrange"><label for="obdobi">Místa do roku<output id="obdobi-v" for="obdobi">{Y0} – {self.y1}</output></label>
<div><input id="obdobi" type="range" min="{Y0}" max="{self.y1}" value="{self.y1}" step="1"><div class="mrange__t"><span>{Y0}</span><span>1945</span><span>1970</span><span>1989</span><span>{self.y1}</span></div></div></div>
<div id="map" class="map" role="region" aria-label="Mapa míst"></div>
<p class="map__note">Mapové podklady © přispěvatelé OpenStreetMap (ODbL). Knihovna Leaflet (BSD-2).</p></div>
<aside class="maside"><div class="maside__in">
<div class="mtypes"><button class="chip" type="button" data-type="" aria-pressed="true">Vše · {len(self.places)}</button>{tchips}</div>
<p style="margin:0;font-size:13px;color:#625d4f">Plný bod = přesné místo nebo obec · kroužek = přibližná poloha · <span data-count></span></p>
<div class="mscroll"><ol class="mlist" data-filter>{lst}</ol>
{f'<h2 class="mlist-h">Zatím bez polohy ({len(unmapped)})</h2><ol class="mlist">{lst2}</ol>' if unmapped else ""}</div>
<div class="sbox" style="font-size:14px"><p><strong>Neznáte přesné místo?</strong> U {n_approx} míst polohu jen odhadujeme nebo ji neznáme. <a href="doplnit.html" style="font-weight:600">Pomozte nám ji upřesnit.</a></p></div>
</div></aside></div></div>"""
        leaflet_css = (ROOT / "src" / "vendor" / "leaflet" / "leaflet.css").read_text(encoding="utf-8")
        leaflet_js = (ROOT / "src" / "vendor" / "leaflet" / "leaflet.js").read_text(encoding="utf-8")
        map_js = (ROOT / "src" / "map.js").read_text(encoding="utf-8")
        script = f"<script>{leaflet_js}</script>\n<script>var PLACES = {json.dumps(pts, ensure_ascii=False)};\n{map_js}</script>\n"
        self.page("mapa.html", "Mapa skautských míst na Liberecku", f"Mapa {len(self.places)} míst libereckého skautingu od roku {Y0}: heimy, klubovny, tábořiště, srazy a výlety.",
                  body, "mapa", script, f"<style>{leaflet_css}</style>\n", img="vapno-1994", crumbs=[("Mapa míst", "mapa.html")])

    # ===== Zdroje =====
    def build_sources(self):
        def linkify(t):
            return re.sub(r'(https?://[^\s<]+)', lambda m: f'<a href="{m[1]}" rel="noopener" target="_blank">{m[1]}</a>', t)
        c = {"overeno": 0, "dp": 0, "neovereno": 0}
        for r in self.rows:
            k = r["vkey"] if r["vkey"] in c else "neovereno"
            c[k] += 1
        plain_src = [strip_links(r["source"]) for r in self.rows]
        groups, mx = [], 1
        for sec in self.fe.get("sources", []):
            items = []
            for it in sec["items"]:
                n = sum(1 for ps in plain_src if re.search(it["key"], ps))
                mx = max(mx, n)
                items.append((it, n))
            groups.append((sec, items))
        html_g = ""
        for sec, items in groups:
            html_g += f'<h3 class="zgroup">{esc(sec["h"])}</h3>' + (f'<p class="zgroup__l">{esc(sec["lead"])}</p>' if sec.get("lead") else "")
            for it, n in items:
                q = it.get("q") or re.sub(r"[\\^$()]", "", it["key"].split("|")[0]).strip()
                where = esc(it.get("where", ""))
                name = (f'<a href="{esc(it["url"])}" rel="noopener" target="_blank">{esc(it["n"])}</a>' if it.get("url") else esc(it["n"]))
                cnt = (f'<a class="zrow__c" href="osa.html?q={quote(q)}" title="Zobrazit záznamy na ose"><i style="width:{max(4, round(n / mx * 60))}px"></i><b>{n}</b></a>'
                       if n else '<span class="zrow__c"><b class="muted">–</b></span>')
                iso, tog = "", ""
                if it.get("iso"):
                    zid = f"iso-{sum(1 for _ in re.finditer('class=\"ziso\"', html_g))}"
                    lines = "".join(f'<li data-iso>{linkify(esc(c))}</li>' for c in it["iso"])
                    iso = (f'<div class="ziso" id="{zid}" hidden><p class="ziso__h">Citace podle ČSN ISO 690</p><ul>{lines}</ul>'
                           f'<button type="button" class="ziso__copy" data-copy-from="#{zid} ul">Kopírovat citaci</button></div>')
                    tog = f'<button type="button" class="ziso__tog" aria-expanded="false" aria-controls="{zid}">Citace ISO 690</button>'
                html_g += (f'<div class="zitem"><div class="zrow"><span class="zrow__n">{name}<small>{where}</small>{tog}</span>'
                           f'<span class="zrow__d">{esc(it.get("d", ""))}</span>{cnt}</div>{iso}</div>')
        tot = len(self.rows)
        ex = self.find("1974-02-26") or self.rows[0]
        link = f"{SITE_URL}osa.html#{ex['id']}"
        cite = (f'Ve jménu lilie. Skauting v Liberci od roku {Y0} do roku {self.y1} [online]. Memoriae Loci, z. ú. Záznam {date_short(ex)}. '
                f'Dostupné z: {link} [cit.&nbsp;{self.today.day}.&nbsp;{self.today.month}.&nbsp;{self.today.year}].')
        body = f"""<div class="wrap">
<section class="zhead"><div><p class="kicker">Odkud to víme</p><h1 class="h1">Zdroje a metodika</h1>
<p class="lead">Každý záznam na ose má zdroj, který si můžete otevřít. U každého také poctivě říkáme, jestli jsme ho četli v originále, nebo zatím jen strojově vytěžili.</p></div>
<div class="vstat"><p class="vstat__h">Stav ověření · {tot} záznamů</p>
<div class="vstat__bar"><span style="flex:{c["overeno"]} 1 0;background:#2f6b3f"></span><span style="flex:{c["dp"]} 1 0;background:#2a5a85"></span><span style="flex:{c["neovereno"]} 1 0;background:repeating-linear-gradient(135deg,#9c3b26 0 3px,#c97d68 3px 7px)"></span></div>
<div class="vstat__g"><div><b style="color:#2f6b3f">{c["overeno"]}</b><span class="badge badge--overeno">ověřeno</span></div><div><b style="color:#2a5a85">{c["dp"]}</b><span class="badge badge--dp">odborná práce</span></div><div><b style="color:#9c3b26">{c["neovereno"]}</b><span class="badge badge--neovereno">k ověření</span></div></div></div></section></div>
<section class="metod" id="metodika"><div class="wrap"><h2>Jak osa vzniká</h2><ol>
<li><span>1</span><h3>Hledání</h3><p>Dobový tisk v digitálních knihovnách, kroniky oddílů, archivy, odborné práce a vzpomínky pamětníků.</p></li>
<li><span>2</span><h3>Jeden řádek, jedna událost</h3><p>Datum s přesností, proud skautingu, stručný popis a zdroj s odkazem na konkrétní stranu.</p></li>
<li><span>3</span><h3>Ověření</h3><p>Strojově vytěžené záznamy čekají na kontrolu v originále. Rozpory mezi prameny necháváme viditelné.</p></li>
<li><span>4</span><h3>Ochrana osob</h3><p>Jména uvádíme jen u dospělých ve veřejných rolích. Děti z kronik a seznamů na webu nejmenujeme.</p></li></ol></div></section>
<div class="wrap"><div class="zmain">
<div><div class="sec-head" style="margin-bottom:16px"><h2 class="h2" style="font-size:44px">Prameny a literatura</h2><span class="count-note">Číslo = počet záznamů na ose · jeden záznam může mít víc zdrojů.</span></div>{html_g}</div>
<aside class="aside"><div class="sbox"><h3>Našli jste chybu? Chcete spolupracovat?</h3><p style="font-size:15px">Opravy a doplnění vítáme – včetně odkazu na pramen. Rádi přivítáme i pomoc s ověřováním.</p>
<a class="btn btn--plain" href="doplnit.html">Doplnit nebo upřesnit</a><a class="btn btn--o btn--plain" href="kontakt.html">Kontaktovat autora</a></div></aside>
</div>
<section class="cite" id="citace"><div><h2>Jak citovat</h2><p>Každý záznam má vlastní trvalý odkaz – najdete ho po rozkliknutí záznamu.</p></div>
<p class="cite__t" data-cite>{cite}</p>
<div class="cite__b"><button type="button" data-copy-from="[data-cite]">Kopírovat citaci</button><button type="button" data-copy="{link}">Kopírovat odkaz</button></div></section>
</div>"""
        self.page("zdroje.html", "Zdroje a metodika historie skautingu v Liberci", "Prameny a literatura k časové ose skautingu v Liberci: dobový tisk, kroniky, archivy a odborné práce. Jak osa vzniká a jak ji citovat.", body, "zdroje", crumbs=[("Zdroje", "zdroje.html")])

    # ===== Doplnit =====
    def build_add(self):
        wip = (f'<p class="fwip"><strong>Formulář právě zprovozňujeme.</strong> Odesílání spustíme v nejbližších dnech – do té doby prosím '
               f'<a href="mailto:{EMAIL}">pošlete podnět e-mailem</a>.</p>')
        body = f"""<div class="wrap"><div class="fmain">
<div><p class="kicker">Víte víc?</p><h1 class="h1">Doplnit nebo upřesnit</h1>
<p class="lead" style="margin-bottom:36px">Oprava data, chybějící událost, fotka z tábora nebo kronika na půdě – všechno pomůže. Ozveme se, než cokoli zveřejníme.</p>
<form class="form" method="post" action="{FORM_ACTION}" data-wip>
<fieldset><legend>Co chcete poslat?</legend><div class="form__types">
<label><input type="radio" name="typ" value="oprava" checked>Opravu záznamu na ose</label><label><input type="radio" name="typ" value="udalost">Novou událost</label>
<label><input type="radio" name="typ" value="fotky">Fotky nebo dokumenty</label><label><input type="radio" name="typ" value="vzpominka">Vzpomínku pamětníka</label><label><input type="radio" name="typ" value="pribeh">Článek nebo tip na příběh</label></div></fieldset>
<div class="fref" data-ref hidden><span style="font-weight:600">Opravujete:</span><span data-ref-t></span></div>
<input type="hidden" name="zaznam" value="">
<div class="fgrid fgrid--w"><label class="fld">Kdy (rok nebo datum)<input name="kdy" type="text" placeholder="např. léto 1974"></label>
<label class="fld">Oddíl, středisko nebo místo<input name="kde" type="text" placeholder="např. Flotila, Harcovská přehrada"></label></div>
<label class="fld">Co víte<textarea name="text" rows="6" required placeholder="Popište, co se stalo nebo co je v záznamu špatně."></textarea></label>
<label class="fld">Odkud to víte (nepovinné)<input name="zdroj" type="text" placeholder="kronika, výstřižek, vlastní vzpomínka…"></label>
<div class="flink"><label class="fld">Odkaz na fotky nebo skeny<input name="odkaz" type="url" placeholder="https://… (Google Disk, Úschovna, WeTransfer, OneDrive)"></label>
<p class="finfo">{INFO}<span>Soubory sem nenahrávejte – skeny bývají velké. Nahrajte je na úložiště a vložte odkaz, odkud si je můžeme stáhnout. Ideálně skenujte v 300 dpi a odkaz nechte platný aspoň 14 dní.</span></p></div>
<div class="fgrid"><label class="fld">Vaše jméno<input name="jmeno" type="text" autocomplete="name"></label><label class="fld">E-mail pro odpověď<input name="email" type="email" autocomplete="email" required></label></div>
<label class="hp" aria-hidden="true">Nevyplňujte<input name="web" type="text" tabindex="-1" autocomplete="off"></label>
<label class="fcheck"><input type="checkbox" name="uvest" value="ano">Chci být uveden/a jako zdroj u záznamu (jinak zůstanete anonymní).</label>
<label class="fcheck"><input type="checkbox" name="souhlas" value="ano" required>Souhlasím se zpracováním údajů pro odpověď na tento podnět. <a href="{ML_URL}zasady-ochrany-osobnich-udaju/">Zásady ochrany osobních údajů</a></label>
{wip}
<div class="fsubmit"><button class="btn btn--y" type="submit">Odeslat</button></div>
<div class="fmsg" data-msg hidden></div>
</form></div>
<aside class="fside">
<div class="dbox"><h2>Co se stane potom</h2><ol><li>Podnět si přečteme a případně se doptáme.</li><li>Údaj ověříme v pramenech, které máme k dispozici.</li><li>Záznam na ose doplníme nebo opravíme a uvedeme zdroj.</li></ol></div>
<div class="sbox" style="font-size:15px;padding:24px"><h2 style="font-size:22px">Fotky s dětmi</h2><p>Děti na fotkách a v kronikách na webu nejmenujeme. Pokud fotku zveřejníme, bude bez jmen.</p></div>
<div class="obox"><p class="cd" style="font-size:26px;line-height:1.1;color:#111">Raději e-mailem?</p><a class="btn btn--y btn--sm" href="mailto:{EMAIL}?subject={quote('Ve jménu lilie – doplnění')}">Napsat e-mail</a></div>
</aside></div></div>"""
        self.page("doplnit.html", "Doplnit historii skautingu v Liberci", "Pošlete opravu, novou událost, fotky nebo vzpomínku k historii skautingu v Liberci.", body, "doplnit", crumbs=[("Doplnit", "doplnit.html")])

    # ===== Kontakt =====
    def build_contact(self):
        body = f"""<div class="wrap">
<section class="page-head" style="padding-bottom:40px"><p class="kicker">Ozvěte se</p><h1 class="h1">Kontakt</h1>
<p class="lead">Máte dotaz, opravu nebo materiály? Napište přímo autorovi. Údaje o provozovateli najdete níže.</p></section>
<div class="kgrid">
<div class="kcard kcard--author span2"><p class="ksmall">Autor časové osy</p><h2>Mgr. Lukáš Koula – Soník</h2>
<p style="max-width:560px">Skaut střediska Mustang Liberec od roku 1996 a člen Krajské rady Junáka Libereckého kraje.</p>
<div class="kbtns"><a class="btn" href="mailto:{EMAIL}">Napsat e-mail</a><a class="btn btn--o" href="doplnit.html">Doplnit nebo upřesnit</a></div></div>
<div class="kcard"><p class="ksmall">Provozovatel webu</p><div style="display:flex;gap:14px;align-items:center"><img src="img/memoriae-loci.svg" alt="" width="44" height="46"><h2>Memoriae Loci, z. ú.</h2></div>
<dl><dt>Sídlo</dt><dd>Mlýnská 602/31<br>460 01 Liberec</dd><dt>IČO</dt><dd>21168415</dd><dt>Forma</dt><dd>zapsaný ústav</dd><dt>Rejstřík</dt><dd>Krajský soud v Ústí nad Labem, sp. zn. U 257</dd><dt>Vznik</dt><dd>25. 1. 2024</dd></dl></div>
<form class="kcard form span2" method="post" action="{FORM_ACTION}" data-wip style="gap:16px">
<div><p class="ksmall" style="margin-bottom:4px">Kontaktní formulář</p><h2 style="font-size:36px">Napište nám</h2></div>
<div class="fgrid"><label class="fld">Jméno<input name="jmeno" type="text" autocomplete="name" required></label><label class="fld">E-mail<input name="email" type="email" autocomplete="email" required></label></div>
<label class="fld">Téma<select name="tema"><option>Dotaz k časové ose</option><option>Oprava nebo doplnění</option><option>Spolupráce (archiv, muzeum, oddíl)</option><option>Média</option><option>Jiné</option></select></label>
<label class="fld">Zpráva<textarea name="zprava" rows="6" required></textarea></label>
<label class="hp" aria-hidden="true">Nevyplňujte<input name="web" type="text" tabindex="-1" autocomplete="off"></label>
<label class="fcheck"><input name="souhlas" type="checkbox" value="ano" required>Souhlasím se zpracováním údajů pro odpověď na zprávu. <a href="{ML_URL}zasady-ochrany-osobnich-udaju/">Zásady ochrany osobních údajů</a></label>
<p class="fwip"><strong>Formulář právě zprovozňujeme.</strong> Do té doby nám prosím <a href="mailto:{EMAIL}">napište e-mail</a>.</p>
<div class="fsubmit"><button class="btn" type="submit">Odeslat zprávu</button></div>
<div class="fmsg" data-msg hidden></div>
</form>
<div class="kfill"><p class="ksmall">Za podpory</p><h2>Krajská rada Junáka Libereckého kraje</h2><p>Časová osa vzniká ve spolupráci s krajskou radou Junáka – českého skauta.</p></div>
<div class="kfill"><p class="ksmall">Archivy a muzea</p><h2>Spolupráce na pramenech</h2><p>Máte ve sbírce skautské kroniky nebo fotografie z Liberecka? Rádi je zpracujeme a uvedeme zdroj.</p></div>
<div class="kfill kdark span2" id="osobni-udaje"><p class="ksmall">Osobní údaje</p><h2>Ochrana osobních údajů</h2>
<p>Jména v časové ose uvádíme jen u dospělých ve veřejných rolích, děti z kronik a seznamů nejmenujeme. Údaje z formulářů použijeme jen k odpovědi na vaši zprávu. Zpracování osobních údajů se řídí <a href="{ML_URL}zasady-ochrany-osobnich-udaju/">zásadami ochrany osobních údajů Memoriae Loci</a>, které platí pro všechny naše projekty.</p></div>
</div></div>"""
        self.page("kontakt.html", "Kontakt – historie skautingu v Liberci", "Kontakt na autora časové osy skautingu v Liberci a údaje o provozovateli Memoriae Loci, z. ú.", body, crumbs=[("Kontakt", "kontakt.html")], ptype="ContactPage")

    def build_404(self):
        body = f"""<div class="wrap"><section class="page-head" style="padding-bottom:80px"><p class="kicker">Chyba 404</p><h1 class="h1">Tahle stránka tu není</h1>
<p class="lead" style="margin-bottom:28px">Odkaz je možná starý nebo v něm je překlep. Zkuste časovou osu nebo epochy.</p>
<div class="kbtns"><a class="btn" href="{SITE_URL}osa.html">Časová osa</a><a class="btn btn--o" href="{SITE_URL}epochy.html">Epochy</a><a class="btn btn--o" href="{SITE_URL}">Úvod</a></div></section></div>"""
        self.page("404.html", "Stránka nenalezena", "Stránka nenalezena.", body)
        self.sitemap.remove(SITE_URL + "404.html")
        p = self.out / "404.html"
        d = p.read_text(encoding="utf-8")
        d = d.replace('<link rel="canonical" href="' + SITE_URL + '404.html">\n', "")
        if self.production:
            d = d.replace("<title>", '<meta name="robots" content="noindex">\n<title>', 1)
        # 404 se servíruje z libovolné cesty – relativní odkazy přepsat na absolutní
        d = re.sub(r'(href|src)="(?!https?:|mailto:|#|/)([^"]+)"', lambda m: f'{m.group(1)}="{SITE_URL}{m.group(2)}"', d)
        d = d.replace('srcset="img/', f'srcset="{SITE_URL}img/').replace(", img/", f", {SITE_URL}img/")
        p.write_text(d, encoding="utf-8")

    def build(self, out_dir):
        self.out = Path(out_dir)
        self.out.mkdir(parents=True, exist_ok=True)
        self.pages = []
        self.sitemap = []
        import hashlib
        self.ver = hashlib.md5((ROOT / "src" / "styles.css").read_bytes() + (ROOT / "src" / "app.js").read_bytes()).hexdigest()[:8]
        self.build_home()
        self.build_eras()
        for i, e in enumerate(self.eras):
            self.build_era(e, self.eras[i - 1] if i else None, self.eras[i + 1] if i + 1 < len(self.eras) else None)
        self.build_osa()
        self.build_stories()
        self.build_people()
        self.build_map()
        self.build_sources()
        self.build_add()
        self.build_contact()
        shutil.copy(ROOT / "src" / "styles.css", self.out / "styles.css")
        shutil.copy(ROOT / "src" / "app.js", self.out / "app.js")
        for d in ("img", "fonts"):
            shutil.copytree(ROOT / "src" / d, self.out / d, dirs_exist_ok=True)
        shutil.copy(ROOT / "src" / "favicon.ico", self.out / "favicon.ico")
        if not CLEAN:  # v podsložce platí 404 hlavního webu
            self.build_404()
        urls = "".join(f"<url><loc>{esc(fix_links(u))}</loc></url>\n" for u in self.sitemap)
        (self.out / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + urls + "</urlset>\n", encoding="utf-8")
        if CLEAN:  # v podsložce rozhoduje robots.txt hlavního webu
            print(f"OK – {len(self.rows)} událostí, {len(self.pages)} stránek, {'produkce' if self.production else 'staging (noindex)'}, podsložka {BASE_PATH} -> {self.out}")
            return
        (self.out / "robots.txt").write_text(f"User-agent: *\nAllow: /\n\nSitemap: {SITE_URL}sitemap.xml\n" if self.production else "User-agent: *\nDisallow: /\n", encoding="utf-8")
        mode = "produkce" if self.production else "staging (noindex)"
        print(f"OK – {len(self.rows)} událostí, {len(self.pages)} stránek, {mode} -> {self.out}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=str(ROOT / "data" / "casova-osa.md"))
    ap.add_argument("--out", default=str(ROOT / "dist"))
    ap.add_argument("--people", default=str(ROOT / "data" / "osobnosti.md"))
    ap.add_argument("--places", default=str(ROOT / "data" / "mista.md"))
    a = ap.parse_args()
    out = a.out[:-11] if a.out.endswith("/index.html") else a.out
    Site(a.data, a.people, a.places, os.environ.get("PRODUCTION") == "1").build(out)
