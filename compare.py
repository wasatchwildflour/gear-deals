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

import gear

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
    "gore": "goretex", "backpack": "pack", "backpacks": "pack", "daypacks": "daypack", "grvl": "gravel", "sweatshirts": "sweatshirt", "trousers": "pant", "overalls": "overall",
}
# Words that say nothing about which product it is.
_DROP = set("the and with w in of for a an new mens men womens women wmns wms wmn unisex adult adults ladies past prior "
            "season seasons closeout clearance sale final outlet discontinued special tm m fall winter spring summer "
            "fa sp all gender genders by style previous version updated model xxb inseam footwear".split())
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
                        "goggles bottom top tops base layer baselayer liner wind vneck turtleneck sunglasses legs package".split())


# What a thing is for, which some shops add and others leave out: "Bondi 8 Running Shoes", "Savor Snow Helmet".
_FOR_SNOW = set("ski snowboard snow snowboarding skiing snowsport snowsports".split())
_FOR_SHOES = _FOR_SNOW | set("shoe lifestyle casual walking athletic fashion running road racing training trainer hiking "
                             "everyday performance skate skateboarding tennis gym climbing approach mountaineering pickleball".split())
_FOR_PACKS = {"pack", "daypack", "backpacking", "internal", "frame", "hydration"}  # "Amber 44", "Women's Amber 44 Backpacking Pack"
# These can be left out too, but may also name another version ("Moab 3", "Moab 3 Waterproof"), so the price has to agree.
_MAYBE_LEFT_OUT = set("boot fleece insulated shell waterproof goretex pullover down wool merino stretch softshell warm winter rain "
                      "mips windproof lightweight 2l 2.5l 3l ak sandal low regular print printed solid camber gw v1 chromapop polarized "
                      "buttondown fullzip shortsleeve longsleeve climbing hiking running touring mountaineering mtb bike nordic xc at "
                      "spike performance sun upf sleeping".split())
# The same goes for the kind of thing itself: "Preview" and "Preview Goggles", "Recon Stretch Shell" and "Recon Stretch Shell
# Jacket". Not for a hoody, a vest or a bib, which come next to a plain jacket or pant of the same name.
_KIND_LEFT_OUT = set("boot sandal slipper slide clog mule jacket coat shirt tshirt sweater sweatshirt top pant short tight jogger skirt "
                     "dress bra tank beanie hat cap sock glove mitt belt goggle helmet sunglasses binding pole tent stove harness rope "
                     "skin headlamp carabiner headphones chair quilt pad bag".split())
_OWN_KIND = {"slide", "clog", "mule", "slipper", "coat", "tight", "jogger", "skirt", "dress", "bra", "tank", "quilt"}  # a "Newport Slide" is no Newport
_SAME_KIND = {"coat": "jacket", "tshirt": "shirt", "top": "shirt", "sweater": "shirt", "sweatshirt": "shirt", "cap": "hat", "slide": "sandal"}
_SLEEVES = {"shortsleeve", "longsleeve"}
_BUILDS = {"insulated", "shell", "stretch"}  # three versions of the same ski pants
_SHOES = {"shoe", "boot", "clog", "slipper", "sandal", "slide", "mule"}
# What a thing is for never tells two versions apart, so a shop can use both names: "Quandary Pants", "Quandary Hiking Pants".
_ACTIVITY = {"climbing", "hiking", "running", "touring", "mountaineering", "sleeping", "nordic", "at", "xc", "trail"}
# Versions of one name, of which a product can only be one: a "Hotforge" carabiner's gate, the tips of trekking poles.
_ONE_OF = ({"bent", "straight"}, {"carbide", "rubber"})
# A second word for the kind of thing says nothing new: "Down Sweater Jacket", "Bib Pants", "Daily Polo Shirt", "Tank Top".
_SECOND = {"jacket": {"hoody", "parka", "anorak", "sweater", "windbreaker", "coat"}, "coat": {"parka"}, "pant": {"bib", "jogger", "tight", "overall"},
           "shirt": {"polo", "crew", "tank", "henley", "tshirt"}, "top": {"tank", "crew", "polo", "tshirt", "bra"}, "sweater": {"cardigan"},
           "pullover": {"halfzip", "quarterzip", "neck"}, "sandal": {"slide"}}
# What makers put in their names and many shops leave out: "GEL-Nimbus 28", "Fresh Foam X 1080v14", "Smith Optics Vantage".
_MAKERS_OWN = {"asics": r"\bgel[\s-]+(?=[a-z\d])", "new balance": r"\bfresh foam(?: x)?\b|\bfuel ?cell\b|\bnb\b", "adidas": r"\badizero\b",
               "the north face": r"\btnf\b|(?<=\bsummit) series\b", "columbia": r"\bsportswear\b", "smith": r"\boptics\b",
               "black diamond": r"\bequipment\b", "astral": r"\bdesigns\b"}


def plain(s):
    """Lower case, no accents or trademark signs."""
    s = re.sub(r"[®™©°]", " ", html.unescape(s or "")).replace("’", "'").replace("ø", "o").replace("Ø", "o")
    s = re.sub(r"(?<=\d)\s?([½¼¾])", lambda m: {"½": ".5", "¼": ".25", "¾": ".75"}[m.group(1)], s)  # 2½" shorts
    return unicodedata.normalize("NFKD", s).replace("\u2044", "/").encode("ascii", "ignore").decode().lower()  # "¼" -> "1/4"


# "2025", "24/25", "F24", "SP'25": the season a product is from.
_SEASON = re.compile(r"\b(?:20)?2\d\s?[/-]\s?(?:20)?2\d\b|\b20[12]\d\b|\b(?:fa|sp|f|s|w|fw|ss|aw)\s?'?2\d\b|'2\d\b")


def name_words(name, brand="", vocab=()):
    """The words that identify a product, spelled one way: "Men's Nano Puff® Hoody - Past Season" -> {nano, puff, hoody}."""
    name = re.sub(r"[®™]\+", "+", name)
    if brand:  # "Gregory - Amber 68" is no Gregory in the colour Amber
        name = re.sub(rf"^\s*{re.escape(brand)}\s*[-–—:|]\s*(?=\S)", "", name, flags=re.I)
    model, colour = split_colour(name, vocab)
    if m := _COLOUR_AFTER_NUMBER.search(model):  # "QST 100 Black" from "QST 100 Black | Black / Ice"
        model = model[:m.start(1)]
    model += "".join(f" {size}" for size in _SIZE.findall(plain(colour)))  # "Black Hole Duffel - Sleet/Green 55l"
    return (_words_of(model, brand) or _words_of(name, brand)) | ({"package"} if _PACKAGE.search(name) else _NONE)


_NONE = frozenset()
# "Smalls Snowboard + Smalls Bindings", "Skate Ski with Race Binding"; not a "Ski + Snowboard Helmet"
_PACKAGE = re.compile(r"\w\s*(?:\+|\bwith\b|\bw/)\s*(?!(?:snow|snowboard|ski)\s+(?:helmet|goggle|boot|pole))(?:[\w'./-]+\s+){0,6}?(?:bindings?|boots?|goggles?|poles?|skins?|helmet|probe|shovel)\b", re.I)
_SIZE = re.compile(r"(?<![\w.])\d+(?:\.\d+)?\s?(?:l(?:iters?|itres?)?\b|\"|''|in(?:ch(?:es)?)?\b)")


def _words_of(name, brand):
    n = re.split(r"\s+(?:\||--\s)", plain(name))[0]
    own = _MAKERS_OWN.get(plain(brand))
    if own and (short := re.sub(own, " ", n)) != n and says_which(words := _words_of(short, "") - _brand_words(brand)):
        return words
    n = re.sub(r"^(?:ws|ms)\s+", "", n)  # "WS DOWN WITH IT PARKA"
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
    n = re.sub(r"\bthermal[\s-]*weight\b|(?<=\bcap )tw\b|(?<=\bcapilene )tw\b", "thermalweight", n)
    n = re.sub(r"\bcap(?=\s+(?:mw|lw|midweight|lightweight|cool|air|thermal|thermalweight)\b)", "capilene", n)  # Patagonia's short form
    n = re.sub(r"\bb-dry\b", "bdry", n)
    n = re.sub(r"\bsnap-t\b", "snapt", n)
    n = re.sub(r"\bstep on\b", "stepon", n)
    n = re.sub(r"\bcrew[\s-]*neck\b", "crew", n)
    n = re.sub(r"\bv[\s-]*neck\b", "vneck", n)
    n = re.sub(r"\b(?:turtle|t)[\s-]*neck\b", "turtleneck", n)
    n = re.sub(r"(?<=[a-z0-9])\+(?![a-z0-9])", "plus", n)  # a "Lone Peak 9+" is no Lone Peak 9
    # What it's for, in words that could be part of a name elsewhere: "Alpine Skis", "Water Shoe".
    n = re.sub(r"\balpine\s+(?=skis?\b|touring\b)|\bcross[\s-]*(?=train)|\bwater(?:\s*/\s*boat)?(?=\s+shoes?\b)|\bboat(?=\s+shoes?\b)"
               r"|\bsports?(?=\s+bras?\b)", " ", n)
    n = _SEASON.sub(" ", n)
    n = re.sub(r"\b(?:men|women|kid|boy|girl|wmn|junior|youth|toddler|infant|children)'?s?'?(?![a-z0-9'])|\b[mw]'s\b", " ", n)
    n = re.sub(r"(\b(?:v?\d[\d.]*(?:plus)?|i{1,3}|iv|vi?)(?:\s+(?:goretex|gtx|wp|waterproof|low|mid|boa))*)[\s-]+trail"  # "Lone Peak 9 Trail Running Shoe"
               r"(?=[\s-]+(?:running|run|race|racing|hiking|runners?|shoes?|sneakers?)\b)", r"\1", n)
    n = re.sub(r"(?<![\d./])(\d+)[\s-]1/2(?=\s*(?:\"|''|in\b|inch))", r"\1.5", n)
    n = re.sub(r"(?<=\bshorts\b - )(\d+)[\s-]1/2\s*$", r"\1.5in", n)
    n = re.sub(r"(\d)\s*(?:\"|''|in\b|inch(?:es)?\b)", r"\1in", n)
    n = re.sub(r"(?<![a-z0-9'])s[/ -]?(pro|max|lab|race|force)\b", r"s\1", n)  # an "S/Pro Supra S" isn't an "S/Pro Supra"
    n = re.sub(r"(\d)\s*l(?:iters?|itres?)?\b", r"\1l", n)
    n = re.sub(r"\bv?(\d)\.0\b", r"\1", n)
    n = re.sub(r"(\d)\s?-\s?([a-z])\b", r"\1\2", n)  # "Astro 300-R" is the rechargeable one, not an "Astro 300"
    words = {_WORDS.get(w, w) for w in (x.strip(".") for x in re.sub(r"[^a-z0-9.]+", " ", n).split())}
    if words & {"goretex", "bdry"}:  # "Renegade EVO GTX Mid", "Renegade EVO Gore-Tex Waterproof Mid"
        words -= {"waterproof"}
    return frozenset(w for w in words if w and w not in _DROP and w not in _AGE) - _brand_words(brand)


def _brand_words(brand):
    return frozenset(re.sub(r"[^a-z0-9]+", " ", plain(brand)).split()) | {re.sub(r"[^a-z0-9]", "", plain(brand))}


def says_which(words):
    """Whether the words name a particular product ("Nano Puff Hoody", "Trail Glove 7"), not just a kind of thing."""
    return any(w not in _GENERIC and len(w) > 1 for w in words) or len(words) >= 3 and any(w.isdigit() for w in words)


def key_words(words, kind):
    """The words that have to match for two shops' listings to be the same product."""
    if kind in ("helmets", "goggles"):
        words |= {kind[:-1]}  # "Preview" among the goggles
    left = words - (_FOR_SHOES if kind == "footwear" else _FOR_SNOW)
    pack = kind != "footwear" and left & {"pack", "daypack"} and not left & (_TYPES - {"pack"})  # not "6 Pack Socks"
    if pack:
        left = left - _FOR_PACKS
    elif left & {"sling", "tote", "duffel"}:  # "Atom Sling Bag"
        left = left - {"bag"}
    words = left if says_which(left) and (kind in ("footwear", "snow") or pack or left & _TYPES) else words
    return frozenset(w for w in words if not _SECOND.get(w, _NONE) & words)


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
    if m := _COLOUR_AFTER_NUMBER.search(name or ""):  # "Bondi 9 Black", "Cloudrunner 3 WP Dark Grey"
        return name[:m.start(1)].strip(), m.group(1)
    return name, ""


_COLOURS = (r"black|white|gr[ea]y|brown|blue|navy|green|olive|red|pink|purple|orange|yellow|tan|beige|cream|ivory|teal|aqua|"
            r"turquoise|charcoal|silver|gold|khaki|walnut|chestnut|taupe|burgundy|maroon|plum|lavender|lilac|mint|sage|coral|"
            r"peach|rust|bronze|copper|camel|espresso|chocolate|heather|multi|multicolou?r")
_COLOUR_AFTER_NUMBER = re.compile(rf"(?<=\s)(?:v?\d[\d.]*|II|III|IV|VI)(?:\s+(?:GTX|GORE-TEX|WP|Waterproof|Low|Mid|BOA))*\s+((?:(?:light|dark|cool|"
                                   rf"warm|bright|triple|pure|true)\s+)?(?:{_COLOURS}))$", re.I)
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


def is_colour(text, vocab):
    """Whether a text on its own is a colour: one that listings use (vocab), or a plain one."""
    return colour_key(text) in vocab or _reads_like_colour(text, "-")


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
    """Fills in who clothes and shoes are for when a shop doesn't say. It often gives the maker's number, which other shops use
    for the men's, the women's or the kids' one. And a "Cerium Hoodie" next to a "Cerium Hoodie - Women's" is the men's."""
    seen = collections.defaultdict(collections.Counter)
    for r in rows:
        if r["gender"] == "kids" or r["fit"] == "body" and r["gender"] in ("men", "women"):
            for c in r["codes"] | {r["style"]} - {None}:
                seen[(r["bkey"], c)][r["gender"], r["age"] if r["gender"] == "kids" else ""] += 1
    for r in rows:
        if r["gender"] == "unisex":
            votes = collections.Counter()
            for c in r["codes"] | {r["style"]} - {None}:
                votes += seen.get((r["bkey"], c), {})
            who, age = votes.most_common(1)[0][0] if votes else ("", "")
            if who and (who == "kids" or r["fit"] == "body") and sum(n for (w, _), n in votes.items() if w == who) >= 0.9 * sum(votes.values()):
                r["gender"], r["age"] = who, age or r["age"]
    names = collections.defaultdict(lambda: collections.defaultdict(list))
    for r in rows:
        if r["fit"] == "body" and "key" in r and says_which(r["key"]):
            names[(r["bkey"], r["key"])][r["gender"]].append(r)
    for (brand, _), who in names.items():
        # Priced like the kids' one other shops have, and not like the grown-ups': that's who it's for. But a kids' one is never
        # the dearest: then a shop put a grown-ups' boot with its kids' things.
        theirs, grown = [p for r in who["kids"] for p in r["prices"]], [p for g in ("men", "women") for r in who[g] for p in r["prices"]]
        others = grown + [p for r in who["unisex"] for p in r["prices"]]
        if theirs and others and min(others) < min(theirs) * 0.985 and max(others) <= max(theirs) * 1.015 \
                and not any(gear.gender_of(r["title"]) == "kids" for r in who["kids"]):
            theirs = []
        for r in who["unisex"] if theirs else ():
            alike = lambda prices: any(abs(p / q - 1) <= 0.015 for p in r["prices"] for q in prices)
            if alike(theirs) and not alike(grown) and r["shop"] not in {k["shop"] for k in who["kids"]} and not re.search(r"\bunisex\b|adult", r["title"], re.I):
                r["gender"], r["age"] = "kids", who["kids"][0]["age"]
        plain, mens = [r for r in who["unisex"] if r["gender"] == "unisex"], {r["shop"] for r in who["men"]}
        if not plain or not who["women"]:
            continue
        if not mens and any(gear.brand_key(r["shop"]) == brand and not _said_who(r) for r in who["women"]):
            for r in plain:
                r["gender"] = "women"  # Flylow has its "Foxy Bib" for women only, and doesn't say so in the name
            continue
        both = {r["shop"] for r in plain} & {r["shop"] for r in who["women"] if _said_who(r)}
        for r in plain:
            if both and (r["shop"] in both if mens else True) and r["shop"] not in mens and r.get("kind") in ("tops", "pants", "footwear", "gloves") \
                    and not re.search(r"\bunisex\b|all[- ]gender", r["title"], re.I):
                r["gender"] = "men"


def group_rows(rows, vocab=()):
    """Gives each row a "gid"; rows with the same gid are the same product. Used and new gear stay apart."""
    for r in rows:
        r["words"] = name_words(r["title"], r["brand"], vocab)
        if not r["condition"]:
            r["key"] = key_words(r["words"], r.get("kind")) | ({"legs"} if r.get("legs") else _NONE)
    say_who(rows)
    parent = list(range(len(rows)))
    said = [_said_who(r) for r in rows]
    who_for = [{r["gender"] if r["fit"] == "body" else who} & {"men", "women"} for r, who in zip(rows, said)]
    sizes = [_NONE] * len(rows)

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        a, b = sorted((find(a), find(b)))
        # Never men's with women's, or the 40 litre duffel with the 55 litre one, whatever links them.
        if a != b and len(who_for[a] | who_for[b]) < 2 and not _other_size(sizes[a], sizes[b]):
            parent[b] = a
            who_for[a], sizes[a] = who_for[a] | who_for[b], sizes[a] | sizes[b]

    by_name, by_code = collections.defaultdict(list), collections.defaultdict(list)
    for i, r in enumerate(rows):
        if r["condition"]:
            continue
        who = r["age"] if r["gender"] == "kids" else r["gender"] if r["fit"] == "body" or \
            r["fit"] == "version" and r["gender"] == "women" else "women" if said[i] == "women" else "any"
        r["who"] = who
        sizes[i] = _sizes(r["key"])
    misnamed = _misnamed(rows)
    for i, r in enumerate(rows):
        if r["condition"]:
            continue
        for key in {r["key"], r["key"] - ({r["kind"][:-1]} - r["words"] if r.get("kind") in ("helmets", "goggles") else _NONE)}:
            if says_which(key) and i not in misnamed:  # "Descend MIPS" among the helmets goes by both names
                by_name[(r["bkey"], r["who"], key)].append(i)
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
    # A shop that doesn't say who it's for ("Nano Puff Hoody") joins the men's or women's one when only one exists. If it
    # doesn't say what it is ("Vantage 2 MIPS"), it's the helmet of that name if the price fits.
    for (b, who, words), ids in list(by_name.items()):
        if who in ("men", "women", "unisex"):
            other = [by_name[k] for k in ((b, "men", words), (b, "women", words)) if k in by_name]
            gear_ids = by_name.get((b, "any", words), ()) if all(rows[i].get("kind") == "other" for i in ids) else ()
            prices = {p for j in gear_ids for p in rows[j]["prices"]}
            if any(abs(p / q - 1) <= 0.015 for i in ids for p in rows[i]["prices"] for q in prices):
                union(ids[0], gear_ids[0])
            elif who == "unisex" and len(other) == 1 and _only_theirs(*([rows[i] for i in g] for g in (ids, other[0]))):
                union(ids[0], other[0][0])
        elif who == "any" and _same_hers([rows[i] for i in ids], [rows[i] for i in by_name.get((b, "women", words), ())]):
            union(ids[0], by_name[(b, "women", words)][0])
    for ids in by_code.values():
        heads = []
        for i in ids:
            mate = next((h for h in heads if find(h) == find(i) or _fits(rows[h], rows[i])), None)
            if mate is None:
                heads.append(i)
            else:
                union(mate, i)
    _join_left_out(rows, misnamed, find, union)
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


_EYEWEAR = re.compile(r"sunglass|goggle|polari[sz]ed|chromapop|photochromic|\blens(?:es)?\b|\bglasses\b", re.I)


def _said_who(r):
    """"men" or "women" when a row's name says so, else "". That also counts for gear, such as harnesses, helmets and hats,
    but not for sunglasses and goggles, where it's one pair whatever a shop calls it."""
    if r.get("kind") == "goggles" or _EYEWEAR.search(r["title"]):
        return ""
    who = gear.gender_of(gear.spell_out_who(r["title"], r["brand"], r.get("kind")))
    return who if who in ("men", "women") else ""


def _only_theirs(rows, theirs):
    """Whether what some shops don't say who it's for can be taken for the men's or women's one, the only one that says so.
    When a shop has a "Mont Blanc Pro" next to its "Mont Blanc Pro W's", it's the men's."""
    return theirs[0]["gender"] != "women" or not {r["shop"] for r in theirs} & {r["shop"] for r in rows}


def _same_hers(rows, hers):
    """The same for gear: a "Skaha Harness" is the "Skaha Harness Women's" if they cost the same and no shop has both. Packs, skis
    and snowboards often do have a women's version."""
    prices = {p for r in hers for p in r["prices"]}
    return all(r["fit"] == "any" for r in rows) and not {r["shop"] for r in rows} & {r["shop"] for r in hers} and any(abs(p / q - 1) <= 0.015 for r in rows for p in r["prices"] for q in prices)


def _sizes(words):
    """What a product has only one of: litres, inches, people in a tent, fabric layers ("Torrentshell 3L"), or one of _ONE_OF."""
    found = {(m[2] if m[2] != "l" or float(m[1]) > 3.5 else "layers", m[1]) for m in (re.fullmatch(r"(\d+(?:\.\d+)?)(l|in|p)", w) for w in words) if m}
    return frozenset(found | {(n, w) for n, either in enumerate(_ONE_OF) for w in words & either}) or _NONE


def _other_size(a, b):
    """Whether two sets of _sizes contradict each other."""
    return bool(a and b) and any({v for k, v in a if k == kind}.isdisjoint(v for k, v in b if k == kind) for kind in {k for k, _ in a} & {k for k, _ in b})


def _usual(rows):
    """(the most common original price among rows, how many shops have it, how many shops say one)"""
    votes = collections.Counter(p for _, p in sorted({(r["shop"], r["regular"]) for r in rows if r["regular"]}))
    price, n = max(votes.items(), key=lambda v: (v[1], -v[0]), default=(0, 0))
    return price, n, len({r["shop"] for r in rows if r["regular"]})


def _misnamed(rows):
    """The rows with a name so short that it's another product's: a "Fjord Flannel Shirt" for $95 with the style number of the
    Lightweight Fjord Flannel Shirt, when the other Fjord Flannel Shirts cost $129. Only the number tells what those are."""
    by_style, by_name, out = collections.defaultdict(list), collections.defaultdict(list), set()
    for i, r in enumerate(rows):
        if not r["condition"]:
            by_name[(r["bkey"], r["who"], r["key"])].append(r)
            if r["style"]:
                by_style[(r["bkey"], r["who"], r["style"])].append(i)
    for (b, who, style), ids in by_style.items():
        names = collections.Counter(name for _, name in {(rows[i]["shop"], rows[i]["key"]) for i in ids})
        price = _usual([rows[i] for i in ids])[0]
        for name, n in names.items():
            if not price or n >= sum(m for other, m in names.items() if name < other):
                continue  # most shops call it that
            named, agree, shops = _usual([r for r in by_name[(b, who, name)] if r["style"] != style])
            if agree >= 2 and agree * 2 >= shops and abs(price / named - 1) > 0.03:
                out |= {i for i in ids if rows[i]["key"] == name and abs((rows[i]["regular"] or price) / price - 1) < abs((rows[i]["regular"] or price) / named - 1)}
    return out


_INCHES = re.compile(r"\d+(?:\.\d+)?in")
_TRAIL_SHOE = re.compile(r"\btrail\s+(?:running|run|rac|hiking|shoe|sneaker)", re.I)


def _can_go(r, trail=False):
    """The words of a row's name that another shop might leave out. trail: whether "trail" may be one of them."""
    shoes = r.get("kind") == "footwear"
    go = {w for w in r["key"] if w in _MAYBE_LEFT_OUT or w in _KIND_LEFT_OUT or w == "legs" or _INCHES.fullmatch(w) or w == "trail" and trail and shoes and _TRAIL_SHOE.search(r["title"])}
    if shoes and not r["words"] & {"ski", "skiing"} and not any(w.isdigit() and int(w) >= 60 for w in r["key"]):
        go -= {"at", "xc"}  # "Jungle Moc AT" and "Dragonfly XC" are shoes of their own, a "Shift Pro 120 AT" is a ski boot
    # The key of a shoe doesn't have the word "shoe", but it does say it's no clog. Mids are called shoes and boots alike.
    return frozenset(go | ({"shoe"} & r["words"] if shoes and not r["words"] & {"mid", "high"} else _NONE))


def _at_odds(a, b):
    """Whether two sets of such words speak of different things: a jacket and a shirt, a shoe and a clog, long and short
    sleeves, insulated and shell pants, 5" and 7"."""
    def views(words):
        shoes = {"shoe"} if "low" in words else {_SAME_KIND.get(w, w) for w in words & _SHOES}
        if "sandal" in shoes and "slide" not in words:
            shoes = shoes | {"shoe"}  # "Hyperport H2 Water Shoe"
        kinds = {_SAME_KIND.get(w, w) for w in words & _KIND_LEFT_OUT} | ({"pant", "bib"} if "legs" in words else _NONE)
        return (kinds, shoes, words & _BUILDS,
                words & _SLEEVES or ({"shortsleeve"} if "tshirt" in words else _NONE), {w for w in words if _INCHES.fullmatch(w)},
                words & {"pullover", "fullzip"} or ({"fullzip"} if "jacket" in words else _NONE))
    return any(x and y and not x & y for x, y in zip(views(a), views(b)))


def _kind_left_out(a, b):
    """Whether of two names one just doesn't say what kind of thing it is ("Barra", "Barra Sunglasses") or what for, or says
    it in another way ("Cap" and "Hat"). a, b: the words of both that can go."""
    if a == b:
        return False
    a, b = ({{"cap": "hat", "tshirt": "shirt"}.get(w, w) for w in words - _ACTIVITY - {"shoe"}} for words in (a, b))
    less, more = sorted((a, b), key=len)
    return a == b or less < more and more - less <= _KIND_LEFT_OUT - _OWN_KIND and not less & _KIND_LEFT_OUT


def _join_left_out(rows, misnamed, find, union):
    """Joins groups whose names differ only by words that some shops leave out, when they cost the same before any discount:
    "Revel IV Mid Polar" and "Revel IV Mid Polar Winter Boot", "Preview" and "Preview Goggles". Not when a shop sells both, unless
    one just doesn't say what kind of thing it is ("Barra" and "Barra Sunglasses"), and not when a name could be either of two
    products ("Flex Woven Shorts", next to a 3\" and a 5\" one)."""
    groups, loose, named_trail = collections.defaultdict(list), collections.defaultdict(set), collections.defaultdict(set)
    for r in rows:
        if "trail" in r.get("key", ()) and not _TRAIL_SHOE.search(r["title"]):
            named_trail[(r["bkey"], r["key"])].add(r["shop"])  # "Cloudsurfer Trail" isn't a Cloudsurfer for the trail
    for i, r in enumerate(rows):
        if not r["condition"]:
            groups[find(i)].append(r)
            r["go"] = None if i in misnamed else _can_go(r, len(named_trail.get((r["bkey"], r["key"]), ())) < 2)
            if r["go"] is not None and says_which(left := r["key"] - r["go"]):
                loose[(r["bkey"], r["who"], left)].add(find(i))
                if r.get("kind") == "other" and r["who"] in ("men", "women", "unisex"):  # may well be a pair of sunglasses, whoever they are for
                    loose[(r["bkey"], "any", left)].add(find(i))
    for (b, who, left), ids in list(loose.items()):  # and what doesn't say who it's for, as above
        if who == "unisex" and len(other := [k for k in ((b, "men", left), (b, "women", left)) if k in loose]) == 1:
            theirs = [r for i in loose[other[0]] for r in groups[i]]
            loose[other[0]] |= {i for i in ids if all(r["who"] == "unisex" for r in groups[i]) and _only_theirs(groups[i], theirs)}
    about = {}  # group: (its usual price, or two as common, all its prices, shops, words that can go, the same for each way of writing it, kinds)

    def alike(i, j):
        (usual, prices, sellers, words, forms, kinds), (usual2, prices2, sellers2, words2, forms2, kinds2) = about[i], about[j]
        if _at_odds(words, words2) or not (kinds & kinds2 or "other" in kinds | kinds2) or len(forms | forms2) == 1:
            return False
        # A name can do without the kind of thing when both are, say, goggles: then any price in common will do.
        only_kind = kinds & kinds2 - {"other"} and any(_kind_left_out(a, b) for a in forms for b in forms2)
        if not only_kind and sellers & sellers2:
            return False
        return any(abs(p / q - 1) <= 0.015 for p in (prices if only_kind else usual) for q in (prices2 if only_kind else usual2))
    for ids in loose.values():
        if len(ids) < 2:
            continue
        for i in ids:
            if i not in about:
                votes = collections.Counter(p for _, p in sorted({(r["shop"], r["regular"]) for r in groups[i] if r["regular"]}))
                forms = {r["go"] for r in groups[i] if r["go"] is not None}
                about[i] = ({p for p, n in votes.items() if n == max(votes.values())}, set(votes), {r["shop"] for r in groups[i]},
                            frozenset().union(*forms), forms, {r.get("kind") or "other" for r in groups[i]})
        order = sorted(ids, key=lambda i: (-len(groups[i]), i))
        mates = {i: [j for j in order if j != i and alike(i, j)] for i in order}
        either = {i for i in order if any(_at_odds(about[j][3], about[k][3]) for n, j in enumerate(mates[i]) for k in mates[i][n + 1:])}
        joined = []
        for i in order:
            if i in either:
                continue
            mate = next((j for j in joined if alike(j, i) and find(j) != find(i)), None)
            if mate is None:
                joined.append(i)
            else:
                about[mate] = about[mate][0], *(a | b for a, b in zip(about[mate][1:], about[i][1:]))
                union(mate, i)


def short_id(text):
    n, digits = int(hashlib.md5(text.encode()).hexdigest()[:12], 16), "0123456789abcdefghijklmnopqrstuvwxyz"
    out = ""
    while n:
        n, d = divmod(n, 36)
        out = digits[d] + out
    return out[:8]


# ---------------------------------------------------------------- what it usually costs

def usual_price(group, is_maker, judge=None, lowest=False):
    """(price, shops that agree, whether the maker's own shop is one of them, shops in all) for a group, or None when
    nobody says. is_maker(shop, brand_key) tells a brand's own shop. judge: a row to compare with the other shops, but
    not with ones selling another year's model, which can cost a lot more or less (bindings, skis, boots). lowest: not the
    price most shops have but the lowest one that two of them do."""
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
    best = next((c for c in clusters if len(c) >= 2), None) if lowest else max(clusters, key=weight)
    if not best:
        return None
    price = collections.Counter(p for p, _ in best).most_common(1)[0][0]
    return price, len(best), any(is_maker(s, bkey) for _, s in best), len(votes)


def looks_normal(price):
    """Whether a price reads like a list price ("$139", "$64.95", "$128"), not a marked-down one ("$74.98", "$22.50", "$144")."""
    return round(price * 100) % 1000 in (0, 500, 800, 900, 495, 995, 499, 999)


_SAYS_SALE = re.compile(r"[(\[-]\s*(?:final\s+)?sale\b|\bfinal sale\b|\bclearance\b|\bcloseout\b", re.I)


def another_list_price(r, group, usual):
    """Whether a price well under the usual one is probably a list price too: last year's ("Freedom Bib" at $220, now $280)
    or that of a plainer version (goggles with a cheaper lens). Then other shops charge no more for it either, or the shop
    has it at the usual price as well."""
    if _SAYS_SALE.search(r["title"]):
        return False
    off = 1 - r["now"] / usual
    round_off = abs(off * 20 - round(off * 20)) < 0.08
    listed, worn = looks_normal(r["now"]) and not round_off, r["fit"] == "body"
    others = [x for x in group if x is not r and x["regular"] and not x["condition"]]
    # One shop with the very same name and colour at both prices: two products, "Girls' Freedom Insulated" pants and jacket.
    here = [x for x in group if x["shop"] == r["shop"] and x["regular"] and x["in_stock"] and not x["on_sale"]]
    if {x["title"] for x in here if x["regular"] >= usual * 0.98} & {x["title"] for x in here if abs(x["regular"] - r["now"]) < 0.02}:
        return True
    # Two shops that both clear out a jacket ("$199.97", "$54.98") don't make that its list price.
    as_low = {x["shop"] for x in others if x["shop"] != r["shop"] and x["regular"] <= r["now"] * (1.015 if worn else 1.08) and (not worn or looks_normal(x["regular"]))}
    full_here = any(x["shop"] == r["shop"] and (x["now"] or 0) >= usual * 0.98 for x in others)
    return len(as_low) > 1 or bool(as_low) and not (worn and round_off) or listed and (not worn or full_here)


def unmarked_sale(r, group, is_maker, floor=0.2):
    """The usual price when this row is a sale its shop doesn't mark as one, or not as the big one it is: the shop's price
    is at least 20% under what other shops agree it costs. None otherwise."""
    if r["condition"] or not r["in_stock"]:
        return None
    u = usual_price(group, is_maker, judge=r)
    if not u:
        return None
    if u[1] * 2 < u[3] and not _SAYS_SALE.search(r["title"]):
        # Some shops still have last year's price, or the one before: then it has to beat even the lowest that two of them share.
        u = usual_price(group, is_maker, judge=r, lowest=True) if r.get("kind") != "other" else None
        if not u:
            return None
    price, agree, maker, total = u
    if not r["regular"] and not r["on_sale"] and r["top"] < price and looks_normal(r["top"]):
        price = r["top"]  # what the shop itself asks for the colours it doesn't discount
    off = 1 - r["now"] / price
    if off < floor - 0.001 or another_list_price(r, group, price):
        return None
    # The shop does show an original price, and a believable one (last year's, or a plainer version's): then that's what counts.
    if r["on_sale"] and (r["top"] >= price * 0.75 or r["fit"] != "body" and looks_normal(r["top"])):
        return None
    # Different prices for different sizes or colours: not when some cost more than elsewhere. With hardware the cheap one is
    # often another version.
    if not r["regular"] and (r["top"] > price * 1.1 or r["fit"] != "body" and looks_normal(r["now"])):
        return None
    # Two shops or the maker must agree; more for hardware, where a name can cover several sizes, for huge gaps, and
    # for a maker's own shop, unless it's a round discount (Stio's flash sales are exactly half price).
    own = is_maker(r["shop"], r["bkey"])
    round_off = abs(off * 20 - round(off * 20)) < 0.08
    need = 3 if (r["fit"] != "body" or off >= 0.6 or (own and not round_off)) else 2
    return price if agree + (1 if maker else 0) >= need else None


def one_colour_down(r, u=None):
    """The full price of something to wear when one of its colours or sizes has a price only a sale would have: a jacket at $224.98
    in blue and $449.95 in the rest. u: what usual_price says; the lower of the two counts."""
    if r["kind"] not in ("tops", "cashmere", "pants", "gloves", "footwear") or r["condition"] or r["on_sale"] or r["regular"] or not r["in_stock"]:
        return None
    price = min(r["top"], u[0]) if u else r["top"]
    return price if price * 0.4 <= r["now"] <= price * 0.801 and looks_normal(r["top"]) and not looks_normal(r["now"]) else None


_VERSION = re.compile(r"(?<![\w.,/$'-])(?:v?\d{1,4}|II|III|IV|VI{0,3})(?![\w/\"'-]|\.\d|\s?(?:in|inch|l|liters?|mm|cm|oz|g)\b)", re.I)


def understated(claimed, u, title=""):
    """Whether a shop's "original" price is far below what other shops agree the product costs, as when it marks down a
    sale price again: "was $64.50" for a $135 shirt. A smaller gap is usually last year's price before an increase. So is one
    that reads like a list price ("was $95"), unless it's a round share of the usual one ($150 of $299) or the name says which
    version it is ("GT-2000 13")."""
    if not u:
        return False
    price, agree, maker, total = u
    tenths = claimed / price * 10
    return claimed <= price * 0.75 and agree * 5 >= total * 3 and (agree >= 3 or (maker and agree >= 2)) and (
        not looks_normal(claimed) or abs(tenths - round(tenths)) < 0.03 or bool(_VERSION.search(plain(title).split(" | ")[0])))


def agreed(u):
    """Whether other shops agree on what a product normally costs: at least two, and most of them."""
    return bool(u) and u[1] >= 2 and u[1] * 5 >= u[3] * 3


def overstated(claimed, u, now=0, backed=True, shaky=False):
    """Whether a shop's "original" price is well above what other shops agree the product costs. u is usual_price() for
    the other shops, now the sale price. backed: some other shop has that original price too. shaky: this shop's are often
    too high. Strict, because a wrong answer here would hide a real deal."""
    if not u:
        return False
    price, agree, maker, total = u
    ratio = claimed / price
    if agree * 5 >= total * 3 and (ratio >= 1.5 and agree >= 3 or ratio >= 1.15 and (agree >= 5 or (maker and agree >= 3) or shaky and agree >= 2)):
        return True
    if backed or ratio < 1.15:
        return False
    # Nobody else asks anything like it ("$89, was $409.95" for a $95 shirt), or the "sale" costs no less than other shops
    # charge every day ("$149, was $269" for $149 pants).
    return ratio >= 1.3 and agree >= 2 or now >= price * 0.995 and (agree >= 2 or looks_normal(price) or ratio >= 3)
