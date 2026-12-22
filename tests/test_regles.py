"""Les règles écrites dans DECISIONS.md (S6, S20, S22, S29), vérifiées à chaque lot par pytest."""
import ast
import re
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent


def _fichiers(dossier, suffixe):
    return sorted((RACINE / dossier).glob("*" + suffixe))


def test_s6_lignes_python_de_100_caracteres_au_plus():
    trop = [f"{f.name}:{i}" for d in ("moteur", "tests") for f in _fichiers(d, ".py")
            for i, ligne in enumerate(f.read_text(encoding="utf-8").split("\n"), 1)
            if len(ligne) > 100]
    assert not trop, f"lignes de plus de 100 caractères : {trop[:10]}"


def test_s20_texte_jamais_sous_10_px():
    """Le texte courant fait au moins 12 px ; une information secondaire peut descendre à 10 px."""
    petits = []
    for f in _fichiers("web", ".html") + _fichiers("web", ".js") + _fichiers("web", ".css"):
        texte = f.read_text(encoding="utf-8")
        for m in re.finditer(r"font(?:-size)?\s*:\s*(?:[a-z]+\s+)?(\d+(?:\.\d+)?)px", texte):
            if float(m.group(1)) < 10:
                petits.append(f"{f.name} : {m.group(0)}")
    assert not petits, petits


def test_s22_fonctions_python_toutes_utilisees():
    """Une fonction de premier niveau (non décorée) citée une seule fois n'est jamais appelée."""
    sources = {f: f.read_text(encoding="utf-8") for d in ("moteur", "tests", "web")
               for f in _fichiers(d, ".py") + _fichiers(d, ".js") + _fichiers(d, ".html")}
    tout = "\n".join(sources.values())
    inutiles = []
    for f in _fichiers("moteur", ".py"):
        for noeud in ast.parse(sources[f]).body:
            if isinstance(noeud, ast.FunctionDef) and not noeud.decorator_list:
                if len(re.findall(rf"\b{noeud.name}\b", tout)) < 2:
                    inutiles.append(f"{f.name}:{noeud.name}")
    assert not inutiles, inutiles


def test_s22_pages_web_toutes_reliees():
    """Chaque page .html est citée par le menu ou par une autre page."""
    tout = "\n".join(f.read_text(encoding="utf-8") for f in _fichiers("web", ".html")
                     + _fichiers("web", ".js") + _fichiers("moteur", ".py"))
    # le nom entier : « ordre » ou « multiples » seuls sont des mots courants
    orphelines = [f.name for f in _fichiers("web", ".html")
                  if f.name not in ("index.html", "dev.html") and f.name not in tout]
    assert not orphelines, orphelines


def test_s22_regles_css_utilisees():
    css = (RACINE / "web" / "style.css").read_text(encoding="utf-8")
    pages = "\n".join(f.read_text(encoding="utf-8") for f in _fichiers("web", ".html")
                      + _fichiers("web", ".js"))
    inutilisees = []
    for classe in sorted(set(re.findall(r"(?<![\w-])\.([a-z][\w-]*)(?=[\s{,.:>\[+~)])", css))):
        if not re.search(rf"(?<![\w-]){re.escape(classe)}(?![\w-])", pages):
            inutilisees.append(classe)
    assert not inutilisees, inutilisees


def test_s29_chaque_decision_a_une_date_et_cinq_barres():
    lignes = [ligne for ligne in (RACINE / "DECISIONS.md").read_text(encoding="utf-8").split("\n")
              if re.match(r"\| T\d+ ", ligne)]
    assert len(lignes) > 200
    mauvaises = [ligne[:12] for ligne in lignes
                 if ligne.count("|") != 5 or not re.search(r"\| \d{1,2}/\d{1,2} \|$", ligne)]
    assert not mauvaises, mauvaises
