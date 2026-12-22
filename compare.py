"""Finds the same product at different shops.

The page shows one card per product with every shop's price, so the scanner has to know that "Patagonia Men's Nano Puff®
Hoody", "M's Nano Puff Hoody - Past Season" and "Nano Puff Hoody (84222)" are one thing. Listings are matched by the
maker's own numbers where shops publish them (barcodes, Patagonia and The North Face style numbers), otherwise by a
tidied name. Knowing what every shop charges also shows two things a single shop never says:
  - its usual price, when several shops agree on one, which exposes overstated "original" prices;
  - sales a shop doesn't mark as sales, because its price is far below what everyone else charges.

A "row" is one product at one shop, on sale or not: a dict made by row(). Only uses the Python standard library.
"""

import collections
import hashlib
import html
import re
import unicodedata

# ---------------------------------------------------------------- names

_WORDS = {
    "jkt": "jacket", "jckt": "jacket", "jackets": "jacket", "hoodie": "hoody", "hooded": "hoody", "hoodies": "hoody",
    "hdy": "hoody", "tee": "tshirt", "tees": "tshirt", "tshirts": "tshirt", "pants": "pant", "pnt": "pant",
    "pnts": "pant", "shorts": "short", "shoes": "shoe", "boots": "boot", "gloves": "glove", "mittens": "mitt",
    "mitten": "mitt", "mitts": "mitt", "mits": "mitt", "bibs": "bib", "socks": "sock", "gtx": "goretex",
    "wp": "waterproof", "wtrprf": "waterproof", "wtpf": "waterproof", "sandals": "sandal", "slippers": "slipper",
    "helmets": "helmet", "goggles": "goggle", "tights": "tight", "leggings": "tight", "legging": "tight",
    "ls": "longsleeve", "ss": "shortsleeve", "po": "pullover", "bindings": "binding", "skis": "ski", "packs": "pack",
    "poles": "pole", "fz": "fullzip", "hz": "halfzip", "qz": "quarterzip", "sneakers": "shoe", "sneaker": "shoe",
    "bottoms": "bottom", "bttms": "bottom", "joggers": "jogger", "crewneck": "crew", "lw": "lightweight",
    "mw": "midweight", "ltweight": "lightweight", "insul": "insulated", "ins": "insulated", "synch": "synchilla",
    "caps": "cap", "hats": "hat", "beanies": "beanie", "vests": "vest", "shirts": "shirt", "sweaters": "sweater",
    "tanks": "tank", "bras": "bra", "slides": "slide", "clogs": "clog", "skins": "skin", "bags": "bag", "wmn": "",
    "gore": "goretex", "backpack": "pack", "backpacks": "pack", "sweatshirts": "sweatshirt", "trousers": "pant", "overalls": "overall",
}
# Words that say nothing about which product it is.
_DROP = set("the and with w in of for a an new mens men womens women wmns wms wmn unisex adult adults ladies past prior "
            "season seasons closeout clearance sale final outlet discontinued special tm m fall winter spring summer "
            "fa sp all gender genders by style previous version updated model xxb".split())
_AGE = set("kids kid youth boys boy girls girl toddler toddlers infant infants baby babies junior juniors jr child "
           "children childrens".split())
# Words for a kind of thing. Two names whose kinds don't overlap ("Vest", "Jacket") are never the same product.
_TYPES = set("jacket vest pant short bib hoody tshirt shirt crew bra tank tight glove mitt beanie hat cap sock boot shoe "
             "sandal slipper clog slide mule dress skirt skort parka coat bottom jogger belt pack duffel tote sling "
             "helmet goggle binding ski snowboard pole tent bag pad stove quilt headlamp harness rope skin shovel probe "
             "cardigan polo sweater sweatshirt henley headband gaiter balaclava scarf visor blanket pillow poncho "
             "bikini onesie romper bunting bucket wader".split())
# On their own these name no particular product ("Logo Tee", "Insulated Jacket").
_GENERIC = _TYPES | set("longsleeve shortsleeve fullzip halfzip quarterzip pullover fleece down insulated shell goretex "
                        "waterproof lightweight midweight heavyweight expedition warm wool merino cotton logo classic "
                        "essential basic hiking running trail winter snow rain regular slim relaxed fit high low mid "
                        "print graphic stretch knit cashmere v neck vneck crew big small large wide trucker trucker "
                        "goggles bottom top tops base layer baselayer liner wind".split())


# What a thing is for, which some shops add and others leave out: "Bondi 8 Running Shoes", "Savor Snow Helmet".
_FOR_SNOW = set("ski snowboard snow snowboarding skiing".split())
_FOR_SHOES = _FOR_SNOW | set("shoe lifestyle casual walking athletic fashion running road racing training trainer hiking "
                             "everyday performance skate skateboarding tennis gym".split())
_FOR_PACKS = {"pack", "backpacking", "internal", "frame"}  # "Amber 44", "Women's Amber 44 Backpacking Pack"
# These can be left out too, but may also name another version ("Moab 3", "Moab 3 Waterproof"), so the price has to agree.
_MAYBE_LEFT_OUT = set("boot fleece insulated shell waterproof goretex pullover down wool merino stretch softshell warm winter rain "
                      "mips windproof lightweight 2l 2.5l 3l ak sandal".split())


def plain(s):
    """Lower case, no accents or trademark signs."""
    s = re.sub(r"[®™©°]", " ", html.unescape(s or "")).replace("’", "'").replace("ø", "o").replace("Ø", "o")
    return unicodedata.normalize("NFKD", s).replace("\u2044", "/").encode("ascii", "ignore").decode().lower()  # "¼" -> "1/4"


# "2025", "24/25", "F24", "SP'25": the season a product is from.
_SEASON = re.compile(r"\b(?:20)?2\d\s?[/-]\s?(?:20)?2\d\b|\b20[12]\d\b|\b(?:fa|sp|f|s|w|fw|ss|aw)\s?'?2\d\b|'2\d\b")


def name_words(name, brand="", vocab=()):
    """The words that identify a product, spelled one way: "Men's Nano Puff® Hoody - Past Season" -> {nano, puff, hoody}."""
    if brand:  # "Gregory - Amber 68" is no Gregory in the colour Amber
        name = re.sub(rf"^\s*{re.escape(brand)}\s*[-–—:|]\s*(?=\S)", "", name, flags=re.I)
    return _words_of(split_colour(name, vocab)[0], brand) or _words_of(name, brand)


def _words_of(name, brand):
    n = re.split(r"\s+(?:\||--)\s+", plain(name))[0]
    n = re.sub(r"\s+'s\b", "'s", n.replace("[ak]", " ak "))  # "Women 's", and Burton's [ak] line
    n = re.sub(r"\((gs|ps|td)\)", r" \1 ", n)  # shoes for grade school, preschool and toddlers have prices of their own
    n = re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", n)
    n = re.sub(r"(?<!\d)\.(?=\d)", "0.", n)  # a ".5" cam isn't a "5"
    n = re.sub(r"\s+[-,]\s+(?:reg(?:ular)?|short|long|tall|petite|wide|narrow)\s*$", " ", n)  # leg lengths and widths
    n = re.sub(r"gore[\s-]*tex", "goretex", n)
    n = re.sub(r"\bt[\s-]?shirts?\b", "tshirt", n)
    n = re.sub(r"\bl/s\b|\blong[\s-]*sleeved?\b", "longsleeve", n)
    n = re.sub(r"\bs/s\b|\bshort[\s-]*sleeved?\b", "shortsleeve", n)
    n = re.sub(r"\bp/o\b", "pullover", n)
    n = re.sub(r"(?:\b1/2|\bhalf)[\s-]*zip", "halfzip", n)
    n = re.sub(r"(?:\b1/4|\bquarter)[\s-]*zip", "quarterzip", n)
    n = re.sub(r"\bfull[\s-]*zip", "fullzip", n)
    n = re.sub(r"\bmid[\s-]*(?:weight|wieght)\b", "midweight", n)
    n = re.sub(r"\blight[\s-]*weight\b", "lightweight", n)
    n = re.sub(r"\bcap(?=\s+(?:mw|lw|midweight|lightweight|cool|air|thermal)\b)", "capilene", n)  # Patagonia's short form
    n = re.sub(r"\bsnap-t\b", "snapt", n)
    n = re.sub(r"\bstep on\b", "stepon", n)
    n = _SEASON.sub(" ", n)
    n = re.sub(r"\b(?:men|women|kid|boy|girl|wmn)'?s?'?(?=\s|$|-)|\b[mw]'s\b", " ", n)
    n = re.sub(r"(\d)\s*(?:\"|''|in\b|inch(?:es)?\b)", r"\1in", n)
    n = re.sub(r"(\d)\s*l(?:iters?|itres?)?\b", r"\1l", n)
    n = re.sub(r"\bv?(\d)\.0\b", r"\1", n)
    n = re.sub(r"(\d)\s?-\s?([a-z])\b", r"\1\2", n)  # "Astro 300-R" is the rechargeable one, not an "Astro 300"
    words = {_WORDS.get(w, w) for w in (x.strip(".") for x in re.sub(r"[^a-z0-9.]+", " ", n).split())}
    maker = set(re.sub(r"[^a-z0-9]+", " ", plain(brand)).split()) | {re.sub(r"[^a-z0-9]", "", plain(brand))}
    return frozenset(w for w in words if w and w not in _DROP and w not in _AGE and w not in maker)


def says_which(words):
    """Whether the words name a particular product ("Nano Puff Hoody", "Trail Glove 7"), not just a kind of thing."""
    return any(w not in _GENERIC and len(w) > 1 for w in words) or len(words) >= 3 and any(w.isdigit() for w in words)


def key_words(words, kind):
    """The words that have to match for two shops' listings to be the same product."""
    left = words - (_FOR_SHOES if kind == "footwear" else _FOR_SNOW)
    pack = kind != "footwear" and "pack" in left and not left & (_TYPES - {"pack"})  # not "6 Pack Socks"
    if pack:
        left = left - _FOR_PACKS
    elif left & {"sling", "tote", "duffel"}:  # "Atom Sling Bag"
        left = left - {"bag"}
    return left if says_which(left) and (kind in ("footwear", "snow") or pack or left & _TYPES) else words


_TAIL = re.compile(r"\s+[-–—/|:]+\s*|(?<=[A-Za-z0-9)\"])\s*[-–—:](?=\s*[A-Z])|/(?=\s+[A-Z])|,\s+|\s+in\s+(?=[A-Z])")


def model_words(name, brand=""):
    """Just the model: "Womens Vantage MIPS Snowboard Helmet" -> {vantage}."""
    return name_words(name, brand) - _FOR_SNOW - _GENERIC - _TYPES - _MAYBE_LEFT_OUT


def split_colour(name, vocab):
    """("P-6 Logo Trucker Hat", "Light Star Pink") from "P-6 Logo Trucker Hat-Light Star Pink", or ("Cashmere Crew", "Pine
    Green") from "Cashmere Crew in Pine Green": for shops that list each colour as its own product. The end has to be a
    colour another listing uses (vocab), or read like one ("Teal/Sand", "Walnut Leather")."""
    for m in _TAIL.finditer(name or ""):
        head, tail, mark = name[:m.start()].strip(), name[m.end():].strip(), m.group(0)
        # A dash without spaces has to come right after the kind of thing: "Trucker Hat-Light Pink", not "ATC-Guide Black".
        if mark == "-" and _WORDS.get(w := plain(head).split(" ")[-1], w) not in _TYPES:
            continue
        # With another dash behind it, the part in front of that has to be a colour too: not "Smith Helmet: Holt JR - Black"
        # or "Polo in Midweight Cashmere | Navy", but "Coldpack 3 in Black - Closeout".
        first = re.split(r"\s[-–—|]\s", tail)[0]
        if first != tail and not (colour_key(first) in vocab or _reads_like_colour(first, mark.strip())):
            continue
        if m.start() >= 3 and tail and (colour_key(tail) in vocab or _reads_like_colour(tail, mark.strip())):
            return head, tail
    if (m := re.search(r"\s*\(([^()]*[^()\d\s][^()]*)\)$", name or "")) and "/" in m.group(1):  # "9060R Shoes (Black/White)"
        if colour_key(m.group(1)) in vocab or _reads_like_colour(m.group(1), "-"):
            return name[:m.start()].strip(), m.group(1).strip()
    if "/" in (name or "")[6:]:  # nothing in between: "Cloud 6 Waterproof Gobi/Gobi", "Adizero EVO SL Grey Strata/Silver"
        for m in re.finditer(r"\s(?=[A-Za-z])", name):
            tail = name[m.end():]
            if m.start() >= 5 and "/" in tail and not re.search(r"\d", tail) and colour_key(tail) in vocab:
                return name[:m.start()].strip(), tail
        if (m := _BARE_COLOURS.search(name)) and m.start() >= 6 and _reads_like_colour(m.group(1), "-"):
            return name[:m.start()].strip(), m.group(1)
    return name, ""


_COLOURS = (r"black|white|gr[ea]y|brown|blue|navy|green|olive|red|pink|purple|orange|yellow|tan|beige|cream|ivory|teal|aqua|"
            r"turquoise|charcoal|silver|gold|khaki|walnut|chestnut|taupe|burgundy|maroon|plum|lavender|lilac|mint|sage|coral|"
            r"peach|rust|bronze|copper|camel|espresso|chocolate|heather|multi|multicolou?r")
_BARE_COLOURS = re.compile(rf"\s((?:{_COLOURS})\b[^-–—|,/()]*/[A-Za-z][A-Za-z /'.]*)$", re.I)


def _reads_like_colour(text, after):
    """Whether the end of a name is a colour that nothing else vouches for. after: the mark in front of it."""
    text = re.sub(r"\s+(?:low|mid|high)-top$", "", text, flags=re.I)
    key = colour_key(text)
    if _NOT_COLOUR.search(key) or re.search(r"\b(?:low|mid|high|zip|edition|series|version|print|logo)\b|\d\s*/\s*\d", text, re.I):
        return False
    parts = re.split(r"/|(?<=[a-z])-(?=[A-Z])", text) if re.search(rf"\b(?:{_COLOURS})\b", key) else text.split("/")
    if len(parts) >= 2 and after in ("-", "–", "—", "|"):
        return all(re.fullmatch(r"[A-Za-z0-9' .-]*[A-Za-z]{3}[A-Za-z0-9' .-]*", p) for p in parts)
    return len(parts) == 1 and len(key.split()) <= 4 and not re.search(r"\d", text) and bool(re.search(rf"\b(?:{_COLOURS})\b", key))


def colour_key(s):
    return re.sub(r"[^a-z]+", " ", plain(s)).strip()


_NOT_COLOUR = re.compile(r"\b(?:men|women|kid|boy|girl|size|small|medium|large|wide|narrow|regular|short|long|tall|pack|"
                         r"left|right|with|without|lens|default|title|assorted|season|past|sale|closeout|clearance|outlet|final|"
                         r"resale|demo|used|new|" + "|".join(sorted(_TYPES)) + r")s?\b")


def colour_words(names):
    """Colour names good enough to recognise in a title. names: {colour_key: number of shops using it}. A single word
    ("Alpine") has to be a colour at three shops, because it could just as well be part of a name."""
    return {k for k, n in names.items() if len(k) >= 3 and not _NOT_COLOUR.search(k) and n >= (1 if " " in k else 3)}


def model_year(name):
    """"2026" from "Hawx Ultra XTD 120 BOA 2026", "2025" from "Tof 24/25"; "" when the name gives none."""
    n = plain(name)
    m = re.search(r"\b(?:20)?(2\d)\s?[/-]\s?(?:20)?(2\d)\b", n)
    if m and int(m.group(2)) == int(m.group(1)) + 1:
        return "20" + m.group(2)
    m = re.search(r"\b(20[12]\d)\b", n)
    return m.group(1) if m else ""


# ---------------------------------------------------------------- makers' numbers

def barcode(sku):
    """A real UPC or EAN used as a stock number, as 13 digits, or None. Numbers starting 2 or 4 (and a few others) are
    ones shops make up for themselves, so they'd match unrelated products."""
    s = (sku or "").strip()
    if not re.fullmatch(r"\d{12,14}", s):
        return None
    s = s.zfill(13)[-13:]
    if re.match(r"02|04|05|2|98|99", s) or s.startswith("0000"):
        return None
    total = sum(int(c) * (3 if i % 2 else 1) for i, c in enumerate(s[:12]))
    return s if (10 - total % 10) % 10 == int(s[12]) else None


_STYLE = {"patagonia": (r"\D{0,4}([1-9]\d{4})(?!\d)", r"\((\d{5})\)"),
          "northface": (r"\b(NF0A[0-9A-Z]{4})", r"\b(NF0A[0-9A-Z]{4})"),
          "arcteryx": (r"\b(X0000\d{5})", r"\b(X0000\d{5})")}


def style_number(brand_key, skus, title):
    """The maker's style number ("37573" from Patagonia's "37573-FRTL-S"), or None."""
    pats = _STYLE.get(brand_key)
    if not pats:
        return None
    found = collections.Counter(m.group(1) for s in list(skus)[:12] if (m := re.match(pats[0], (s or "").strip())))
    if found:
        return found.most_common(1)[0][0]
    m = re.search(pats[1], title or "")
    return m.group(1) if m else None


# ---------------------------------------------------------------- rows and groups

def row(shop, pid, brand, brand_key, gender, title, prices, skus=(), fit="body", condition=""):
    """One product at one shop. prices: [(price, original price or 0, in stock)] for every size and colour.
    fit: "body" for things worn (men's and women's are different products), "version" for skis and packs (only the
    women's version says so), "any" for tents, helmets and hats."""
    regular = {round(max(p, was), 2) for p, was, _ in prices if p > 0}
    now = min((p for p, _, ok in prices if ok and p > 0), default=None)
    return {"shop": shop, "pid": pid, "brand": brand, "bkey": brand_key, "gender": gender, "title": title,
            "age": age_group(title), "year": model_year(title),
            # Only a price that is the same for every size says what the product usually costs.
            "regular": next(iter(regular)) if len(regular) == 1 else None, "prices": tuple(sorted(regular)),
            "top": max(regular, default=None), "now": now,
            "on_sale": any(was > p * 1.02 for p, was, ok in prices if ok and p > 0),
            "codes": {c for c in map(barcode, skus) if c}, "style": style_number(brand_key, skus, title),
            "fit": fit, "condition": condition, "in_stock": now is not None}


def age_group(title):
    """"baby", "boys", "girls" or "kids": children's sizes come in age groups with their own prices."""
    for who, pat in (("baby", r"\b(?:baby|babies|toddlers?|infants?)\b|\(td\)"), ("boys", r"\bboys?\b"), ("girls", r"\bgirls?\b")):
        if re.search(pat, title or "", re.I):
            return who
    return "kids"


def age_label(titles):
    """Whose size a child's product is, when the shops say: "Baby", "Boys'", "Girls'", "Little kids'", "Big kids'"."""
    votes = collections.Counter()
    for t in titles:
        size = re.search(r"\b(big|little) kid|\((gs|ps|td)\)", t, re.I)
        size = {"big": "Big kids'", "gs": "Big kids'", "little": "Little kids'", "ps": "Little kids'", "td": "Baby"}.get(
            (size.group(1) or size.group(2)).lower()) if size else None
        votes[size or {"baby": "Baby", "boys": "Boys'", "girls": "Girls'"}.get(age_group(t), "")] += 1
    return votes.most_common(1)[0][0] if votes else ""


def _fits(a, b):
    """Could rows sharing a maker's number be one product? Guards against a wrong number at one shop."""
    if (a["gender"] == "kids") != (b["gender"] == "kids") or a["gender"] == "kids" and a["age"] != b["age"]:
        return False
    if a["fit"] == b["fit"] == "body" and {a["gender"], b["gender"]} == {"men", "women"}:
        return False
    ta, tb = a["words"] & _TYPES, b["words"] & _TYPES
    if ta and tb and not ta & tb:
        return False
    na, nb = ({w for w in r["words"] if w[0].isdigit()} for r in (a, b))
    if na and nb and not na & nb or ("insulated" in a["words"]) != ("insulated" in b["words"]):
        return False  # "55L" and "70L" duffels; the plain and the insulated flannel
    return bool({w for w in a["words"] & b["words"] if w not in _GENERIC}) or a["words"] == b["words"]


def say_who(rows):
    """A shop that doesn't say who a jacket is for often gives the maker's number, which other shops use for the men's or
    the women's one."""
    seen = collections.defaultdict(collections.Counter)
    for r in rows:
        if r["fit"] == "body" and r["gender"] in ("men", "women"):
            for c in r["codes"] | {r["style"]} - {None}:
                seen[(r["bkey"], c)][r["gender"]] += 1
    for r in rows:
        if r["fit"] == "body" and r["gender"] == "unisex":
            votes = collections.Counter()
            for c in r["codes"] | {r["style"]} - {None}:
                votes += seen.get((r["bkey"], c), {})
            if votes and votes.most_common(1)[0][1] >= 0.9 * sum(votes.values()):
                r["gender"] = votes.most_common(1)[0][0]


def group_rows(rows, vocab=()):
    """Gives each row a "gid"; rows with the same gid are the same product. Used and new gear stay apart."""
    say_who(rows)
    parent = list(range(len(rows)))
    who_for = [{r["gender"]} & {"men", "women"} if r["fit"] == "body" else set() for r in rows]

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        a, b = sorted((find(a), find(b)))
        if a != b and len(who_for[a] | who_for[b]) < 2:  # never men's with women's, whatever links them
            parent[b] = a
            who_for[a] = who_for[a] | who_for[b]

    by_name, by_code = collections.defaultdict(list), collections.defaultdict(list)
    for i, r in enumerate(rows):
        r["words"] = name_words(r["title"], r["brand"], vocab)
        if r["condition"]:
            continue
        who = r["age"] if r["gender"] == "kids" else r["gender"] if r["fit"] == "body" or \
            r["fit"] == "version" and r["gender"] == "women" else "any"
        r["who"] = who
        r["key"] = key_words(r["words"], r.get("kind"))
        if says_which(r["key"]):
            by_name[(r["bkey"], who, r["key"])].append(i)
        for c in sorted(r["codes"]):  # sorted, so every run gives the same answer
            by_code[(r["bkey"], c)].append(i)
        if r["style"]:
            by_code[(r["bkey"], "style", r["style"])].append(i)
    for ids in by_name.values():
        for i in ids[1:]:
            union(ids[0], i)
    # A name made only of common words ("Classic Shorts", "Essential Cashmere Crewneck Sweater") needs the same price before
    # any discount as well.
    common = collections.defaultdict(list)
    for i, r in enumerate(rows):
        if not r["condition"] and not says_which(r["key"]) and len(r["key"]) >= (1 if r.get("kind") == "cashmere" else 2):
            common[(r["bkey"], r["who"], r["key"])] += [(p, i) for p in r["prices"]]
    for at in common.values():
        at.sort()
        for (p, a), (q, b) in zip(at, at[1:]):
            if q <= p * 1.01:
                union(a, b)
    # A shop that doesn't say who it's for ("Nano Puff Hoody") joins the men's or women's one when only one exists.
    for (b, who, words), ids in list(by_name.items()):
        if who == "unisex":
            other = [by_name[k] for k in ((b, "men", words), (b, "women", words)) if k in by_name]
            if len(other) == 1:
                union(ids[0], other[0][0])
    for ids in by_code.values():
        heads = []
        for i in ids:
            mate = next((h for h in heads if find(h) == find(i) or _fits(rows[h], rows[i])), None)
            if mate is None:
                heads.append(i)
            else:
                union(mate, i)
    _join_left_out(rows, find, union)
    groups = collections.defaultdict(list)
    for i, r in enumerate(rows):
        groups[find(i)].append(r)
    out, used = {}, set()
    for g in groups.values():
        # Named after its words, so a link to a product keeps working from one scan to the next.
        words = {id(r): sorted(r.get("key", r["words"])) for r in g}
        first = min(g, key=lambda r: (not says_which(words[id(r)]), words[id(r)], r["shop"], str(r["pid"])))
        name = f"{first['bkey']}|{first.get('who', first['condition'])}|{' '.join(words[id(first)])}"
        if first["condition"] or not says_which(words[id(first)]):
            name += f"|{first['shop']}|{first['pid']}" if first["condition"] or not first["regular"] else f"|{first['regular']:g}"
        gid = short_id(name)
        while gid in used:
            name += "+"
            gid = short_id(name)
        used.add(gid)
        for r in g:
            r["gid"] = gid
        out[gid] = g
    return out


def _join_left_out(rows, find, union):
    """"Revel IV Mid Polar" and "Revel IV Mid Polar Winter Boot" at the same regular price are one product, unless a shop
    sells both."""
    groups, loose = collections.defaultdict(list), collections.defaultdict(set)
    for i, r in enumerate(rows):
        if not r["condition"]:
            groups[find(i)].append(r)
            left = r["key"] - _MAYBE_LEFT_OUT
            if r["who"] != "unisex" and says_which(left):
                loose[(r["bkey"], r["who"], left)].add(find(i))
    about = {}
    for ids in loose.values():
        if len(ids) < 2:
            continue
        joined = []
        for i in sorted(ids, key=lambda i: (-len(groups[i]), i)):
            if i not in about:
                votes = collections.Counter(p for _, p in sorted({(r["shop"], r["regular"]) for r in groups[i] if r["regular"]}))
                about[i] = (votes.most_common(1)[0][0] if votes else 0), {r["shop"] for r in groups[i]}
            price, sellers = about[i]
            mate = next((j for j in joined if price and abs(about[j][0] / price - 1) <= 0.015 and not about[j][1] & sellers
                         and find(j) != find(i)), None) if price else None
            if mate is None:
                joined.append(i)
            else:
                about[mate] = about[mate][0], about[mate][1] | sellers
                union(mate, i)


def short_id(text):
    n, digits = int(hashlib.md5(text.encode()).hexdigest()[:12], 16), "0123456789abcdefghijklmnopqrstuvwxyz"
    out = ""
    while n:
        n, d = divmod(n, 36)
        out = digits[d] + out
    return out[:8]


# ---------------------------------------------------------------- what it usually costs

def usual_price(group, is_maker, judge=None):
    """(price, shops that agree, whether the maker's own shop is one of them, shops in all) for a group, or None when
    nobody says. is_maker(shop, brand_key) tells a brand's own shop. judge: a row to compare with the other shops, but
    not with ones selling another year's model, which can cost a lot more or less (bindings, skis, boots)."""
    votes = {}
    for r in group:
        if judge and (r["shop"] == judge["shop"] or judge["year"] and r["year"] and r["year"] != judge["year"]):
            continue
        if r["regular"] and not r["condition"]:
            votes.setdefault(r["shop"], collections.Counter())[r["regular"]] += 1
    prices = sorted((c.most_common(1)[0][0], shop) for shop, c in votes.items())
    if not prices:
        return None
    clusters = []  # prices within 1.5% of each other are one ($139 and $138.95)
    for p, shop in prices:
        if clusters and p <= clusters[-1][0][0] * 1.015 + 0.01:
            clusters[-1].append((p, shop))
        else:
            clusters.append([(p, shop)])
    bkey = group[0]["bkey"]

    def weight(c):  # the maker's own price counts double; between equals, the lower price wins, so nothing is overstated
        return len(c) + (1 if any(is_maker(s, bkey) for _, s in c) else 0), -c[0][0]
    best = max(clusters, key=weight)
    price = collections.Counter(p for p, _ in best).most_common(1)[0][0]
    return price, len(best), any(is_maker(s, bkey) for _, s in best), len(votes)


def unmarked_sale(r, group, is_maker, floor=0.2):
    """The usual price when this row is a sale its shop doesn't mark as one, or not as the big one it is: the shop's price
    is at least 20% under what other shops agree it costs. None otherwise."""
    if r["condition"] or not r["in_stock"]:
        return None
    u = usual_price(group, is_maker, judge=r)
    if not u:
        return None
    price, agree, maker, total = u
    off = 1 - r["now"] / price
    if off < floor - 0.001 or agree * 2 < total:
        return None
    # The shop does show an original price, and a believable one (last year's, say): then that's what counts.
    if r["on_sale"] and r["top"] >= price * 0.75:
        return None
    # Different prices for different sizes: only a sale on some of them if the rest cost what everyone else charges.
    if not r["regular"] and abs(r["top"] / price - 1) > 0.02:
        return None
    # Two shops or the maker must agree; more for hardware, where a name can cover several sizes, for huge gaps, and
    # for a maker's own shop, unless it's a round discount (Stio's flash sales are exactly half price).
    own = is_maker(r["shop"], r["bkey"])
    round_off = abs(off * 20 - round(off * 20)) < 0.08
    need = 3 if (r["fit"] != "body" or off >= 0.6 or (own and not round_off)) else 2
    return price if agree + (1 if maker else 0) >= need else None


def understated(claimed, u):
    """Whether a shop's "original" price is far below what other shops agree the product costs, as when it marks down a
    sale price again: "was $64.50" for a $135 shirt. A smaller gap is usually last year's price before an increase."""
    if not u:
        return False
    price, agree, maker, total = u
    return claimed <= price * 0.75 and agree * 5 >= total * 3 and (agree >= 3 or (maker and agree >= 2))


def overstated(claimed, u):
    """Whether a shop's "original" price is well above what other shops agree the product costs. u is usual_price() for
    the other shops. Strict, because a wrong answer here would hide a real deal."""
    if not u:
        return False
    price, agree, maker, total = u
    if agree * 5 < total * 3:
        return False
    ratio = claimed / price
    return ratio >= 1.5 and agree >= 3 or ratio >= 1.15 and (agree >= 5 or (maker and agree >= 3))
