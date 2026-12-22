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

CFG = dw.load_config()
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
        # Shops with a category that doesn't fit, and colours called chalk.
        self.all(gear.kind_of, [
            ("Womens R1 Ultralight 12 Zip", "Shoes", "tops"), ("Women's Luxe Strappy Bra - Wildcat Cocoa", "Running Shoes", "tops"),
            ("W HIGHSHOT STEP ON | 27O-GRAY C", "SKI HARDGOODS", "footwear"), ("S/PRO SUPRA BOA 85 W | BLACK", "SKI HARDGOODS", "footwear"),
            ("CARTEL X EST BINDINGS | BLACK", "SKI HARDGOODS", "snow"), ("BLACK PEARL 88 | 159", "SKI HARDGOODS", "snow"),
            ("REFUGE PNT | 21987-CHIN", "INSULATED OUTERWEAR", "pants"), ("Men's Swiftcurrent Waders", "Fishing", "pants"), ("Swiftcurrent Wading Boots", "Fishing", "footwear"),
            ("Women's 603 Pink Salt/Pink Chalk", "", "other"), ("Women's OOmy Zen Chalk/Black", "", "other"), ("Eco Gold Liquid Chalk", "", "camp"), ("Mojo Zip Chalk Bag", "", "camp")])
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
            ("Black Hole Cube 3L", "Packing Accessories", "packs"), ("Hoji Free 130", "Snowsports", "footwear"), ("Pole Vault Elite", "", "other"), ("Olympus Mons Cube S", "", "other"), ("TLT Speed Brake", "", "snow"), ("Mach1 MV 115 W", "", "footwear"), ("S/Pro Supra BOA 105", "", "footwear"),
            ("18 mm Nylon Runner", "", "camp"), ("Camalot C4 Set", "", "camp"), ("Climbing Stopper 3", "", "camp"),
            # clothing is what its name ends in
            ("Llama Patch Pullover Hoodie - Men's", "", "tops"), ("Nano Puff Brick Quilt Jacket", "", "tops"), ("Pillowline GORE-TEX 2L Jacket 2026", "", "tops"),
            ("Cap Mid Weight Crew Top - Men's", "", "tops"), ("Houdini Rock Jacket", "Climbing Pants", "tops"), ("Stoney HS Pants", "Ski Jackets", "pants"), ("Daily Polo Shirt-Twin Rope", "", "tops"),
            ("Daybeacon 3L Pertex Bibs", "", "pants"), ("Bivy Hooded Down Vest", "", "tops"), ("Helium Bivy", "", "camp"), ("Trucker Jacket + Hat", "", "accessories"),
            ("Vapor Glove 6 Leather", "", "footwear"), ("Baby Tent Mule", "", "footwear"), ("Arizona Soft Footbed Taupe Suede", "Sandals", "footwear"), ("Dynama Tee - Foxglove", "", "tops")])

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
            ("S/Pro Alpha 120 GW", "Ski boots"), ("Escape Outpath Prolink NNN Nordic Boot", "Cross-country boots"), ("Promachine 130 Ski Boots", "Ski boots"),
            ("X-ium WC Skate FW", "Cross-country boots"),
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
            ("Rock`N`Wool", "Rock'N'Wool"), ("Limelight BOA Boots 2027 (Multiple Color Options)", "Limelight BOA Boots 2027"), ("[Clifton 10]", "Clifton 10"), ("ATC-Guide Belay Device",) * 2, ("Air-Cooled MXC-2027",) * 2,
            ("X-ULTRA-GTX",) * 2, ("Hawx Ultra XTD 130 - 24/25",) * 2, ("Smith Squad XL",) * 2, ("Base Camp Duffel - Medium",) * 2]:
            with self.subTest(title):
                self.assertEqual(clean(title)[0], want)
        self.assertEqual(clean("Women's Saucony Sinister, Citron/Black, 9 B Medium"), ("Women's Saucony Sinister - Citron/Black", "B Medium"))
        self.assertEqual(clean("Wave Rider 28 (Wide - 2E) - 411458.9073"), ("Wave Rider 28", "Wide - 2E"))
        self.assertEqual(clean("Battle Creek Jacket Skye Small", ("Color", "Size"), option1="Skye", option2="Small")[0], "Battle Creek Jacket")
        self.assertEqual(clean("Clifton 10", ("Size",), option1="10")[0], "Clifton 10")
        self.assertEqual(clean("Cashmere Crewneck Sweater in Ash Rose", ("Color",), option1="Ash Rose")[0], "Cashmere Crewneck Sweater")

    def test_fit_in_name(self):
        for kind, title, *want in [
            ("footwear", "Women's Bondi 9 Wide", "Women's Bondi 9", "Wide"), ("footwear", "Men's Bondi (Wide) 9", "Men's Bondi 9", "Wide"),
            ("footwear", "Preschool Flash A/C 3.0 Wide Width", "Preschool Flash A/C 3.0", "Wide"), ("footwear", "Bondi 9 Extra Wide", "Bondi 9", "Extra Wide"),
            ("footwear", "GEL NIMBUS 26 WIDE 2E RUNNING SHOES", "GEL NIMBUS 26 RUNNING SHOES", "WIDE 2E"), ("footwear", "Clifton 10 2E Wide Men", "Clifton 10 Men", "2E Wide"),
            ("footwear", "Ghost 18 - Black/White Extra Wide (2E)", "Ghost 18 - Black/White", "Extra Wide 2E"), ("footwear", "Go Walk Flex (WIDE)", "Go Walk Flex", "WIDE"),
            ("footwear", "Bushido III Men's - Wide Sizes", "Bushido III Men's", "Wide"), ("footwear", "Mint Boa Wide 2027 - Women's Wide", "Mint Boa 2027 - Women's", "Wide"),
            ("footwear", "Highshot X Wide Step On Boots", "Highshot X Step On Boots", "Wide"), ("footwear", "990v6 Sneakers (2E width) — Grey", "990v6 Sneakers — Grey", "2E"),
            ("footwear", "Ghost 17 Narrow", "Ghost 17", "Narrow"),
            ("pants", "Men's Torrentshell 3L Rain Pants - Short", "Men's Torrentshell 3L Rain Pants", "Short"), ("pants", "Cirque Lite Pant-Tall", "Cirque Lite Pant", "Tall"),
            ("pants", "Terravia Alpine Pants Reg Women's", "Terravia Alpine Pants Women's", "Reg"), ("pants", "Ferrosi Pants - Tall Inseam", "Ferrosi Pants", "Tall"),
            ("pants", "Lenado Insulated Pant Short 2025", "Lenado Insulated Pant 2025", "Short"), ("pants", "Freedom Insulated Tall Bibs - Women's", "Freedom Insulated Bibs - Women's", "Tall"),
            ("pants", "Avalon Bib Short 2023 - Women's Short Bib", "Avalon Bib 2023 - Women's Bib", "Short"), ("pants", "Lenado Pant 2024 - Women's Short", "Lenado Pant 2024 - Women's", "Short"),
            ("pants", "Ballast Pant 2025 Tall - Men's", "Ballast Pant 2025 - Men's", "Tall"), ("pants", "Men's Arch Rock Pant Short Inseam", "Men's Arch Rock Pant", "Short"),
            ("pants", "Gloria Stretch Pants 2024 - Women's Short Snow Pants", "Gloria Stretch Pants 2024 - Women's Snow Pants", "Short"), ("camp", "Phantom 15 Sleeping Bag - Long", "Phantom 15 Sleeping Bag", "Long")]:
            with self.subTest(title):
                self.assertEqual(gear.take_fit(title, kind), tuple(want))
        for kind, title in [("footwear", '15" Wide Calf Legacy Boot'), ("footwear", "Mega Z/1 Wide Strap Sandal"), ("footwear", "Z/1 Wide-Strap"), ("footwear", "Clifton 10"),
                            ("pants", "Audrey Wide Leg"), ("pants", 'Method 8" Short Tight'), ("pants", "Women's Nike Team Stock Tight Short"), ("pants", "Men's Baggies Short"),
                            ("tops", "Wander Shirt - Long Sleeve"), ("tops", "Fjord Flannel Long Sleeve"), ("tops", "Patagonia - Short-sleeved Self Guided Shirt"),
                            ("pants", "Patagonia - Wide-Leg Cord Pants"), ("pants", "Baggies - Men's Short")]:
            with self.subTest(title):
                self.assertEqual(gear.take_fit(title, kind), (title, ""))
        for width, want in [("Wide", "9 Wide"), ("2E Wide", "9 2E"), ("Extra Wide 2E", "9 2E"), ("Extra Wide", "9 Extra wide")]:
            with self.subTest(width):
                self.assertEqual(gear.size_label("9", (width,), shoes=True), want)
        self.assertEqual(gear.size_label("9", ("Wide", "2E"), shoes=True), "9 2E")
        self.assertEqual(gear.size_label("9 Wide", ("Wide",), shoes=True), "9 Wide")
        self.assertEqual(gear.size_label("9", ("Wide", "Regular"), shoes=True), "9 Wide")

    def test_colour_in_name(self):
        for name, want in [
            ("P-6 Logo Trucker Hat-Light Pink", "P-6 Logo Trucker Hat"), ("Cashmere Crew in Pine Green", "Cashmere Crew"),
            ("9060R Shoes (Black/White)", "9060R Shoes"), ("MagMax Shoe - PUMA Black-PUMA White-Cool Dark Gray", "MagMax Shoe"),
            ("'Ohana Sandal/ Petal Pink", "'Ohana Sandal"), ("Bondi 9 Black", "Bondi 9"), ("Cloudrunner 3 WP Dark Grey", "Cloudrunner 3 WP"),
            # not a colour at the end
            ("ATC-Guide Belay Device Black",) * 2, ("1/2 Zip Fleece",) * 2, ("Z/Cloud 2 Sandal",) * 2, ("Trail Jacket w/ Hood",) * 2,
            ("Topo Trucker Hat - Original Logo",) * 2, ("Women's Jacket - Medium/Tall",) * 2, ("Classic Hoodie - Semi-Fitted",) * 2,
            ("Nano Puff Jacket - Past Season",) * 2]:
            with self.subTest(name):
                self.assertEqual(compare.split_colour(name, set())[0], want)

    def test_materials(self):
        self.all(gear.tech_of, [
            ("<p>3-layer GORE-TEX® ePE shell with RECCO® reflector</p>", "Sabre SV Jacket", ["GORE-TEX ePE", "3L", "RECCO"]),
            ("PrimaLoft® Black insulation, 60g in the body", "Solution 2.0 Jacket", ["PrimaLoft 60g"]),
            ("Breathability 20,000 g. Insulation Shell – No Insulation", "Reserve 2L Shell Pants", ["2L"]),
            ("PrimaLoft Gold. Weight: 422 g", "Cirrus Flex Hooded Jacket", ["PrimaLoft"]),  # the jacket's own weight
            ("800-fill goose down, 302 g", "Ghost Whisperer Hoody", ["Down 800-fill"]),
            ("400g Thinsulate insulation", "Bridger Boots", ["Thinsulate 400g"]),
            ("Body: polyester (215gsm) Insulation: recycled wool", "Pacaya Insulated Jacket", ["Insulated"]),  # the fabric's
            ("Body: ripstop, 45gsm - 100% Nylon Synthetic Insulation: Coreloft™ 60 (60 g/m²)", "Atom Hoody", ["Coreloft 60g"]),
            ("Fleece lining and synthetic down insulation", "Firecamp Boots", []),
        ])
        self.assertNotIn("insulated", gear.specs_of("Breathability 20,000 g. Insulation Shell – No Insulation", "Reserve 2L Shell Pants"))

    def test_colours(self):
        self.all(gear.tidy_colour, [
            ("403-Seafoam", "Seafoam"), ("LVT Light Violet", "Light Violet"), ("010_Black", "Black"), ("101 Carbon/Black", "Carbon/Black"),
            ("White/Hyper Pink (101)", "White/Hyper Pink"), ("Cloud blue/0720", "Cloud blue"), ("turquoise orange:#323434", "Turquoise Orange"),
            ("023078 Atmos|DK Arctic Silk", "Atmos/DK Arctic Silk"), ("TNF Black/TNF Black", "TNF Black"), ("TNF Black", "TNF Black"),
            ("NB Navy", "NB Navy"), ("3D Daily Driver", "3D Daily Driver"), ("No Color", ""), ("BLACK", "Black")])
        # Shops without a colour to choose may still name it in a tag or the web address.
        self.assertEqual(gear.colour_beside(["SAPG::AL0A85NE ~ Color::Black"], "escalante-4-al0a85", "Escalante 4 Running Shoe"), ["black"])
        self.assertEqual(gear.colour_beside(["main-color", "Colorado"], "cashmere-stevie-polo-chocolate", "Cashmere Stevie Polo"), ["chocolate"])
        self.assertEqual(gear.colour_beside(["color_black", "color_red"], "stevie-polo", "Stevie Polo"), [])
        self.assertEqual([compare.is_colour(x, {"pine"}) for x in ("pine", "light blue", "mens", "2", "past season")], [True, True, False, False, False])

    def test_materials_from_several_shops(self):
        # Each is said once, as exactly as any shop says it.
        self.all(gear.merge_tech, [
            ([["PrimaLoft 60g"], ["PrimaLoft"], ["PrimaLoft"]], ["PrimaLoft 60g"]),
            ([["GORE-TEX", "3L", "RECCO"], ["GORE-TEX ePE", "3L"], ["GORE-TEX", "2L"]], ["GORE-TEX ePE", "3L", "RECCO"]),
            ([["2L", "Insulated 60g"], ["2L", "Insulated"], ["PrimaLoft"]], ["2L", "PrimaLoft"]),
            ([["Down 700-fill"], ["Down 700-fill", "Heatseeker"], ["Down 800-fill"]], ["Heatseeker", "Down 700-fill"]),
            ([], []),
        ])
        self.assertEqual(gear.merge_tech([["Down 800-fill", "RECCO"], ["Down"], [], []], 2), ["Down 800-fill"])

    def test_what_its_made_for(self):
        jacket = lambda title, tags="", body="", kind="tops", ptype="": gear.uses_of(kind, title, ptype, tags, body)
        self.assertEqual(jacket("Men's Ski Jacket"), ["ski"])
        self.assertEqual(jacket("Meadow 3-Layer Shell Jacket", body="<li>Removable powder skirt</li>"), ["ski"])
        self.assertEqual(jacket("Sabre Jacket", tags="activity:alpine ski, Snow Outerwear"), ["ski"])
        self.assertEqual(jacket("Synchilla Fleece Jacket", tags="snow, hiking"), ["hiking"])  # ski shops tag everything
        self.assertEqual(jacket("Sabre Insulated Jacket", body="For resort riding on a pow day."), ["ski"])
        self.assertEqual(jacket("Beta 3L Jacket", body="For hiking and travel in rain or snow."), [])
        self.assertEqual([jacket(t, kind="pants") for t in ("Smythe Bib", "Freedom Insulated Pant", "Storm Rain Bib Pant", "Bib Shorts")], [["ski"], ["ski"], [], []])
        self.assertEqual(jacket("Torrentshell Rain Jacket", tags="snow"), [])
        self.assertEqual(jacket("Après-Ski Sweater", tags="upcycled, Eileen Fisher"), [])
        self.assertEqual(jacket("Strider Shorts", tags="Activity_Running, runs small", kind="pants"), ["running"])
        self.assertEqual(jacket("Dirt Craft Shorts", kind="pants", ptype="Bike Shorts"), ["bike"])
        self.assertEqual(jacket("Speedgoat 6", tags="running", kind="footwear"), [])  # shoes have types of their own
        self.assertEqual(dw.shop_words(["Ski Barn", "The Clymb", "Bill & Paul's"], [{"n": "Ski Jacket", "w": "ski"}] * 9),
                         {"Ski Barn": "barn", "The Clymb": "clymb", "Bill & Paul's": "bill pauls"})

    def test_families(self):
        for want, kind, name, more in (
                ("Ski jackets & suits", "tops", "Women's Kenzie Jacket", {"uses": ["ski"]}), ("Ski jackets & suits", "tops", "Vancouver Jacket", {"bkey": "karbon"}),
                ("Ski jackets & suits", "tops", "L GORE-TEX Jacket", {"bkey": "volcom"}), ("Casual jackets & coats", "tops", "Trucker Jacket", {"bkey": "volcom"}),
                ("Rain & shell jackets", "tops", "Beta AR Jacket", {"tech": ["GORE-TEX Pro", "3L"]}), ("Down & insulated jackets", "tops", "Nano Puff Hoody", {}),
                ("Down & insulated jackets", "tops", "Down Sweater", {}), ("Fleece & midlayers", "tops", "Better Sweater 1/4 Zip", {}),
                ("Sweaters", "tops", "Bluebird Turtleneck", {}), ("Base layers", "tops", "Capilene Thermal Weight Zip Neck", {}),
                ("T-shirts, tanks & sun shirts", "tops", "Capilene Cool Daily Shirt", {}), ("Softshell & wind jackets", "tops", "Squamish Hoody", {}),
                ("Ski pants & bibs", "pants", "Freedom Bib", {}), ("Ski pants & bibs", "pants", "Stratus 2L Pant", {"bkey": "burton"}),
                ("Hiking & casual pants", "pants", "Duck Bib Overall", {"bkey": "carhartt"}), ("Rain & shell pants", "pants", "Vapor Elite Bib", {"bkey": "simms"}),
                ("Shorts", "pants", 'Chaser 7" Short Tight', {}), ("Tights & leggings", "pants", "Daily Legging", {}), ("Hiking & casual pants", "pants", "Ferrosi Pants - Short", {}),
                ("Skis", "snow", "QST 92 Skis + M 10 GW Binding", {}), ("Bindings", "snow", "Strive 14 GW Ski Bindings", {}), ("Cross-country skis", "snow", "Twin Skin Pro Ski", {}),
                ("Socks", "accessories", "Hike Light Crew Sock", {}), ("", "tops", "Isova", {}),
                # A price only means something next to similar things: no shirts among the down jackets, wetsuits among the bikinis, leashes among the skis.
                ("Shirts & polos", "tops", "Casual Button Down Shirt", {}), ("Down & insulated jackets", "tops", "Access Down 1.0 Hoody", {"tech": ["Down"]}),
                ("Hoodies & sweatshirts", "tops", "Logo Hoody", {}), ("T-shirts, tanks & sun shirts", "tops", "Striped Shell Cropped Tee", {}),
                ("Ski jackets & suits", "tops", "Freedom Insulated Suit", {"bkey": "airblaster"}), ("Base layers", "tops", "Merino Ninja Suit", {"bkey": "airblaster"}),
                ("Dresses & jumpsuits", "tops", "Hot Shot Strappy Onesie", {}), ("Wetsuits", "tops", "R1 Yulex Regulator 3/2.5 Chest-Zip Wetsuit", {}), ("Swimwear", "tops", "Bikini Top", {}),
                ("Swimwear", "pants", 'Baggies 5"', {}), ("Underwear", "pants", "Give-N-Go 2.0 Bikini Brief", {}), ("Waders", "pants", "Freestone Pant", {"bkey": "simms"}),
                ("Ski pants & bibs", "pants", "[ak] Cyclic Short GORE-TEX Snowpants", {"bkey": "burton"}), ("Hiking & casual pants", "pants", "Full Cut Overalls", {}),
                ("", "snow", "Vega Liner", {}), ("", "snow", "Alpinist Brakes", {}), ("", "snow", "Splitboard Tail Kit", {}), ("Poles", "snow", "Quantum Q2 XC Ski Poles", {}),
                ("Bindings", "snow", "Squire 11 Bindings with 90mm Brakes", {}), ("Skis", "snow", "Peregrine 78 (Lowride 11 TCX System Binding) Skis", {}),
                ("Avalanche airbags", "packs", "Ascent 30 Avabag", {})):
            self.assertEqual(gear.family_of(kind, name, **more), want, name)

    def test_ski_boots_by_size(self):
        for want, bkey, sizes, said in (("Ski boots", "atomic", ["25/25.5", "27.5"], "Casual & lifestyle"), ("Cross-country boots", "alpina", ["EU 41", "42"], "Ski boots"),
                                        ("Hiking", "salomon", ["9", "10.5"], "Hiking"), ("Snowboard boots", "k2", ["27"], "Snowboard boots"), ("Running", "brooks", ["27"], "Running")):
            self.assertEqual(gear.ski_boot_type(bkey, sizes, said), want, bkey)

    def test_makers_tell(self):
        self.all(lambda name, bkey: BRANDS.kind_of(name, "", bkey), [
            ("Heady Betty Micro Crew Lightweight with Cushion", "darntough", "accessories"), ("Performance Hike Full Cushion Crew", "smartwool", "accessories"),
            ("Merino 150 Crew", "smartwool", "tops"), ("Walker", "yaktrax", "camp")])
        self.assertTrue(gear.is_kids_model("giro", "Crüe MIPS Helmet") and gear.is_kids_model("bogs", "Skipper II Strawberries"))
        self.assertFalse(gear.is_kids_model("giro", "Ledge FS MIPS") or gear.is_kids_model("k2", "Illusion 88 Skis") or gear.is_kids_model("smith", "Squad MAG"))

    def test_brands(self):
        self.all(BRANDS.of, [
            ("Arc’teryx", "Atom Hoody", ("Arc'teryx", "arcteryx")),
            ("Mountain", "Mountain Khakis - Men's Shorts", ("Mountain Khakis", "mountainkhakis")), ("Mountain", "Sunrise Hat", ("", "")),
            ("adidas", "Terrex Swift R3 GTX", ("Adidas Terrex", "adidasterrex")), ("adidas", "Ultraboost 5", ("", "")),
            ("Nordica1", "Burton Cinder Fleece - Men's", ("Burton", "burton"))])
        self.all(BRANDS.of_vendor, [
            ("NORRONA", "Norrøna"), ("Rab USA", "Rab"), ("F26 Flylow Gear", "Flylow"), ("Flylow Gear F23", "Flylow"), ("MAMMUT SPORTS GROUP INC.", "Mammut"),
            ("Fischer Skis U.S.", "Fischer"), ("HEAD TYROLIA WINTERSPORTS", "Head"), ("North Face", "The North Face"), ("Topo", "Topo Athletic"),
            ("Toad and Co", "Toad&Co"), ("SIMMS FISHING PRODUCTS LLC", "Simms"), ("Picture Organic Clothing", "Picture"), ("HOKA ONE ONE", "HOKA"),
            # Other companies whose names start or end like a brand's.
            ("Smith & Wesson", ""), ("Patagonia Provisions", ""), ("Duck Head", ""), ("Fox Head", ""), ("Brooks Brothers", ""), ("Rabbit Skins", ""),
            ("Columbia River Knife + Tool", ""), ("Crazy Creek", ""), ("US Sherpa", ""), ("Spyderco", ""), ("FP Movement", "Free People Movement")])
        self.assertEqual((BRANDS.rating("Rab USA")["tier"], BRANDS.rating("Nobody Knows")), ("A", {}))
        for name, b in CFG["brands"].items():
            with self.subTest(name):
                self.assertIn(b.get("tier"), (None, *CFG["tiers"]))
                self.assertIn(b.get("show"), (None, "all", "shoes"))
                self.assertTrue(b["about"].endswith("."))
        self.assertTrue(BRANDS.is_excluded("Jones Snowboards"))
        self.assertEqual(gear.unify_names({"BRUNELLO CUCINELLI": 1, "FRAME": 9, "FRAME Denim": 2, "B-52 by Bullboxer": 3, "Bullboxer": 1, "EMS": 1, "Velvet by Graham & Spencer": 1}),
                         {"BRUNELLO CUCINELLI": "Brunello Cucinelli", "FRAME": "Frame", "FRAME Denim": "Frame", "B-52 by Bullboxer": "Bullboxer", "Bullboxer": "Bullboxer",
                          "EMS": "EMS", "Velvet by Graham & Spencer": "Velvet by Graham & Spencer"})
        self.all(gear.maker_of, [("ATM Anthony Thomas Melillo", "ATM"), ("RELAY", ""), ("F26 Nomad", "Nomad")])
        rows = [{"shop": "Pacers Running", "brand": "RELAY", "known": False, "kind": "footwear", "title": t} for t in (
            "Women's Saucony Switchback 2", "Men's On Cloudmonster 2", "Women's New Balance 880v14", "Men's Craft Pure Trail")]
        dw.settle_brands(rows, BRANDS)
        self.assertEqual([r["bkey"] for r in rows[:3]], ["saucony", "on", "newbalance"])
        rows = [{"shop": s, "brand": "White & Warren", "known": False, "kind": "cashmere", "title": "Crew"} for s in ("White + Warren", "Proozy")]
        dw.settle_brands(rows, BRANDS)
        self.assertEqual({r["brand"] for r in rows}, {"White + Warren"})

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
        for title, sizes, want in [("Beast GTS 26 Peacoat/Indigo", ("9.5", "10"), "footwear"), ("KM2 Jogger", ("7", "8.5"), "footwear"), ("Moab Fleece Jacket", ("8", "10"), "tops"),
                                   ("Strider Shorts", ('5"', '7.5"'), "pants")]:
            with self.subTest(title):
                self.assertEqual([i["row"]["kind"] for i in self.take(product(title, "Merrell", [(s, 50, 100) for s in sizes]))][:1], [want])

    def test_fit_goes_to_the_sizes(self):
        wide = product("Bondi 9 Wide", "HOKA", [("10.5", 119, 175)])
        self.assertEqual([(i["name"], i["sizes"]) for i in self.take(wide)], [("Bondi 9", ["10.5 Wide"])])
        short = product("Men's Torrentshell 3L Rain Pants - Short", "Patagonia", [("M", 69, 139)])
        self.assertEqual([(i["name"], i["sizes"]) for i in self.take(short)], [("Men's Torrentshell 3L Rain Pants", ["M Short"])])

    def test_made_up_originals(self):
        made_up = product(variants=[("M", 100, 130)], tags=["NYCMode", "Shoes"])
        self.assertEqual(self.take(made_up, made_up_was="NYCMode"), [])
        self.assertEqual(len(self.take(product(variants=[("M", 100, 130)]), made_up_was="NYCMode")), 1)
        self.assertEqual(len(self.take(product(variants=[("M", 100, 130)], tags=[]))), 1)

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

    def test_different_products(self):
        for a, b in [("Nano Puff Hoody", "Nano Puff Jacket"), ("Nano Puff Hoody", "Nano Puff Vest"), ("Baggies Shorts 5\"", "Baggies Shorts 7\""),
                     ("Lone Peak 8", "Lone Peak 9"), ("Black Hole Duffel 55L", "Black Hole Duffel 70L"), ("Fjord Flannel Shirt", "Insulated Fjord Flannel Shirt")]:
            with self.subTest(a):
                self.assertEqual(together(row("A", a, 100), row("B", b, 130)), [["A"], ["B"]])

    def test_words_some_shops_leave_out(self):
        for brand, kind, titles in [
            ("Smith", "goggles", ("Smith Preview Goggles", "Preview", "PREVIEW | BLK-GOLD")), ("Smith", "helmets", ("Smith Descend MIPS Helmet", "Descend MIPS")),
            ("Smith", "accessories", ("Smith Barra Sunglasses", "Barra", "Smith Optics Barra ChromaPop Sunglasses")),
            ("Patagonia", "tops", ("Down Sweater Jacket", "Down Sweater")), ("Patagonia", "tops", ("Daily Polo Shirt", "Daily Polo")),
            ("Black Diamond", "tops", ("Recon Stretch Shell Jacket", "Black Diamond Equipment Recon Stretch Shell")),
            ("Burton", "pants", ("Reserve GORE-TEX 2L Bib Pants", "Reserve Gore Tex 2L Bibs")), ("The North Face", "tops", ("Summit Series Breithorn Hoodie", "Summit Breithorn Hoodie")),
            ("ASICS", "footwear", ("Gel-Nimbus 28", "Nimbus 28", "GEL-NIMBUS 28 | BLACK")), ("New Balance", "footwear", ("FuelCell Rebel v5", "Rebel v5 Running Shoes")),
            ("Altra", "footwear", ("Lone Peak 9 Trail Running Shoe", "Altra Lone Peak 9 Men's Trail-running Shoes", "Lone Peak 9")),
            ("La Sportiva", "footwear", ("Tarantula Climbing Shoe", "Tarantula")), ("Salomon", "snow", ("QST 100 Skis", "QST 100 Alpine Ski", "QST 100 Black")),
            ("Patagonia", "tops", ("R1 Air Zip Neck Fleece Pullover", "R1 Air Zip-Neck")), ("KEEN", "footwear", ("Targhee II Mid Waterproof Hiking Boots", "Targhee II Waterproof Mid")),
            ("Oboz", "footwear", ("Bridger Mid B-DRY Waterproof Boots", "Bridger Mid B-Dry")), ("Smith", "helmets", ("Vantage 2 MIPS Helmet", "Vantage 2 MIPS Snowsport Helmet")),
            ("KEEN", "footwear", ("Hyperport H2 Sandal", "Hyperport H2", "Hyperport H2 Shoe")), ("Patagonia", "pants", ('Barely Baggies Shorts - 2½"', 'Barely Baggies Shorts - 2 1/2"', "Barely Baggies 2.5 in. Shorts")),
            ("Salomon", "footwear", ("S/Pro Supra S BOA 100 Ski Boots", "S/PRO Supra S BOA 100")), ("Patagonia", "accessories", ("P-6 Logo Trucker Hat", "P-6 Logo Trucker Cap")),
            ("The North Face", "tops", ("Crest 1/4 Zip Jacket", "Crest 1/4 Zip Pullover", "Crest Quarter Zip")), ("Chaco", "footwear", ("Lowdown Slide Sandal", "Lowdown Slide")),
            ("Salomon", "footwear", ("Shift Pro 120 AT", "Shift Pro 120 Alpine Touring Ski Boots", "Shift Pro 120 Boot")), ("Burton", "tops", ("BRTN Short Sleeve T-Shirt", "BRTN SS Shirt")),
            ("Patagonia", "pants", ("Barely Baggies Shorts - 2 1/2", 'Barely Baggies 2.5" Shorts')), ("Salomon", "footwear", ("Junior's S/Max 65 Ski Boots", "Junior S Max 65"))]:
            with self.subTest(titles[0]):
                self.assertEqual(together(*(row(f"{n}", t, 150, brand=brand, kind=kind) for n, t in enumerate(titles))), [[f"{n}" for n in range(len(titles))]])

    def test_words_that_make_another_product(self):
        for brand, kind, *titles in [
            ("Altra", "footwear", "Lone Peak 9", "Lone Peak 9+"), ("Brooks", "footwear", "Glycerin Max", "Glycerin Max 3"), ("La Sportiva", "footwear", "TX2 Evo", "TX2 Evo Leather"),
            ("Patagonia", "tops", "Nomader Jacket", "Nomader Hooded Jacket"), ("Burton", "pants", "Reserve 2L Pants", "Reserve 2L Bib Pants"),
            ("The North Face", "tops", "Freedom Jacket", "Freedom Shirt"), ("Smith", "goggles", "4D Mag Goggles", "4D Mag XL Goggles"), ("OS1st", "accessories", "WP4 Crew Sock", "WP4™+ Crew Sock"),
            ("Chaco", "footwear", "Chillos Sneaker", "Chillos Slide Sandal"), ("Burton", "snow", "Lexa X Bindings", "Lexa X Step On Bindings"), ("The North Face", "pants", "Freedom Stretch Pants", "Freedom Insulated Pants"),
            ("HOKA", "footwear", "Chillos Clog", "Chillos Sneaker"), ("KEEN", "footwear", "Targhee IV Low Shoe", "Targhee IV Boot"),
            ("Nike", "tops", "Primary Long Sleeve", "Primary T-Shirt"), ("Black Diamond", "camp", "Hotforge Bent Gate", "Hotforge Straight Gate"),
            ("Merrell", "footwear", "Jungle Moc AT", "Jungle Moc"), ("Nike", "footwear", "ZoomX Dragonfly XC", "ZoomX Dragonfly"), ("Salomon", "footwear", "S/Pro Supra S BOA 100", "S/Pro Supra BOA 100"),
            ("Patagonia", "packs", "Black Hole Duffel - Wld/Wterln Sleet/Grn 55l", "Black Hole Duffel - Unity Fitz/Ink Black 40l"),
            ("Burton", "snow", "Smalls Snowboard + Smalls Snowboard Bindings", "Smalls Snowboard Bindings"),
            ("Salomon", "snow", "S/Lab Skate Ski with Shift Race Binding", "S/LAB Skate Ski")]:
            with self.subTest(titles[1]):  # even at the same price
                self.assertEqual(together(*(row(f"{n}", t, 150, brand=brand, kind=kind) for n, t in enumerate(titles))), [["0"], ["1"]])
        # Another price, or a shop that sells both: two products.
        self.assertEqual(together(row("A", "Barra Sunglasses", 217, brand="Smith"), row("B", "Barra", 150, brand="Smith")), [["A"], ["B"]])
        self.assertEqual(together(row("A", "Firefall Insulated Jacket", 320), row("A", "Firefall Jacket", 320)), [["A"], ["A"]])
        self.assertEqual(together(row("A", "Fleece 5-Panel Hat", 40, brand="Cotopaxi"), row("A", "5-Panel Hat", 40, brand="Cotopaxi")), [["A"], ["A"]])
        # A shop's leftovers at another version's price don't make two versions one, unless only the kind of thing is missing.
        for kind, one, other, apart in [("footwear", "Newport Slide", "Newport", True), ("helmets", "Vantage 2 MIPS Helmet", "Vantage 2 Helmet", True), ("tops", "Retro Pile Coat", "Retro Pile Jacket", True),
                                        ("pants", 'Chaser 5" Short Tight', 'Chaser 5" Short', True), ("footwear", "Tivoli V WP Boots", "Tivoli V WP", False)]:
            with self.subTest(one):
                rows = [row(s, t, p, kind=kind, brand="Smith") for s, t, p in (("A", one, 295), ("B", one, 295), ("C", one, 265), ("D", other, 265), ("E", other, 265))]
                self.assertEqual(together(*rows), [["A", "B", "C"], ["D", "E"]] if apart else [["A", "B", "C", "D", "E"]])
        # What it's for says nothing new, even at a shop that uses both names.
        self.assertEqual(together(row("A", "Quandary Hiking Pants", 99), row("A", "Quandary Pants", 99), row("B", "Quandary Pants", 99)), [["A", "A", "B"]])
        # Not everyone says who it's for, or what it is.
        self.assertEqual(together(row("A", "S/Pro Supra S BOA 100 GW Ski Boots", 580, gender="unisex", brand="Salomon"), row("B", "Men's S/Pro Supra S BOA 100", 580, brand="Salomon", kind="footwear")), [["A", "B"]])
        self.assertEqual(together(row("A", "Lineup Sunglasses", 217, gender="unisex", brand="Smith", fit="any"), row("B", "Lineup", 217, gender="women", brand="Smith", kind="other")), [["A", "B"]])
        # "Trail" is a shoe of its own when that's how shops name it.
        shoes = [row(s, t, 160, brand="On", kind="footwear") for s, t in (("A", "Cloudsurfer Trail"), ("B", "Cloudsurfer Trail - Men's"), ("C", "Cloudsurfer Trail Running Shoes"), ("D", "Cloudsurfer"))]
        self.assertEqual(together(*shoes), [["A", "B", "C"], ["D"]])
        # A boot and a pole of the same name. What a shop doesn't say the type of is the pole if it costs as much.
        thing = lambda shop, price, kind, fit="body": row(shop, "Escape Outpath", price, gender="unisex", brand="Salomon", kind=kind, fit=fit)
        self.assertEqual(together(thing("A", 230, "footwear"), thing("B", 80, "snow", "version")), [["A"], ["B"]])
        self.assertEqual(together(thing("B", 80, "snow", "version"), thing("C", 80, "other")), [["B", "C"]])
        self.assertEqual(together(thing("B", 80, "snow", "version"), thing("C", 230, "other")), [["B"], ["C"]])
        # Could be either one, so it's neither.
        self.assertEqual(together(row("A", 'Flex Woven Short 3"', 50), row("B", 'Flex Woven Short 5"', 50), row("C", "Flex Woven Shorts", 50)), [["A"], ["B"], ["C"]])
        self.assertEqual(together(row("A", 'Flex Woven Short 3"', 50), row("C", "Flex Woven Shorts", 50)), [["A", "C"]])

    def test_mens_and_womens_stay_apart(self):
        men, women = row("A", "Men's Nano Puff Jacket", 239, skus=["84213-BLK-M"]), row("B", "Women's Nano Puff Jacket", 239, gender="women", skus=["84218-BLK-M"])
        # Two shops that don't say who it's for: the maker's number tells.
        one, two = (row(s, "Nano Puff Jacket", 239, gender="unisex", skus=[n]) for s, n in (("C", "84213-FGE-L"), ("D", "84218-FGE-L")))
        self.assertEqual(together(men, women, one, two), [["A", "C"], ["B", "D"]])

    def test_who_its_for(self):
        harness = lambda shop, title: row(shop, title, 75, gender="unisex", brand="Black Diamond", fit="any", kind="camp")
        self.assertEqual(together(harness("A", "Men's Momentum Harness"), harness("B", "Women's Momentum Harness"), harness("C", "Momentum Harness"), harness("D", "Momentum Harness Womens")),
                         [["A", "C"], ["B", "D"]])
        # The one without a word about it is the men's when its shop has a women's one too.
        shoe = lambda shop, title, gender: row(shop, title, 185, gender=gender, brand="La Sportiva", kind="footwear")
        self.assertEqual(together(shoe("A", "Mutant Women's", "women"), shoe("B", "Mutant - Women's", "women"), shoe("A", "Mutant", "unisex")), [["A"], ["A", "B"]])
        self.assertEqual(together(shoe("A", "Mutant Women's", "women"), shoe("A", "Mutant", "unisex"), shoe("C", "Mutant", "unisex"), shoe("D", "Men's Mutant", "men")), [["A"], ["A", "D"], ["C"]])
        rows = [shoe("A", "Mutant Women's", "women"), shoe("A", "Mutant", "unisex"), shoe("C", "Mutant", "unisex")]
        self.assertEqual((together(*rows), rows[1]["gender"], rows[2]["gender"]), ([["A"], ["A", "C"]], "men", "men"))
        self.assertEqual(together(shoe("A", "Mutant Women's", "women"), shoe("C", "Mutant", "unisex")), [["A", "C"]])
        # Flylow's own shop has its Foxy Bib under women's, without saying so in the name: there's no men's one.
        bib = lambda shop, title, gender: row(shop, title, 480, gender=gender, brand="Flylow", kind="pants")
        rows = [bib("Flylow", "Foxy Bib", "women"), bib("CKS", "Flylow Women's Foxy Bib", "women"), bib("CKS", "Flylow Foxy Bib", "unisex")]
        self.assertEqual((together(*rows), rows[2]["gender"]), ([["CKS", "CKS", "Flylow"]], "women"))
        # It's one pair of sunglasses, whatever a shop calls it.
        shades = lambda shop, title: row(shop, title, 217, gender="unisex", brand="Smith", fit="any", kind="accessories")
        self.assertEqual(together(shades("A", "Cheetah Sunglasses"), shades("B", "Cheetah Sunglasses - Women's"), shades("C", "Men's Optics Cheetah Polarized Sunglasses")), [["A", "B", "C"]])
        self.assertEqual(together(shoe("A", "Joan of Arctic Women's", "women"), shoe("B", "Women's Joan of Arctic", "women"), shoe("C", "Joan of Arctic Boot", "unisex")), [["A", "B", "C"]])
        helmet = lambda shop, title, gender: row(shop, title, 105, gender=gender, brand="Smith", fit="any", kind="other" if gender == "kids" else "helmets")
        self.assertEqual(together(helmet("A", "Rodeo MIPS Helmet", "unisex"), helmet("B", "Rodeo Jr. MIPS", "kids")), [["A"], ["B"]])
        # A shop that doesn't say: the kids' price or the kids' number tells, the grown-ups' price doesn't.
        vest = lambda shop, price, gender="unisex", title="Bivy Down Vest", **kw: row(shop, title, price, gender=gender, **kw)
        rows = [vest("A", 99), vest("B", 99, "kids"), vest("C", 149), vest("D", 149, "men")]
        self.assertEqual(together(*rows), [["A", "B"], ["C", "D"]])
        self.assertEqual([r["gender"] for r in rows], ["kids", "kids", "unisex", "men"])
        # The kids' one is never the dearest: here the shop's tag is wrong.
        rows = [vest("A", 149), vest("B", 149, "kids"), vest("C", 99), vest("D", 129)]
        together(*rows)
        self.assertEqual([r["gender"] for r in rows], ["unisex", "kids", "unisex", "unisex"])
        rows = [vest("A", 149, title="Down Sweater", skus=["68247-BLK-M"]), vest("B", 99, "kids", "Down Sweater", skus=["68247-RED-S"])]
        together(*rows)
        self.assertEqual(rows[0]["gender"], "kids")
        # Gear a shop doesn't call women's is, when it costs the same and no shop has two of that name.
        helmet = lambda shop, title, price=159.99: row(shop, title, price, gender="unisex", brand="Pret", fit="any", kind="helmets")
        self.assertEqual(together(helmet("A", "Women's Lyric"), helmet("B", "Lyric Helmet"), helmet("C", "Lyric Helmet", 120)), [["A", "B", "C"]])
        self.assertEqual(together(helmet("A", "Women's Vantage"), helmet("B", "Vantage Helmet"), helmet("A", "Vantage")), [["A"], ["A", "B"]])
        for vendor, title, kind, want in [("Lowa", "RENEGADE EVO GTX MID WS | SAGE", "footwear", "women"), ("Dynafit", "Dynafit W DNA Race Pant", "pants", "women"), ("Keen", "TARGHEE IV MID WP-M | TRIPLE BLACK", "footwear", "men"),
                                          ("Salomon", "S/Pro Supra BOA 95 W GW Alpine Ski Boots 2025", "footwear", "women"), ("Tecnica", "TECNICA MACH1 LV 95 W (26/27)", "footwear", "women"), ("Salomon", "MTN Summit 12 W/Leash", "snow", "unisex")]:
            with self.subTest(title):
                self.assertEqual(shops.product_gender({}, {"title": title, "vendor": vendor, "variants": [], "options": []}, kind), want)

    def test_who_wears(self):
        half = lambda a, b: [f"{n / 2:g}" for n in range(a * 2, b * 2 + 1)]
        for sizes, title, maker, want in [(half(5, 11), "Ghost 18", "Brooks", "women"), (half(7, 13), "Ghost 18", "Brooks", "men"), (half(5, 13), "Ghost 18", "Brooks", ""),
                                          (["4", "5", "5.5", "6", "7", "8", "9", "10"], "574", "New Balance", "baby"), (half(5, 11), "9060", "New Balance", ""),
                                          (half(5, 11), "Unisex Rocket X 3", "HOKA", ""), (["6", "7", "8", "9", "10", "11"], "Sandal", "Teva", "women"), (["7", "8", "9", "10", "11", "12", "13"], "Sandal", "Teva", "men"), (["38", "39", "40", "41", "42", "43", "44", "45"], "Miura", "La Sportiva", ""), (["8", "9"], "Ghost 18", "Brooks", "")]:
            with self.subTest(title, sizes=sizes):
                self.assertEqual(gear.who_wears(sizes, title, maker), want)

    def test_pants_named_like_the_jacket(self):
        scan = shops.Scan({"brands": {"The North Face": {"show": "all"}}}, {})
        def take(shop, title, price, sizes, ptype="INSULATED OUTERWEAR"):
            names = ["Size 1", "Size 2"][:len(sizes[0])]
            shops.take_product(scan, {"store": shop, "base_url": "https://x.example"}, {
                "id": f"{shop}{title}{price}", "title": title, "vendor": "The North Face", "product_type": ptype, "tags": [], "options": [{"name": n} for n in names],
                "variants": [{**{f"option{k + 1}": v for k, v in enumerate(s)}, "price": str(price), "available": True} for s in sizes]})
        long, plain = [("M", "SHT"), ("M", "REG"), ("M", "LNG")], [("M",), ("L",)]
        take("A", "MEN'S FREEDOM INSULATED | BLACK", 240, long); take("A", "MEN'S FREEDOM INSULATED | BLACK", 320, plain)
        take("B", "Men's Freedom Insulated Jacket", 320, plain); take("C", "Men's Freedom Insulated Jacket", 320, plain); take("D", "Men's Freedom Insulated Pants", 240, plain)
        self.assertEqual([r["kind"] for r in scan.rows], ["pants", "tops", "tops", "tops", "pants"])
        self.assertEqual(sorted(sorted((r["shop"], r["regular"]) for r in g) for g in compare.group_rows(scan.rows).values()),
                         [[("A", 240), ("D", 240)], [("A", 320), ("B", 320), ("C", 320)]])
        # Without lengths only the price tells: one shop with one name and colour at two prices has two products.
        kids = [row(s, "Girls' Freedom Insulated | BLACK", p, gender="kids", brand="The North Face", kind="tops") for s, p in (("A", 135), ("A", 180), ("B", 180), ("C", 180), ("D", 180))]
        self.assertIsNone(compare.unmarked_sale(kids[0], kids, OWN))

    def test_what_links_dont_join(self):
        # A women's pack and everybody's: a shop that says neither sells the second one.
        pack = lambda shop, gender, kind: row(shop, "Borealis", 109, gender=gender, brand="The North Face", kind=kind, fit="body" if kind == "other" else "version")
        self.assertEqual(together(pack("A", "unisex", "packs"), pack("B", "women", "packs"), pack("C", "unisex", "other")), [["A", "C"], ["B"]])
        # Two sizes with a wrong number, or one that a shop uses for both.
        duffel = lambda shop, title, *numbers: row(shop, title, 169, skus=[f"{n}-BLK-ALL" for n in numbers], fit="any", kind="packs")
        self.assertEqual(together(duffel("A", "Black Hole Duffel 40L", 49339), duffel("B", "Black Hole Duffel 55L", 49343), duffel("C", "Black Hole Duffel", 49339), duffel("D", "Black Hole Duffel", 49343)),
                         [["A", "C", "D"], ["B"]])
        # Sold under another product's name: the number and the price tell which one it is.
        light, plain = (lambda s, t, p=95: row(s, t, p, skus=["42410-BLK-M"])), (lambda s, p=129: row(s, "Fjord Flannel Shirt", p, skus=["42402-BLK-M"]))
        self.assertEqual(together(light("A", "Lightweight Fjord Flannel Shirt"), light("B", "Lightweight Fjord Flannel Shirt"), light("C", "Fjord Flannel Shirt"), plain("D"), plain("E")),
                         [["A", "B", "C"], ["D", "E"]])
        # A new number and price with a slightly longer name at one shop: still the same hat.
        hat = lambda s, t, p, n: row(s, t, p, skus=[f"{n}-BLK-ALL"], fit="any", kind="accessories")
        self.assertEqual(together(hat("A", "Furry Friends Fleece Hat", 35, 60560), hat("B", "Furry Friends Hat", 35, 60560), hat("C", "Furry Friends Hat", 39, 60561), hat("D", "Furry Friends Hat", 39, 60561)),
                         [["A", "B", "C", "D"]])
        # The same name with a new number and price is next season's.
        self.assertEqual(together(*(row(s, "Nano Puff Hoody", p, skus=[f"{n}-BLK-M"]) for s, p, n in (("A", 289, 84222), ("B", 289, 84222), ("C", 319, 84224), ("D", 319, 84224)))), [["A", "B", "C", "D"]])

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
        # Marked down twice: "$119.95, was $129.95" for shoes that cost $175.
        g = [row("A", "x", 119.95, 129.95)] + [row(s, "x", 175) for s in "BCD"]
        self.assertEqual(compare.unmarked_sale(g[0], g, OWN), 175)

    def test_low_price_that_is_no_sale(self):
        rest = [row(s, "x", 100) for s in "BCD"]
        for why, first, more in [("others charge no more", row("A", "x", 65), [row("E", "x", 65), row("F", "x", 65)]),
                                 ("another shop's list price too", row("A", "x", 69), [row("E", "x", 69)]),
                                 ("goggles with a plainer lens", row("A", "x", 69, fit="version"), []),
                                 ("this shop has it at the full price too", row("A", "x", 69), [row("A", "x", 100)])]:
            with self.subTest(why):
                self.assertIsNone(compare.unmarked_sale(first, [first, *more, *rest], OWN))
        for why, first, more in [("a marked-down price", row("A", "x", 69.97, fit="version"), []), ("clothes", row("A", "x", 69), [row("A", "x", 100, stock=False)]),
                                 ("its other colours are on sale as well", row("A", "x", 69), [row("A", "x", 75, 100)])]:
            with self.subTest(why):
                self.assertEqual(compare.unmarked_sale(first, [first, *more, *rest], OWN), 100)

    def test_made_up_originals(self):
        self.assertTrue(compare.overstated(459.95, (89, 5, False, 5)))
        self.assertFalse(compare.overstated(110, (100, 5, False, 5)))  # last year's price
        self.assertFalse(compare.overstated(130, (100, 2, False, 2), now=80))
        self.assertTrue(compare.overstated(130, (100, 2, False, 2), now=80, shaky=True))  # from a shop that often says too much
        self.assertTrue(compare.overstated(409.95, (95, 13, False, 28), now=89, backed=False))
        self.assertFalse(compare.overstated(185, (99.95, 1, False, 1), now=89.95, backed=False))  # one shop against another
        # "Was $269", now $149, when everyone charges $149. Not so when somebody else also asked $269.
        self.assertTrue(compare.overstated(269, (149, 1, False, 1), now=149, backed=False))
        self.assertFalse(compare.overstated(269, (149, 1, False, 1), now=149))
        self.assertFalse(compare.overstated(130, (74.98, 1, False, 1), now=80, backed=False))  # the other shop's is a sale price

    def test_unmarked_in_two_steps(self):
        def many(shop, title, prices, **kw):  # a listing with colours at different prices
            r = compare.row(shop, title, "Patagonia", "patagonia", "men", title, [(p, 0, True) for p in prices], (), fit=kw.get("fit", "body"))
            return {**r, "kind": kw.get("kind", "tops")}
        shirt, others = "Go To Shirt", [row(s, "Go To Shirt", 85) for s in "BCD"]
        for prices, want in [((49.98, 85), 85), ((49.98, 64.98), 85),  # two clearance prices
                             ((49.98, 79), 79), ((74.98, 79), None),  # the shop still has last year's price on the other colours
                             ((49.98, 110), None)]:  # the big sizes cost more: another product
            with self.subTest(prices):
                first = many("A", shirt, prices)
                self.assertEqual(compare.unmarked_sale(first, [first, *others], OWN), want)
        # Two shops clearing out the same pants don't make $199.95 its list price, two shops with $199 do.
        pants = lambda s, p: row(s, "Recon Stretch Pants", p, kind="pants")
        for low, want in [(199.97, 449), (199.0, None)]:
            g = [pants("A", 199.95), pants("B", low), *(pants(s, 449) for s in "CDE")]
            self.assertEqual(compare.unmarked_sale(g[0], g, OWN), want)
        # Three years' prices: under the lowest that two shops share, or the name says it's a sale.
        hoody = lambda s, p, title="Zip Neck", kind="tops": row(s, title, p, kind=kind)
        years = [hoody("B", 99), hoody("C", 99), hoody("D", 109), hoody("E", 119), hoody("F", 119), hoody("G", 119), hoody("H", 115)]
        for first, want in [(hoody("A", 64.98), 99), (hoody("A", 84.98), None), (hoody("A", 84.98, "Zip Neck (SALE)"), 119), (hoody("A", 64.98, kind="other"), None)]:
            with self.subTest(first["title"], price=first["now"]):
                self.assertEqual(compare.unmarked_sale(first, [first, *years], OWN), want)

    def test_one_colour_down(self):
        def jacket(prices, kind="tops", top_was=0):
            return {**compare.row("Jans", "Tigard Jacket", "Dynafit", "dynafit", "women", "Tigard Jacket", [(p, top_was, True) for p in prices]), "kind": kind}
        for prices, u, want in [((224.98, 449.95), None, 449.95), ((29.97, 38.97, 60), None, 60),
                                ((59.97, 99.95), (89.95, 2, False, 4), 89.95),  # other shops ask less than this one
                                ((80, 125), None, None), ((110, 160), None, None),  # two list prices
                                ((449.97, 675), (549.99, 1, False, 3), None), ((64.98, 269), None, None), ((95.98, 110), None, None)]:
            with self.subTest(prices):
                self.assertEqual(compare.one_colour_down(jacket(prices), u), want)
        self.assertIsNone(compare.one_colour_down(jacket((187, 367), "other")))  # sunglasses: the lens decides

    def test_shops_that_often_say_too_much(self):
        scan, rows, items = shops.Scan(CFG, {}), [], []
        for n in range(12):  # every third original of shop A is too high
            rows += [row("A", f"Thing {n}", 60, 130 if n % 3 == 0 else 100)] + [row(s, f"Thing {n}", 100) for s in "BC"]
        rows += [row("A", "Only here", 60, 130), row("D", "Only here too", 60, 130), row("D", "Half the price elsewhere", 60, 200), row("E", "Half the price elsewhere", 100)]
        # The shop itself has another colour at what the one other shop asks.
        rows += [row("D", "Pickle Shoe", 70, 180), row("D", "Pickle Shoe", 75), row("E", "Pickle Shoe", 80)]
        groups = compare.group_rows(rows)
        for r in rows:
            r["pid"] = r["title"]
            if r["on_sale"]:
                items.append({"row": r, "source": r["shop"], "price": 60, "msrp": r["top"], "year": "", "unmarked": False})
        dw.correct_originals(items, groups, scan)
        self.assertEqual({i["msrp"] for i in items if i["row"]["title"].startswith("Thing")}, {100})
        self.assertEqual([(i["msrp"], i.get("shaky")) for i in items[-4:]], [(130, True), (130, None), (200, True), (80, None)])
        # A few absurd originals among many good ones: only that shop's biggest discounts on what nobody else sells are in doubt.
        for n, want in ((3, [True, None]), (2, [None, None])):
            rows = [r for k in range(20) for r in [row("A", f"Thing {k}", 60, 400 if k < n else 100)] + [row(s, f"Thing {k}", 100) for s in "BC"]]
            rows += [row("A", "Only here", 60, 300), row("A", "Here alone", 60, 120)]
            groups = compare.group_rows(rows)
            items = [{"row": {**r, "pid": r["title"]}, "source": "A", "price": 60, "msrp": r["top"], "year": "", "unmarked": False} for r in rows if r["on_sale"]]
            dw.correct_originals(items, groups, scan)
            self.assertEqual([i.get("shaky") for i in items[-2:]], want)
        # Whether a price is raised depends on the name of that very item: "GT-2000 13" says which version it is, a "Drift Goggle" doesn't.
        both = [("Smith Drift Goggle", 60, 80), ("GT-2000 13", 99.95, 140)]
        for names in (both, both[::-1]):
            rows = [r for title, was, usual in names for r in [row("D", title, 48, was)] + [row(s, title, usual) for s in "ABC"]]
            groups = compare.group_rows(rows)
            items = [{"row": r, "source": "D", "price": 48, "msrp": r["top"], "year": "", "unmarked": False} for r in rows if r["on_sale"]]
            dw.correct_originals(items, groups, scan)
            self.assertEqual({i["row"]["title"]: i["msrp"] for i in items}, {"Smith Drift Goggle": 60, "GT-2000 13": 140})
        self.assertTrue(compare.understated(64.5, (135, 4, True, 4)))
        self.assertFalse(compare.understated(120, (135, 4, True, 4)))
        for was, usual, title, want in [(60, 80, "Smith Drift Goggle", False), (99.95, 140, "GT-2000 13", True), (150, 299, "Mens Powder Town Bibs", True), (95, 199, "Fjord Flannel Shirt", False),
                                        (22.5, 45, "Kids' Trim Brim Hat", True), (90, 120, "Men's Crest ¼ Zip", False), (35, 69, 'Baggies Shorts - 5" for Men', False), (75, 100, "Arcadia II Jacket", True)]:
            with self.subTest(title):
                self.assertEqual(compare.understated(was, (usual, 4, False, 4), title), want)


# ---------------------------------------------------------------- price history and the page

def item(price, id="a:1:", gid="g1", **more):
    return {"id": id, "gid": gid, "source": "A", "bkey": "acme", "price": price, "condition": "", **more}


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

    def test_a_new_brand_isnt_news(self):
        def new(before, now, brand="head"):
            i = item(100, bkey=brand)
            dw.track([i], self.state(brands=before), self.now, now)
            self.assertEqual(i["is_new"], not i["quiet"])
            return i["is_new"]
        self.assertFalse(new({}, {"head": "all"}))
        self.assertFalse(new({"head": "shoes"}, {"head": "all"}))  # its shoes were on the page, the rest wasn't
        self.assertTrue(new({"head": "all"}, {"head": "all"}))
        self.assertTrue(new({}, {"head": "all"}, "naadam"))  # not followed: on the page for its cashmere, as before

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

    def test_typical_prices(self):
        shells = [("Shells", "S", 700 + n) for n in range(12)] + [("Shells", "A", 300 + n) for n in range(20)] + [("Shells", "B", 150 + n) for n in range(5)]
        tents = [("Tents", "A", 15)] * 10 + [("Tents", "A", 500)] * 10  # tent pegs and tents
        typical = dw.typical_prices(shells + tents + [("Hats", "A", 30)] * 3 + [("Hats", "", 20)] * 9)
        self.assertEqual(typical["Shells"][:2], [706, 310])
        self.assertEqual(typical["Shells"][2], 307)  # too few from B brands alone, so better ones count too
        self.assertNotIn("Tents", typical)
        self.assertEqual(typical["Hats"], [0, 0, 0, 0, 20])
        dear, cheap = [("Dear", "Shells", 800)] * 4, [("Cheap", "Shells", 120)] * 4
        self.assertEqual(dw.price_levels(dear + cheap + [("Few", "Shells", 800)] * 3 + [("Tents Inc", "Tents", 900)] * 5, typical), {"Dear": 4, "Cheap": 1})

    def test_page(self):
        feeds = {"One": [product("Men's Nano Puff Hoody", variants=[("M", 149, 299), ("L", 179, 299)]),
                         product("Men's Triolet Jacket", variants=[("M", 30, 150)]), product("Men's R1 Air Crew", variants=[("M", 100, 139)]),
                         # Nothing for kids, also when only another shop says that's who it's for.
                         product("Boys' Down Sweater", variants=[("M", 60, 149)]), product("Bivy Down Vest", variants=[("M", 50, 99)])],
                 "Two": [product("Nano Puff Hoody - Men's", variants=[("M", 199, 299)]), product("Men's Triolet Jacket", variants=[("M", 75, 150)]),
                         product("Kids' Bivy Down Vest", variants=[("M", 99, 0)])],
                 # Everything "was $400": made up, so none of it is on the page.
                 "Four": [product(f"Smith Helmet: {n}", "Smith", variants=[("M", p, 400)]) for n, p in (("Holt Jr", 65), ("Icon MIPS Jr", 150), ("Code MIPS", 210))]
                         + [product("Men's Triolet Jacket", variants=[("M", 69, 0)])],
                 "Three": [product("Men's Nano Puff® Hoody", variants=[("S", 299, 0)]), product("Better Sweater </script> Men's", variants=[("S", 60, 149)]),
                           product("Men's Triolet Jacket", variants=[("M", 69, 0)])],
                 "Five": [product("Men's Houdini Jacket", variants=[("M", 40, 119)])]}  # in Canadian dollars
        for n, p in enumerate(p for ps in feeds.values() for p in ps):
            p["id"] = n
        stores = [{"store": s, "base_url": f"https://{s.lower()}.example"} for s in feeds]

        # Arc'teryx's own sites have a reader of their own.
        listing = [{"slug": "mens/beta-jacket", "marketingName": "Beta Jacket", "priceRange": {"regularPrice": 450, "minDiscountPrice": 270}},
                   {"slug": "mens/gamma-pant", "marketingName": "Gamma Pant", "priceRange": {"regularPrice": 200}}]
        beta = {"id": 7, "name": "Beta Jacket Men's", "gender": "mens", "sizeOptions": {"options": [{"value": 1, "label": "M"}]}, "colourOptions": [{"id": 5, "label": "Black"}],
                "variants": [{"price": 450, "discountPrice": 270, "stockStatus": "InStock", "colourId": 5, "sizeId": 1}]}

        def read(scan):
            items = shops.read_arcteryx(scan, {"store": "Arc'teryx Outlet", "host": "outlet.arcteryx.com"})
            return items + [i for s in stores for p in feeds[s["store"]] for i in shops.take_product(scan, s, p)], {}
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / "config.json").write_text(json.dumps({**CFG, "catalog_stores": stores}), encoding="utf-8")
            keep = {k: getattr(dw, k) for k in ("DATA", "CONFIG_PATH", "STATE_PATH", "DEALS_PATH", "LOG_PATH", "PAGE_PATH", "MORE_PATH")}
            real = shops.read_shops, shops.shop_banners, shops.all_shops, shops.LOG_FILE, shops.fetch, shops.fetch_json
            try:
                shops.fetch = lambda url, *a, **k: f'<script id="__NEXT_DATA__" type="application/json">{json.dumps({"props": {"pageProps": {"product": beta}}})}</script>'
                shops.fetch_json = lambda url, *a, **k: {"result": {"data": {"json": {"productList": [] if "womens" in url else listing, "pagination": {}}}}}
                dw.DATA, dw.CONFIG_PATH, dw.PAGE_PATH, dw.MORE_PATH = tmp / "data", tmp / "config.json", tmp / "deals.html", tmp / "more.json"
                dw.STATE_PATH, dw.DEALS_PATH, dw.LOG_PATH = (tmp / "data" / f for f in ("state.json", "deals.json", "scan.log"))
                shops.read_shops, shops.shop_banners, shops.all_shops = read, lambda cfg: {"One": (99, [], "USD"), "Five": (None, [], "CAD")}, lambda cfg: cfg["catalog_stores"]
                self.assertEqual(dw.main(), 0)
                page, more = ((tmp / f).read_text(encoding="utf-8") for f in ("deals.html", "more.json"))
                shops.fetch = lambda url: more if url.endswith("/more.json") else page  # the same page again, from the prices in it
                (tmp / "deals.html").unlink(), (tmp / "more.json").unlink()
                self.assertEqual(dw.republish("https://gear.example/"), 0)
                self.assertEqual([(tmp / f).read_text(encoding="utf-8") for f in ("deals.html", "more.json")], [page, more])
                shops.fetch = lambda url: '{"generated": "earlier", "products": []}' if url.endswith("/more.json") else page
                self.assertEqual(dw.republish("https://gear.example/"), 1)  # the two files of different scans don't go together
            finally:
                for k, v in keep.items():
                    setattr(dw, k, v)
                shops.read_shops, shops.shop_banners, shops.all_shops, shops.LOG_FILE, shops.fetch, shops.fetch_json = real
        data = json.loads(page.split('id="data">', 1)[1].split("</script>", 1)[0])
        self.assertNotIn("Five", [*data["problems"], *data["quiet_shops"], *(s["n"] for s in data["shops"])])
        hoody, = (p for p in data["products"] if "Nano Puff" in p["n"])
        self.assertEqual(len(data["products"]), 4)
        self.assertEqual(data["more"], 1)  # 28% off: in the file that loads later
        self.assertEqual([p["n"] for p in json.loads(more)["products"]], ["R1 Air Crew"])
        jacket, = (p for p in data["products"] if "Beta" in p["n"])
        self.assertEqual((jacket["x"], jacket["o"][0][2][0][1]), ("men", 270))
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
