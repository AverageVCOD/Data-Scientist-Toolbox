"""Retouches de graphiques (titre, libellés, couleurs, éléments masqués ou gardés).

Elles sont gardées avec le projet, une entrée par graphique : elles survivent au recalcul, et
l'export R les reprend quand le graphique le permet."""
import donnees
import reglages as prefs


def _fichier():
    return prefs.DOSSIER / "graphiques.json"


def lire():
    return donnees._lire_json(_fichier(), {}) or {}


def ecrire(cle, spec):
    """Enregistre la retouche d'un graphique ; `spec` vide ou None la supprime."""
    if not isinstance(cle, str) or not 0 < len(cle) < 300:
        raise prefs.ErreurImport("Graphique inconnu.")
    tout = lire()
    if spec:
        if not isinstance(spec, dict) or len(str(spec)) > 20000:
            raise prefs.ErreurImport("Cette retouche est trop volumineuse ou mal formée.")
        tout[cle] = spec
    else:
        tout.pop(cle, None)
    prefs.DOSSIER.mkdir(parents=True, exist_ok=True)
    donnees._ecrire_json(_fichier(), tout)
    return tout
