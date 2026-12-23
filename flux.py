#!/usr/bin/env python3
"""Flux produits undartground.com -> Google Merchant Center + catalogue Meta.

Lit les fiches publiques du site (prix, stock, tailles, photos), complète avec
reglages/*.csv, et écrit public/google.xml, public/meta.csv, public/rapport.html.
En cas de doute (site en panne, page modifiée), le script s'arrête en erreur et
la version précédente du flux reste en ligne. Aucune dépendance à installer.
"""
import csv, html, itertools, os, re, sys, time, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from html.parser import HTMLParser
from xml.sax.saxutils import escape

SITE = os.environ.get("SITE", "https://www.undartground.com").rstrip("/")
LIMITE = int(os.environ.get("LIMITE") or 0)          # 0 = tout ; sinon essai sur N fiches
PAUSE = float(os.environ.get("PAUSE", "1"))          # secondes entre deux pages, par lecteur
MIN_FICHES = int(os.environ.get("MIN_FICHES", "500"))  # en dessous : anomalie, on ne publie pas
MAX_ERREURS = 0.05                                   # plus de 5 % de fiches illisibles : idem
ICI = os.path.dirname(os.path.abspath(__file__))
SORTIE = os.path.join(ICI, "public")

# Créations maison ou d'artistes : leurs codes en 3xx sont le plus souvent des
# codes de caisse, pas de vrais EAN. On ne les transmet pas.
SANS_EAN = {"UNDARTGROUND", "FIGURE DE POULPE", "OAI OF LIFE", "MELLE ROZE", "BATCH", "BABETH",
            "KOUNT DROCKULA", "COLORS IN THE CITY", "PIECH", "BRICK CITY", "YOUPI", "MAISON LANDOLFI",
            "LA CAGOLE", "CHINESEMAN", "ÉDITIONS B", "ART", "LE BAZAR MARSEILLAIS", "EOR GLASS STUDIO"}
PRIX = re.compile(r"^(\d[\d\s\u00a0\u202f]*,\d{2})\s*€$")
SUPPLEMENT = re.compile(r"\(\s*([+-])\s*(\d+(?:[.,]\d{1,2})?)\s*€\s*\)")
FIN = "tous les articles de la même catégorie"


def telecharger(url, essais=5, donnees=None):
    for n in range(essais):
        try:
            r = urllib.request.Request(url, data=donnees, headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36", "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8", "Accept-Language": "fr-FR,fr;q=0.9"})
            with urllib.request.urlopen(r, timeout=40) as rep:
                brut, cs = rep.read(), rep.headers.get_content_charset()
            if not cs:
                m = re.search(rb"charset=[\"']?([\w-]+)", brut[:3000])
                cs = m.group(1).decode() if m else "utf-8"
            return brut.decode(cs, "replace")
        except Exception:
            if n == essais - 1:
                raise
            time.sleep((10 if PAUSE else 0) * (n + 1))


def urls_fiches():
    """Toutes les fiches (…-xml-…-<id>.html) du sitemap français, une seule fois par id."""
    locs = lambda t: [html.unescape(u.strip()) for u in re.findall(r"<loc>\s*(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?\s*</loc>", t, re.S)]
    plans = [u for u in locs(telecharger(SITE + "/sitemap.xml")) if "language=en" not in u]
    fiches = {}
    for p in plans:
        for u in locs(telecharger(p)):
            m = re.search(r"-xml-[\d_]+-(\d+)\.html$", u)
            if m:
                fiches.setdefault(m.group(1), u.replace("http://", "https://", 1) if SITE.startswith("https") else u)
        time.sleep(PAUSE / 4)
    return fiches


class Page(HTMLParser):
    """Transforme la page en suite d'éléments : ('t', texte), ('h1',), ('a', lien), ('select', options)."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.flux, self.meta, self.muet = [], {}, 0
        self.sel = self.opt = None
        self.h1 = False

    def handle_starttag(self, tag, attrs):
        a = {k: v or "" for k, v in attrs}
        if tag in ("script", "style", "noscript"):
            self.muet += 1
        elif tag == "meta" and (a.get("property") or a.get("name")):
            self.meta[(a.get("property") or a["name"]).lower()] = a.get("content", "")
        elif tag == "h1":
            self.h1 = True
            self.flux.append(("h1", ""))
        elif tag == "a":
            self.flux.append(("a", a.get("href", "")))
        elif tag == "select":
            self.sel, self.nom_sel = [], a.get("name", "")
        elif tag == "option" and self.sel is not None:
            self._option()
            self.opt = [a.get("value", ""), "disabled" in a, ""]
        elif tag == "input" and a.get("type") == "radio" and a.get("name", "").startswith("id["):
            self.flux.append(("radio", a["name"]))
        elif tag in ("input", "button") and a.get("value"):
            self.flux.append(("t", a["value"].strip()))

    def _option(self):
        if self.opt is not None and self.sel is not None:
            self.sel.append((" ".join(self.opt[2].split()), self.opt[1], self.opt[0]))
        self.opt = None

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript"):
            self.muet = max(0, self.muet - 1)
        elif tag == "h1":
            self.h1 = False
        elif tag == "option":
            self._option()
        elif tag == "select" and self.sel is not None:
            self._option()
            self.flux.append(("select", (self.nom_sel, self.sel)))
            self.sel = None

    def handle_data(self, d):
        if self.muet:
            return
        if self.opt is not None:
            self.opt[2] += d
        elif d.strip():
            t = " ".join(d.split())
            if self.h1 and self.flux[-1][0] == "h1":
                self.flux[-1] = ("h1", (self.flux[-1][1] + " " + t).strip())
            else:
                self.flux.append(("t", t))


def nombre(s):
    return float(re.sub(r"[\s\u00a0\u202f]", "", s).replace(",", "."))


def disponible(texte):
    bas = texte.lower()
    oui = "en stock" in bas
    non = "indisponible" in bas or "rupture" in bas or "épuisé" in bas
    # Autres mentions possibles (« Expédition sous 2 jours ») : l'article reste achetable.
    if not oui and not non and re.search(r"ajouter au panier|exp[ée]di(tion|[ée]) sous|sous \d+ (jours?|semaines?|h)", bas):
        oui = True
    if oui == non:
        raise ValueError(("disponibilité ambiguë" if oui else "disponibilité introuvable") + " [" + bas[:160] + "]")
    return oui


def stock_option(pid, choix):
    """Stock d'une combinaison précise : la même lecture que fait la page quand on change de taille.
    choix = [(nom du champ, valeur), ...]. Aucune connexion, rien n'est ajouté au panier."""
    champs = urllib.parse.urlencode([("quantity", "1"), ("products_id", pid)] + choix)
    corps = urllib.parse.urlencode({"action": "updateStock", "data": champs}).encode()
    rep = telecharger(SITE + "/ajax.php?page=fa", donnees=corps)
    rep = re.sub(r"<script.*?</script>", " ", rep, flags=re.S | re.I)
    return disponible(" ".join(html.unescape(re.sub(r"<[^>]+>", " ", rep)).split()))


def combinaisons(p):
    """Combinaisons vendables au prix affiché. Chaque choix = (nom, texte, supplément, épuisé, champ, valeur)."""
    toutes = list(itertools.product(*[[(n, *v) for v in vs] for n, vs in p["options"]])) if p["options"] else []
    return toutes, [k for k in toutes if not sum(o[2] for o in k)]


def lire_stocks(p):
    """Complète p['stocks'] : {(valeurs choisies): True, False ou None si la lecture a échoué}."""
    p["stocks"] = {}
    gardees = combinaisons(p)[1]
    if len(gardees) > 60:
        return
    for k in gardees:
        cle = tuple(o[5] for o in k)
        time.sleep(PAUSE / 4)
        try:
            p["stocks"][cle] = stock_option(p["pid"], [(o[4], o[5]) for o in k])
        except Exception:
            p["stocks"][cle] = None


def lire_fiche(pid, url, source):
    p = Page()
    p.feed(source)
    p.close()
    f = p.flux
    # Zone produit : du H1 qui précède la référence jusqu'aux « articles de la même catégorie ».
    i_ref = next((i for i, e in enumerate(f) if e[0] == "t" and re.match(r"r[ée]f[ée]rence\b", e[1], re.I)), None)
    if i_ref is None:
        raise ValueError("référence introuvable")
    i_h1 = max((i for i, e in enumerate(f[:i_ref]) if e[0] == "h1" and e[1]), default=None)
    if i_h1 is None:
        raise ValueError("titre introuvable")
    fin = next((i for i, e in enumerate(f) if i > i_ref and e[0] == "t" and FIN in e[1].lower()), None)
    if fin is None:
        fin = next((i for i, e in enumerate(f) if i > i_ref and e[0] == "t" and "nos clients ont également" in e[1].lower()), len(f))
    zone = f[i_ref:fin]
    textes = [(i, e[1]) for i, e in enumerate(zone) if e[0] == "t"]

    ref = re.sub(r"^r[ée]f[ée]rence\s*:?\s*", "", zone[0][1], flags=re.I)
    if not ref and len(textes) > 1:
        ref = textes[1][1]
    ref = ref.strip().lstrip("-").strip()
    if not ref:
        raise ValueError("référence vide")

    # Le prix est avant « Quantité ». « 30,00 » et « € » peuvent être dans deux balises.
    i_q = next((i for i, t in textes if t.lower().startswith("quantité")), len(zone))
    avant = [t for i, t in textes if i < i_q]
    prix = []
    for j, t in enumerate(avant):
        m = PRIX.match(t) or (PRIX.match(t + avant[j + 1]) if j + 1 < len(avant) and avant[j + 1].startswith("€") else None)
        if m:
            prix.append(nombre(m.group(1)))
    prix = sorted(set(x for x in prix if x > 0))
    if not prix:
        raise ValueError("prix introuvable")
    if len(prix) > 2:
        raise ValueError("plusieurs prix : %s" % prix)

    i_avis = next((i for i, t in textes if t.lower() == "notes et avis"), len(zone))
    debut = i_q if i_q < len(zone) else 0
    bas = " | ".join(t for i, t in textes if debut <= i < i_avis).lower()
    oui = disponible(bas)

    options = []
    for i, e in enumerate(zone):
        if e[0] == "select":
            nom = next((t for j, t in reversed(textes) if j < i and len(t) > 2), "")
            vals = []
            for texte, inactif, valeur in e[1][1]:
                if not texte or re.match(r"(choisi|s[ée]lection|-+$)", texte, re.I):
                    continue
                m = SUPPLEMENT.search(texte)
                sup = (1 if m.group(1) == "+" else -1) * float(m.group(2).replace(",", ".")) if m else 0
                hs = inactif or bool(re.search(r"indisponible|épuis|rupture", texte, re.I))
                vals.append((SUPPLEMENT.sub("", texte).strip(), sup, hs, e[1][0], valeur))
            if vals:
                options.append((nom.strip(" *•:").lower(), vals))

    images = []
    for u in [p.meta.get("og:image", "")] + [e[1] for e in zone if e[0] == "a"]:
        if re.search(r"images/Image/[^?]+\.(jpe?g|png|webp|gif)$", u, re.I):
            u = urllib.parse.quote(urllib.parse.unquote(urllib.parse.urljoin(SITE + "/", u)), safe=":/")
            if u not in images:
                images.append(u)

    # Description complète : après l'onglet « Notes et avis », sinon l'accroche.
    corps = []
    k = next((n for n, (_, t) in enumerate(textes) if t.lower() == "notes et avis"), None)
    if k is not None:
        for _, t in textes[k + 1:]:
            if t.lower().startswith("retour en haut"):
                break
            corps.append(t)
    accroche = " ".join(p.meta.get("og:description", "").split())
    desc = " ".join(corps) or accroche

    fil = [e[1] for e in f[:i_h1] if e[0] == "t"]
    if "»" in "".join(fil):
        d = max(i for i, t in enumerate(fil) if t.startswith("Accueil"))
        fil = [t.strip("»«‹ ") for t in fil[d + 1:]]
        fil = [t for t in fil if len(t) > 1 and not t.lower().startswith("retour")]
    else:
        fil = []
    nom = f[i_h1][1]
    marque = next((re.sub(r"-m-\d+\.html$", "", e[1].rsplit("/", 1)[-1]).replace("-", " ").title()
                   for e in f[i_h1:fin] if e[0] == "a" and re.search(r"-m-\d+\.html$", e[1])), "")
    return dict(pid=pid, url=url, ref=ref, nom=nom, prix=prix[-1], promo=prix[0] if len(prix) == 2 else None,
                stock=oui, options=options, images=images, desc=desc,
                radios=any(e[0] == "radio" for e in zone), rubrique=" > ".join(t for t in fil if t.lower() != nom.lower()), marque=marque)


def ean_ok(e, marque):
    if not e.isdigit() or len(e) not in (8, 12, 13, 14):
        return False
    if sum(int(c) * (3 if i % 2 else 1) for i, c in enumerate(reversed(e))) % 10:
        return False
    e13 = e.zfill(13)
    if e13[0] == "2" or e13[:2] in ("02", "04", "05") or e13[:3] in ("381", "382", "384", "386", "388") or "391" <= e13[:3] <= "399":
        return False
    if e13 == "9780201379624":  # code d'exemple des générateurs de codes-barres
        return False
    return not (marque.upper() in SANS_EAN and e13[0] in "13")


def titre_lisible(t):
    if not t.isupper():
        return t
    petits = {"de", "du", "des", "la", "le", "les", "et", "a", "à", "en", "au", "aux", "sur", "x", "pour"}
    mots = t.lower().split()
    return " ".join(m if i and m in petits else m[:1].upper() + m[1:] for i, m in enumerate(mots))


def lire_csv(nom):
    with open(os.path.join(ICI, "reglages", nom), encoding="utf-8-sig", newline="") as f:
        tete = f.readline()
        f.seek(0)
        return list(csv.DictReader(f, delimiter=";" if ";" in tete else ","))


def articles(fiches):
    """Une fiche -> une ou plusieurs lignes de flux (une par taille). Renvoie (lignes, remarques)."""
    cat = {r["reference"]: r for r in lire_csv("catalogue.csv")}
    tex = {r["reference"]: r for r in lire_csv("textiles.csv")}
    exclu = {(r["type"].strip().lower(), r["valeur"].strip().upper()): r["raison"] for r in lire_csv("exclusions.csv")}
    eans = [r["ean"] for r in cat.values() if r["ean"]]
    doublons = {e for e in eans if eans.count(e) > 1}  # même code sur deux articles : non fiable
    vus, lignes, notes = {}, [], []
    note = lambda p, m: notes.append((p["ref"], p["nom"], p["url"], m))
    for p in fiches:
        c, t = cat.get(p["ref"], {}), tex.get(p["ref"], {})
        marque = c.get("marque") or p["marque"] or "UndARTground"
        raison = exclu.get(("reference", p["ref"].upper())) or exclu.get(("marque", marque.upper()))
        if raison:
            note(p, "Exclu : " + raison)
            continue
        if not p["images"]:
            note(p, "Non envoyé : aucune photo")
            continue
        ident = p["ref"][:40]
        if ident in vus:
            ident = ("%s-%s" % (ident, p["pid"]))[:46]
            note(p, "Référence en double sur le site")
        vus[ident] = 1

        # Plusieurs listes (taille, couleur…) : toutes les combinaisons.
        combis, gardees = combinaisons(p)
        if p["radios"]:
            note(p, "Options sous forme de boutons : stock et détail par option non lus")
        non_lus = sum(v is None for v in p["stocks"].values())
        if non_lus:
            note(p, "Stock non lu pour %d option(s) : envoyées comme indisponibles" % non_lus)
        if combis and not gardees:
            note(p, "Options payantes uniquement : prix de base envoyé, à vérifier")
        elif len(gardees) < len(combis):
            note(p, "Formats avec supplément non envoyés (le prix différerait de celui affiché)")
        if len(gardees) > 60:
            note(p, "Trop de combinaisons : article envoyé sans détail des options")
            gardees = []
        gardees = gardees or [()]

        taille_dispo = any("taille" in n or "pointure" in n for n, _ in p["options"])
        tablier = "tablier" in p["nom"].lower()
        rub = re.search(r"-xml-(\d+)", p["url"]).group(1)
        textile = bool(t) or (taille_dispo and (rub == "246" or bool(re.search(
            r"shirt|hoodie|pull|sweat|chauss|casquette|bonnet|bob\b|short|robe|veste|sandale", p["nom"], re.I))))
        if textile and not t.get("couleur") and not any("couleur" in n for n, _ in p["options"]):
            note(p, "Vêtement sans couleur : à compléter dans reglages/textiles.csv")
        nom_min = " %s " % p["nom"].lower()
        genre = t.get("genre") or ("female" if re.search(r"\bfemme\b", nom_min) else "male" if re.search(r"\bhomme\b", nom_min) else "unisex")
        age = t.get("age") or ("kids" if re.search(r"\b(kid|kids|enfant)\b", nom_min) else "adult")
        ean = c.get("ean", "")
        ean = ean if ean_ok(ean, marque) and ean not in doublons and len(gardees) == 1 else ""
        titre = titre_lisible(c.get("titre") or p["nom"])
        desc = p["desc"] or c.get("titre") or p["nom"]
        if not p["desc"]:
            note(p, "Description absente : le titre est utilisé à la place")
        for k in gardees:
            suffixe = "-".join(re.sub(r"[^A-Za-z0-9]+", "", o[1]) for o in k) if len(gardees) > 1 else ""
            l = {"id": (ident + ("-" + suffixe if suffixe else ""))[:50], "title": titre, "description": desc[:4900],
                 "link": p["url"], "image_link": p["images"][0], "additional_image_link": p["images"][1:11],
                 "availability": bool(p["stocks"].get(tuple(o[5] for o in k), False)) and not any(o[3] for o in k) if k else p["stock"], "price": p["prix"], "sale_price": p["promo"],
                 "brand": marque[:70], "condition": "new", "product_type": p["rubrique"], "gtin": ean,
                 "sans_identifiant": not ean and marque.upper() in SANS_EAN,
                 "item_group_id": ident if len(gardees) > 1 else "", "size": "", "pattern": "", "color": "", "gender": "", "age_group": "",
                 "google_product_category": "500044" if rub == "427" else "212" if rub == "246" and textile and not tablier else ""}
            for n, val, *_ in k:
                if "couleur" in n or "coloris" in n:
                    l["color"] = val
                elif re.search("taille|pointure|format|affiche|dimension", n):
                    l["size"] = val
                else:
                    l["pattern"] = val
                if len(gardees) > 1:
                    l["title"] += " - " + val
            if textile and not tablier:
                l["color"] = l["color"] or t.get("couleur", "")
                l["gender"], l["age_group"] = genre, age
            l["title"] = l["title"][:150]
            lignes.append(l)
    # Deux options au même nom court : on garantit des identifiants uniques.
    deja = set()
    for l in lignes:
        base, n = l["id"], 2
        while l["id"].lower() in deja:
            l["id"] = "%s_%d" % (base[:46], n)
            n += 1
        deja.add(l["id"].lower())
    return lignes, notes


euro = lambda v: "%.2f EUR" % v
propre = lambda s: re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]", "", str(s))


def ecrire(lignes, notes, erreurs):
    os.makedirs(SORTIE, exist_ok=True)
    with open(os.path.join(SORTIE, "google.xml"), "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0" xmlns:g="http://base.google.com/ns/1.0">\n<channel>\n'
                '<title>UndARTground</title>\n<link>%s</link>\n<description>Catalogue UndARTground</description>\n' % SITE)
        for l in lignes:
            d = dict(l, availability="in_stock" if l["availability"] else "out_of_stock", price=euro(l["price"]),
                     sale_price=euro(l["sale_price"]) if l["sale_price"] else "",
                     identifier_exists="no" if l["sans_identifiant"] else "")
            del d["sans_identifiant"]
            f.write("<item>")
            for k, v in d.items():
                for x in (v if isinstance(v, list) else [v]):
                    if x:
                        f.write("<g:%s>%s</g:%s>" % (k, escape(propre(x)), k))
            f.write("</item>\n")
        f.write("</channel>\n</rss>\n")
    cols = ["id", "title", "description", "availability", "condition", "price", "sale_price", "link", "image_link",
            "additional_image_link", "brand", "gtin", "item_group_id", "size", "pattern", "color", "gender", "age_group",
            "google_product_category", "product_type"]
    with open(os.path.join(SORTIE, "meta.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, cols, extrasaction="ignore")
        w.writeheader()
        for l in lignes:
            w.writerow({k: propre(v) for k, v in dict(
                l, availability="in stock" if l["availability"] else "out of stock", price=euro(l["price"]),
                sale_price=euro(l["sale_price"]) if l["sale_price"] else "",
                additional_image_link=",".join(l["additional_image_link"])).items()})
    dispo = sum(l["availability"] for l in lignes)
    webp = sum(l["image_link"].lower().endswith((".webp", ".gif")) for l in lignes)
    rang = "".join("<tr><td>%s</td><td><a href='%s'>%s</a></td><td>%s</td></tr>" % (
        escape(r), escape(u, {"'": "&#39;"}), escape(n), escape(m)) for r, n, u, m in sorted(
        [("", u, u, "Fiche illisible : " + e) for u, e in erreurs] + notes, key=lambda x: (x[3], x[0])))
    with open(os.path.join(SORTIE, "rapport.html"), "w", encoding="utf-8") as f:
        f.write("<!doctype html><html lang='fr'><meta charset='utf-8'><meta name='robots' content='noindex'>"
                "<meta name='viewport' content='width=device-width'><title>Rapport du flux</title><style>body{font:16px/1.5 system-ui;"
                "max-width:1000px;margin:2rem auto;padding:0 1rem}td,th{padding:.4rem;border-bottom:1px solid #ccc;text-align:left}"
                "</style><h1>Rapport du flux</h1><p>Généré le %s (UTC)%s</p><p><b>%d lignes</b> : %d en stock, %d indisponibles. "
                "%d fiches illisibles. %d lignes avec une photo principale WebP ou GIF, que Meta peut refuser.</p>"
                "<p><a href='google.xml'>google.xml</a> · <a href='meta.csv'>meta.csv</a></p><table><tr><th>Référence</th>"
                "<th>Article</th><th>Remarque</th></tr>%s</table></html>" % (
                    datetime.now(timezone.utc).strftime("%d/%m/%Y %H:%M"), " — ESSAI PARTIEL" if LIMITE else "",
                    len(lignes), dispo, len(lignes) - dispo, len(erreurs), webp, rang))
    return dispo


def deja_a_jour():
    """Pour le second passage de la journée : vrai si le flux en ligne a moins de 12 heures."""
    try:
        t = telecharger(os.environ["RAPPORT_EN_LIGNE"], essais=1)
        d = datetime.strptime(re.search(r"Généré le (\d\d/\d\d/\d{4} \d\d:\d\d)", t).group(1), "%d/%m/%Y %H:%M")
        return (datetime.now(timezone.utc).replace(tzinfo=None) - d).total_seconds() < 12 * 3600
    except Exception:
        return False


def main():
    if os.environ.get("SECOND_PASSAGE") == "oui" and deja_a_jour():
        print("Flux déjà à jour : rien à faire.")
        return
    try:
        fiches = urls_fiches()
    except Exception as e:
        sys.exit("ARRÊT : le site ne répond pas (%s). Flux précédent conservé." % e)
    print("%d fiches dans le sitemap" % len(fiches), flush=True)
    if not LIMITE and len(fiches) < MIN_FICHES:
        sys.exit("ARRÊT : seulement %d fiches trouvées. Flux précédent conservé." % len(fiches))
    travail = list(fiches.items())
    if LIMITE:
        travail = travail[::max(1, len(travail) // LIMITE)][:LIMITE]
    lues, erreurs, suite = [], [], [0]

    def une(x):
        if suite[0] >= 8:  # le site ne répond plus : on n'insiste pas
            return x[1], "non lue"
        time.sleep(PAUSE)
        try:
            p = lire_fiche(*x, telecharger(x[1]))
            lire_stocks(p)
            suite[0] = 0
            return p
        except Exception as e:
            suite[0] += 1
            print("Illisible :", str(e) or type(e).__name__, x[1], flush=True)
            return x[1], str(e) or type(e).__name__

    with ThreadPoolExecutor(1) as ex:
        for n, r in enumerate(ex.map(une, travail), 1):
            (lues if isinstance(r, dict) else erreurs).append(r)
            if n % 100 == 0:
                print("%d / %d" % (n, len(travail)), flush=True)
    if not travail or len(erreurs) > MAX_ERREURS * len(travail):
        sys.exit("ARRÊT : %d fiches illisibles sur %d. Flux précédent conservé." % (len(erreurs), len(travail)))
    stocks = [v for p in lues for v in p["stocks"].values()]
    ratés = sum(v is None for v in stocks)
    print("Stock lu pour %d tailles, couleurs ou formats (%d échecs)" % (len(stocks), ratés))
    if ratés > max(3, MAX_ERREURS * len(stocks)):
        sys.exit("ARRÊT : %d stocks par option illisibles sur %d. Flux précédent conservé." % (ratés, len(stocks)))
    lignes, notes = articles(lues)
    dispo = ecrire(lignes, notes, erreurs)
    if not dispo:
        sys.exit("ARRÊT : aucun article en stock, c'est anormal. Flux précédent conservé.")
    print("OK : %d lignes, %d en stock, %d remarques" % (len(lignes), dispo, len(notes)))
    if LIMITE:  # essai : tout afficher dans le journal, pour contrôle
        for l in lignes:
            print("LIGNE", " | ".join(str(x) for x in (
                l["id"], l["title"], "en stock" if l["availability"] else "indisponible", l["price"], l["sale_price"],
                l["brand"], l["gtin"], l["size"], l["pattern"], l["color"], l["product_type"], l["link"],
                l["image_link"], len(l["additional_image_link"]), l["description"][:90])))
        for n in notes:
            print("NOTE", n[0], "|", n[3])


if __name__ == "__main__":
    main()
