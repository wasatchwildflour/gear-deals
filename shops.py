"""Reads the shops: every product's price, sizes and stock, from each shop's public catalog.

Most shops run on Shopify, which publishes its whole catalog as JSON (/products.json). A few run on Lightspeed or
WooCommerce, which have their own JSON feeds, and the Arc'teryx sites are read from their listing pages. Each shop gets
one request at a time with a pause in between; shops that refuse automated reading aren't in config.json at all.
Only uses the Python standard library.
"""

import collections
import concurrent.futures as cf
import gzip
import html
import json
import re
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
import zlib
from datetime import datetime

import compare
import gear

SHOPIFY_MAX_PAGES = 100  # Shopify refuses page 101+, so a catalog stops at 25,000 products
SHOPS_AT_ONCE = 11
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")
LOG_FILE = None  # set by deal_watcher.main()


def log(msg):
    line = f"{datetime.now():%Y-%m-%d %H:%M:%S}  {msg}"
    try:
        print(line, flush=True)
    except Exception:
        pass  # pythonw has no console
    if LOG_FILE:
        with LOG_FILE.open("a", encoding="utf-8") as f:
            f.write(line + "\n")


def fetch(url, accept="text/html,application/json"):
    # gzip cuts a 250-product catalog page from a few MB to a few hundred KB.
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": accept, "Accept-Encoding": "gzip",
                                               "Accept-Language": "en-US,en;q=0.9"})
    for attempt in range(4):
        wait = 3 * (attempt + 1)
        try:
            with urllib.request.urlopen(req, timeout=40) as r:
                body = r.read()
                if (r.headers.get("Content-Encoding") or "").lower() == "gzip":
                    body = gzip.decompress(body)
                return body.decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code in (400, 401, 403, 404, 406, 410) or attempt == 3:  # the first few won't change on a retry
                raise
            if e.code in (429, 430, 503):  # asked to slow down: wait as long as the shop says
                asked = (e.headers.get("Retry-After") if e.headers else "") or ""
                wait = min(int(asked), 90) if asked.isdigit() else 15 * (attempt + 1)
        except Exception:  # network hiccup
            if attempt == 3:
                raise
        time.sleep(wait)


def fetch_json(url):
    return json.loads(fetch(url, accept="application/json"))


class ShopProblem(Exception):
    """A shop that answered, but not with something usable."""


class Scan:
    """What one run collects while shops are read, several at a time."""

    def __init__(self, cfg, last_counts=None):
        self.cfg = cfg
        self.floor = float(cfg.get("collect_from_percent", cfg.get("min_discount_percent", 40))) / 100
        self.delay = float(cfg.get("request_delay_seconds", 1.0))
        self.brands = gear.BrandBook(cfg)
        self.rows = []  # every product the page could show, on sale or not (compare.row), for comparing prices
        self.colours = collections.defaultdict(set)  # shop -> the colour names it uses
        self.counts = {}  # shop -> how many products its catalog lists
        self.last_counts = last_counts or {}

    def wait(self, seconds=None):
        time.sleep(self.delay if seconds is None or not self.delay else seconds)

    def counted(self, store, n, whole_catalog=True):
        """Notes how many products a shop lists. A catalog that suddenly shrinks to a fraction is a broken feed, not the
        end of its sales, so the shop counts as unread this once (the next scan compares with the new number)."""
        self.counts[store] = n
        before = self.last_counts.get(store, 0)
        if before >= 40 and n < before * (0.3 if whole_catalog else 0.02):
            raise ShopProblem(f"lists only {n} products, {before} last time")

    def is_own_shop(self, shop, bkey):
        """A brand's own shop knows its real prices: "Arc'teryx Outlet" for Arc'teryx, "Muck Boot" for Muck Boot Company."""
        s = gear.brand_key(shop)
        return min(len(s), len(bkey)) >= 3 and (s.startswith(bkey) or bkey.startswith(s))


def money(v):
    try:
        return float(str(v or 0).replace(",", ""))
    except ValueError:
        return 0.0


# ---------------------------------------------------------------- what a product becomes

# Skis, boards, bindings and packs come in a women's version that says so; everything else worn comes in both. Camping
# gear, helmets, goggles and hats are the same thing whoever a shop lists them for.
_FIT = {"camp": "any", "helmets": "any", "goggles": "any", "accessories": "any", "snow": "version", "packs": "version"}


def quick_kind(p):
    """Type of a product straight from a feed: helmets, goggles and cashmere by their own rules, else None."""
    title, ptype, tags, body = p["title"], p.get("product_type") or "", p.get("tags"), p.get("body_html") or ""
    text = f"{title} {ptype} {' '.join(gear.tag_list(tags))}".lower()
    if "helmet" in text or "goggle" in text:
        hint = gear.head_gear(title, ptype, tags, body)
        if hint:
            return hint
    if "cashmere" in text or "cashmere" in body.lower():
        return gear.cashmere_sweater(title, ptype, tags, body)
    return None


# Gregory's packs for women have names of their own, and many shops leave out who they're for.
_GREGORY_WOMENS = re.compile(r"\b(?:amber|deva|maven|jade|kalmia|facet|juno|maya|octal|swift|sula)\b", re.I)


def product_gender(s, p, kind):
    """men, women, kids or unisex: from the name, then the tags, the category and the URL, then the shop's own default."""
    g = gear.gender_of(gear.spell_out_who(p["title"], (p.get("vendor") or "").strip(), kind), [" ".join(gear.tag_list(p.get("tags"))), p.get("product_type") or "",
                               (p.get("handle") or "").replace("-", " ")], default=s.get("gender") or "unisex")
    size = gear.option_columns(p)[1]
    said = [v.get(f"option{size}") or "" for v in p.get("variants") or []] if size else []
    if said and all(re.match(r"\d+\s*-?\s*\d*\s*(?:years?|yrs?|months?|mos?)\b", x, re.I) for x in said):
        return "kids"  # a sweater in "3-4 years"
    if g == "unisex" and re.search(r"\sM\s+\||\sM$" if kind == "footwear" else r"\sM\s+\|", p["title"]):
        return "men"  # "CLOUDSOMA MOC 1 M | 1043-BLACK"; elsewhere an M at the end can be the size
    if g == "unisex" and kind == "packs" and re.search(r"\bgregory\b", f"{p.get('vendor')} {p['title']}", re.I) and _GREGORY_WOMENS.search(p["title"]):
        return "women"
    if g == "unisex" and (kind == "footwear" or s.get("footwear_only")):
        # Shoes that don't say, but only come in children's sizes ("9060" in 3.5 to 7).
        nums = gear.shoe_numbers(said)
        if len(nums) >= 3 and (max(nums) <= 7 or any(1 <= n <= 3 for n in nums)):
            return "kids"
        who = gear.who_wears(said, p["title"], p.get("vendor") or "")
        return {"baby": "kids", "": g}.get(who, who)
    return g


def take_product(scan, s, p):
    """One product from a shop's feed (Shopify's shape; the other readers convert theirs). Returns an item for each
    colour on sale, and notes what the shop charges, on sale or not, so prices can be compared across shops."""
    if not p.get("title") or not p.get("variants") or gear.not_gear(p["title"], p.get("product_type")):
        return []
    gear.split_columns(p)
    full_title, (p["title"], width) = p["title"], gear.clean_title(p)
    p["title"] = re.sub(r"\bHOKA ONE ONE\b", "HOKA", p["title"], flags=re.I)  # its old name, still used by some shops
    store, vendor, variants = s["store"], s.get("brand") or p.get("vendor") or "", p["variants"]
    brand, key = scan.brands.of(vendor, p["title"], store)
    hint = quick_kind(p)
    if not (brand or s.get("footwear_only") or hint in scan.brands.kinds_from_anyone):
        return []
    if scan.brands.is_excluded(vendor, brand):
        return []
    if s.get("made_up_was", "-").lower() in gear.tag_list(p.get("tags")):  # their "original" price is the normal one times 1.3
        for v in variants:
            v["compare_at_price"] = None
    colour, size, _, cond = gear.option_columns(p)
    if colour:
        scan.colours[store].update(compare.colour_key(x) for v in variants if (c := v.get(f"option{colour}")) for x in (c, gear.tidy_colour(c)))
    kind = hint or scan.brands.kind_of(p["title"], p.get("product_type") or "", key)
    in_sizes = [v.get(f"option{size}") or "" for v in variants] if size else []
    if in_sizes and (kind == "other" and gear.looks_like_shoe_sizes(in_sizes, bool(s.get("footwear_only")))
                     or kind in ("tops", "pants") and not hint and gear.has_half_sizes(in_sizes)):
        kind = "footwear"  # the name doesn't say, the sizes do: "Cielo X1 2.0" in "M12", the "KM2 Jogger" in 8.5
    # "Trango Tower Extreme GTX" in 42 and 43, filed under "Mountaineering"
    by_size = gear.kind_by_size(key, in_sizes) if kind == "other" or kind == "camp" and key in ("lasportiva", "scarpa") else None
    kind = {"ski boots": "footwear", "boots": "footwear"}.get(by_size, by_size or kind)
    legs = kind == "tops" and not hint and gear.has_leg_lengths(p)
    if legs:
        kind = "pants"
    p["title"], width = gear.take_fit(p["title"], kind, width)
    condition = gear.condition_of(full_title, p.get("product_type"), p.get("tags"),
                                  [v.get(f"option{cond}") for v in variants] if cond else ())
    r = compare.row(store, p["id"], brand or gear.maker_of(vendor), key, product_gender(s, p, kind), p["title"],
                    [(money(v.get("price")), money(v.get("compare_at_price")), bool(v.get("available"))) for v in variants],
                    [v.get("sku") for v in variants],
                    fit="body" if re.search(r"\bsocks?\b", p["title"], re.I) else _FIT.get(kind, "body"), condition=condition)
    r.update(vendor=vendor, known=bool(brand), hint=hint, kind=kind, width=width, legs=legs, category=(p.get("product_type") or "").strip(),
             shoe_type="Ski boots" if by_size == "ski boots" else None)
    if r["gender"] == "kids" and kind == "footwear" and gear.who_wears(in_sizes) == "baby":
        r["age"] = "baby"  # "574" in 4 to 10, next to the big kids' "574" in 3.5 to 7
    items = product_items(scan, s, p, r)
    # Kept in full only while it might turn out to be a sale the shop doesn't mark (unmarked_sales in deal_watcher.py).
    if r["in_stock"] and not items and not condition:
        r["raw"] = zlib.compress(json.dumps({k: p.get(k) for k in (
            "id", "title", "vendor", "product_type", "tags", "handle", "url", "body_html", "options", "variants", "images")}).encode(), 1)
        r["shop_cfg"] = s
    scan.rows.append(r)
    return items


def product_items(scan, s, p, r, usual=None):
    """One item per colour of a product that is in stock and on sale. The price, the original price and the discount all
    come from the same size: a dog pad's M at $37.49 (was $49.99) and L at $44.96 (was $59.95) are both 25% off, not 37%.
    usual: what other shops charge, for a product its shop discounts without saying so."""
    colour_col, size_col, extra_cols, _ = gear.option_columns(p)
    by_colour = {}
    for v in p["variants"]:
        price = money(v.get("price"))
        if not v.get("available") or price <= 0:
            continue
        was = max(money(v.get("compare_at_price")), price)
        if usual:
            was = max(usual, was)
        if 1 - price / was < scan.floor - 0.0001:
            continue
        by_colour.setdefault((v.get(f"option{colour_col}") if colour_col else "") or "", []).append((price, was, v))
    if not by_colour:
        return []
    store, tags, ptype, body = s["store"], p.get("tags"), p.get("product_type") or "", p.get("body_html") or ""
    tag_text = " ".join(gear.tag_list(tags))
    images = {i.get("id"): i["src"] for i in p.get("images") or [] if i.get("src")}
    first_image = next((i["src"] for i in p.get("images") or [] if i.get("src")), "")
    title_key = gear.brand_key(p["title"])
    # An option that's the same for every size says nothing, unless it's a width or a length ("Wide", 32" inseam).
    always = {i for i in extra_cols if len({v.get(f"option{i}") for v in p["variants"]}) == 1}

    def label(v):
        more = [r["width"]] if r["width"] else []
        for i in extra_cols:
            x, key = v.get(f"option{i}") or "", gear.brand_key(v.get(f"option{i}"))
            repeats = len(x.split()) >= 2 and len(key) >= 8 and key in title_key  # the product's name again: "Inov8 Roclite"
            if x and not repeats and (i not in always or gear.fit_word(x) or r["kind"] == "pants" and re.match(r"(?:2[6-9]|3[0-8])\b", x)):
                more.append(x)
        return gear.size_label(v.get(f"option{size_col}") if size_col else "", more, legs=r["kind"] == "pants",
                               shoes=r["kind"] == "footwear" or bool(s.get("footwear_only")), who=r["gender"], cm=r["kind"] == "snow")
    shared = {
        "source": store, "row": r, "name": p["title"], "category": ptype, "condition": r["condition"],
        "footwear_store": bool(s.get("footwear_only")),
        "ship": ship_tag(tags), "final": bool(re.search(r"final[\s_-]*sale", f"{p['title']} {tag_text}", re.I)),
        "year": compare.model_year(p["title"]), "unmarked": bool(usual), "uses": gear.uses_of(r["kind"], p["title"], ptype, tags, body),
        "specs": gear.specs_of(body, p["title"], tag_text), "tech": gear.tech_of(body, p["title"]),
        "shoe_type": gear.shoe_type_of(f"{p['title']} {ptype}", tag_text, body, default=r.get("shoe_type") or s.get("default_shoe_type")),
        "url": p.get("url") or f"{s['base_url'].rstrip('/')}/products/{p['handle']}",
        "maybe_colour": [] if colour_col else gear.colour_beside(tags, p.get("handle"), p["title"]),
    }
    items = []
    for colour, vs in by_colour.items():
        # The cheapest of the sizes with the biggest discount leads; other sizes keep their own prices.
        top = max(1 - x[0] / x[1] for x in vs)
        price, was, lead = min((x for x in vs if 1 - x[0] / x[1] >= top - 0.05), key=lambda x: x[0])
        sizes = {}
        for pr, _, v in sorted(vs, key=lambda x: x[0]):
            sizes.setdefault(label(v), pr)
        image = next((images[v["image_id"]] for _, _, v in vs if v.get("image_id") in images), None) \
            or (lead.get("featured_image") or {}).get("src") or first_image
        items.append({**shared, "id": f"{store.lower()}:{p['id']}:{colour}", "colour": colour, "price": price, "msrp": was,
                      "variant": None if p.get("url") else lead.get("id"), "image": image,
                      "sizes": sorted(sizes, key=gear.size_order),
                      "size_prices": {k: v for k, v in sizes.items() if abs(v - price) > 0.005}})
    return items


def ship_tag(tags):
    """'free' or 'no' when the shop tags a product's shipping (DTLR, Shoe Palace), else None."""
    t = " ".join(tags) if isinstance(tags, list) else str(tags or "")
    if re.search(r"no[\s_-]*free[\s_-]*shipping|exclude[\s_-]*free[\s_-]*shipping|free[\s_-]*shipping[\s_-]*(?:no|excluded)\b", t, re.I):
        return "no"
    if re.search(r"(?:^|[\s,_])free[\s_-]*shipping(?![a-z])(?![\s_-]*(?:no|excluded))", t, re.I):
        return "free"
    return None


# ---------------------------------------------------------------- Shopify

def shopify_pages(scan, url):
    """A Shopify products.json feed, page by page: 250 products each, 100 pages at most."""
    for page in range(1, SHOPIFY_MAX_PAGES + 1):
        products = fetch_json(f"{url}?limit=250&page={page}")["products"]
        scan.wait()
        if products:
            yield products
        # Hidden products are taken out after the pages are cut, so a page that's a little short isn't the last one.
        if len(products) < 125:
            return


def brand_collections(scan, base, sections=None):
    """The collections of a shop's catalog worth reading on their own: the brands this page shows ("Patagonia") and the
    types kept from every brand ("Ski & Snowboard Helmets", "Cashmere"), and those whose address matches sections."""
    want = set(map(gear.brand_key, scan.brands.names))
    kinds = {r["kind"] for r in scan.brands.rules}
    by_title = "|".join(pat for k, pat in (("helmets", r"\b(?:ski|snow)\b.*\bhelmets?\b"),
                                          ("goggles", r"\b(?:ski|snow)\b.*\bgoggles?\b"),
                                          ("cashmere", r"\bcashmere\b")) if k in kinds) or r"(?!)"
    handles = []
    for page in range(1, SHOPIFY_MAX_PAGES + 1):
        found = fetch_json(f"{base}/collections.json?limit=250&page={page}").get("collections") or []
        scan.wait()
        if not found:
            break
        handles += [c["handle"] for c in found if c.get("products_count", 1) and (
            gear.brand_key(c.get("title")) in want or re.search(by_title, c.get("title") or "", re.I)
            or sections and re.search(sections, c["handle"]))]
    return handles


def read_shopify(scan, s):
    """Any Shopify shop: its products.json feed has every variant's price and stock.
    "path" reads one collection instead of the whole catalog; "only" keeps just the products whose name matches it (the
    sneaker shops read for New Balance 9060s); "sections": more collections to read when the catalog is too big to read to
    the end; "sale_tags" and "sale_lists": see read_sale_pages and read_sale_lists."""
    base, path, store = s["base_url"].rstrip("/"), s.get("path", "/products.json"), s["store"]
    only = re.compile(s["only"], re.I) if s.get("only") else None
    sale_tags = re.compile(s["sale_tags"], re.I) if s.get("sale_tags") else None
    items, seen, look_up, listed, pages, sale_prices = [], set(), [], 0, 0, {}
    if s.get("sale_lists"):
        try:
            sale_prices = read_sale_lists(scan, s)
        except Exception as e:  # its product pages have the prices too
            log(f"{store}: sale lists couldn't be read: {e}")

    def take(products):
        for p in products:
            if p["id"] in seen or only and not only.search(p.get("title") or ""):
                continue
            seen.add(p["id"])
            if p["id"] in sale_prices:
                mark_down(p, {v["id"]: sale_prices[p["id"]].get(v.get("sku"), 0) for v in p.get("variants") or []})
                items.extend(take_product(scan, s, p))
            elif sale_tags and hides_sale(scan, s, p, sale_tags):
                look_up.append(p)
            else:
                items.extend(take_product(scan, s, p))
    for products in shopify_pages(scan, f"{base}{path}"):
        pages, listed = pages + 1, listed + len(products)
        take(products)
    log(f"{store}{'' if path == '/products.json' else ' ' + path}: {listed} products listed"
        + (f", {len(seen)} match {s['only']!r}" if only else ""))
    scan.counted(store, listed)
    if pages >= SHOPIFY_MAX_PAGES and path == "/products.json":
        # The catalog is too big to read to the end (Proozy has more than 25,000 products), so read the brands on their own.
        before, handles = len(seen), []
        try:
            handles = brand_collections(scan, base, s.get("sections"))
        except Exception as e:  # keep the 25,000 products already read
            log(f"{store}: brand collections couldn't be read: {e}")
        for h in handles:
            try:
                for products in shopify_pages(scan, f"{base}/collections/{h}/products.json"):
                    take(products)
            except Exception as e:
                log(f"{store}: collection {h} couldn't be read: {e}")
        log(f"{store}: catalog too big to read in full, so {len(handles)} brand and type collections were read too "
            f"({len(seen) - before} more products)")
    if look_up:
        items += read_sale_pages(scan, s, look_up)
    return items


# ---------- shops whose feed leaves their sales out

def mark_down(p, prices):
    """Puts sale prices the feed leaves out into a product: {variant id: price}. Returns how many sizes got cheaper."""
    n = 0
    for v in p.get("variants") or []:
        full = money(v["price"])
        if 0.1 * full < prices.get(v["id"], 0) < 0.99 * full:
            v["compare_at_price"], v["price"], n = full, prices[v["id"]], n + 1
    return n


def read_sale_lists(scan, s):
    """{product id: {sku: price}} from the lists behind the "Show more" button on Ski Essentials' own pages. They have every
    size's sale price, 48 products at a time, where read_sale_pages needs a page for each product."""
    url, found = s["sale_lists"]["url"], {}
    for collection in s["sale_lists"]["collections"]:
        for page in range(1, SHOPIFY_MAX_PAGES + 1):
            products = fetch_json(f"{url}&page={page}&limit=48&collection_scope={collection}").get("products") or []
            scan.wait()
            for p in products:
                prices = next((m["value"] for m in p.get("metafields") or [] if m.get("key") == "online_variant_prices"), "{}")
                found[p["id"]] = {sku: money(x) for sku, x in json.loads(prices).items()}
            if len(products) < 48:
                break
    log(f"{s['store']}: {len(found)} products in its sale lists")
    return found


def hides_sale(scan, s, p, sale_tags):
    """Whether a product is tagged as on sale while the feed says full price, and is something the page shows."""
    variants = [v for v in p.get("variants") or [] if v.get("available")]
    tags = [t for t in gear.tag_list(p.get("tags")) if sale_tags.search(t)]
    small = [re.search(r"(?<!\d)(\d\d?)\s?% off", t) for t in tags]
    if tags and all(m and int(m.group(1)) < scan.floor * 100 for m in small):  # "15% off" isn't enough for the page
        return False
    return bool(variants and tags) \
        and not any(money(v.get("compare_at_price")) > money(v.get("price")) * 1.02 for v in variants) \
        and bool(scan.brands.of(s.get("brand") or p.get("vendor"), p["title"], s["store"])[0]
                 or quick_kind(p) in scan.brands.kinds_from_anyone)


def read_sale_pages(scan, s, products):
    """Burton, Ski Essentials and Alpenglow put sale prices only on their product pages: the feed still says full price.
    Config "sale_tags" is a pattern for the tags that mark those products; each one's page is read for its real price."""
    items, cheaper = [], 0
    for p in products[:600]:
        scan.wait()
        try:
            prices = page_prices(fetch(f"{s['base_url'].rstrip('/')}/products/{p['handle']}", accept="text/html"), p)
        except Exception as e:
            log(f"  {s['store']}: page for {p['handle']} couldn't be read: {e}")
            prices = {}
        cheaper += mark_down(p, prices)
        items += take_product(scan, s, p)
    log(f"{s['store']}: {min(len(products), 600)} of {len(products)} sale pages read, {cheaper} sizes marked down")
    return items


def page_prices(page, p):
    """{variant id: price} that a product page shows. Read from the page's own product data (every size's price, the same
    data search engines use), or from the sale price it displays."""
    variants, found = p.get("variants") or [], {}

    def walk(o):
        for x in o if isinstance(o, list) else o.values():
            if isinstance(x, (list, dict)):
                walk(x)
        if isinstance(o, dict) and o.get("url") and money(o.get("price")) > 0:
            query = urllib.parse.parse_qs(urllib.parse.urlsplit(html.unescape(str(o["url"]))).query)
            if query.get("variant"):  # Burton: "?variant=4471..."
                found[query["variant"][0]] = money(o["price"])
            elif query:  # Ski Essentials: "?color=matte+black&helmet+size=m"
                values = {v[0].strip().lower() for v in query.values()}
                for v in variants:
                    own = {(v.get(f"option{i}") or "").strip().lower() for i in (1, 2, 3)} - {""}
                    if own and own <= values:
                        found[str(v["id"])] = money(o["price"])
    for block in re.findall(r"<script[^>]*ld\+json[^>]*>(.*?)</script>", page, re.S):
        try:
            data = json.loads(block, strict=False)
        except ValueError:
            continue
        if isinstance(data, (list, dict)):
            walk(data)
    out = {v["id"]: found[str(v["id"])] for v in variants if str(v["id"]) in found}
    if any(out[v["id"]] < money(v["price"]) * 0.99 for v in variants if v["id"] in out):
        return out
    # Alpenglow shows it only as text: <sale-price form="product-form-123-...">$37.49</sale-price>. That's the first size in
    # stock; the others get the same percentage when it's a round one.
    m = re.search(rf"<sale-price[^>]*product-form-{p['id']}[^>]*>(.*?)</sale-price>", page, re.S)
    shown = re.search(r"\$\s?([\d,]+(?:\.\d\d)?)", re.sub(r"<[^>]+>", " ", m.group(1))) if m else None
    lead = next((v for v in variants if v.get("available")), None)
    if not shown or not lead or not 0.1 < money(shown.group(1)) / (money(lead["price"]) or 1e9) < 0.99:
        return out
    price, full = money(shown.group(1)), money(lead["price"])
    round_off = abs(price / full * 20 - round(price / full * 20)) < 0.02
    return {v["id"]: price if money(v["price"]) == full else round(money(v["price"]) * price / full, 2)
            for v in variants if round_off or money(v["price"]) == full}


# ---------------------------------------------------------------- Lightspeed (Bent Gate, Alpine Hut, Wasatch Touring)

def _options(pairs):
    """[("Color", "Black"), ("Size", "9")] -> Shopify's {"option1": "Black", "option2": "9"} and its column names."""
    return {f"option{i + 1}": v for i, (_, v) in enumerate(pairs[:3])}, [{"name": n} for n, _ in pairs[:3]]


def read_lightspeed(scan, s):
    """Lightspeed shops answer ?format=json. The listing gives each product's price; the page of each one on sale gives
    its sizes and stock. Lightspeed asks for two seconds between requests."""
    base, store, pause = s["base_url"].rstrip("/"), s["store"], max(2.0, scan.delay)
    listed, page, pages, shop_id = {}, 1, 1, None
    while page <= pages and page <= 100:
        d = fetch_json(f"{base}/collection/page{page}.html?format=json&limit=100")
        shop_id = (d.get("shop") or {}).get("id") or shop_id
        ps = d["collection"].get("products") or []
        listed.update((p["id"], p) for p in (ps.values() if isinstance(ps, dict) else ps))
        pages, page = d["collection"].get("pages") or 1, page + 1
        scan.wait(pause)
    log(f"{store}: {len(listed)} products listed")
    scan.counted(store, len(listed))

    def photo(image_id):
        return {"id": image_id, "src": f"https://cdn.shoplightspeed.com/shops/{shop_id}/files/{image_id}/500x500x2/image.jpg"}
    items = []
    for lp in listed.values():
        brand = lp["brand"].get("title", "") if isinstance(lp.get("brand"), dict) else ""
        price, was = money((lp.get("price") or {}).get("price")), money((lp.get("price") or {}).get("price_old"))
        p = {"id": lp["id"], "title": html.unescape(lp.get("title") or ""), "vendor": html.unescape(brand), "product_type": "",
             "tags": [], "options": [], "handle": (lp.get("url") or "").removesuffix(".html"), "url": f"{base}/{lp.get('url')}",
             "body_html": lp.get("description") or "", "images": [photo(lp["image"])] if lp.get("image") else [],
             "variants": [{"id": lp.get("vid"), "price": price, "compare_at_price": was, "available": bool(lp.get("available")),
                           "sku": str(lp.get("ean") or "")}]}
        ours = scan.brands.of(brand, p["title"], store)[0] or quick_kind(p) in scan.brands.kinds_from_anyone
        if ours and was > price > 0 and 1 - price / was >= scan.floor - 0.0001:
            scan.wait(pause)
            try:
                d = fetch_json(f"{p['url']}?format=json")["product"]
            except Exception as e:
                log(f"  {store}: {p['handle']} couldn't be read: {e}")
                continue
            cats = d.get("categories") or {}
            cats = sorted(cats.values() if isinstance(cats, dict) else cats, key=lambda c: -int(c.get("depth") or 0))
            p["tags"] = [html.unescape(c.get("title") or "") for c in cats]
            p["product_type"] = p["tags"][0] if cats else ""
            p["body_html"] = d.get("content") or p["body_html"]
            vs, p["variants"] = d.get("variants") or {}, []
            for v in (vs.values() if isinstance(vs, dict) else vs):
                opts, names = _options(re.findall(r'"([^":]+):\s*([^"]*)"', html.unescape(v.get("title") or "")))
                p["options"] = names or p["options"]
                stock, pr = v.get("stock") or {}, v.get("price") or {}
                p["variants"].append({"id": v.get("id"), **opts, "price": money(pr.get("price")), "sku": str(v.get("ean") or ""),
                                      "compare_at_price": money(pr.get("price_old")), "image_id": v.get("image"),
                                      "available": bool(v.get("active", True) and stock.get("available") and (
                                          not stock.get("track") or money(stock.get("level")) > 0 or stock.get("allow_backorders")))})
                if v.get("image") and v["image"] not in {i["id"] for i in p["images"]}:
                    p["images"].append(photo(v["image"]))
        items += take_product(scan, s, p)
    return items


# ---------------------------------------------------------------- WooCommerce (McU Sports, Salty Peaks, The Mountain Shop)

def read_woocommerce(scan, s):
    """WooCommerce shops have a public store API that can list just what's on sale and in stock: the products first, then
    every size of them. "delay" is the pause a shop asks for in its robots.txt."""
    base, store, pause = s["base_url"].rstrip("/"), s["store"], max(float(s.get("delay", 2)), scan.delay)

    def every(query):
        page, out = 1, []
        while page <= 100:
            got = fetch_json(f"{base}/wp-json/wc/store/v1/products?per_page=100&page={page}&on_sale=true&stock_status=instock{query}")
            scan.wait(pause)
            out += got
            if len(got) < 100:
                break
            page += 1
        return out

    def prices(x):
        pr = x.get("prices") or {}
        if pr.get("currency_code") not in (None, "USD"):
            raise ShopProblem(f"prices are in {pr.get('currency_code')}")
        unit = 10 ** int(pr["currency_minor_unit"] if pr.get("currency_minor_unit") is not None else 2)
        return money(pr.get("price")) / unit, money(pr.get("regular_price")) / unit
    parents, sizes = every(""), collections.defaultdict(list)
    for v in every("&type=variation"):
        sizes[v.get("parent")].append(v)
    log(f"{store}: {len(parents)} products on sale, {sum(map(len, sizes.values()))} sizes")
    scan.counted(store, len(parents), whole_catalog=False)
    items = []
    for d in {p["id"]: p for p in parents}.values():
        title = html.unescape(d.get("name") or "")
        cats = [html.unescape(c.get("name") or "") for c in d.get("categories") or []]
        # Few of these shops fill in the brand, but it's often one of the categories, or starts the name.
        brand = next((html.unescape(b["name"]) for b in d.get("brands") or [] if b.get("name")), "") \
            or next((c for c in cats if scan.brands.of_vendor(c)), "")
        p = {"id": d["id"], "title": title, "vendor": brand, "product_type": cats[0] if cats else "", "tags": list(cats),
             "handle": d.get("slug") or "", "url": d.get("permalink"), "options": [], "variants": [],
             "body_html": d.get("description") or d.get("short_description") or "",
             "images": [{"id": i.get("id"), "src": i.get("src")} for i in d.get("images") or []]}
        terms = {(a.get("name") or "").lower(): [html.unescape(t.get("name") or "") for t in a.get("terms") or []]
                 for a in d.get("attributes") or []}
        p["tags"] += [{"male": "mens", "female": "womens"}.get(t.lower(), t) for t in terms.get("gender", [])]
        for v in sizes.get(d["id"]) or ([d] if d.get("type") != "variable" else []):
            price, was = prices(v)
            pairs = [tuple(x.split(": ", 1)) for x in re.split(r", (?=[^,:]+: )", html.unescape(v.get("variation") or "")) if ": " in x]
            if not pairs:  # a single item names its size as an attribute
                pairs = [(n, ts[0]) for n, ts in terms.items() if n in ("size", "color", "length") and len(ts) == 1]
            opts, names = _options(pairs)
            p["options"] = names or p["options"]
            p["variants"].append({"id": v["id"], **opts, "price": price, "compare_at_price": was, "sku": v.get("sku"),
                                  "available": bool(v.get("is_in_stock", True))})
        items += take_product(scan, s, p)
    return items


# ---------------------------------------------------------------- Arc'teryx and evo

def read_arcteryx(scan, s):
    """Arc'teryx's own sites (outlet and main store). The listing gives every product's price; the page of each one on
    sale gives its colours and sizes in stock."""
    host, store, items, total = s["host"], s["store"], [], 0
    for slug in ("mens/", "womens/"):
        offset, listing = 0, []
        while True:
            inp = {"json": {"browserUserId": None, "country": "us", "filters": {}, "language": "en",
                            "limit": 100, "offset": offset, "slug": slug, "sort": "",
                            "url": f"https://{host}/us/en/c/{slug.rstrip('/')}"},
                   "meta": {"values": {"browserUserId": ["undefined"]}}}
            res = fetch_json(f"https://{host}/api/catalog.getProductListingPage?input="
                             + urllib.parse.quote(json.dumps(inp, separators=(",", ":"))))["result"]["data"]["json"]
            listing += res.get("productList") or []
            pg = res.get("pagination") or {}
            if not pg.get("hasMore"):
                break
            offset += pg.get("limit", 100)
            scan.wait()
        log(f"{store} {slug}: {len(listing)} products listed")
        total += len(listing)
        for lp in listing:
            pr, name = lp.get("priceRange") or {}, lp.get("marketingName") or lp.get("slug") or ""
            full = money(pr.get("regularPrice"))
            low = money(pr.get("minDiscountPrice")) or full
            if not full or not lp.get("slug"):
                continue
            kind = gear.kind_of(name, "")
            r = compare.row(store, lp["slug"], "Arc'teryx", "arcteryx", "men" if slug.startswith("mens") else "women", name,
                            [(low, full, True)], fit=_FIT.get(kind, "body"))
            r.update(vendor="Arc'teryx", known=True, hint=None, kind=kind)
            scan.rows.append(r)
            if 1 - low / full < scan.floor - 0.0001:
                continue
            page_url = f"https://{host}/us/en/shop/{lp['slug']}"
            scan.wait()
            try:
                data = json.loads(re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', fetch(page_url), re.S).group(1))
                p = data["props"]["pageProps"]["product"]
                items += arcteryx_items(scan, s, r, json.loads(p) if isinstance(p, str) else p, page_url)
            except Exception as e:
                log(f"  {store}: {lp['slug']} couldn't be read: {e}")
    scan.counted(store, total)
    return items


def arcteryx_items(scan, s, r, p, page_url):
    text, name = json.dumps(p), p.get("name") or r["title"]
    gender = {"men": "men", "mens": "men", "women": "women", "womens": "women"}.get((p.get("gender") or "").lower())
    if gender:
        r["gender"] = gender
    sizes = {o["value"]: o["label"] for o in (p.get("sizeOptions") or {}).get("options", [])}
    colours = {c["id"]: c for c in p.get("colourOptions") or []}
    by_colour, items = {}, []
    for v in p.get("variants") or []:
        full = money(v.get("price"))
        price = money(v.get("discountPrice")) or full
        if (v.get("stockStatus") or "").lower() in ("outofstock", "") or price <= 0 \
                or 1 - price / max(full, price) < scan.floor - 0.0001:
            continue
        by_colour.setdefault(v.get("colourId"), []).append((price, max(full, price), gear.size_label(
            sizes.get(v.get("sizeId")), legs=r["kind"] == "pants", shoes=r["kind"] == "footwear", who=r["gender"])))
    for cid, vs in by_colour.items():
        c, found = colours.get(cid, {}), {}
        price, was, _ = max(vs, key=lambda x: (round(1 - x[0] / x[1], 3), -x[0]))
        for pr, _, label in sorted(vs, key=lambda x: x[0]):
            found.setdefault(label, pr)
        items.append({
            "source": s["store"], "row": r, "id": f"{'outlet' if s['host'].startswith('outlet') else 'arcteryx'}:{p.get('id')}:{cid}",
            "name": name, "colour": c.get("label", ""), "category": p.get("categoryEnglish") or p.get("category") or "",
            "url": page_url, "variant": None, "price": price, "msrp": was, "condition": "", "year": "", "unmarked": False,
            "image": ((c.get("image") or {}).get("url") or ((c.get("heroImage") or {}).get("image") or {}).get("url") or ""),
            "specs": gear.specs_of(text, name), "tech": gear.tech_of(text, name), "shoe_type": gear.shoe_type_of(name),
            "footwear_store": False, "ship": None, "final": False,
            "sizes": sorted(found, key=gear.size_order), "size_prices": {k: v for k, v in found.items() if abs(v - price) > 0.005}})
    return items


def read_evo(scan, s):
    """evo runs on Shopify, but its catalog is too big to page through, so two collections are read: all of its
    Arc'teryx, and everything it has on sale."""
    items, seen = [], set()
    for path in ("/collections/arc-teryx/products.json", "/collections/sale/products.json"):
        listed = 0
        for products in shopify_pages(scan, s["base_url"] + path):
            listed += len(products)
            for p in products:
                if p["id"] not in seen:
                    seen.add(p["id"])
                    items += take_product(scan, s, p)
        log(f"evo {path}: {listed} products listed")
    scan.counted("evo", len(seen))
    return items


# ---------------------------------------------------------------- every shop

BUILT_IN_SHOPS = [
    {"store": "Arc'teryx Outlet", "platform": "arcteryx", "host": "outlet.arcteryx.com", "base_url": "https://outlet.arcteryx.com/us/en"},
    {"store": "Arc'teryx", "platform": "arcteryx", "host": "arcteryx.com", "base_url": "https://arcteryx.com/us/en"},
    {"store": "evo", "platform": "evo", "base_url": "https://www.evo.com"},
]
READERS = {"shopify": read_shopify, "lightspeed": read_lightspeed, "woocommerce": read_woocommerce, "arcteryx": read_arcteryx,
           "evo": read_evo}


def all_shops(cfg):
    return BUILT_IN_SHOPS + cfg.get("catalog_stores", [])


def read_shops(scan):
    """Reads every shop, several at a time. Returns (items on sale, {shop: what went wrong} for the ones that couldn't
    be read)."""
    items, problems, times = [], {}, []

    def one(s):
        t0 = time.time()
        try:
            return s["store"], READERS[s.get("platform", "shopify")](scan, s), None, time.time() - t0
        except Exception as e:  # one shop failing shouldn't sink the rest
            if not isinstance(e, (ShopProblem, urllib.error.URLError)):
                log(f"{s['store']}: {traceback.format_exc()}")
            return s["store"], [], str(e)[:200] or repr(e)[:200], time.time() - t0
    # The biggest catalogs first, so no thread is left alone with one at the end.
    shops = sorted(all_shops(scan.cfg), key=lambda s: -(10**6 if s.get("platform") in ("arcteryx", "evo") else
                                                       scan.last_counts.get(s["store"], 0)))
    with cf.ThreadPoolExecutor(max_workers=SHOPS_AT_ONCE) as ex:
        for store, got, error, seconds in ex.map(one, shops):
            items += got
            times.append((round(seconds), store))
            if error:
                log(f"{store} FAILED: {error}")
                problems[store] = error
    log("slowest shops: " + ", ".join(f"{name} {t}s" for t, name in sorted(times, reverse=True)[:8]))
    return items, problems


# ---------------------------------------------------------------- shop homepages: free shipping and promo codes

# Shops' own words, from their homepage banner: "Free shipping on orders over $99", "$75+", "on all orders".
# Offers with strings attached (members, bulk only, holiday cut-offs, regular-price items) don't count.
_SHIP_CATCH = r"member|corps|loyalty|\bbulk\b|regular(?:ly)?[- ]priced|select(?:ed)? |first order|\bapp\b|" \
              r"\bcode\b|by \d{1,2}/\d{1,2}|get it by|away from|canada|international|in[- ]store"


def page_text(page, lines=False):
    """A page's visible words. lines=True keeps its blocks apart, so a banner isn't run together with the menu below it."""
    text = re.sub(r"<(script|style|noscript|template|svg)\b.*?</\1>", " ", page or "", flags=re.S | re.I)
    if not lines:
        return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", text)))
    text = re.sub(r"</?(?:div|p|li|ul|h\d|section|header|footer|nav|button|br|tr|td|slide\S*|announcement\S*)\b[^>]*>", "\n", text, flags=re.I)
    text = html.unescape(re.sub(r"<[^>]+>", " ", text))
    return [t for t in (re.sub(r"\s+", " ", x).strip() for x in text.split("\n")) if t]


def free_shipping_over(page):
    """Order total for free shipping from a homepage's text: 0 for all orders, None if it can't be told."""
    found = []
    for m in re.finditer(r"free\s+(?:(?:standard|ground|us|u\.s\.|domestic|economy)\s+){0,2}shipping(.{0,50})", page_text(page), re.I):
        after = m.group(1)
        a = re.search(r"^[^$\d]{0,30}?\$\s?(\d{2,3})(?:\.00)?(?!\d)", after) \
            or re.search(r"^\W*(?:&|and)?\s*(?:returns\s+)?(?:on|over|above)\s+(\d{2,3})\b", after, re.I)
        every = not a and re.search(r"^\W*(?:on|for)?\s*(?:all|every)\s+(?:us\s+)?(?:orders|purchases)(?!\s*(?:over|above|of|from)?\s*[$£€\d])", after, re.I)
        # Strings attached are checked just around the offer, not in the menu text that follows it.
        near = after[:(a or every).end() + 25] if (a or every) else ""
        if near and not re.search(_SHIP_CATCH, near, re.I):
            found.append(int(a.group(1)) if a else 0)
    found = [f for f in found if f <= 300]
    return collections.Counter(found).most_common(1)[0][0] if found else None


_CODE = re.compile(r"\b(?i:codes?|coupons?)\b(?:\s+(?i:is))?\s*[:\-–]?\s*[\"“'‘]?([A-Z][A-Z0-9]{3,14})\b(?![a-z])")
_NOT_A_CODE = set("NEEDED REQUIRED NECESSARY HERE BELOW APPLIED CHECKOUT DISCOUNT AUTOMATICALLY EXCLUSIONS VALID SHOP SALE FREE SHIPPING "
                  "ENTER TODAY ONLY WITH FROM ORDERS OVER XXXX".split())
_NOT_FOR_ALL = r"first (?:order|purchase)|new customers?|subscri|sign[- ]?up|text messages|gift ?cards?|student|military"


def promo_codes(page):
    """Coupon codes a shop's homepage offers everyone, in its own words: [("SAVE20", "20% off Full Priced Clothing...")].
    Left out: codes for new customers or subscribers only, and codes with no saving next to them."""
    out = {}
    for line in page_text(page, lines=True):
        for m in _CODE.finditer(line):
            code, near = m.group(1), line[max(0, m.start() - 90):m.end() + 90]
            if code in _NOT_A_CODE or code in out or re.search(_NOT_FOR_ALL, near, re.I) \
                    or not re.search(r"\d\s?%|\$\s?\d|free\b.{0,20}shipping", near, re.I):
                continue
            half = len(line) // 2  # some banners repeat themselves to fill a scrolling strip
            if len(line) > 40 and line[:half].strip() == line[half:].strip():
                line, at = line[:half].strip(), line.find(code)
            else:
                at = m.start(1)
            words = line if len(line) <= 120 else "…" + re.sub(r"^\S*\s|\s\S*$", "", line[max(0, at - 75):at + 45]) + "…"
            out[code] = re.sub(r"\s*\*.*$", "", words).strip()
    return list(out.items())[:2]


def shop_banners(cfg):
    """{shop: (order total for free shipping or None, promo codes, currency or "")} from every shop's homepage. Config
    "free_shipping_over" ({"Shop": 99}, or {"Shop": null} for none) overrides what's read."""
    def one(s):
        try:
            page = fetch(s["base_url"].rstrip("/") + "/", accept="text/html")
            money_in = re.search(r'Shopify\.currency\s*=\s*\{\s*"active"\s*:\s*"([A-Z]{3})"', page)
            return s["store"], (free_shipping_over(page), promo_codes(page), money_in.group(1) if money_in else "")
        except Exception:
            return s["store"], (None, [], "")
    with cf.ThreadPoolExecutor(max_workers=SHOPS_AT_ONCE) as ex:
        out = dict(ex.map(one, all_shops(cfg)))
    for shop, over in (cfg.get("free_shipping_over") or {}).items():
        out[shop] = (over, *out.get(shop, (None, [], ""))[1:])
    log("free shipping: " + ", ".join(f"{k} ${v[0]}+" for k, v in sorted(out.items()) if v[0] is not None)
        + f" ({sum(v[0] is None for v in out.values())} shops without a stated minimum)")
    log("promo codes: " + ("; ".join(f"{k} {c}: {w}" for k, v in sorted(out.items()) for c, w in v[1]) or "none"))
    return out
