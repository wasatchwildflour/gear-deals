"""What a product is: its maker, type, gender, sizes, materials and condition.

Shops describe the same thing in many ways, so everything here is read from the clues they give: the name, the shop's
category, its tags, the options (sizes, colours) and the description. Only uses the Python standard library.
"""

import collections
import functools
import html
import re
import unicodedata


def tag_list(tags):
    """A product's tags in lower case. Shops give them as a list or as "one, two"."""
    return [t.strip().lower() for t in (tags if isinstance(tags, list) else str(tags or "").split(","))]


# ---------------------------------------------------------------- brands

@functools.lru_cache(maxsize=None)
def brand_key(s):
    """"Arc'teryx" / "Arcteryx" -> "arcteryx"; "Norrøna" -> "norrona"."""
    s = unicodedata.normalize("NFKD", s or "").replace("ø", "o").replace("Ø", "o")
    return re.sub(r"[^a-z0-9]", "", s.encode("ascii", "ignore").decode().lower())


def clean_vendor(v):
    """Store vendor field -> brand: drops season codes ("F26 Flylow Gear" -> "Flylow Gear") and broken characters."""
    v = (v or "").replace("\ufffd", "").replace("_", " ").strip()
    v = re.sub(r"^(?:FW|SS|AW|HO|SP|FA|[FS])\d{2}\s+", "", v)
    return re.sub(r"\s*-\s*past season$", "", v, flags=re.I)


_BRAND_SUFFIX = re.compile(r"[\s,-]+(?:footwear|outerwear|equipment|equipm|apparel|clothing|outdoors?|usa?|u\.s\.(?:a\.)?|inc\.?|llc|co\.?|company|"
                           r"corp(?:oration)?\.?|group|products|packs|(?:sports? )?optics|sunglasses|eyewear|helmets|gloves|socks|underwear|poles|bibs|jackets?|"
                           r"north america|na|international|sportswear|sports?|gear|running|athletics?|brands?|shoes?|boots?|bindings|"
                           r"skis?|snow|snowboards?|snowboarding|cross country|online|utility|numeric|designs|denim|buoyancy|one one|[fs]\d\d)$", re.I)  # HOKA ONE ONE


@functools.lru_cache(maxsize=None)
def _brand_forms(b):
    """"Oboz Footwear North America" -> ("Oboz Footwear North America", "Oboz Footwear", "Oboz")."""
    forms = [b]
    while (shorter := _BRAND_SUFFIX.sub("", b).strip()) not in ("", b):
        forms.append(shorter)
        b = shorter
    if m := re.search(r"\bby (\S.*)", forms[0]):  # "Papillio by Birkenstock"
        forms.append(m.group(1))
    return tuple(forms)


# Vendor fields that name a distributor, a parent company or a stock code instead of the maker. The product's name says it.
_NOT_A_MAKER = re.compile(r"equip outdoor|amer sports|oberalp|^deckers$|^relay$|^third party$|^(?:pata|tnf?)$|^nordica1$", re.I)
_ALIASES = {"casualexpressapparel": "InCashmere", "atmanthonythomasmelillo": "ATM"}
_LEAD_GENDER = re.compile(r"\s*((?:(?:men|women|kids|boys|girls|unisex)['’]?s?['’]?|[mw])\s+)?(.*)", re.I | re.S)


def maker_of(vendor):
    """The maker in a vendor field, for a brand that isn't in config; "" when the field names somebody else."""
    v = clean_vendor(vendor)
    return "" if _NOT_A_MAKER.search(v) else _ALIASES.get(brand_key(v), v)


_MAKES = {"darntough": "accessories", "turtlefur": "accessories", "skida": "accessories", "yaktrax": "camp", "kahtoola": "camp", "hillsound": "camp"}


class BrandBook:
    """The brands in brands.json: how each is spelled, its rating, and what the page shows from it."""

    def __init__(self, cfg):
        brands, rules = cfg.get("brands", {}), cfg.get("also_keep", [])
        self.info = {brand_key(b): {"name": b, **x} for b, x in brands.items()}
        self.rules = rules
        self.kinds_from_anyone = {r["kind"] for r in rules if not r.get("brands")}
        self.excluded = [brand_key(b) for b in cfg.get("exclude_brands", [])]
        # "show": "all" (everything it makes) or "shoes". Without it a brand is only rated: it's on the page through also_keep
        # or a shoe shop.
        self.followed = {k for k, x in self.info.items() if x.get("show") == "all"}
        self.shoe_keys = {k for k, x in self.info.items() if x.get("show") == "shoes"}
        self.shoemakers = self.shoe_keys | {k for k, x in self.info.items() if x.get("shoemaker")}
        named = [b for r in rules for b in r.get("brands", [])]
        self.names = list(dict.fromkeys([b for b, x in brands.items() if x.get("show")] + named))
        self.by_key = {}
        for b in self.names:
            for spelling in (b, *brands.get(b, {}).get("also", ())):
                self.by_key.setdefault(brand_key(spelling), b)
            if b.startswith("The "):
                self.by_key.setdefault(brand_key(b[4:]), b)
        # Half of the name in the vendor field and the rest in the product's: "Adidas" and "Terrex Swift R3 GTX", "Mountain"
        # and "Mountain Khakis - Men's Shorts".
        self.halves = collections.defaultdict(list)
        for b in self.names:
            if " " in b and not b.startswith("The "):
                self.halves[brand_key(b.split()[0])].append((b.split(None, 1)[1].lower(), b))
        self._cache = {}

    def of_vendor(self, vendor):
        """The brand in brands.json a vendor field names, or "": "NORRONA" -> "Norrøna", "Rab USA" -> "Rab". Only by its full
        name, one listed under "also", or with a word like "USA" or "Skis" behind it: "Smith & Wesson" isn't Smith."""
        if vendor not in self._cache:
            keys = map(brand_key, _brand_forms(clean_vendor(vendor)))
            self._cache[vendor] = next((self.by_key[k] for k in keys if k in self.by_key), "")
        return self._cache[vendor]

    def rating(self, name):
        """What brands.json says about a brand, under whatever name the page shows it: {"tier": "A", "about": "..."} or {}."""
        return next((self.info[k] for k in map(brand_key, _brand_forms(name)) if k in self.info), {})

    def lead(self, title, extra=None):
        """(brand, rest of the name) when a product's name starts with a known brand: "Women's Saucony Switchback 2" ->
        ("Saucony", "Women's Switchback 2"). extra: more brands to know, {key: name}."""
        gender, rest = _LEAD_GENDER.match(title or "").groups()
        words = rest.split()
        for n in (3, 2, 1):
            k = brand_key(" ".join(words[:n])) if len(words) > n else ""
            b = self.by_key.get(k) or (extra or {}).get(k)
            # Not a number ("100% Cashmere Crew" is a fabric, not the eyewear brand 100%), "On" only before its shoes, and the
            # "Liberty" helmet is Smith's: Liberty makes skis.
            if b and not k.isdigit() and (k != "on" or re.match(r"cloud|(?:the )?roger", " ".join(words[1:3]), re.I)) \
                    and not (k == "liberty" and re.search(r"\bhelmet", rest, re.I)):
                return b, (gender or "") + " ".join(words[n:])
        return "", title

    def of(self, vendor, title="", shop=""):
        """(name, key) of a product's maker when it's a brand the page follows, else ("", ""). The name of the product is used
        when the vendor field is empty, or is the shop itself or a distributor."""
        b = self.of_vendor(vendor)
        if not b:
            k, sk = brand_key(clean_vendor(vendor)), brand_key(shop)
            b = next((whole for rest, whole in self.halves.get(k, ()) if re.search(rf"\b{re.escape(rest)}\b", title, re.I)), "")
            if not b and (not k or _NOT_A_MAKER.search(vendor) or len(k) >= 4 and sk and (sk.startswith(k) or k.startswith(sk))):
                b = self.lead(title)[0]
        return (b, brand_key(b)) if b else ("", "")

    def kind_of(self, name, category, bkey):
        """gear.kind_of, plus the packs of brands kept for their backpacks: many are named by the model alone ("Gregory
        Maya 20", "Pac 6 H20 Pack")."""
        kind = kind_of(name, category)
        if kind in ("tops", "footwear", "other") and (bkey in _MAKES or bkey == "smartwool" and re.search(r"\bcushion\b", name, re.I)):
            return _MAKES.get(bkey, "accessories")
        if kind in ("other", "camp") and bkey not in self.followed and self.kept_kind("packs", bkey, True) and is_backpack(name, category):
            return "packs"
        return kind

    def is_excluded(self, *names):
        """Brands left out entirely (config "exclude_brands"), matched on the start of the name: "Jones" drops Jones,
        Jones Snowboards and Jones New York."""
        return any(brand_key(n).startswith(x) for n in names if n for x in self.excluded)

    def kept_kind(self, kind, bkey, backpack=False):
        """Whether config "also_keep" shows this type from this brand, followed or not: ski helmets and cashmere
        sweaters from every brand, Smith goggles, Gregory backpacks."""
        for r in self.rules:
            fits = kind == "packs" and backpack if r["kind"] == "backpacks" else kind == r["kind"]
            if fits and (not r.get("brands") or bkey in map(brand_key, r["brands"])):
                return True
        return False


def unify_names(counts):
    """One spelling for each brand that isn't in config: {"MIZUNO": "Mizuno", "Puma Footwear": "Puma"}. counts: {name:
    times used}. A word like "Footwear" is only dropped when the shorter name is used too, so "Mountain Equipment" stays."""
    seen = {}
    for name, n in counts.items():
        if brand_key(name):
            seen.setdefault(brand_key(name), collections.Counter())[name] += n
    # Mixed Case over ALL CAPS, then the most common. "BRUNELLO CUCINELLI" -> "Brunello Cucinelli"; short ones (EMS) stay.
    pick = {k: max(c, key=lambda s: (s != s.upper(), c[s])) for k, c in seen.items()}
    pick = {k: s.title().replace(" Von ", " von ") if s == s.upper() and len(k) > 4 and s.replace(" ", "").isalpha() else s for k, s in pick.items()}
    return {name: next(pick[k] for k in map(brand_key, reversed(_brand_forms(name))) if k in pick)
            for name in counts if brand_key(name)}


# ---------------------------------------------------------------- types

# Item types, checked in order; the first pattern that matches wins. Gear words that never name clothing
# come first ("Ski Pack", "Boot Bag", "Step On Binding"), then gloves, shoes and clothing, and last the broad
# words ("ski", "snowboard") that also turn up in clothing names like "Ski Pant".
_KIND_RULES = [
    # "Cap MW Bottoms" is Patagonia's Capilene Midweight, not a cap.
    ("accessories", r"\blaces\b|shoelace|insoles?\b|\bdryers?\b|(?<!soft )footbed|\bsocks?\b|\bhats?\b|"
                    r"\bcaps?\b(?! sleeve| rock\b| mw\b| lw\b| tw\b| ew\b| sw\b| air\b| cool\b| thermal\b| mid ?weight| light ?weight)|toque|beanie|"
                    r"bandana|neck ?gaiter|gaiters?\b|headband|headwear|balaclava|\bbuff\b|\bscarf|\bvisor\b|brimmer|"
                    r"trucker(?! jacket)|sunglass|eyewear|\bbelts?\b|wallet|keychain|sticker|(?<!berry )\bpatch\b|gift card|ear ?warmer|"
                    r"neck ?warmer|face ?mask|\bhijab|\b(?:arm|ez|upf|uv|sun|calf|leg) sleeves?\b(?! (?:shirt|top|tee|hood))|\bwarmers?$|(?:arm|leg) warmers?|\bpoms?$|ear ?band|\bsuspenders?\b|"
                    r"\b(?:neck|face|head|multi|merino|fleece|comfort\b.*|tubular\b.*) ?tube\b(?! top)|neckwear|neckband|snap ?back\b|strap ?back\b|ball ?cap\b|watch ?cap\b|sombrero|"
                    r"\b(?:foam|micro|trucker) dome\b|\bwristbands?\b|\bno[- ]show\b.*\bpack\b|\b(?:quarter|crew|ankle) \d-?pack\b"),
    ("camp", r"\btents?\b(?! mule)|sleeping|(?<!brick )\bquilts?\b|hammock|\bbivy\b(?!.*\b(?:vest|jacket)\b)|\bstoves?\b|cookware|cook ?set|\bpots?\b|\bmugs?\b|\bcups?\b|"
             r"bottles?\b|headlamp|lantern|flashlight|\bchairs?\b(?! ?lift)|\btables?\b|ground ?cloth|footprint|\btarps?\b|"
             r"trekking poles?|hiking poles?|carabiner|quickdraw(?!.*probe)|harness|\bropes?\b|belay(?! (?:blue|red|gr[ea]y|green))|(?<!/)(?<!pink )\bchalk\b(?!\s?/)|camalot|\bdynex\b|\b[1-6] ?p\b|crampon|ice axe|ice tool|"
             r"\bcams?\b|\bice screws?\b|cordelette|climbing gear|water filter|purifier|\bknife|multi-?tool|first aid|bear (can|canister|spray)|"
             r"\btrowel|\bpillows?\b|\bstoppers?\b|\btowels?\b|bouldering|quickpack|nylon runner|\bbatter(?:y|ies)\b|pocket spike"),
    ("packs", r"backpacks?\b|(?<!\d-)(?<!\d )\bpacks?\b(?! out)|daypack|duffel|duffle|\bbags?\b|\btotes?\b|\bslings?\b|luggage|"
              r"hip ?pack|fanny|waist ?pack|cross ?body|\bclutch\b|(?:carry-?on|split|wheeled|duffle?) roller|\broller \d+ ?l\b|hydration|(?<!mons )(?<!nepal )\bcubes?\b|stuff ?sack|dry ?bag|\bpouch|\bcases?\b|organizer"),
    # EST / Re:Flex / Step On bindings are Burton's; "Step On" boots are caught under footwear below.
    ("snow", r"bindings?\b|\best\b|re:flex|helmet|goggle|avalanche|\bavy\b|\bbeacons?\b|transceiver|\bprobes?\b|shovel|airbag|"
             r"splitboard|snowshoe|climbing skins?|\bskins\b|ski straps?|\bwax\b|tuning|\bpoles?\b(?! vault)|stomp pad|leash|ski lock|\bbrakes?\b|channel surfer"),
    ("footwear", r"\b(?:trail|vapor) glove\b"),  # Merrell's
    ("gloves", r"(?<!fox)glove|mitt(?!ed|ee)|\bglittens?\b"),  # not "Foxglove", a colour, or "Committed"
    ("footwear", r"footwear|shoe|boots?\b(?! (?:pants?|cut|leg)\b)|bootie|sandal|step on\b|\bboa\b|slipper|\bclogs?\b|sneaker|\bslides?\b|"
                 r"flip[- ]?flops?|\b(?:high|low|mid)[- ]tops?\b|\bmoc\b|moccasin|loafer|chukka|\bmules?\b|trainer|\bcleats?\b|\bvectiv\b|\bhoji (?:free|pro|px)\b(?!.*(?:jacket|pant))|"
                 r"\bmach ?1\b|\bcochise\b|\bhawx\b|\bs/?pro (?:alpha|supra|[hlm]v)\b|\bshift (?:pro|alpha)\b"),
    ("tops", r"short[- ]sleeve|\bss\b|t-shirt|\btee\b"),
    ("pants", r"pant|\bpnts?\b|\bbib|\bshorts?\b|bottom|\btights?\b|chino|jogger|legging|liner \d|skirt|skort|overalls?\b|baggies|"
              r"\btrunks?\b|boardshort|\bbermudas?\b|boxer|\bbriefs?\b|capri|\bjeans?\b|\blongs\b|trousers?\b|dungarees?\b|\bthongs?\b|\bhipsters?\b|\bundies\b|"
              r"\bwide[- ]?legs?\b|\bstraight legs?\b|\bwaders?\b|\bstocking ?foot\b|\bdenim\b(?! (?:jacket|shirt|vest|hat|cap|trucker|tote|bag))"),
    ("tops", r"jacket|\bjkt\b|shell|hood|vest|fleece|\btops?\b|shirt|sweater|parka|anorak|insulat|\bdown\b|"
             r"synthetic|softshell|windbreaker|button|midlayer|mid-layer|base ?layer|puffy|puffer|flannel|marsupial|pull[- ]on\b|\bpile\b|\bls\b|coat|\bcrew|polo|long[- ]sleeve|"
             r"henley|zip|turtle ?neck|mock ?neck|dress|jumpsuit|\brompers?\b|onesie|pullover|cardigan|\btanks?\b|\bbras?\b|singlet|bikini|swimsuit|"
             r"one[- ]piece|rash ?guard|jersey|tunic|\bcami\b|camisole|\bblouse|snowsuit|race suit|trench|triclimate|\bbomber\b|tankini|wet ?suit|(?:full|spring|snow|ski|rain) ?suit\b|"
             r"\bsleeveless\b|\bhalter\b|racerback|crossback|turtle?neck|longsleeve|\bjumper\b|\bfirst layer\b|\blong[- ]t\b|"
             r"\b(?:lifa|merino|cotton|24/7|class v)\b.*\bset\b"),
    ("snow", r"\bskis?\b|snowboards?\b|\bboards?\b|\bsled\b"),
    # Last resort, for gear the name doesn't explain ("Lost Arrow Pitons" in "Climbing & Mountaineering",
    # "Spot 400" headlamps in "Backpacking & Camping"). Climbing shoes and mountaineering boots matched footwear above.
    ("camp", r"\bcamping\b|mountaineering|\bclimbing\b|big wall"),
    ("pants", r"\d(?:\.\d)?\s?(?:\"|”|″|''|-?inch\b)(?: [a-z -]+)?$"),  # an inseam: "Tried N' True 5""
    ("tops", r"\bcrop\b|\bsuit\b|\bt(?: \d)?$|\bknit\b"),  # "Court T 2"
]


def is_clothing(name, category=""):
    """Names that end in a garment, or a category that says so: "Women's Long Roga 6" Short", "Apparel"."""
    return bool(re.search(r"\b(?:shorts?|pants?|tights?|leggings?|jacket|vest|bra|tank|tee|t-shirt|hood(?:ie|y)|skirt|capris?|singlet|jersey)$",
                          name.strip(), re.I) or re.search(r"\bapparel$|\bclothing\b", category, re.I))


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
    ("Snowboard boots", r"snowboard[^,>]*\bboots?\b|\bboots?\b[^,>]*snowboard|\bstep[- ]?on\b|\bsplitboard|\b(?:photon|felix|mint|swath|limelight|"
                        r"highshot|waverange|grom|vista|pearl|ivy|launch|dialogue|malamute|titan|faction|kiana)\b.*\bboa\b"),
    ("Cross-country boots", r"prolink|\bnnn\b|\bsns\b|\bnordic\b|cross[- ]country (?:ski |touring )?boots?|\bxc\b.*\bboots?|(?:skate|classic|combi|skiathlon) (?:ws |ski |boa )*boots?|"
                            r"skiathlon|speedmax|x-ium|\burban sport\b"),
    ("Ski boots", r"\bskis? boots?\b|touring boots?|\bat boots?\b|alpine boots?|hawx|mach ?1|mach (?:boa|sport)|cochise|hoji|zero g\b|\bs/?pro\b|"
                  r"\bs/max\b|shift alpha|\bradical\b.*\bboot|\brace boots?\b|\b(?:promachine|speedmachine|strider|dobermann|mindbender|backland carbon)\b"),
    ("Slippers", r"slipper|\bmoc\b|moccasin|bootie|hut shoe"),
    ("Sandals & water", r"\bwading\b|\bpowerlock\b|\bg[34]\b.*\bboots?\b|sandal|deck shoe|drainage|\bslides?\b|flip[- ]?flop|water shoe|amphib|newport|\bclogs?\b|recovery shoe|\boofos\b"),
    ("Climbing & approach", r"approach|climbing shoe|\bdrago\b|\bskwama|\bmiura|\bkatana\b|\btarantula|\bgecko (?:lt|guide)\b|\bkragg|\bkonseal|via ferrata|bouldering"),
    ("Rain & work boots", r"rain boot|deck boot|muck|\bwellies|work boot|safety toe|steel toe|composite toe|alumin(i)?um toe|carbon[- ]fiber toe|\besd\b|legacy|ankle deck|pull[- ]?on"),
    ("Winter & snow boots", r"winter|snow ?boot|apr[eè]s|pac boot|(?<!non-)(?<!non )insulated|thinsulate|primaloft|\bwarm\b|cold[- ]weather|-\d+\s?°|\bpowder\b|\bice\b|icebug|snowpack|\bsorel\b|\bbaffin\b|\bkamik\b"),
    ("Trail running", r"trail[- ]?run|trail shoe|trail glove|\bnorvan|\bvertex\b|\btimp\b|\bolympus(?! mons)|mont blanc|experience wild|\bsuperior\b|\bskyterra|\bamplux|\bspeedgoat|\bperegrine|\blone peak|\bspeedcross|\bsense ride|\bmafate|\btorrent|\bcascadia|\bbushido|\bakasha|"
                      r"\bjackal|\bprodigio|ultra raptor|\bkaracal|\blycan\b|\blevante\b|\btecton|\bchallenger\b|\bzinal|\bstinson|\bcaldera|"
                      r"\bcatamount|\bdivide\b|\bxodus|\b(?:ride|blaze|excursion|canyon) tr\b|\bhierro|more trail|\btrabuco|gel-venture|"
                      r"\bwildhorse|\bzegama|\bkiger\b|agravic|cloud(?:ultra|vista|venture)|\bspeedland|\bgl:|\bvectiv\b|ribelle run|"
                      r"agility peak|\bmtl\b|ultraventure|mtn racer|terraventure|pulsar trail|s/lab genesis|\bthundercross"),
    ("Running", r"\brun\b|running|runner|\bspikes?\b|cross[- ]country (?:shoe|racing)|fuelcell|metaspeed|adizero|superblast|magic speed|vaporfly|alphafly|zoom fly|deviate|\bvanish\b|\btorin\b|\brivera\b|\bparadigm\b|\broad\b|marathon|racing|\brace\b|clifton|bondi|ghost\b|pegasus|novablast|kayano|\bcloud|gel-|\bglycerin|\bendorphin|\b1080\b|\b880\b|\brebel\b|escalante|\bvia olympus"),
    ("Hiking", r"\bhik|\btrek|backpack|mountaineer|alpine|\bmid\b.*(gtx|gore|wp|waterproof)|(gtx|gore|wp|waterproof).*\bmid\b|\brenegade|\bmoab|\bx ultra|\bquest\b|\bsawtooth|\bbridger|\btargh|\bzodiac|\bcamino|\bnovo\b|trail boot"),
    ("Casual & lifestyle", r"sneaker|lifestyle|casual|chukka|loafer|chelsea|everyday|oxford|derby|\bslip[- ]on|\bboat shoe|\bwalk|\btravel|\bcourt\b|\bskate|\bvans\b|\bboots?\b"),
]


# For tags and descriptions only plain words count: "Fall/Winter footwear" is a season, "wash in warm water" no winter boot,
# "off-road traction" no road running, "slippery" no slipper, and "superior grip" no Altra Superior.
_SHOE_WORDS = [
    ("Snowboard boots", r"snowboard boots?\b"),
    ("Cross-country boots", r"nordic boots?\b|cross[- ]country (?:ski )?boots?\b|\bprolink\b|\bnnn\b"),
    ("Ski boots", r"\bski ?boots?\b|touring boots?\b"),
    ("Slippers", r"\bslippers?\b|\bmoccasins?\b"),
    ("Sandals & water", r"\bsandals?\b|flip[- ]?flops?\b|\bwater shoes?\b|\bclogs?\b|recovery (?:shoe|footwear|sandal)|\bslides\b"),
    ("Climbing & approach", r"climbing shoes?\b|approach shoes?\b|\bapproaches\b"),
    ("Rain & work boots", r"rain ?boots?\b|work (?:boots?|shoes?)\b|(?:safety|steel|composite)[- ]toe\b|\bwellies\b|deck boots?\b"),
    ("Winter & snow boots", r"(?<!/)(?<!/ )\bwinter (?:boots?|hik\w+)\b|snow ?boots?\b|(?<!non-)(?<!non )\binsulated\b|thinsulate|primaloft|"
                            r"cold[- ]weather|apr[eè]s[- ]ski"),
    ("Trail running", r"\btrail[- ]?run(?:s|ning|ners?)?\b|\btrail shoes?\b"),
    ("Running", r"\brunning\b(?! errands| around| late)|\brunners?\b|\bmarathon|\brace[- ]day\b|\bcross[- ]country\b"),
    ("Hiking", r"\bhik(?:es?|ing|ers?)\b|\btrekking\b|\bbackpacking\b|mountaineering"),
    ("Casual & lifestyle", r"\bcasual\b|lifestyle|\beveryday\b|sneakers?\b|\bchukkas?\b|\bloafers?\b|\bchelseas?\b|\boxfords?\b|\bslip[- ]ons?\b|"
                           r"\bboat shoes?\b|\bwalking\b|\btravel\b|\bboots?\b"),
]
_FIELD_SHOES = r"\bsoccer\b|\bfootball\b|\bbaseball\b|\bsoftball\b|\bbasketball\b|\bvolleyball\b|\bgolf\b|\bcleats?\b|\b[fams]g(?:/[amt]g)?\b"


def shoe_type_of(name, *more, default=None):
    """Shoe type from the most reliable text first: name and category, then tags, then description."""
    name = (name or "").lower()
    if re.search(_FIELD_SHOES, name):
        return "Other shoes"
    for text, types in [(name, _SHOE_TYPES), *((re.sub(r"<[^>]+>|[_:]", " ", (t or "").lower()), _SHOE_WORDS) for t in more)]:
        for label, pat in types:
            if re.search(pat, text):
                return label
    return default or "Other shoes"


_WEAK_RULES = 3  # the last rules in _KIND_RULES ("climbing", "crop") only count when nothing else matched


# "Trolling Pack Fleece Lined Ankle Deck Boot", "Trail Glove 8 Running Shoes": what a name ends with is what it is. Not a
# package ("Snowboard + Bindings + Boots").
_ENDS_IN_SHOE = re.compile(r"^[^+&]*\b(?:boots?|shoes?|sneakers?|sandals?|slippers?|clogs?|booties|chukkas?)\s*"
                           r"(?:[-–—|(,].*|(?:20)?\d\d(?:/\d\d)?\s*(?:-.*)?)?$")


# What shoe departments sell besides shoes, and dresses filed under "Skirts & Dresses": here the name tells, not the category.
_NAME_TELLS = [("tops", r"\b(?:dress|jumpsuit|romper)\b(?! (?:shoe|boot|sandal|sock|pant|short))"),
               ("camp", r"footwear traction|traction (?:device|cleat|aid)|(?:micro|nano)spikes?\b|yaktrax|(?:flex|free)steps?\d?\b|\bcrampons?\b"),
               ("accessories", r"\bgaiters?\b|\bjibbitz\b|\binsoles?\b|(?<!soft )footbed|^laces?\b(?! up)|shoe ?laces|\bsocks\b|\bsock\b(?=$| \d{4}|\s*[-–(])")]


# Clothing is what its name ends in, wherever a shop files it: "Llama Patch Pullover Hoodie", "Nano Puff Brick Quilt Jacket - Men's".
_WHO_AND_LENGTH = r"(?:wo)?men['’]?s?|wmns|kids['’]?|youth|boys['’]?|girls['’]?|unisex|[mw](?:['’]s)?|reg(?:ular)?|short|long|tall|closeout"
_ENDS_IN_CLOTHES = [(kind, re.compile(rf"^[^+&]*\b(?:{words})(?:\s+(?:{_WHO_AND_LENGTH}))*\s*(?:[-–—|(,].*|(?:20)?\d\d(?:/\d\d)?\s*(?:-.*)?)?$")) for kind, words in (
    ("tops", r"jackets?|jkt|parka|anorak|hoody|hoodie|pullover|sweater|sweatshirt|shirt|t-shirt|tee|coat|cardigan|henley|bra|singlet|(?:crew|tank|zip) top|"
             r"(?:1/[24]|1[24]|[¼½]|half|quarter|full)[- ]?zip"),
    ("pants", r"pants?|pnts?|bibs?|joggers?|tights?|leggings?|shorts|capris|waders"))]


def kind_of(title, category):
    """Classify by the retailer's category first, then by the product name. The weak last rule is tried only after
    both, so "Alpine Pant" in a shop's "Climbing & Mountaineering" category is still pants."""
    title, category = title.lower().strip(), category.lower()
    if _ENDS_IN_SHOE.match(title) and not re.search(r"\bbags?\b|dryer|spray|laces|binding|\bfor\b", title):
        return "footwear"
    if re.search(r"sleeping ?bag", category):
        return "camp"
    for kind, pattern in _ENDS_IN_CLOTHES:
        if pattern.match(title):
            return kind
    for kind, pat in _NAME_TELLS:
        if re.search(pat, title):
            return kind
    # Categories like accessories or base layers hold many kinds of item, so the name goes first for those.
    ambiguous = re.search(r"accessor|base ?layer|underwear|synthetic|down\b|insulated$|race suit|hard ?goods", category)
    texts = (title, category) if ambiguous else (category, title)
    for rules in (_KIND_RULES[:-_WEAK_RULES], _KIND_RULES[-_WEAK_RULES:]):
        for text in texts:
            for kind, pat in rules:
                if re.search(pat, text):
                    return kind
    return "other"


# Skis and ski boots are often listed by model name alone ("Mindbender 96 C", "Speedmachine 3 130 S"). For the companies
# that make them, the sizes tell: lengths in cm ("166", "177 (40-55)") and boot sizes ("26.5", "27/27.5").
_SKI_MAKERS = set("alpina armada atomic blackcrows blizzard dalbello dps dynafit dynastar elan faction fischer head icelantic k2 kastle lange "
                  "liberty line madshus marker movement nordica phaenom rossignol roxa salomon scarpa scott stockli tecnica volkl zag".split())
_NORDIC_BOOTS = {"alpina", "atomic", "fischer", "madshus", "rossignol", "salomon"}


def kind_by_size(bkey, sizes):
    """"snow" for skis, "ski boots" or "boots" for boots that don't say so, else None."""
    if bkey not in _SKI_MAKERS and bkey != "lasportiva":
        return None
    nums = [float(m.group(1)) for s in sizes if (m := re.match(r"\s*(?:eu\s*)?(\d{2,3}(?:\.\d)?)(?![\d\"])", s or "", re.I))]
    if not nums or len(nums) < len(sizes):
        return None
    if min(nums) >= 100 and max(nums) <= 215:
        return "snow"
    if bkey in ("lasportiva", "scarpa") and min(nums) >= 34 and max(nums) <= 50:
        return "boots"
    if min(nums) >= 22 and max(nums) <= 32.5 or bkey in _NORDIC_BOOTS and min(nums) >= 34 and max(nums) <= 50:
        return "ski boots"
    return None


def ski_boot_type(bkey, sizes, said):
    """The type of a ski maker's boot by its sizes, whatever the shop calls it: 27.5 is a foot in centimetres, so an alpine or
    touring boot, and EU 42 a cross-country one."""
    if bkey not in _SKI_MAKERS and bkey != "lasportiva" or said == "Snowboard boots":
        return said
    nums = [float(m.group(1)) for s in sizes if (m := re.match(r"\s*(?:eu\s*)?(\d{2}(?:\.\d)?)(?![\d\"])", s or "", re.I))]
    if nums and min(nums) >= 21 and max(nums) <= 32.5:
        return "Ski boots"
    if said == "Ski boots" and bkey in _NORDIC_BOOTS and nums and min(nums) >= 34:
        return "Cross-country boots"
    return said


# Children's models that don't say so.
_KIDS_MODELS = {"giro": r"\bcr[uü]e\b|\blaunch\b|\bspur\b|\bbuzz\b|slingshot", "smith": r"daredevil|\bgambler\b|\brascal\b|\bsidekick\b|\bsnowday\b", "poc": r"\bpocito\b",
                "sweetprotection": r"\bblaster\b", "k2": r"^(?:illusion|entity)\b(?!.*\bski)", "bogs": r"\bskipper\b|\bbaby bogs\b", "anon": r"^(?:rime|burner)\b"}


def is_kids_model(bkey, name):
    return bkey in _KIDS_MODELS and bool(re.search(_KIDS_MODELS[bkey], name, re.I))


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
    for text in (" , ".join(tag_list(tags)), body):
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
    tag_set = set(tag_list(tags))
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
    tag_text = " , ".join(tag_list(tags))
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


# ---------------------------------------------------------------- materials

def specs_of(description, title="", tags=""):
    """"gore-tex" and "insulated", for the page's Material filter. Insulation is judged from the product's own name and
    description only: store tags and categories mislabel shells (e.g. "Boarding Insulated Pants" on a shell pant)."""
    desc, title = (description or "").lower(), (title or "").lower()
    out = []
    if re.search(r"gore[- ]?tex", f"{desc} {title} {(tags or '').lower()}"):
        out.append("gore-tex")
    # Named insulation in the description (not "layer it over insulated pieces"), or 'insulated' in the name.
    if re.search(r"\binsulated\b|thermagraph|macai|\bpuff", title) or re.search(
            r"primaloft|thinsulate|coreloft|heatseeker|warmflight|thermogreen|thermo\s?\d{2,3}\b|peakfill|thermagraph|"
            r"(synthetic|mapped|down) insulation", desc) or insulation_grams(desc):
        out.append("insulated")
    return out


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
               ("Down", r"\b\d{3}[- ]?fill|goose down|duck down|(?<!synthetic )(?<!faux )\bdown insulation")]


_GRAMS = [re.compile(rx) for rx in (
    r"(?<![\d.,])(\d{2,4})\s?-?\s?g(?:rams?|sm|s)?\b[^.|:;]{0,25}(?:insulation(?!\s*:)|primaloft|fill|coreloft|thinsulate|synthetic(?! insulation ?:))",
    r"insulation[^.|;]{0,25}?(?<![\d.,])\b(\d{2,4})\s?-?\s?g(?:rams?|sm|s)?\b")]


def insulation_grams(text):
    """How heavy the insulation is, as makers say it: 40, 60 or 133 grams per square metre, up to 1000 in boots; else 0.
    Other numbers near the word are a whole jacket's weight ("422g"), its fabric's ("215gsm. Insulation: ..."), grams per
    square foot ("11g") or how well a shell breathes ("20,000 g")."""
    for rx in _GRAMS:
        for m in rx.finditer(text):
            n = int(m.group(1))
            if (n % 5 == 0 or n in (33, 68, 133)) and (20 <= n <= 250 or n in (300, 400, 600, 800, 1000)):
                return n
    return 0


def tech_of(description, title=""):
    """Short technology labels, e.g. ['GORE-TEX Pro', '3L', 'PrimaLoft 60g', 'RECCO'], ['Down 800-fill']."""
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
    if ins == "Down":
        fill = re.search(r"\b([4-9]\d0|1000)\+?[- ]?(?:fill|fp\b)", t)
        out.append(f"Down {fill.group(1)}-fill" if fill else "Down")
    elif (grams := insulation_grams(t)) or ins:
        out.append((ins or "Insulated") + (f" {grams}g" if grams else ""))
    elif re.search(r"\binsulated\b", title.lower()):
        out.append("Insulated")
    if re.search(r"\brecco\b", t):
        out.append("RECCO")
    return out


_TECH_ORDER = [lab for lab, _ in _GORE + _MEMBRANES] + ["3L", "2L"] + [lab for lab, _ in _INSULATION] + ["Insulated", "RECCO"]


def merge_tech(shops, need=1):
    """One product's technology labels from several shops' descriptions, saying each thing once and as exactly as any shop
    does: "PrimaLoft 60g" and not "PrimaLoft" as well. At least `need` shops must mention it."""
    said, exact = collections.Counter(), {}
    for labels in shops:
        for lab in labels:
            base = re.sub(r" \d+(?:g|-fill)$", "", lab)
            said[base] += 1
            exact.setdefault(base, collections.Counter())[lab] += lab != base
    def one_of(labels, plain=None):
        """Keep the label most shops use; the plain one only if there's no other."""
        found = sorted((x for x in labels if x in said), key=lambda x: (x != plain, said[x]), reverse=True)
        for x in found[1:]:
            said[found[0]] += said.pop(x)
    one_of([lab for lab, _ in _GORE], plain="GORE-TEX")
    one_of(["3L", "2L"])
    if any(lab in said for lab, _ in _INSULATION):
        said.pop("Insulated", None)
    return [exact[x].most_common(1)[0][0] if any(exact[x].values()) else x for x in _TECH_ORDER if said[x] >= need]


# What clothing is made for, so the page's search finds it: few ski jackets say "ski" in their name. From the name, the
# category and the tags.
_USES = {use: re.compile(rx, re.I) for use, rx in (
    ("ski", r"(?<!apres[- ])(?<!après[- ])(?<!water[- ])\bski(?:ing|wear)?\b|\bsnow(?:board(?:ing)?|[ -]?sports?|[ -]?pants?|wear)?\b"),
    ("running", r"\brunning\b|(?<![\w-])run\b(?! (?:small|large|big))"),
    ("hiking", r"\bhik(?:e|es|ing|ers?)\b|\btrekking\b|\bbackpacking\b"),
    ("climbing", r"\bclimb(?:ing|ers?)?\b|\bbouldering\b|\bmountaineering\b"),
    ("bike", r"\bbik(?:e|es|ing)\b|\bbicycl|\bcycl(?:e|ing)\b|\bmtb\b"),
    ("fishing", r"\bfishing\b"), ("yoga", r"\byoga\b"))}
# Ski wear also shows in the description: by what only that has, or by what it talks about ("pow days at the resort").
_SKI_PARTS = re.compile(r"(?:powder|snow)[ -]?skirt|(?:ski|lift)[ -]?(?:pass|ticket)|goggle (?:pocket|wipe|cloth)|"
                        r"(?:boot|snow|powder|leg)[ -]?gaiter|(?:scuff|edge) ?guard|powder cuff", re.I)
_SKI_KIND = {"pants": re.compile(r"\bbibs?\b|\binsulated\b.*\bpants?\b|\b2l\b", re.I), "tops": re.compile(r"\b2l\b|\[ak\]", re.I)}
_SKI_TALK = re.compile(r"\bski(?:s|ing|ers?)?\b|freeski|snowboard|splitboard|freerid|\bpow(?:der)?\b|\bslopes?\b|\bresort|chair ?lift|\bsnow(?:y|sports?)?\b|"
                       r"backcountry|\btouring\b|skin ?track|boot ?pack|\blaps\b|\blapping\b", re.I)
_OTHER_TALK = re.compile(r"\brain(?:y|wear|coat)?\b|\bhik(?:e|es|ing|ers?)\b|\btrek|\bbik(?:e|es|ing)\b|\btravel|\bcity\b|\brun(?:ning)?\b", re.I)
_SKI_NAME = re.compile(r"\bbibs?\b|\bshell\b|\binsulated\b|gore|\b[23]l\b|\banorak\b|\bgloves?\b|\bmitt", re.I)
# A ski shop tags everything it sells: its fleeces, rain jackets and shorts aren't ski wear.
_NOT_SKI_WEAR = re.compile(r"fleece|sherpa|\bpile\b|(?:base|mid|first)[ -]?layer|underwear|liner|shirt|\btee\b|\btop\b|\bcrew|sweat|cardigan|\bhood(?:y|ie)\b|"
                           r"\bvest\b|\btights?\b|legging|bottoms?\b|jogger|jeans|\bshorts?\b(?! fit)|skirt|dress|\brain|\bwind ?(?:breaker|jacket|pant|shell)|"
                           r"\bbra\b|\btank|zip\b|flannel|denim|bikini|swim|\bbik(?:e|ing)\b|\brunning\b|\bhik(?:e|ing)\b|fishing|trail|hi[ -]?vis|overall|\bwork\b", re.I)


def uses_of(kind, title, ptype="", tags="", body=""):
    """What something to wear or carry is made for, as search words: ["ski"], ["running", "hiking"]."""
    if kind not in ("tops", "pants", "gloves", "accessories", "packs"):
        return []
    name, tagged = f"{title} {ptype}", re.sub(r"[_:|>-]", " ", " , ".join(tag_list(tags)))
    uses = [use for use, rx in _USES.items() if rx.search(name) or rx.search(tagged)]
    if kind in ("tops", "pants", "gloves") and not _USES["ski"].search(name):
        text = re.sub(r"<[^>]+>", " ", body or "")
        talk = len(_SKI_TALK.findall(text)) - len(_OTHER_TALK.findall(text))
        ski = bool(_SKI_PARTS.search(text)) or not _NOT_SKI_WEAR.search(name) and bool(
            "ski" in uses or kind in _SKI_KIND and _SKI_KIND[kind].search(title) or talk >= (1 if _SKI_NAME.search(name) else 2))
        uses = ["ski"] * ski + [u for u in uses if u != "ski"]
    return uses


# ---------------------------------------------------------------- what kind of jacket

# A finer type inside each type, so prices are compared with similar things and "Rain & shell jackets" can be picked.
# Checked in order; J marks patterns that only count for jackets, S for things made for skiing.
_JACKET = re.compile(r"jacket|\bjkt\b|\bparka|\bcoat\b|anorak|\bshell\b(?!.*\b(?:tee|t-shirt|tank|shirt|top)\b)|blazer|bomber|windbreaker|poncho|trench|shacket|\bhood(?:y|ie|ed)?\b(?=.*(?:down|insul|puff|proton|atom|cerium|nano))", re.I)
_WETSUIT = r"wet ?suit|(?:spring|full) ?suit\b|\b\d/\d(?:/\d)?\s?mm\b|\b\dmm\b|\bregulator\b"
_SNOW_BITS = (r"\bliners?\b|buckle|\btongue\b|\bleash|\bkits?\b|\bstraps?\b|\block\b|\bpowder\b.*\b\d+ ?g\b|\btool\b|\bstomp\b|\bstuds?\b|\bcuff\b|\bwedge|"
              r"^(?!.*\bbindings?\b(?! brake)).*\bbrakes?\b|adhesive|\bbaskets?\b|\bquiver\b|\bbuddy\b|\btip\b|\bboard pad\b|\bheel plate\b")
_FAMILIES = {
    "tops": [
        ("Wetsuits", _WETSUIT),
        ("Swimwear", r"bikini|swim|tankini|rash ?guard|boardshort"),
        ("Sports bras", r"\bbras?\b|bralette|\bcrossback\b|racerback \d"),
        ("Vests", r"\bvest\b|\bgilet\b"),
        ("Base layers", r"\bninja suit\b"),
        ("Ski jackets & suits", r"\b(?:ski|snow|race|one[- ]piece|powder) ?suit\b|\bsnowsuit"),
        ("Ski jackets & suits", r"S\bsuit\b|\bone[- ]?piece\b|\bonesie\b|jumpsuit"),
        ("Dresses & jumpsuits", r"\bdress\b|jumpsuit|romper|coverall|\bone[- ]?piece\b|\bonesie\b|playsuit|\bsuit\b|tracksuit"),
        ("Fleece & midlayers", r"better sweater|synchilla|snap-t|retro[- ]?(?:x|pile)|fleece(?![- ]lined)|sherpa|\bpile\b|hi-?loft|high[- ]loft|mid-?layer|\bpolartec\b(?!.*(?:shell|gore|insul))"),
        ("Base layers", r"base ?-?layer|capilene (?!cool)|\bcap (?:mw|lw|tw|air|thermal)|long underwear|first layer|\blifa\b(?!.*jacket)|thermal (?:top|crew|shirt|long|half|1/)|"
                        r"\b(?:150|175|200|250|260)\b.*(?:crew|zip|hoodie|top|tee|base|zone)|classic thermal|merino.*\b(?:base|crew|1/4|1/2|quarter|half|long[- ]sleeve|zip)\b(?!.*(?:sweater|jacket|hoodie))"),
        ("Ski jackets & suits", "JS"),
        ("Down & insulated jackets", r"J(?<!button[ -])\bdown\b|insul|puff|thermo ?ball|prima ?loft|nuptse|coreloft|cerium|\batom\b|\bproton\b|nano[- ]?(?:air|puff)|quilt|\bparka\b|synthetic|stretch ?down|thorium|himalayan|\bfill\b|lined|triclimate"),
        ("Down & insulated jackets", r"(?<!button[ -])\bdown (?:sweater|hood|pullover|shirt)|(?<!button[ -])\bdown\b.*\b(?:hood(?:y|ie)|pullover)\b|(?:nano|micro|macro|hyper|ghost).*\b(?:puff|air|whisperer)|\bpuffer\b|puffy|thermo ?ball|\bproton\b.*hood|\batom\b.*hood|cerium"),
        ("Rain & shell jackets", r"J\brain|\bshell\b(?<!soft shell)(?<!softshell)|gore|\bgtx\b|water ?proof|\b[23](?:\.5)?-?l\b|hard ?shell|precip|torrentshell|h2no|\bstorm|trench|poncho|\bdry\b|pertex|futurelight"),
        ("Softshell & wind jackets", r"Jsoft ?shell|\bwind|houdini|squamish|airshed|\bwarm-?up\b|\brun(?:ning)?\b|\bbike\b|cycling|\bactive\b"),
        ("Casual jackets & coats", "J"),
        ("Sweaters", r"sweater(?!shirt)|cardigan|turtle ?neck|roll ?neck|\bjumper\b|\bcable\b|\bpoint?elle\b|\bcrew ?neck knit\b"),
        ("T-shirts, tanks & sun shirts", r"\bsun\b|\bupf|\btees?\b|t-shirt|\btank\b|singlet|\bcami|\bshort[- ]sleeved?\b(?!.*(?:button|snap|woven|plaid))|\bjersey\b|\bcrop\b(?!.*hood)|sleeveless|muscle"),
        ("Softshell & wind jackets", r"squamish|air ?shell|houdini|wind ?(?:shell|hoody|hoodie)|soft ?shell"),
        ("T-shirts, tanks & sun shirts", r"\b(?:echo|sunblocker|sunshade|solar)\b"),
        ("Hoodies & sweatshirts", r"hood(?:ie|y|ed)|pull ?over|\bzip\b|sweat ?shirt|crew ?neck|\bpullover\b|sweat\b|\bfull[- ]zip|\b(?:half|quarter|1/4|1/2)[- ]?zip|[¼½][- ]?zip|\bcrew\b(?!.*(?:sleeve|\bss\b|\bls\b))"),
        ("Shirts & polos", r"flannel|button|snap|\bpolo\b|over ?shirt|woven|plaid|oxford|poplin|chambray|corduroy|camp shirt|western|denim|canvas|work ?shirt|hemp|linen|blouse|guayabera|aloha"),
        ("T-shirts, tanks & sun shirts", r"shirt|\btop\b|\bls\b|\bss\b|sleeve|henley|tunic|\bcrew\b|\bt(?: \d)?$|halter"),
    ],
    "pants": [
        ("Waders", r"\bwaders?\b|stocking ?foot|\bwading pants?\b|\b(?:freestone|g[34](?: guide| pro)?|headwaters pro) pants?\b"),
        ("Wetsuits", _WETSUIT),
        ("Underwear", r"\bbikini brief"),
        ("Swimwear", r"swim|\btrunks?\b(?!.*(?:boxer|brief))|board ?shorts?|\bvolley\b|hydro(?:peak|lock)|wavefarer|bikini|\bbaggies\b(?!.*pants?)|e-?waist"),
        ("Underwear", r"boxer|\bbriefs?\b|thong|hipster|undies|underwear|\btrunks?\b|\bbb fly\b|full cut(?! overall)|panty|panties"),
        ("Skirts & skorts", r"skirts?\b|\bskorts?\b|skapri"),
        ("Base layers", r"base ?-?layer|long underwear|capilene|\bcap (?:mw|lw|tw|air|thermal)|\blongs\b|\bbottoms?\b(?!.*(?:bikini|bell|\bbib|ski pant))|first layer|thermal (?:tight|legging|pant)|merino.*(?:legging|tight|pant|3/4)|\blong johns?"),
        ("Shorts", r"\bshort tights?\b|\bbib shorts?\b"),
        ("Tights & leggings", r"\btights?\b(?! fit)|legging|\bcapris?\b|7/8|\bbib (?:short|tight)|spacedye(?!.*short)"),
        ("Shorts", r"\bshorts?\b(?<!pant short)(?<!pants short)(?<!bib short)(?! (?:length|inseam)?$)(?!\))|\bshorts\b|\d(?:\.\d)?\s?(?:\"|”|″|''|-?inch\b)(?: [a-z -]+)?$|bermuda"),
        ("Hiking & casual pants", r"overalls?\b|dungaree|coveralls?\b"),
        ("Ski pants & bibs", r"\bsnow ?(?:pant|bib)|\bski (?:pant|bib)|\bbibs?\b|\binsulated\b"),
        ("Ski pants & bibs", r"S\bpants?\b|\btrousers?\b"),
        ("Rain & shell pants", r"\brain|gore|\bgtx\b|\bshell\b|water ?proof|\b[23](?:\.5)?-?l\b|precip|torrentshell|futurelight|\bstorm|full[- ]zip"),
        ("Hiking & casual pants", r""),
    ],
    "gloves": [
        ("Warm gloves & mitts", r"insulat|gore|\bgtx\b|\bdown\b|leather|\bski\b|snowboard|heated|thermo|\bmitt(?:en)?s?\b(?!.*(?:liner|fleece|knit|wool))"),
        ("Light gloves & liners", r"liner|touch|light|\brun|\bbike|\bmtb\b|cycl|fleece|knit|merino|\bwool\b|crag|fingerless|half[- ]?finger|\bsun\b|trail|stretch|wind|hybrid|infinium|grip|\bwork\b|utility|garden|"
                                  r"summit pro|\bbelay|\brope\b|syncline|covert|attack|multi ?active|\bgel\b"),
        ("Warm gloves & mitts", r""),
    ],
    "packs": [
        ("Duffels & luggage", r"\brod (?:roll|case|tube|vault|cannon)|duffe?l|luggage|roller|carry-?on|suitcase|wheeled|\btravel bag|gear bag|\b(?:9|1[0-9])0 ?l\b"),
        ("Ski & boot bags", r"\bski\b.*\b(?:bag|sleeve|roll)|\bboot ?(?:bag|pack|backpack)|snowboard.*\b(?:bag|sleeve)|board ?bag|skibag|wheelie"),
        ("Small bags & hip packs", r"\bphone\b|\bhip|waist|lumbar|fanny|sling|tote|\bspectator\b|cross ?body|clutch|shoulder bag|purse|pouch|\bcube|stuff ?sack|dry ?bag|organizer|\bcase\b|\bbelt\b"),
        ("Avalanche airbags", r"airbag|avabag|jetforce|\babs\b|\blitric\b|\bfloat e"),
        ("Backpacks", r"pack\b|\bvest\b|\b\d\d ?l?\b|rucksack"),
    ],
    "snow": [
        ("", _SNOW_BITS),
        ("Bindings", r"^(?!.*(?:\bwith\b|\bw/|\+|&|\band\b).*\bbindings?\b)(?!.*\bbindings?\b.*\bskis\b).*\bbindings?\b|^(?:griffon|jester|squire|pivot|spx|strive|warden|attack|duke|kingpin|stage g|tlt|atk)\b(?!.*\+)"),
        ("Snowboards", r"snowboards?\b(?!.*boots.*\+)(?! boots)|\bsplitboard|powsurf"),
        ("Avalanche safety", r"avalanche|beacon|transceiver|\bprobe|shovel|airbag"),
        ("Poles", r"^(?!.*\+).*\bpoles?\b"),
        ("Cross-country skis", r"\bnordic (?:touring )?skis?\b|cross[- ]country|\bxc\b.*ski|\bskate\b|\bclassic\b|(?:r-?|e-?|twin )skins?\b|skintec|skin skis?|speedmax|redline|x-ium|prolink|waxless|positrack"),
        ("Skis", r"\d+/\d+.*(?:&|\+|\bw/|\bwith\b).*\bskins?\b"),
        ("Skins & snowshoes", r"\bskins?\b|snowshoe"),
        ("Skis", r"\bskis?\b|\bti\b|\d\d\d?"),
    ],
    "camp": [
        ("Tents", r"\btents?\b|\btarps?\b|\bbivy|footprint|shelter"), ("Sleeping bags & pads", r"sleeping|\bquilt|\bpad\b|pillow"),
        ("Headlamps & lanterns", r"headlamp|lantern|flashlight|\blamp"), ("Trekking poles", r"poles?\b"),
        ("Climbing gear", r"harness|carabiner|quickdraw|\brope|belay|\bcam|crampon|\bice\b|\baxe|chalk|sling|runner|stopper|\bnut\b|climb|helmet|draw"),
        ("Traction for ice", r"spikes?\b|traction|yaktrax|freestep|flexstep"),
    ],
    "accessories": [
        ("Socks", r"\bsocks?\b|no[- ]show|\bquarter\b|\bcushion\b.*\bcrew\b|\bankle\b"), ("Sunglasses", r"sunglass|eyewear"),
        ("Belts & wallets", r"\bbelts?\b|wallet|suspender"),
        ("Neck gaiters & balaclavas", r"gaiter(?<!gaiters)|balaclava|neck|\btube\b|face ?mask|bandana|scarf|buff\b"),
        ("Hats & beanies", r"\bhats?\b|\bcaps?\b|beanie|toque|headband|visor|trucker|snap ?back|strap ?back|brim|\bdome\b|ear ?(?:warmer|band)|bucket|\bpom\b"),
    ],
}
_FAMILIES = {kind: [(name, "J" in rx[:2], "S" in rx[:2], re.compile(rx.lstrip("JS"), re.I)) for name, rx in rules] for kind, rules in _FAMILIES.items()}
_SHELL_TECH = re.compile(r"gore-tex(?! infinium)|^[23]l$|waterproof|futurelight|h2no", re.I)
_WARM_TECH = re.compile(r"down|insul|primaloft|coreloft|thinsulate", re.I)


# Companies whose jackets and pants are for skiing unless the name says otherwise, and snowboard brands, whose
# waterproof or insulated ones are.
_SKI_WEAR = set("airblaster armada aztechmountain bogner bouldergear descente fera fireice goldbergh halfdays head karbon killtec kjus l1 "
                "nils obermeyer perfectmoment phenix rossignol spyder strafe tonisailer trewgear turbine arctix".split())
_SNOW_BRANDS = _SKI_WEAR | set("burton dakine flylow picture volcom 686".split())
_NOT_FOR_SKIING = re.compile(r"\brain|\bwind|soft ?shell|cargo|jogger|chino|denim|\bjeans?\b|canvas|cord\b|corduroy|sweat|legging|\bbik(?:e|ing)\b|\btrail|\bhik|\brun|lounge|"
                             r"\bwork\b|crop|flare|yoga|\bknit\b|fleece|hood(?:y|ie)\b|\bcoat\b|trucker|bomber|denim|quilted|puff|everyday|travel", re.I)


def family_of(kind, name, category="", uses=(), tech=(), specs=(), bkey=""):
    """The finer type of a product: "Rain & shell jackets", "Skis", "Socks"; "" when nothing tells."""
    if kind not in _FAMILIES:
        return {"cashmere": "Cashmere sweaters", "helmets": "Ski helmets", "goggles": "Ski goggles"}.get(kind, "")
    name = re.sub(r"(?<=\w)[’'](?=s\b)", "", name)
    jacket, ski = bool(_JACKET.search(name)), "ski" in uses
    if kind in ("tops", "pants") and not ski and not _NOT_FOR_SKIING.search(name):
        dry_or_warm = re.search(r"gore|\bgtx\b|\b[23]l\b|shell|insulated", name, re.I) or any(_SHELL_TECH.search(t) or _WARM_TECH.search(t) for t in (*tech, *specs))
        ski = bkey in _SKI_WEAR or bkey in _SNOW_BRANDS and bool(dry_or_warm)
    if kind == "pants":  # "Ferrosi Pants - Short" and "Cyclic Short GORE-TEX Snowpants" are lengths
        name = re.sub(r"(\b(?:pants?|bibs?|tights?|leggings?|jeans?)\b.*?)\bshort\b|\bshort\b(?=.*\b(?:snow ?)?pants?\b)", r"\1", name, flags=re.I)
    if kind == "snow" and re.search(r"\bboots\b.*(?:\+|\bwith\b)", name, re.I):
        return ""  # boots and bindings sold together
    fishing = bkey in ("simms", "orvis")  # their bibs and jackets are for rain
    for text in (name, category):
        for family, for_jackets, for_ski, rx in _FAMILIES[kind]:
            if for_jackets and not jacket or for_ski and not ski or not rx.search(text):
                continue
            if for_jackets and not for_ski and family in ("Casual jackets & coats", "Softshell & wind jackets"):
                # The name says little ("Beta AR Jacket"): the materials do.
                if any(_WARM_TECH.search(t) for t in (*tech, *specs)):
                    return "Down & insulated jackets"
                if any(_SHELL_TECH.search(t) for t in (*tech, *specs)):
                    return "Rain & shell jackets"
            if family == "Hoodies & sweatshirts" and any(_WARM_TECH.search(t) for t in tech):
                return "Down & insulated jackets"  # the technical kind: Access Down Hoody
            if family == "Swimwear" and bkey == "exofficio":
                return "Underwear"
            if family == "Hiking & casual pants" and bkey in _SNOW_BRANDS and re.search(r"\bbib", name, re.I):
                return "Ski pants & bibs"
            if family == "Hiking & casual pants" and not re.search(r"overall|dungaree|jean|denim|chino|jogger|sweat", name, re.I) and any(_SHELL_TECH.search(t) for t in (*tech, *specs)):
                return "Rain & shell pants"
            if family.startswith("Ski ") and kind in ("tops", "pants") and (fishing or bkey == "carhartt"):
                return {"tops": ("Casual jackets & coats", "Rain & shell jackets"), "pants": ("Hiking & casual pants", "Rain & shell pants")}[kind][fishing]
            return family
        if kind in ("tops", "pants") and not category:
            break
    return ""


# ---------------------------------------------------------------- men's, women's, kids'

# Word matches that treat _ - and digits as separators, so store tags like "gender_mens" count but "Element" doesn't.
# "Baby cashmere" (and baby alpaca, merino...) is a fibre grade, not a baby's sweater.
_KIDS_RE = re.compile(r"(?<![a-z])(kids?|youth|teens?|juniors?|jr|boys?|girls?|toddlers?|infants?|"
                      r"baby(?!\s+(?:cashmere|alpaca|merino|camel|yak|mohair))|babies|child|children|childrens|"
                      r"pre-?school(?:ers?)?|grade[ -]?school(?:ers?)?|groms?)(?![a-z])")
# Sneaker shops' "(GS)", "(PS)" and "(TD)": grade school, preschool and toddler pairs, which cost less than adult ones.
# New Balance's "9060 Lace", "740 Bungee" and "574 New-B" are for children too.
_SHOE_AGE = re.compile(r"\((?:gs|ps|td|gs/ps)\)|\b(?:grade|pre)[ -]?school\b|^(?:new balance )?\d{3,4} (?:lace|bungee|new-b|hook)\b")
# "Hoka - W Speedgoat 7", "Beta Jacket - W" and "Ultra 100 V3 W" are women's; an M at the end can also be the size.
_WOMEN_RE = re.compile(r"(?<![a-z])(wom[ae]n'?s?(wear)?|wmn?s?|ladies|lady's)(?![a-z])|^(?:[\w&'. ]{2,24} - )?w(?:'s)? |(?<![a-z'])w's(?![a-z])|\sw$")
_MEN_RE = re.compile(r"(?<![a-z])(men'?s?(wear)?)(?![a-z])|^(?:[\w&'. ]{2,24} - )?m(?:'s)? |(?<![a-z'])m's(?![a-z])")


def gender_of(title, hint="", default="unisex"):
    """"men", "women", "kids" or "unisex" from the product name. hint is the fallback: store tags, a URL slug, or a list
    of clues tried in order (tags, then the shop's category, then the URL slug) until one names a gender. default is
    for a shop that sells to one gender and says so nowhere. Paragon-style names starting "W " / "M " count too."""
    t = re.split(r"\s+\|\s+", (title or "").lower().replace("’", "'"))[0].strip()  # "Sandal | Baby Blue": colour, not age
    if _SHOE_AGE.search(t):
        return "kids"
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


# ---------------------------------------------------------------- names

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


_COLOUR_CODE = [(re.compile(rx), to) for rx, to in (
    (r"^(?:(?=[A-Z0-9]*\d)[A-Z0-9]{2,5}\s?-\s?|[A-Z]{2,4}-(?=[A-Z][a-z]))(?=[A-Za-z])", ""),  # "403-Seafoam", "7RC-Truffle Salt", "LW-White"
    (r"^(?:\d{3,6}[_ ]+|(?=[A-Z0-9]*\d)[A-Z0-9]{3} (?=[A-Z][a-z]{2}))(?=[A-Za-z])", ""),       # "010_Black", "101 Carbon", "WK2 Utility Brown"
    (r"\s?\(\d{2,4}\)$|/\d{3,4}$|:#[0-9a-fA-F]{6}\b", ""),                                     # "White (101)", "Magenta/0720", "taupe:#95836e"
    (r"\s*\|\s*", "/"))]


@functools.lru_cache(maxsize=None)
def tidy_colour(colour):
    """A colour without the shop's codes: "LVT Light Violet" -> "Light Violet"; "Black/Black" -> "Black"; "No Color" -> ""."""
    c = re.sub(r"\s+", " ", (colour or "").replace("\ufffd", "")).strip()
    for rx, to in _COLOUR_CODE:
        c = rx.sub(to, c)
    m = re.match(r"([A-Z]{2,4}) (?=[A-Z][a-z])", c)
    if m and re.match(r".*?".join(m.group(1)), re.sub(r"[^A-Z]", "", c[m.end():].upper())):  # the code shortens what follows
        c = c[m.end():]
    if re.fullmatch(r"(?:no colou?r|n/?a|none|default(?: title)?|one colou?r|assorted|\d+)", c, re.I):
        return ""
    if len({x.strip().lower() for x in c.split("/")}) == 1:
        c = c.split("/")[0].strip()
    if not re.search(r"[A-Z]", c):
        return re.sub(r"(?<![a-z'’])[a-z]", lambda m: m.group(0).upper(), c)
    return _title_case_caps(c) if re.search(r"[A-Z]{4}", c) and not re.search(r"[a-z]", c) else c


def colour_beside(tags, handle, title):
    """Where shops without a colour option may still say it: in a tag ("Color::Black") or at the end of the web address
    ("cashmere-stevie-polo-chocolate"). Returns what's there; finish() keeps the first that is a colour."""
    said = {m.group(1).strip() for t in tag_list(tags)
            if (m := re.search(r"(?:^|[^a-z])(?:filter|swatch)?colou?r ?(?:::?|[_-]) ?([a-z][a-z /&'-]*)$", t))}
    slug = re.sub(r"[^a-z0-9]+", "-", re.sub(r"['’®™]", "", title.lower())).strip("-")
    end = (handle or "").partition(slug + "-")[2].replace("-", " ") if len(slug) > 5 else ""
    return [x for x in (said.pop() if len(said) == 1 else "", end) if x]


def tidy_name(name, colour, brands):
    """Clean a store's product name for display. Returns (name, colour).
    "Oboz - Sphinx Mid WP - Women's - Tamarack" -> "Sphinx Mid WP - Women's" (brand and colour are shown separately),
    "Hyperport H2 Sandal  |  Black Stardust" -> name "Hyperport H2 Sandal", colour "Black Stardust",
    "W PRCP EVO FLX JKT | 42813-PRAL" -> "W PRCP Evo FLX JKT", "Kid�s" -> "Kid's"."""
    name = re.sub(r"(?<=[A-Za-z])�(?=s\b)", "'", name or "").replace("�", "")
    name, colour = re.sub(r"[®™]", "", name), tidy_colour(colour)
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
        # The brand after an age, a thickness or a code: "Youth Saucony Ride 15", "3mm Patagonia R3 Gloves", "XXB Merrell Moab 3"
        m = len(b) > 3 and re.match(rf"((?:youth|toddlers?'?s?'?|grade school|preschool|infants?'?s?|[\d./]+\s?mm)\s+)?(?:\[\w+\]\s*|(?-i:[A-Z]{{3}})\s+)?"
                                    rf"{re.escape(b)}(?![A-Za-z0-9])\s+(?=\w)", name, re.I)
        if m:
            name = (m.group(1) or "") + name[m.end():]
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
    name = re.sub(r"^\[?ak\]?(?=\s)", "[ak]", name, flags=re.I)  # Burton's line, written four ways
    return re.sub(r"\s{2,}", " ", name).strip(" -–|"), colour


# "Sinister, Citron/Black, 9 B Medium": Pacers Running sells every used pair as its own product.
_ONE_PAIR = re.compile(r"(.+?),\s*(.+?),\s*\d{1,2}(?:\.5)?\s+(\d?[A-Z]{1,2}\s+(?:Extra\s+)?[A-Z][a-z]+)\s*$")
_WIDTH = r"(?:Regular|Medium|Standard|Narrow|(?:Extra[ -]|X-?)?Wide)"
_END_WIDTH = re.compile(rf"\s*-\s*({_WIDTH}\s*\(\d?[A-Z]{{1,2}}\))\s*$|\s*\(({_WIDTH}\s*-\s*\d?[A-Z]{{1,2}})\)", re.I)
# "Structure 25 - HV5161-600", "XC Seven v4 - UXCS7LT4", "Ariel GTS 24 - 120414 1B 080"; not "Hawx Ultra - 2027".
_END_CODE = re.compile(r"(?:\s+-\s*|-\s+)(?!20\d\d\b)(?:(?=(?:[A-Z.-]*\d){3})[A-Z0-9][A-Z0-9.-]{4,}|(?=[A-Z]+\d)[A-Z0-9]{7,})"
                       r"(?:\s+[A-Z0-9]{1,4})*\s*$|(?<=\w)-(?:[A-Z]{1,3}\d{5,}(?:-\d{2,3})?|[A-Z]{4,}\d[A-Z]{2}\d?)$")  # "Spike-S29074-85"


def clean_title(p):
    """Takes out of a product's title what some shops add at its end: a stock code, a width ("- Wide (2E)"), or the one
    colour and size it comes in ("Battle Creek Jacket Skye Small"). Returns (title, width)."""
    title, width = re.sub(r"(?<=[A-Za-z])[`´](?=[A-Za-z])", "'", p["title"]), ""
    title = re.sub(r"\b((?:Wom|M)en's)(?=[A-Z])", r"\1 ", re.sub(r"(?<=[a-z]|\b[MW])'S\b", "'s", title))
    title = re.sub(r"^\s*\[(.+?)\s*\]\s*$", r"\1", title)
    title = re.sub(r"\s*\((?:(?:multiple|assorted|various)\s+colou?rs?\b|available in\b)[^)]*\)", "", title, flags=re.I)
    if m := _ONE_PAIR.match(title):
        title, width = f"{m.group(1)} - {m.group(2)}", m.group(3)
    title = _END_CODE.sub("", title)
    if m := _END_WIDTH.search(title):
        title, width = title[:m.start()] + title[m.end():], m.group(1) or m.group(2)
    colour, size, _, _ = option_columns(p)

    def only(column):
        values = {v.get(f"option{column}") or "" for v in p["variants"]} if column else ()
        return next(iter(values)) if len(values) == 1 else ""
    one = only(size)
    m = re.search(r"([\s,/(-]+)([\w./\"-]+)\)?\s*$", title) if one else None
    if m and size_label(m.group(2)) == size_label(one) != "One size" \
            and (m.group(1).strip() or not re.fullmatch(r"[\d.]+", m.group(2))) \
            and kind_of(title, p.get("product_type") or "") not in ("snow", "helmets", "goggles", "camp", "packs", "other"):
        title = title[:m.start()]  # not the 10 of a "Clifton 10" that only comes in a 10
        if w := _END_WIDTH.search(title):
            title, width = title[:w.start()] + title[w.end():], w.group(1) or w.group(2)
    if one := only(colour).strip():
        if len(one) >= 3 and title.lower().endswith(one.lower()) and re.search(r"[\s,/(-]$", title[:-len(one)]):
            title = re.sub(r"\s+in$", "", title[:-len(one)].rstrip(" ,/(-"), flags=re.I)  # "Crewneck Sweater in Camel"
    return (title, width) if len(title) >= 4 else (p["title"], "")


# "Bondi 9 Wide", "Bondi (Wide) 9", "Flash A/C 3.0 Wide Width", "Gel Nimbus 26 Wide 2E", "Ghost 15 2E Width". Not "Highshot X Wide"
# as extra wide, and not "Wide Calf Boot" or "Z/1 Wide Strap".
_SHOE_WIDTH = re.compile(r"[\s–-]*[(\[]?(?<![\w.])(?:(?:extra[ -]?|x-?)?(?:wide|narrow)\b(?:[\s/(-]*(?:[246]E|EE|2A|D|B)\b\)?)?"
                         r"|[246]E\b(?:\s+(?:extra\s+)?wide\b)?|2A(?=\s+width))(?:\s+(?:widths?|sizes?|fit)\b)?[)\]]?"
                         r"(?![\s-]*(?:calf|leg|shaft|toe|strap|open|band|brim)\b)", re.I)


_LENGTH = r"(?:regular|reg|short|long|tall|petite)"
_THEN = r"(?=\s*(?:$|[|(]|20\d\d|(?:for\s+)?(?:wo)?men\b)|\s+[-–]\s)"  # what can come after a length at the end of a name
# "Rain Pants - Short", "Cirque Lite Pant-Tall", "Phantom 15 - Long"
_FIT_AT_END = re.compile(rf"\s*[-–—,]\s*[(\[]?(?:{_LENGTH}|wide|narrow)\b(?:\s+(?:length|inseam|leg|fit)\b)?[)\]]?{_THEN}", re.I)
# "PreCip Eco Pant Long", "Terravia Alpine Pants Reg Women's", "Freedom Insulated Tall Bibs". Not "Short Tight" or "Baggies Short".
_LEG_LENGTH = re.compile("(?:" + "|".join(rf"(?<=\b{w})" for w in ("pants", "pant", "bibs", "bib", r"pants 20\d\d", r"pant 20\d\d", r"bibs 20\d\d", r"bib 20\d\d"))
                         + rf")\s+{_LENGTH}\b(?:\s+(?:inseam|length|leg)\b)?{_THEN}|\b(?:regular|short|tall|petite)\s+(?=(?:(?:bib|snow|ski)\s+)?(?:pants?|bibs?)\b)", re.I)
# "Lenado Pant 2024 - Women's Short"
_LENGTH_AFTER_WHO = re.compile(rf"\b(?:pants?|bibs?)\b.*\b(?:wo)?men'?s(\s+{_LENGTH}\b{_THEN})", re.I)


def take_fit(title, kind, fit=""):
    """("Bondi 9", "Wide") from "Bondi 9 Wide", ("Torrentshell Pants", "Short") from "Torrentshell Pants - Short": many shops list
    the wide shoe or the short leg as a product of its own, and few of them say so in its sizes. Taking it out of the name puts
    it with every other shop's Bondi 9."""
    out = title
    for pattern in (_SHOE_WIDTH,) if kind == "footwear" else (_FIT_AT_END, _LEG_LENGTH) if kind == "pants" else (_FIT_AT_END,):
        while m := pattern.search(out):
            fit = fit or re.sub(r"[\s()\[\],–—-]+|\b(?:widths?|sizes?|fit|length|inseam|leg)\b", " ", m.group(0), flags=re.I).strip()
            out = out[:m.start()] + " " + out[m.end():]
    if kind == "pants" and (m := _LENGTH_AFTER_WHO.search(out)):
        out, fit = out[:m.start(1)] + out[m.end(1):], fit or m.group(1).strip()
    out = re.sub(r"\s{2,}", " ", out).strip(" -–|,")
    return (out, fit) if re.search(r"[A-Za-z]{2}|\d{2}", out) else (title, fit)


# ---------------------------------------------------------------- sizes, colours and other option columns

_LETTER_SIZES = {
    "XXXS": "XXXS", "XXS": "XXS", "2XS": "XXS", "XXSMALL": "XXS", "XS": "XS", "XSM": "XS", "XSMALL": "XS", "XTRASMALL": "XS",
    "EXTRASMALL": "XS", "EXTRAEXTRASMALL": "XXS", "S": "S", "SM": "S", "SML": "S", "SMALL": "S", "M": "M", "MD": "M", "MED": "M", "MEDIUM": "M",
    "L": "L", "LG": "L", "LRG": "L", "LARG": "L", "LARGE": "L", "XL": "XL", "XLG": "XL", "XLRG": "XL", "XLARGE": "XL",
    "XTRALARGE": "XL", "EXTRALARGE": "XL", "XXL": "XXL", "2XL": "XXL", "2X": "XXL", "XXLG": "XXL", "XXLARGE": "XXL",
    "2XLARGE": "XXL", "EXTRAEXTRALARGE": "XXL", "EXTRAEXTRAEXTRALARGE": "XXXL", "XXXL": "XXXL", "3XL": "XXXL", "3X": "XXXL", "XXXLARGE": "XXXL",
    "3XLARGE": "XXXL", "4XL": "4XL", "4X": "4XL", "XXXXL": "4XL", "5XL": "5XL", "XXXXXL": "5XL", "1X": "1X"}
_ONE_SIZE = set("ONESIZE ONESIZEFITSALL ONESIZEFITSMOST ONESIZEFITS OS OSFA OSFM OSZ OZ NA NONE DEFAULTTITLE DEFAULT ALL UNI "
                "UNISIZE NS NOSIZE 1SIZE 1SZ ONE ONESZ 1SFM 1SFA".split()) | {""}
# Widths and lengths that only mean "the usual one": regular length, medium width (D for men, B for women).
_USUAL_FIT = set("REGULAR REG R STANDARD STD NORMAL MEDIUM MED MD M D B DM BM MB US USA AVERAGE NEW WIDTH LENGTH INSEAM".split())
_FIT = {"TALL": "Tall", "T": "Tall", "LONG": "Long", "LNG": "Long", "SHORT": "Short", "SHRT": "Short", "SHT": "Short",
        "PETITE": "Petite", "WIDE": "Wide", "W": "Wide", "WD": "Wide", "E": "Wide", "NARROW": "Narrow", "N": "Narrow",
        "XWIDE": "Extra wide", "XW": "Extra wide", "2E": "2E", "EE": "2E", "4E": "4E", "6E": "6E", "2A": "2A", "AA": "2A"}
_WIDTHS = ("6E", "4E", "2E", "2A", "Extra wide", "Wide", "Narrow")  # the most exact first


def _squash(s):
    return re.sub(r"[^A-Z0-9]", "", (s or "").upper())


def has_half_sizes(sizes):
    """Whether something comes in half sizes ("8.5", "M 9.5", "10.5 Wide"), as only shoes do; not 7.5", an inseam."""
    nums = [float(m.group(1)) for s in sizes if (m := re.fullmatch(
        r"\s*(?:us|men'?s|women'?s|m|w)?\s*(\d{1,2}(?:\.[05])?)\s*(?:[a-z\d() ]{0,12})", s or "", re.I)) and 1 <= float(m.group(1)) <= 16]
    return len(nums) * 2 >= len(sizes) and any(n % 1 for n in nums)


def fit_word(s):
    """What a width or length says: "Wide", "2E", "Tall"; "" for the usual one ("Regular (32\")", "Standard - B", "Medium (D)");
    None when it's something else ("Black", "MIPS")."""
    s = re.sub(r"\(?\d+(?:\.\d+)?\s*(?:\"|''|in(?:ch(?:es)?)?\b)\)?", " ", s or "", flags=re.I)
    s = re.sub(r"\b(?:extra|x)[- ]?wide\b", "XWIDE", s, flags=re.I)
    words = [w.upper() for w in re.findall(r"[A-Za-z0-9]+", s)]
    if not words or any(w not in _FIT and w not in _USUAL_FIT for w in words):
        return None
    fits = [_FIT[w] for w in words if w in _FIT]
    return next((f for f in fits if f[0].isdigit()), fits[0] if fits else "")


def _one_size_word(s):
    """"X-Large" -> "XL", "9.0" -> "9", "US 10" -> "10", "O/S" -> "One size"; "" when it isn't a plain size."""
    k = _squash(s)
    if k in _ONE_SIZE:
        return "One size"
    if k in _LETTER_SIZES:
        return _LETTER_SIZES[k]
    m = re.fullmatch(r"(?:US\s*[MW]?|[MW]?\s*US)?\s*(\d{1,3})(?:\.(\d))?0?\s*(?:US)?", s.strip(), re.I)  # "USW 9.5"
    if m:
        return (m.group(1).lstrip("0") or "0") + (f".{m.group(2)}" if m.group(2) not in (None, "0") else "")
    return ""


_HALF = r"(\d{1,2}(?:\.[05])?)"
_FOR = r"(?:us\s*)?(m|w)(?:en'?s|omen'?s|ns|mns)?\.?\s*(?:us\s*)?" + _HALF  # "M9", "US W 10.5", "Women's 8"


def _shoe_size(s, who):
    """The US size (or ski-boot Mondo size) in the ways shoe shops write it, or "": "M9/ W10.5", "W 10.5 / M 9 US" and "9/10.5"
    -> "M 9 / W 10.5"; "EU 43 / US M 10", "8.5UK/10US" -> "10"; "26/26.5" (one shell), "8.5 Women's US / 25.5 Mondo" ->
    their Mondo size; "8/UK" -> "UK 8"."""
    plain = _one_size_word
    if m := re.search(r"(\d{2}(?:\.5)?)\s*mondo\b|\bmondo\s*(\d{2}(?:\.5)?)", s, re.I):
        return plain(m.group(1) or m.group(2))
    if m := re.fullmatch(_FOR + r"\s*(?:us)?\s*[/|,\s]\s*" + _FOR + r"\s*(?:us)?", s, re.I):
        by = {m.group(1).upper(): plain(m.group(2)), m.group(3).upper(): plain(m.group(4))}
        return f"M {by['M']} / W {by['W']}" if len(by) == 2 else ""
    if m := re.fullmatch(_HALF + r"\s*/\s*" + _HALF, s):
        a, b = map(float, m.groups())
        if 18 <= a <= 34 and b - a == 0.5:
            return plain(m.group(2))
        return f"M {plain(m.group(1))} / W {plain(m.group(2))}" if who != "kids" and 3 <= a <= 16 and 1 <= b - a <= 2 else ""
    if m := re.fullmatch(r"[\d.]+\s*eu?\s*/\s*" + _HALF + r"\s*m\s*/\s*" + _HALF + r"\s*w", s, re.I):  # "39.5 EU/ 7 M/ 8 W"
        return f"M {plain(m.group(1))} / W {plain(m.group(2))}"
    if m := re.fullmatch(r"(?:(?:eu|uk)\s*[\d.]+\s*/\s*)?" + _FOR + r"\+?\s*(?:us)?(?:\s+[bdm])?", s, re.I):
        return plain(m.group(2)) if who in ("men", "women") else f"{m.group(1).upper()} {plain(m.group(2))}"
    if m := re.fullmatch(r"\d{1,2}(?:[./]5)?\s*uk\s*/\s*" + _HALF + r"\s*us", s, re.I):
        return plain(m.group(1))
    if m := re.fullmatch(r"uk\s*[\d.]+\s*/\s*us\s*m\s*" + _HALF + r"\s*/\s*us\s*w\s*" + _HALF, s, re.I):  # "UK6/USM6.5/USW7.5"
        return f"M {plain(m.group(1))} / W {plain(m.group(2))}"
    if m := re.fullmatch(r"[\d.]+/" + _HALF + r"\s*uk", s, re.I):  # "6/6.5UK", one ski-boot shell
        return f"UK {plain(m.group(1))}"
    if m := re.fullmatch(r"(?:uk\s*)?" + _HALF + r"(?:\s*[/ ]?\s*uk)?", s, re.I):
        if "uk" in s.lower():
            return f"UK {plain(m.group(1))}"
    if m := re.fullmatch(r"(0\d|1[0-6])([05])", s):  # XTRATUF: "100" is a 10, "095" a 9.5
        return plain(f"{m.group(1)}.{m.group(2)}")
    # European sizes start where US ones and ski boots' Mondo sizes end: "42", "42.5", "37 1/3".
    m = re.fullmatch(r"(eu[r]?\.?\s*)?(\d{2})(?:[.,]([05]))?(\s[12]/3)?(\s*eu[r]?)?", s, re.I)
    if m and (m.group(1) or m.group(5) or 34 <= int(m.group(2)) <= 51):
        return f"EU {m.group(2)}{'.5' if m.group(3) == '5' else ''}{m.group(4) or ''}"
    return ""


def size_label(size, extras=(), legs=False, shoes=False, who="", cm=False):
    """A tidy size for the page. Shops write the same size many ways: "LG (Regular)", "Large", "L-R" -> "L";
    "9.0 (Medium (D))" -> "9"; "10 (Wide)", "10 W" -> "10 Wide". extras: the other option values (width, inseam).
    legs: for pants, where "M-L" is a medium with long legs, not a helmet between medium and large, and 30 with a 32 inseam
    is "30x32". shoes and who (men, women, kids): for shoes, whose sizes differ between men and women. cm: for skis and
    boards, where 165 is a length."""
    s = re.sub(r"\s+", " ", (size or "").replace("½", ".5").replace("”", '"').replace("’", "'")).strip()
    s = re.sub(r"(\d) 1/2\b", r"\1.5", s)
    if re.match(r"\d{4}-\d\d-\d\d", s):
        s = ""  # a size a spreadsheet turned into a date
    s = re.sub(r"^(\d?X{0,3}[SML]|\d{2})\.([RSLT])$", r"\1 \2", s)  # Half-Moon Outfitters: "XL.R"
    s = re.sub(r"^usa?\s+(?=[a-z\d])", "", s, flags=re.I)  # "US Medium", "usa 5"
    s = re.sub(r"^(reg(?:ular)?|short|long|tall)\s*-\s*(\S+)$", r"\2 \1", s, flags=re.I)  # "Reg - LG"
    s = re.sub(r"^(\d?X{0,3}[SML])x(reg|short|long|tall)$", r"\1 \2", s, flags=re.I)  # "LxREG"
    s = re.sub(r"^(\d{2})\s?w\s?x\s?(\d{2})\s?l$", r"\1x\2", s, flags=re.I)  # "38W x 32L"
    parts, base = [re.sub(r"\s+", " ", str(x)).strip() for x in extras if x], ""
    # Runners Plus has the two columns the wrong way round: "Regular" as the size, "10.5" as the width.
    if fit_word(s) is not None and _squash(s) not in _LETTER_SIZES and len(n := [x for x in parts if re.fullmatch(_HALF, x)]) == 1:
        parts[parts.index(n[0])], s = s, n[0]
    if shoes or re.fullmatch(_FOR + r"\s*/\s*" + _FOR, s, re.I):
        base = _shoe_size(s, who)
    if cm and (m := re.fullmatch(r"(\d{2,3}(?:\.\d)?)\s*(?:cm)?\s*(w|wide)?", s, re.I)) and 80 <= float(m.group(1)) <= 215:
        base = m.group(1) + ("W" if m.group(2) else "cm")
    if legs and (m := re.fullmatch(r"(\d{2})\s*(?:\"|''|in(?:ch(?:es)?)?\.?)", s, re.I)) and 24 <= int(m.group(1)) <= 46:
        base = m.group(1)  # a waist
    if legs and (m := re.fullmatch(r"(\d{2})\s*/\s*(\d{1,2}(?:\.\d)?)", s)) and int(m.group(1)) >= 24:  # waist/inseam
        base = f"{m.group(1)}x{m.group(2)}" if float(m.group(2)) >= 26 else f'{m.group(1)} ({m.group(2)}")'
    m = re.fullmatch(r"(\d{2})(\s*/\s*)([A-Za-z-]+)", s)
    if not base and m and (not legs or " " in m.group(2) or re.search(r"small|medium|large", m.group(3), re.I)) and _LETTER_SIZES.get(_squash(m.group(3))):
        base, parts = _LETTER_SIZES[_squash(m.group(3))], [m.group(1)] + parts  # "34 / XS"
    both = re.fullmatch(r"([\w-]*[A-Za-z])\s*/\s*([\w-]*[A-Za-z])" if legs else r"([\w-]*[A-Za-z])\s*[/-]\s*([\w-]*[A-Za-z])", s)
    if not base and both and not re.fullmatch(r"\d?X+-(?:SMALL|LARGE)", s, re.I):
        ab = [_LETTER_SIZES.get(_squash(x)) for x in both.groups()]
        if all(ab) and ab[0] != ab[1]:
            base = "/".join(ab)  # "S-M", "Small/Medium" -> "S/M"
    base = base or _one_size_word(s)
    if not base:
        inside = re.fullmatch(r"([^()]+?)\s*\((.+)\)", s)
        split = re.fullmatch(r"(.+?)\s*[-,/ ]\s*([A-Za-z0-9]+)", s) or re.fullmatch(_HALF + r"([A-Za-z]{1,2}|\dE)", s)
        words = re.fullmatch(r"(X{0,3}-?(?:SMALL|LARGE)|MEDIUM|[SML]|X{1,3}[SL]|[2-5]XL?|\d{1,2}(?:\.\d)?)\s+(\D.*|\d[\d.]*\s?-.*)", s, re.I)
        toddler = re.fullmatch(r"[1-6]\s?T", s, re.I)
        first, _, rest = s.partition(" ")
        tail = split.group(2) if split else ""
        if legs and tail.upper() in ("S", "L"):
            tail = {"S": "Short", "L": "Long"}[tail.upper()]
        if inside and _one_size_word(inside.group(1)):
            base, parts = _one_size_word(inside.group(1)), [inside.group(2)] + parts
        elif split and not toddler and fit_word(tail) is not None and _one_size_word(split.group(1)):
            base, parts = _one_size_word(split.group(1)), [tail] + parts
        elif rest and fit_word(rest) is not None and _one_size_word(first):  # "5.5 2E Extra Wide"
            base, parts = _one_size_word(first), [rest] + parts
        elif m := re.fullmatch(r"(\d+(?:\.\d+)?)\s?(cm|in|mm)\.?", s, re.I):
            base = m.group(1) + {"in": '"'}.get(m.group(2).lower(), m.group(2).lower())
        elif words and _one_size_word(words.group(1)):
            base, parts = _one_size_word(words.group(1)), [words.group(2)] + parts
        elif m := re.fullmatch(r"(\d+)\s?M\s?-\s?(\d+)\s?M", s, re.I):
            base = f"{m.group(1)}-{m.group(2)}M"  # months
        elif m := re.fullmatch(r"(\d{2})\s?x\s?(\d{2})", s, re.I):
            base = f"{m.group(1)}x{m.group(2)}"
        else:
            base = s if re.search(r"[a-z]", s) or len(s) <= 4 else s.upper()
    out, fits = [], []
    for x in parts:
        k, fit = _squash(x), fit_word(x)
        if k in _ONE_SIZE or k == _squash(base) or _LETTER_SIZES.get(k) == base or fit == "":
            continue
        inseam = re.fullmatch(r"(\d{2})\s*(?:\"|''|in(?:ch(?:es)?)?\.?)?\s*(?:inseam)?", x, re.I)
        if inseam and legs and re.fullmatch(r"\d{2}", base) and 26 <= int(inseam.group(1)) <= 38:
            base = f"{base}x{inseam.group(1)}"
        else:
            (fits if fit else out).append(fit or x)
    if len(widths := {f for f in fits if f in _WIDTHS}) > 1:  # "Wide" in the name and "2E" as the size
        fits = [f for f in fits if f not in _WIDTHS] + [min(widths, key=_WIDTHS.index)]
    if base == "One size" and (out or fits):
        return ", ".join(dict.fromkeys(fits + out))
    return " ".join([base] + list(dict.fromkeys(fits))) + (f" ({', '.join(dict.fromkeys(out))})" if out else "")


_LETTER_ORDER = {s: n for n, s in enumerate(("XXXS", "XXS", "XS", "S", "M", "L", "XL", "XXL", "XXXL", "4XL", "5XL"))}


def size_order(label):
    """Sort key: letter sizes small to large, then numbers."""
    first = re.split(r"[ /(]", label)[0]
    if first in _LETTER_ORDER:
        return 0, _LETTER_ORDER[first], label
    m = re.match(r"\D{0,3}(\d+(?:\.\d+)?)", label)
    return (1, float(m.group(1)), label) if m else (2, 0, label)


# Which option column holds what. Shops use about a thousand different names ("Colors", "Frame Color", "Shoe Size (US)").
_COLOUR_COLUMN = re.compile(r"\bcolou?rs?\b|\bcolou?rway\b|^frame(?:$|\s*[+/&])|\bfinish\b|^pattern$|^print$|^attribute 1$", re.I)
_SIZE_COLUMN = re.compile(r"\bsizes?\b|^waist\b|^length\b|^volume\b|^mondo\b|^board length$|^ski boots?$|^variant$|^attribute 2$", re.I)
_SKIP_COLUMN = re.compile(r"\bcodes?\b|msrp|retail|cl option|\bsku\b|^title$|^default title$|^item\b|^material$|^model$|gender|"
                          r"^sizing$|^clear$", re.I)
_CONDITION_COLUMN = re.compile(r"^condition$|^default title$", re.I)
_WORN = re.compile(r"^\s*(?:used|great|good|very good|excellent|fair|like new|gently used|pre-?owned)\b", re.I)


_COLOUR_AND_SIZE = re.compile(r"colou?rs?\s*[/&+,]\s*sizes?|sizes?\s*[/&+,]\s*colou?rs?", re.I)


def split_columns(p):
    """Turns one option that holds both ("Color / Size: Dress Blue, 9.5" or "Size + Color: 27/27.5 - Black") into two."""
    options = p.get("options") or []
    at = next((n for n, o in enumerate(options[:3], 1) if _COLOUR_AND_SIZE.search(o.get("name") or "")), None)
    if not at or len(options) >= 3:
        return
    for v in p["variants"]:
        text = v.get(f"option{at}") or ""
        a, sep, b = text.rpartition(", ") if ", " in text else text.partition(" - ") if " - " in text else text.rpartition(" / ")
        if not sep:
            a, b = text, ""
        if re.match(r"\d", a) or _squash(a) in _LETTER_SIZES:
            a, b = b, a  # the size comes first, or there's only a size
        v[f"option{at}"], v[f"option{len(options) + 1}"] = a, b
    p["options"] = [*options[:at - 1], {"name": "Color"}, *options[at:], {"name": "Size"}]


def spell_out_who(title, maker="", kind=""):
    """A name with the short forms of "Men's" and "Women's" written out where they're clear: "Dynafit W DNA Race Pant", Lowa's
    "Renegade Evo GTX Mid WS", "Jasper-W | Silver", "Mach1 LV 95 W (26/27)"."""
    if maker and re.match(rf"{re.escape(maker)}\s+[WM]\s+\w\w", title, re.I):
        title = title[len(maker):].strip()
    if kind == "footwear":
        title = re.sub(r"\bWS\b(?=\s*(?:$|\|))|-W(?=\s+\||$)", " Women's", title)
        title = re.sub(r"-M(?=\s+\||$)", " Men's", title)
    if kind in ("footwear", "packs", "snow"):  # "S/Pro Supra BOA 95 W GW", but not "12 W/Leash"
        title = re.sub(r"(?<=\d)\s+W(?=\s*(?:$|[|(]|-\s)|\s+(?:GW|DYN|GTX|BOA)\b)", " Women's", title, flags=re.I)
    return title


def shoe_numbers(sizes):
    """The US sizes among a shoe's stock labels, as numbers: "9.5", "10 / D". European and ski boot sizes don't count."""
    found = {float(m.group(1)) for s in sizes if (m := re.match(r"\s*(\d{1,2}(?:\.5)?)(?![\d.])", s or ""))}
    return sorted(found) if found and max(found) <= 18 else []


def who_wears(sizes, title="", maker=""):
    """Who a shoe is for by its sizes, when the shop doesn't say: "baby" for 4 to 10 without halves below 5, "women" for 5 or 6 to
    11, "men" for 7 to 13, "" when that's not clear. New Balance's and Blundstone's come in one run of sizes for both."""
    n = shoe_numbers(sizes)
    if len(n) >= 6 and n[0] == 4 and n[-1] == 10 and 4.5 not in n:
        return "baby"
    if len(n) < 6 or re.search(r"\bunisex\b|all[- ]gender|\bspikes?\b|\bcleats?\b|nordic|prolink|\b(?:skate|classic|combi)\b", title, re.I) \
            or re.search(r"new balance|blundstone|birkenstock|\bcrocs\b|converse|\bvans\b|oofos", maker, re.I):
        return ""
    return "women" if n[0] <= 6 and 9 <= n[-1] <= 11 else "men" if n[0] >= 7 and n[-1] >= 12.5 else ""


_A_TOP = re.compile(r"\b(?:jackets?|jkt|parka|anorak|hood(?:y|ie)|pullover|sweater|sweatshirt|shirt|tee|coat|vest|cardigan|fleece|onesie|suit|crew|(?:half|quarter|full|\d/\d)[- ]?zip)\b", re.I)


def has_leg_lengths(p):
    """Whether a product comes in short, regular and long and its name doesn't say it's a top: then it's pants. Some shops call the
    jacket and the pants of a ski suit the same ("Freedom Insulated")."""
    if _A_TOP.search(p["title"]):
        return False
    for k in range(1, len((p.get("options") or [])[:3]) + 1):
        said = {(v.get(f"option{k}") or "").strip().lower() for v in p.get("variants") or []}
        if len(said) >= 2 and said <= {"sht", "shrt", "short", "reg", "regular", "lng", "long"}:
            return True
    return False


def option_columns(p):
    """(colour, size, others, condition) option numbers (1 to 3) of a product; None for a column it doesn't have."""
    names = [(i + 1, (o.get("name") or "").strip()) for i, o in enumerate((p.get("options") or [])[:3])]
    condition = next((i for i, n in names if _CONDITION_COLUMN.search(n)), None)
    names = [(i, n) for i, n in names if i != condition and not _SKIP_COLUMN.search(n)]
    colours = [i for i, n in names if _COLOUR_COLUMN.search(n) and not re.search(r"\blens\b", n, re.I)] \
        or [i for i, n in names if _COLOUR_COLUMN.search(n)]
    # Shops without a colour column often put it in "Style" or "Option" (Xero Shoes, Gravity Coalition).
    colours = colours or [i for i, n in names if re.fullmatch(r"styles?|options?|topsheet|version", n, re.I)]
    names = [(i, n) for i, n in names if i not in colours[1:]]  # a second colour column repeats the first
    colour = colours[0] if colours else None
    sizes = [(i, n) for i, n in names if i != colour and _SIZE_COLUMN.search(n)]
    # The plainest name is the main size: "Size" before "Size 1", either before "Length". XTRATUF's "Shoe size" is the
    # number, its "Size" the age group.
    sizes.sort(key=lambda x: (x[1].lower() != "shoe size", x[1].lower() != "size", "size" not in x[1].lower(), x[0]))
    size = sizes[0][0] if sizes else None
    return colour, size, [i for i, _ in names if i not in (colour, size)], condition


# ---------- used, demo and second-quality gear
_CONDITIONS = [("Used", r"\bused\b(?! (?:for|by|with|in|as|to)\b)|pre-?owned|\bconsign(?:ed|ment)\b|second[- ]hand|refurbished"),
               ("Demo", r"\bdemos?\b"),
               ("Blemished", r"\bblem(?:s|ished)?\b|\b2nds\b|factory seconds?"),
               ("Open box", r"\bopen[- ]box\b"), ("Sample", r"^samples?\b|\bsales(?:man)? samples?\b")]
# "Authorized used reseller": the pre-owned shoes Pacers Running sells for Relay, priced against new ones.
_CONDITION_TAGS = {"used": "Used", "consignment": "Used", "consignr": "Used", "online consignment": "Used", "pre-owned": "Used",
                   "used gear": "Used", "authorized used reseller": "Used", "demo": "Demo", "demo gear": "Demo", "blem": "Blemished",
                   "sample": "Sample", "sample boots": "Sample", "sample skis": "Sample", "sample goggles": "Sample"}


def condition_of(title, ptype="", tags="", variant_values=()):
    """"Used", "Demo", "Blemished", "Open box" or "Sample" for gear that isn't new, else ""."""
    for text in (title, ptype):
        for label, pat in _CONDITIONS:
            if re.search(pat, text or "", re.I):
                return label
    for t in tag_list(tags):
        if t in _CONDITION_TAGS or t.startswith("used-"):
            return _CONDITION_TAGS.get(t, "Used")
    return "Used" if any(_WORN.search(v or "") for v in variant_values) else ""


_NOT_GEAR = re.compile(r"\bgift ?cards?\b|\be-?gift\b|gift certificate|\bwarranty\b|protection plan|shipping (?:protection|insurance)|"
                       r"\brentals?\b|\blessons?\b|season pass|lift ticket|\btune-?up\b|\bmounting service|\bdonation\b|\breplacement\b.*\b(?:liner|part|buckle|strap|lace|basket|tip)s?\b|\bboot inserts?\b|\b(?:cuff|ratchet) buckle\b|\bski/walk mech\b|\bfixation\b|^tongue\b|\bwired audio\b|\bmask filter|\bRPS\d|\binnerboot\b|\bsole kit\b|\btip loop\b|\bshims?\b", re.I)


# What the brands on the page also make, but nobody looks for here: fishing tackle, tennis racquets, bikes, ski wax and
# tuning tools, knee pads, helmets for other sports, things for dogs.
_OFF_TOPIC = re.compile(
    r"\b(?:fly|casting|spinning|spey|fishing|travel) rods?\b(?! (?:roll|case|tube|vault|cannon))|\breels?\b|\btippets?\b|\bfly ?(?:lines?|box|tying|floatant)\b|\b(?:boat|landing) net\b|"
    r"\bracquets?\b|\brackets?\b(?! jacket)|\bbase[- ]edge\b|\b(?:side|base)?[- ]?edge (?:file|guide|bevel|sharpen|tuner|tool)|\bpocket edger\b|\bsidewall (?:cutter|planer)|\briller\b|"
    r"\bstructure (?:tool|roller)|\broto ?-?brush|\b(?:nylon|bronze|brass|copper|horsehair|boar|steel|combi|cork|wax(?:ing)?)\b.*\bbrush(?:es)?\b|\bwax(?:ing)? (?:iron|table)|\bklister\b|"
    r"\b(?:kick|glide) ?wax|\b(?:ski|snowboard|rub[- ]on|paste|liquid|racing|grip|hot|universal|cold|warm|bulk) wax\b|\bwax\b.*\b\d+ ?(?:g|ml|gm|gr|oz)\b|"
    r"\b(?:wax|base) (?:remover|cleaner|scraper|prep|binder)\b|\bp-?tex\b|\bscraper\b(?!.*\b(?:stomp|mat)\b)|\bfiberlene\b|\bfile (?:holder|guide)\b|\b(?:tuning|waxing) (?:kit|vise|table|stand)\b|"
    r"\bbrake retainer|\bhard ?wax|\bwax profile|\bwaste bag|\bfile clamp|\bsmall file\b|\bvises?\b|\bglide powder|\bfluoro|\b(?:elbow|knee|shin) (?:pads?|guards?)\b|\bknee sleeves?\b|\b(?:bike|kayak|skate|whitewater|paddling) helmets?\b|\bin-?line skates?\b|\bwheels? \d ?-?pack\b|"
    r"\b(?:road|gravel|mountain|electric|e-?) ?bikes?$|\b(?:tailgate|pickup) pad\b|\bdog (?:neckwear|bed|bowl|leash|collar|toy|jacket|coat)\b", re.I)
_OFF_TOPIC_TYPE = re.compile(
    r"^(?:fly|spinning|casting|fishing) ?(?:rods?|reels?|lines?)\b|^reels?$|^tippet|^(?:landing )?nets$|(?:road|gravel|mountain|cyclocross|electric|complete) bikes?$|^29er$|^bicycles?\b|"
    r"(?:bike|knee|elbow) (?:pads|protection)$|protective pads|tailgate pads|(?:edge|waxing|structure|tuning) tools$|klister|^hydrocarbon$|^liquid & easy apply$|^binders$|in-?line skat|"
    r"racquet sports|hunting accessories|tools & maintenance|(?:bike|cycling|paddling|kayaking|skate) helmets?$|toiletry kits", re.I)


def not_gear(title, ptype=""):
    """Things shops list that don't belong on the page: gift cards ("$500 gift card, 84% off"), rentals, lessons, warranties,
    spare parts (the lower half of a trekking pole, a boot's buckle) and what's off its topic."""
    title, ptype = title or "", (ptype or "").strip()
    return bool(_NOT_GEAR.search(title) or _OFF_TOPIC.search(title) or _OFF_TOPIC_TYPE.search(ptype)
                or re.search(r"gift ?cards?|rental|service|warranty|lesson|\bspare parts?\b|replacement|(?:boot|binding|pole)s? parts\b", ptype, re.I))
