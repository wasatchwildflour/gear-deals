"""Gear Deals scanner.

Reads the Arc'teryx sites, evo and a list of Shopify stores (config.json), keeps gear that is
on sale, works out the type, gender, sizes in stock and materials of each item, and writes a
self-contained deals.html page.

Run:  python deal_watcher.py
Only uses the Python standard library.
"""

import collections
import gzip
import html
import json
import re
import sys
import time
import traceback
import urllib.error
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
VERSION_PATH = HERE / "version.json"  # tiny file the page checks to see whether a newer scan is out
TEMPLATE_PATH = HERE / "page_template.html"
SHOPIFY_MAX_PAGES = 100  # Shopify refuses page 101+, so a catalog stops at 25,000 products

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
    # gzip cuts a 250-product catalog page from a few MB to a few hundred KB.
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": accept, "Accept-Encoding": "gzip",
                                               "Accept-Language": "en-US,en;q=0.9"})
    last = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=40) as r:
                body = r.read()
                if (r.headers.get("Content-Encoding") or "").lower() == "gzip":
                    body = gzip.decompress(body)
                return body.decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code in (400, 401, 403, 404):  # won't change on a retry
                raise
            last = e
        except Exception as e:  # network hiccup: back off and retry
            last = e
        if attempt < 2:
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


# Item types, checked in order; the first pattern that matches wins. Gear words that never name clothing
# come first ("Ski Pack", "Boot Bag", "Step On Binding"), then gloves, shoes and clothing, and last the broad
# words ("ski", "snowboard") that also turn up in clothing names like "Ski Pant".
_KIND_RULES = [
    # "Cap MW Bottoms" is Patagonia's Capilene Midweight, not a cap.
    ("accessories", r"\blaces\b|shoelace|insoles?\b|footbed|\bsocks?\b|\bhats?\b|"
                    r"\bcaps?\b(?! sleeve| mw\b| lw\b| tw\b| ew\b| air\b| cool\b| thermal\b| midweight| lightweight)|toque|beanie|"
                    r"bandana|neck ?gaiter|gaiters?\b|headband|headwear|balaclava|\bbuff\b|\bscarf|\bvisor\b|brimmer|"
                    r"trucker(?! jacket)|sunglass|eyewear|\bbelts?\b|wallet|keychain|sticker|\bpatch\b|gift card|ear ?warmer|"
                    r"neck ?warmer|face ?mask|\bhijab|arm (sleeves?|warmers?)|leg warmers?"),
    ("camp", r"\btents?\b|sleeping|\bquilts?\b|hammock|\bbivy|\bstoves?\b|cookware|cook ?set|\bpots?\b|\bmugs?\b|\bcups?\b|"
             r"bottles?\b|headlamp|lantern|flashlight|\bchairs?\b|\btables?\b|ground ?cloth|footprint|\btarps?\b|"
             r"trekking poles?|hiking poles?|carabiner|quickdraw|harness|\bropes?\b|belay|\bchalk\b|crampon|ice axe|ice tool|"
             r"\bcams?\b|cordelette|climbing gear|water filter|purifier|\bknife|multi-?tool|first aid|bear (can|canister|spray)|"
             r"\btrowel|\bpillow|\btowels?\b|bouldering"),
    ("packs", r"backpacks?\b|(?<!\d-)(?<!\d )\bpacks?\b(?! out)|daypack|duffel|duffle|\bbags?\b|\btotes?\b|\bslings?\b|luggage|"
              r"hip ?pack|fanny|waist ?pack|hydration|packing cube|stuff ?sack|dry ?bag|\bpouch|\bcases?\b|organizer"),
    # EST / Re:Flex / Step On bindings are Burton's; "Step On" boots are caught under footwear below.
    ("snow", r"bindings?\b|\best\b|re:flex|helmet|goggle|avalanche|\bavy\b|beacon|transceiver|\bprobes?\b|shovel|airbag|"
             r"splitboard|snowshoe|climbing skins?|\bskins\b|ski straps?|\bwax\b|tuning|\bpoles?\b|stomp pad|leash|ski lock"),
    ("gloves", r"glove|mitt(?!ed|ee)"),  # not "Committed"
    ("footwear", r"footwear|shoe|boots?\b|bootie|sandal|step on\b|\bboa\b|slipper|\bclogs?\b|sneaker|\bslides?\b|"
                 r"flip[- ]?flops?|\bmoc\b|moccasin|loafer|chukka|\bmules?\b|trainer|\bcleats?\b"),
    ("tops", r"short[- ]sleeve|\bss\b|t-shirt|\btee\b"),
    ("pants", r"pant|\bbib|\bshorts?\b|bottom|\btights?\b|chino|jogger|legging|liner \d|skirt|skort|overalls?\b|baggies|"
              r"\btrunks?\b|boardshort|boxer|\bbriefs?\b|capri|\bjeans?\b"),
    ("tops", r"jacket|\bjkt\b|shell|hood|vest|fleece|\btops?\b|shirt|sweater|parka|anorak|insulat|\bdown\b|"
             r"synthetic|softshell|windbreaker|button|midlayer|mid-layer|base layer|coat|crew|polo|long[- ]sleeve|"
             r"henley|zip|dress|jumpsuit|\brompers?\b|onesie|pullover|cardigan|\btanks?\b|\bbras?\b|singlet|bikini|swimsuit|"
             r"one[- ]piece|rash ?guard|jersey|tunic|\bcami\b|camisole|\bblouse|snowsuit|trench|triclimate"),
    ("snow", r"\bskis?\b|snowboards?\b|\bboards?\b|\bsled\b"),
    # Last resort, for gear the name doesn't explain ("Lost Arrow Pitons" in "Climbing & Mountaineering",
    # "Spot 400" headlamps in "Backpacking & Camping"). Climbing shoes and mountaineering boots matched footwear above.
    ("camp", r"\bcamping\b|mountaineering|\bclimbing\b|big wall"),
]


def looks_like_shoe_sizes(sizes, shoe_shop=False):
    """Are these stock labels shoe sizes? "9.5", "M9/W10.5", "Youth 2 (Pink)", "Little Kids (8)".
    Plain even numbers alone ("6", "16") only count in a shoe shop: elsewhere they're usually women's or kids' clothing
    sizes. Waist sizes ("30", "32") never count."""
    nums, marked = [], False
    for s in sizes:
        m = re.match(r"\s*((?:us|men'?s|women'?s|m|w|youth|kids|toddlers?|big kids|little kids)\s*)?\(?\s*(\d{1,2}(?:\.5)?)\b",
                     s or "", re.I)
        if m and 1 <= float(m.group(2)) <= 16:
            nums.append(float(m.group(2)))
            marked |= bool(m.group(1))
    if not sizes or len(nums) * 2 < len(sizes):
        return False
    return shoe_shop or marked or any(n % 1 for n in nums) or any(n % 2 for n in nums)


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


_WEAK_RULES = 1  # the last rule in _KIND_RULES ("climbing", "camping") only counts when nothing else matched


def kind_of(title, category):
    """Classify by the retailer's category first, then by the product name. The weak last rule is tried only after
    both, so "Alpine Pant" in a shop's "Climbing & Mountaineering" category is still pants."""
    title, category = title.lower(), category.lower()
    # Categories like accessories or base layers hold many kinds of item, so the name goes first for those.
    ambiguous = re.search(r"accessor|base ?layer|underwear|synthetic|down\b|insulated$|race suit", category)
    texts = (title, category) if ambiguous else (category, title)
    for rules in (_KIND_RULES[:-_WEAK_RULES], _KIND_RULES[-_WEAK_RULES:]):
        for text in texts:
            for kind, pat in rules:
                if re.search(pat, text):
                    return kind
    return "other"


# ---------- helmets and goggles
# Shops file ski, bike and climbing helmets together ("Helmets"), so a helmet's use is read from its name first, then
# the shop's category, then its tags and description. Ski helmets and ski goggles get types of their own, so config
# "also_keep" can keep them from every brand (helmets) or a few (Smith goggles).
_HELMET_USES = [
    # Whole words only: "Skimboarding" and "skin" aren't skiing.
    ("snow", r"\bski(?:s|ing|ers?|wear)?\b|skimo|snow|winter|freeride|freeski|backcountry|alpine touring|\bslopes?\b|\bpiste"),
    ("bike", r"\bbikes?\b|bicycl|cycling|\bcycle\b|\bmtb\b|mountain bik|\broad\b|gravel|enduro|\bbmx\b|full[- ]?face|"
             r"commut|\burban\b|e-?bike|trail rid|singletrack"),
    ("climb", r"climb|mountaineer|alpinis|via ferrata|\bcaving\b|rescue|at height|arborist|\bcrag"),
    # Not a bare "Surf", which is also a colour ("Mammut Wall Rider - Surf" is a climbing helmet).
    ("water", r"paddl|kayak|white ?water|\brafting\b|canoe|wake ?board|water ?sport|\bsurf(?:ing)? helmets?|"
              r"\bsurf(?:ers?|ing)\b|kite ?(?:board|surf)|wind ?surf|\bsup\b|body ?board|skim ?board"),
    ("other", r"skate|hockey|baseball|softball|lacrosse|batting|equestrian|horse ?riding|riding helmet|motorcycl|\bmoto\b|"
              r"\bmx\b|football|scooter|roller|powersport"),
]
_CLOTHES = r"jacket|\bvest\b|\bpants?\b|\bbibs?\b|hood(?:y|ie)|parka|\bshell\b|\btee\b|shirt|sweater|sweatshirt|glove|mitt"
# Things for helmets ("Helmet Hood", "Boot & Helmet Bag", "Helmet Audio", "Comfort Pads"). Most are only caught right
# after "helmet", since names carry colours ("Helmet - Light Grey").
_NOT_HELMET = (r"helmets? (?:hood|hat|beanie|liner|cover|bag|pack|holder|net|light|lamp|audio|headphone|speaker|chip|"
               r"lock|mount|pad|elastic|strap|clip|buckle|sticker|decal|cam\b|camera|accessor|spare|replacement|part|"
               r"ear|chin|stand|hanger|carrier|leash|kit|visor|bracket|adapter|lens|shield|warmer)"
               r"|\bhood\b|balaclava|beanie|headphone|speaker|\bpads?\b|padding|elastic|sticker|decal|replacement|"
               r"spare|holder|chin ?guard|\bbags?\b|accessor|" + _CLOTHES)
# Lenses, cases and cloths are for goggles.
_NOT_GOGGLE = (r"goggles? (?:case|bag|cover|sleeve|strap|leash|clip|holder|pouch|cloth|wipe|cleaner|tether|foam|lens|"
               r"band|protector|stand|saver)(?:e?s)?\b|\blens(?:es)?\b.*\bgoggles?\b|replacement|(?<!with )(?<!w/ )(?<!\+ )spare|"
               r"lens only|cloth|wipes?\b|"
               r"cleaner|anti-?fog|smudge|swim|snorkel|\bpool\b|\bmtb\b|\bbike|moto|\bmx\b|\bdirt\b|off-?road|"
               r"sunglass|tear-?offs?|roll-?offs?|" + _CLOTHES)
# Named only by the shop's category: the name must not be an accessory ("Squad Lens", "Hard Case").
_GOGGLE_ACCESSORY = r"\blens|\bcases?\b|\bbags?\b|cover|sleeve|strap|leash|clip|holder|pouch|foam|\bband\b"
_TYPE_NOT_GEAR = r"accessor|padding|\bparts?\b|chin ?guard|face ?mask|headphone|audio|\blens|\bbags?\b|hood"
_TYPE_NOT_SKI_GOGGLE = r"\blens|swim|snorkel|bike|biking|cycl|\bmtb\b|moto|\bmx\b|sunglass|accessor"
_HELMET_TAGS = {"helmet", "helmets", "ski helmet", "ski helmets", "snow helmet", "snow helmets"}
_GOGGLE_TAGS = {"goggle", "goggles", "ski goggle", "ski goggles", "snow goggle", "snow goggles"}


def _tag_list(tags):
    return [t.strip().lower() for t in (tags if isinstance(tags, list) else str(tags or "").split(","))]


# Safety standards in the description: EN 1077 / ASTM F2040 are ski helmets (some also pass the bike tests, but no
# bike helmet passes the ski ones), EN 1078 / CPSC bike helmets, EN 12492 / UIAA climbing helmets.
_HELMET_CERTS = [("snow", r"(?<!\d)1077(?!\d)|f ?2040(?!\d)"),
                 ("bike", r"(?<!\d)1078(?!\d)|\bcpsc\b|f ?1447(?!\d)|nta ?8776"),
                 ("climb", r"(?<!\d)12492(?!\d)|\buiaa\b"),
                 ("water", r"(?<!\d)1385(?!\d)")]  # EN 1385: canoe, kayak and whitewater helmets


def helmet_use(title, ptype="", tags="", body=""):
    """"snow", "bike", "climb", "water" or "other" for a helmet, or None when nothing says. Name and category first,
    then safety standards; tags and descriptions often mention more than one sport, so there the most-mentioned use
    wins (a tie says nothing)."""
    for text in (title, ptype):
        # A name that says two ("Bike Helmet - Snow White") leaves it to the next clue.
        uses = [use for use, pat in _HELMET_USES if re.search(pat, text, re.I)]
        if len(uses) == 1:
            return uses[0]
    if re.search(r"goggle", f"{title} {ptype}", re.I):  # sold with goggles
        return "snow"
    body = re.sub(r"<[^>]+>", " ", body or "")
    for use, pat in _HELMET_CERTS:
        if re.search(pat, body, re.I):
            return use
    for text in (" , ".join(_tag_list(tags)), body):
        counts = {use: len(re.findall(pat + (r"|goggle|groomer|powder" if use == "snow" else ""), text, re.I))
                  for use, pat in _HELMET_USES}
        best = max(counts.values())
        if best and list(counts.values()).count(best) == 1:
            return max(counts, key=counts.get)
    return None


def head_gear(title, ptype="", tags="", body=""):
    """Type for a helmet or goggle product, or None for anything else (lenses and helmet accessories included,
    which the usual rules file under ski gear). Ski helmets -> "helmets", climbing helmets -> "camp", other helmets
    -> "other", ski goggles -> "goggles". A helmet-and-goggle package counts as a helmet."""
    t, pt = title.lower(), (ptype or "").lower()
    tag_set = set(_tag_list(tags))
    goggle_name = re.search(r"\bgoggles?\b", t)
    if re.search(r"\bhelmets?\b", t):
        if re.search(_NOT_HELMET, t):
            return None
    elif not goggle_name and (tag_set & _HELMET_TAGS or re.search(r"\bhelmets?\b", pt) and (
            not re.search(r"goggle", pt) or re.search(r"package|combo|bundle", pt))):
        # Named only by the category or tags ("Vantage 2 Mips" in "Helmets").
        if re.search(_NOT_HELMET, t) or re.search(_TYPE_NOT_GEAR, pt):
            return None
    elif goggle_name or re.search(r"\bgoggles?\b", pt) or tag_set & _GOGGLE_TAGS:
        if re.search(_NOT_GOGGLE, t) or re.search(_TYPE_NOT_SKI_GOGGLE, pt) or \
                (not goggle_name and re.search(_GOGGLE_ACCESSORY, t)):
            return None
        return "goggles"
    else:
        return None
    use = helmet_use(title, ptype, tags, body)
    return {"snow": "helmets", "climb": "camp", None: None}.get(use, "other")


# ---------- cashmere sweaters
# Sweaters that are at least half cashmere get a type of their own, so config "also_keep" can keep them from every brand.
# A cashmere share the shop states: "100% Cashmere", "70% Cotton, 30% Cashmere", "Cashmere 100%", "100% Grade-A
# Mongolian cashmere", or a tag like "Feature:82% WOOL 18% CASHMERE".
_CASHMERE_SHARE = re.compile(
    r"(\d{1,3}(?:[.,]\d+)?)\s?%\s*(?:(?:pure|recycled|regenerated|re-?engineered|organic|mongolian|inner|italian|scottish|"
    r"loro piana|grade[- ]?a|baby|virgin|fine|premium|sustainable|responsibly sourced|certified|good)\s+){0,3}cashmere|"
    r"cashmere\s*[:\-]?\s*(\d{1,3}(?:[.,]\d+)?)\s?%", re.I)
_PURE_CASHMERE = re.compile(r"\b(?:pure|all)\s+cashmere\b", re.I)
# Fibres a name can pair with cashmere ("Cotton Cashmere" is usually 5-15% cashmere, "Cashmino" 10%).
_CASHMERE_BLEND = re.compile(r"\b(?:cotton|wool|merino|silk|linen|alpaca|mohair|yak|camel|nylon|viscose|modal|lyocell|"
                             r"tencel|rayon|acrylic|polyester|bamboo|blend(?:ed)?|cashmino|tech)\b", re.I)
_FAKE_CASHMERE = re.compile(r"cashmere[- ]?(?:like|feel|touch|soft|style)\b|faux cashmere|cashmerelon", re.I)
_SWEATER = (r"sweaters?\b|sweatshirt|jumpers?\b|cardigans?\b|\bcardi\b|crew(?:neck)?s?\b|v-?\s?necks?\b|turtle ?necks?\b|"
            r"mock(?:[- ]?necks?)?\b|roll[- ]?necks?\b|funnel[- ]?necks?\b|pullovers?\b|hood(?:ie|y)s?\b|hooded|"
            r"(?:half|quarter|1/4|1/2)[- ]?zip|zip[- ]?(?:up|front|cardigan|mock|hoodie)|polos?\b|henleys?\b|"
            r"\bvests?\b|\brugby\b|\bknit(?:wear)?\b|\bshrug\b")
# Cashmere things that aren't sweaters. "Short Sleeve" isn't shorts; a "Shawl Collar" or "Wrap Cardigan" is a sweater.
_NOT_SWEATER = (r"dress|skirt|\bpants?\b|trouser|jogger|\bshorts\b|\bshort\b(?![- ]?sleeve)|legging|sweatpant|"
                r"\bscar(?:f|ves)\b|\bshawls?\b(?!\s*(?:collar|neck|cardigan|lapel))|"
                r"\bwraps?\b(?!\s*(?:cardigan|sweater|front|top))|beanie|\bhats?\b|\bcaps?\b(?!\s*sleeve)|\btoque|glove|"
                r"mitten|\bmitts?\b|\bsocks?\b|blanket|\bthrows?\b|\brobes?\b|pajama|pyjama|\bpj\b|lounge set|\bsets?\b|"
                r"\bbra\b|bralette|\btanks?\b|\bcamis?\b|camisole|tube top|\bdogs?\b|\bpets?\b|puppy|ornament|stocking|"
                r"slipper|bootie|\bmasks?\b|pillow|\bcomb\b|\bcare\b|\bspray\b|shampoo|\bwash\b|gift ?card|\bcoats?\b|"
                r"blazer|\bponcho|\bcapes?\b|\bruana|onesie|romper|jumpsuit|swaddle|headband|ear ?warmer|neck ?warmer|"
                r"balaclava|snood|\bberet|\bkits?\b|bundle|\bbox\b|\bbags?\b|key ?chain|teddy|\btoys?\b|\bbonnet|"
                r"\b\d+[- ]?pack\b|pack of|puffer|quilted|padded|insulated")
# Shirts, tees, tops and jackets count only when the shop files them under sweaters ("Cashmere Button Down Shirt" in
# "Cardigans", "Cashmere Cropped Tee" in "Womens Sweater").
_MAYBE_NOT_SWEATER = r"(?<!sweat)\bshirts?\b|\btees?\b|t-shirt|\btops?\b|\bjackets?\b"
_TYPE_SWEATER = r"sweater|knit|pullover|cardigan|crew ?neck|turtle ?neck|quarter ?zip|hood(?:ie|y)|\bvests?\b|jumper"


def cashmere_share(*texts):
    """The smallest cashmere percentage the shop states, or None. The smallest, because a description can mention
    other pieces too ("also in 100% cashmere")."""
    found = [float((m.group(1) or m.group(2)).replace(",", ".")) for t in texts for m in _CASHMERE_SHARE.finditer(t or "")]
    return min(found) if found else None


def is_sweater(title, ptype=""):
    t, pt = title.lower(), (ptype or "").lower()
    type_says = bool(re.search(_TYPE_SWEATER, pt)) and not re.search(_NOT_SWEATER + "|" + _MAYBE_NOT_SWEATER, pt)
    if re.search(_NOT_SWEATER, t) or (re.search(_MAYBE_NOT_SWEATER, t) and not type_says):
        return False
    return bool(re.search(_SWEATER, t)) or type_says


def cashmere_sweater(title, ptype="", tags="", body="", min_share=50):
    """"cashmere" for a sweater that is at least half cashmere, else None. When the shop states a share (description or
    tags), that decides. Otherwise the name has to say cashmere without naming another fibre ("Cotton Cashmere",
    "Cashmere Blend"), or the shop has to call it pure cashmere ("100% cashmere", only "material:Cashmere" in its tags)."""
    if not is_sweater(title, ptype):
        return None
    name = re.split(r"\s+(?:\||--|—)\s+", title)[0]  # "Henley | Cashmere Blue": the colour isn't the name
    if _FAKE_CASHMERE.search(name):
        return None
    tag_text = " , ".join(_tag_list(tags))
    body = html.unescape(re.sub(r"<[^>]+>", " ", body or ""))
    share = cashmere_share(tag_text, body)
    if share is not None:
        return "cashmere" if share >= min_share else None
    if re.search(r"cashmere", name, re.I):
        return None if _CASHMERE_BLEND.search(re.sub(r"cashmere", " ", name, flags=re.I)) else "cashmere"
    materials = re.findall(r"(?:fabric|material|content)\s*[:_-]\s*([a-z]+)", tag_text)
    if _PURE_CASHMERE.search(body) or (materials and set(materials) == {"cashmere"}):
        return "cashmere"
    return None


# ---------- backpacks
# Config "also_keep" can keep backpacks from a few brands (Gregory): packs worn on the back, from daypacks and hydration
# packs to backpacking and travel packs, but not the brand's duffels, totes, waist packs, luggage or spare parts.
_PACK_PART = re.compile(
    r"rain ?covers?|raincover|\bcovers?\b|reservoir|bladder|hip ?belts?|hipbelt|harness|\bstraps?\b|sternum|"
    r"disconnect|\bkits?\b|stuff ?sacks?|dry ?(?:sack|bag)s?|packing cubes?|\bcubes?\b|pouch|organi[sz]er|"
    r"\bcases?\b|wallet|key ?(?:chain|ring)|bottle|\blids?\b(?! ?pack)|pocket|replacement|spare|accessor|\bparts?\b|"
    r"sunglass|\bhats?\b|\bcaps?\b|beanie|shirt|\btees?\b|hood(?:ie|y)|jacket|\bsocks?\b|sticker|\bpatch|\bmugs?\b",
    re.I)
# Other bags and camp storage (Gregory's Alpaca line) count only when the name says backpack.
_OTHER_BAG = re.compile(
    r"duff(?:el|le)|\btotes?\b|gear ?box|shoulder bag|messenger|cross-?body|\bslings?\b|waist ?pack|hip ?pack|fanny|"
    r"lumbar|bum ?bag|belt bag|hard ?case|hardside|roller|wheel|spinner|luggage|suitcase|briefcase|toiletr|wash ?bag|"
    r"dopp|\bbags?\b|wagon|\bpods?\b|basket|\bbox(?:es)?\b|\bbins?\b|crate|cooler", re.I)
_SAYS_BACKPACK = re.compile(r"back ?pack|day ?pack|rucksack", re.I)
# A "Carry-On" is a travel pack (Gregory Border) or a wheeled bag (Gregory Cache): the shop's category tells.
_CARRY_ON = re.compile(r"carry[- ]?on", re.I)


def is_backpack(name, category=""):
    """A pack worn on the back. Names often give only the model ("Gregory Maya 20"), so this rules the rest out."""
    name = re.split(r"\s+(?:\||--|—)\s+", name or "")[0]  # "Tempo 6L H2O Pack | Oxy Red": the colour isn't the name
    says = bool(_SAYS_BACKPACK.search(name))
    if _PACK_PART.search(name) or (_OTHER_BAG.search(name) and not says):
        return False
    if _CARRY_ON.search(name) and not says and not re.search(r"\bpacks?\b", name, re.I):
        cat = category or ""
        return bool(re.search(r"\bpacks?\b|backpack", cat, re.I)) and not re.search(r"luggage|suitcase|wheel|roll", cat, re.I)
    return True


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


# Word matches that treat _ - and digits as separators, so store tags like "gender_mens" count but "Element" doesn't.
# "Baby cashmere" (and baby alpaca, merino...) is a fibre grade, not a baby's sweater.
_KIDS_RE = re.compile(r"(?<![a-z])(kids?|youth|juniors?|jr|boys?|girls?|toddlers?|infants?|"
                      r"baby(?!\s+(?:cashmere|alpaca|merino|camel|yak|mohair))|babies|child|children|childrens)(?![a-z])")
_WOMEN_RE = re.compile(r"(?<![a-z])(wom[ae]n'?s?(wear)?|wmns?|ladies|lady's)(?![a-z])|^w(?:'s)? ")
_MEN_RE = re.compile(r"(?<![a-z])(men'?s?(wear)?)(?![a-z])|^m(?:'s)? ")


def gender_of(title, hint="", default="unisex"):
    """"men", "women", "kids" or "unisex" from the product name. hint is the fallback: store tags, a URL slug, or a list
    of clues tried in order (tags, then the shop's category, then the URL slug) until one names a gender. default is
    for a shop that sells to one gender and says so nowhere. Paragon-style names starting "W " / "M " count too."""
    t = re.split(r"\s+\|\s+", (title or "").lower().replace("’", "'"))[0].strip()  # "Sandal | Baby Blue": colour, not age
    women, men = bool(_WOMEN_RE.search(t)), bool(_MEN_RE.search(t))
    if women != men:  # "Women's Hut Moc 2 - Ice Ice Baby": "Baby" is the colour there
        return "women" if women else "men"
    if _KIDS_RE.search(t):
        return "kids"
    if women and men:
        return "unisex"
    for h in (hint if isinstance(hint, (list, tuple)) else [hint]):
        h = (h or "").lower().replace("’", "'")
        women, men = bool(_WOMEN_RE.search(h)), bool(_MEN_RE.search(h))
        if women != men:
            return "women" if women else "men"
        if women and men:
            return "unisex"
        if _KIDS_RE.search(h):
            return "kids"
    return default


_ACRONYM_KEEP = {"GORE-TEX", "GTX", "II", "III", "IV", "VI", "VII", "VIII", "IX", "XC", "XL", "XXL", "XS", "US", "USA",
                 "BOA", "MIPS", "DWR", "PFD", "TNF", "OR", "BD", "AT", "UL", "LT", "SV", "AR", "FL", "SL", "LS", "SS", "HD",
                 "WP", "LV", "RECCO", "SNS", "NNN", "XTRATUF"}


def _title_case_caps(name):
    """"SHADOW LV CLIMBING SHOES" -> "Shadow LV Climbing Shoes". Only for names written all in capitals."""
    def fix(m):
        w = m.group(0)
        if w.upper() in _ACRONYM_KEEP or not re.search(r"[AEIOUY]", w.upper()):
            return w  # GTX, PRCP, FLX
        return w[0] + w[1:].lower()
    return re.sub(r"[A-Za-z][A-Za-z']*(?:-[A-Za-z]+)?", fix, name)


def tidy_name(name, colour, brands):
    """Clean a store's product name for display. Returns (name, colour).
    "Oboz - Sphinx Mid WP - Women's - Tamarack" -> "Sphinx Mid WP - Women's" (brand and colour are shown separately),
    "Hyperport H2 Sandal  |  Black Stardust" -> name "Hyperport H2 Sandal", colour "Black Stardust",
    "W PRCP EVO FLX JKT | 42813-PRAL" -> "W PRCP Evo FLX JKT", "Kid�s" -> "Kid's"."""
    name = re.sub(r"(?<=[A-Za-z])�(?=s\b)", "'", name or "").replace("�", "")
    colour = (colour or "").replace("�", "").strip()
    parts = re.split(r"\s+\|\s+", name, maxsplit=1)
    if len(parts) == 2:
        name, extra = parts[0], parts[1].strip()
        if not colour and re.fullmatch(r"[A-Za-z][A-Za-z /&'.-]*", extra):
            colour = extra  # KEEN puts the colour after "|"; Paragon puts a stock code there
    for b in sorted({b for b in brands if b and len(b) >= 2}, key=len, reverse=True):
        # The brand must end at a word break: "Rab Xenair" -> "Xenair", but "Rabbit Hoody" stays.
        m = re.match(rf"\s*{re.escape(b)}(?![A-Za-z0-9])[®™]?\s*(?:[-–:|]\s*)?(?=\S)", name, re.I)
        if m and m.end() < len(name) - 2:
            name = name[m.end():]
            break
    m = re.fullmatch(r"(.+?),\s*([^,]+?),\s*\d{1,2}(?:\.5)?\s+\d?[A-Z]{1,2}\s+[A-Za-z]+", name)
    if m:  # "Switchback 2, River/Copper, 5 B Medium": a single pair with its colour and size in the name
        name, colour = m.group(1), colour or m.group(2).strip()
    if colour:  # "... - Light Gray/ Black" with colour "Light Gray / Black": compare without spaces
        head, sep, tail = name.rpartition(" - ")
        squash = lambda s: re.sub(r"[\s\-–]+", "", s.lower())
        if sep and head.strip() and squash(tail) == squash(colour):
            name = head
    if not re.search(r"[a-z]", name) and re.search(r"[A-Z]{4}", name):
        name = _title_case_caps(name)
    return re.sub(r"\s{2,}", " ", name).strip(" -–|"), colour


def clean_vendor(v):
    """Store vendor field -> brand: drops season codes ("F26 Flylow Gear" -> "Flylow Gear") and broken characters."""
    v = (v or "").replace("�", "").strip()
    return re.sub(r"^(?:FW|SS|AW|HO|SP|FA|[FS])\d{2}\s+", "", v)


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
                avail = [v for v in vs if (v.get("stockStatus") or "").lower() not in ("outofstock", "")
                         and (v.get("discountPrice") or v.get("price"))]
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
                             "evo", watch_only)


# Shops in "catalog_stores" that couldn't be read this time: {"name", "error"}. main() shows their earlier deals instead.
STORE_PROBLEMS = []

# ---------- free shipping ----------
# Shops' own words, from their homepage banner: "Free shipping on orders over $99", "$75+", "on all orders".
# Offers with strings attached (members, bulk only, holiday cut-offs, regular-price items) don't count.
SHIP_HOMES = {"Arc'teryx Outlet": "https://outlet.arcteryx.com/us/en/", "Arc'teryx": "https://arcteryx.com/us/en/",
              "evo": "https://www.evo.com/"}
_SHIP_CATCH = r"member|corps|loyalty|\bbulk\b|regular(?:ly)?[- ]priced|select(?:ed)? |first order|\bapp\b|" \
              r"\bcode\b|by \d{1,2}/\d{1,2}|get it by|away from|canada|international|in[- ]store"


def free_shipping_over(page):
    """Order total for free shipping from a homepage's text: 0 for all orders, None if it can't be told."""
    text = html.unescape(re.sub(r"<script.*?</script>|<style.*?</style>", " ", page or "", flags=re.S | re.I))
    text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text))
    found = []
    for m in re.finditer(r"free\s+(?:(?:standard|ground|us|u\.s\.|domestic|economy)\s+){0,2}shipping(.{0,50})", text, re.I):
        after = m.group(1)
        a = re.search(r"^[^$\d]{0,30}?\$\s?(\d{2,3})(?:\.00)?(?!\d)", after) \
            or re.search(r"^\W*(?:&|and)?\s*(?:returns\s+)?(?:on|over|above)\s+(\d{2,3})\b", after, re.I)
        every = not a and re.search(r"^\W*(?:on|for)?\s*(?:all|every)\s+(?:us\s+)?(?:orders|purchases)", after, re.I)
        # Strings attached are checked just around the offer, not in the menu text that follows it.
        near = after[:(a or every).end() + 25] if (a or every) else ""
        if not near or re.search(_SHIP_CATCH, near, re.I):
            continue
        found.append(int(a.group(1)) if a else 0)
    found = [f for f in found if f <= 300]
    return collections.Counter(found).most_common(1)[0][0] if found else None


def shipping_minimums(cfg):
    """{shop: order total for free shipping} for every shop, read from its homepage; config "free_shipping_over"
    ({"Shop": 99} or {"Shop": null} for none) overrides what's read."""
    import concurrent.futures as cf
    homes = dict(SHIP_HOMES)
    homes.update({s["store"]: s["base_url"].rstrip("/") + "/" for s in cfg.get("catalog_stores", [])})

    def one(kv):
        name, url = kv
        try:
            return name, free_shipping_over(fetch(url, accept="text/html"))
        except Exception:
            return name, None
    with cf.ThreadPoolExecutor(max_workers=8) as ex:
        out = dict(ex.map(one, homes.items()))
    out.update(cfg.get("free_shipping_over") or {})
    log("free shipping: " + ", ".join(f"{k} ${v}+" for k, v in sorted(out.items()) if v is not None)
        + f" ({sum(v is None for v in out.values())} shops without a stated minimum)")
    return out


def ship_tag(tags):
    """'free' or 'no' when the shop tags a product's shipping (DTLR, Shoe Palace), else None."""
    t = " ".join(tags) if isinstance(tags, list) else str(tags or "")
    if re.search(r"no[\s_-]*free[\s_-]*shipping|exclude[\s_-]*free[\s_-]*shipping|free[\s_-]*shipping[\s_-]*(?:no|excluded)\b", t, re.I):
        return "no"
    if re.search(r"(?:^|[\s,_])free[\s_-]*shipping(?![a-z])(?![\s_-]*(?:no|excluded))", t, re.I):
        return "free"
    return None


def scan_catalog_stores(cfg, wanted):
    """Whole-catalog scans of other Shopify stores (config "catalog_stores"), a few at a time."""
    import concurrent.futures as cf
    stores = cfg.get("catalog_stores", [])
    items = []

    def one(s):
        try:
            # "path" reads one collection instead of the whole catalog; "only" keeps just the products whose
            # name matches it (sneaker shops read for New Balance 9060s only); "brand" names a one-brand shop's
            # maker when its vendor field says something else ("Anonoptics", "Bern Helmets"); "gender" is for a shop that
            # sells to men or women only and doesn't say so on its products (White + Warren, J.Press).
            return scan_shopify_feed(cfg, wanted, s["base_url"].rstrip("/"), s.get("path", "/products.json"),
                                     s["store"], watch_only=s.get("watch_only", True),
                                     footwear_store=s.get("footwear_only", False),
                                     default_shoe=s.get("default_shoe_type"), only=s.get("only"),
                                     brand=s.get("brand"), gender=s.get("gender"))
        except Exception as e:  # one store failing shouldn't sink the rest
            log(f"{s['store']} FAILED: {e}")
            STORE_PROBLEMS.append({"name": s["store"], "error": str(e)[:200]})
            return []
    with cf.ThreadPoolExecutor(max_workers=6) as ex:
        for got in ex.map(one, stores):
            items += got
    return items


def shopify_pages(cfg, url):
    """Every product from a Shopify products.json URL, 250 at a time. Returns (products, capped):
    capped means Shopify's 100-page limit was hit, so the catalog may hold more."""
    products = []
    for page in range(1, SHOPIFY_MAX_PAGES + 1):
        ps = fetch_json(f"{url}?limit=250&page={page}")["products"]
        if not ps:
            return products, False
        products += ps
        time.sleep(cfg.get("request_delay_seconds", 1.0))
    return products, True


def brand_collection_products(cfg, base, store):
    """Products from a store's brand collections ("/collections/patagonia") for the brands this page keeps.
    Used when a catalog is too big to page through in full (Proozy has more than 25,000 products)."""
    want = {brand_key(b) for bs in cfg.get("brand_tiers", {}).values() for b in bs}
    want |= {brand_key(b) for b in cfg.get("footwear_brands", [])}
    want |= {brand_key(b) for r in cfg.get("also_keep", []) for b in r.get("brands", [])}
    # Plus collections of the types kept from every brand ("Ski & Snowboard Helmets", "Ski Goggles", "Cashmere").
    kinds = {r["kind"] for r in cfg.get("also_keep", [])}
    by_title = "|".join(pat for k, pat in (("helmets", r"\b(?:ski|snow)\b.*\bhelmets?\b"),
                                          ("goggles", r"\b(?:ski|snow)\b.*\bgoggles?\b"),
                                          ("cashmere", r"\bcashmere\b")) if k in kinds) or r"(?!)"
    handles = []
    for page in range(1, SHOPIFY_MAX_PAGES + 1):
        cs = fetch_json(f"{base}/collections.json?limit=250&page={page}").get("collections") or []
        if not cs:
            break
        handles += [c["handle"] for c in cs if (brand_key(c.get("title")) in want
                                                or re.search(by_title, c.get("title") or "", re.I))
                    and c.get("products_count", 1)]
        time.sleep(cfg.get("request_delay_seconds", 1.0))
    out = []
    for h in handles:
        try:
            out += shopify_pages(cfg, f"{base}/collections/{h}/products.json")[0]
        except Exception as e:
            log(f"{store}: collection {h} couldn't be read: {e}")
    log(f"{store}: catalog too big to read in full, so {len(handles)} brand and type collections were added "
        f"({len(out)} products)")
    return out


def scan_shopify_feed(cfg, wanted, base, path, store, watch_only=False, footwear_store=False, default_shoe=None,
                      only=None, brand=None, gender=None):
    """Any Shopify products.json feed: every variant's price and stock."""
    items = []
    products, capped = shopify_pages(cfg, f"{base}{path}")
    log(f"{store} {path}: {len(products)} products listed")
    if only:
        products = [p for p in products if re.search(only, p.get("title") or "", re.I)]
        log(f"{store}: {len(products)} match {only!r}")
    if capped and path == "/products.json":
        try:
            more = brand_collection_products(cfg, base, store)
        except Exception as e:  # keep the 25,000 products already read
            log(f"{store}: brand collections couldn't be read: {e}")
            more = []
        seen = {p["id"] for p in products}
        products += [p for p in more if p["id"] not in seen and not seen.add(p["id"])]
    for p in products:
        tags = p.get("tags") or []
        tags = " ".join(tags) if isinstance(tags, list) else str(tags)
        specs = specs_of(p.get('body_html', ''), p['title'], tags)
        tech = tech_of(p.get('body_html', ''), p['title'])
        opts = [o["name"].lower() for o in p.get("options") or []]
        ci = next((i + 1 for i, o in enumerate(opts) if o in ("color", "colour")), None)
        si = next((i + 1 for i, o in enumerate(opts) if "size" in o), None)
        # Other options (inseam, width) are shown with the size. "Title" is Shopify's placeholder for "no options".
        extra = [i + 1 for i, o in enumerate(opts) if i + 1 not in (ci, si) and o != "title"]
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
        # Helmets, goggles and cashmere sweaters are typed here, where the tags and full description can still be read.
        hint = (head_gear(p["title"], p.get("product_type") or "", p.get("tags"), p.get("body_html") or "")
                or cashmere_sweater(p["title"], p.get("product_type") or "", p.get("tags"), p.get("body_html") or "")) \
            if by_colour else None
        # Gender from the name, then the tags, the shop's category and the URL slug, then the shop's own default.
        sex = gender_of(p["title"], [tags, p.get("product_type") or "", p["handle"].replace("-", " ")],
                        default=gender or "unisex") if by_colour else None
        for colour, vs in by_colour.items():
            price = min(float(v["price"]) for v in vs)
            msrp = max(max(float(v.get("compare_at_price") or 0), float(v["price"])) for v in vs)
            img = next((imgs.get(v.get("image_id")) for v in vs if v.get("image_id") in imgs), None) \
                or (vs[0].get("featured_image") or {}).get("src") or default_img
            title_key = brand_key(p["title"])

            def label(v):
                s = (v.get(f"option{si}") if si else "") or "One size"
                # Leave out placeholders and options that only repeat the product name ("Inov8 Roclite").
                more = [x for x in (v.get(f"option{i}") for i in extra) if x not in (None, "", "Default Title")
                        and not (len(x.split()) >= 2 and len(brand_key(x)) >= 8 and brand_key(x) in title_key)]
                return s + (f" ({', '.join(more)})" if more else "")
            items.append({
                "source": store, "brand": brand or clean_vendor(p.get("vendor")), "id": f"{store.lower()}:{p['id']}:{colour}",
                **({"kind_hint": hint} if hint else {}),
                "watch_only": watch_only, "specs": specs, "tech": tech, "footwear_store": footwear_store,
                "adults_only": bool(only) or hint == "cashmere", "ship": ship_tag(tags),
                "shoe_type": shoe_type_of(f"{p['title']} {p.get('product_type', '')}", tags, p.get("body_html", ""),
                                          default=default_shoe),
                "name": p["title"], "colour": colour or "", "gender": sex,
                "category": p.get("product_type", ""),
                "url": f"{base}/products/{p['handle']}", "image": img,
                "msrp": msrp, "price": price,
                "sizes": [label(v) for v in vs if float(v["price"]) <= price + 0.01],
                "all_sizes_in_stock": [label(v) for v in vs],
            })
    return items


SOURCES = {
    "Arc'teryx Outlet": lambda cfg, w: scan_arcteryx(cfg, w, "outlet.arcteryx.com", ["mens/", "womens/"],
                                                     "Arc'teryx Outlet"),
    # Main store: its sale items (e.g. Black Friday) plus watchlist items at full price.
    "Arc'teryx": lambda cfg, w: scan_arcteryx(cfg, w, "arcteryx.com", ["mens/", "womens/"], "Arc'teryx",
                                              watch_only=True),
    "evo": lambda cfg, w: scan_evo(cfg, w, "arc-teryx"),
    # Everything evo has on sale; like the other shops, only the brands in brand_tiers (and shoe brands' shoes) are kept.
    "evo sale": lambda cfg, w: scan_evo(cfg, w, "sale", watch_only=True),
    "Other stores": scan_catalog_stores,
}


# ---------------------------------------------------------------- enrich & save

def brand_key(s):
    """"Arc'teryx" / "Arcteryx" / "Norrøna" -> "arcteryx" / "norrona"."""
    import unicodedata
    s = unicodedata.normalize("NFKD", s or "").replace("ø", "o").replace("Ø", "o")
    return re.sub(r"[^a-z0-9]", "", s.encode("ascii", "ignore").decode().lower())


def rule_takes_brand(rule, item):
    """Whether an "also_keep" rule covers the item's brand: every brand when it names none, else the brands named
    ("Smith" also takes "Smith Optics", "Gregory" takes "Gregory Mountain Products")."""
    keys = [k for k in (brand_key(item.get("brand_display")), brand_key(item.get("brand"))) if k]
    return not rule.get("brands") or any(k == bk or (len(bk) >= 5 and k.startswith(bk))
                                         for bk in map(brand_key, rule["brands"]) for k in keys)


def rule_takes_kind(rule, item):
    """"backpacks" are the packs worn on the back (is_backpack); any other kind is the item's type."""
    if rule.get("kind") == "backpacks":
        return item["kind"] == "packs" and bool(item.get("backpack"))
    return rule.get("kind") == item["kind"]


def tier_of(brand, name, cfg):
    """Brand tier from config "brand_tiers" ("S", "A", ...); "other" when the brand isn't listed.
    Falls back to the product name when the store doesn't say who makes it."""
    keys, name_key = _vendor_keys(brand), brand_key(name)
    for tier, brands in cfg.get("brand_tiers", {}).items():
        for b in brands:
            bk = brand_key(b)
            # "Strafe Outerwear", "Spyder - Past Season" and "Arcteryx" all start with the brand key.
            # Short keys must match exactly, so "Rab" doesn't claim "Rabbit" (but "Rab USA" is Rab).
            prefix_ok = len(bk) >= 5
            if any(k == bk or (prefix_ok and k.startswith(bk)) for k in keys) or \
                    (not keys and name_key.startswith(bk)):
                return tier
    return "other"


def _vendor_keys(brand):
    """Keys of a vendor name with and without company words: "Rab USA" -> ["rabusa", "rab"],
    "STIO INC" -> ["stioinc", "stio"]. Empty when the store names no vendor."""
    return [k for k in dict.fromkeys(brand_key(f) for f in _brand_forms((brand or "").strip())) if k]


def canonical_brand(brand, cfg):
    """Tidy brand name for display: "NORRONA" -> "Norrøna", "Strafe Outerwear" -> "Strafe", "Rab USA" -> "Rab"."""
    keys = _vendor_keys(brand)
    # Brands named in "also_keep" too, so "Smith Optics" is "Smith" and "Smith Holt Helmet" becomes "Holt Helmet".
    for brands in list(cfg.get("brand_tiers", {}).values()) + [r.get("brands", []) for r in cfg.get("also_keep", [])]:
        for b in brands:
            bk = brand_key(b)
            if any(k == bk or (len(bk) >= 5 and k.startswith(bk)) for k in keys):
                return b
    return re.sub(r"\s*-\s*past season$", "", (brand or "").strip(), flags=re.I) or ""


_BRAND_SUFFIX = re.compile(r"\s+(?:footwear|outerwear|equipment|apparel|clothing|usa|inc\.?|llc|co\.?|company|"
                           r"(?:sports? )?optics|sunglasses|eyewear|helmets|"
                           r"north america|international|sportswear|gear|running|athletics?|brands?|shoes?|one one)$", re.I)  # HOKA ONE ONE


def _brand_forms(b):
    """"Oboz Footwear North America" -> ["Oboz Footwear North America", "Oboz Footwear", "Oboz"]."""
    forms = [b]
    while (shorter := _BRAND_SUFFIX.sub("", b).strip()) not in ("", b):
        forms.append(shorter)
        b = shorter
    return forms


def unify_brands(items, cfg):
    """One spelling per brand across shops: "Oboz Footwear North America" -> "Oboz", "SALOMON" -> "Salomon",
    "TOPO" -> "Topo Athletic". A suffix like "Footwear" is only dropped when the shorter name is a brand in config or
    seen elsewhere, so "Mountain Equipment" stays."""
    from collections import Counter
    known = {}
    for b in [b for bs in cfg.get("brand_tiers", {}).values() for b in bs] + cfg.get("footwear_brands", []) + \
            [b for r in cfg.get("also_keep", []) for b in r.get("brands", [])]:
        known.setdefault(brand_key(b), b)
    alias = {brand_key(s): b for b in known.values() for s in _brand_forms(b)[1:]}  # "Topo" -> "Topo Athletic"
    seen = {}
    for i in items:
        seen.setdefault(brand_key(i["brand_display"]), Counter())[i["brand_display"]] += 1
    # Prefer the spelling in config, then Mixed Case over ALL CAPS, then the most common.
    pick = {k: max(c, key=lambda s: (s != s.upper(), c[s])) for k, c in seen.items()}
    for i in items:
        keys = [brand_key(n) for n in reversed(_brand_forms(i["brand_display"]))]
        b = next((known[k] for k in keys if k in known), None) or next((alias[k] for k in keys if k in alias), None) \
            or next((pick[k] for k in keys if k in pick), None)
        if b:
            i["brand_display"] = b


_GENDER_WORD = r"(?:(?:men|women|kids|unisex)'?s?|[mw])\s+"


def fix_placeholder_brands(items, cfg):
    """Some shops file items under a vendor that isn't a brand ("RELAY" at Pacers Running) and put the real brand in
    the name: "Women's Saucony Switchback 2". When most of a shop's items under one vendor start with another brand
    seen on the page, that brand is used and taken out of the name."""
    from collections import defaultdict
    config_brands = [b for bs in cfg.get("brand_tiers", {}).values() for b in bs] + cfg.get("footwear_brands", []) + \
        [b for r in cfg.get("also_keep", []) for b in r.get("brands", [])]
    index = {brand_key(b): b for b in config_brands}
    index.update({brand_key(i["brand_display"]): i["brand_display"] for i in items if i["brand_display"]})

    def lead_brand(name):
        m = re.match(rf"\s*({_GENDER_WORD})?(.*)", name, re.I)
        prefix, words = m.group(1) or "", m.group(2).split()
        for n in (3, 2, 1):
            # Not a number: "100% Cashmere Crew" is a fabric, not the eyewear brand 100%.
            if len(words) > n and (k := brand_key(" ".join(words[:n]))) in index and not k.isdigit():
                return index[k], prefix + " ".join(words[n:])
        return None, None

    groups = defaultdict(list)
    for i in items:
        groups[(i["source"], brand_key(i["brand_display"]))].append(i)
    for (_, bk), its in groups.items():
        hits = [(i, *lead_brand(i["name"])) for i in its]
        hits = [(i, b, n) for i, b, n in hits if b and brand_key(b) != bk]
        if len(its) >= 3 and len(hits) >= 0.6 * len(its):
            for i, b, n in hits:
                i["brand_display"], i["name"] = b, n
                i["tier"] = tier_of(b, n, cfg)


def enrich(item, cfg):
    """Discount, type, brand tier, tidy name and brand, shoe type and sizes for one scanned item."""
    item["brand"] = clean_vendor(item.get("brand"))
    item["brand_display"] = canonical_brand(item["brand"], cfg)
    item["name"], item["colour"] = tidy_name(item["name"], item.get("colour"), (item["brand"], item["brand_display"]))
    item["discount"] = round((1 - item["price"] / item["msrp"]) * 100) if item["msrp"] else 0
    item["kind"] = item.get("kind_hint") or kind_of(item["name"], item["category"])
    # Brands kept for their backpacks name many packs by the model alone ("Gregory Maya 20", "Pac 6 H20 Pack").
    if item["kind"] == "other" and is_backpack(item["name"], item["category"]) and any(
            r.get("kind") == "backpacks" and rule_takes_brand(r, item) for r in cfg.get("also_keep", [])):
        item["kind"] = "packs"
    item["tier"] = tier_of(item["brand"], item["name"], cfg)
    # Shops often leave the category blank: an unclassified item sold in shoe sizes is a shoe. In shoe shops that also
    # goes for names that sound like clothing ("Hood River", "Mesa Crew").
    stock = item.get("all_sizes_in_stock") or item["sizes"]
    if item.get("footwear_store"):
        maybe_shoe = item["kind"] in ("other", "tops", "pants")
    else:  # kids' clothing comes in number sizes too
        maybe_shoe = item["kind"] == "other" and item["gender"] != "kids"
    if maybe_shoe and not item.get("kind_hint") and looks_like_shoe_sizes(stock, shoe_shop=bool(item.get("footwear_store"))):
        item["kind"] = "footwear"
    if item["kind"] == "footwear":
        item["shoe_type"] = item.get("shoe_type") or shoe_type_of(f"{item['name']} {item['category']}")
    else:
        item.pop("shoe_type", None)
    if item["kind"] == "packs":  # for config "also_keep" and the page's search
        item["backpack"] = is_backpack(item["name"], item["category"])
    else:
        item.pop("backpack", None)
    g = item["gender"] if item["gender"] in ("men", "women") else None
    rules = cfg.get("sizes", {}).get(g or "men", {})
    wanted = [norm_size(s) for s in rules.get(item["kind"], [])]
    preferred = [norm_size(s) for s in rules.get(f"{item['kind']}_preferred", [])]
    if item["kind"] not in ("tops", "pants", "gloves") or not wanted:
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
    return item


def track(item, state, now_iso, prev_scan):
    """Price history for an item on the page: "NEW" the first time it shows up, "PRICE DROP" when it gets cheaper."""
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
    # Every "<" is written as < so nothing in a product name can close or confuse the page's <script> tag.
    blob = json.dumps(payload, ensure_ascii=False).replace("<", "\\u003c")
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


def prune_state(items_state, days=60):
    """Forget price history for items not seen in `days` days, so the history file doesn't grow forever."""
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    for k, st in list(items_state.items()):
        try:
            if datetime.fromisoformat(st.get("last_seen") or st["first_seen"]) < cutoff:
                del items_state[k]
        except Exception:
            continue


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

    def earlier(match):
        """Last scan's items for a feed or shop that couldn't be read this time, marked as not rechecked.
        Deals not confirmed in the last 3 days are dropped, so a shop that stays down doesn't keep old deals up."""
        cutoff = datetime.now(timezone.utc) - timedelta(days=3)
        out = []
        for i in prev.get("items", []):
            try:
                recent = datetime.fromisoformat(i.get("checked") or prev.get("generated")) >= cutoff
            except Exception:
                recent = False
            if recent and match(i):
                out.append(dict(i, stale=True))
        return out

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
            stale = earlier(lambda i: i.get("feed", i.get("source")) == name)
            sources.append({"name": name, "ok": False, "count": len(stale), "error": str(e)[:200]})
            all_items += stale
    for p in STORE_PROBLEMS:  # single shops inside "Other stores"
        stale = earlier(lambda i: i.get("source") == p["name"])
        sources.append({"name": p["name"], "ok": False, "count": len(stale), "error": p["error"]})
        all_items += stale

    unique = {}
    for i in all_items:  # the same evo product can come from two feeds; keep the first
        unique.setdefault(i["id"], i)
    items = [enrich(i, cfg) for i in unique.values()]
    unify_brands(items, cfg)
    fix_placeholder_brands(items, cfg)

    # Keep watchlist items, plus anything at the collect floor or better; watch-only shops only contribute
    # the brands in brand_tiers (S and A), plus shoe brands' shoes. Shoe shops keep only shoes, from every brand.
    shoe_brands = {brand_key(b) for b in cfg.get("footwear_brands", [])}
    # Brands left out entirely (config "exclude_brands"), matched on the start of the brand name:
    # "Jones" drops Jones, Jones Snowboards and Jones New York.
    excluded = [brand_key(b) for b in cfg.get("exclude_brands", [])]
    # Types kept from every shop whatever the brand tier (config "also_keep"): ski helmets and cashmere sweaters from
    # every brand, goggles and backpacks only from the brands listed ("Smith" also takes "Smith Optics").
    also_keep = cfg.get("also_keep", [])

    def also_kept(i):
        return any(rule_takes_kind(r, i) and rule_takes_brand(r, i) for r in also_keep)

    def keep(i):
        keys = [k for k in (brand_key(i.get("brand")), brand_key(i.get("brand_display"))) if k]
        if any(k.startswith(x) for k in keys for x in excluded):
            return False
        if re.search(r"\brentals?\b", f"{i['name']} {i.get('category', '')}", re.I):  # rental listings aren't for sale
            return False
        if i["watch"]:
            return True
        if i["discount"] < collect - 0.01:
            return False
        if i.get("adults_only") and i["gender"] == "kids":  # the 9060 shops: men's and women's pairs only
            return False
        if i.get("footwear_store"):
            return i["kind"] == "footwear"
        return (not i.get("watch_only") or i["tier"] in ("S", "A") or also_kept(i)
                or (i["kind"] == "footwear" and brand_key(i.get("brand_display")) in shoe_brands))
    items = [i for i in items if keep(i)]
    try:
        ship_min = shipping_minimums(cfg)
    except Exception as e:  # never let this sink a scan
        log(f"free shipping check failed: {e}")
        ship_min = {}
    for i in items:
        # Free shipping when the shop tags the product, or this item alone reaches the shop's free-shipping total.
        mn = ship_min.get(i["source"])
        i["free_ship"] = i.get("ship") == "free" or (i.get("ship") != "no" and mn is not None and i["price"] >= mn)
    for i in items:
        if not i.get("stale"):
            i["checked"] = now_iso  # when the price was last confirmed at the shop
        track(i, state["items"], now_iso, state.get("last_scan"))
    prune_state(state["items"])
    items.sort(key=lambda i: (-i["discount"], i["price"]))
    for s in sources:
        if s["ok"]:
            mine = [i for i in items if i.get("feed", i["source"]) == s["name"] and not i.get("stale")]
            s["count"] = sum(1 for i in mine if not i["below_threshold"])
            s["watching"] = sum(1 for i in mine if i["watch"])
    state["last_scan"] = now_iso
    payload = {"generated": now_iso, "threshold": threshold, "collect_from": collect,
               "sources": sources, "items": items,
               "brand_tiers": cfg.get("brand_tiers", {}),
               "default_brand_tier": cfg.get("default_brand_tier", "S"),
               "watchlist": [w["label"] for w in cfg.get("watchlist", [])],
               "scan_api": cfg.get("scan_api", ""),
               "free_ship_over": {k: v for k, v in ship_min.items() if v is not None}}  # the Scan button's relay (relay/worker.js); empty = no button
    STATE_PATH.write_text(json.dumps(state, indent=1), encoding="utf-8")
    DEALS_PATH.write_text(json.dumps(payload, indent=1, ensure_ascii=False), encoding="utf-8")
    write_page(payload)
    VERSION_PATH.write_text(json.dumps({"generated": now_iso}), encoding="utf-8")
    deals = [i for i in items if not i["below_threshold"]]
    log(f"scan done: {len(deals)} deals at {threshold:.0f}%+, {len(items)} items at {collect:.0f}%+, "
        f"{len(STORE_PROBLEMS)} shops couldn't be read -> {PAGE_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
