"""Fetch each brand's logo icon once into logos/ (run again after adding brands)."""
import json, os, re, sys, urllib.request, urllib.error

DOMAINS = {
    "arcteryx": "arcteryx.com", "norrona": "norrona.com", "mammut": "mammut.com", "patagonia": "patagonia.com",
    "strafe": "strafeouterwear.com", "kjus": "kjus.com", "blackdiamond": "blackdiamondequipment.com",
    "mountainhardwear": "mountainhardwear.com", "outdoorresearch": "outdoorresearch.com", "flylow": "flylowgear.com",
    "trewgear": "trewgear.com", "stio": "stio.com", "hellyhansen": "hellyhansen.com", "thenorthface": "thenorthface.com",
    "rab": "rab.equipment", "ortovox": "ortovox.com", "dynafit": "dynafit.com", "haglofs": "haglofs.com",
    "peakperformance": "peakperformance.com", "burton": "burton.com", "jones": "jonessnowboards.com",
    "quiksilver": "quiksilver.com", "686": "686.com", "obermeyer": "obermeyer.com", "kuhl": "kuhl.com",
    "marmot": "marmot.com", "rossignol": "rossignol.com", "spyder": "spyder.com",
    # Shoe brands (the most common ones on the page)
    "keen": "keenfootwear.com", "altra": "altrarunning.com", "hoka": "hoka.com", "xtratuf": "xtratuf.com",
    "nike": "nike.com", "salomon": "salomon.com", "merrell": "merrell.com", "xeroshoes": "xeroshoes.com",
    "oboz": "obozfootwear.com", "saucony": "saucony.com", "brooks": "brooksrunning.com", "scarpa": "scarpa.com",
    "newbalance": "newbalance.com", "asics": "asics.com", "lowa": "lowaboots.com", "puma": "puma.com",
    "lasportiva": "sportiva.com", "on": "on.com", "chaco": "chacos.com", "sorel": "sorel.com", "adidas": "adidas.com",
    "mizuno": "mizunousa.com", "lems": "lemsshoes.com", "astral": "astraldesigns.com", "teva": "teva.com",
    "columbia": "columbia.com", "kahtoola": "kahtoola.com", "bogs": "bogsfootwear.com", "topoathletic": "topoathletic.com",
    "danner": "danner.com", "muck": "muckbootcompany.com", "lunasandals": "lunasandals.com", "tecnica": "tecnicasports.com",
    "inov8": "inov-8.com", "oofos": "oofos.com", "olukai": "olukai.com", "ugg": "ugg.com",
    "cotopaxi": "cotopaxi.com", "topodesigns": "topodesigns.com",
    "vivobarefoot": "vivobarefoot.com", "adidasterrex": "adidas.com", "kamik": "kamik.com", "baffin": "baffin.com",
    "taos": "taosfootwear.com", "vasque": "vasque.com", "kizik": "kizik.com", "birkenstock": "birkenstock.com",
    "vionic": "vionicshoes.com", "diadora": "diadora.com", "craft": "craftsports.us", "chrome": "chromeindustries.com",
    # Helmets, goggles and packs
    "smith": "smithoptics.com", "giro": "giro.com", "anon": "anonoptics.com", "atomic": "atomic.com", "poc": "pocsports.com",
    "bern": "bernhelmets.com", "oakley": "oakley.com", "sandbox": "sandboxland.com", "sweetprotection": "sweetprotection.com",
    "pret": "prethelmets.com", "k2": "k2snow.com", "gregory": "gregorypacks.com",
    # Ski and snowboard gear
    "blackcrows": "black-crows.com", "dps": "dpsskis.com", "movement": "movementskis.com", "kastle": "kaestle.com", "volkl": "voelkl.com",
    "nordica": "nordica.com", "fischer": "fischersports.com", "head": "head.com", "elan": "elanskis.com",
    "armada": "armadaskis.com", "moment": "momentskis.com", "look": "look-bindings.com",
    "marker": "marker.net", "leki": "leki.com", "stockli": "stoeckli.ch", "faction": "factionskis.com",
    "icelantic": "icelanticskis.com", "scott": "scott-sports.com", "swix": "swixsport.com", "dalbello": "dalbello.it", "line": "lineskis.com",
    "liberty": "libertyskis.com", "madshus": "madshus.com", "bliz": "bliz.com", "flaxta": "flaxta.com",
    "uvex": "uvex-sports.com", "bca": "backcountryaccess.com", "petzl": "petzl.com", "hillsound": "hillsound.com", "yaktrax": "yaktrax.com",
    # Clothing
    "bogner": "bogner.com", "hestra": "hestragloves.com", "darntough": "darntough.com", "featheredfriends": "featheredfriends.com",
    "smartwool": "smartwool.com", "icebreaker": "icebreaker.com", "karitraa": "karitraa.com", "lebent": "lebent.com", "artilect": "artilect.studio",
    "fjallraven": "fjallraven.com", "mountainequipment": "mountain-equipment.com", "salewa": "salewa.com", "odlo": "odlo.com",
    "descente": "descente.com", "canadagoose": "canadagoose.com", "aztechmountain": "aztechmountain.com",
    "tonisailer": "tonisailer.com", "daleofnorway": "daleofnorway.com", "simms": "simmsfishing.com", "filson": "filson.com", "barbour": "barbour.com",
    "janji": "janji.com", "tracksmith": "tracksmith.com", "stellarequipment": "stellarequipment.com", "houdini": "houdinisportswear.com",
    "millet": "millet.com", "volcom": "volcom.com", "dakine": "dakine.com", "airblaster": "myairblaster.com", "prana": "prana.com",
    "freefly": "freeflyapparel.com", "roark": "roark.com", "howlerbrothers": "howlerbros.com", "kavu": "kavu.com", "mountainkhakis": "mountainkhakis.com",
    "toadco": "toadandco.com", "sherpa": "sherpaadventuregear.com", "royalrobbins": "royalrobbins.com", "duer": "shopduer.com",
    "beyondyoga": "beyondyoga.com", "indyeva": "indyeva.com", "halfdays": "halfdays.com", "krimsonklover": "krimsonklover.com", "alpnrock": "alpnrock.com",
    "jackwolfskin": "jack-wolfskin.com", "gordini": "gordini.com", "blackstrap": "bsbrand.com", "exofficio": "exofficio.com", "tentree": "tentree.com",
    "varley": "varley.com", "rhone": "rhone.com", "wildrye": "wild-rye.com", "freepeoplemovement": "freepeople.com", "pearlizumi": "pearlizumi.com",
    "llbean": "llbean.com", "carhartt": "carhartt.com", "saxx": "saxxunderwear.com", "stance": "stance.com", "turtlefur": "turtlefur.com",
    "skida": "skida.com", "buff": "buff.com", "l1": "l1premiumgoods.com", "underarmour": "underarmour.com",
    "picture": "picture-organic-clothing.com", "maloja": "maloja.de", "monsroyale": "monsroyale.com", "goldbergh": "goldbergh.com",
    "perfectmoment": "perfectmoment.com", "parajumpers": "parajumpers.it", "savetheduck": "savetheduck.com", "faherty": "fahertybrand.com",
    "vuori": "vuoriclothing.com", "rabbit": "runinrabbit.com", "orvis": "orvis.com", "pendleton": "pendleton-usa.com", "himali": "himali.com",
    "bouldergear": "bouldergear.com", "arctix": "arctix.com", "killtec": "killtec.de",
    # More shoes
    "norda": "nordarun.com", "icebug": "icebug.com", "blundstone": "blundstone.com", "speedland": "runspeedland.com",
    "aetrex": "aetrex.com", "naot": "naot.com", "pikolinos": "pikolinos.com", "timberland": "timberland.com", "dansko": "dansko.com",
    "veja": "veja-store.com", "skechers": "skechers.com", "heydude": "heydude.com", "stevemadden": "stevemadden.com",
    "reef": "reef.com",
    # Cashmere
    "khaite": "khaite.com", "brunellocucinelli": "brunellocucinelli.com", "irisvonarnim": "irisvonarnim.com",
    "loropiana": "loropiana.com", "kinross": "kinrosscashmere.com", "guestinresidence": "guestinresidence.com",
    "lafayette148newyork": "lafayette148ny.com", "johnstonsofelgin": "johnstonsofelgin.com", "statecashmere": "statecashmere.com",
    "mottbow": "mottandbow.com", "clubmonaco": "clubmonaco.com", "eileenfisher": "eileenfisher.com",
    "gobicashmere": "gobicashmere.com", "fortecashmere": "fortecashmere.com", "autumncashmere": "autumncashmere.com",
    "whitewarren": "whiteandwarren.com", "jennikayne": "jennikayne.com", "naadam": "naadam.co", "everlane": "everlane.com",
    "nililotan": "nililotan.com", "minnierose": "minnierose.com", "frame": "frame-store.com", "nakedcashmere": "nakedcashmere.com",
}
# Material / technology logos, saved to logos/tech/ and shown on the material tags.
TECH = {"goretex": "gore-tex.com", "primaloft": "primaloft.com", "recco": "recco.com", "polartec": "polartec.com"}
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "logos")
os.makedirs(OUT, exist_ok=True)

def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.status, r.headers.get("Content-Type", ""), r.read()

os.makedirs(os.path.join(OUT, "tech"), exist_ok=True)
jobs = [(k, d, os.path.join(OUT, k + ".png")) for k, d in DOMAINS.items()]
jobs += [(k, d, os.path.join(OUT, "tech", k + ".png")) for k, d in TECH.items()]
FORCE = "--force" in sys.argv  # without it, logos already saved are kept
for key, dom, dest in jobs:
    if os.path.exists(dest) and not FORCE:
        continue
    try:
        status, ctype, data = get(f"https://www.google.com/s2/favicons?domain={dom}&sz=128")
    except urllib.error.HTTPError as e:
        print(f"{key:18} no icon ({e.code})"); continue
    except Exception as e:
        print(f"{key:18} failed: {e}"); continue
    open(dest, "wb").write(data)
    print(f"{key:18} {len(data):6} bytes {ctype}")
