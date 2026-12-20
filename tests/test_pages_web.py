"""Contrôles statiques des pages web : un oubli de balise, une aide sans texte ou un lien de menu
cassé se voient ici, sans ouvrir de navigateur."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

WEB = Path(__file__).resolve().parent.parent / "web"
PAGES = sorted(WEB.glob("*.html"))


def _scripts(page):
    return re.findall(r"<script>(.*?)</script>", page.read_text(encoding="utf-8"), re.S)


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js absent")
def test_le_javascript_de_chaque_page_est_valide(tmp_path):
    fautes = []
    morceaux = [(p.name, s) for p in PAGES for s in _scripts(p)]
    morceaux += [(f.name, f.read_text(encoding="utf-8")) for f in sorted(WEB.glob("*.js"))]
    for i, (nom, code) in enumerate(morceaux):
        fichier = tmp_path / f"m{i}.js"
        fichier.write_text(code, encoding="utf-8")
        r = subprocess.run(["node", "--check", str(fichier)], capture_output=True, text=True)
        if r.returncode:
            fautes.append(f"{nom} : {r.stderr.strip().splitlines()[-1][:100]}")
    assert not fautes, fautes


def test_balises_g_equilibrees():
    """Un repère masquable (<g data-info>) mal fermé casserait tout le graphique."""
    for p in PAGES:
        txt = p.read_text(encoding="utf-8")
        assert len(re.findall(r"<g[ >]", txt)) == len(re.findall(r"</g>", txt)), p.name


def test_les_aides_ont_un_texte():
    lex = {t["id"] for t in json.loads((WEB / "lexique.json").read_text("utf-8"))["termes"]}
    cours = set(json.loads((WEB / "cours.json").read_text("utf-8")))
    manquantes = []
    for p in PAGES + sorted(WEB.glob("*.js")):
        for cle in re.findall(r'data-aide="([a-z0-9_-]+)"', p.read_text(encoding="utf-8")):
            if cle not in lex and cle not in cours:
                manquantes.append(f"{p.name}:{cle}")
    assert not manquantes, manquantes


def test_les_liens_du_menu_existent():
    menu = (WEB / "layout.js").read_text(encoding="utf-8")
    for href in set(re.findall(r"href: '([a-z]+\.html)", menu)):
        assert (WEB / href).exists(), href


def test_les_graphes_aux_elements_nommes_sont_marques():
    """Boîtes et barres rangées sur un axe portent leur nom : pas de formes en plus des couleurs."""
    attendu = {"bivarie.html": 1, "regression.html": 1, "cah.html": 3, "clustering.html": 2}
    for page, n in attendu.items():
        txt = (WEB / page).read_text(encoding="utf-8")
        assert txt.count('data-nommes="1"') == n, page
    graphes = (WEB / "graphes.js").read_text(encoding="utf-8")
    assert "svg.hasAttribute('data-nommes')" in graphes


def test_la_palette_ne_recolore_pas_le_fond_de_carte():
    """Les contours de la carte (avec ou sans relief) sont des couleurs neutres, hors palette."""
    graphes = (WEB / "graphes.js").read_text(encoding="utf-8")
    carte = (WEB / "carte.html").read_text(encoding="utf-8")
    neutres = re.search(r"const SANS = new Set\(\[(.*?)\]\)", graphes).group(1)
    contours = re.findall(r"stroke=\"\$\{relief \? '(#[0-9a-f]{6})' : '(#[0-9a-f]{6})'\}\"", carte)
    assert contours
    for couleur in set(sum(contours, ())):
        assert couleur in neutres, couleur
