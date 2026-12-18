# Gear Deals

A daily list of ski and outdoor gear on sale, gathered from store websites.

GitHub runs the scan every morning (8:07 AM Mountain, with two later backup runs that only scan if the morning one
didn't happen) and publishes the page with GitHub Pages. To scan right away, open the **Actions** tab, choose
**Scan deals**, and click **Run workflow**.

## What gets scanned
- **Arc'teryx Outlet** and **arcteryx.com**, men's and women's, with stock checked size by size.
- **evo**: all Arc'teryx, plus everything in evo's sale section.
- **Other stores** (`catalog_stores` in `config.json`): Shopify stores whose public catalogs are read, such as Sports Basement,
  Ski Essentials, Strafe, Flylow, Burton, Gear Exchange, Ascent Outdoors, Neptune Mountaineering, Alpenglow Sports, Skirack,
  Jans, Mountain Chalet, Gear West, Paragon Sports, Gearhead Outfitters, Proozy, Outdoor Play, Stio, Black Diamond,
  Cotopaxi, Topo Designs, Blauer Board Shop, Bivouac, Ski & Tennis Station, Gorsuch, Utah Ski Gear, Darkside Snowboards,
  Second Ascent and Ski Country Sports.
  From these stores only the brands in `brand_tiers` are kept, plus shoes from the brands in `footwear_brands`,
  plus the types in `also_keep`: ski helmets and cashmere sweaters from every brand, Smith goggles and Gregory backpacks.
- **Surf and fly shops** (Patagonia, including its swim trunks): Real Watersports, Cleanline Surf, Jack's Surfboards,
  Wetsuit Wearhouse, Sun Diego, Fly Fish Food, Lost Coast Outfitters, Vail Valley Anglers, Front Range Anglers,
  Westbank Anglers, Fly and Field, Ashland Fly Shop and Madison River Outfitters. Same rules as the other stores.
- **Shoe retailers read like the other stores** (only `footwear_brands` shoes, so their fashion brands stay out):
  Shoebacca and Lucky Feet.
- **Helmet and goggle makers:** Smith, Anon, Pret and Bern. Only their ski helmets (and Smith's goggles) are kept;
  `"brand"` names the maker when the store's vendor field says something else ("Anonoptics", "Bern Helmets").
- **Shoe stores** (`"footwear_only": true`): Lowa, Altra, La Sportiva, Xero Shoes, Oboz, Lems, KEEN, Astral, Muck Boot,
  Luna Sandals, Runners Plus, Portland Running Company, Gazelle Sports, Pacers Running, Playmakers, Potomac River
  Running, Tradehome and XTRATUF.
  Only their shoes are kept, from every brand.
- **New Balance 9060 shops:** Kith, Shoe Palace, DTLR, Feature, Lapstone & Hammer, Sneaker Politics, Villa, Daddies
  Board Shop, Renarts, Sole Classics and Undefeated. Only their New Balance collection is read (`"path"`), only names
  matching `"only": "9060"` are kept, and kids' sizes are skipped, so their other sneakers don't flood the page.
- **Cashmere shops:** Gobi Cashmere, White + Warren, Naadam, Naked Cashmere, N.Peal, Kinross, Guest in Residence,
  Autumn Cashmere, State Cashmere, Minnie Rose, InCashmere, Everlane, Jenni Kayne, Nili Lotan, Khaite, FRAME, Velvet,
  Alex Mill, Marine Layer, Mott & Bow, Club Monaco, ATM, J.Press and Hampden. Read like the other stores, so only their
  cashmere sweaters are kept (men's and women's; kids' are skipped). `"gender"` labels a shop that sells to women or
  men only and doesn't say so on its products (White + Warren, Jenni Kayne, J.Press).
Shopify only lets a catalog be read 25,000 products deep. For bigger stores (Proozy, Gear Exchange, Shoebacca) the scanner also
reads the store's brand collections for the brands it keeps, and its ski helmet, ski goggle and cashmere collections. If a store can't be read, the page shows its deals from the last scan,
marked "Not rechecked", for up to 3 days. Rental listings are skipped.

Stores that block automated checks are left out on purpose; the scanner doesn't try to get around bot protection.
Stores priced in Canadian dollars, pounds or euros are skipped so prices stay in US dollars.

## The page
- **Filters:** search, Men/Women/Unisex/Kids, Brand, Type, Size, Shoe type, Shoe size and Material take any number of ticks
  (none ticked means any). Min off and Sort pick one value. New & price drops is a single checkbox.
  Size applies to clothing; Shoe size and Shoe type apply to shoes; gear with no sizes always shows.
- **Search** also finds swim shorts by "swim", "trunks" or "boardshorts" (Patagonia's Baggies, Wavefarer, Hydropeak).
- **Types:** jackets & tops, cashmere sweaters, pants & bibs, gloves, footwear, hats & accessories, packs & bags,
  ski & snowboard gear, ski helmets, ski goggles, camping & climbing, and other. Types and materials are read from product
  names, store categories and descriptions. Men's/women's comes from the name, then the store's tags, its category and
  the product's web address.
- **Cashmere sweaters:** sweaters, cardigans, hoodies, polos and vests that are at least half cashmere. Where the shop
  states the mix ("70% cotton, 30% cashmere", including in its tags), that decides; otherwise the name has to say
  cashmere without naming another fibre ("Cotton Cashmere" is usually 5-15%), or the shop has to call it pure cashmere.
  Scarves, hats, socks, pants, dresses, coats, tanks and lounge sets aren't sweaters; "baby cashmere" is a fibre, not a
  baby's sweater. Searching "cashmere sweater" also finds a "Cashmere Crew".
- **Ski helmets:** shops file ski, bike and climbing helmets together, so a helmet's use is read from its name, then the
  shop's category, then the safety standards in its description (EN 1077 / ASTM F2040 = ski, EN 1078 / CPSC = bike,
  EN 12492 / UIAA = climbing, EN 1385 = water), then its tags and description. Climbing helmets go under camping &
  climbing; bike, surf, kayak and other helmets under other. A helmet-and-goggle package counts as a ski helmet.
- **Ski goggles:** goggles named by the product or the shop's category, without lenses, cases, cloths, straps, or
  bike, moto and swim goggles. Searching "ski helmet" or "goggles" also finds ones whose names don't say so ("Squad MAG").
- **Gregory backpacks:** daypacks, hydration packs, and backpacking and travel packs. Gregory often names a pack by the
  model alone ("Maya 20"), so its products that no rule types are counted as packs. Its duffels, totes, waist packs,
  Alpaca camp storage, luggage, rain covers, reservoirs and spare parts aren't backpacks; a "Carry-On" is one when the
  shop files it under packs (the Border travel packs, not the wheeled Cache). Searching "backpack" also finds packs
  whose names don't say so ("Baltoro 65").
- **FREE SHIPPING** tags an item when it alone reaches the shop's free-shipping total, read from the shop's homepage
  banner each scan ("Free shipping on orders over $99"), or when the shop tags the product itself (DTLR, Shoe Palace).
  Members-only, code-only, bulk-only and holiday offers don't count. `"free_shipping_over": {"Shop": 99}` in
  config.json overrides a shop (`null` = no free shipping). The shop list shows each shop's minimum.
- **Cards** show the brand logo, Men's/Women's/Kids', material tags and sizes in stock.
  **CHECK PRICE** marks 75%+ off at a reseller, which is usually a wrong "original price" from the store
  (a brand's own store isn't flagged).
- **Scan now:** anyone can start a fresh scan from the button at the top (at most one an hour). It counts down for as
  long as the last full scan took, then turns into **Refresh** once the new prices are published. On the home screen, pulling down reloads.

## Scan button relay (`relay/`)
The page can't hold a GitHub key, so the button talks to a small Cloudflare Worker (`relay/worker.js`) that holds one.
1. Make a fine-grained GitHub token: only this repository, permission **Actions: read and write**.
2. Cloudflare's "Import a repository" builds it straight from this repo (`wrangler.toml` is at the top level, root
   directory `/`). Or from this folder: `npx wrangler login`, `npx wrangler deploy`, then
   `npx wrangler secret put GITHUB_TOKEN` and paste the token. In the dashboard the token is a **Secret** named
   `GITHUB_TOKEN` under the worker's Settings → Variables and Secrets.
3. Put the worker's address in `config.json` as `scan_api`. With it empty, the button just reloads the page.
- **Prices change quickly.** Always check the store's page before buying.

## Settings (`config.json`)
- `min_discount_percent`: what counts as a great deal (40); `collect_from_percent`: the lowest discount kept (20).
- `brand_tiers`: brands that `watch_only` stores collect. `footwear_brands`: shoe brands those stores also collect.
- `also_keep`: types those stores also collect whatever the brand tier: `{"kind": "helmets"}` and
  `{"kind": "cashmere"}` (every brand), `{"kind": "goggles", "brands": ["Smith"]}` and
  `{"kind": "backpacks", "brands": ["Gregory"]}` (only the brands listed; "Smith" also matches "Smith Optics").
  "backpacks" are the packs worn on the back, out of packs & bags.
- `exclude_brands`: brands left out everywhere (now Jones, which also drops Jones New York).
- `catalog_stores`: Shopify stores to read. `footwear_only` keeps only shoes; `default_shoe_type` is used when a shoe's
  type can't be worked out from its name; `gender` ("women" or "men") labels products that don't say.

## Run it yourself
Python 3.10+ with no extra packages:

```
python deal_watcher.py
```

It writes `deals.html` (and `version.json`, which the published page checks for newer scans).
`python fetch_logos.py` saves logos for brands added to its list into `logos/` (`--force` fetches them all again).
