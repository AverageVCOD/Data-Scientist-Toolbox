"""Ajouter un jeu de données à celui du projet : empilement, jointure USING ou jointure ON.

Le fichier reçu est d'abord mis de côté (`preparer`) : DST propose le mode qui convient, montre
ce que donnerait chaque choix (`apercu`, avec des avertissements non bloquants), puis l'applique
(`appliquer`) ou l'abandonne (`annuler`)."""
import itertools
import shutil
from difflib import SequenceMatcher
from pathlib import Path

import reglages as prefs
from donnees import (_analyser, _appliquer, _ecrire_json, _lire_json, _pipeline, _source, etat,
                     lire_operations)
from lecture import _partiel, detecter_csv, feuilles_excel, lire, reperer_excel
from reglages import DOSSIER, EXTENSIONS, ErreurImport, _pandas

lim = prefs.limite
ATTENTE = DOSSIER.with_name("ajout_attente")
_MEMO = {}          # jeux lus en entier, pour ne pas relire les fichiers à chaque aperçu
SUFFIXES = ("_base", "_ajout")


# ------------------------------------------------------------------ lecture
def _lire_complet(source, genre, reg, libelle):
    """Lit un fichier en entier (la fusion ne travaille pas sur un échantillon)."""
    if _partiel(source.stat().st_size):
        raise ErreurImport(f"« {libelle} » est trop volumineux pour être fusionné ici "
                           "(la fusion lit les fichiers en entier).")
    return lire(source, genre, reg)


def _nom_source(colonnes):
    nom = "source"
    while nom in colonnes:
        nom += "_fichier"
    return nom


def _meta():
    return _lire_json(ATTENTE / "meta.json")


def _charger():
    """(projet, jeu actuel, jeu à ajouter, méta) ; erreur claire s'il n'y a rien en attente."""
    proj, source, meta = _lire_json(DOSSIER / "projet.json"), _source(), _meta()
    if not proj or not source:
        raise ErreurImport("Importe d'abord un premier fichier : on ne peut ajouter un jeu de "
                           "données qu'à un jeu existant.")
    if not meta:
        raise ErreurImport("Aucun fichier n'est en attente : choisis de nouveau le fichier à "
                           "ajouter.")
    cle = (str(source), source.stat().st_mtime_ns, meta["nom"], meta["taille"])
    if _MEMO.get("cle") != cle:
        avant = _lire_complet(source, proj["genre"], proj["reglages"], proj["fichier"])
        fichier = ATTENTE / meta["fichier"]
        apres = _lire_complet(fichier, meta["genre"], meta["reg"], meta["nom"])
        _MEMO.clear()
        _MEMO.update(cle=cle, avant=avant, apres=apres)
    return proj, _MEMO["avant"].copy(), _MEMO["apres"].copy(), meta


def annuler():
    shutil.rmtree(ATTENTE, ignore_errors=True)
    _MEMO.clear()
    return {"ok": True}


# ------------------------------------------------------------------ clés
def _valeur_cle(v, pd):
    """Texte comparable d'une valeur de clé : 12 et 12.0 se valent, les vides n'existent pas."""
    if v is None or pd.isna(v):
        return None
    if isinstance(v, (int, float)) and float(v).is_integer():
        return str(int(v))
    return str(v)


def _textes(serie, pd):
    return serie.map(lambda v: _valeur_cle(v, pd))


def _numerique(serie, pd):
    return pd.api.types.is_numeric_dtype(serie)


def _recouvrement(a, b):
    """Part des valeurs de la plus petite liste qui se retrouvent dans l'autre."""
    a, b = set(a.dropna()), set(b.dropna())
    return len(a & b) / min(len(a), len(b)) if a and b else 0.0


def _unicite(t):
    t = t.dropna()
    return t.nunique() / len(t) if len(t) else 0.0


def _meilleure_cle(avant, apres, candidates, pd):
    notes = []
    for c in candidates:
        ta, tb = _textes(avant[c], pd), _textes(apres[c], pd)
        notes.append((_recouvrement(ta, tb) * max(_unicite(ta), _unicite(tb)), c))
    return max(notes)[1] if notes else None


def _meilleur_couple(avant, apres, pd):
    """Deux colonnes de noms différents dont les valeurs se recouvrent le plus (jointure ON)."""
    def candidates(df):     # colonnes plutôt remplies et aux valeurs plutôt uniques
        return [c for c in df.columns if df[c].notna().mean() > .5
                and _unicite(_textes(df[c], pd)) > .5][:60]
    ca, cb = candidates(avant), candidates(apres)
    meilleur, note = (None, None), 0.2
    for a, b in itertools.product(ca, cb):
        if _numerique(avant[a], pd) != _numerique(apres[b], pd):
            continue
        r = _recouvrement(_textes(avant[a], pd), _textes(apres[b], pd))
        if r > note:
            meilleur, note = (a, b), r
    return meilleur


def _cles_propres(proj, avant, pd):
    """Le jeu actuel avec les valeurs nettoyées dans la Vérification (regroupements et
    corrections à la main) : c'est sur elles que la jointure compare les clés. Le fichier gardé
    reste brut, les étapes sont rejouées dessus après la jointure."""
    ops = lire_operations()
    if not ops["actif"]:
        return avant
    propre = avant.copy()
    for orig in avant.columns:
        nom = proj["colonnes"].get(orig, {}).get("nom") or orig
        etapes = [e for e in ops["etapes"]
                  if e["col"] == nom and e["op"] in ("remplacer", "corriger")]
        if not etapes:
            continue
        seule = pd.DataFrame({nom: avant[orig]})
        seule.index = pd.RangeIndex(1, len(seule) + 1)
        for e in etapes:
            try:
                seule = _appliquer(seule, {}, e, pd)
            except (TypeError, ValueError):
                continue            # valeur encore écrite en texte : la clé reste telle quelle
        propre[orig] = seule[nom].to_numpy()
    return propre


# ------------------------------------------------------------------ proposition
def preparer(temporaire, nom, extension):
    """Met le fichier de côté et propose le mode d'ajout (empiler, jointure USING ou ON)."""
    proj, source = _lire_json(DOSSIER / "projet.json"), _source()
    if not proj or not source:
        raise ErreurImport("Importe d'abord un premier fichier : on ne peut ajouter un jeu de "
                           "données qu'à un jeu existant.")
    pd = _pandas()
    genre = EXTENSIONS[extension]
    annuler()
    ATTENTE.mkdir(parents=True)
    fichier = "ajout" + extension
    shutil.move(str(temporaire), ATTENTE / fichier)
    try:
        feuilles = feuilles_excel(ATTENTE / fichier) if genre == "excel" else []
        reg = detecter_csv(ATTENTE / fichier) if genre == "csv" else \
            {"sep": ",", "decimal": ".", "encodage": "utf-8", "entete": True,
             "feuille": feuilles[0] if feuilles else None}
        if genre == "excel":
            reg["feuille"], reg["ligne_entete"] = reperer_excel(ATTENTE / fichier)
        nom = Path(nom).name[:120]
        taille = (ATTENTE / fichier).stat().st_size
        _ecrire_json(ATTENTE / "meta.json", {"nom": nom, "fichier": fichier, "genre": genre,
                                             "reg": reg, "taille": taille})
        proj, avant, apres, _ = _charger()
    except Exception:
        annuler()
        raise
    col = (proj.get("fusion") or {}).get("colonne")
    base = [c for c in avant.columns if c != col]
    communes = [c for c in base if c in apres.columns]
    part = len(communes) / max(1, min(len(base), len(apres.columns)))
    seuil = lim('empilement_min_pct') / 100
    options = {"mode": "empiler", "garder": "left"}
    if part >= seuil:
        pass
    elif communes:
        options.update(mode="using", cles=[_meilleure_cle(avant, apres, communes, pd)])
    else:
        a, b = _meilleur_couple(avant, apres, pd)
        options.update(mode="on", gauche=a, droite=b)
    return {"proposition": {
        "nom": nom, "avant": {"nom": proj["fichier"], "lignes": len(avant),
                              "colonnes": base},
        "apres": {"nom": nom, "lignes": len(apres), "colonnes": list(apres.columns)},
        "communes": communes, "part_commune": round(100 * part), "seuil": round(100 * seuil),
        "propose": options, "apercu": _apercu_sur(options, proj, avant, apres, nom, pd)}}


# ------------------------------------------------------------------ assemblage
def _empiler(proj, avant, apres, nom, pd):
    avant_nom = Path(proj["fichier"]).name
    col = (proj.get("fusion") or {}).get("colonne") or \
        _nom_source(set(avant.columns) | set(apres.columns))
    if col not in avant.columns:
        avant[col] = avant_nom
    apres[col] = nom
    absentes_apres = [c for c in avant.columns if c not in apres.columns]
    absentes_avant = [c for c in apres.columns if c not in avant.columns]
    fusion = pd.concat([avant, apres], ignore_index=True, sort=False)
    avert = []
    for c in avant.columns:
        if c in apres.columns and c != col and _numerique(avant[c], pd) != _numerique(apres[c], pd):
            avert.append(f"« {c} » est un nombre dans un fichier et du texte dans l'autre : "
                         "la colonne empilée sera du texte. Vérifie les valeurs.")
    for a, b in itertools.product(absentes_apres, absentes_avant):
        if SequenceMatcher(None, a.lower(), b.lower()).ratio() >= 0.75:
            avert.append(f"« {a} » (jeu actuel) et « {b} » (fichier ajouté) se ressemblent mais "
                         "n'ont pas le même nom : elles restent séparées. Après l'ajout, "
                         "« Fusionner deux variables » (Vérification et nettoyage) les réunit.")
    info = {"mode": "empiler", "colonne": col, "lignes": [len(avant), len(apres)],
            "absentes_nouveau": absentes_apres, "absentes_ancien": absentes_avant}
    return fusion, info, avert


def _jointure(options, avant, apres, pd, propre=None):
    """`propre` : le jeu actuel avec les clés nettoyées (sinon on compare les valeurs brutes)."""
    propre = avant if propre is None else propre
    mode, garder = options["mode"], options.get("garder", "left")
    if garder not in ("inner", "outer", "left", "right"):
        raise ErreurImport("Choisis de garder ou non les lignes sans correspondance.")
    if mode == "using":
        kg = kd = list(options.get("cles") or [])
    else:
        kg, kd = [options.get("gauche")], [options.get("droite")]
    if not kg or not kg[0] or not kd[0]:
        raise ErreurImport("Choisis la ou les variables sur lesquelles joindre les deux jeux.")
    for c in kg:
        if c not in avant.columns:
            raise ErreurImport(f"La variable « {c} » n'existe pas dans le jeu actuel.")
    for c in kd:
        if c not in apres.columns:
            raise ErreurImport(f"La variable « {c} » n'existe pas dans le fichier ajouté.")
    avert = []
    for g, d in zip(kg, kd):
        if _numerique(avant[g], pd) != _numerique(apres[d], pd):
            avert.append(f"« {g} » et « {d} » n'ont pas le même type (nombre d'un côté, texte de "
                         "l'autre) : DST les compare comme du texte (12 et 12,0 se valent).")
    ta = pd.concat([_textes(propre[g], pd).rename(i) for i, g in enumerate(kg)], axis=1)
    tb = pd.concat([_textes(apres[d], pd).rename(i) for i, d in enumerate(kd)], axis=1)
    vide_a, vide_b = ta.isna().any(axis=1), tb.isna().any(axis=1)
    # une clé vide ne s'associe à rien : elle reçoit une valeur unique
    cle_a = ta.fillna("").agg("\x1f".join, axis=1)
    cle_a = cle_a.where(~vide_a, ["\x00A%d" % i for i in range(len(ta))])
    cle_b = tb.fillna("").agg("\x1f".join, axis=1)
    cle_b = cle_b.where(~vide_b, ["\x00B%d" % i for i in range(len(tb))])
    if vide_a.any() or vide_b.any():
        avert.append(f"{int(vide_a.sum())} ligne(s) du jeu actuel et {int(vide_b.sum())} du "
                     "fichier ajouté n'ont pas de valeur pour la clé : elles ne sont jamais "
                     "associées.")
    ens_a, ens_b = set(cle_a[~vide_a]), set(cle_b[~vide_b])
    hors_a, hors_b = int((~cle_a.isin(ens_b)).sum()), int((~cle_b.isin(ens_a)).sum())
    dup_a = bool(cle_a[~vide_a].duplicated().any())
    dup_b = bool(cle_b[~vide_b].duplicated().any())
    A, B = avant.copy(), apres.copy()
    A["__cle"], B["__cle"] = cle_a.values, cle_b.values
    sf = SUFFIXES
    fusion = A.merge(B, on="__cle", how=garder, suffixes=sf).drop(columns="__cle")
    if mode == "using":     # la clé n'apparaît qu'une fois : les valeurs de l'un complètent l'autre
        for c in kg:
            if c + sf[0] in fusion.columns and c + sf[1] in fusion.columns:
                fusion[c + sf[0]] = fusion[c + sf[0]].combine_first(fusion[c + sf[1]])
                fusion = fusion.drop(columns=c + sf[1]).rename(columns={c + sf[0]: c})
    # clés qui ne se recoupent pas, sans correspondance texte exacte mais proches (casse, espaces)
    norm = lambda s: {x.strip().casefold() for x in s if x}      # noqa: E731
    proches = len({x.strip().casefold() for x in cle_a[~vide_a] if x not in ens_b}
                  & norm(ens_b))
    if proches:
        avert.append(f"{proches} valeur(s) de la clé ne correspondent qu'en ignorant majuscules, "
                     "espaces ou accents : nettoie d'abord les deux jeux (Vérification et "
                     "nettoyage, « Regrouper les écritures proches »), sinon elles ne seront "
                     "pas jointes.")
    total_a, total_b = max(len(avant), 1), max(len(apres), 1)
    if garder == "inner" and (hors_a / total_a > .2 or hors_b / total_b > .2):
        avert.append(f"Jointure interne : {hors_a} ligne(s) du jeu actuel et {hors_b} du fichier "
                     "ajouté n'ont pas de correspondance et seront perdues. Choisis de garder "
                     "aussi ces lignes si ce n'est pas voulu.")
    if garder == "left" and hors_b / total_b > .2:
        avert.append(f"{hors_b} ligne(s) du fichier ajouté n'ont pas de correspondance : elles "
                     "ne sont pas reprises.")
    if dup_a and dup_b:
        avert.append("La clé se répète dans les deux jeux : chaque ligne est associée à toutes "
                     f"celles de l'autre jeu qui ont la même clé. Le résultat compte "
                     f"{len(fusion)} lignes (jeu actuel : {len(avant)}, fichier ajouté : "
                     f"{len(apres)}).")
    fois = cle_a[~vide_a].map(cle_b[~vide_b].value_counts()).fillna(0)
    repetees = int((fois > 1).sum())
    if repetees and not (dup_a and dup_b):
        avert.append(f"{repetees} ligne(s) du jeu actuel ont plusieurs correspondances : elles "
                     f"sont répétées (jusqu'à {int(fois.max())} fois). Une variable qui ne se "
                     "répétait pas, comme un identifiant, se répétera dans le résultat.")
    if not len(fusion):
        avert.append("Aucune ligne n'a de correspondance : la jointure donnerait un jeu vide.")
    elif not (cle_a[~vide_a].isin(ens_b)).any():
        avert.append("Aucune clé du jeu actuel ne se retrouve dans le fichier ajouté.")
    relation = ("N-N" if dup_a and dup_b else "N-1" if dup_a else "1-N" if dup_b else "1-1")
    info = {"mode": mode, "cles": kg if mode == "using" else None,
            "gauche": kg[0] if mode == "on" else None, "droite": kd[0] if mode == "on" else None,
            "garder": garder, "lignes": [len(avant), len(apres)], "relation": relation,
            "hors_jeu_actuel": hors_a, "hors_fichier_ajoute": hors_b}
    return fusion, info, avert


def _assembler(options, proj, avant, apres, nom, pd):
    mode = options.get("mode")
    if mode == "empiler":
        return _empiler(proj, avant, apres, nom, pd)
    if mode in ("using", "on"):
        return _jointure(options, avant, apres, pd, _cles_propres(proj, avant, pd))
    raise ErreurImport("Choisis comment ajouter ce fichier : empiler, ou joindre.")


def _apercu_sur(options, proj, avant, apres, nom, pd):
    try:
        fusion, info, avert = _assembler(options or {}, proj, avant, apres, nom, pd)
    except ErreurImport as e:       # choix incomplet : pas de chiffres, mais l'explication
        return {"lignes": None, "colonnes": None, "info": {}, "avertissements": [str(e)]}
    return {"lignes": len(fusion), "colonnes": len(fusion.columns), "info": info,
            "avertissements": avert}


def apercu(options):
    """Ce que donnerait le choix actuel, sans rien changer."""
    proj, avant, apres, meta = _charger()
    return _apercu_sur(options, proj, avant, apres, meta["nom"], _pandas())


def _suivre_les_etapes(etapes, renommees, lignes):
    """Les étapes de la Vérification après une jointure : nouveaux noms de colonnes, et nouveaux
    numéros de ligne pour les valeurs corrigées à la main (une ligne répétée l'est autant de fois,
    une ligne perdue n'a plus de correction)."""
    res = []
    for e in etapes:
        e = {**e, **{k: renommees[e[k]] for k in ("col", "avec") if e.get(k) in renommees}}
        if e["op"] != "corriger" or lignes is None:
            res.append(e)
        else:
            res += [{**e, "ligne": i} for i, ancienne in enumerate(lignes, 1)
                    if ancienne == e["ligne"]]
    return res


def appliquer(options):
    pd = _pandas()
    proj, avant, apres, meta = _charger()
    nom = meta["nom"]
    jointure = (options or {}).get("mode") in ("using", "on")
    if jointure:            # pour retrouver les lignes corrigées à la main après l'assemblage
        avant["__ligne"] = range(1, len(avant) + 1)
    colonnes_avant = [c for c in avant.columns if c != "__ligne"]
    fusion, info, avert = _assembler(options or {}, proj, avant, apres, nom, pd)
    if not len(fusion):
        raise ErreurImport("Le résultat serait vide : change la clé ou garde les lignes sans "
                           "correspondance.")
    lignes = None
    if jointure:
        lignes = [None if pd.isna(x) else int(x) for x in fusion.pop("__ligne")]
    fusion = fusion.convert_dtypes(convert_string=False)   # 9 et non 9.0 s'il y a des vides
    # les colonnes de même nom reçoivent « _base » : types, noms et étapes les suivent
    base = {c: c + SUFFIXES[0] for c in colonnes_avant
            if c not in fusion.columns and c + SUFFIXES[0] in fusion.columns}
    renommees = {a: b for a, b in base.items() if not proj["colonnes"].get(a, {}).get("nom")}
    corrections = {base.get(k, k): v for k, v in proj["colonnes"].items()
                   if base.get(k, k) in fusion.columns}
    valides = (_lire_json(DOSSIER / "resume.json") or {}).get("valides", [])
    avant_nom = Path(proj["fichier"]).name
    nouveau = DOSSIER.with_name("projet.nouveau")
    shutil.rmtree(nouveau, ignore_errors=True)
    nouveau.mkdir(parents=True)
    try:
        fusion.to_csv(nouveau / "source.csv", sep=";", decimal=".", index=False, encoding="utf-8")
        reg2 = {"sep": ";", "decimal": ".", "encodage": "utf-8", "entete": True}
        sources = (proj.get("fusion") or {}).get("sources") or [avant_nom]
        info.update(sources=sources + [nom], avertissements=avert)
        proj2 = {"fichier": f"{avant_nom} + {nom}"[:120],
                 "taille": (nouveau / "source.csv").stat().st_size, "genre": "csv",
                 "reglages": reg2, "feuilles": [], "fusion": info, "colonnes": corrections}
        resume = _analyser(nouveau / "source.csv", "csv", reg2)
        noms = {c["orig"] for c in resume["colonnes"]}
        resume["valides"] = sorted(noms & {base.get(v, v) for v in valides})
        _ecrire_json(nouveau / "projet.json", proj2)
        _ecrire_json(nouveau / "resume.json", resume)
        _ecrire_json(nouveau / "pipeline.json", _pipeline(proj2))
        if (DOSSIER / "operations.json").exists():
            ops = lire_operations()
            ops["etapes"] = _suivre_les_etapes(ops["etapes"], renommees, lignes)
            _ecrire_json(nouveau / "operations.json", ops)
        if (DOSSIER / "graphiques.json").exists():
            shutil.copy(DOSSIER / "graphiques.json", nouveau / "graphiques.json")
        if (DOSSIER / "historique").exists():
            shutil.copytree(DOSSIER / "historique", nouveau / "historique")
    except Exception:
        shutil.rmtree(nouveau, ignore_errors=True)
        raise
    shutil.rmtree(DOSSIER, ignore_errors=True)
    nouveau.rename(DOSSIER)
    annuler()
    return etat()
