"""Lecture des textes par spaCy : la « fiche » de chaque texte (lancé en sous-processus).

Usage : python moteur/texte_annotation.py espace/texte/plan.json

spaCy découpe le texte en mots et en phrases, donne à chaque mot sa nature (nom, verbe…),
son lemme (la forme du dictionnaire : « mangeons » → « manger ») et ses traits (temps, personne).
La fiche garde seulement ce qu'il faut pour calculer ensuite toutes les mesures, sans relire
le texte : elle est mise en cache, donc changer de mesure ou de diviseur est instantané.
"""
import json
import re
import sys
import time
from collections import Counter
from pathlib import Path

import reglages as prefs

lim = prefs.limite

# Le français et l'anglais sont complets ; les autres langues reçoivent l'analyse de spaCy (mots,
# natures, lemmes, entités) mais pas la lisibilité ni la négation (formules et listes absentes).
MODELES = {"fr": ("fr_core_news_sm", "Français"), "en": ("en_core_web_sm", "Anglais"),
           "de": ("de_core_news_sm", "Allemand"), "es": ("es_core_news_sm", "Espagnol"),
           "it": ("it_core_news_sm", "Italien"), "pt": ("pt_core_news_sm", "Portugais"),
           "nl": ("nl_core_news_sm", "Néerlandais"), "ca": ("ca_core_news_sm", "Catalan"),
           "da": ("da_core_news_sm", "Danois"), "el": ("el_core_news_sm", "Grec"),
           "fi": ("fi_core_news_sm", "Finnois"), "hr": ("hr_core_news_sm", "Croate"),
           "lt": ("lt_core_news_sm", "Lituanien"), "mk": ("mk_core_news_sm", "Macédonien"),
           "nb": ("nb_core_news_sm", "Norvégien (bokmål)"), "pl": ("pl_core_news_sm", "Polonais"),
           "ro": ("ro_core_news_sm", "Roumain"), "ru": ("ru_core_news_sm", "Russe"),
           "sl": ("sl_core_news_sm", "Slovène"), "sv": ("sv_core_news_sm", "Suédois"),
           "uk": ("uk_core_news_sm", "Ukrainien")}
COMPLETES = ("fr", "en")
NEGATIONS = {"fr": {"ne", "pas", "jamais", "rien", "aucun", "aucune", "guère", "nul", "nulle"},
             "en": {"not", "n't", "never", "no", "none", "nothing", "nobody"}}
ENTITES = {"PER": "personnes", "PERSON": "personnes", "LOC": "lieux", "GPE": "lieux",
           "FAC": "lieux", "ORG": "organisations"}
VOYELLES = re.compile(r"[aeiouyàâäéèêëîïôöùûüœæ]+")
PAS_UN_MOT = {"PUNCT", "SPACE", "SYM"}
AUXILIAIRES = {"aux:tense", "aux:pass", "aux:caus", "aux"}
TEMPS = {"Past": "passe", "Pres": "present", "Fut": "futur", "Imp": "imparfait"}
MODES = {"Sub": "subjonctif", "Cnd": "conditionnel", "Imp": "imperatif"}


def charger(langue, entites):
    """Le modèle spaCy de la langue ; la reconnaissance des noms propres coûte du temps."""
    import spacy
    nom = MODELES[langue][0]
    return spacy.load(nom, disable=[] if entites else ["ner"])


def syllabes(mot):
    """Estimation du nombre de syllabes (groupes de voyelles, « e » final muet retiré)."""
    n = len(VOYELLES.findall(mot.lower()))
    if n > 1 and re.search(r"(?:e|es|ent)$", mot.lower()):
        n -= 1
    return max(n, 1)


def _traits(doc, langue):
    """Comptes grammaticaux d'un texte : temps, modes, voix passive, négation, personnes."""
    cpt = Counter()
    negations = NEGATIONS.get(langue, set())
    for tk in doc:
        if tk.pos_ in ("VERB", "AUX") and tk.dep_ not in AUXILIAIRES:
            for temps in tk.morph.get("Tense"):
                cpt[TEMPS.get(temps, "autre_temps")] += 1
            for mode in tk.morph.get("Mood"):
                if mode in MODES:
                    cpt[MODES[mode]] += 1
        if tk.dep_ == "aux:pass":
            cpt["passif"] += 1
        if tk.lemma_.lower() in negations and tk.pos_ not in PAS_UN_MOT:
            cpt["negation"] += 1
        if tk.pos_ == "PRON":
            for pers in tk.morph.get("Person"):
                if pers in ("1", "2"):
                    cpt["personne" + pers] += 1
    return dict(cpt)


def fiche(brut, doc, vocab, langue):
    """Tout ce qu'on retient d'un texte.
    `vocab` : (lemme, nature, mot vide ?) -> numéro."""
    seq, pos, longueurs, syll, lettres = [], Counter(), [], 0, 0
    lg = Counter()
    for phrase in doc.sents:
        n = 0
        for tk in phrase:
            if tk.pos_ in PAS_UN_MOT or not any(c.isalpha() for c in tk.text):
                if tk.pos_ == "NUM":
                    pos["NUM"] += 1
                continue
            n += 1
            pos[tk.pos_] += 1
            nb = sum(c.isalpha() for c in tk.text)
            lettres += nb
            lg[nb] += 1
            syll += syllabes(tk.text)
            cle = (tk.lemma_.lower(), tk.pos_, bool(tk.is_stop))
            seq.append(vocab.setdefault(cle, len(vocab)))
        if n:
            longueurs.append(n)
    ents = Counter(ENTITES[e.label_] for e in doc.ents if e.label_ in ENTITES)
    return {"n": len(seq), "phrases": longueurs, "seq": seq, "pos": dict(pos),
            "traits": _traits(doc, langue), "ent": dict(ents), "syll": syll,
            "lettres": lettres, "lg": dict(lg),
            "caracteres": len(brut),
            "paragraphes": len([p for p in re.split(r"\n\s*\n", brut) if p.strip()])}


def annoter(textes, langue, entites, progres=None):
    """Les fiches d'une liste de textes (None pour un texte vide) et le vocabulaire commun."""
    nlp = charger(langue, entites)
    maxi = lim('texte_max_caracteres')
    nlp.max_length = maxi + 1000
    vocab, fiches = {}, [None] * len(textes)
    ordre = [i for i, t in enumerate(textes) if t]
    docs = nlp.pipe((re.sub(r"[ \t\u00a0]+", " ", textes[i][:maxi]).strip() for i in ordre),
                    batch_size=64)
    for fait, (i, doc) in enumerate(zip(ordre, docs), 1):
        fiches[i] = fiche(textes[i][:maxi], doc, vocab, langue)
        if progres and (fait % 25 == 0 or fait == len(ordre)):
            progres(fait, len(ordre))
    return fiches, [k for k, _ in sorted(vocab.items(), key=lambda kv: kv[1])]


def ecrire_cache(chemin, fiches, vocab):
    """Les fiches en JSON (lisible, sans danger à relire, contrairement à un fichier pickle)."""
    contenu = {"fiches": fiches, "vocab": [list(k) for k in vocab]}
    Path(chemin).write_text(json.dumps(contenu, ensure_ascii=False), encoding="utf-8")


def lire_cache(chemin):
    """L'inverse : les longueurs de mots redeviennent des entiers, les mots des triplets."""
    brut = json.loads(Path(chemin).read_text(encoding="utf-8"))
    for f in brut["fiches"]:
        if f:
            f["lg"] = {int(k): v for k, v in f["lg"].items()}
    return {"fiches": brut["fiches"], "vocab": [tuple(k) for k in brut["vocab"]]}


def principal(chemin):
    """Point d'entrée du sous-processus : lit le plan, écrit le cache puis « termine »."""
    plan = json.loads(Path(chemin).read_text(encoding="utf-8"))
    suivi = Path(plan["suivi"])

    def ecrire(**champs):
        suivi.write_text(json.dumps(champs, ensure_ascii=False), encoding="utf-8")

    debut = time.time()
    try:
        for k, tache in enumerate(plan["taches"]):
            def progres(fait, total, k=k, tache=tache):
                ecrire(colonne=tache["colonne"], rang=k + 1, sur=len(plan["taches"]),
                       fait=fait, total=total, depuis=debut)
            textes = json.loads(Path(tache["textes"]).read_text(encoding="utf-8"))
            fiches, vocab = annoter(textes, plan["langue"], plan["entites"], progres)
            ecrire_cache(tache["cache"], fiches, vocab)
        ecrire(termine=True, depuis=debut)
    except Exception as e:   # le message est lu par la page : il doit rester compréhensible
        ecrire(erreur=f"{type(e).__name__} : {e}", depuis=debut)
        sys.exit(1)


if __name__ == "__main__":
    principal(sys.argv[1])
