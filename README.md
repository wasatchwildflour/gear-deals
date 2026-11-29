# Gear Deals

A daily list of ski and outdoor gear on sale, gathered from store websites.

GitHub runs the scan once a day and publishes the page with GitHub Pages. To scan right away, open the
**Actions** tab, choose **Scan deals**, and click **Run workflow**.

## What gets scanned
- **Arc'teryx Outlet** and **arcteryx.com**, men's and women's, with stock checked size by size.
- **evo**: all Arc'teryx.
- **Other stores** (`catalog_stores` in `config.json`): Shopify stores whose public catalogs are read, such as Sports Basement,
  Ski Essentials, Strafe, Burton, Gear Exchange, Ascent Outdoors, Neptune Mountaineering, Alpenglow Sports, Skirack, Jans,
  Paragon Sports, Gearhead Outfitters, Proozy, Outdoor Play, Stio, Black Diamond and Jones.
- **Shoe stores** (`"footwear_only": true`): Lowa, Altra, Xero Shoes, Oboz, Lems, KEEN, Runners Plus,
  Portland Running Company and XTRATUF. Only their shoes are kept, from every brand.
- **Slickdeals** (`community_feeds`): public RSS search feeds from the last 21 days. These are deals people posted,
  so they cover stores that can't be scanned (REI, Amazon, Sierra, Backcountry…).

Stores that block automated checks are left out on purpose; the scanner doesn't try to get around bot protection.
Canadian-dollar stores are skipped so prices stay in US dollars.

## The page
- **Filters:** search, Men/Women, Brand, Type, Size, Shoe type, Shoe size, Material, Min off, Sort, and New & price drops.
  Size applies to clothing, Shoe size to shoes, and gear with no sizes always shows.
- **Cards** show the brand logo, Men's/Women's, material tags and sizes in stock.
  **CHECK PRICE** marks 75%+ off at a reseller, which is usually a wrong "original price" from the store.
- **Prices change quickly.** Always check the store's page before buying.

## Settings (`config.json`)
- `min_discount_percent`: what counts as a great deal (40); `collect_from_percent`: the lowest discount kept (20).
- `brand_tiers`: brands that `watch_only` stores collect. `footwear_brands`: shoe brands those stores also collect.
- `catalog_stores`: Shopify stores to read. `community_feeds`: Slickdeals searches.

## Run it yourself
Python 3.10+ with no extra packages:

```
python deal_watcher.py
```

It writes `deals.html`. `python fetch_logos.py` refreshes the brand logos in `logos/`.
