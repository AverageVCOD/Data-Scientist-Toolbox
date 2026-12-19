"""Le code de DST doit tourner sur Python 3.11 : avant 3.12, une f-string ne peut contenir ni
antislash ni les mêmes guillemets que ceux qui l'entourent dans ses accolades."""
import ast
import re
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent


def _problemes(chemin):
    src = chemin.read_text(encoding="utf-8")
    rep = []
    for noeud in ast.walk(ast.parse(src)):
        if not isinstance(noeud, ast.JoinedStr):
            continue
        texte = ast.get_source_segment(src, noeud) or ""
        m = re.match(r"[a-zA-Z]*('''|\"\"\"|'|\")", texte)
        guillemet = m.group(1) if m else '"'
        for v in noeud.values:
            if isinstance(v, ast.FormattedValue):
                morceau = ast.get_source_segment(src, v.value) or ""
                if "\\" in morceau or guillemet in morceau:
                    rep.append(f"{chemin.name}:{v.lineno} {morceau[:40]}")
    return rep


def test_fstrings_compatibles_python_311():
    fautes = []
    for dossier in ("moteur", "tests"):
        for f in sorted((RACINE / dossier).glob("*.py")):
            fautes += _problemes(f)
    assert not fautes, "f-string illisible avant Python 3.12 : " + " ; ".join(fautes)
