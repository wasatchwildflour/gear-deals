"""Checks of the scanner's rules, on names and prices shops really use. Run before publishing a change:

    python tests.py

Nothing here reads a shop or touches the price history in data/.
"""

import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

import compare
import deal_watcher as dw
import gear
import shops

CFG = json.loads((Path(__file__).resolve().parent / "config.json").read_text(encoding="utf-8"))
BRANDS = gear.BrandBook(CFG)


class Case(unittest.TestCase):
    def all(self, f, cases):
        """cases: (arguments..., expected)."""
        for *args, want in cases:
            with self.subTest(args):
                self.assertEqual(f(*args), want)


# ---------------------------------------------------------------- what a product is

class Types(Case):
    def test_kind(self):
        self.all(gear.kind_of, [
            ("Committed Tee", "", "tops"), ("Watertight Jacket", "", "tops"), ("Nano Puff Hoody", "Baselayers", "tops"),
            ("Merino 250 Crew", "Base Layers", "tops"), ("Organic Cotton Crewneck", "", "tops"), ("Losdos Romper - Women's", "", "tops"),
            ("Trace 1/2 Zip Turtleneck", "M SKI TURTLENECK", "tops"), ("Women's Carto Mono Triclimate", "MBIM01", "tops"),
            ("Running Tights", "", "pants"), ("Cap MW Bottoms", "", "pants"), ("3/4 Tight", "", "pants"), ("Pack Out Tights", "", "pants"),
            ("Men's Alpine Pant", "Climbing & Mountaineering", "pants"), ("Capilene Midweight Bottoms", "Base Layers", "pants"),
            ("Mercury Mitts", "", "gloves"), ("Liner Mittens", "", "gloves"), ("Liner", "Accessories > Gloves", "gloves"),
            ("Hyperport H2 Sandal", "", "footwear"), ("Stomper Boot", "", "footwear"), ("TC Pro", "Climbing Shoes", "footwear"),
            ("Nepal Evo GTX", "Mountaineering Boots", "footwear"), ("Boot Bag", "", "packs"),
            ("Step On Binding", "", "snow"), ("3D and Short Stop Snowboards", "Snowboard", "snow"), ("Blackops 98", "Skis", "snow"),
            ("Syborg Liner", "Ski Hardgoods Accessories", "snow"), ("Express Ice Screw", "", "camp"),
            ("Lost Arrow Pitons", "Climbing & Mountaineering", "camp"), ("Spot 400", "Backpacking & Camping", "camp"),
            ("Echo Printed Ubertube", "Apparel Accessories > Summer Headwear > Summer Technical Bandanas", "accessories"),
            ("Some Thing", "", "other"), ("Midweight Zip Boot Pants", "", "pants"),
            ("Spark Gloves - Belay Blue", "", "gloves"), ("Women's Capilene Midweight Baselayer", "", "tops"), ("Youth Nora Puffy", "", "tops"),
            ("Women's VECTIV Enduris III", "", "footwear"), ("Tungsten 3P", "", "camp"), ("Camalot Ultralight", "", "camp"),
            ("Women's Maipo Dress", "Skirts & Dresses", "tops"), ("Youth Baby Cap SW Hoody", "", "tops"),
            # sold in shoe departments
            ("Cirque Gaiter", "Footwear", "accessories"), ("Fast Trail Insole", "All-Gender-Footwear", "accessories"),
            ("Lace", "Footwear", "accessories"), ("Crocs Jibbitz 5 Pack", "Clogs", "accessories"), ("FreeSteps6", "Footwear", "camp"), ("Vapor Lace", "Climbing Shoes", "footwear"), ("Nanospikes Footwear Traction", "Footwear", "camp"),
            # names that need a rule of their own
            ("McMurdo Bomber Men's", "Apparel", "tops"), ("Kids' Cotton Summer Set - Graphic", "Sets", "tops"), ("Revival Pom", "", "accessories"),
            ("Black Hole Cube 3L", "Packing Accessories", "packs"), ("Hoji Free 130", "Snowsports", "footwear"), ("TLT Speed Brake", "", "snow"), ("Mach1 MV 115 W", "", "footwear"), ("S/Pro Supra BOA 105", "", "footwear"),
            ("18 mm Nylon Runner", "", "camp"), ("Camalot C4 Set", "", "camp")])

    def test_not_gear(self):
        self.all(gear.not_gear, [
            ("$500 Gift Card", "", True), ("Demo Ski Rental", "", True), ("Alpine FLZ Lower 95-110 S18", "Spare Part", True),
            ("G2 SM Replacement Liner", "Mountaineering Boots", True), ("Replacement Tent Stakes - 6pk", "Camping", False), ("Nano Puff", "", False),
            ("Men's Caribou 9mm TP Innerboot Snow Cuff", "Shoe Accessories", True), ("Mach 1 BOA 130 Ski Boots", "Boots", False)])

    def test_clothing(self):
        self.all(gear.is_clothing, [
            ("Women's Long Roga 6\" Short", "Apparel", True), ("Women's TechFit Volleyball Short", "", True), ("Mesa Crew", "", False),
            ("KM2 Jogger", "", False), ("Hood River", "", False), ("G2 Evo", "Apparel & Accessories", False)])

    def test_shoe_type(self):
        self.all(gear.shoe_type_of, [
            ("Pearl BOA (25/26) Snowboard Boots", "Snowboard boots"), ("Photon BOA Wide", "Snowboard boots"),
            ("Waverange X StepOn Snowboard Boots", "Snowboard boots"), ("Mach BOA HV 120", "Ski boots"),
            ("S/Pro Alpha 120 GW", "Ski boots"), ("Escape Outpath Prolink NNN Nordic Boot", "Ski boots"),
            ("Jackal II", "Trail running"), ("Speedgoat 6", "Trail running"), ("Bondi 9", "Running"), ("Clifton 10", "Running"),
            ("Moab 3 Mid", "Hiking"), ("X Ultra 4 GTX", "Hiking"), ("Sorel Caribou Winter Boot", "Winter & snow boots"),
            ("Kilkenny XC9 Cross Country Spike", "winter 2025, sale", "Running"), ("Phantom 6 Low Academy", "Fall/Winter footwear", "Other shoes"),
            ("Zoom Vapor 16 Soccer Cleat", "insulated, winter boots", "Other shoes"), ("Beall Low Suede Outdoor Non-Insulated", "", "", "Other shoes"),
            ("Kourt Grip", "", "grip for slippery floors, wash in warm water", "Other shoes"), ("Drifter", "", "superior off-road traction", "Other shoes"),
            ("Niseko 3.0", "subtyp1_winter boots, typ_womens", "Winter & snow boots"), ("Genesis", "subtyp1_trail running shoes", "Trail running")])

    def test_shoe_sizes(self):
        self.all(gear.looks_like_shoe_sizes, [
            (["6", "8", "10"], False), (["6", "8", "10"], True, True), (["30", "32", "34"], True, False), (["S", "M", "L"], True, False),
            (["9.5", "10", "11"], True), (["M9/W10.5", "M10/W11.5"], True), ([], True, False)])

    def test_gender(self):
        self.all(gear.gender_of, [
            ("Women's Nano Puff Jacket", "", "women"), ("Kid's Down Sweater", "", "kids"), ("W PRCP EVO FLX JKT", "", "women"),
            ("Sandal | Baby Blue", "", "unisex"), ("Trail Runner", "gender_mens", "men"), ("Element Hoody", "", "unisex"),
            ("Webber W's", "", "women"), ("Patagonia M's Down Sweater", "", "men"),
            ("Women's Hut Moc 2 - Ice Ice Baby", "", "women"), ("Snow Pile Bibs - Toddlers'", "", "kids"),
            ("Hoka - W Speedgoat 7 - Berry Jam", "", "women"), ("Hoka - M Speedgoat 7 - Bay Leaf", "", "men"), ("X Ultra 5 Mid GTX W", "", "women"),
            ("WM Vigor Heavy Sensor GL", "", "women"), ("Base Camp Duffel - M", "", "unisex")])

    def test_backpack(self):
        for name in ("Baltoro 65", "Deva 60 Women's Backpack", "Pac 6 H20 Pack | Mineral Yellow", "Maven 65 Helium Grey SM/MD",
                     "Signal 18 X-Pac Daypack", "Swift 16L H2O Hydration Pack - Women's", "Jade 43 W SM/MD | MOAB", "Targhee 32 Ski Pack",
                     "Border Traveller 30", "Black Hole Pack 32L", "Mantis 26 Backpack", "Pro Removable Airbag 3.0 45L"):
            self.assertTrue(gear.is_backpack(name), name)
        for name in ("Nano Waistpack", "Nano Shoulder Bag", "Alpaca Gear Box 45", "Quadro Hardcase 22\" Carry-On", "Cache Carry-On",
                     "Pro Raincover 35-45L", "3D Hydro Reservoir 3L", "Baltoro Pro Hipbelt", "Alpaca 60L Duffel Bag | Fir Green",
                     "Black Hole Wheeled Duffel 70L", "Borealis Sling", "Packing Cube", "Gregory Logo Tee"):
            self.assertFalse(gear.is_backpack(name), name)

    def test_helmets_and_goggles(self):
        self.all(gear.head_gear, [
            ("Ledge MIPS Helmet", "Snow Helmets", "", "", "helmets"), ("Vantage MIPS Snow Helmet", "", "", "", "helmets"),
            ("Range MIPS Helmet", "Helmets", "", "Certified to EN 1077 and ASTM F2040", "helmets"),
            ("4D MAG Goggles", "", "", "", "goggles")])
        for bike in (("Session MIPS Helmet", "Bike Helmets", "", ""), ("Persist Helmet", "Helmets", "", "CPSC and EN 1078")):
            self.assertNotEqual(gear.head_gear(*bike), "helmets", bike)
        self.assertNotEqual(gear.head_gear("4D MAG Replacement Lens", "Goggle Lenses", "", ""), "goggles")

    def test_cashmere(self):
        self.all(gear.cashmere_sweater, [
            ("Cashmere Crew", "", "", "100% cashmere", "cashmere"), ("Cashmere V-Neck Sweater", "", "", "", "cashmere"),
            ("Ribbed Cardigan", "Sweaters", "", "70% cashmere, 30% silk", "cashmere"),
            ("Cotton Cashmere Sweater", "", "", "", None), ("Crew Sweater", "", "", "90% cotton, 10% cashmere", None),
            ("Cashmere Beanie", "", "", "100% cashmere", None), ("Cashmere Scarf", "", "", "", None)])

    def test_condition(self):
        self.assertEqual(gear.condition_of("Nano Puff Hoody (Used)"), "Used")
        self.assertEqual(gear.condition_of("Rustler 9 Skis - Demo"), "Demo")
        self.assertEqual(gear.condition_of("Nano Puff Hoody"), "")


# ---------------------------------------------------------------- brands and names

class Names(Case):
    def test_tidy(self):
        for title, brand, want in [
            ("Women's Nano Puff Hoody - Past Season", "Patagonia", "Nano Puff Hoody"), ("Men’s Atom Hoody", "Arc'teryx", "Atom Hoody"),
            ("Youth Saucony Ride 15", "Saucony", "Youth Ride 15"), ("XXB Merrell Moab 3", "Merrell", "Moab 3"),
            ("[j500524] Merrell Vapor Glove", "Merrell", "Vapor Glove"), ("Big Kid's HOKA Clifton 10", "HOKA", "Clifton 10"),
            ("Little Kids' HOKA Clifton 10", "HOKA", "Clifton 10"), ("Little Black Dress Women's", "Rab", "Little Black Dress"),
            ("Big Agnes Copper Spur HV UL2", "Big Agnes", "Copper Spur HV UL2"), ("Kids ' Anon Oslo Helmet", "Anon", "Oslo Helmet"),
            ("Stio Women 's Goodwin Short 5\"", "Stio", "Goodwin Short 5\""), ("Kids' & Toddlers' Midweight Set", "Burton", "Toddlers' Midweight Set"),
            ("3mm Patagonia R3 Gloves", "Patagonia", "3mm R3 Gloves"), ("Men's '73 Skyline Tee", "Patagonia", "'73 Skyline Tee"),
            ("Women's 'Ohana Sandal", "OluKai", "'Ohana Sandal"),
            ("Giro Taggert MIPS Helmet - Women's + Giro Contour RS Goggles - Women's", "Giro", "Taggert MIPS Helmet + Giro Contour RS Goggles")]:
            with self.subTest(title):
                self.assertEqual(gear.tidy_name(dw.short_name(title), "", (brand,))[0], want)
        self.all(gear.tidy_name, [
            ("Women's Saucony Switchback 2, River/Copper, 5 B Medium", "", (), ("Women's Saucony Switchback 2", "River/Copper")),
            ("Pant, Regular Fit", "", (), ("Pant, Regular Fit", "")), ("Hyperport H2 Sandal  |  Black Stardust", "", (), ("Hyperport H2 Sandal", "Black Stardust")),
            ("Rabbit Hoody", "", ("Rab",), ("Rabbit Hoody", ""))])

    def test_clean_title(self):
        def clean(title, options=(), **values):
            return gear.clean_title({"title": title, "options": [{"name": o} for o in options], "variants": [values]})
        for title, want in [
            ("Spike-S29074-85", "Spike"), ("XC Seven v2-MXCS7NY2", "XC Seven v2"), ("Structure 25 - HV5161-600", "Structure 25"),
            ("Ariel GTS 24 - 120414 1B 080", "Ariel GTS 24"), ("860v11 - YP860E11", "860v11"), ("W`S Nano Puff", "W's Nano Puff"),
            ("Rock`N`Wool", "Rock'N'Wool"), ("[Clifton 10]", "Clifton 10"), ("ATC-Guide Belay Device",) * 2, ("Air-Cooled MXC-2027",) * 2,
            ("X-ULTRA-GTX",) * 2, ("Hawx Ultra XTD 130 - 24/25",) * 2, ("Smith Squad XL",) * 2, ("Base Camp Duffel - Medium",) * 2]:
            with self.subTest(title):
                self.assertEqual(clean(title)[0], want)
        self.assertEqual(clean("Women's Saucony Sinister, Citron/Black, 9 B Medium"), ("Women's Saucony Sinister - Citron/Black", "B Medium"))
        self.assertEqual(clean("Wave Rider 28 (Wide - 2E) - 411458.9073"), ("Wave Rider 28", "Wide - 2E"))
        self.assertEqual(clean("Battle Creek Jacket Skye Small", ("Color", "Size"), option1="Skye", option2="Small")[0], "Battle Creek Jacket")
        self.assertEqual(clean("Clifton 10", ("Size",), option1="10")[0], "Clifton 10")
        self.assertEqual(clean("Cashmere Crewneck Sweater in Ash Rose", ("Color",), option1="Ash Rose")[0], "Cashmere Crewneck Sweater")

    def test_colour_in_name(self):
        for name, want in [
            ("P-6 Logo Trucker Hat-Light Pink", "P-6 Logo Trucker Hat"), ("Cashmere Crew in Pine Green", "Cashmere Crew"),
            ("9060R Shoes (Black/White)", "9060R Shoes"), ("MagMax Shoe - PUMA Black-PUMA White-Cool Dark Gray", "MagMax Shoe"),
            ("'Ohana Sandal/ Petal Pink", "'Ohana Sandal"),
            # not a colour at the end
            ("ATC-Guide Belay Device Black",) * 2, ("1/2 Zip Fleece",) * 2, ("Z/Cloud 2 Sandal",) * 2, ("Trail Jacket w/ Hood",) * 2,
            ("Topo Trucker Hat - Original Logo",) * 2, ("Women's Jacket - Medium/Tall",) * 2, ("Classic Hoodie - Semi-Fitted",) * 2,
            ("Nano Puff Jacket - Past Season",) * 2]:
            with self.subTest(name):
                self.assertEqual(compare.split_colour(name, set())[0], want)

    def test_brands(self):
        self.all(BRANDS.of, [
            ("Arc’teryx", "Atom Hoody", ("Arc'teryx", "arcteryx"))])
        self.assertTrue(BRANDS.is_excluded("Jones Snowboards"))
        self.assertEqual(gear.unify_names({"BRUNELLO CUCINELLI": 1, "FRAME": 9, "FRAME Denim": 2, "B-52 by Bullboxer": 3, "Bullboxer": 1, "EMS": 1, "Velvet by Graham & Spencer": 1}),
                         {"BRUNELLO CUCINELLI": "Brunello Cucinelli", "FRAME": "Frame", "FRAME Denim": "Frame", "B-52 by Bullboxer": "Bullboxer", "Bullboxer": "Bullboxer",
                          "EMS": "EMS", "Velvet by Graham & Spencer": "Velvet by Graham & Spencer"})
        self.all(gear.maker_of, [("ATM Anthony Thomas Melillo", "ATM"), ("RELAY", ""), ("F26 Nomad", "Nomad")])
        rows = [{"shop": "Pacers Running", "brand": "RELAY", "known": False, "kind": "footwear", "title": t} for t in (
            "Women's Saucony Switchback 2", "Men's On Cloudmonster 2", "Women's New Balance 880v14", "Men's Craft Pure Trail")]
        dw.settle_brands(rows, BRANDS)
        self.assertEqual([r["bkey"] for r in rows[:3]], ["saucony", "on", "newbalance"])

    def test_nameless_helmet(self):
        rows = [{"shop": s, "brand": b, "known": False, "kind": "helmets", "title": t} for s, b, t in (
            ("Evo", "Smith", "Smith Vantage MIPS Helmet"), ("Jans", "Giro", "Giro Ledge Helmet"), ("Skirack", "Anon", "Anon Ledge Helmet"),
            ("Salty Peaks", "", "Womens Vantage Snowboard Helmet"), ("Salty Peaks", "", "Ledge Snowboard Helmet"), ("Salty Peaks", "", "Snowboard Helmet"))]
        dw.settle_brands(rows, BRANDS)
        self.assertEqual([r["brand"] for r in rows[3:]], ["Smith", "", ""])  # two makers have a Ledge


# ---------------------------------------------------------------- sizes

class Sizes(Case):
    def test_clothes(self):
        self.all(gear.size_label, [
            ("LG (Regular)", "L"), ("L-R", "L"), ("2X-Large", "XXL"), ("S-M", "S/M"), ("O/S", "One size"), ("XL.R", "XL"), ("2XL.R", "XXL"),
            ("S (51-55cm)",) * 2, ("60 CM", "60cm"), ("7IN", '7"'), ('7"',) * 2, ("34 / XS", "XS (34)"),
            ("3M-6M", "3-6M"), ("30L",) * 2, ("1P",) * 2, ("2T",) * 2, ("S", ('Tall (35")',), "S Tall"), ("Regular", ("10.5",), "10.5"),
            ("9.5",) * 2, ("9.0 (Medium (D))", "9"), ("10 W", "10 Wide"), ("10EE", "10 2E"),
            ("US Medium", "M"), ("14/LG", "L (14)"), ("Reg - LG", "L"), ("Regular - XXL", "XXL"), ("XXXXL", "4XL"), ("LxREG", "L"), ("3-4 years",) * 2])

    def test_pants(self):
        for size, *extras, want in [("M-L", "M Long"), ("L.S", "L Short"), ("M.L", "M Long"), ('28"', "28"), ("32/19", '32 (19")'), ("36/7.5", '36 (7.5")'), ("32/30", "32x30"),
                                    ("30", "32", "30x32"), ("28", '7.5"', '28 (7.5")'), ("30/S", "30 Short"),
                                    ("38W x 32L", "38x32"), ("08/XSmall", "XS (08)")]:
            with self.subTest(size):
                self.assertEqual(gear.size_label(size, extras, legs=True), want)

    def test_shoes(self):
        for size, who, want in [
            ("42", "", "EU 42"), ("37 1/3", "", "EU 37 1/3"), ("42.5", "", "EU 42.5"), ("EU 28", "", "EU 28"), ("43 EU", "", "EU 43"),
            ("27.5", "", "27.5"), ("26/26.5", "", "26.5"), ("9.5", "", "9.5"), ("8UK/9.5US", "", "9.5"), ("USW 9.5", "women", "9.5"),
            ("W 9 / M 7 US", "", "M 7 / W 9"), ("9/10.5", "", "M 9 / W 10.5"), ("7/8", "kids", "7/8"), ("EU 43.5 / US M 10.5", "men", "10.5"),
            ("7/5UK/9US", "", "9"), ("8/UK", "", "UK 8"), ("7 Men's US / 25 Mondo", "", "25"),
            ("UK 6.5 / US Women's 9 M", "women", "9"), ("39.5 EU/ 7 M/ 8 W", "", "M 7 / W 8"), ("100", "", "10"), ("2026-07-06T00:11:00", "", "One size"),
            ("UK6/USM6.5/USW7.5", "", "M 6.5 / W 7.5"), ("6/6.5UK", "", "UK 6.5"), ("M12", "", "M 12"), ("usa 5", "", "5")]:
            with self.subTest(size):
                self.assertEqual(gear.size_label(size, shoes=True, who=who), want)

    def test_widths(self):
        for width, want in [("B Medium", "9"), ("Regular (D)", "9"), ("Wide (EE)", "9 2E"), ("Wide - 2E", "9 2E"), ("2E Extra Wide", "9 2E"),
                            ("Narrow (2A)", "9 2A"), ("D Wide", "9 Wide"), ("Wide (D)", "9 Wide"), ("X-Wide (4E)", "9 4E")]:
            with self.subTest(width):
                self.assertEqual(gear.size_label("9", (width,), shoes=True), want)

    def test_skis(self):
        for size, want in [("165", "165cm"), ("165cm", "165cm"), ("157W", "157W"), ("157 Wide", "157W"), ("172.5", "172.5cm"), ("M", "M"), ("110mm", "110mm")]:
            with self.subTest(size):
                self.assertEqual(gear.size_label(size, cm=True), want)

    def test_colour_and_size_in_one_option(self):
        for text, want in [("Dress Blue, 9.5", ("Dress Blue", "9.5")), ("29/29.5 - Beluga Metallic", ("Beluga Metallic", "29/29.5")),
                           ("Dragonfly - 26/26.5", ("Dragonfly", "26/26.5")), ("Medium - White/Multi", ("White/Multi", "Medium")),
                           ("Grey / 7", ("Grey", "7")), ("XL", ("", "XL"))]:
            with self.subTest(text):
                p = {"title": "Boot", "options": [{"name": "Color / Size"}], "variants": [{"option1": text}]}
                gear.split_columns(p)
                self.assertEqual((p["variants"][0]["option1"], p["variants"][0]["option2"]), want)


# ---------------------------------------------------------------- reading a shop

def product(title="Nano Puff Jacket", vendor="Patagonia", variants=(), **more):
    """A product the way a Shopify shop lists it. variants: (size, price, was) or (size, price, was, in stock, stock number)."""
    vs = [{"id": n, "option1": v[0], "price": str(v[1]), "compare_at_price": str(v[2]) if v[2] else None,
           "available": v[3] if len(v) > 3 else True, "sku": v[4] if len(v) > 4 else ""} for n, v in enumerate(variants)]
    return {"id": 1, "title": title, "vendor": vendor, "product_type": "", "tags": [], "handle": "x", "options": [{"name": "Size"}],
            "variants": vs, "images": [], "body_html": "", **more}


class Reading(Case):
    shop = {"store": "Some Shop", "base_url": "https://example.com"}

    def take(self, p, **shop):
        return shops.take_product(shops.Scan(CFG, {}), {**self.shop, **shop}, p)

    def test_price_and_original_come_from_one_size(self):
        i, = self.take(product(variants=[("M", 37.49, 49.99), ("L", 44.96, 59.95)]))
        self.assertEqual((i["price"], i["msrp"], i["size_prices"]), (37.49, 49.99, {"L": 44.96}))

    def test_only_sizes_in_stock_and_on_sale(self):
        i, = self.take(product(variants=[("S", 100, 200, False), ("M", 100, 200), ("L", 200, 200)]))
        self.assertEqual(i["sizes"], ["M"])
        self.assertEqual(self.take(product(variants=[("M", 190, 200)])), [])  # 5% off isn't a deal

    def test_brands_the_page_doesnt_follow(self):
        self.assertEqual(self.take(product("Cargo Pant", "Some Fashion Label", [("M", 10, 100)])), [])
        self.assertEqual(self.take(product("Mountain Twin", "Jones Snowboards", [("156", 100, 600)])), [])

    def test_kept_from_every_brand(self):
        helmet = product("Ledge MIPS Ski Helmet", "Some Label", [("M", 60, 120)])
        self.assertEqual([i["row"]["hint"] for i in self.take(helmet)], ["helmets"])

    def test_childrens_sizes(self):
        hoodie = product("Seamless Cashmere Zipper Hoodie", "Gobi", [("3-4 years", 60, 120), ("5-6 years", 60, 120)], body_html="100% cashmere")
        self.assertEqual([i["row"]["gender"] for i in self.take(hoodie)], ["kids"])

    def test_shoe_the_name_doesnt_explain(self):
        shoe = product("Cielo X1 2.0", "HOKA", [("M12", 150, 275), ("M12.5", 150, 275)])
        self.assertEqual([i["sizes"] for i in self.take(shoe)], [["M 12", "M 12.5"]])

    def test_free_shipping(self):
        for text, want in [
            ("Free shipping on all orders over $99", 99), ("FREE SHIPPING on orders $75+", 75), ("Free Shipping on All Orders", 0),
            ("Free Shipping On All Orders Through 12/22", 0), ("Free shipping on all orders over £350", None),
            ("Free shipping on every purchase of 150", None), ("Members get free shipping", None), ("Free shipping over $50 with code SHIP", None),
            ("Welcome to our shop", None)]:
            with self.subTest(text):
                self.assertEqual(shops.free_shipping_over(f"<div>{text}</div>"), want)

    def test_shop_tags_shipping(self):
        self.all(shops.ship_tag, [(["Free Shipping"], "free"), (["No Free Shipping"], "no"), (["sale"], None)])

    def test_promo_codes(self):
        self.assertEqual(shops.promo_codes("<div>Extra 20% off sale with code SAVE20</div>"), [("SAVE20", "Extra 20% off sale with code SAVE20")])
        self.assertEqual(shops.promo_codes("<div>10% off your first order with code WELCOME10</div>"), [])

    def test_money(self):
        self.all(shops.money, [("1,299.95", 1299.95), (None, 0.0), ("abc", 0.0), (25, 25.0)])


# ---------------------------------------------------------------- comparing shops

def row(shop, title, price, was=0, gender="men", brand="Patagonia", skus=(), stock=True, fit="body", kind=None):
    r = compare.row(shop, title, brand, gear.brand_key(brand), gender, title, [(price, was, stock)], skus, fit=fit)
    r["kind"] = kind or gear.kind_of(title, "")
    return r


def together(*rows):
    """The groups the rows fall into, as lists of shop names."""
    return sorted(sorted(r["shop"] for r in g) for g in compare.group_rows(list(rows)).values())


OWN = lambda shop, bkey: gear.brand_key(shop) == bkey


class Comparing(Case):
    def test_same_product(self):
        self.assertEqual(together(row("A", "Men's Nano Puff® Hoody - Past Season", 299), row("B", "Nano Puff Hoody Men's", 299),
                                  row("C", "M's Nano Puff Hoody", 299)), [["A", "B", "C"]])

    def test_spelled_differently(self):
        self.assertEqual(together(*(row(s, t, 485, gender="women", brand="Burton") for s, t in (
            ("A", "Women's Burton [ak]® Upshift GORE-TEX 2L Jacket"), ("B", "Women 's AK Upshift Gore Jacket"), ("C", "[ak] Upshift GTX Jacket - Women's")))), [["A", "B", "C"]])
        self.assertEqual(compare.name_words("Men's Textured Cap Rock ¼ Zip"), compare.name_words("Textured Cap Rock 1/4 Zip"))
        self.assertEqual(compare.split_colour("Boxy Cropped Polo in Midweight Cashmere | Navy", {"navy"}), ("Boxy Cropped Polo in Midweight Cashmere", "Navy"))
        self.assertEqual(compare.split_colour("Coldpack 3 WP in Black - Z Stock", {"black"})[0], "Coldpack 3 WP")
        self.assertEqual(compare.split_colour("Smith Helmet: Holt JR - Black", {"black"}), ("Smith Helmet: Holt JR", "Black"))
        self.assertEqual(compare.split_colour("Trucker Hat - Black - Red", {"black", "red"}), ("Trucker Hat", "Black - Red"))
        self.assertEqual(compare.name_words("Gregory - Amber 68", "Gregory", {"amber"}), {"amber", "68"})
        self.assertEqual(compare.name_words("La Sportiva - Tarantula Jr - Yellow/Black", "La Sportiva"), {"tarantula"})
        self.assertEqual(together(*(row(s, t, 220, gender="women", brand="Gregory", fit="version", kind="packs") for s, t in (
            ("A", "Gregory Women's Amber 44 Backpack"), ("B", "Amber 44"), ("C", "Gregory Amber 44 Pack")))), [["A", "B", "C"]])
        self.all(lambda *t: compare.age_label(t), [("Big Kids' Hyperport H2 Sandal", "Big kids'"), ("Jordan 1 (PS)", "Little kids'"),
                                                  ("Baby Tent Mule", "Baby"), ("Boys' Baggies", "Boys'"), ("Kids' Down Sweater", "")])

    def test_different_products(self):
        for a, b in [("Nano Puff Hoody", "Nano Puff Jacket"), ("Nano Puff Hoody", "Nano Puff Vest"), ("Baggies Shorts 5\"", "Baggies Shorts 7\""),
                     ("Lone Peak 8", "Lone Peak 9"), ("Black Hole Duffel 55L", "Black Hole Duffel 70L"), ("Fjord Flannel Shirt", "Insulated Fjord Flannel Shirt")]:
            with self.subTest(a):
                self.assertEqual(together(row("A", a, 100), row("B", b, 130)), [["A"], ["B"]])

    def test_mens_and_womens_stay_apart(self):
        men, women = row("A", "Men's Nano Puff Jacket", 239, skus=["84213-BLK-M"]), row("B", "Women's Nano Puff Jacket", 239, gender="women", skus=["84218-BLK-M"])
        # Two shops that don't say who it's for: the maker's number tells.
        one, two = (row(s, "Nano Puff Jacket", 239, gender="unisex", skus=[n]) for s, n in (("C", "84213-FGE-L"), ("D", "84218-FGE-L")))
        self.assertEqual(together(men, women, one, two), [["A", "C"], ["B", "D"]])

    def test_each_colour_on_its_own_page(self):
        # Such a plain name says little, so the regular price has to match too.
        plain = [row(s, "Men's Essential Cashmere Crewneck Sweater", p) for s, p in (("A", 159), ("A", 159), ("A", 299), ("B", 159), ("C", 215))]
        self.assertEqual(together(*plain), [["A"], ["A", "A", "B"], ["C"]])

    def test_used_stays_apart(self):
        used = row("B", "Men's Nano Puff Hoody", 120)
        used["condition"] = "Used"
        self.assertEqual(together(row("A", "Men's Nano Puff Hoody", 299), used), [["A"], ["B"]])

    def test_same_answer_every_time(self):
        rows = lambda: [row(s, t, p) for s, t, p in (("A", "Men's Nano Puff Hoody", 299), ("B", "Nano Puff Hoody", 299), ("C", "Houdini Jacket", 119))]
        self.assertEqual(*(sorted(compare.group_rows(rows())) for _ in range(2)))

    def test_barcode(self):
        self.all(compare.barcode, [("194187034321", None), ("036000291452", "0036000291452"), ("212345678901", None), ("84213-BLK", None), (None, None)])

    def test_model_year(self):
        self.all(compare.model_year, [("Hawx Ultra XTD 120 BOA 2026", "2026"), ("Tof 24/25", "2025"), ("Nano Puff Hoody", "")])

    def test_usual_price(self):
        g = [row("A", "x", 100), row("B", "x", 100.95), row("C", "x", 70, 100), row("D", "x", 150), row("Patagonia", "x", 100)]
        self.assertEqual(compare.usual_price(g, OWN), (100, 4, True, 5))

    def test_sale_a_shop_doesnt_mark(self):
        g = [row("A", "x", 60)] + [row(s, "x", 100) for s in "BCD"]
        self.assertEqual(compare.unmarked_sale(g[0], g, OWN), 100)
        self.assertIsNone(compare.unmarked_sale(g[1], g, OWN))
        self.assertIsNone(compare.unmarked_sale(g[0], g[:2], OWN))  # one other shop isn't enough

    def test_made_up_originals(self):
        self.assertTrue(compare.overstated(459.95, (89, 5, False, 5)))
        self.assertFalse(compare.overstated(110, (100, 5, False, 5)))  # last year's price
        self.assertTrue(compare.understated(64.5, (135, 4, True, 4)))
        self.assertFalse(compare.understated(120, (135, 4, True, 4)))


# ---------------------------------------------------------------- price history and the page

def item(price, id="a:1:", gid="g1", **more):
    return {"id": id, "gid": gid, "source": "A", "price": price, "condition": "", **more}


class History(Case):
    now = datetime(2026, 12, 1, 8, tzinfo=timezone.utc)

    def state(self, **more):
        return {"format": dw.FORMAT, "items": {}, "products": {}, "shops": ["A"], "counts": {}, **more}

    def scan(self, state, price, day, **more):
        i = item(price, **more)
        dw.track([i], state, self.now + timedelta(days=day))
        return i

    def test_new_and_price_drop(self):
        state = self.state()
        self.assertTrue(self.scan(state, 100, 0)["is_new"])
        self.assertIsNone(self.scan(state, 100, 1)["dropped_from"])
        self.assertEqual(self.scan(state, 80, 2)["dropped_from"], 100)
        self.assertEqual(self.scan(state, 70, 3)["dropped_from"], 100)  # a second drop counts from the first price
        later = self.scan(state, 70, 9)
        self.assertEqual((later["is_new"], later["dropped_from"]), (False, None))
        self.assertEqual(state["items"]["a:1:"]["lowest_price"], 70)

    def test_a_new_shop_isnt_news(self):
        self.assertFalse(self.scan(self.state(shops=[]), 100, 0)["is_new"])
        self.assertFalse(self.scan(self.state(format=1), 100, 0)["is_new"])

    def test_lowest_price_of_a_product(self):
        state = self.state()
        for day, price in enumerate((100, 80, 90)):
            dw.track_products({"g1": [item(price)]}, state, self.now + timedelta(days=day))
        self.assertEqual((state["products"]["g1"]["low"], state["products"]["g1"]["high"]), (80, 100))
        self.assertTrue(state["products"]["g1"]["low_at"].startswith("2026-12-02"))

    def test_forgets_old_history(self):
        old = {"x": {"last_seen": (self.now - timedelta(days=120)).isoformat()}, "y": {"last_seen": self.now.isoformat()}}
        dw.prune(old, self.now)
        self.assertEqual(list(old), ["y"])


class WholeRun(Case):
    """A scan of three made-up shops, from their product feeds to the finished page."""

    def test_page(self):
        feeds = {"One": [product("Men's Nano Puff Hoody", variants=[("M", 149, 299), ("L", 179, 299)]),
                         product("Men's Triolet Jacket", variants=[("M", 30, 60)])],
                 "Two": [product("Nano Puff Hoody - Men's", variants=[("M", 199, 299)]), product("Men's Triolet Jacket", variants=[("M", 75, 150)])],
                 # Everything "was $400": made up, so none of it is on the page.
                 "Four": [product(f"Smith Helmet: {n}", "Smith", variants=[("M", p, 400)]) for n, p in (("Holt Jr", 65), ("Icon MIPS Jr", 150), ("Code MIPS", 210))],
                 "Three": [product("Men's Nano Puff® Hoody", variants=[("S", 299, 0)]), product("Better Sweater </script> Men's", variants=[("S", 60, 149)]),
                           product("Men's Triolet Jacket", variants=[("M", 69, 0)])]}
        for n, p in enumerate(p for ps in feeds.values() for p in ps):
            p["id"] = n
        stores = [{"store": s, "base_url": f"https://{s.lower()}.example"} for s in feeds]

        def read(scan):
            return [i for s in stores for p in feeds[s["store"]] for i in shops.take_product(scan, s, p)], {}
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / "config.json").write_text(json.dumps({**CFG, "catalog_stores": stores}), encoding="utf-8")
            keep = {k: getattr(dw, k) for k in ("DATA", "CONFIG_PATH", "STATE_PATH", "DEALS_PATH", "LOG_PATH", "PAGE_PATH")}
            real = shops.read_shops, shops.shop_banners, shops.all_shops, shops.LOG_FILE
            try:
                dw.DATA, dw.CONFIG_PATH, dw.PAGE_PATH = tmp / "data", tmp / "config.json", tmp / "deals.html"
                dw.STATE_PATH, dw.DEALS_PATH, dw.LOG_PATH = (tmp / "data" / f for f in ("state.json", "deals.json", "scan.log"))
                shops.read_shops, shops.shop_banners, shops.all_shops = read, lambda cfg: {"One": (99, [])}, lambda cfg: stores
                self.assertEqual(dw.main(), 0)
                page = (tmp / "deals.html").read_text(encoding="utf-8")
            finally:
                for k, v in keep.items():
                    setattr(dw, k, v)
                shops.read_shops, shops.shop_banners, shops.all_shops, shops.LOG_FILE = real
        data = json.loads(page.split('id="data">', 1)[1].split("</script>", 1)[0])
        hoody, = (p for p in data["products"] if "Nano Puff" in p["n"])
        self.assertEqual(len(data["products"]), 3)
        self.assertEqual(hoody["x"], "men")
        self.assertEqual(sorted(o[1] for listing in hoody["o"] for o in listing[2]), [149, 199])
        self.assertEqual(data["shops"][hoody["o"][0][0]]["n"], "One")  # the cheapest shop first
        # "$69 at Three" is only worth saying when it beats the lowest sale price, not just any sale price.
        jacket, = (p for p in data["products"] if "Triolet" in p["n"])
        self.assertEqual([o[2][0][1] for o in jacket["o"]], [30, 75])
        self.assertNotIn("c", jacket)
        self.assertNotIn("/*__", page)


if __name__ == "__main__":
    unittest.main(verbosity=1)
