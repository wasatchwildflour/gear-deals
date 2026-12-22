# Gear Deals

A daily page of men's and women's outdoor and ski clothing and gear on sale. It reads 154 shops, works out which listings are
the same product, and shows each product once, at its lowest price, with every other shop's price one tap away. Each brand has
a grade for its quality, and each deal a rating that says how good it really is.

GitHub runs the scan every morning (8:07 AM Mountain, with two later backup runs that only scan if the morning one
didn't happen) and publishes the page with GitHub Pages. To scan right away, use the page's **Scan now** button, or open
the **Actions** tab, choose **Scan deals**, and click **Run workflow**. Tick **Only the page** there to publish a change to how
the page looks in about a minute: it keeps the prices of the last scan and doesn't read any shop.

## The files
- `deal_watcher.py`: the run itself, the price history and the page's data.
- `shops.py`: reads the shops' catalogs, their homepage offers (free shipping, promo codes), and stock.
- `gear.py`: what a product is: maker, type, gender, sizes, materials, condition.
- `compare.py`: which listings are the same product, and what it usually costs.
- `page_template.html`: the page. `config.json`: the shops and settings. `brands.json`: the brands, how good they are and what to show.
- `logos/`: brand logos; for a new brand, add its website to `fetch_logos.py` and run it.
- `tests.py`: checks of all the rules, on names and prices shops really use. Run `python tests.py` before publishing a change.
- `relay/`: the small Cloudflare Worker behind the Scan button.

## What gets scanned
- **Arc'teryx, Arc'teryx Outlet and evo** have readers of their own. Every other shop is in `catalog_stores` in
  `config.json`. Most run on Shopify, which publishes its catalog; a few run on Lightspeed or WooCommerce (`"platform"`).
- **What's kept:** the brands that `brands.json` says to show, all they make or only their shoes, and the types in `also_keep`:
  ski helmets and cashmere sweaters from every brand, Smith goggles, Gregory backpacks, and Kahtoola and Hillsound spikes. Shoe shops
  (`"footwear_only": true`) keep the shoes of every brand.
- **New Balance 9060s** come from ten sneaker shops of which only the 9060s are read (`"path"` and `"only"`), adults' sizes only.
- **Left out:** children's things, rentals, lessons, gift cards, spare parts, fishing rods, racquets, bikes, ski wax and tuning
  tools, and the brands in `exclude_brands`.
- Shops that block automated reading are left out on purpose; the scanner doesn't try to get around it. So are shops
  priced in Canadian dollars, pounds or euros: each scan reads a shop's currency from its homepage, and leaves the shop
  out if it isn't US dollars.
- If a shop can't be read, the page keeps its deals from the last scan, marked "Not rechecked", for up to 3 days.

## Finding the best price
- **Same product, one card.** Listings are matched by the maker's barcodes and style numbers, then by name with the brand,
  colours, seasons and filler words taken out. A name made only of common words ("Classic Shorts") needs the same full
  price as well. Men's and women's versions, and used gear, stay apart.
- **Words only some shops use.** "Preview" and "Preview Goggles", or "Nimbus 28" and "GEL-Nimbus 28", are one product when
  the price agrees too. Words that name another version keep products apart: a hoody and a jacket, insulated and shell pants.
- **Wide shoes and short or long legs** are sizes of the same product ("9 Wide", "M Short"), whatever the shop's title says.
- **Who it's for.** When a shop doesn't say, the maker's number tells, or the name other shops use, or the run of shoe sizes: 5 to 11
  is a women's shoe, 7 to 13 a men's. The page's Men and Women filters go by it.
- **Usual price.** What most shops charge at full price, with the maker's own shop counting double.
- **Made-up discounts.** When a shop's "was" price is well above what other shops agree on, the discount is worked out from
  the usual price instead, and the card says so. The same when a shop marks down an already lowered price, and when a
  "sale" costs no less than other shops charge every day.
- **Shops that often overstate.** Each scan checks every shop's "was" prices against the others'. When a quarter of them are
  well too high, the rest of that shop's are believed less easily.
- **Unmarked sales.** A shop that sells at least 20% under what other shops agree on is on the page even if it doesn't call
  it a sale. So is a shop that beats every sale price found, and one colour of a jacket at $224.98 when the shop asks $449.95
  for the rest. Not when it looks like another list price: last year's, or that of goggles with a plainer lens.
- **Sales hidden from the catalog.** Burton, Ski Essentials and Alpenglow Sports only show sale prices on the product's own
  page. `"sale_tags"` marks those products, and their pages are read too. For Ski Essentials, `"sale_lists"` reads the sale
  prices of three whole collections from the shop's own search service, which is quicker.
- **Price history.** The page says when a price is new, dropped, or the lowest seen so far. What the first scan of a shop or a brand
  finds isn't marked new.
- **The same size counts.** Price, original price and discount always come from the same size, and sizes with another price
  say so.

## How good a brand and a deal are
- **Brand grades** are S, A, B and C in `brands.json`, with a line about each brand. They're an opinion, from what the brand makes,
  tests and reputation. Tap a brand on the page to see its grade, how its normal prices compare with other brands making the same
  things ($ to $$$$), and how much of its range is on sale. **Brand guide** at the top lists them all.
- **Deal ratings** (Top, Great, Good, Fair) come from points, about 100 at most:
  - 25 for what it really saves, going by the usual price at other shops. An original price nobody confirms counts a little less.
  - 25 for its price next to similar things from brands of the same grade: "Ski jackets from brands this good usually cost about $390".
  - 23 for how rarely the brand is this cheap. Half off means little from a brand with half its range at half off.
  - 20 for the brand's grade, and a few for being the lowest of several shops or the lowest price seen so far.
- A deal is never "Top" when no other shop confirms the original price or when somebody else sells it for less, and at most "Good" when
  it's used, or when its price is still above what others charge without a sale. **Check price** replaces the rating when the
  original price looks wrong. Compare lists the reasons for each rating.
- The points are worked out on the page (`rate()` in `page_template.html`), because they depend on the size and shop picked. The
  usual prices, the brands' price levels and how often they're on sale come from the scan (`typical_prices` and `price_levels`
  in `deal_watcher.py`).

## The page
- **Search** understands sizes and who it's for ("mens size 10 hiking boots", "ski boots 27.5", "9060"), and finds things by
  what they are even if the name doesn't say ("swim trunks" finds Baggies, "backpack" finds a Baltoro 65). For "ski jacket",
  "running shorts" and the like, the scanner reads what a piece is made for from each shop's category, tags and description.
  A shop's name finds everything there ("ski barn"), but its words don't count on their own.
- **Filters:** men/women/unisex, type, brand quality, brand, style (ski jackets, rain jackets, vests...), discount, price, clothing
  and shoe size, material, shop, "Great deals only", "New & price drops", "Free shipping" and "Hide used & demo gear". Links keep
  the filters, so a filtered page can be shared.
- **40%+ off** shows by default. Smaller discounts, from 20%, are in a file of their own (`more.json`) that loads once the page is
  open, so it opens with half the weight. The page says when there are great deals among them.
- **A card** shows the deal's rating, the brand and its grade, the lowest price, the shop, sizes in stock there and the tags: free
  shipping, new, price drop, final sale, used. **Check price** means 75%+ off at a reseller, often a wrong original price; from
  50% when the only other shop asks far less, the shop often overstates, or it has several absurd ones and nobody else sells the product.
- **Compare** opens every shop's price for the product, by size and colour, with shipping and promo codes. "S" at one shop
  and "S (51-55cm)" at another count as the same size.
- **FREE SHIPPING** means this item alone reaches the shop's free-shipping total, as its homepage states it, or the shop tags
  the product itself. Offers for members, with codes, or for bulk orders don't count.
- **Scan now:** anyone can start a fresh scan (at most one an hour). It counts down for as long as the last full scan took,
  then turns into **Refresh**. On the home screen, pulling down reloads.

## Scan button relay (`relay/`)
The page can't hold a GitHub key, so the button talks to a small Cloudflare Worker (`relay/worker.js`) that holds one.
1. Make a fine-grained GitHub token: only this repository, permission **Actions: read and write**.
2. Cloudflare's "Import a repository" builds it straight from this repo (`wrangler.toml` is at the top level, root
   directory `/`). Or from this folder: `npx wrangler login`, `npx wrangler deploy`, then
   `npx wrangler secret put GITHUB_TOKEN` and paste the token. In the dashboard the token is a **Secret** named
   `GITHUB_TOKEN` under the worker's Settings → Variables and Secrets.
3. Put the worker's address in `config.json` as `scan_api`. With it empty, the button just reloads the page.

## Settings (`config.json`)
- `min_discount_percent`: the discount shown by default (40). `collect_from_percent`: the lowest discount kept (20).
- `also_keep`: types kept whatever the brand: `{"kind": "helmets"}`, `{"kind": "cashmere"}`, or only from some brands:
  `{"kind": "goggles", "brands": ["Smith"]}`, `{"kind": "backpacks", "brands": ["Gregory"]}`.
- `exclude_brands`: brands left out everywhere.
- `free_shipping_over`: overrides a shop's free-shipping total, for example `{"Shop": 99}`, or `{"Shop": null}` for none.
- `request_delay_seconds`: the pause between two requests to the same shop.
- `catalog_stores`, one line per shop. Besides `store` and `base_url`:
  - `platform`: `lightspeed` or `woocommerce`; Shopify when left out.
  - `footwear_only`: keep only shoes, from every brand. `default_shoe_type`: when a shoe's name doesn't tell.
  - `brand`: the maker, for a brand's own shop that writes something else on its products.
  - `gender`: for a shop that only sells to `women` or `men` and doesn't say so.
  - `path` and `only`: read one collection, and keep just the names that match.
  - `sale_tags`: tags of products whose sale price is only on their own page. `sale_lists`: collections read from the shop's search service.
  - `made_up_was`: a tag of products whose "was" price means nothing. Proozy's `NYCMode` items sell at the normal price.
  - `sections`: collections to read as well when a catalog is over Shopify's limit of 25,000 products.

## Brands (`brands.json`)
One line per brand:
- `tier`: S, A, B or C. Change the letter to change the grade; the words for each are at the top, in `tiers`.
- `about`: the line shown when somebody taps the brand.
- `show`: `all` for everything it makes, `shoes` for its shoes only. Without it the brand is only graded, for when it's on the page
  through `also_keep` or a shoe shop.
- `also`: other ways shops write its name. `shoemaker`: a shoe brand that also makes clothes.

## Run it yourself
Python 3.10+ with no extra packages:

```
python deal_watcher.py
```

It writes `deals.html` and `more.json`. The price history is in `data/`.
