"""Analyse de texte : mesurer le style de textes, comparer des groupes, trouver les mots typiques.

Deux temps :
  1. la LECTURE (lourde) : spaCy lit chaque texte une seule fois, en sous-processus, et DST garde
     une « fiche » par texte (voir texte_annotation.py) ;
  2. l'ANALYSE (rapide) : toutes les mesures, les comparaisons et les classements se calculent à
     partir des fiches. Changer de diviseur, de groupe ou de liste de mots est donc instantané.
"""
import hashlib
import importlib.util
import json
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

import numpy as np

import donnees
import reglages as prefs
import texte_annotation as lecture
import texte_lexiques as lexiques
import texte_metriques as mesures
import univarie
from reglages import ErreurImport

lim = prefs.limite

DOSSIER = lexiques.DOSSIER
PLAN, SUIVI, JOURNAL = DOSSIER / "plan.json", DOSSIER / "suivi.json", DOSSIER / "journal.txt"
CONTENU = {"NOUN", "VERB", "ADJ", "ADV", "PROPN"}
CLASSES = {"tous": CONTENU, "noms": {"NOUN"}, "verbes": {"VERB"}, "adjectifs": {"ADJ"},
           "adverbes": {"ADV"}, "propres": {"PROPN"}}
DIVISEURS = [100, 1000, 10000, 1000000]
_job = {"proc": None}
_memo = {"cle": None, "val": None}
_modeles = {}   # langue -> modèle spaCy déjà chargé (le charger prend quelques secondes)


# ------------------------------------------------------------------ ce qui est disponible
def _installe(module):
    try:
        return importlib.util.find_spec(module) is not None
    except (ImportError, ValueError):
        return False


def langues():
    spacy = _installe("spacy")
    return [{"id": k, "nom": nom, "modele": mod, "pret": spacy and _installe(mod),
             "manque": "spacy" if not spacy else mod, "complete": k in lecture.COMPLETES}
            for k, (mod, nom) in lecture.MODELES.items()]


def _jeu():
    df, types, _, ordres = univarie.jeu_actif()
    return df, types, ordres


def candidats():
    df, types, ordres = _jeu()
    textes, groupes, courtes = [], [], []
    for nom in df.columns:
        if types[nom] == "texte":
            vus = df[nom].dropna().astype(str)
            vus = vus[vus.str.strip() != ""]
            if len(vus):
                mots = round(float(vus.str.split().str.len().mean()), 1)
                if mots < lim('texte_mots_min'):
                    courtes.append(nom)
                    continue
                textes.append({"nom": nom, "n": int(len(vus)), "mots": mots,
                               "exemple": vus.iloc[0][:140]})
        elif types[nom] == "catégorielle" or nom in ordres:
            k = int(df[nom].nunique())
            if 2 <= k <= lim('max_modalites'):
                groupes.append({"nom": nom, "modalites": k})
    return {"textes": sorted(textes, key=lambda c: -c["mots"]), "groupes": groupes,
            "courtes": courtes, "mots_min": lim('texte_mots_min'), "langues": langues(),
            "familles": mesures.familles(), "diviseurs": DIVISEURS,
            "listes": lexiques.lues(), "classes": list(CLASSES),
            "min_textes": lim('texte_min_textes')}


# ------------------------------------------------------------------ lecture (sous-processus)
def _plein(v):
    return v is not None and not donnees._pandas().isna(v)


def _textes(col):
    df, _, _ = _jeu()
    if col not in df.columns:
        raise ErreurImport(f"La variable « {col} » n'existe pas.")
    return [None if not _plein(v) or str(v).strip() == "" else str(v) for v in df[col].tolist()]


def _cle(col, langue, entites):
    brut = f"{donnees.signature()}|{col}|{langue}|{bool(entites)}|{lim('texte_max_caracteres')}"
    return hashlib.sha1(brut.encode("utf-8")).hexdigest()[:12]


def _cache(col, langue, entites):
    return DOSSIER / f"fiches_{_cle(col, langue, entites)}.cache.json"


def _verifier_outils(langue):
    if langue not in lecture.MODELES:
        raise ErreurImport("Cette langue n'est pas encore disponible.")
    if not _installe("spacy"):
        raise ErreurImport("L'analyse de texte a besoin de spaCy. Installe-le dans l'Accueil, "
                           "onglet « Mon ordinateur ».")
    modele, nom = lecture.MODELES[langue]
    if not _installe(modele):
        raise ErreurImport(f"Le modèle de langue « {nom} » ({modele}) n'est pas installé. "
                           "Installe-le dans l'Accueil, onglet « Mon ordinateur ».")


def _suivi():
    try:
        return json.loads(SUIVI.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def en_cours():
    p = _job["proc"]
    return p is not None and p.poll() is None


def lancer(colonnes, langue, entites):
    """Démarre la lecture des colonnes pas encore lues ; renvoie l'état de l'analyse."""
    _verifier_outils(langue)
    if en_cours():
        raise ErreurImport("Une lecture de textes est déjà en cours : attends sa fin.")
    if not colonnes:
        raise ErreurImport("Choisis au moins une variable de texte.")
    DOSSIER.mkdir(parents=True, exist_ok=True)
    taches = []
    for col in colonnes:
        textes = _textes(col)
        if sum(t is not None for t in textes) < lim('texte_min_textes'):
            raise ErreurImport(f"La variable « {col} » contient moins de "
                               f"{lim('texte_min_textes')} textes : trop peu pour une analyse.")
        cache = _cache(col, langue, entites)
        if not cache.exists():
            fichier = DOSSIER / f"textes_{cache.stem}.json"
            fichier.write_text(json.dumps(textes, ensure_ascii=False), encoding="utf-8")
            taches.append({"colonne": col, "textes": str(fichier), "cache": str(cache)})
    if not taches:
        return {"termine": True}
    PLAN.write_text(json.dumps({"taches": taches, "langue": langue, "entites": bool(entites),
                                "suivi": str(SUIVI)}), encoding="utf-8")
    SUIVI.write_text(json.dumps({"demarre": True, "depuis": time.time()}), encoding="utf-8")
    options = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
    with open(JOURNAL, "wb") as journal:
        _job["proc"] = subprocess.Popen(
            [sys.executable, str(Path(__file__).with_name("texte_annotation.py")), str(PLAN)],
            stdout=journal, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, **options)
    return etat()


def etat():
    """Avancement de la lecture : {en_cours, termine, erreur, colonne, fait, total, reste_s}."""
    s = _suivi()
    vivant = en_cours()
    if not vivant and not s.get("termine") and not s.get("erreur") and s:
        s["erreur"] = "La lecture des textes s'est arrêtée avant la fin. Relance-la."
    res = {"en_cours": vivant, **s}
    if vivant and s.get("fait"):
        ecoule = time.time() - s["depuis"]
        res["reste_s"] = round(ecoule / s["fait"] * (s["total"] - s["fait"]))
    return res


def _charger(col, langue, entites):
    cache = _cache(col, langue, entites)
    if _memo["cle"] != cache.name:
        if not cache.exists():
            raise ErreurImport("Ces textes n'ont pas encore été lus : lance l'analyse.")
        _memo.update(cle=cache.name, val=lecture.lire_cache(cache))
    return _memo["val"]["fiches"], _memo["val"]["vocab"]


# ------------------------------------------------------------------ mesures de tous les textes
def _persos(perso):
    """Les listes de mots écrites par l'utilisateur : [{id, nom, mots}]."""
    res = []
    for k, p in enumerate(perso or [], 1):
        mots = lexiques.expressions(p.get("mots") or [])
        if mots:
            res.append({"id": f"perso_{k}", "nom": (p.get("nom") or f"Ma liste {k}").strip(),
                        "mots": mots})
    return res


def _tableau(corps):
    """Toutes les mesures de tous les textes : (ids, {id: [valeur par texte]}, méta, textes)."""
    col, langue, entites = corps["colonne"], corps["langue"], bool(corps.get("entites"))
    fiches, vocab = _charger(col, langue, entites)
    textes, perso = _textes(col), _persos(corps.get("perso"))
    par_fiche = [mesures.mesures_fiche(f, vocab, langue, entites) if f else {} for f in fiches]
    ids = list(next(p for p in par_fiche if p))
    valeurs = {i: [p.get(i) for p in par_fiche] for i in ids}
    valeurs.update(mesures.mesures_brutes(textes, valeurs["mots"], lexiques.lues(), perso))
    meta = {}
    for fam in mesures.familles():
        for m in fam["metriques"]:
            meta[m["id"]] = {**m, "famille": fam["id"], "famille_nom": fam["nom"]}
    for p in perso:
        meta[p["id"]] = {"id": p["id"], "nom": p["nom"], "nature": "taux", "famille": "perso",
                         "famille_nom": "Mes listes de mots",
                         "aide": f"Occurrences de : {', '.join(p['mots'][:8])}…"}
    garde = [i for i in meta if i in valeurs and any(v is not None for v in valeurs[i])]
    return garde, {i: valeurs[i] for i in garde}, {i: meta[i] for i in garde}, textes


def _etiquettes(col_groupe, textes):
    """Le groupe de chaque texte (None si absent) et la liste des groupes assez grands."""
    df, _, _ = _jeu()
    if col_groupe not in df.columns:
        raise ErreurImport(f"La variable « {col_groupe} » n'existe pas.")
    etiq = [str(v) if _plein(v) else None for v in df[col_groupe].tolist()]
    etiq = [e if t is not None else None for e, t in zip(etiq, textes)]
    comptes = Counter(e for e in etiq if e is not None)
    gardes = [g for g, n in comptes.most_common() if n >= lim('texte_min_groupe')]
    return etiq, gardes


def _bh(ps):
    """Correction de Benjamini-Hochberg : p ajustées (None laissés tels quels)."""
    idx = [i for i, p in enumerate(ps) if p is not None]
    res = list(ps)
    ordre = sorted(idx, key=lambda i: ps[i], reverse=True)
    courant = 1.0
    for rang, i in zip(range(len(ordre), 0, -1), ordre):
        courant = min(courant, ps[i] * len(ordre) / rang)
        res[i] = courant
    return res


def _force(eps):
    return ("négligeable" if eps < 0.01 else "faible" if eps < 0.08 else "moyenne"
            if eps < 0.26 else "forte")


def _comparer(ids, valeurs, etiq, gardes):
    """Pour chaque mesure : valeurs par groupe, test de Kruskal-Wallis et taille d'effet."""
    from scipy import stats
    lignes = []
    for i in ids:
        par = {g: np.array([v for v, e in zip(valeurs[i], etiq) if e == g and v is not None],
                           dtype=float) for g in gardes}
        par = {g: v for g, v in par.items() if len(v)}
        fiche = {"id": i, "groupes": {g: {"n": len(v), "moyenne": float(v.mean()),
                                           "mediane": float(np.median(v)),
                                           "q1": float(np.percentile(v, 25)),
                                           "q3": float(np.percentile(v, 75))}
                                      for g, v in par.items()}, "p": None, "effet": None}
        tout = np.concatenate(list(par.values())) if par else np.array([])
        if len(par) >= 2 and len(np.unique(tout)) > 1:
            h, p = stats.kruskal(*par.values())
            eps = max(0.0, min(1.0, (h - len(par) + 1) / (len(tout) - len(par))))
            fiche.update(p=float(p), effet=float(eps), force=_force(eps))
        lignes.append(fiche)
    ajustees = _bh([f["p"] for f in lignes])
    for f, pa in zip(lignes, ajustees):
        f["p_ajuste"] = pa
        f["net"] = pa is not None and pa < lim('seuil_alpha') and f["effet"] >= 0.01
    return sorted(lignes, key=lambda f: (-(f["effet"] or -1)))


def analyse(corps):
    """Le tableau des mesures d'une colonne : résumé, comparaison de groupes, textes."""
    ids, valeurs, meta, textes = _tableau(corps)
    res = {"colonne": corps["colonne"], "n": sum(t is not None for t in textes),
           "vides": sum(t is None for t in textes), "fenetre_mattr": lim('texte_fenetre_mattr'),
           "tronques": sum(t is not None and len(t) > lim('texte_max_caracteres') for t in textes),
           "meta": [meta[i] for i in ids],
           "resume": {i: mesures.resume(valeurs[i]) for i in ids}}
    etiq, gardes = [None] * len(textes), []
    if corps.get("groupe"):
        etiq, gardes = _etiquettes(corps["groupe"], textes)
        if len(gardes) < 2:
            raise ErreurImport(f"Il faut au moins 2 groupes d'au moins {lim('texte_min_groupe')} "
                               "textes pour comparer.")
        res["groupe"] = {"nom": corps["groupe"], "groupes": gardes,
                         "ignores": sum(1 for e in etiq if e is not None and e not in gardes),
                         "comparaison": _comparer(ids, valeurs, etiq, gardes)}
    garder = [k for k, t in enumerate(textes) if t is not None][:lim('texte_lignes_tableau')]
    res["lignes"] = [{"ligne": k + 1, "extrait": textes[k][:160], "groupe": etiq[k],
                      "v": [valeurs[i][k] for i in ids]} for k in garder]
    return res


# ------------------------------------------------------------------ mots et expressions
def _lemmes(vocab, classe, total):
    """Regroupe les mots par lemme (« spécimen » nom et nom propre = un seul mot) :
    (numéro de lemme de chaque mot du vocabulaire ou -1, lemmes, nature la plus fréquente)."""
    numero, noms, natures, meilleur = {}, [], [], []
    indice = np.full(len(vocab), -1)
    for i, (lemme, pos, vide) in enumerate(vocab):
        if vide or pos not in classe:
            continue
        k = numero.setdefault(lemme, len(numero))
        if k == len(noms):
            noms.append(lemme)
            natures.append(pos)
            meilleur.append(total[i])
        elif total[i] > meilleur[k]:
            natures[k], meilleur[k] = pos, total[i]
        indice[i] = k
    return indice, noms, natures


def _regrouper(indice, nb, vecteur):
    ok = indice >= 0
    return np.bincount(indice[ok], weights=vecteur[ok], minlength=nb)


def _mots_typiques(lemmes, vocab, etiq, fiches, gardes):
    """Mots les plus caractéristiques de chaque groupe (log-odds lissé, z de Monroe)."""
    indice, noms, natures = lemmes
    par_groupe = {g: np.zeros(len(vocab)) for g in gardes}
    for f, e in zip(fiches, etiq):
        if f and e in par_groupe:
            par_groupe[e] += np.bincount(f["seq"], minlength=len(vocab))
    comptes = {g: _regrouper(indice, len(noms), v) for g, v in par_groupe.items()}
    total, res = sum(comptes.values()), {}
    for g in gardes:
        a = comptes[g]
        b = total - a
        a1, b1 = a + 0.5, b + 0.5
        delta = np.log(a1 / (a1.sum() - a1)) - np.log(b1 / (b1.sum() - b1))
        z = delta / np.sqrt(1 / a1 + 1 / b1)
        ok = (a + b >= lim('texte_freq_min')) & (z > 0)
        top = np.argsort(-np.where(ok, z, -np.inf))[:lim('texte_mots_affiches')]
        res[g] = [{"mot": noms[i], "pos": natures[i], "dans": int(a[i]), "ailleurs": int(b[i]),
                   "z": float(z[i])} for i in top if ok[i]]
    return res


def _zipf(vocab, total):
    """Rang et fréquence de chaque lemme (tous les mots) et pente de la droite en log-log."""
    lemmes = np.array([v[0] for v in vocab])
    _, inverse = np.unique(lemmes, return_inverse=True)
    freq = np.sort(np.bincount(inverse, weights=total))[::-1]
    freq = freq[freq > 0]
    if len(freq) < 20:
        return None
    x, y = np.log10(np.arange(1, min(len(freq), 1000) + 1)), np.log10(freq[:1000])
    pas = np.unique(np.geomspace(1, len(freq), 120).astype(int)) - 1
    return {"pente": float(np.polyfit(x, y, 1)[0]),
            "points": [[int(r) + 1, float(freq[r])] for r in pas]}


def _expressions(fiches, vocab, avec_vides):
    """Les couples de mots consécutifs (dans une même phrase) les plus fréquents."""
    paires, docs = Counter(), Counter()
    pleins = [not v[2] and v[1] in CONTENU for v in vocab]
    for f in fiches:
        if not f:
            continue
        debut, vus = 0, []
        for longueur in f["phrases"]:
            seg = f["seq"][debut:debut + longueur]
            debut += longueur
            vus += [p for p in zip(seg, seg[1:])
                    if avec_vides or (pleins[p[0]] and pleins[p[1]])]
        paires.update(vus)
        docs.update(set(vus))
    return [{"mot": f"{vocab[a][0]} {vocab[b][0]}", "n": c, "textes": docs[(a, b)]}
            for (a, b), c in paires.most_common(lim('texte_mots_affiches'))]


def mots(corps):
    """Mots fréquents, expressions fréquentes, loi de Zipf, mots typiques de chaque groupe."""
    col, langue, entites = corps["colonne"], corps["langue"], bool(corps.get("entites"))
    fiches, vocab = _charger(col, langue, entites)
    classe = CLASSES.get(corps.get("classe"), CONTENU)
    total, docs_id = np.zeros(len(vocab)), []
    for f in fiches:
        if f:
            total += np.bincount(f["seq"], minlength=len(vocab))
            docs_id.append(np.array(sorted(set(f["seq"])), dtype=int))
    lemmes = _lemmes(vocab, classe, total)
    indice, noms, natures = lemmes
    freq = _regrouper(indice, len(noms), total)
    docs = np.zeros(len(noms))
    for ids in docs_id:
        docs[np.unique(indice[ids][indice[ids] >= 0])] += 1
    top = np.argsort(-freq)[:lim('texte_mots_affiches')]
    res = {"total_mots": int(total.sum()), "types": int((total > 0).sum()),
           "mots": [{"mot": noms[i], "pos": natures[i], "n": int(freq[i]), "textes": int(docs[i])}
                    for i in top if freq[i]],
           "expressions": _expressions(fiches, vocab, corps.get("vides")),
           "zipf": _zipf(vocab, total)}
    if corps.get("groupe"):
        etiq, gardes = _etiquettes(corps["groupe"], _textes(col))
        res["typiques"] = _mots_typiques(lemmes, vocab, etiq, fiches, gardes)
    return res


# ------------------------------------------------------------------ un texte, annoté
def annoter(corps):
    """Un texte, mot par mot (nature, lemme) et ses noms propres : pour le « voir » en couleurs."""
    textes = _textes(corps["colonne"])
    k = int(corps["ligne"]) - 1
    if not 0 <= k < len(textes) or textes[k] is None:
        raise ErreurImport("Cette ligne n'a pas de texte.")
    _verifier_outils(corps["langue"])
    if corps["langue"] not in _modeles:
        _modeles[corps["langue"]] = lecture.charger(corps["langue"], True)
    nlp = _modeles[corps["langue"]]
    doc = nlp(textes[k][:lim('texte_max_caracteres')])
    mots_doc = [{"t": tk.text, "e": tk.whitespace_, "pos": tk.pos_, "lemme": tk.lemma_,
                 "morph": str(tk.morph), "debut": bool(tk.is_sent_start)}
                for tk in doc]
    return {"mots": mots_doc, "entites": [{"debut": e.start, "fin": e.end, "type": e.label_}
                                          for e in doc.ents]}


# ------------------------------------------------------------------ téléchargement
def csv(corps):
    """Le tableau complet (un texte par ligne) en CSV, à l'échelle du diviseur demandé."""
    ids, valeurs, meta, textes = _tableau(corps)
    diviseur = float(corps.get("diviseur") or 1000)
    etiq = _etiquettes(corps["groupe"], textes)[0] if corps.get("groupe") else [None] * len(textes)
    entete = ["ligne", "groupe"] + [meta[i]["nom"] + (f" (pour {diviseur:g} mots)"
                                                      if meta[i]["nature"] == "taux" else "")
                                    for i in ids]
    sortie = [";".join(f'"{e}"' for e in entete)]
    for k, t in enumerate(textes):
        if t is None:
            continue
        cases = [str(k + 1), f'"{etiq[k] or ""}"']
        for i in ids:
            v = valeurs[i][k]
            if v is not None and meta[i]["nature"] == "taux":
                v *= diviseur
            cases.append("" if v is None else f"{v:.6g}".replace(".", ","))
        sortie.append(";".join(cases))
    return "\r\n".join(sortie)
