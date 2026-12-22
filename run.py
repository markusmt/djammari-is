#!/usr/bin/env python3
"""Sækir viðburði af síðum staða, dregur þá út með Gemini og býr til static vef í site/."""
import hashlib
import html
import json
import os
import re
import shutil
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urljoin

ROOT = Path(__file__).parent
EVENTS = ROOT / "data" / "events.json"
PAGES = ROOT / "data" / "pages.json"
FEATURED = ROOT / "data" / "featured.json"
PICK = ROOT / "data" / "pick.json"
CHECKED = ROOT / "data" / "checked.json"
IMAGES = ROOT / "data" / "images.json"
EMOJI = {"tónlist": "🎵", "leikhús": "🎭", "bíó": "🎬", "fjölskylda": "🎈", "djamm": "🪩", "íþróttir": "🏅", "list": "🎨", "annað": "✨"}
SITE = ROOT / "site"
HORIZON_DAYS = int(os.environ.get("HORIZON_DAYS", "120"))
MODELS = [os.environ.get("GEMINI_MODEL", "gemini-3.1-flash-lite"), "gemini-flash-lite-latest", "gemini-flash-latest"]
API_KEY = os.environ.get("GEMINI_API_KEY", "")
T0 = time.time()
QUOTA = {"fails": 0}
UA = "Mozilla/5.0 (compatible; djammari.is-bot/1.0)"
MAX_CHARS = 14000

SOURCES = [
    ("Harpa", "https://www.harpa.is/en/whats-on"),
    ("Borgarleikhúsið", "https://www.borgarleikhus.is/syningar"),
    ("Þjóðleikhúsið", "https://www.leikhusid.is/syningar"),
    ("Menningarfélag Akureyrar", "https://menningarfelag.is/vidburdir/"),
    ("Markaðsstofa Norðurlands", "https://www.northiceland.is/en/travel-info/events"),
    ("Markaðsstofa Austurlands", "https://www.east.is/en/experiences/events"),
    ("Markaðsstofa Vesturlands", "https://www.west.is/en/events-in-west-iceland"),
    ("Markaðsstofa Suðurlands", "https://www.south.is/en/experiences/culture-heritage/events"),
    ("Markaðsstofa Reykjaness", "https://www.visitreykjanes.is/en/experiences/events"),
    ("Visit Vestmannaeyjar", "https://www.visitvestmannaeyjar.is/events"),
    ("Fjarðabyggð (Austurland)", "https://www.fjardabyggd.is/vidburdir"),
    ("Fljótsdalshérað, Egilsstaðir (Austurland)", "https://www.fljotsdalsherad.is/is/mannlif/vidburdir"),
    ("Akraneskaupstaður (Vesturland)", "https://www.akranes.is/is/dagatal/naestu-vidburdir"),
    ("Stykkishólmur (Vesturland)", "https://www.stykkisholmur.is/is/mannlif/afthreying/vidburdadagatal"),
    ("Grundarfjörður (Vesturland)", "https://www.grundarfjordur.is/is/mannlif/ad-bua-i-grundarfirdi/vidburdir"),
    ("Snæfellsbær (Vesturland)", "https://www.snb.is/is/mannlif/vidburdir/vidburdadagatal"),
    ("Ísafjarðarbær (Vestfirðir)", "https://www.isafjordur.is/is/vidburdir"),
    ("Dalvíkurbyggð (Norðurland)", "https://www.dalvikurbyggd.is/mannlif-og-fritimi/vidburdir"),
    ("Hafnarborg", "https://www.hafnarborg.is"),
    ("Tix.is", "https://tix.is/is/"),
    ("Reykjavíkurborg", "https://reykjavik.is/vidburdir"),
]

CATEGORIES = ["tónlist", "leikhús", "bíó", "fjölskylda", "djamm", "íþróttir", "list", "annað"]

PROMPT = """Í dag er {today}. Textabrot af viðburðasíðu ({source}); tenglar eru í [hornklofum] á undan textanum þeirra.
Dragðu út viðburði á Íslandi sem hefjast {today} eða síðar (ekki fastan opnunartíma). Fyrir hvern:
title (íslenskt, upprunalegt nafn verks), date (YYYY-MM-DD), time (HH:MM eða ""), venue, city,
category (einn af: {cats}), url (nákvæmlega úr textanum), blurb (ein létt og jákvæð íslensk setning, hámark 140 stafir, aðeins úr textanum).
Ef bær kemur ekki fram, láttu city vera landshluta heimildarinnar (t.d. Norðurland). Slepptu fundum sveitarstjórna og nefnda. Búðu ekkert til. Skilaðu JSON-lista, [] ef ekkert.

{text}
"""
CHUNK = 900

REGIONS = {
    "Höfuðborgarsvæðið": ["höfuðborgarsvæð", "reykjavík", "kópavog", "hafnarfj", "garðab", "mosfells", "seltjarnarn", "álftanes", "kjós"],
    "Suðurnes": ["reykjanes", "keflavík", "njarðvík", "grindav", "sandgerð", "garð", "vogar"],
    "Suðurland": ["selfoss", "hveragerð", "vestmannaey", "hella", "hvolsv", "höfn", "vík í mýrdal", "þorlákshöfn", "flúðir", "laugarvatn", "árborg", "eyrarbakk", "stokkseyr", "skaftafell", "kirkjubæjarkl"],
    "Vesturland": ["akranes", "borgarnes", "stykkishólm", "grundarfj", "ólafsvík", "búðardal", "reykholt", "hellissand", "snæfellsnes"],
    "Vestfirðir": ["ísafj", "bolungar", "patreksfj", "flateyri", "þingeyri", "súðavík", "hólmavík", "bíldudal"],
    "Norðurland": ["akureyri", "dalvík", "húsavík", "siglufj", "sauðárkrók", "blönduós", "mývatn", "ólafsfj", "hvammstang", "laugar", "grenivík", "skagaströnd", "hofsós", "fjallabyggð", "varmahlíð"],
    "Austurland": ["egilsstað", "seyðisfj", "neskaupst", "eskifj", "reyðarfj", "fáskrúðsfj", "djúpivog", "vopnafj", "höfn í", "borgarfj eystri", "stöðvarfj", "norðfj"],
}


# Sértæk heiti sem lenda annars á röngu svæði vegna orðabúta (t.d. "vík" í Dalvík)
SPECIFIC = {"dalvík": "Norðurland", "breiðdalsvík": "Austurland", "snæfellsb": "Vesturland",
            "fjarðabyggð": "Austurland", "fljótsdalshérað": "Austurland", "múlaþing": "Austurland",
            "ísafjarðarbæ": "Vestfirðir", "stykkishólm": "Vesturland", "akranes": "Vesturland"}


def region(city: str) -> str:
    c = city.lower()
    for name in REGIONS:
        if c == name.lower() or c == name.lower().replace("ð", "ð"):
            return name
    if c.startswith("höfn") or c == "vík" or c.startswith("vík "):
        return "Suðurland"
    for k, name in SPECIFIC.items():
        if k in c:
            return name
    for name, keys in REGIONS.items():
        if any(k in c for k in keys):
            return name
    return "Víðar"


def chunks(text: str):
    i = 0
    while i < len(text):
        end = min(len(text), i + CHUNK)
        if end < len(text):
            end = text.rfind(" ", i, end) if text.rfind(" ", i, end) > i else end
        yield text[i:end]
        if end >= len(text):
            break
        i = max(end - 150, i + 1)


def fetch_text(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    raw = urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "ignore")
    raw = re.sub(r"(?s)<(script|style|svg|nav|footer|head)[^>]*>.*?</\1>", " ", raw)
    raw = re.sub(r'<a [^>]*href="([^"]+)"[^>]*>', r" [\1] ", raw)
    raw = re.sub(r"<[^>]+>", " ", raw)
    return re.sub(r"\s+", " ", html.unescape(raw)).strip()


def gemini(prompt: str):
    body = json.dumps({
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.3},
    }).encode()
    for attempt in range(6):
        if time.time() - T0 > 14 * 60 or QUOTA["fails"] >= 6:
            return None
        model = MODELS[attempt % len(MODELS)]
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        try:
            req = urllib.request.Request(
                url, data=body, headers={"Content-Type": "application/json", "x-goog-api-key": API_KEY}
            )
            with urllib.request.urlopen(req, timeout=60) as r:
                resp = json.load(r)
            QUOTA["fails"] = 0
            return json.loads(resp["candidates"][0]["content"]["parts"][0]["text"])
        except Exception as e:
            QUOTA["fails"] = QUOTA["fails"] + 1 if "429" in str(e) else 0
            print(f"[viðvörun] gemini ({model}): {e}", file=sys.stderr)
            time.sleep(3 * (attempt + 1))
    return None


def event_id(title: str, day: str) -> str:
    return hashlib.sha1(f"{title.lower()}|{day}".encode()).hexdigest()[:12]


NOT_FUN = re.compile(r"(bæjarstjórn|sveitarstjórn|byggðaráð|fundur\b|fundir\b|nefnd|flokkun|sorp|rusl|tæming|úrgang|opnunartím|lokað\b|gjaldskrá|ráðsfund|aðalfund|ársfund|þing\b)", re.I)


def valid(ev: dict, base: str, today: date, horizon: date):
    if NOT_FUN.search(str(ev.get("title", ""))):
        return None
    try:
        day = date.fromisoformat(ev["date"])
    except Exception:
        return None
    title = (ev.get("title") or "").strip()
    if not title or not (today <= day <= horizon):
        return None
    url = urljoin(base, (ev.get("url") or "").strip())
    if not url.startswith("http"):
        url = base
    cat = ev.get("category") if ev.get("category") in CATEGORIES else "annað"
    return {
        "id": event_id(title, ev["date"]),
        "title": title,
        "date": ev["date"],
        "time": (ev.get("time") or "").strip(),
        "venue": (ev.get("venue") or "").strip(),
        "city": (ev.get("city") or "").strip(),
        "category": cat,
        "url": url,
        "blurb": (ev.get("blurb") or "").strip(),
    }


def collect(today: date):
    horizon = today + timedelta(days=HORIZON_DAYS)
    pages = json.loads(PAGES.read_text()) if PAGES.exists() else {}
    old = json.loads(EVENTS.read_text()) if EVENTS.exists() else []
    by_source = {}
    for ev in old:
        by_source.setdefault(ev["source"], []).append(ev)
    start = time.time()

    def work(src):
        name, url = src
        if time.time() - start > 8 * 60:
            print(f"[viðvörun] tímamörk, sleppi {name} þar til næst", file=sys.stderr)
            return None
        try:
            text = fetch_text(url)[:MAX_CHARS]
        except Exception as e:
            print(f"[viðvörun] {name}: {e}", file=sys.stderr)
            return None
        digest = hashlib.sha1(text.encode()).hexdigest()
        if pages.get(url) == digest and name in by_source:
            return None
        if not API_KEY:
            return None
        evs, ok = {}, True
        for part in chunks(text):
            if time.time() - start > 8 * 60:
                ok = False
                break
            out = gemini(PROMPT.format(today=today.isoformat(), source=name, url=url, cats=", ".join(CATEGORIES), text=part))
            if not isinstance(out, list):
                ok = False
                continue
            for raw in out:
                ev = valid(raw, url, today, horizon) if isinstance(raw, dict) else None
                if ev:
                    ev["source"] = name
                    evs[ev["id"]] = ev
            time.sleep(1)
        print(f"{name}: {len(evs)} viðburðir")
        return name, url, digest, evs, ok

    with ThreadPoolExecutor(max_workers=4) as pool:
        for res in pool.map(work, SOURCES):
            if not res:
                continue
            name, url, digest, evs, ok = res
            if evs:
                by_source[name] = list(evs.values())
            if ok:
                pages[url] = digest
    seen, merged = set(), []
    for evs in by_source.values():
        for ev in evs:
            if ev["id"] in seen or date.fromisoformat(ev["date"]) < today:
                continue
            seen.add(ev["id"])
            merged.append(ev)
    merged.sort(key=lambda e: (e["date"], e["time"] or "99:99", e["title"]))
    PAGES.write_text(json.dumps(pages, indent=1))
    EVENTS.write_text(json.dumps(merged, ensure_ascii=False, indent=1))
    return merged


DAYS = ["mánudagur", "þriðjudagur", "miðvikudagur", "fimmtudagur", "föstudagur", "laugardagur", "sunnudagur"]
MONTHS = ["janúar", "febrúar", "mars", "apríl", "maí", "júní", "júlí", "ágúst", "september", "október", "nóvember", "desember"]


def day_label(d: date, today: date) -> str:
    base = f"{DAYS[d.weekday()].capitalize()} {d.day}. {MONTHS[d.month - 1]}"
    if d == today:
        return f"Í dag – {base}"
    if d == today + timedelta(days=1):
        return f"Á morgun – {base}"
    return base


def pick_featured(events, today: date):
    """Handvalinn eða greiddur viðburður í data/featured.json gengur fyrir; annars sjálfvirkt val."""
    manual = json.loads(FEATURED.read_text()) if FEATURED.exists() else []
    for f in manual:
        if f.get("from", "0000-00-00") <= today.isoformat() <= f.get("until", "9999-12-31"):
            return {**f, "sponsored": bool(f.get("sponsored"))}
    week = [e for e in events if today <= date.fromisoformat(e["date"]) <= today + timedelta(days=7)]
    if not week:
        return None
    cached = json.loads(PICK.read_text()) if PICK.exists() else {}
    keep = next((e for e in week if e["id"] == cached.get("id")), None)
    if keep and cached.get("by") == "gemini" and (today - date.fromisoformat(cached["picked"])).days < 7:
        return {**keep, "sponsored": False}
    choice, by = None, "fallback"
    if API_KEY:
        lst = "\n".join(f'{e["id"]} | {e["date"]} | {e["category"]} | {e["title"]} | {e["venue"]}, {e["city"]} | {e["blurb"][:140]}' for e in week[:80])
        out = gemini(
            "Þú ritstýrir íslenskum djammvef. Veldu EINN viðburð vikunnar úr listanum: sá sem flestir "
            "myndu helst vilja fara á (tónleikar, sýningar, stórviðburðir, skemmtun). Forðastu venjulega "
            "kvikmyndasýningar, námskeið, barnaviðburði og fundi nema þeir séu einstakir. "
            'Svaraðu JSON: {"id": "<id úr listanum>"}.\n\n' + lst
        )
        if isinstance(out, dict):
            choice = next((e for e in week if e["id"] == out.get("id")), None)
            by = "gemini" if choice else by
    if not choice:
        if keep:
            return {**keep, "sponsored": False}
        choice = next((e for e in week if e["category"] in ("tónlist", "djamm", "leikhús", "list")), week[0])
    PICK.write_text(json.dumps({"id": choice["id"], "picked": today.isoformat(), "by": by}))
    return {**choice, "sponsored": False}


def review(events):
    """Gemini fer yfir nýja viðburði og fellir út það sem er ekki viðburður til að mæta á (sorphirða, tilkynningar o.s.frv.)."""
    checked = json.loads(CHECKED.read_text()) if CHECKED.exists() else {}
    todo = [e for e in events if e["id"] not in checked]
    if API_KEY:
        for i in range(0, len(todo), 40):
            batch = todo[i:i + 40]
            lst = "\n".join(f'{e["id"]} | {e["category"]} | {e["title"]} | {e["venue"]} | {e["blurb"][:120]}' for e in batch)
            out = gemini(
                "Þú ritstýrir íslenskum skemmtana- og menningarvef (djammari.is). Hér eru færslur sem gætu verið viðburðir. "
                "Finndu þær sem eru EKKI viðburður sem fólk fer á sér til skemmtunar eða menningar: t.d. upplýsingar um sorphirðu "
                "eða flokkun, þjónustutilkynningar, opnunartíma, fundi, kosningar, útboð, auglýsingar um vörur eða almennar "
                "bæjarupplýsingar. Viðburðir á veitingastöðum og börum (hlaðborð, pubquiz, lifandi tónlist, sérstakir matseðlar) eru í lagi. Tónleikar, sýningar, böll, hátíðir, brennur, markaðir, uppistand og fjölskylduskemmtun eru í lagi. "
                'Ef vafi er, haltu færslunni. Svaraðu JSON: {"fjarlaegja": ["<id>", ...]}.\n\n' + lst
            )
            if not isinstance(out, dict) or not isinstance(out.get("fjarlaegja"), list):
                continue
            bad = {str(x) for x in out["fjarlaegja"]}
            for e in batch:
                checked[e["id"]] = e["id"] not in bad
                if e["id"] in bad:
                    print(f"[yfirferð] felli út: {e['title']}", file=sys.stderr)
            time.sleep(2)
    CHECKED.write_text(json.dumps(checked))
    return [e for e in events if checked.get(e["id"], True)]


def og_image(url: str) -> str:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        h = urllib.request.urlopen(req, timeout=10).read(400000).decode("utf-8", "ignore")
    except Exception:
        return ""
    for pat in (r'<meta[^>]+(?:property|name)=["\'](?:og:image|twitter:image)["\'][^>]*content=["\']([^"\']+)',
                r'<meta[^>]+content=["\']([^"\']+)["\'][^>]*(?:property|name)=["\'](?:og:image|twitter:image)["\']'):
        m = re.search(pat, h, re.I)
        if m:
            img = urljoin(url, html.unescape(m.group(1)))
            return "" if re.search(r"logo|favicon|placeholder|\.svg", img, re.I) else img
    return ""


def add_images(events):
    cache = json.loads(IMAGES.read_text()) if IMAGES.exists() else {}
    fetched = 0
    for e in events:
        page = e["url"].split("#")[0]
        if page not in cache and fetched < 40 and time.time() - T0 < 12 * 60:
            cache[page] = og_image(page)
            fetched += 1
        e["image"] = cache.get(page, "")
    IMAGES.write_text(json.dumps(cache, indent=0))
    return events


def thumb(e):
    if e.get("image"):
        return f'<img class="th" src="{html.escape(e["image"])}" alt="" loading="lazy" referrerpolicy="no-referrer" onerror="this.outerHTML=\'<div class=th>{EMOJI.get(e["category"], "✨")}</div>\'">'
    return f'<div class="th">{EMOJI.get(e["category"], "✨")}</div>'


def card(e, today):
    meta = " · ".join(x for x in [e["time"], e["venue"], e["city"]] if x)
    return f"""<article data-r="{html.escape(region(e['city']))}">
{thumb(e)}<div class="bd">
<span class="cat">{html.escape(e['category'])}</span>
<h3><a href="{html.escape(e['url'])}" rel="noopener nofollow" target="_blank">{html.escape(e['title'])}</a></h3>
<p>{html.escape(e['blurb'])}</p>
<small>{html.escape(meta)}</small>
</div></article>"""


def render(events, today: date):
    feat = pick_featured(events, today)
    feat_html = ""
    if feat:
        label = "Kynning · Viðburður vikunnar" if feat["sponsored"] else "Viðburður vikunnar"
        d = date.fromisoformat(feat["date"]) if feat.get("date") else None
        when = f"{day_label(d, today)}" if d else ""
        meta = " · ".join(x for x in [when, feat.get("time", ""), feat.get("venue", "")] if x)
        feat_html = f"""<section class="feat"><span class="label">{html.escape(label)}</span>
<h2><a href="{html.escape(feat['url'])}" rel="noopener{' sponsored' if feat['sponsored'] else ' nofollow'}" target="_blank">{html.escape(feat['title'])}</a></h2>
{f'<img class="fi" src="{html.escape(feat["image"])}" alt="" referrerpolicy="no-referrer" onerror="this.remove()">' if feat.get("image") else ""}<p>{html.escape(feat.get('blurb', ''))}</p><small>{html.escape(meta)}</small></section>"""
    groups, cur, body = [], None, []
    for e in events:
        if e["date"] != cur:
            if body:
                groups.append(body)
            cur = e["date"]
            body = [f"<h2 class=\"day\">{html.escape(day_label(date.fromisoformat(cur), today))}</h2>"]
        body.append(card(e, today))
    if body:
        groups.append(body)
    counts = {}
    for e in events:
        counts[region(e["city"])] = counts.get(region(e["city"]), 0) + 1
    order = list(REGIONS) + ["Víðar"]
    pills = "".join(f'<button data-r="{html.escape(r)}">{html.escape(r)} ({counts[r]})</button>' for r in order if r in counts)
    filt = f'<nav class="filt"><button data-r="" class="on">Allt landið ({len(events)})</button>{pills}</nav>' if counts else ""
    listing = "\n".join("\n".join(g) for g in groups) or "<p>Engir viðburðir fundust í bili.</p>"
    page = f"""<!doctype html>
<html lang="is"><head><meta charset="utf-8">
<link rel="icon" href="/favicon.ico" sizes="48x48"><link rel="icon" type="image/png" href="/favicon.png"><link rel="apple-touch-icon" href="/apple-touch-icon.png">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Djammari.is – hvað er um að vera á Íslandi</title>
<meta name="description" content="Tónleikar, leikhús, fjölskylduskemmtun og djamm á Íslandi, á einum stað.">
<style>
body{{background:#14102a;color:#f1ecff;font:17px/1.5 system-ui,sans-serif;max-width:760px;margin:0 auto;padding:1rem}}
header{{border-bottom:3px solid #ff3d9a;margin-bottom:1.2rem}}
h1{{font-size:2.2rem;margin:.4rem 0 0;color:#fff}} header p{{margin:.2rem 0 1rem;color:#b9aee6}}
a{{color:#ffd23f;text-decoration:none}} a:hover{{text-decoration:underline}}
.feat{{background:linear-gradient(135deg,#ff3d9a33,#6a3dff33);border:1px solid #ff3d9a;border-radius:10px;padding:1rem;margin-bottom:1.5rem}}
.feat h2{{margin:.3rem 0}} .label{{font-size:.8rem;text-transform:uppercase;letter-spacing:.08em;color:#ff7ac0}}
.day{{font-size:1.1rem;margin:1.6rem 0 .5rem;color:#ff7ac0;border-bottom:1px solid #3a3162}}
article{{margin:0 0 1rem;display:flex;gap:.8rem;align-items:flex-start}} .bd{{flex:1;min-width:0}} .th{{width:84px;height:84px;flex:none;border-radius:8px;object-fit:cover;background:linear-gradient(135deg,#6a3dff,#ff3d9a);display:flex;align-items:center;justify-content:center;font-size:2rem}} .fi{{width:100%;max-height:260px;object-fit:cover;border-radius:8px;margin:.4rem 0}} article h3{{margin:.1rem 0;font-size:1.1rem}} article p{{margin:.1rem 0}}
.cat{{font-size:.7rem;background:#3a3162;border-radius:99px;padding:.1rem .6rem;color:#d6ccff}}
.filt{{display:flex;flex-wrap:wrap;gap:.4rem;margin:0 0 1rem}}
.filt button{{background:#2a2350;color:#d6ccff;border:1px solid #3a3162;border-radius:99px;padding:.3rem .8rem;font:inherit;font-size:.9rem;cursor:pointer}}
.filt button.on{{background:#ff3d9a;color:#fff;border-color:#ff3d9a}}
small{{color:#9f94d1}} footer{{color:#8479b5;font-size:.8rem;border-top:1px solid #3a3162;padding:1rem 0;margin-top:2rem}}
</style></head><body>
<header><h1>Djammari.is</h1><p>Hvað er um að vera á Íslandi – tónleikar, leikhús, fjölskylduskemmtun og djamm.</p></header>
{feat_html}
{filt}
<main>{listing}</main>
<footer>Upplýsingar eru sóttar af síðum staðanna og geta breyst – staðfestu alltaf hjá skipuleggjanda. Uppfært {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M')} UTC.</footer>
<script>
var bs=document.querySelectorAll(".filt button"),as=document.querySelectorAll("main article"),ds=document.querySelectorAll("main .day");
bs.forEach(function(b){{b.onclick=function(){{var r=b.dataset.r;bs.forEach(function(x){{x.classList.toggle("on",x===b)}});
as.forEach(function(a){{a.hidden=r&&a.dataset.r!==r}});
ds.forEach(function(d){{var n=d.nextElementSibling,v=false;while(n&&n.tagName==="ARTICLE"){{if(!n.hidden)v=true;n=n.nextElementSibling}}d.hidden=!v}});}}}});
</script>
<script data-goatcounter="https://djammari.goatcounter.com/count" async src="//gc.zgo.at/count.js"></script>
</body></html>"""
    SITE.mkdir(exist_ok=True)
    (SITE / "index.html").write_text(page, encoding="utf-8")
    (SITE / "CNAME").write_text("djammari.is\n")
    for f in ("favicon.ico", "favicon.png", "apple-touch-icon.png"):
        shutil.copy(ROOT / "static" / f, SITE / f)


def main():
    EVENTS.parent.mkdir(exist_ok=True)
    today = datetime.now(timezone(timedelta(0))).date()
    events = [e for e in collect(today) if not NOT_FUN.search(e["title"])]
    events = review(events)
    events = add_images(events)
    render(events, today)
    print(f"{len(events)} viðburðir samtals")


if __name__ == "__main__":
    main()
