"""Code R de l'analyse de texte (mesures, grammaire, mots, comparaison de groupes).

R n'a pas spaCy : la grammaire passe par `udpipe` (autre modèle de langue). Les mesures qui
n'ont pas besoin de grammaire utilisent R de base. Les valeurs peuvent donc différer un peu
de celles de DST, qui découpe les mots avec spaCy.
"""
import re

import reglages as prefs
import texte
import texte_lexiques as lexiques
from exportr import col, paquets, rs
from exportr_stats import _choisis
from reglages import ErreurImport

lim = prefs.limite

ELEMENTS_TEXTE = [("mesures", "Mesures du texte (taille, vocabulaire, ponctuation, lisibilité)",
                   True),
                  ("grammaire", "Grammaire (nature des mots, avec udpipe)", True),
                  ("mots", "Mots et expressions les plus fréquents", True),
                  ("comparaison", "Comparaison des groupes (Kruskal-Wallis)", True)]
LANGUES_UDPIPE = {"fr": "french", "en": "english"}

PREPARATION = '''textes <- <<colonne>>
ok <- !is.na(textes) & nzchar(trimws(textes))
d <- df[ok, , drop = FALSE]
txt <- as.character(textes[ok])
diviseur <- <<diviseur>>   # les comptages sont donnés « pour <<diviseur>> mots »
bas <- tolower(txt)
mots <- regmatches(bas, gregexpr("[[:alpha:]]+(-[[:alpha:]]+)*", bas, perl = TRUE))
n_mots <- lengths(mots)'''

MESURES = '''phrases <- strsplit(txt, "(?<=[.!?…])\\\\s+", perl = TRUE)
n_phrases <- lengths(phrases)
long_phrases <- lapply(phrases, function(p) {
  lengths(regmatches(p, gregexpr("[[:alpha:]]+(-[[:alpha:]]+)*", p, perl = TRUE)))
})
taux <- function(motif, x = txt) {   # occurrences d'un motif, pour `diviseur` mots
  vapply(gregexpr(motif, x, perl = TRUE), function(m) sum(m > 0), numeric(1)) / n_mots * diviseur
}
syllabes <- function(w) pmax(1, lengths(regmatches(w, gregexpr("[aeiouyàâäéèêëîïôöùûüœæ]+", w))))
res <- data.frame(
  mots = n_mots, phrases = n_phrases, mots_par_phrase = n_mots / n_phrases,
  ecart_phrases = vapply(long_phrases, function(l) if (length(l) > 1) sd(l) else 0, numeric(1)),
  lettres_par_mot = vapply(mots, function(w) mean(nchar(w)), numeric(1)),
  mots_longs = vapply(mots, function(w) mean(nchar(w) >= <<mot_long>>), numeric(1)),
  ttr = vapply(mots, function(w) length(unique(w)) / length(w), numeric(1)),
  guiraud = vapply(mots, function(w) length(unique(w)) / sqrt(length(w)), numeric(1)),
  hapax = vapply(mots, function(w) sum(table(w) == 1) / length(w), numeric(1))
)
res$lix <- res$mots_par_phrase + 100 * res$mots_longs
syll <- vapply(mots, function(w) mean(syllabes(w)), numeric(1))
res$lisibilite <- <<formule>>'''

PONCTUATION = '''res$virgules <- taux(",")
res$points_virgules <- taux(";")
res$deux_points <- taux(":")
res$exclamations <- taux("!")
res$interrogations <- taux("\\\\?")
res$suspension <- taux("…|\\\\.{3}")
res$guillemets <- taux("[«»“”\\"]")
res$parentheses <- taux("\\\\(")
res$mots_majuscules <- taux("\\\\b[A-ZÀ-ÖØ-Þ]{2,}\\\\b")
res$chiffres <- taux("[0-9]+([.,][0-9]+)?")'''

SORTIE_MESURES = '''resume <- sapply(res, function(x) c(moyenne = mean(x), mediane = median(x),
                                    min = min(x), max = max(x)))
print(round(t(resume), 3))'''

GRAMMAIRE = '''modele <- udpipe_load_model(udpipe_download_model(language = <<langue>>)$file_model)
annot <- as.data.frame(udpipe_annotate(modele, x = txt, doc_id = seq_along(txt)))
annot <- annot[annot$upos != "PUNCT", ]
part <- prop.table(table(factor(annot$doc_id, levels = seq_along(txt)), annot$upos), 1)
print(round(colMeans(part) * diviseur, 1))   # nature des mots, pour `diviseur` mots
res$densite_lexicale <- rowSums(part[, intersect(colnames(part),
                                  c("NOUN", "PROPN", "VERB", "ADJ", "ADV")), drop = FALSE])'''

MOTS = '''pleins <- annot[annot$upos %in% c("NOUN", "VERB", "ADJ", "ADV", "PROPN"), ]
print(head(sort(table(pleins$lemma), decreasing = TRUE), <<n>>))   # mots les plus fréquents
suivant <- c(annot$lemma[-1], NA)
meme_phrase <- c(annot$sentence_id[-1] == annot$sentence_id[-nrow(annot)] &
                 annot$doc_id[-1] == annot$doc_id[-nrow(annot)], FALSE)
pleins_ok <- annot$upos %in% c("NOUN", "VERB", "ADJ", "ADV", "PROPN")
suivant_ok <- c(pleins_ok[-1], FALSE)
expr <- paste(annot$lemma, suivant)[pleins_ok & suivant_ok & meme_phrase]
print(head(sort(table(expr), decreasing = TRUE), <<n>>))   # expressions les plus fréquentes
rangs <- sort(as.numeric(table(annot$lemma)), decreasing = TRUE)
plot(log10(seq_along(rangs)), log10(rangs), xlab = "rang (log)", ylab = "fréquence (log)",
     main = "Loi de Zipf", pch = 16, col = <<orange>>)
abline(lm(log10(rangs) ~ log10(seq_along(rangs))), lty = 2)'''

COMPARAISON = '''groupe <- as.factor(d[[<<groupe>>]])
gros <- names(which(table(groupe) >= <<min_groupe>>))   # groupes assez grands
garde <- groupe %in% gros
groupe <- droplevels(groupe[garde])
resultats <- do.call(rbind, lapply(setdiff(names(res), "mots"), function(m) {
  x <- res[[m]][garde]
  if (length(unique(x)) < 2) return(NULL)
  k <- kruskal.test(x ~ groupe)
  data.frame(mesure = m, H = unname(k$statistic), p = k$p.value,
             effet = max(0, (unname(k$statistic) - nlevels(groupe) + 1) /
                          (length(x) - nlevels(groupe))))
}))
resultats$p_ajustee <- p.adjust(resultats$p, method = "BH")   # Benjamini-Hochberg
resultats <- resultats[order(-resultats$effet), ]
print(head(resultats, 15), digits = 3)
moyennes <- aggregate(res[garde, setdiff(names(res), "mots")], list(groupe = groupe), mean)
print(t(moyennes[, -1]), digits = 3)   # moyenne de chaque mesure dans chaque groupe'''


def _remplir(modele, **champs):
    for cle, valeur in champs.items():
        modele = modele.replace(f"<<{cle}>>", str(valeur))
    return modele


def _listes_style(listes, perso):
    """Une ligne R par liste de mots non vide (listes de DST puis listes personnelles)."""
    lignes = []
    for nom, mots in [(f"style_{li['id']}", li["mots"]) for li in listes] + \
            [(p["id"], p["mots"]) for p in perso]:
        if mots:
            motif = "(?<!\\w)(" + "|".join(re.escape(m) for m in mots) + ")(?!\\w)"
            lignes.append(f"res${nom} <- taux({rs(motif)}, tolower(txt))")
    return "\n".join(lignes)


def texte_r(params, elements=None):
    """Le bloc R de l'analyse de texte (ce que la page « Analyse de texte » vient de montrer)."""
    colonne, langue = params.get("colonne"), params.get("langue", "fr")
    texte._textes(colonne)
    if langue not in LANGUES_UDPIPE:
        raise ErreurImport("Cette langue n'a pas de modèle R prévu.")
    choix = _choisis(elements, [e[0] for e in ELEMENTS_TEXTE])
    if not choix:
        raise ErreurImport("Coche au moins un élément à ajouter.")
    diviseur = params.get("diviseur") or 1000
    formule = ("207 - 1.015 * res$mots_par_phrase - 73.6 * syll   # Kandel et Moles"
               if langue == "fr" else
               "206.835 - 1.015 * res$mots_par_phrase - 84.6 * syll   # Flesch")
    code = [paquets("udpipe") if choix & {"grammaire", "mots"} else "",
            _remplir(PREPARATION, colonne=col(colonne), diviseur=f"{diviseur:g}"),
            _remplir(MESURES, mot_long=lim('texte_mot_long'), formule=formule), PONCTUATION,
            _listes_style(lexiques.lues(), texte._persos(params.get("perso")))]
    if "grammaire" in choix or "mots" in choix:
        code.append(_remplir(GRAMMAIRE, langue=rs(LANGUES_UDPIPE[langue])))
    if "mots" in choix:
        code.append(_remplir(MOTS, n=lim('texte_mots_affiches'), orange=rs("#e9872c")))
    if "mesures" in choix:
        code.append(SORTIE_MESURES)
    if "comparaison" in choix and params.get("groupe"):
        code.append(_remplir(COMPARAISON, groupe=rs(params["groupe"]),
                          min_groupe=lim('texte_min_groupe')))
    elif "comparaison" in choix:
        raise ErreurImport("Choisis d'abord une variable pour comparer des groupes.")
    return {"titre": f"Analyse de texte : {colonne}", "section": "ANALYSE DE TEXTE",
            "sous": colonne, "type": "texte", "code": "\n\n".join(c for c in code if c),
            "ordre": 0}

