"""Gear Deals scanner.

Reads every shop in config.json, keeps the gear that's on sale, compares each product's price across shops, and writes
deals.html, a page that works on its own.

  shops.py    reads the shops' catalogs
  gear.py     works out what a product is: maker, type, gender, sizes, materials
  compare.py  finds the same product at different shops, and what it usually costs

Run:  python deal_watcher.py
      python deal_watcher.py --page https://...   puts the prices of the page at that address into the current page_template.html
Only uses the Python standard library.
"""

import base64
import collections
import json
import re
import sys
import time
import zlib
from datetime import datetime, timedelta, timezone
from pathlib import Path

import compare
import gear
import shops
from shops import log

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
CONFIG_PATH = HERE / "config.json"
STATE_PATH = DATA / "state.json"  # price history
DEALS_PATH = DATA / "deals.json"  # the last scan's items, for shops that can't be read next time
LOG_PATH = DATA / "scan.log"
PAGE_PATH = HERE / "deals.html"
TEMPLATE_PATH = HERE / "page_template.html"
FORMAT = 2  # of the two files in data/
NEW_DAYS = 3  # how long NEW and PRICE DROP tags stay
STALE_DAYS = 3  # how long deals from a shop that can't be read stay up


# ---------------------------------------------------------------- brands and types

def settle_brands(rows, brands):
    """Gives every product its maker's name, spelled one way."""
    names = gear.unify_names(collections.Counter(r["brand"] for r in rows if not r["known"]))
    own = {gear.brand_key(r["shop"]): r["shop"] for r in rows}  # "White & Warren" -> "White + Warren", as its own store says
    for r in rows:
        if not r["known"]:
            r["brand"] = own.get(gear.brand_key(r["brand"])) or names.get(r["brand"], r["brand"])
    # Some shops file products under a vendor that isn't a brand ("RELAY" at Pacers Running) and put the real one in the
    # name: "Women's Saucony Switchback 2". When most of a shop's products under one vendor start with another brand,
    # that's the maker.
    seen = {gear.brand_key(r["brand"]): r["brand"] for r in rows if r["brand"]}
    groups = collections.defaultdict(list)
    for r in rows:
        if not r["known"]:
            groups[(r["shop"], r["brand"])].append(r)
    for (_, name), rs in groups.items():
        hits = [(r, *brands.lead(r["title"], seen)) for r in rs]
        hits = [(r, b, rest) for r, b, rest in hits if b and gear.brand_key(b) != gear.brand_key(name)]
        if not name or len(rs) >= 3 and len(hits) >= 0.6 * len(rs):  # no name: Salty Peaks gives no maker at all
            for r, b, rest in hits:
                r["brand"], r["title"] = b, rest
    # Still no maker ("Womens Vantage Snowboard Helmet"): the only one whose product has that name elsewhere.
    blank = [r for r in rows if not r["brand"]]
    makers, kinds = collections.defaultdict(set), {r["kind"] for r in blank}
    for r in rows:
        if r["brand"] and r["kind"] in kinds:
            makers[(r["kind"], compare.model_words(r["title"], r["brand"]))].add(r["brand"])
    for r in blank:
        words = compare.model_words(r["title"])
        found = makers.get((r["kind"], words), ()) if words else ()
        if len(found) == 1:
            r["brand"], = found
    for r in rows:
        r["bkey"] = gear.brand_key(r["brand"])


def finish(i, colours, brands):
    """An item's maker, tidy name, colour, type and discount."""
    r = i["row"]
    i.update(brand=r["brand"], bkey=r["bkey"], gender=r["gender"], pid=r["pid"], gid=r["gid"],
             discount=round((1 - i["price"] / i["msrp"]) * 100))
    i["name"], i["colour"] = gear.tidy_name(i["name"], i["colour"], (r["vendor"], gear.clean_vendor(r["vendor"]), r["brand"]))
    if not i["colour"]:  # shops that list each colour as its own product: "P-6 Logo Trucker Hat-Light Star Pink"
        i["name"], i["colour"] = compare.split_colour(i["name"], colours)
    maybe = i.pop("maybe_colour", ())
    if not i["colour"]:
        i["colour"] = gear.tidy_colour(next((c for c in maybe if compare.is_colour(c, colours)), ""))
    kind = r["hint"] or ("pants" if r.get("legs") else brands.kind_of(i["name"], i["category"], i["bkey"]))
    # Shops often leave the category blank: an unclassified item sold in shoe sizes is a shoe. In shoe shops that also
    # goes for names that sound like clothing ("Hood River", "Mesa Crew"). Kids' clothing comes in number sizes too.
    # A brand that makes clothing (Patagonia at Playmakers) is taken at its word there.
    shoe_shop = i["footwear_store"] and i["bkey"] not in brands.tiers and not gear.is_clothing(i["name"], i["category"])
    maybe_shoe = kind in ("other", "tops", "pants") if shoe_shop else kind == "other" and i["gender"] != "kids"
    if maybe_shoe and not r["hint"] and gear.looks_like_shoe_sizes(i["sizes"], shoe_shop=shoe_shop):
        kind = "footwear"
    i["kind"] = kind


def settle_types(items):
    """Shops file the same thing differently, so each product gets the type (and shoe type) most of its shops give it."""
    groups = collections.defaultdict(list)
    for i in items:
        groups[i["gid"]].append(i)
    for g in groups.values():
        votes = collections.Counter(kind for _, kind in {(i["source"], i["kind"]) for i in g})
        # Helmets, goggles and cashmere are read from the description, so they beat a guess from the name.
        kind = max(votes, key=lambda k: (k in ("helmets", "goggles", "cashmere"), k != "other", votes[k], k))
        shoe = collections.Counter(i["shoe_type"] for i in g if i["shoe_type"] != "Other shoes")
        for i in g:
            i["kind"] = kind
            i["shoe_type"] = (shoe.most_common(1)[0][0] if shoe else "Other shoes") if kind == "footwear" else ""
            i["backpack"] = kind == "packs" and gear.is_backpack(i["name"], i["category"])


def shown(i, brands):
    """Whether the page shows an item: everything from the brands in brand_tiers, shoes from footwear_brands, the types in
    also_keep, and in shoe shops the shoes of every brand."""
    if i["adults_only"] and i["gender"] == "kids":  # the 9060 shops and cashmere: men's and women's only
        return False
    if i["footwear_store"] and i["kind"] == "footwear":
        return True
    return (i["bkey"] in brands.tiers or brands.kept_kind(i["kind"], i["bkey"], i["backpack"])
            or (i["kind"] == "footwear" and i["bkey"] in brands.shoe_keys))


# ---------------------------------------------------------------- comparing prices

def unmarked_sales(scan, groups, items):
    """Items for products a shop sells well below what everyone else charges, or below every sale price found, or below its
    own price for the other colours, without saying they're on sale."""
    best, was, found = {}, {}, []  # the lowest sale price of each product, and the lowest "original" a shop gives
    for i in items:
        gid = i["row"]["gid"]
        if not i["condition"]:
            best[gid] = min(i["price"], best.get(gid, 1e9))
            if not i.get("shaky"):
                was[gid] = min(i["msrp"], was.get(gid, 1e9))
    for gid, g in groups.items():
        several = len({r["shop"] for r in g}) > 1
        for r in g:
            if not r.get("raw") or not several and r["regular"]:
                continue
            u = compare.usual_price(g, scan.is_own_shop, judge=r) if several else None
            usual = compare.unmarked_sale(r, g, scan.is_own_shop, scan.floor) if several else None
            if not usual and r["now"] < best.get(gid, 0) * 0.995:
                usual = (u or [was.get(gid)])[0]
                if usual and compare.another_list_price(r, g, usual):
                    usual = None
            usual = usual or compare.one_colour_down(r, u)
            if usual:
                found += shops.product_items(scan, r["shop_cfg"], json.loads(zlib.decompress(r["raw"])), r, usual=usual)
    return found


def correct_originals(items, groups, scan):
    """Some shops overstate what a product used to cost ("was $459.95" for an $89 shirt), and some mark down a sale price
    again. When other shops agree on a different normal price, the discount is worked out from that one instead."""
    fixed, seen, known, absurd = collections.Counter(), {}, [], collections.defaultdict(set)
    for i in items:
        r = i["row"]
        if not r["condition"] and not scan.is_own_shop(r["shop"], r["bkey"]):
            usual = compare.usual_price(groups[r["gid"]], scan.is_own_shop, judge=r)
            known.append((i, usual, (r["shop"], r["kind"] == "footwear")))
            if compare.agreed(usual):
                seen[(r["shop"], r["kind"] == "footwear", r["pid"])] = i["msrp"] >= usual[0] * 1.15
                if i["msrp"] >= usual[0] * 1.6:
                    absurd[r["shop"]].add(r["pid"])
    # Shops that were too high for a quarter of the products other shops have as well aren't believed as easily.
    checked = collections.Counter(k[:2] for k in seen)
    wrong = collections.Counter(k[:2] for k, high in seen.items() if high)
    shaky = {k for k, n in checked.items() if n >= 10 and wrong[k] * 4 >= n}
    if shaky:
        log("original prices often too high: " + ", ".join(f"{s} {'shoes' if shoes else 'other gear'} ({wrong[s, shoes]} of {checked[s, shoes]})" for s, shoes in sorted(shaky)))
    for i, usual, shop in known:
        rows = [r for r in groups[i["row"]["gid"]] if r is not i["row"] and not r["condition"]]
        backed = any(p >= i["msrp"] * 0.97 for r in rows if r["shop"] != shop[0] for p in r["prices"])
        if usual and any(r["shop"] == shop[0] and not r["on_sale"] and r["regular"] and abs(r["regular"] / usual[0] - 1) <= 0.08 for r in rows):
            usual = (usual[0], usual[1] + 1, usual[2], usual[3] + 1)  # the shop itself has another colour at the usual price
        high = compare.overstated(i["msrp"], usual, i["price"], backed, shop in shaky)
        if high or compare.understated(i["msrp"], usual, i["row"]["title"]) and not i["year"]:  # an older model cost less
            i["claimed"], i["msrp"] = i["msrp"], max(usual[0], i["price"])
            fixed["overstated" if high else "understated"] += 1
        elif not backed and (shop in shaky and not compare.agreed(usual) or usual and i["msrp"] >= usual[0] * 1.5 and compare.looks_normal(usual[0])
                             or not usual and i["price"] <= i["msrp"] * 0.45 and len(absurd[shop[0]]) >= 3):
            # Nobody else has that original price, and there's reason to doubt it: the shop's are often too high, the other
            # shops say much less, or it's a big discount at a shop with several absurd ones ("$16.95, was $120" for a $25 leash).
            i["shaky"] = True
    # One "original" price on everything a shop discounts from a brand, far above prices that differ a lot themselves, is
    # made up: "was $400" on helmets at $65, $150 and $210.
    alike = collections.defaultdict(list)
    for i in items:
        if not i["row"]["condition"]:
            alike[(i["source"], i["row"]["bkey"], i["row"]["kind"])].append(i)
    for g in alike.values():
        prices = [i["price"] for i in g]
        if len({i["row"]["pid"] for i in g}) >= 3 and len({i["msrp"] for i in g}) == 1 and 2 * min(prices) <= max(prices) <= 0.6 * g[0]["msrp"]:
            for i in g:
                i["claimed"], i["msrp"] = i["msrp"], i["price"]
            fixed["overstated"] += len(g)
    return fixed


# ---------------------------------------------------------------- price history

def days_ago(iso, now):
    try:
        return (now - datetime.fromisoformat(iso)).total_seconds() / 86400
    except (TypeError, ValueError):
        return 1e9


def track(items, state, now):
    """Marks what is new or got cheaper in the last few days, and remembers each item's lowest price."""
    stamp, known = now.isoformat(timespec="seconds"), state["items"]
    # A shop's first scan, or the first one after the scanner learned to see more, isn't news.
    quiet_all = state["format"] < FORMAT
    for i in items:
        st = known.get(i["id"])
        if i.get("stale"):
            st = st or {}
        elif st is None or days_ago(st.get("last_seen"), now) > 7:  # new, or back after a week or more
            low = (st or {}).get("lowest_price", i["price"])
            st = known[i["id"]] = {"first_seen": stamp, "lowest_price": min(low, i["price"]), "last_price": i["price"]}
            if quiet_all or i["source"] not in state["shops"]:
                st["quiet"] = 1
        else:
            if i["price"] < st["last_price"] * 0.99:
                # A second drop within the few days counts from the first price.
                if days_ago(st.get("dropped_at"), now) > NEW_DAYS:
                    st["dropped_from"] = st["last_price"]
                st["dropped_at"] = stamp
            elif i["price"] > st["last_price"] * 1.01:
                st.pop("dropped_at", None), st.pop("dropped_from", None)
            st["last_price"], st["lowest_price"] = i["price"], min(st.get("lowest_price", i["price"]), i["price"])
        if not i.get("stale"):
            st["last_seen"] = stamp
        i["first_seen"] = st.get("first_seen") or i.get("first_seen") or stamp
        i["is_new"] = not st.get("quiet") and days_ago(i["first_seen"], now) < NEW_DAYS
        i["dropped_from"] = st.get("dropped_from") if days_ago(st.get("dropped_at"), now) < NEW_DAYS else None


def track_products(products, state, now):
    """Remembers the best price of each product across shops, so the page can say when today's is the lowest yet."""
    stamp, known = now.isoformat(timespec="seconds"), state["products"]
    for gid, offers in products.items():
        fresh = [o for o in offers if not o["condition"] and not o.get("stale")]
        if not fresh:
            continue
        best = min(o["price"] for o in fresh)
        st = known.get(gid)
        if st is None:
            # Prices seen before products were compared across shops count too, without a date.
            before = min(state["items"].get(o["id"], {}).get("lowest_price", best) for o in fresh)
            first = min((state["items"].get(o["id"], {}).get("first_seen") or stamp for o in fresh))
            st = known[gid] = {"first": first, "low": min(best, before), "high": best}
            if before < best * 0.995:
                st["low_at"] = ""
        if best < st["low"] * 0.995 or "low_at" not in st:
            st["low"], st["low_at"] = min(best, st["low"]), stamp
        st["high"] = max(st["high"], best)
        st["last_seen"] = stamp


def prune(entries, now, days=90):
    """Forgets history not seen in months, so the file doesn't grow forever."""
    for k in [k for k, st in entries.items() if days_ago(st.get("last_seen") or st.get("first_seen"), now) > days]:
        del entries[k]


# ---------------------------------------------------------------- the page's data

_WHO = r"(?:men|women|wmn|wmns|(?:(?:big|little)\s+)?kids?|unisex|ladies|adult)(?:\s['’]\s?s\b|['’]?s)?(?:\s?['’](?!\w))?"
_NAME_NOISE = re.compile(rf"^[MW](?:['’]s)?\s+(?=\S)|\bfor\s+{_WHO}(?![\w-])|\ball genders?\b|(?<![\w-]){_WHO}(?![\w-])|"
                         r"[\[(]\s*(?:outlet|sale|clearance|final sale|resale|closeout|new)\s*[\])]|"
                         r"\s[-–—]\s+(?:(?:final )?sale!?|resale|new|outlet|assorted|regular(?: length|/wide)?|[mw]`s)\s*$|"
                         r"\(\d{5}\)|\(2\d/2\d\)|"
                         r"\b(?:past|prior|last)[- ]seasons?\b|\b(?:final|closeout|clearance) sale\b|\bcloseouts?\b|\bclearance\b|"
                         r"\b20[12]\d\s?[/-]\s?(?:20)?[12]\d\b|\b20[12]\d\b|\b(?:FA|SP|FW|SS|F|S|W)['’]?2\d\b", re.I)


def short_name(name):
    """A product's name without what the page shows elsewhere: "Men's Nano Puff Hoody - Past Season" -> "Nano Puff Hoody"."""
    out = _NAME_NOISE.sub(" ", name)
    out = re.sub(r"\s*[-–—(,]\s*(?:used|demo|open box|blem(?:ished)?|2nds?)\)?(?=\s*(?:$|[-–—(,]))|^(?:used|demo)\s+", " ", out, flags=re.I)
    out = re.sub(r"[(\[]\s*[)\]]", " ", out)
    out = re.sub(r"\s+([-–—|,/])(?=\s*(?:[-–—|,/+]|$))", " ", out)
    out = re.sub(r"\s{2,}", " ", out).strip(" -–—|,:/")
    out = re.sub(r"^&\s+(?=\S)", "", out)  # "Kids' & Toddlers' Midweight Set"
    # "W Speedgoat 7", "Ws Powslayer Pants", "Ultra 100 V3 W", "F1 M's"
    out = re.sub(r"^(?:W|M|WM|W[Ss]|M[Ss])\s+(?=[A-Z0-9])|\s+(?:W|[MW]['’]s)$", "", out)
    return out if len(out) >= 3 else name


def product_name(offers, rows, scan):
    """The name most shops use, preferring the maker's own and ones that aren't in capitals."""
    votes = collections.defaultdict(collections.Counter)  # "Gel-Nimbus 28" and "GEL-NIMBUS 28" count as one name, spelled two ways
    for r in rows:
        n = gear.tidy_name(short_name(r["title"]), "", (r["vendor"], r["brand"], *(("TNF",) if r["bkey"] == "thenorthface" else ())))[0]
        n = compare.split_colour(short_name(n), scan.colour_words)[0]
        votes[re.sub(r"[^a-z0-9+]+", " ", compare.plain(n)).strip()][n] += 3 if scan.is_own_shop(r["shop"], r["bkey"]) else 1
    if not votes:  # only offers from a shop that couldn't be read this time
        return gear.tidy_name(short_name(offers[0]["name"]), "", (offers[0]["brand"],))[0]
    best = votes[max(votes, key=lambda k: (sum(votes[k].values()), -len(k), k))]
    return max(best, key=lambda n: (not n.isupper(), best[n], n))


def product_gender(offers, rows):
    """Who a product is for: what the shops that say agree on, else unisex."""
    says = {r["gender"] for r in rows or offers} - {"unisex"}
    return says.pop() if len(says) == 1 else "unisex"


_DULL_WORDS = set("a an and the of for with in on to by from or new sale all shop our best gifts gift mens men womens women kids kid "
                  "unisex youth adult apparel clothing gear outlet clearance season past prior last closeout default product products "
                  "misc other general type collection collections item items accessories outdoor outdoors sports".split())


def search_words(name, offers, rows):
    """Words other shops use for a product, or its shop category, that its name on the page doesn't have, so a search
    for "fleece" finds a Retro-X and "hoodie" a Hoody."""
    have = set(re.findall(r"[a-z0-9]+", name.lower())) | _DULL_WORDS | set(re.findall(r"[a-z0-9]+", offers[0]["brand"].lower()))
    votes = collections.Counter()
    for text in sorted({r["title"] for r in rows} | {i["category"] for i in offers}):
        votes.update(w for w in dict.fromkeys(re.findall(r"[a-z][a-z0-9]+", compare.plain(text))) if w not in have)
    # What it's made for ("ski", "running"), if a third of the shops that say anything about that agree.
    said = {i["source"]: i["uses"] for i in offers if i.get("uses")}
    uses = collections.Counter(u for us in said.values() for u in us)
    return " ".join(dict.fromkeys([w for w, _ in votes.most_common(12)] + [u for u, n in uses.most_common() if n * 3 >= len(said) and u not in have]))


def shop_words(names, products):
    """The words of each shop's name that a search may use on their own: "clymb" and "campmor", but not the "ski" of Ski Barn,
    or its rain jackets would come up as ski jackets."""
    split = lambda s: [gear.brand_key(w) for w in re.split(r"[\s-]+", s)]
    used = collections.Counter(w for p in products for w in {*split(p["n"]), *p.get("w", "").split()})
    return {n: " ".join(w for w in split(n) if len(w) > 2 and used[w] < 5 and w not in ("the", "and")) for n in names}


class Tables:
    """Lists that offers point into, so long texts (photo addresses, brand names) are sent once."""

    def __init__(self):
        self.lists = collections.defaultdict(dict)

    def __call__(self, name, value):
        return self.lists[name].setdefault(value, len(self.lists[name]))

    def values(self, name):
        return list(self.lists[name])


# Bits of an offer's "flags" number, read by the page's script.
NEW, STALE, SHIPS_FREE, FINAL, UNMARKED, OVERSTATED, OWN_SHOP, SHAKY = 1, 2, 4, 8, 16, 32, 64, 128


def page_data(items, groups, scan, banners, problems, state, now):
    """Everything the page shows, packed small: one entry per product, with every shop's offers inside."""
    t, cfg = Tables(), scan.cfg
    products = collections.defaultdict(list)
    for i in items:
        products[i["gid"]].append(i)
    track_products(products, state, now)
    # Shopify serves each shop's photos from one folder.
    folders = collections.defaultdict(collections.Counter)
    for i in items:
        folders[i["source"]][photo_folder(i["image"])] += 1
    homes = {s["store"]: s["base_url"].rstrip("/") for s in shops.all_shops(cfg)}
    day0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
    sizes = {s: n for n, s in enumerate(sorted({s for i in items for s in i["sizes"]}, key=lambda s: (gear.size_order(s), s)))}
    out = []
    for gid, offers in products.items():
        rows = groups.get(gid, [])
        offers = sorted(offers, key=lambda i: i["price"])  # the lowest price first
        by_shop = collections.defaultdict(list)
        for i in offers:
            by_shop[i["source"]].append(i)
        listing = []
        for shop, its in by_shop.items():
            links = {i["url"] for i in its}
            folder = folders[shop].most_common(1)[0][0]
            for url in sorted(links, key=lambda u: min(i["price"] for i in its if i["url"] == u)):
                colours = []
                for i in (x for x in its if x["url"] == url):
                    image = i["image"].split("?")[0] if folder and i["image"].startswith(folder) else i["image"]
                    flags = (NEW * bool(i["is_new"]) + STALE * bool(i.get("stale")) + SHIPS_FREE * bool(i["free_ship"]) + FINAL * bool(i["final"])
                             + UNMARKED * bool(i["unmarked"]) + OVERSTATED * bool(i.get("claimed"))
                             + OWN_SHOP * scan.is_own_shop(shop, i["bkey"]) + SHAKY * bool(i.get("shaky")))
                    extra = {k: v for k, v in (("c", i["condition"]), ("y", i["year"]), ("d", i["dropped_from"]), ("w", i.get("claimed")),
                                               ("z", {sizes[s]: p for s, p in i["size_prices"].items()})) if v}
                    first = max(0, (datetime.fromisoformat(i["first_seen"]) - day0).days)
                    offer = [i["colour"], i["price"], i["msrp"], [sizes[s] for s in i["sizes"]], i["variant"] or 0,
                             image[len(folder):] if folder and image.startswith(folder) else image, flags, first]
                    colours.append(offer + ([extra] if extra else []))
                home = homes.get(shop, "") + "/products/"
                listing.append([t("shops", shop), url[len(home):] if url.startswith(home) else url, colours])
        first, usual = offers[0], compare.usual_price(rows, scan.is_own_shop) if rows and not offers[0]["condition"] else None
        specs = {x for i in offers for x in i["specs"]}
        # One shop's description may mention another product, so with several shops a material needs two of them.
        tech = gear.merge_tech([i["tech"] for i in {i["source"]: i for i in offers}.values()], 2 if len(by_shop) >= 4 else 1)
        # Other shops that have it at their normal price.
        full_price = [r for r in rows if r["in_stock"] and not r["condition"] and r["shop"] not in by_shop]
        cheapest = min(full_price, key=lambda r: r["now"], default=None)
        st = state["products"].get(gid, {})
        name = product_name(offers, rows, scan)
        p = {"g": gid, "n": name, "b": t("brands", first["brand"]), "k": first["kind"], "x": product_gender(offers, rows), "o": listing}
        if p["x"] == "kids" and (age := compare.age_label([r["title"] for r in rows] or [first["name"]])):
            p["a"] = age
        if words := search_words(name, offers, rows):
            p["w"] = words
        if first["shoe_type"]:
            p["s"] = first["shoe_type"]
        if tech:
            p["t"] = [t("tech", x) for x in tech]
        if specs:
            p["f"] = sorted(specs)
        if any(i["backpack"] for i in offers):
            p["p"] = 1
        if usual and (usual[1] >= 2 or usual[2]):
            p["u"] = [usual[0], usual[1]] + ([1] if usual[2] else [])  # the price, how many shops charge it, whether its maker does
        if full_price:
            p["r"] = len({r["shop"] for r in full_price})
            if cheapest["now"] < first["price"] * 0.995:  # a "sale" that costs more than another shop's normal price
                p["c"] = [cheapest["now"], cheapest["shop"]]
        if st and days_ago(st["first"], now) >= 7 and st["high"] > st["low"] * 1.02:
            p["l"] = [st["low"], st.get("low_at", "")[:10], st["first"][:10]]
        out.append(p)
    out.sort(key=lambda p: p["g"])
    fresh, findable = {}, shop_words(t.values("shops"), out)
    for name in t.values("shops"):
        over, codes, _ = banners.get(name, (None, [], ""))
        folder = folders[name].most_common(1)[0][0] if folders[name] else ""
        fresh[name] = {"n": name, "u": homes.get(name, ""), "i": folder, "w": findable[name], **({"s": over} if over is not None else {}),
                       **({"c": codes} if codes else {})}
    listed = {s["store"] for s in shops.all_shops(cfg)}
    return {
        "generated": now.isoformat(timespec="seconds"), "threshold": int(cfg.get("min_discount_percent", 40)),
        "floor": int(cfg.get("collect_from_percent", 20)), "scan_api": cfg.get("scan_api", ""),
        "shops": list(fresh.values()), "quiet_shops": sorted(listed - set(fresh) - set(problems)), "problems": sorted(problems),
        "brands": [[b, scan.brands.tiers.get(gear.brand_key(b), "")] for b in t.values("brands")],
        "all_brands": [b for b in scan.brands.names if gear.brand_key(b) in scan.brands.tiers],
        "tech": t.values("tech"), "sizes": list(sizes), "products": out,
    }


def photo_folder(url):
    m = re.match(r"https://cdn\.shopify\.com/s/files/[\d/]+/|https://[^/]+/cdn/shop/", url or "")
    return m.group(0) if m else ""


def logos():
    """Brand logos from logos/ and material logos from logos/tech/ (see fetch_logos.py), embedded so the page works offline.
    Keys: "arcteryx", "norrona", ... and "tech/goretex", "tech/primaloft", ..."""
    out, types = {}, {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".ico": "image/x-icon", ".svg": "image/svg+xml"}
    for folder, prefix in ((HERE / "logos", ""), (HERE / "logos" / "tech", "tech/")):
        for p in sorted(folder.iterdir()) if folder.is_dir() else []:
            if p.is_file() and p.suffix.lower() in types:
                out[prefix + p.stem] = f"data:{types[p.suffix.lower()]};base64," + base64.b64encode(p.read_bytes()).decode()
    return out


def write_page(data):
    page = TEMPLATE_PATH.read_text(encoding="utf-8")
    good = sum(1 for p in data["products"] if any(1 - o[1] / o[2] >= data["threshold"] / 100 - 0.005 for l in p["o"] for o in l[2]))
    for mark, value in (("DATA", data), ("LOGOS", logos())):
        # Every "<" is written as \u003c so nothing in a product's name can close the page's <script> tag.
        page = page.replace(f"/*__{mark}__*/", json.dumps(value, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c"))
    page = page.replace("__SHOPS__", str(len(data["shops"]) + len(data["quiet_shops"]))).replace("__DEALS__", f"{good:,}")
    PAGE_PATH.write_text(page, encoding="utf-8")


def republish(url):
    """A change to how the page looks, without reading the shops: the prices stay the ones on the page at url."""
    write_page(json.loads(shops.fetch(url).split('id="data">', 1)[1].split("</script>", 1)[0]))
    log(f"page written with the prices of {url}")
    return 0


# ---------------------------------------------------------------- the run

def load_json(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def load_state():
    state = load_json(STATE_PATH, {})
    for key, empty in (("items", {}), ("products", {}), ("counts", {}), ("shops", [])):
        state.setdefault(key, empty)
    state.setdefault("format", 1)
    return state


def earlier_items(problems, now):
    """The last scan's items from shops that couldn't be read this time, marked as not rechecked. After a few days
    without a check they're dropped, so a shop that stays down doesn't keep old deals up."""
    prev = load_json(DEALS_PATH, {})
    if prev.get("format") != FORMAT:
        return []
    return [dict(i, stale=True) for i in prev.get("items", [])
            if i["source"] in problems and days_ago(i.get("checked"), now) < STALE_DAYS]


def main():
    DATA.mkdir(exist_ok=True)
    shops.LOG_FILE = LOG_PATH
    cfg = load_json(CONFIG_PATH, None)
    if cfg is None:
        log("config.json is missing or not valid JSON")
        return 1
    started, state = time.time(), load_state()
    now = datetime.now(timezone.utc).astimezone()
    log(f"scan start: {len(shops.all_shops(cfg))} shops")

    scan = shops.Scan(cfg, state["counts"])
    items, problems = shops.read_shops(scan)
    try:
        banners = shops.shop_banners(cfg)
    except Exception as e:  # never let this sink a scan
        log(f"shop banners couldn't be read: {e}")
        banners = {}
    foreign = {s: b[2] for s, b in banners.items() if b[2] not in ("", "USD")}
    if foreign:
        log("left out, prices aren't in US dollars: " + ", ".join(f"{s} ({c})" for s, c in sorted(foreign.items())))
        scan.rows = [r for r in scan.rows if r["shop"] not in foreign]
        items = [i for i in items if i["source"] not in foreign]
        scan.cfg = cfg = {**cfg, "catalog_stores": [s for s in cfg["catalog_stores"] if s["store"] not in foreign]}
    t0 = time.time()
    settle_brands(scan.rows, scan.brands)
    uses = collections.Counter(c for names in scan.colours.values() for c in names)
    scan.colour_words = compare.colour_words(uses)
    groups = compare.group_rows(scan.rows, scan.colour_words)
    fixed = correct_originals(items, groups, scan)
    hidden = unmarked_sales(scan, groups, [i for i in items if 1 - i["price"] / i["msrp"] >= scan.floor - 0.005])
    items = list({i["id"]: i for i in reversed(items + hidden)}.values())
    for i in items:
        finish(i, scan.colour_words, scan.brands)
    settle_types(items)
    floor = round(scan.floor * 100)
    items = [i for i in items if i["discount"] >= floor and i["source"] not in problems and shown(i, scan.brands)]
    log(f"compared {len(scan.rows)} products in {time.time() - t0:.0f}s: {len(groups)} different ones, "
        f"{sum(1 for g in groups.values() if len({r['shop'] for r in g}) > 1)} at more than one shop; "
        f"{sum(1 for i in items if i['unmarked'])} items on sale without saying so; original prices corrected: "
        f"{fixed['overstated']} too high, {fixed['understated']} too low")

    for i in items:
        # Free shipping when the shop tags the product, or this item alone reaches the shop's free-shipping total.
        over = banners.get(i["source"], (None,))[0]
        i["free_ship"] = i["ship"] == "free" or (i["ship"] != "no" and over is not None and i["price"] >= over)
        i["checked"] = now.isoformat(timespec="seconds")  # when the price was last confirmed at the shop
        del i["row"]
    items += earlier_items(problems, now)
    track(items, state, now)
    data = page_data(items, groups, scan, banners, problems, state, now)
    prune(state["items"], now), prune(state["products"], now)
    state.update(format=FORMAT, last_scan=now.isoformat(timespec="seconds"), counts={**state["counts"], **scan.counts},
                 shops=sorted(set(state["shops"]) | {s["store"] for s in shops.all_shops(cfg)} - set(problems)))

    STATE_PATH.write_text(json.dumps(state, separators=(",", ":")), encoding="utf-8")
    DEALS_PATH.write_text(json.dumps({"format": FORMAT, "generated": data["generated"], "items": items}, ensure_ascii=False,
                                     separators=(",", ":")), encoding="utf-8")
    write_page(data)
    great = [i for i in items if i["discount"] >= data["threshold"]]
    log(f"scan done in {(time.time() - started) / 60:.1f} min: {len(data['products'])} products on sale at {floor}%+ in {len(items)} listings, "
        f"{len({i['gid'] for i in great})} of them at {data['threshold']}%+ in {len(great)} listings; "
        f"{len(problems)} shops couldn't be read" + (f" ({', '.join(sorted(problems))})" if problems else ""))
    return 0


if __name__ == "__main__":
    sys.exit(republish(sys.argv[2]) if sys.argv[1:2] == ["--page"] else main())
