"""Arc'teryx deal watcher.

Scans the Arc'teryx Outlet (US) and evo.com for Arc'teryx products at or above the
discount threshold in config.json, checks which sizes are in stock, and writes a
self-contained deals.html page you can open in any browser.

Run:  python deal_watcher.py
Only uses the Python standard library.
"""

import html as htmlmod
import json
import re
import sys
import time
import traceback
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
CONFIG_PATH = HERE / "config.json"
STATE_PATH = DATA / "state.json"
DEALS_PATH = DATA / "deals.json"
LOG_PATH = DATA / "scan.log"
PAGE_PATH = HERE / "deals.html"
TEMPLATE_PATH = HERE / "page_template.html"

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")


def log(msg):
    line = f"{datetime.now():%Y-%m-%d %H:%M:%S}  {msg}"
    try:
        print(line)
    except Exception:
        pass  # pythonw has no console
    with LOG_PATH.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def fetch(url, accept="text/html,application/json"):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": accept,
                                               "Accept-Language": "en-US,en;q=0.9"})
    last = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=40) as r:
                return r.read().decode("utf-8", "replace")
        except Exception as e:  # network hiccup: back off and retry
            last = e
            time.sleep(3 * (attempt + 1))
    raise last


def fetch_json(url):
    return json.loads(fetch(url, accept="application/json"))


# ---------------------------------------------------------------- sizes & kinds

def norm_size(s):
    """'L - Tall', 'L-T', 'Large (Long)' -> 'L-TALL'; 'L-R', 'Large (Regular - 32")' -> 'L'."""
    s = (s or "").upper().replace('"', "").replace(" IN", "").strip()
    for word, short in (("EXTRA EXTRA LARGE", "XXL"), ("XX-LARGE", "XXL"), ("EXTRA LARGE", "XL"),
                        ("X-LARGE", "XL"), ("LARGE", "L"), ("MEDIUM", "M"), ("EXTRA SMALL", "XS"),
                        ("SMALL", "S")):
        s = re.sub(rf"^{word}\b", short, s)
    s = re.sub(r"\s*-\s*", "-", s)
    if re.search(r"\b(TALL|LONG)\b|-T$|-L$|\((L|T)\)| (L|T)$", s):
        suffix = "-TALL"
    elif re.search(r"\bSHORT\b|-S$|\(S\)| S$", s):
        suffix = "-SHORT"
    else:
        suffix = ""
    base = re.split(r"[\s/(-]", s)[0]
    base = {"2X": "XXL", "3X": "XXXL"}.get(base, base)
    return base + suffix


# Checked in order; the first pattern that matches wins.
_KIND_RULES = [
    ("other", r"\blaces\b|shoelace|insoles?\b|footbed|\bsocks?\b|\bhat\b|\bcap\b|toque|beanie|bandana|gaiter|headband|\bbag\b|pack\b|packs\b|"
              r"duffle|harness|chalk|belt\b|climbing gear|airbag|wallet|pouch|accessor|binding|\best\b|re:flex"),  # EST / Re:Flex = Burton bindings
    ("gloves", r"glove|mitt"),
    ("footwear", r"footwear|shoe|boot|sandal|step on\b|\bboa\b"),  # Burton boots: "Limelight Step On", "Ruler BOA"
    ("tops", r"short[- ]sleeve|\bss\b|t-shirt|\btee\b"),
    ("pants", r"pant|\bbib|\bshorts?\b|bottom|tight|chino|jogger|legging|liner \d|skirt|skort"),
    ("tops", r"jacket|shell|hood|vest|fleece|\btops?\b|shirt|sweater|parka|anorak|insulat|\bdown\b|"
             r"synthetic|softshell|windbreaker|button|midlayer|mid-layer|base layer|coat|crew|polo|"
             r"henley|zip|dress|jumpsuit|onesie|pullover|cardigan"),
]


# Shoe types, most specific first. Name and store category are checked first, then tags, then the description.
_SHOE_TYPES = [
    ("Ski & snowboard boots", r"ski boots?\b|snowboard boots?|\bstep on\b|touring boots?|\bat boots?\b|alpine boots?|hawx|mach ?1|cochise|hoji|zero g\b|\bsplitboard"),
    ("Slippers", r"slipper|\bmoc\b|moccasin|bootie|hut shoe"),
    ("Sandals & water", r"sandal|deck shoe|drainage|\bslides?\b|flip[- ]?flop|water shoe|amphib|newport|\bclogs?\b|recovery shoe|\boofos\b"),
    ("Climbing & approach", r"approach|climbing shoe|\bkragg|\bkonseal|via ferrata|bouldering"),
    ("Rain & work boots", r"rain boot|deck boot|muck|\bwellies|work boot|safety toe|steel toe|composite toe|alumin(i)?um toe|carbon[- ]fiber toe|\besd\b|legacy|ankle deck|pull[- ]?on"),
    ("Winter & snow boots", r"winter|snow ?boot|apr[eè]s|pac boot|insulated|thinsulate|primaloft|\bwarm\b|cold[- ]weather|-\d+\s?°|\bpowder\b|\bice\b|icebug|snowpack|\bsorel\b|\bbaffin\b|\bkamik\b"),
    ("Trail running", r"trail[- ]?run|trail shoe|\bnorvan|\bvertex\b|\btimp\b|\bolympus|mont blanc|experience wild|\bsuperior\b|\bskyterra|\bamplux|\bspeedgoat|\bperegrine|\blone peak|\bspeedcross|\bsense ride|\bmafate|\btorrent|\bcascadia|\bbushido|\bakasha"),
    ("Running", r"\brun\b|running|runner|fuelcell|metaspeed|adizero|superblast|magic speed|vaporfly|alphafly|zoom fly|deviate|\bvanish\b|\btorin\b|\brivera\b|\bparadigm\b|\broad\b|marathon|racing|\brace\b|clifton|bondi|ghost\b|pegasus|novablast|kayano|\bcloud|gel-|\bglycerin|\bendorphin|\b1080\b|\b880\b|\brebel\b|escalante|\bvia olympus"),
    ("Hiking", r"\bhik|\btrek|backpack|mountaineer|alpine|\bmid\b.*(gtx|gore|wp|waterproof)|(gtx|gore|wp|waterproof).*\bmid\b|\brenegade|\bmoab|\bx ultra|\bquest\b|\bsawtooth|\bbridger|\btargh|\bzodiac|\bcamino|\bnovo\b|trail boot"),
    ("Casual & lifestyle", r"sneaker|lifestyle|casual|chukka|loafer|chelsea|everyday|oxford|derby|\bslip[- ]on|\bboat shoe|\bwalk|\btravel|\bcourt\b|\bskate|\bvans\b|\bboots?\b"),
]


def shoe_type_of(*texts, default=None):
    """Shoe type from the most reliable text first: name/category, then tags, then description."""
    for text in texts:
        text = re.sub(r"<[^>]+>", " ", (text or "").lower())
        if not text.strip():
            continue
        for label, pat in _SHOE_TYPES:
            if re.search(pat, text):
                return label
    return default or "Other shoes"


def kind_of(title, category):
    """Classify by the retailer's category first, then by the product name."""
    title, category = title.lower(), category.lower()
    # Accessories / base layers are too broad to decide by category alone.
    ambiguous = re.search(r"accessor|base layer|long underwear|synthetic|down\b|insulated$", category)
    for text in ((title,) if ambiguous else (category, title)):
        for kind, pat in _KIND_RULES:
            if re.search(pat, text):
                return kind
    return "other"


def watch_hits(cfg, text, gender=None, kind=None, discount=None, colour=None, prefilter=False):
    """Watchlist labels that match. Any argument left as None is not checked.
    prefilter=True skips "require_any" (fabric details aren't known until the product page is read)."""
    text = text.lower()
    colour = (colour or "").lower()
    threshold = cfg.get("_threshold", 40)
    return [w["label"] for w in cfg.get("watchlist", [])
            if (gender is None or w.get("gender") in (None, gender))
            and (kind is None or w.get("kind") in (None, kind))
            and any(k in text for k in w.get("match_any", []))
            and (prefilter or not w.get("require_any") or any(k in text for k in w["require_any"]))
            and not any(k in text for k in w.get("exclude", []))
            and not (colour and any(c in colour for c in w.get("exclude_colours", [])))
            and (discount is None or discount >= w.get("show_from_percent", threshold) - 0.01)]


def make_wanted(cfg, threshold):
    """Is a product worth a closer look? Deals at the threshold, or watchlist items at their own floor."""
    def wanted(price, msrp, text):
        if not price:
            return False
        pct = (1 - price / msrp) * 100 if msrp and msrp > price else 0
        return pct >= threshold - 0.01 or bool(watch_hits(cfg, text, discount=pct, prefilter=True))
    return wanted


def specs_of(description, title="", tags=""):
    """Feature tokens for watchlists: 'spec:gore-tex', 'spec:insulated'.
    Insulation is judged from the product's own name and description only: store tags and
    categories mislabel shells (e.g. "Boarding Insulated Pants" on a shell pant)."""
    desc, title = (description or "").lower(), (title or "").lower()
    out = []
    if re.search(r"gore[- ]?tex", f"{desc} {title} {(tags or '').lower()}"):
        out.append("spec:gore-tex")
    # Named insulation in the description (not "layer it over insulated pieces"), or 'insulated' in the name.
    if re.search(r"\binsulated\b|thermagraph|macai|\bpuff", title) or re.search(
            r"\d+\s?-?\s?g(ram)?s?\b[^.]{0,25}(insulation|primaloft|fill)|primaloft|thinsulate|coreloft|"
            r"heatseeker|warmflight|thermogreen|thermo\s?\d{2,3}\b|peakfill|thermagraph|"
            r"(synthetic|mapped|down) insulation", desc):
        out.append("spec:insulated")
    return " ".join(out)


# Technology chips shown on each card, most important first. (label, pattern) pairs; the first
# GORE-TEX label that matches wins.
_GORE = [("GORE-TEX Pro", r"gore[- ]?tex[^a-z]{0,4}pro\b"), ("GORE-TEX ePE", r"gore[- ]?tex[^a-z]{0,4}epe\b|\bepe membrane"),
         ("GORE-TEX Infinium", r"infinium"), ("Windstopper", r"windstopper"), ("GORE-TEX", r"gore[- ]?tex")]
_MEMBRANES = [("H2No", r"h2no"), ("FUTURELIGHT", r"futurelight"), ("DryVent", r"dryvent"), ("HELLY TECH", r"helly[ -]?tech"),
              ("BD.dry", r"bd\.?dry"), ("Dermizax", r"dermizax"), ("eVent", r"\bevent(®|\s+(fabric|membrane|dvstorm|dvexpedition))"),
              ("Polartec NeoShell", r"neoshell"), ("AscentShell", r"ascentshell"), ("Pertex Shield", r"pertex[^a-z]{0,3}shield"),
              ("Stormshell", r"\bstormshell\b")]
_INSULATION = [("PrimaLoft", r"primaloft"), ("Coreloft", r"coreloft"), ("Thinsulate", r"thinsulate"),
               ("Heatseeker", r"heatseeker"), ("Polartec Alpha", r"polartec[^a-z]{0,3}alpha"), ("Thermagraph", r"thermagraph"),
               ("Down", r"\b\d{3}[- ]?fill|goose down|duck down|\bdown insulation")]


def tech_of(description, title=""):
    """Short technology labels, e.g. ['GORE-TEX Pro', '3L', 'PrimaLoft 60g', 'RECCO']."""
    t = f"{title} {description}".lower()
    t = re.sub(r"<[^>]+>", " ", t).replace("\u00ae", "").replace("®", "").replace("™", "").replace("\u2122", "")
    out = []
    gore = next((lab for lab, pat in _GORE if re.search(pat, t)), None)
    if gore:
        out.append(gore)
    out += [lab for lab, pat in _MEMBRANES if re.search(pat, t)][:1]
    if re.search(r"\b3l\b|3[- ]layer|three[- ]layer", t):
        out.append("3L")
    elif re.search(r"\b2l\b|2[- ]layer|two[- ]layer", t):
        out.append("2L")
    ins = next((lab for lab, pat in _INSULATION if re.search(pat, t)), None)
    grams = (re.search(r"\b(\d{2,3})\s?-?\s?g(ram)?s?\b[^.]{0,25}(insulation|primaloft|fill|coreloft|thinsulate|synthetic)", t)
             or re.search(r"insulation[^.]{0,25}?\b(\d{2,3})\s?-?\s?g(ram)?s?\b", t))
    if ins or grams:
        out.append(" ".join(x for x in (ins or "Insulated", f"{grams.group(1)}g" if grams else "") if x))
    elif re.search(r"\binsulated\b", title.lower()):
        out.append("Insulated")
    if re.search(r"\brecco\b", t):
        out.append("RECCO")
    return out


def gender_of(title, hint=""):
    t = f"{title} {hint}".lower()
    if "women" in t or "womens" in t:
        return "women"
    if "men" in t:
        return "men"
    return "unisex"


# ---------------------------------------------------------------- sources

def scan_arcteryx(cfg, wanted, host, slugs, source, watch_only=False):
    """Arc'teryx sites (outlet or main store). Listing API gives prices; product pages give per-size stock."""
    items = []
    delay = cfg.get("request_delay_seconds", 1.0)
    for slug in slugs:
        offset, listing = 0, []
        while True:
            inp = {"json": {"browserUserId": None, "country": "us", "filters": {}, "language": "en",
                            "limit": 100, "offset": offset, "slug": slug, "sort": "",
                            "url": f"https://{host}/us/en/c/{slug.rstrip('/')}"},
                   "meta": {"values": {"browserUserId": ["undefined"]}}}
            url = (f"https://{host}/api/catalog.getProductListingPage?input="
                   + urllib.parse.quote(json.dumps(inp, separators=(",", ":"))))
            res = fetch_json(url)["result"]["data"]["json"]
            listing += res.get("productList") or []
            pg = res.get("pagination") or {}
            if not pg.get("hasMore"):
                break
            offset += pg.get("limit", 100)
            time.sleep(delay)
        log(f"{source} {slug}: {len(listing)} products listed")

        for lp in listing:
            pr = lp.get("priceRange") or {}
            reg = pr.get("regularPrice")
            low = pr.get("minDiscountPrice") or reg
            lname = lp.get("marketingName") or lp.get("slug", "")
            if not wanted(low, reg, f"{lname} {specs_of('', lname)}"):
                continue
            page_url = f"https://{host}/us/en/shop/{lp['slug']}"
            time.sleep(delay)
            try:
                raw = fetch(page_url)
                nd = json.loads(re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>',
                                          raw, re.S).group(1))
                p = nd["props"]["pageProps"]["product"]
                if isinstance(p, str):
                    p = json.loads(p)
            except Exception as e:
                log(f"  {source} product failed {lp.get('slug')}: {e}")
                continue
            specs = specs_of(json.dumps(p), p.get("name") or "")
            tech = tech_of(json.dumps(p), p.get("name") or "")
            name = p.get("name") or lp.get("marketingName") or ""
            category = p.get("categoryEnglish") or p.get("category") or ""
            gender = {"men": "men", "mens": "men", "women": "women", "womens": "women"}.get(
                (p.get("gender") or "").lower(), gender_of(name, slug))
            sizes = {o["value"]: o["label"] for o in (p.get("sizeOptions") or {}).get("options", [])}
            colours = {c["id"]: c for c in p.get("colourOptions") or []}
            by_colour = {}
            for v in p.get("variants") or []:
                by_colour.setdefault(v.get("colourId"), []).append(v)
            for cid, vs in by_colour.items():
                c = colours.get(cid, {})
                avail = [v for v in vs if (v.get("stockStatus") or "").lower() not in ("outofstock", "")]
                if not avail:
                    continue
                price = min(v.get("discountPrice") or v.get("price") for v in avail)
                msrp = max(v.get("price") or 0 for v in avail)
                img = ((c.get("image") or {}).get("url")
                       or ((c.get("heroImage") or {}).get("image") or {}).get("url") or "")
                items.append({
                    "source": source, "brand": "Arc'teryx",
                    "id": f"{'outlet' if host.startswith('outlet') else 'arcteryx'}:{p.get('id')}:{cid}",
                    "watch_only": watch_only, "specs": specs, "tech": tech,
                    "name": name, "colour": c.get("label", ""), "gender": gender,
                    "category": category, "url": page_url, "image": img,
                    "msrp": msrp, "price": price,
                    "sizes": [sizes.get(v.get("sizeId"), "?") for v in avail
                              if (v.get("discountPrice") or v.get("price")) <= price + 0.01]
                             or [sizes.get(v.get("sizeId"), "?") for v in avail],
                    "all_sizes_in_stock": [sizes.get(v.get("sizeId"), "?") for v in avail],
                })
    return items


def scan_evo(cfg, wanted, collection="arc-teryx", watch_only=False):
    """evo.com runs on Shopify: the collection feed has every variant's price and stock."""
    return scan_shopify_feed(cfg, wanted, "https://www.evo.com", f"/collections/{collection}/products.json",
                             "evo", watch_only, strip_prefix="Arc'teryx" if collection == "arc-teryx" else None)


def scan_catalog_stores(cfg, wanted):
    """Whole-catalog scans of other Shopify stores (config "catalog_stores"), a few at a time."""
    import concurrent.futures as cf
    stores = cfg.get("catalog_stores", [])
    items = []

    def one(s):
        try:
            return scan_shopify_feed(cfg, wanted, s["base_url"].rstrip("/"), "/products.json",
                                     s["store"], watch_only=s.get("watch_only", True),
                                     footwear_store=s.get("footwear_only", False),
                                     default_shoe=s.get("default_shoe_type"))
        except Exception as e:  # one store failing shouldn't sink the rest
            log(f"{s['store']} FAILED: {e}")
            return []
    with cf.ThreadPoolExecutor(max_workers=6) as ex:
        for got in ex.map(one, stores):
            items += got
    return items


def scan_shopify_feed(cfg, wanted, base, path, store, watch_only=False, strip_prefix=None, footwear_store=False,
                      default_shoe=None):
    """Any Shopify products.json feed: every variant's price and stock."""
    items, products = [], []
    for page in range(1, 101):
        ps = fetch_json(f"{base}{path}?limit=250&page={page}")["products"]
        if not ps:
            break
        products += ps
        time.sleep(cfg.get("request_delay_seconds", 1.0))
    log(f"{store} {path}: {len(products)} products listed")
    for p in products:
        tags = p.get("tags") or []
        tags = " ".join(tags) if isinstance(tags, list) else str(tags)
        specs = specs_of(p.get('body_html', ''), p['title'], tags)
        tech = tech_of(p.get('body_html', ''), p['title'])
        opts = [o["name"].lower() for o in p.get("options") or []]
        ci = next((i + 1 for i, o in enumerate(opts) if o in ("color", "colour")), None)
        si = next((i + 1 for i, o in enumerate(opts) if "size" in o), None)
        extra = [i + 1 for i in range(len(opts)) if i + 1 not in (ci, si)]
        imgs = {i["id"]: i["src"] for i in p.get("images") or []}
        default_img = (p.get("images") or [{}])[0].get("src", "")
        by_colour = {}
        for v in p.get("variants") or []:
            if not v.get("available"):
                continue
            price = float(v["price"])
            msrp = max(float(v.get("compare_at_price") or 0), price)
            if not wanted(price, msrp, f"{p['title']} {p.get('product_type', '')} {specs}"):
                continue
            colour = v.get(f"option{ci}") if ci else ""
            by_colour.setdefault(colour, []).append(v)
        for colour, vs in by_colour.items():
            price = min(float(v["price"]) for v in vs)
            msrp = max(max(float(v.get("compare_at_price") or 0), float(v["price"])) for v in vs)
            img = next((imgs.get(v.get("image_id")) for v in vs if v.get("image_id") in imgs), None) \
                or (vs[0].get("featured_image") or {}).get("src") or default_img
            name = re.sub(rf"^{re.escape(strip_prefix)}\s+", "", p["title"]) if strip_prefix else p["title"]
            gender = gender_of(p["title"])
            if gender == "unisex":
                gender = gender_of("", tags) if re.search(r"(?i)\bwomen|\bmen", tags) else "unisex"

            def label(v):
                s = v.get(f"option{si}") if si else "One size"
                return s + (f" ({', '.join(v.get(f'option{i}') or '' for i in extra)})" if extra else "")
            items.append({
                "source": store, "brand": p.get("vendor") or "", "id": f"{store.lower()}:{p['id']}:{colour}",
                "watch_only": watch_only, "specs": specs, "tech": tech, "footwear_store": footwear_store,
                "shoe_type": shoe_type_of(f"{p['title']} {p.get('product_type', '')}", tags, p.get("body_html", ""),
                                          default=default_shoe),
                "name": name, "colour": colour or "", "gender": gender,
                "category": p.get("product_type", ""),
                "url": f"{base}/products/{p['handle']}", "image": img,
                "msrp": msrp, "price": price,
                "sizes": [label(v) for v in vs if float(v["price"]) <= price + 0.01],
                "all_sizes_in_stock": [label(v) for v in vs],
            })
    return items


def scan_store_searches(cfg, wanted):
    """Keyword searches on any Shopify store (config "store_searches"), e.g. Black Diamond Recon pants."""
    items = []
    delay = cfg.get("request_delay_seconds", 1.0)
    for s in cfg.get("store_searches", []):
        base, store = s["base_url"].rstrip("/"), s["store"]
        must = [w.lower() for w in s.get("title_must_include", [])]
        handles = {}
        for q in s["queries"]:
            u = (f"{base}/search/suggest.json?q={urllib.parse.quote(q)}"
                 "&resources%5Btype%5D=product&resources%5Blimit%5D=10")
            for p in fetch_json(u)["resources"]["results"]["products"]:
                if all(w in p["title"].lower() for w in must):
                    handles[p["handle"]] = p["title"]
            time.sleep(delay)
        log(f"{store} search: {len(handles)} matching products")
        for handle in handles:
            time.sleep(delay)
            try:
                prod = fetch_json(f"{base}/products/{handle}.js")
            except Exception as e:
                log(f"  {store} product failed {handle}: {e}")
                continue
            opts = [(o["name"] if isinstance(o, dict) else o).lower() for o in prod.get("options") or []]
            ci = opts.index("color") if "color" in opts else (opts.index("colour") if "colour" in opts else None)
            si = opts.index("size") if "size" in opts else None
            text = f"{prod['title']} {prod.get('type', '')}"
            specs = specs_of(prod.get('description', ''), prod['title'], ' '.join(prod.get('tags') or []))
            tech = tech_of(prod.get('description', ''), prod['title'])
            by_colour = {}
            for v in prod.get("variants") or []:
                if not v.get("available"):
                    continue
                price = v["price"] / 100
                msrp = (v.get("compare_at_price") or v["price"]) / 100
                if not wanted(price, msrp, f"{text} {specs}"):
                    continue
                by_colour.setdefault(v["options"][ci] if ci is not None else "", []).append(v)
            img = prod.get("featured_image") or ""
            if img.startswith("//"):
                img = "https:" + img
            for colour, vs in by_colour.items():
                if any(c in colour.lower() for c in s.get("exclude_colours", [])):
                    continue
                price = min(v["price"] for v in vs) / 100
                msrp = max((v.get("compare_at_price") or v["price"]) for v in vs) / 100
                vimg = next(((v.get("featured_image") or {}).get("src") for v in vs if v.get("featured_image")), None)
                if vimg and vimg.startswith("//"):
                    vimg = "https:" + vimg
                # Extra options such as inseam are shown with the size: 'Large (Regular - 32")'.
                extra = [i for i in range(len(opts)) if i not in (ci, si)]
                sizes = [(v["options"][si] if si is not None else "One size")
                         + (f" ({', '.join(v['options'][i] for i in extra)})" if extra else "") for v in vs]
                items.append({
                    "source": store, "feed": "Store searches", "brand": prod.get("vendor") or "",
                    # Shopify product ids match the evo feeds' ids, so duplicates collapse.
                    "id": f"{store.lower()}:{prod['id']}:{colour}",
                    "watch_only": bool(s.get("watch_only")), "specs": specs, "tech": tech,
                    "name": re.sub(r"^(Black Diamond)\s+", "", prod["title"]), "colour": colour,
                    "gender": gender_of(prod["title"]), "category": prod.get("type", ""),
                    "url": f"{base}/products/{handle}", "image": vimg or img,
                    "msrp": msrp, "price": price,
                    "sizes": [sz for v, sz in zip(vs, sizes) if v["price"] / 100 <= price + 0.01],
                    "all_sizes_in_stock": sizes,
                })
    return items


SOURCES = {
    "Arc'teryx Outlet": lambda cfg, w: scan_arcteryx(cfg, w, "outlet.arcteryx.com", ["mens/", "womens/"],
                                                     "Arc'teryx Outlet"),
    # Main store: its sale items (e.g. Black Friday) plus watchlist items at full price.
    "Arc'teryx": lambda cfg, w: scan_arcteryx(cfg, w, "arcteryx.com", ["mens/", "womens/"], "Arc'teryx",
                                              watch_only=True),
    "evo": lambda cfg, w: scan_evo(cfg, w, "arc-teryx"),
    # Every brand of men's snow pants on evo, kept only when a watchlist entry matches.
    "evo snow pants": lambda cfg, w: scan_evo(cfg, w, "mens-ski-pants", watch_only=True),
    "Store searches": scan_store_searches,
    "Other stores": scan_catalog_stores,
}


# ---------------------------------------------------------------- enrich & save

def brand_key(s):
    """"Arc'teryx" / "Arcteryx" / "Norrøna" -> "arcteryx" / "norrona"."""
    import unicodedata
    s = unicodedata.normalize("NFKD", s or "").replace("ø", "o").replace("Ø", "o")
    return re.sub(r"[^a-z0-9]", "", s.encode("ascii", "ignore").decode().lower())


def tier_of(brand, name, cfg):
    """Brand tier from config "brand_tiers" ("S", "A", ...); "other" when the brand isn't listed.
    Falls back to the product name when the store doesn't say who makes it."""
    key, name_key = brand_key(brand), brand_key(name)
    for tier, brands in cfg.get("brand_tiers", {}).items():
        for b in brands:
            bk = brand_key(b)
            # "Strafe Outerwear", "Spyder - Past Season" and "Arcteryx" all start with the brand key.
            # Short keys must match exactly, so "Rab" doesn't claim "Rabbit".
            prefix_ok = len(bk) >= 5
            if (key and (key == bk or (prefix_ok and key.startswith(bk)))) or \
                    (not key and name_key.startswith(bk)):
                return tier
    return "other"


def canonical_brand(brand, cfg):
    """Tidy brand name for display: "NORRONA" -> "Norrøna", "Strafe Outerwear" -> "Strafe"."""
    key = brand_key(brand)
    for brands in cfg.get("brand_tiers", {}).values():
        for b in brands:
            bk = brand_key(b)
            if key and (key == bk or (len(bk) >= 5 and key.startswith(bk))):
                return b
    return re.sub(r"\s*-\s*past season$", "", (brand or "").strip(), flags=re.I) or ""


def enrich(item, cfg, state, now_iso, prev_scan):
    item["discount"] = round((1 - item["price"] / item["msrp"]) * 100) if item["msrp"] else 0
    item["kind"] = kind_of(item["name"], item["category"])
    item["tier"] = tier_of(item.get("brand", ""), item["name"], cfg)
    # Brand shoe stores often leave the category blank: anything that isn't clearly an accessory is a shoe.
    if item.get("footwear_store") and item["kind"] == "other" and not re.search(
            _KIND_RULES[0][1] + r"|glove|mitt|gift card|\blaces\b|shoelace|insoles?\b|footbed|sock", item["name"].lower()):
        item["kind"] = "footwear"
    if item["kind"] == "footwear":
        item["shoe_type"] = item.get("shoe_type") or shoe_type_of(f"{item['name']} {item['category']}")
    else:
        item.pop("shoe_type", None)
    item["brand_display"] = canonical_brand(item.get("brand", ""), cfg)
    g = item["gender"] if item["gender"] in ("men", "women") else None
    rules = cfg["sizes"].get(g or "men", {})
    wanted = [norm_size(s) for s in rules.get(item["kind"], [])]
    preferred = [norm_size(s) for s in rules.get(f"{item['kind']}_preferred", [])]
    stock = item.get("all_sizes_in_stock") or item["sizes"]
    if item["kind"] in ("other", "footwear") or not wanted:
        item["my_sizes"] = []
        item["size_status"] = "any"  # no size rule set for this kind/gender
    else:
        item["my_sizes"] = [s for s in stock if norm_size(s) in wanted]
        item["size_status"] = "match" if item["my_sizes"] else "none"
    item["preferred_fit"] = any(norm_size(s) in preferred for s in item["my_sizes"])
    if g is None:  # unisex: match against either set
        item["size_status"] = "any"

    item["watch"] = watch_hits(cfg, f"{item['name']} {item['category']} {item.get('specs', '')}",
                               item["gender"], item["kind"], item["discount"], item["colour"])
    item["below_threshold"] = item["discount"] < cfg["_threshold"]

    st = state.get(item["id"])
    if st is None:
        st = {"first_seen": now_iso, "lowest_price": item["price"], "last_price": item["price"]}
        item["is_new"] = prev_scan is not None  # don't flag everything on the very first scan
    else:
        item["is_new"] = st["first_seen"] == now_iso or (prev_scan and st["first_seen"] > prev_scan)
    item["price_drop"] = bool(st.get("last_price") and item["price"] < st["last_price"] - 0.01)
    item["previous_price"] = st.get("last_price")
    st["lowest_price"] = min(st.get("lowest_price", item["price"]), item["price"])
    st["last_price"] = item["price"]
    st["last_seen"] = now_iso
    item["first_seen"] = st["first_seen"]
    item["lowest_price"] = st["lowest_price"]
    state[item["id"]] = st
    return item


def load_json(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def write_page(payload):
    tpl = TEMPLATE_PATH.read_text(encoding="utf-8")
    blob = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    PAGE_PATH.write_text(tpl.replace("/*__DATA__*/null", blob).replace("/*__LOGOS__*/{}", logos_json()), encoding="utf-8")


def logos_json():
    """Brand logos from logos/ and material logos from logos/tech/ (see fetch_logos.py), embedded so the page works offline.
    Keys: "arcteryx", "norrona", ... and "tech/goretex", "tech/primaloft", ..."""
    import base64
    out = {}
    for folder, prefix in ((HERE / "logos", ""), (HERE / "logos" / "tech", "tech/")):
        if not folder.is_dir():
            continue
        for p in sorted(folder.iterdir()):
            if p.is_file() and p.suffix.lower() in (".png", ".jpg", ".jpeg", ".ico", ".svg"):
                mime = {".png": "image/png", ".svg": "image/svg+xml", ".ico": "image/x-icon"}.get(p.suffix.lower(), "image/jpeg")
                out[prefix + p.stem] = f"data:{mime};base64," + base64.b64encode(p.read_bytes()).decode()
    return json.dumps(out)


# ---------------------------------------------------------------- community deals (Slickdeals RSS)

_STORE_NAMES = {"rei.com": "REI", "amazon.com": "Amazon", "backcountry.com": "Backcountry", "sierra.com": "Sierra",
                "steepandcheap.com": "Steep & Cheap", "patagonia.com": "Patagonia", "arcteryx.com": "Arc'teryx",
                "evo.com": "evo", "moosejaw.com": "Moosejaw", "nordstromrack.com": "Nordstrom Rack",
                "nordstrom.com": "Nordstrom", "dickssportinggoods.com": "Dick's", "costco.com": "Costco",
                "woot.com": "Woot", "zappos.com": "Zappos", "6pm.com": "6pm", "proozy.com": "Proozy",
                "sportsbasement.com": "Sports Basement", "campsaver.com": "CampSaver", "mammut.com": "Mammut",
                "norrona.com": "Norrøna", "huckberry.com": "Huckberry", "ebay.com": "eBay", "walmart.com": "Walmart"}


_NOT_MEN = re.compile(r"\bwomen|\bwmn|\bwomans|^w\s|\bkid|\byouth|\bjunior|\bjr\b|\bgirl|\bboy", re.I)


def _size_is(value, size):
    """Does a variant option like 'US 11', '11.0', '11 D', 'M 11' mean this size?"""
    v = re.sub(r"\s+", " ", str(value).strip().lower())
    return bool(re.fullmatch(r"(?:us |m |men'?s |size )?" + re.escape(size) + r"(?:\.0)?(?: ?(?:us|m|d|medium|regular|\(d\)|\(m\)))?", v))


def scan_tracked(cfg):
    """Price-check specific products (config "tracked_products") in one size at every readable store."""
    import concurrent.futures as cf
    tp = cfg.get("tracked_products") or {}
    if not tp.get("items"):
        return []
    stores = [(s["store"], s["base_url"].rstrip("/")) for s in cfg.get("catalog_stores", []) + tp.get("extra_stores", [])]
    stores = list(dict((b, (n, b)) for n, b in stores).values())
    hist_path = DATA / "tracked_history.json"
    hist = load_json(hist_path, {})
    today = datetime.now(timezone.utc).date().isoformat()

    def one_store(args):
        t, (store, base) = args
        rows, seen = [], set()
        for q in t["search"]:
            try:
                d = fetch_json(f"{base}/search/suggest.json?q={urllib.parse.quote(q)}"
                               "&resources%5Btype%5D=product&resources%5Blimit%5D=10")
            except Exception:
                return rows
            for p in d["resources"]["results"]["products"]:
                title = p["title"]
                if p["handle"] in seen or not all(w in title.lower() for w in t["title_all"]):
                    continue
                if t.get("gender") == "men" and _NOT_MEN.search(title):
                    continue
                seen.add(p["handle"])
                try:
                    prod = fetch_json(f"{base}/products/{p['handle']}.js")
                except Exception:
                    continue
                vs = prod.get("variants") or []
                in_size = [v for v in vs if v.get("available") and any(_size_is(o, t["size"]) for o in v.get("options") or [])]
                any_stock = [v for v in vs if v.get("available")]
                pick = in_size or any_stock or vs
                if not pick:
                    continue
                v = min(pick, key=lambda v: v["price"])
                price = v["price"] / 100
                msrp = max((x.get("compare_at_price") or x["price"]) for x in pick) / 100
                img = prod.get("featured_image") or ""
                rows.append({"store": store, "title": prod["title"], "url": f"{base}/products/{p['handle']}",
                             "price": price, "msrp": max(msrp, price),
                             "discount": round((1 - price / msrp) * 100) if msrp > price else 0,
                             "in_size": bool(in_size), "in_stock": bool(any_stock),
                             "colour": " / ".join(o for o in (v.get("options") or []) if not re.match(r"(?i)(us |m |size )?\d", str(o))),
                             "image": ("https:" + img) if img.startswith("//") else img})
        return rows

    out = []
    for t in tp["items"]:
        with cf.ThreadPoolExecutor(8) as ex:
            rows = [r for rs in ex.map(one_store, [(t, s) for s in stores]) for r in rs]
        rows.sort(key=lambda r: (not r["in_size"], not r["in_stock"], r["price"]))
        best = next((r for r in rows if r["in_size"]), None)
        h = hist.setdefault(t["label"], [])
        if best:
            h[:] = [x for x in h if x["date"] != today] + [{"date": today, "price": best["price"], "store": best["store"]}]
            del h[:-120]
        low = min(h, key=lambda x: x["price"]) if h else None
        out.append({"label": t["label"], "brand": t.get("brand", ""), "gender": t.get("gender"), "size": t["size"],
                    "rows": rows, "best": best, "lowest_seen": low, "history": h[-30:], "manual": t.get("manual", [])})
        log(f"Tracked {t['label']}: {len(rows)} listings, best in size {best['price'] if best else '-'}")
    hist_path.write_text(json.dumps(hist, indent=1), encoding="utf-8")
    return out


def scan_community(cfg):
    """Deals people posted on Slickdeals (public RSS search feeds). Covers stores we can't scan, like REI and Sierra."""
    import email.utils
    import html as htmlmod
    feeds = cfg.get("community_feeds") or {}
    if not feeds.get("enabled", True):
        return []
    max_age = timedelta(days=feeds.get("max_age_days", 14))
    now = datetime.now(timezone.utc)
    out = {}
    for q in feeds.get("queries", []):
        url = ("https://slickdeals.net/newsearch.php?searcharea=deals&searchin=first&rss=1&q="
               + urllib.parse.quote(q["q"]))
        try:
            xml = fetch(url, accept="application/rss+xml,application/xml,text/xml")
        except Exception as e:
            log(f"Slickdeals '{q['q']}' FAILED: {e}")
            continue
        n = 0
        for block in re.findall(r"<item>(.*?)</item>", xml, re.S):
            def tag(name):
                m = re.search(rf"<{name}>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</{name}>", block, re.S)
                return htmlmod.unescape(m.group(1).strip()) if m else ""
            title, link = tag("title"), tag("link")
            if not title or not all(re.search(p, title, re.I) for p in q.get("must", [])):
                continue
            if any(re.search(p, title, re.I) for p in feeds.get("exclude", [])):
                continue
            try:
                when = email.utils.parsedate_to_datetime(tag("pubDate"))
            except Exception:
                when = now
            if now - when > max_age:
                continue
            content = tag("content:encoded")
            site = re.search(r'data-product-exitWebsite="([^"]+)"', content)
            site = site.group(1).lower().removeprefix("www.") if site else ""
            store = _STORE_NAMES.get(site) or (re.match(r"\s*([A-Z][\w&'.\- ]{1,30}?) \[", tag("description")) or [None, ""])[1] or site
            img = re.search(r'<img src="([^"]+)"', content)
            score = re.search(r"Thumb Score:\s*([+-]?\d+)", content)
            price = re.search(r"\$\s?(\d[\d,]*(?:\.\d\d)?)", title)
            tid = re.search(r"/f/(\d+)", link)
            key = "sd:" + (tid.group(1) if tid else link)
            low = title.lower()
            out.setdefault(key, {
                "id": key, "title": title, "url": link.split("?")[0], "store": store, "site": site,
                "price": float(price.group(1).replace(",", "")) if price else None,
                "image": img.group(1) if img else "", "score": int(score.group(1)) if score else 0,
                "posted": when.isoformat(), "query": q["q"],
                "gender": "women" if re.search(r"\bwomen'?s\b", low) else "men" if re.search(r"\bmen'?s\b", low) else "",
            })
            n += 1
        log(f"Slickdeals '{q['q']}': {n} recent deals")
        time.sleep(cfg.get("request_delay_seconds", 1.0))
    return sorted(out.values(), key=lambda d: d["posted"], reverse=True)


def main():
    DATA.mkdir(exist_ok=True)
    cfg = load_json(CONFIG_PATH, None)
    if cfg is None:
        log("config.json missing or invalid")
        return 1
    threshold = float(cfg.get("min_discount_percent", 40))
    cfg["_threshold"] = threshold
    # Deals are collected down to "collect_from_percent" so the page can filter at 20%/30%;
    # "min_discount_percent" is still what counts as a really good deal (the page's default).
    collect = min(threshold, float(cfg.get("collect_from_percent", threshold)))
    wanted = make_wanted(cfg, collect)
    state = load_json(STATE_PATH, {"items": {}, "last_scan": None})
    prev = load_json(DEALS_PATH, {"items": []})
    now_iso = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
    log(f"scan start (threshold {threshold:.0f}%)")

    all_items, sources = [], []
    for name, fn in SOURCES.items():
        t0 = time.time()
        try:
            got = fn(cfg, wanted)
            for i in got:
                i.setdefault("feed", name)
            sources.append({"name": name, "ok": True, "seconds": round(time.time() - t0)})
            all_items += got
        except Exception as e:
            log(f"{name} FAILED: {e}\n{traceback.format_exc()}")
            stale = [dict(i, stale=True) for i in prev.get("items", [])
                     if i.get("feed", i.get("source")) == name]
            sources.append({"name": name, "ok": False, "count": len(stale), "error": str(e)[:200]})
            all_items += stale

    unique = {}
    for i in all_items:  # the same evo product can come from two feeds; keep the first
        unique.setdefault(i["id"], i)
    items = [enrich(i, cfg, state["items"], now_iso, state.get("last_scan")) for i in unique.values()]
    # Keep watchlist items, plus anything at the collect floor or better; watch-only feeds
    # only contribute S- and A-tier brands.
    # Shoe stores keep only shoes (every brand); other watch-only stores also keep footwear brands' shoes.
    shoe_brands = {brand_key(b) for b in cfg.get("footwear_brands", [])}

    # Brands left out entirely (config "exclude_brands"), matched on the start of the brand name:
    # "Jones" drops Jones, Jones Snowboards and Jones New York.
    excluded = [brand_key(b) for b in cfg.get("exclude_brands", [])]

    def keep(i):
        if any(brand_key(i.get("brand", "")).startswith(x) for x in excluded):
            return False
        if i["watch"]:
            return True
        if i["discount"] < collect - 0.01:
            return False
        if i.get("footwear_store"):
            return i["kind"] == "footwear"
        return (not i.get("watch_only") or i["tier"] in ("S", "A")
                or (i["kind"] == "footwear" and brand_key(i.get("brand", "")) in shoe_brands))
    items = [i for i in items if keep(i)]
    items.sort(key=lambda i: (-i["discount"], i["price"]))
    for s in sources:
        if s["ok"]:
            mine = [i for i in items if i.get("feed", i["source"]) == s["name"]]
            s["count"] = sum(1 for i in mine if not i["below_threshold"])
            s["watching"] = sum(1 for i in mine if i["watch"])
    state["last_scan"] = now_iso
    payload = {"generated": now_iso, "threshold": threshold, "collect_from": collect,
               "sources": sources, "items": items,
               "brand_tiers": cfg.get("brand_tiers", {}),
               "default_brand_tier": cfg.get("default_brand_tier", "S"),
               "watchlist": [w["label"] for w in cfg.get("watchlist", [])]}
    try:
        payload["community"] = scan_community(cfg)
    except Exception as e:  # never let the extra feed break the main page
        log(f"Slickdeals FAILED: {e}")
        payload["community"] = []
    try:
        payload["tracked"] = scan_tracked(cfg)
    except Exception as e:
        log(f"Tracked products FAILED: {e}")
        payload["tracked"] = prev.get("tracked", [])
    STATE_PATH.write_text(json.dumps(state, indent=1), encoding="utf-8")
    DEALS_PATH.write_text(json.dumps(payload, indent=1, ensure_ascii=False), encoding="utf-8")
    write_page(payload)
    deals = [i for i in items if not i["below_threshold"]]
    men_fit = sum(1 for i in deals if i["size_status"] == "match")
    log(f"scan done: {len(deals)} deals, {men_fit} confirmed in men's sizes, "
        f"{sum(1 for i in items if i['watch'])} watchlist items (incl. closest) -> {PAGE_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
