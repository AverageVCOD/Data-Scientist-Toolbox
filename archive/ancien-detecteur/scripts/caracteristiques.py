"""Calcul des caractéristiques (variables) d'un texte — remplace l'ancien `csv_generator.py`.

Pourquoi ce changement ?
  * l'ancien script lisait des dossiers .txt, demandait un chemin au clavier et écrivait un CSV ;
    DST stocke maintenant les textes en .jsonl / .parquet : on a donc besoin d'une FONCTION
    appelée par `preparerData.py`, pas d'un programme autonome ;
  * les caractéristiques sont rangées par FAMILLE (celles de la page « Préparation ») et on ne
    calcule que les familles cochées ;
  * spaCy est lancé par lots (`nlp.pipe`, plusieurs processus) : bien plus rapide que texte par texte ;
  * les « ratios de phrases courtes/longues » utilisent une médiane de référence FIXE (calculée une
    fois sur un échantillon) au lieu de la médiane « courante » qui dépendait de l'ordre des textes.

Utilisation :
    ext = Extracteur("fr", ["stats", "ponct"], n_process=4)
    lignes = ext.calculer(["Un texte.", "Un autre texte."])    # liste de dict {colonne: valeur}
    ext.colonnes()                                               # {"stats": [...], "ponct": [...]}

Colonnes produites : « <famille>_<indicateur> » (ex. stats_nb_mots, ponct_virgules_p1000).
Familles : stats, ponct, burst, ton, ngram (+ ppl : pas encore implémentée, elle demande un LLM).
Les indicateurs « ton » reposent sur des listes de mots FRANÇAIS : ils ne sont calculés qu'en français.
"""
import re
import statistics
from collections import Counter

FAMILLES = ["stats", "ponct", "ppl", "burst", "ton", "ngram"]
NON_IMPLEMENTEES = {"ppl"}                   # perplexité : nécessite un LLM (GPU), étape à part
SPACY = {"stats", "burst", "ton"}            # familles qui ont besoin de spaCy
MODELES = {"fr": "fr_core_news_sm", "en": "en_core_web_sm", "es": "es_core_news_sm",
           "de": "de_core_news_sm", "it": "it_core_news_sm"}

SEUIL_MOT_LONG = 7          # >= 7 lettres
FACTEUR_COURT, FACTEUR_LONG = 0.5, 1.5   # phrase courte <= 0,5 x médiane ; longue >= 1,5 x médiane
MAX_CARACTERES = 30_000     # on tronque les textes démesurés (sécurité mémoire)

# ------------------------------------------------------------------ listes de mots (français)
CONNECTEURS = {
    "addition": ["de plus", "en outre", "par ailleurs", "également"],
    "opposition": ["cependant", "toutefois", "néanmoins", "en revanche", "pourtant"],
    "conclusion": ["en conclusion", "en définitive", "en résumé", "finalement"],
    "cause": ["en effet", "car", "puisque", "par conséquent"],
    "ordre": ["tout d'abord", "ensuite", "enfin", "dans un premier temps"],
}
ADVERBES_CIBLES = ["notamment", "véritablement", "simplement", "profondément"]
EXPR_POSSIBILITE = ["il est possible", "il se peut", "il se pourrait", "peut-être", "sans doute",
                    "probablement", "éventuellement", "possiblement"]
MODAUX_LEMMES = {"pouvoir", "devoir", "sembler"}
MODERATEURS = ["cependant", "toutefois", "néanmoins", "d'un autre côté", "en revanche", "certes",
               "bien que", "même si", "dans une certaine mesure", "il convient de nuancer",
               "il faut nuancer", "il est important de noter", "en quelque sorte", "relativement",
               "à nuancer"]
QUANTIFICATEURS = ["chaque", "plusieurs", "nombreux", "nombreuse", "nombreuses", "certains", "certaines",
                   "quelques", "divers", "diverses", "différents", "différentes", "tous", "toutes",
                   "aucun", "aucune", "maints", "maintes"]
INTENSIFICATEURS = ["très", "particulièrement", "extrêmement", "vraiment", "fortement", "tellement",
                    "hautement", "incroyablement", "remarquablement", "totalement", "absolument"]
# À REMPLACER par ta vraie liste. J'ai retiré « développer » (mot correct, pas une faute) de l'ancienne
# liste provisoire ; « a l'attention » et les autres fautes sont gardées en attendant.
ERREURS_LEXICALES = ["malgré que", "pallier à", "palier à", "voire même", "au jour d'aujourd'hui",
                     "se rappeler de", "parmis", "quand à", "a l'attention", "appeller", "apareil",
                     "aparence", "occurence", "addresse", "intérressant", "personel", "profesionnel",
                     "apartement"]


def _compiler(liste):
    motifs = sorted((re.escape(e) for e in liste), key=len, reverse=True)
    return re.compile(r"(?<!\w)(?:" + "|".join(motifs) + r")(?!\w)")


RE_CONN = {k: _compiler(v) for k, v in CONNECTEURS.items()}
RE_ADV, RE_POSSIB = _compiler(ADVERBES_CIBLES), _compiler(EXPR_POSSIBILITE)
RE_MODER, RE_QUANTIF = _compiler(MODERATEURS), _compiler(QUANTIFICATEURS)
RE_INTENS, RE_ERREURS = _compiler(INTENSIFICATEURS), _compiler(ERREURS_LEXICALES)
RE_MAJ_ACCENT = re.compile(r"[ÀÂÄÇÉÈÊËÎÏÔÖÙÛÜŸ]")
RE_PUCE = re.compile(r"^\s*(?:[-*•–]|\d+[.)])\s+", re.M)
RE_MOT = re.compile(r"\w+", re.U)
RE_PHRASE = re.compile(r"(?<=[.!?…])\s+")


def mattr(lemmes, w=100):
    """Type-token ratio glissant (moins sensible à la longueur du texte que le TTR simple)."""
    if not lemmes:
        return 0.0
    if len(lemmes) < w:
        return len(set(lemmes)) / len(lemmes)
    n = len(lemmes) - w + 1
    return sum(len(set(lemmes[i:i + w])) for i in range(n)) / (w * n)


def _r(x):
    return round(float(x), 4)


def _burstiness(ls):
    """(σ − μ) / (σ + μ) : −1 = très régulier, 0 = hasard, +1 = très « en rafales »."""
    if len(ls) < 2:
        return 0.0
    mu, sd = statistics.mean(ls), statistics.pstdev(ls)
    return (sd - mu) / (sd + mu) if (sd + mu) else 0.0


# ------------------------------------------------------------------ extracteur
class Extracteur:
    def __init__(self, langue="fr", familles=("all",), n_process=1, mediane_ref=None):
        fam = set(FAMILLES) if ("all" in familles) else set(familles)
        self.avertissements = []
        for f in sorted(fam & NON_IMPLEMENTEES):
            self.avertissements.append(f"La famille « {f} » (perplexité) n'est pas encore calculée : ignorée.")
        fam -= NON_IMPLEMENTEES
        if "ton" in fam and langue != "fr":
            self.avertissements.append("La famille « ton » (listes de mots français) est ignorée hors du français.")
            fam.discard("ton")
        self.langue, self.fam, self.n_process, self.mediane_ref = langue, fam, max(1, n_process), mediane_ref
        self.nlp = None
        if fam & SPACY:
            import spacy
            nom = MODELES.get(langue)
            if not nom:
                raise RuntimeError(f"Pas de modèle spaCy prévu pour la langue « {langue} ».")
            try:
                self.nlp = spacy.load(nom, disable=["ner"])
            except OSError:
                raise RuntimeError(f"Modèle spaCy « {nom} » absent : relance Accueil → Installation "
                                   f"(ou : .venv/bin/python -m spacy download {nom}).")
            self.nlp.max_length = MAX_CARACTERES + 1000

    # -- colonnes -------------------------------------------------------------
    def colonnes(self) -> dict:
        ex = Extracteur.__new__(Extracteur)
        ex.__dict__.update(self.__dict__)
        ex.mediane_ref = ex.mediane_ref or 10
        ligne = ex.calculer(["Un texte d'essai. Il est court, mais il suffit pour lister les colonnes."])[0]
        res = {}
        for c in ligne:
            res.setdefault(c.split("_", 1)[0], []).append(c)
        return res

    # -- spaCy ----------------------------------------------------------------
    def _docs(self, textes):
        if not self.nlp:
            return [None] * len(textes)
        return self.nlp.pipe(textes, batch_size=64, n_process=self.n_process if len(textes) > 200 else 1)

    def mediane_phrases(self, textes) -> float:
        """Médiane de la longueur des phrases (en mots) sur un échantillon : sert de référence fixe."""
        ls = []
        for d in self._docs([t[:MAX_CARACTERES] for t in textes]):
            ls += [sum(1 for tk in s if tk.is_alpha) for s in d.sents if any(tk.is_alpha for tk in s)]
        return float(statistics.median(ls)) if ls else 10.0

    def calculer(self, textes) -> list:
        textes = [(t or "")[:MAX_CARACTERES] for t in textes]
        nets = [re.sub(r"[ \t ]+", " ", t).strip() for t in textes]
        return [self._ligne(t, d) for t, d in zip(textes, self._docs(nets))]

    # -- une ligne -------------------------------------------------------------
    def _ligne(self, brut, doc) -> dict:
        t = re.sub(r"\s+", " ", brut.replace(" ", " ")).strip()
        m = t.lower().replace("’", "'")
        fam, row = self.fam, {}
        if doc is not None:
            mots = [tk for tk in doc if tk.is_alpha]
            ls = [n for n in (sum(1 for tk in s if tk.is_alpha) for s in doc.sents) if n]
            lem = [tk.lemma_.lower() for tk in mots]
        else:  # repli sans spaCy (familles ponct / ngram seulement : on n'a pas besoin des phrases)
            mots, ls, lem = RE_MOT.findall(m), [], []
        n_mots = len(mots) or 1
        k = 1000 / n_mots
        lg = [len(x.text if hasattr(x, "text") else x) for x in mots]

        if "stats" in fam:
            row.update({
                "stats_nb_mots": len(mots), "stats_nb_phrases": len(ls),
                "stats_nb_paragraphes": len([p for p in re.split(r"\n\s*\n", brut) if p.strip()]),
                "stats_longueur_moy_phrases": _r(statistics.mean(ls)) if ls else 0.0,
                "stats_ecart_type_phrases": _r(statistics.pstdev(ls)) if len(ls) > 1 else 0.0,
                "stats_longueur_moy_mots": _r(sum(lg) / n_mots),
                "stats_ratio_mots_longs": _r(sum(1 for x in lg if x >= SEUIL_MOT_LONG) / n_mots),
                "stats_ttr_lemmes": _r(len(set(lem)) / n_mots),
                "stats_mattr_100": _r(mattr(lem)),
                "stats_adverbes_p1000": _r(sum(1 for tk in doc if tk.pos_ == "ADV") * k),
            })
        if "ponct" in fam:
            p = re.sub(r"\.{2,}|…", " ", t)  # on neutralise les points de suspension
            row.update({
                "ponct_virgules_p1000": _r(t.count(",") * k), "ponct_points_virgules_p1000": _r(t.count(";") * k),
                "ponct_deux_points_p1000": _r(t.count(":") * k), "ponct_tiret_cadratin_p1000": _r(t.count("—") * k),
                "ponct_tirets_p1000": _r(t.count("-") * k), "ponct_exclamations_p1000": _r(p.count("!") * k),
                "ponct_interrogations_p1000": _r(p.count("?") * k), "ponct_points_p1000": _r(p.count(".") * k),
                "ponct_guillemets_p1000": _r((t.count("«") + t.count("»") + t.count('"')) * k),
                "ponct_maj_accentuees_p1000": _r(len(RE_MAJ_ACCENT.findall(t)) * k),
                "ponct_majuscules": _r(sum(c.isupper() for c in t) / max(1, len(t))),
                "ponct_puces_p1000": _r(len(RE_PUCE.findall(brut)) * k),
            })
        if "burst" in fam:
            med = self.mediane_ref or 10
            n = len(ls) or 1
            diffs = [abs(a - b) for a, b in zip(ls, ls[1:])]
            row.update({
                "burst_burstiness_phrases": _r(_burstiness(ls)),
                "burst_ratio_phrases_courtes": _r(sum(1 for x in ls if x <= med * FACTEUR_COURT) / n),
                "burst_ratio_phrases_longues": _r(sum(1 for x in ls if x >= med * FACTEUR_LONG) / n),
                "burst_variation_rythme": _r(statistics.mean(diffs) / statistics.mean(ls)) if diffs else 0.0,
                "burst_pics_longueur": _r(sum(1 for x in ls if x >= 2 * med) / n),
            })
        if "ton" in fam:
            tot = 0
            for cat, rgx in RE_CONN.items():
                c = len(rgx.findall(m))
                row[f"ton_conn_{cat}_p1000"] = _r(c * k)
                tot += c
            row.update({
                "ton_conn_total_p1000": _r(tot * k),
                "ton_moderateurs_p1000": _r(len(RE_MODER.findall(m)) * k),
                "ton_quantificateurs_p1000": _r(len(RE_QUANTIF.findall(m)) * k),
                "ton_intensificateurs_p1000": _r(len(RE_INTENS.findall(m)) * k),
                "ton_adverbes_cibles_p1000": _r(len(RE_ADV.findall(m)) * k),
                "ton_expr_possibilite_p1000": _r(len(RE_POSSIB.findall(m)) * k),
                "ton_erreurs_lexicales_p1000": _r(len(RE_ERREURS.findall(m)) * k),
                "ton_verbes_modaux_p1000": _r(sum(1 for tk in doc if tk.pos_ in ("VERB", "AUX")
                                                  and tk.lemma_.lower() in MODAUX_LEMMES) * k),
                "ton_pronoms_perso_p1000": _r(sum(1 for tk in doc if tk.pos_ == "PRON"
                                                  and "Prs" in tk.morph.get("PronType")) * k),
            })
        if "ngram" in fam:
            w = RE_MOT.findall(m)
            def rep(n):
                g = [tuple(w[i:i + n]) for i in range(len(w) - n + 1)]
                if not g:
                    return 0.0
                c = Counter(g)
                return sum(v for v in c.values() if v > 1) / len(g)
            debuts = [s.split()[0] for s in RE_PHRASE.split(t) if s.split()]
            cd = Counter(debuts)
            row.update({
                "ngram_bigrammes_repetes": _r(rep(2)), "ngram_trigrammes_repetes": _r(rep(3)),
                "ngram_debuts_repetes": _r(sum(v for v in cd.values() if v > 1) / len(debuts)) if debuts else 0.0,
            })
        return row
