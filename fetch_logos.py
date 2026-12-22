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
    # Cashmere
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
