"""Projet courant : import, corrections, opérations de la Vérification et jeu de données
modifié servi aux analyses. Voir aussi `reglages.py` (préférences) et `lecture.py`."""
import hashlib
from difflib import SequenceMatcher
import json
import os
import shutil
import threading
import time
from pathlib import Path
from lecture import (
    lignes_total, reperer_excel,
    affichable,
    DEBUT_PROCHES, RE_UNITE, _cle, _compter_lignes, _jour_avant, lire_dates,
    _partiel, _pct_uniques,
    decrire, detecter_csv, feuilles_excel, lien_indice, lire, proposer_ordre,
    texte_vers_nombre, types_refuses, unite_dominante)
import reglages as prefs
from reglages import (
    DEFINITIONS, DOSSIER, EXTENSIONS, ErreurImport, FORMATS_DATE, FORMATS_HEURE, SEPARATEURS,
    TYPES, _pandas, canon, famille, graine, lire_config)

lim = prefs.limite


# ------------------------------------------------------------------- projet
def _lire_json(chemin, defaut=None):
    try:
        return json.loads(Path(chemin).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return defaut


def _ecrire_json(chemin, donnees):
    """Écrit à côté puis remplace : une lecture au même instant ne voit jamais un fichier à
    moitié écrit."""
    chemin = Path(chemin)
    provisoire = chemin.with_name(f"{chemin.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    provisoire.write_text(json.dumps(donnees, ensure_ascii=False, indent=1), encoding="utf-8")
    for essai in range(20):
        try:
            os.replace(provisoire, chemin)
            return
        except PermissionError:          # Windows : le fichier est en cours de lecture
            if essai == 19:
                raise
            time.sleep(0.05)


def _source():
    for ext in EXTENSIONS:
        p = DOSSIER / f"source{ext}"
        if p.exists():
            return p
    return None


def _pipeline(proj):
    r = proj["reglages"]
    etapes = [{"op": "load", "file": proj["fichier"], "format": proj["genre"], "sep": r["sep"],
               "decimal": r["decimal"], "encoding": r["encodage"], "header": r["entete"],
               "sheet": r.get("feuille")}]
    for orig, c in proj["colonnes"].items():
        if c.get("nom") and c["nom"] != orig:
            etapes.append({"op": "rename", "col": orig, "to": c["nom"]})
        if c.get("type"):
            etapes.append({"op": "retype", "col": c.get("nom") or orig, "to": c["type"]})
    return {"version": 1, "steps": etapes}


def _enregistrer(proj, resume):
    _ecrire_json(DOSSIER / "projet.json", proj)
    _ecrire_json(DOSSIER / "resume.json", resume)
    _ecrire_json(DOSSIER / "pipeline.json", _pipeline(proj))


def _analyser(source, genre, reg):
    taille = source.stat().st_size
    partiel = _partiel(taille)
    df = lire(source, genre, reg, nrows=lim('lignes_partiel') if partiel else None)
    total = None
    if partiel and genre == "csv":
        total = max(_compter_lignes(source) - (1 if reg["entete"] else 0), 0)
    elif not partiel:
        total = len(df)
    resume = decrire(df, total, partiel and total is not None and len(df) < total)
    marque = lignes_total(df)
    resume["totaux"] = [] if marque is None else \
        [int(i) + 1 for i in marque.to_numpy().nonzero()[0]]
    return resume


def _affichage(type_, dec_brut):
    """Décimales à afficher pour les valeurs d'une colonne : aucune pour une quantitative
    discrète ; pour une continue, celles du fichier (au moins une), limitées par le réglage."""
    if type_ not in ("quantitative continue", "coordonnée"):
        return {"dec": 0, "dec_tronque": False}
    limite = lire_config()["decimales_max"]
    return {"dec": max(1, min(dec_brut, limite)), "dec_tronque": dec_brut > limite}


def decimales_colonnes():
    """{nom: décimales à afficher} des colonnes numériques du jeu actuel."""
    return {c["nom"]: c["dec"] for c in colonnes_actives()}


def etat():
    """État du projet : le jeu de données et ses colonnes (avec corrections appliquées)."""
    proj, resume = _lire_json(DOSSIER / "projet.json"), _lire_json(DOSSIER / "resume.json")
    if not proj or not resume:
        return {"vide": True, "formats": sorted(EXTENSIONS)}
    colonnes, noms = [], {}
    actives = _operations_actives()
    retirees = {e["col"] for e in actives if e["op"] == "supprimer"} \
        | {e["avec"] for e in actives if e["op"] == "fusionner"}
    converties = {e["col"] for e in actives if e["op"] == "nombre"}
    remplacees = {e["col"] for e in actives if e["op"] == "remplacer"}
    forcer = lire_config()["forcer_types"]
    for c in resume["colonnes"]:
        corr = proj["colonnes"].get(c["orig"], {})
        nom = corr.get("nom") or c["orig"]
        type_ = canon(corr.get("type") or c["type_auto"])
        noms[c["orig"]] = nom
        if nom in converties:
            # la conversion en nombre est une opération du jeu modifié : la colonne devient
            # numérique, et son type reste modifiable comme celui de n'importe quelle colonne
            c = {**c, "numerique": True, "nombres": 1.0, "indice": ""}   # problème réglé
            if not corr.get("type"):
                type_ = "quantitative continue"
        if c["pourquoi"].endswith("% de valeurs différentes"):
            # phrase enregistrée à l'import, peut-être par une version qui arrondissait à 100
            part = c["uniques"] / max(resume["lignes"] - c["na"], 1)
            c = {**c, "pourquoi": f"{_pct_uniques(part)} % de valeurs différentes"}
        if nom in remplacees and c["indice"].startswith(DEBUT_PROCHES):
            c = {**c, "indice": ""}      # les écritures ont été regroupées : problème réglé
        valide = bool(c["indice"]) and (c["orig"] in resume.get("valides", []) or "type" in corr)
        refuses = {} if forcer else types_refuses(c, resume["lignes"], nom in converties)
        colonnes.append({**c, "nom": nom, "type": type_, "type_auto": canon(c["type_auto"]),
                         "refuses": refuses, "lien": lien_indice(c["indice"]),
                         "modifie": bool(corr), "ordre": corr.get("ordre"), "valide": valide,
                         "supprimee": nom in retirees,
                         **_affichage(type_, c.get("dec_brut", 0))})
    apercu = {"colonnes": [noms.get(n, n) for n in resume["apercu"]["colonnes"]],
              "origine": resume["apercu"]["colonnes"], "lignes": resume["apercu"]["lignes"]}
    a_verifier = sum(1 for c in colonnes if c["indice"] and not c["valide"]
                     and not c["supprimee"])
    # doublons ou lignes incomplètes retirés : combien de lignes les analyses utilisent vraiment
    gardees = None
    if any(e["op"] in ("doublons", "retirer_na", "retirer_atypiques") for e in actives) \
            and not resume["partiel"]:
        gardees = len(jeu()[0])
    return {"vide": False, "lignes_gardees": gardees, "types": TYPES, "definitions": DEFINITIONS,
            "fichier": proj["fichier"], "taille": proj["taille"],
            "format": proj["genre"], "reglages": proj["reglages"],
            "feuilles": proj.get("feuilles", []), "fusion": proj.get("fusion"),
            "lignes": resume["lignes"], "lignes_total": resume["lignes_total"],
            "partiel": resume["partiel"], "colonnes": colonnes, "apercu": apercu,
            "manquants": resume["manquants"], "a_verifier": a_verifier,
            "totaux": resume.get("totaux", [])}


def importer(temporaire, nom, extension):
    """Remplace le jeu de données du projet par le fichier reçu."""
    genre = EXTENSIONS[extension]
    nouveau = DOSSIER.with_name("projet.nouveau")
    shutil.rmtree(nouveau, ignore_errors=True)
    nouveau.mkdir(parents=True)
    source = nouveau / f"source{extension}"
    shutil.move(str(temporaire), source)
    try:
        feuilles = feuilles_excel(source) if genre == "excel" else []
        reg = detecter_csv(source) if genre == "csv" else \
            {"sep": ",", "decimal": ".", "encodage": "utf-8", "entete": True,
             "feuille": feuilles[0] if feuilles else None}
        if genre == "excel":
            reg["feuille"], reg["ligne_entete"] = reperer_excel(source)
        resume = _analyser(source, genre, reg)
        proj = {"fichier": Path(nom).name[:120], "taille": source.stat().st_size, "genre": genre,
                "reglages": reg, "feuilles": feuilles, "colonnes": {}}
        _ecrire_json(nouveau / "projet.json", proj)
        _ecrire_json(nouveau / "resume.json", resume)
        _ecrire_json(nouveau / "pipeline.json", _pipeline(proj))
    except Exception:
        shutil.rmtree(nouveau, ignore_errors=True)
        raise
    shutil.rmtree(DOSSIER, ignore_errors=True)
    nouveau.rename(DOSSIER)
    return etat()


def relire(nouveaux):
    """Relit le fichier avec d'autres réglages (séparateur, décimale, encodage, feuille…)."""
    proj, source = _lire_json(DOSSIER / "projet.json"), _source()
    if not proj or not source:
        raise ErreurImport("Aucun jeu de données n'est chargé.")
    reg = {**proj["reglages"]}
    if proj["genre"] == "excel" and nouveaux.get("feuille") not in (None, reg.get("feuille")) \
            and nouveaux.get("ligne_entete") in (None, reg.get("ligne_entete")):
        nouveaux = {**nouveaux,
                    "ligne_entete": reperer_excel(source, nouveaux["feuille"])[1]}
    ligne = nouveaux.get("ligne_entete")
    if ligne is not None and (not isinstance(ligne, int) or not 1 <= ligne <= 10000):
        raise ErreurImport("La ligne des noms de colonnes est un nombre à partir de 1.")
    for cle in ["sep", "decimal", "encodage", "entete", "feuille", "ligne_entete",
                "sans_total"]:
        if cle in nouveaux and nouveaux[cle] not in (None, "auto"):
            reg[cle] = nouveaux[cle]
    if nouveaux.get("sep") == "auto" or nouveaux.get("decimal") == "auto" \
            or nouveaux.get("encodage") == "auto":
        auto = detecter_csv(source) if proj["genre"] == "csv" else {}
        for cle in ["sep", "decimal", "encodage"]:
            if nouveaux.get(cle) == "auto" and cle in auto:
                reg[cle] = auto[cle]
    if reg["sep"] == "tab":
        reg["sep"] = "\t"
    resume = _analyser(source, proj["genre"], reg)
    proj["reglages"] = reg
    presents = {c["orig"] for c in resume["colonnes"]}
    proj["colonnes"] = {k: v for k, v in proj["colonnes"].items() if k in presents}
    _enregistrer(proj, resume)
    return etat()


def modifier_colonne(orig, type_=None, nom=None):
    proj, resume = _lire_json(DOSSIER / "projet.json"), _lire_json(DOSSIER / "resume.json")
    if not proj or not resume or orig not in {c["orig"] for c in resume["colonnes"]}:
        raise ErreurImport("Cette variable n'existe pas.")
    corr = proj["colonnes"].setdefault(orig, {})
    if type_ is not None:
        if type_ not in TYPES:
            raise ErreurImport("Type inconnu : choisis parmi " + ", ".join(TYPES) + ".")
        lu = next(c for c in resume["colonnes"] if c["orig"] == orig)
        nom_actuel = corr.get("nom") or orig
        convertie = any(e["op"] == "nombre" and e["col"] == nom_actuel
                        for e in _operations_actives())
        refus = {}
        if not lire_config()["forcer_types"] and type_ != canon(lu["type_auto"]):
            refus = types_refuses(lu, resume["lignes"], convertie)
        if type_ in refus:
            raise ErreurImport(
                f"« {corr.get('nom') or orig} » ne peut pas être « {type_} » : {refus[type_]} "
                "Si tu es sûr de toi, active « Forcer les types » dans les Paramètres.")
        corr["type"] = type_
    if nom is not None:
        nom = nom.strip()
        if not nom or len(nom) > 80:
            raise ErreurImport("Le nom d'une variable doit contenir de 1 à 80 caractères.")
        autres = {(proj["colonnes"].get(c["orig"], {}).get("nom") or c["orig"]).lower()
                  for c in resume["colonnes"] if c["orig"] != orig}
        if nom.lower() in autres:
            raise ErreurImport(f"Une autre variable s'appelle déjà « {nom} ».")
        ancien = corr.get("nom") or orig
        corr["nom"] = nom
        ops = lire_operations()
        for e in ops["etapes"]:
            e["col"] = nom if e["col"] == ancien else e["col"]
        _ecrire_json(OPERATIONS, ops)
        _renommer_normaux(ancien, nom)
    for c in resume["colonnes"]:
        if c["orig"] == orig:
            auto = c["type_auto"]
    if corr.get("type") == auto:
        corr.pop("type")
    if corr.get("nom") == orig:
        corr.pop("nom")
    if not corr:
        proj["colonnes"].pop(orig)
    _enregistrer(proj, resume)
    return etat()


def valider_colonne(orig):
    """Marque l'avertissement d'une colonne comme lu (n'influence aucun modèle)."""
    resume = _lire_json(DOSSIER / "resume.json")
    if not resume or orig not in {c["orig"] for c in resume["colonnes"]}:
        raise ErreurImport("Cette variable n'existe pas.")
    valides = set(resume.get("valides", [])) | {orig}
    resume["valides"] = sorted(valides)
    _ecrire_json(DOSSIER / "resume.json", resume)
    return etat()


# ------------------------------------------------- jeu modifié (Vérification, T41)
OPERATIONS = DOSSIER / "operations.json"
NORMAUX = DOSSIER / "normaux.json"


def lire_normaux():
    """Les points que l'utilisateur a jugés normaux : ils ne sont plus signalés comme à régler.
    Aucune donnée n'est modifiée ; les repères des pages d'analyse restent."""
    lus = _lire_json(NORMAUX) or {}
    return {"na": lus.get("na", []), "atyp": lus.get("atyp", []),
            "proches": lus.get("proches", []), "doublons": lus.get("doublons", 0)}


def _renommer_normaux(ancien, nom):
    """Un point jugé normal suit sa variable quand on la renomme."""
    if not NORMAUX.exists():
        return
    normaux = lire_normaux()
    for quoi in ("na", "atyp"):
        normaux[quoi] = sorted(nom if c == ancien else c for c in normaux[quoi])
    normaux["proches"] = sorted(" / ".join(nom if p == ancien else p for p in c.split(" / "))
                                for c in normaux["proches"])
    _ecrire_json(NORMAUX, normaux)


def marquer_normal(quoi, cle, normal):
    normaux = lire_normaux()
    if quoi == "doublons":
        # le nombre est retenu : de nouveaux doublons, apparus ensuite, seront signalés
        normaux["doublons"] = diagnostic()["doublons"]["n"] if normal else 0
    elif quoi in ("na", "atyp", "proches") and isinstance(cle, str) and cle:
        normaux[quoi] = sorted(set(normaux[quoi]) - {cle} | ({cle} if normal else set()))
    else:
        raise ErreurImport("Ce point ne peut pas être marqué comme normal.")
    _ecrire_json(NORMAUX, normaux)
METHODES_COMBLAGE = {"valeur": "valeur fixe", "mediane": "médiane", "moyenne": "moyenne",
                     "tirage": "tirage au hasard parmi les valeurs observées",
                     "frequente": "valeur la plus fréquente"}


def lire_operations():
    return _lire_json(OPERATIONS, {"actif": True, "etapes": []})


def _operations_actives():
    ops = lire_operations()
    return ops["etapes"] if ops["actif"] else []


def _etiq(v):
    """Écriture d'une valeur : 1.0 devient « 1 » ; une case vide devient None."""
    if v is None or v != v:
        return None
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


def _appliquer(df, types, e, pd):
    nom, op = e["col"], e["op"]
    if op == "doublons":
        utiles = [c for c in df.columns if types.get(c) != "identifiant"]
        return df.drop_duplicates(subset=utiles) if utiles else df
    if op == "supprimer":
        types.pop(nom, None)
        return df.drop(columns=[nom])
    if op == "nombre":
        lus = df[nom].astype("string").str.extract(RE_UNITE)[0]
        df[nom] = lus.map(texte_vers_nombre).astype(float)
        types[nom] = "numérique"
        return df
    if op == "echelle":
        df[nom] = df[nom].astype(float) * e["a"] + e["b"]
        return df
    if op in ("centrer", "standardiser"):
        x = df[nom].astype(float)
        df[nom] = x - x.mean() if op == "centrer" else (x - x.mean()) / x.std()
        return df
    if op == "fusionner":
        autre = e["avec"]
        haut, bas = (df[nom], df[autre]) if e.get("prime", "col") == "col" else (df[autre], df[nom])
        df[nom] = haut.combine_first(bas)
        types.pop(autre, None)
        return df.drop(columns=[autre])
    if op == "retirer_na":
        return df[df[nom].notna()]
    if op == "valider":
        return df                   # une validation ne change aucune donnée : elle se mémorise
    if op == "retirer_atypiques":
        bornes = _bornes(df[nom].dropna().astype(float))
        valeurs = df[nom]
        if bornes is None:
            return df
        return df[valeurs.isna() | valeurs.between(*bornes[:2])
                  | valeurs.round(6).isin(_validees(nom))]
    if op == "corriger":
        if e["ligne"] in df.index:
            df[nom] = df[nom].astype(float)      # une colonne d'entiers doit pouvoir recevoir 12,5
            df.loc[e["ligne"], nom] = e["valeur"]
        return df
    if op == "remplacer":
        table = e["table"]
        df[nom] = df[nom].map(lambda v: None if _etiq(v) is None
                              else table.get(_etiq(v), _etiq(v))).astype(object)
        types[nom] = "catégorielle"
        return df
    s, vides = df[nom], df[nom].isna()
    if e["methode"] == "valeur":
        df[nom] = s.fillna(e["valeur"])
        return df
    if vides.any() and (~vides).any():
        plein = s.dropna()
        if e["methode"] == "mediane":
            valeur = plein.median()
        elif e["methode"] == "moyenne":
            valeur = plein.mean()
        elif e["methode"] == "frequente":
            valeur = plein.mode().iloc[0]
        else:
            tirage = plein.sample(int(vides.sum()), replace=True, random_state=e["graine"])
            s = s.copy()
            s[vides] = tirage.to_numpy()
            df[nom] = s
            return df
        df[nom] = s.fillna(valeur)
    return df


def ordres_colonnes():
    """{nom: ordre des modalités} des ordinales écrites en texte dont l'ordre est connu, tant
    qu'une opération de la Vérification ne les a pas transformées."""
    proj, resume = _lire_json(DOSSIER / "projet.json"), _lire_json(DOSSIER / "resume.json")
    res = {}
    for c in (resume or {}).get("colonnes", []):
        corr = proj["colonnes"].get(c["orig"], {})
        type_ = canon(corr.get("type") or c["type_auto"])
        if type_ == "qualitative ordinale" and corr.get("ordre"):
            res[corr.get("nom") or c["orig"]] = corr["ordre"]
    for e in _operations_actives():
        res.pop(e["col"], None)
    return res


def colonnes_actives():
    """Colonnes décrites par `etat()` après les opérations (pour les écrans de modèles)."""
    cols = [dict(c) for c in etat()["colonnes"]]
    for e in _operations_actives():
        if e["op"] == "supprimer":
            cols = [c for c in cols if c["nom"] != e["col"]]
            continue
        if e["op"] == "fusionner":
            cols = [c for c in cols if c["nom"] != e["avec"]]
        for c in cols:
            if c["nom"] != e["col"]:
                continue
            if e["op"] == "nombre":
                c.update(numerique=True)
            elif e["op"] == "remplacer":
                c.update(type="qualitative nominale", numerique=False, ordre=None,
                         uniques=len(set(e["table"].values())))
            elif e["op"] == "fusionner":
                vides = int(jeu()[0][e["col"]].isna().sum())
                c.update(na=vides, na_pct=round(100 * vides / max(c.get("lignes") or 1, 1), 1))
            else:
                c.update(na=0, na_pct=0.0)
    return cols


def _diagnostic_fusion(df, types, a, b):
    """Ce que donnerait la fusion de deux colonnes : lignes complémentaires, conflits et
    avertissements (jamais bloquants : le choix reste à l'utilisateur)."""
    if a == b or a not in df.columns or b not in df.columns:
        raise ErreurImport("Choisis deux variables différentes.")
    if (types[a] == "numérique") != (types[b] == "numérique"):
        raise ErreurImport("On ne fusionne que deux variables du même genre : "
                           "deux nombres, ou deux "
                           "variables de texte ou de catégories.")
    sa, sb = df[a], df[b]
    va, vb = sa.notna(), sb.notna()
    deux = va & vb
    if types[a] == "numérique":
        diff = deux & ((sa.astype(float) - sb.astype(float)).abs() > 1e-9)
    else:
        diff = deux & (sa.map(_etiq) != sb.map(_etiq))
    avert = []
    seul_a, seul_b, aucune = int((va & ~vb).sum()), int((~va & vb).sum()), int((~va & ~vb).sum())
    if deux.sum() and not diff.any():
        avert.append(f"Les deux variables sont remplies sur {int(deux.sum())} ligne(s), toujours "
                     "avec la même valeur : rien n'est perdu.")
    if diff.any():
        avert.append(f"Les deux variables sont remplies sur {int(diff.sum())} ligne(s) avec des "
                     "valeurs différentes : une seule sera gardée, choisis laquelle prime.")
    if aucune:
        avert.append(f"{aucune} ligne(s) sont vides dans les deux variables : elles le restent.")
    ecart = None
    if types[a] == "numérique":
        x, y = sa.astype(float), sb.astype(float)
        ma, mb = x.dropna().median(), y.dropna().median()
        facteur = lim('fusion_facteur')
        if ma == ma and mb == mb and ma and mb and max(abs(ma / mb), abs(mb / ma)) > facteur:
            avert.append(f"Les valeurs typiques sont très différentes (médiane {ma:.4g} contre "
                         f"{mb:.4g}) : la conversion d'unité est-elle faite sur l'une des deux "
                         "(onglet « Échelle et unités ») ?")
        if diff.any():
            grand = _pandas().concat([x[diff].abs(), y[diff].abs()], axis=1).max(axis=1)
            rel = ((x[diff] - y[diff]).abs() / grand.where(grand > 0, 1e-12)).median()
            ecart = round(float(rel) * 100, 1)
            if ecart > lim('fusion_ecart_pct'):
                avert.append(f"Sur les lignes remplies des deux côtés, les valeurs diffèrent de "
                             f"{ecart:g} % en typique : le nettoyage est-il bien fait ?")
    exemples = [{"ligne": int(i), "a": _etiq(sa[i]), "b": _etiq(sb[i])}
                for i in diff[diff].index[:5]]
    return {"a": a, "b": b, "seul_a": seul_a, "seul_b": seul_b, "deux": int(deux.sum()),
            "conflits": int(diff.sum()), "aucune": aucune, "ecart_pct": ecart,
            "exemples": exemples, "avertissements": avert}


def diagnostic_fusion(a, b):
    df, types, _ = jeu(garder_lignes=True)
    return _diagnostic_fusion(df, types, a, b)


def valeurs_colonne(nom):
    """Valeurs distinctes d'une colonne du jeu actuel (pour les remplacer)."""
    df, _, _ = jeu()
    if nom not in df.columns:
        raise ErreurImport("Cette variable n'existe pas.")
    comptes = df[nom].map(_etiq).value_counts()
    if len(comptes) > lim('max_valeurs_remplacer'):
        raise ErreurImport(f"Cette variable a {len(comptes)} valeurs différentes : au-delà de "
                           f"{lim('max_valeurs_remplacer')}, remplacer les valeurs une à une "
                           "n'a pas de sens.")
    # « cle » : la valeur sans majuscules, accents ni espaces autour ; deux valeurs de même clé
    # sont probablement deux écritures d'une même modalité (Carnivore / carnivore)
    sortie = [{"valeur": v, "n": int(n), "cle": _cle(v)} for v, n in comptes.items()]
    _rapprocher_fautes(sortie)
    return sortie


def _rapprocher_fautes(valeurs):
    """Donne la clé d'une valeur bien plus fréquente à une écriture rare qui lui ressemble
    (faute de frappe : Triceratop, Tyrannnosaurus). Les valeurs avec chiffres sont laissées."""
    seuil = lim('proximite_ecriture_pct') / 100
    ancres = []     # valeurs de la plus fréquente à la plus rare : on se rattache à une ancre
    for v in valeurs:
        c = v["cle"]
        if len(c) < 6 or any(ch.isdigit() for ch in c):
            continue
        cible = next((a for a in ancres if a["n"] >= 3 * v["n"] and a["cle"] != c
                      and SequenceMatcher(None, a["cle"], c).ratio() >= seuil), None)
        if cible:
            v["cle"] = cible["cle"]
        else:
            ancres.append(v)


def _lire_valeur(texte, numerique, nom):
    """Valeur saisie : un nombre si la variable est quantitative, sinon un texte."""
    texte = str(texte if texte is not None else "").strip()
    if not texte:
        raise ErreurImport("Écris la valeur à utiliser.")
    if numerique:
        try:
            return float(texte.replace(",", ".").replace(" ", ""))
        except ValueError:
            raise ErreurImport(f"« {nom} » est une variable quantitative : écris un nombre.")
    if len(texte) > 200:
        raise ErreurImport("Une valeur doit contenir au plus 200 caractères.")
    return texte


def ajouter_operation(corps):
    """Ajoute une étape (supprimer, remplacer, combler, retirer des lignes, corriger une valeur)
    à la liste ; vérifie qu'elle a un sens."""
    attendu = corps.get("attendu")      # étapes vues par la page : garde-fou du double clic
    if attendu is not None and attendu != len(lire_operations()["etapes"]):
        raise ErreurImport("Une étape vient d'être appliquée : la page se met à jour. Vérifie le "
                           "résultat avant de recommencer, pour ne pas appliquer deux fois la "
                           "même chose.")
    df, types, _ = jeu(garder_lignes=True)
    nom, op = corps.get("col"), corps.get("op")
    if op == "doublons":
        if not doublons(df, types)["n"]:
            raise ErreurImport("Il n'y a aucune ligne en double.")
        ops = lire_operations()
        ops["etapes"].append({"op": "doublons", "col": "*"})
        _ecrire_json(OPERATIONS, ops)
        return lire_operations()
    if nom not in df.columns:
        raise ErreurImport("Cette variable n'existe pas (ou a déjà été supprimée).")
    etape = {"op": op, "col": nom}
    if op == "remplacer":
        table = corps.get("table")
        existantes = {v["valeur"] for v in valeurs_colonne(nom)}
        if not isinstance(table, dict) or set(table) - existantes:
            raise ErreurImport("Les valeurs à remplacer ne correspondent pas à la variable.")
        table = {str(a): str(b).strip() for a, b in table.items() if str(b).strip() != str(a)}
        if any(not b or len(b) > 60 for b in table.values()):
            raise ErreurImport("Une nouvelle valeur doit contenir de 1 à 60 caractères.")
        if not table:
            raise ErreurImport("Aucune valeur n'a changé.")
        etape["table"] = {a: table.get(a, a) for a in existantes}
    elif op == "combler":
        methode = corps.get("methode")
        autorisees = {"catégorielle": ("frequente", "tirage", "valeur"),
                      "numérique": ("mediane", "moyenne", "tirage", "valeur"),
                      "texte": ("valeur",)}.get(types[nom], ())
        if methode not in autorisees:
            raise ErreurImport("Cette méthode ne convient pas à une variable de ce type.")
        if not df[nom].isna().any():
            raise ErreurImport("Cette variable n'a aucune valeur manquante.")
        etape.update(methode=methode, graine=graine())
        if methode == "valeur":
            etape["valeur"] = _lire_valeur(corps.get("valeur"), types[nom] == "numérique", nom)
    elif op == "retirer_na":
        if not df[nom].isna().any():
            raise ErreurImport("Cette variable n'a aucune valeur manquante.")
    elif op == "retirer_atypiques":
        if types[nom] != "numérique" or not lignes_atypiques(nom, 1)["total"]:
            raise ErreurImport("Cette variable n'a aucune valeur atypique.")
    elif op == "valider":
        if types[nom] != "numérique":
            raise ErreurImport("On ne valide que les valeurs d'une variable quantitative.")
        actuelles = {round(l["valeur"], 6) for l in lignes_atypiques(nom, 10 ** 9)["lignes"]}
        demandees = corps.get("valeurs")
        valeurs = sorted(actuelles) if demandees is None else \
            sorted({round(_lire_valeur(v, True, nom), 6) for v in demandees})
        if not valeurs or not set(valeurs) <= actuelles:
            raise ErreurImport("Ces valeurs ne sont pas (ou plus) atypiques dans cette variable.")
        etape["valeurs"] = valeurs
    elif op == "corriger":
        ligne = corps.get("ligne")
        if types[nom] != "numérique":
            raise ErreurImport("On ne corrige à la main que les variables quantitatives.")
        if not isinstance(ligne, int) or ligne not in df.index or df.loc[ligne, nom] != \
                df.loc[ligne, nom]:
            raise ErreurImport("Cette ligne n'existe plus ou n'a pas de valeur dans cette "
                               "variable.")
        etape.update(ligne=ligne, ancienne=float(df.loc[ligne, nom]),
                     valeur=_lire_valeur(corps.get("valeur"), True, nom))
    elif op in ("echelle", "centrer", "standardiser"):
        if types[nom] != "numérique":
            raise ErreurImport("Seules les variables quantitatives peuvent changer d'échelle.")
        x = df[nom].astype(float).dropna()
        if op == "echelle":
            a = _lire_valeur(corps.get("a"), True, nom)
            b = _lire_valeur(corps.get("b", 0), True, nom)
            if not (a == a and b == b and abs(a) != float("inf") and abs(b) != float("inf")):
                raise ErreurImport("Écris des nombres ordinaires.")
            if a == 0:
                raise ErreurImport("Multiplier par 0 effacerait toutes les valeurs.")
            etape.update(a=a, b=b)
        elif len(x) < 2 or (op == "standardiser" and x.std() == 0):
            raise ErreurImport("Cette variable est constante (ou presque vide) : on ne peut pas "
                               "la centrer-réduire.")
    elif op == "nombre":
        part, unite = unite_dominante(df[nom]) if types[nom] in ("catégorielle", "texte") \
            else (0.0, "")
        if part < 0.8:
            if not corps.get("force"):
                raise ErreurImport("Cette variable ne ressemble pas à des nombres suivis d'une "
                                   "unité.")
            etape["force"] = True      # la confirmation est demandée par la page (pop-up)
        etape["unite"] = unite if part >= 0.8 else ""
    elif op == "fusionner":
        autre = corps.get("avec")
        d = _diagnostic_fusion(df, types, nom, autre)
        if d["conflits"] and corps.get("prime") not in ("col", "avec"):
            raise ErreurImport(f"Les deux variables sont remplies sur "
                               f"{d['conflits']} ligne(s) avec "
                               "des valeurs différentes : choisis laquelle prime.")
        etape.update(avec=autre, prime=corps.get("prime") if d["conflits"] else "col")
    elif op != "supprimer":
        raise ErreurImport("Opération inconnue.")
    ops = lire_operations()
    ops["etapes"].append(etape)
    _ecrire_json(OPERATIONS, ops)
    try:
        jeu()
    except Exception as e:      # filet de sécurité : une étape qui casse le jeu est annulée
        ops["etapes"].pop()
        _ecrire_json(OPERATIONS, ops)
        raise ErreurImport(f"Cette opération n'a pas pu être appliquée ({type(e).__name__}) : "
                           "rien n'a été modifié.")
    return lire_operations()


def retirer_operation(indice):
    ops = lire_operations()
    if not isinstance(indice, int) or not 0 <= indice < len(ops["etapes"]):
        raise ErreurImport("Cette étape n'existe plus.")
    ops["etapes"].pop(indice)
    _ecrire_json(OPERATIONS, ops)
    return lire_operations()


def activer_operations(actif):
    ops = lire_operations()
    ops["actif"] = bool(actif)
    _ecrire_json(OPERATIONS, ops)
    return ops


def _liens_manquants(df, types, pd):
    """Pour chaque variable à valeurs manquantes : les autres variables auxquelles son
    absence semble liée (test de Mann-Whitney pour un nombre, khi-deux pour une qualitative)."""
    from scipy import stats
    import numpy as np
    base = df.sample(20000, random_state=0) if len(df) > 20000 else df
    liens = {}
    for nom in base.columns:
        absent = base[nom].isna()
        if absent.sum() < 5 or (~absent).sum() < 5:
            continue
        trouves = []
        for autre in base.columns:
            t = types.get(autre)
            if autre == nom or t not in ("numérique", "catégorielle"):
                continue
            s = base[autre]
            if t == "numérique":
                a, b = s[absent].dropna(), s[~absent].dropna()
                if len(a) < 5 or len(b) < 5:
                    continue
                u = stats.mannwhitneyu(a, b)
                p, force = u.pvalue, abs(2 * u.statistic / (len(a) * len(b)) - 1)
                sens = "plus élevée" if a.median() > b.median() else "plus basse"
                texte = f"quand « {nom} » est vide, « {autre} » est en général {sens}"
            else:
                croise = pd.crosstab(s.map(_etiq).fillna("(vide)"), absent)
                if not 2 <= croise.shape[0] <= lim('max_modalites') or croise.shape[1] < 2:
                    continue
                chi = stats.chi2_contingency(croise)
                p = chi[1]
                force = float(np.sqrt(chi[0] / (croise.values.sum() * (min(croise.shape) - 1))))
                texte = f"les valeurs vides de « {nom} » ne sont pas réparties pareil " \
                        f"selon « {autre} »"
            if p < 0.01 and force >= 0.1:
                trouves.append({"avec": autre, "force": round(float(force), 2), "texte": texte})
        if trouves:
            liens[nom] = sorted(trouves, key=lambda x: -x["force"])[:3]
    return liens




def colonnes_proches(df):
    """Paires de colonnes qui ont la même valeur sur au moins 90 % des lignes (les cases vides
    des deux colonnes comptent comme identiques), de la plus ressemblante à la moins."""
    import numpy as np
    base = df.sample(5000, random_state=graine()) if len(df) > 5000 else df
    if len(base) < 5 or len(base.columns) > 150:
        return []
    textes = {c: base[c].astype(str).to_numpy() for c in base.columns}
    paires = []
    for i, a in enumerate(base.columns):
        for b in base.columns[i + 1:]:
            part = float(np.mean(textes[a] == textes[b]))
            if part >= (lim('similarite_min_pct') / 100) and base[a].nunique() > 1:
                paires.append({"a": a, "b": b, "pct": round(100 * part, 1)})
    return sorted(paires, key=lambda p: -p["pct"])[:20]


def doublons(df, types):
    """Lignes identiques à une ligne précédente (les identifiants sont ignorés : deux lignes qui ne
    diffèrent que par leur numéro sont des doublons)."""
    utiles = [c for c in df.columns if types.get(c) != "identifiant"]
    if not utiles:
        return {"n": 0, "exemples": [], "colonnes": []}
    marques = df.duplicated(subset=utiles, keep="first")
    ex = df[marques].head(5).apply(affichable).astype(object)
    return {"n": int(marques.sum()), "colonnes": list(df.columns),
            "exemples": [[None if v != v else str(v) for v in ligne]
                         for ligne in ex.values.tolist()]}


def _bornes(x):
    """(borne basse, borne haute, Q1, Q3, EIQ) de la règle de la boîte à moustaches pour la
    série `x` sans valeur manquante, ou None quand la règle n'a pas de sens (série courte)."""
    if len(x) < 8 or x.nunique() < 5:
        return None
    q1, q3 = x.quantile(0.25), x.quantile(0.75)
    eiq = q3 - q1
    if eiq <= 0:
        return None
    return q1 - 1.5 * eiq, q3 + 1.5 * eiq, q1, q3, eiq


def _validees(nom):
    """Valeurs atypiques de la variable que l'utilisateur a validées (« c'est bien réel »)."""
    return {v for e in lire_operations()["etapes"] if e["op"] == "valider" and e["col"] == nom
            for v in e["valeurs"]}


def atypiques(df, types):
    """Valeurs hors de [Q1 − 1,5 × EIQ ; Q3 + 1,5 × EIQ] pour chaque variable quantitative.
    C'est un signalement : une valeur atypique n'est pas forcément une erreur."""
    res = []
    for nom in df.columns:
        if types.get(nom) != "numérique":
            continue
        x = df[nom].dropna().astype(float)
        bornes = _bornes(x)
        if bornes is None:
            continue
        bas, haut, q1, q3, eiq = bornes
        hors = x[(x < bas) | (x > haut)]
        hors = hors[~hors.round(6).isin(_validees(nom))]
        if not len(hors):
            continue
        extremes = (hors[(hors < q1 - 3 * eiq) | (hors > q3 + 3 * eiq)]).shape[0]
        plus = hors.reindex(hors.sub(x.median()).abs().sort_values(ascending=False).index)
        res.append({"nom": nom, "dec": decimales_colonnes().get(nom, 1),
                    "n": int(len(hors)), "pct": round(100 * len(hors) / len(x), 1),
                    "bas": round(float(bas), 6), "haut": round(float(haut), 6),
                    "extremes": int(extremes),
                    "exemples": [round(float(v), 6) for v in plus.head(5)]})
    return sorted(res, key=lambda r: -r["pct"])


def lignes_atypiques(nom, limite=100):
    """Les lignes d'une variable dont la valeur est atypique, de la plus éloignée à la moins
    éloignée, avec leur numéro de ligne d'origine (pour les corriger à la main)."""
    df, types, _ = jeu(garder_lignes=True)
    if nom not in df.columns or types.get(nom) != "numérique":
        raise ErreurImport("Cette variable n'est pas une variable quantitative du jeu actuel.")
    x = df[nom].dropna().astype(float)
    bornes = _bornes(x)
    if bornes is None:
        raise ErreurImport("Cette variable n'a pas assez de valeurs différentes pour repérer des "
                           "valeurs atypiques.")
    hors = x[(x < bornes[0]) | (x > bornes[1])]
    hors = hors[~hors.round(6).isin(_validees(nom))]
    hors = hors.reindex(hors.sub(x.median()).abs().sort_values(ascending=False).index)
    return {"nom": nom, "total": int(len(hors)), "dec": decimales_colonnes().get(nom, 1),
            "bas": round(float(bornes[0]), 6), "haut": round(float(bornes[1]), 6),
            "lignes": [{"ligne": int(i), "valeur": round(float(v), 6)}
                       for i, v in hors.head(limite).items()]}


PHRASES_OPERATIONS = {"nombre": "converti en nombre", "echelle": "valeurs converties (échelle)",
                      "centrer": "valeurs centrées", "standardiser": "valeurs centrées-réduites",
                      "remplacer": "valeurs remplacées",
                      "fusionner": "fusionnée avec une autre variable",
                      "combler": "valeurs manquantes remplacées",
                      "retirer_na": "lignes sans valeur retirées",
                      "retirer_atypiques": "lignes atypiques retirées",
                      "valider": "valeurs atypiques validées",
                      "corriger": "valeur(s) corrigée(s) à la main"}


def comparaison():
    """Le jeu d'origine face au jeu modifié : lignes, colonnes, et ce qui a changé par colonne."""
    e = etat()
    if e["vide"]:
        raise ErreurImport("Aucun jeu de données n'est chargé : commence par l'Import.")
    df, types, _ = jeu()
    lignes = []
    par_colonne = {}
    for etape in _operations_actives():
        par_colonne.setdefault(etape["col"], []).append(PHRASES_OPERATIONS.get(etape["op"], ""))
    for c in e["colonnes"]:
        apres = df[c["nom"]] if c["nom"] in df.columns else None
        changes = []
        changes += [p for p in dict.fromkeys(par_colonne.get(c["nom"], [])) if p]
        if c["supprimee"]:
            changes.append("supprimée")
        if c["nom"] != c["orig"]:
            changes.append("renommée")
        if canon(c["type"]) != canon(c["type_auto"]):
            changes.append("type corrigé")
        lignes.append({"orig": c["orig"], "nom": c["nom"], "type_avant": c["type_auto"],
                       "type_apres": None if apres is None else c["type"],
                       "na_avant": c["na"], "na_apres": None if apres is None
                       else int(apres.isna().sum()), "changements": changes})
    return {"lignes_avant": e["lignes"], "lignes_apres": len(df),
            "colonnes_avant": len(e["colonnes"]), "colonnes_apres": len(df.columns),
            "colonnes": lignes, "partiel": e["partiel"]}


def corrections():
    """Ce que l'utilisateur a corrigé à l'Import (noms, types, ordres), en phrases, pour que
    aucune modification ne soit invisible."""
    proj, resume = _lire_json(DOSSIER / "projet.json"), _lire_json(DOSSIER / "resume.json")
    phrases = []
    for c in (resume or {}).get("colonnes", []):
        corr = proj["colonnes"].get(c["orig"], {})
        nom = corr.get("nom") or c["orig"]
        if corr.get("nom"):
            phrases.append(f"Variable « {c['orig']} » renommée « {nom} »")
        if corr.get("type"):
            phrases.append(f"« {nom} » : type {canon(c['type_auto'])} corrigé en "
                           f"{canon(corr['type'])}")
        if corr.get("ordre"):
            phrases.append(f"« {nom} » : ordre des modalités {' < '.join(corr['ordre'])}")
    return phrases


def _ordres_export():
    """{nom de colonne: ordre des modalités} pour les ordinales dont l'ordre a été fixé."""
    proj, resume = _lire_json(DOSSIER / "projet.json"), _lire_json(DOSSIER / "resume.json")
    return {(proj["colonnes"].get(c["orig"], {}).get("nom") or c["orig"]):
            proj["colonnes"][c["orig"]]["ordre"] for c in (resume or {}).get("colonnes", [])
            if proj["colonnes"].get(c["orig"], {}).get("ordre")}


def exporter(chemin):
    """Écrit le jeu de données actuel (corrections et opérations appliquées) en CSV, dans les
    formats choisis dans les paramètres. Les ordinales reviennent en texte : l'ordre est perdu."""
    df, _, partiel = jeu()
    if partiel:
        raise ErreurImport("Le fichier est très gros : DST n'en a lu qu'une partie, l'export "
                           "serait incomplet.")
    pd = _pandas()
    cfg = lire_config()
    for nom, ordre in _ordres_export().items():
        if nom in df.columns:
            df[nom] = df[nom].map(lambda r, o=ordre: o[int(r) - 1] if pd.notna(r) else r)
    for nom in df.columns:
        if pd.api.types.is_datetime64_any_dtype(df[nom]):
            valeurs = df[nom].dropna()
            heure = bool((valeurs != valeurs.dt.normalize()).any())
            fmt = FORMATS_DATE[cfg["format_date"]]
            if heure:
                h, avant = FORMATS_HEURE[cfg["format_heure"]]
                fmt = f"{h} {fmt}" if avant else f"{fmt} {h}"
            df[nom] = df[nom].dt.strftime(fmt)
    df = df.apply(affichable)
    df.to_csv(chemin, sep=SEPARATEURS[cfg["separateur"]], decimal=cfg["decimale"], index=False,
              encoding="utf-8-sig")


_CACHE_LIENS = {}   # empreinte du jeu -> liens entre valeurs manquantes (calcul de ~3 s)


def _forcables(df, types, deja):
    """Colonnes texte dont au moins la moitié des valeurs se lisent comme un nombre sans que DST
    les propose en conversion sûre : on peut les forcer en nombres (« Forcer les types »), les
    valeurs illisibles deviennent vides et sont comptées d'avance."""
    res = []
    for nom in df.columns:
        if types[nom] not in ("catégorielle", "texte") or nom in deja:
            continue
        valeurs = df[nom].dropna().astype(str)
        if valeurs.empty:
            continue
        essai = valeurs.head(300).str.extract(RE_UNITE)[0].map(texte_vers_nombre)
        if essai.notna().mean() < 0.5:
            continue
        lus = valeurs.str.extract(RE_UNITE)[0].map(texte_vers_nombre)
        perdues = valeurs[lus.isna()]
        res.append({"nom": nom, "total": int(len(valeurs)), "perdues": int(len(perdues)),
                    "exemples": [str(v) for v in perdues.drop_duplicates().head(3)]})
    return res


_DIAG = {}
_VERROU_DIAG = threading.Lock()


def diagnostic():
    """Le bilan de la Vérification, gardé en mémoire tant que le jeu, les opérations et les
    réglages ne changent pas (l'Accueil, l'Import et la Vérification le demandent ensemble)."""
    cle = (signature(), json.dumps(lire_config(), sort_keys=True, default=str),
           json.dumps(lire_operations(), sort_keys=True))
    with _VERROU_DIAG:
        if _DIAG.get("cle") != cle:
            _DIAG.update(cle=cle, val=_diagnostic())
        return {**_DIAG["val"], "normaux": lire_normaux()}


def _diagnostic():
    """Synthèse de la Vérification : valeurs manquantes par colonne et liens entre elles."""
    pd = _pandas()
    df, types, _ = jeu()
    cle = (signature(), lim('max_modalites'))
    if cle not in _CACHE_LIENS:
        _CACHE_LIENS.clear()
        _CACHE_LIENS[cle] = _liens_manquants(df, types, pd)
    liens = _CACHE_LIENS[cle]
    cols = []
    for nom in df.columns:
        na = int(df[nom].isna().sum())
        cols.append({"nom": nom, "type": types[nom], "na": na,
                     "dec": decimales_colonnes().get(nom, 1),
                     "na_pct": round(100 * na / len(df), 1) if len(df) else 0.0,
                     "uniques": int(df[nom].nunique()), "liens": liens.get(nom, [])})
        if types[nom] == "numérique" and df[nom].notna().any():
            x = df[nom].astype(float)
            cols[-1].update(moy=float(x.mean()), min=float(x.min()), max=float(x.max()),
                            ecart=float(x.std()) if x.notna().sum() > 1 else 0.0)
    coords = {c["nom"] for c in colonnes_actives() if c["type"] == "coordonnée"}
    convertibles = []
    for nom in df.columns:
        if types[nom] in ("catégorielle", "texte"):
            part, unite = unite_dominante(df[nom])
            if part >= 0.8:
                avant = df[nom].dropna().astype(str).head(3).tolist()
                apres = df[nom].dropna().astype(str).head(3).str.extract(RE_UNITE)[0] \
                    .map(texte_vers_nombre).tolist()
                convertibles.append({"nom": nom, "unite": unite,
                                     "exemples": list(zip(avant, apres))})
    deja = {c["nom"] for c in convertibles}
    return {"lignes": len(df), "incompletes": int(df.isna().any(axis=1).sum()),
            "colonnes": cols, "convertibles": convertibles,
            "forcables": _forcables(df, types, deja), "max_remplacer": lim('max_valeurs_remplacer'),
            "forcer_actif": lire_config()["forcer_types"], "operations": lire_operations(),
            "corrections": corrections(),
            "doublons": doublons(df, types),
            # une latitude très au sud n'est pas une valeur à corriger
            "atypiques": [a for a in atypiques(df, types) if a["nom"] not in coords],
            "dec_limite": lire_config()["decimales_max"],
            "dec_tronquees": [c["nom"] for c in colonnes_actives() if c["dec_tronque"]],
            "proches": colonnes_proches(df),
            "methodes": METHODES_COMBLAGE}


def modalites(orig):
    """Valeurs distinctes d'une colonne (avec effectifs), ordre enregistré et ordre proposé."""
    proj, resume, source = _lire_json(DOSSIER / "projet.json"), \
        _lire_json(DOSSIER / "resume.json"), _source()
    col = next((c for c in (resume or {}).get("colonnes", []) if c["orig"] == orig), None)
    if not proj or not col:
        raise ErreurImport("Cette variable n'existe pas.")
    df = lire(source, proj["genre"], proj["reglages"], nrows=lim('lignes_partiel'))
    comptes = df[orig].dropna().astype(str).str.strip().value_counts()
    if len(comptes) > lim('max_modalites'):
        raise ErreurImport(f"Cette variable a {len(comptes)} valeurs différentes : au-delà de "
                           f"{lim('max_modalites')}, ce n'est probablement pas une variable "
                           "ordinale.")
    valeurs = [str(v) for v in comptes.index]
    enreg = proj["colonnes"].get(orig, {}).get("ordre")
    ordre = [m for m in enreg if m in valeurs] + [v for v in valeurs if v not in (enreg or [])] \
        if enreg else None
    return {"col": orig, "modalites": [{"valeur": v, "n": int(comptes[v])} for v in valeurs],
            "ordre": ordre, "propose": proposer_ordre(valeurs)}


def enregistrer_ordre(orig, ordre):
    """Enregistre l'ordre (de la plus basse à la plus haute) ; None l'efface."""
    proj, resume = _lire_json(DOSSIER / "projet.json"), _lire_json(DOSSIER / "resume.json")
    if not proj or not resume or orig not in {c["orig"] for c in resume["colonnes"]}:
        raise ErreurImport("Cette variable n'existe pas.")
    corr = proj["colonnes"].setdefault(orig, {})
    if ordre is None:
        corr.pop("ordre", None)
        if not corr:
            proj["colonnes"].pop(orig)
    else:
        valeurs = {m["valeur"] for m in modalites(orig)["modalites"]}
        if not isinstance(ordre, list) or sorted(map(str, ordre)) != sorted(valeurs):
            raise ErreurImport("L'ordre doit contenir chaque valeur de la "
                               "variable, une seule fois.")
        corr["ordre"] = [str(m) for m in ordre]
    _enregistrer(proj, resume)
    return etat()


def supprimer():
    shutil.rmtree(DOSSIER, ignore_errors=True)
    return etat()


# ------------------------------------------------- accès pour les modèles
def signature():
    """Empreinte du jeu de données et de ses corrections : change si l'un des deux change."""
    proj, source = _lire_json(DOSSIER / "projet.json"), _source()
    if not proj or not source:
        return None
    contenu = json.dumps(proj, sort_keys=True, ensure_ascii=False) + str(source.stat().st_size) \
        + json.dumps(_operations_actives(), sort_keys=True, ensure_ascii=False)
    return hashlib.sha1(contenu.encode("utf-8")).hexdigest()[:12]


def jeu(garder_lignes=False):
    """Le jeu de données complet, avec les noms et les types corrigés par l'utilisateur,
    puis les opérations de la Vérification (jeu modifié, l'original n'est jamais touché).

    Avec `garder_lignes`, l'index du tableau reste le numéro de ligne d'origine (1, 2, 3…), pour
    repérer une ligne à corriger ; sinon il est renuméroté à partir de 0.

    Renvoie (tableau pandas, {colonne: type}, lecture partielle ?)."""
    pd = _pandas()
    proj, resume, source = _lire_json(DOSSIER / "projet.json"), \
        _lire_json(DOSSIER / "resume.json"), _source()
    if not proj or not resume or not source:
        raise ErreurImport("Aucun jeu de données n'est chargé : commence par l'Import.")
    partiel = bool(resume["partiel"])
    nrows = lim('lignes_partiel') if partiel else None
    df = lire(source, proj["genre"], proj["reglages"], nrows=nrows)
    renom, types, ordres = {}, {}, {}
    for c in resume["colonnes"]:
        corr = proj["colonnes"].get(c["orig"], {})
        nom = corr.get("nom") or c["orig"]
        renom[c["orig"]] = nom
        types[nom] = famille({"type": corr.get("type") or c["type_auto"],
                              "numerique": c.get("numerique", False), "ordre": corr.get("ordre")})
        if types[nom] == "numérique" and corr.get("ordre"):
            ordres[nom] = corr["ordre"]
    df = df.rename(columns=renom)
    df.index = pd.RangeIndex(1, len(df) + 1)
    actives = _operations_actives()
    converties = {e["col"] for e in actives if e["op"] == "nombre"}
    for nom, type_ in types.items():
        s = df[nom]
        if nom in converties:
            continue
        if nom in ordres:
            rang = {m: i + 1 for i, m in enumerate(ordres[nom])}
            df[nom] = s.where(s.isna(), s.astype(str).str.strip()).map(rang).astype(float)
        elif type_ == "numérique" and not pd.api.types.is_numeric_dtype(s):
            texte = s.astype(str).str.replace(r"\s", "", regex=True)
            texte = texte.str.replace(",", ".", regex=False)
            df[nom] = pd.to_numeric(texte, errors="coerce")
        elif type_ == "date" and not pd.api.types.is_datetime64_any_dtype(s):
            df[nom] = lire_dates(s, _jour_avant())
    for e in actives:
        if e["op"] == "doublons" or e["col"] in df.columns:
            df = _appliquer(df, types, e, pd)
    for nom in converties & set(types):
        corr = proj["colonnes"].get(next((o for o, n in renom.items() if n == nom), ""), {})
        if corr.get("type"):      # le type choisi par l'utilisateur reste prioritaire
            types[nom] = famille({"type": corr["type"], "numerique": True,
                                  "ordre": corr.get("ordre")})
    return (df if garder_lignes else df.reset_index(drop=True)), types, partiel
