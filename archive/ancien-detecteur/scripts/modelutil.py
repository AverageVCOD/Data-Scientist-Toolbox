"""Outils partagés par creerModeles.py (entraînement) et testerArchitecture.py (étape 4) : charger un modèle
enregistré, lui fournir ses entrées (variables + sorties des modèles amont) et obtenir ses probabilités.

Un modèle enregistré = dossier  ~/dst/models/<id>/<version>/  contenant spec.json + model.joblib (scikit-learn)
ou model.pt (PyTorch) + metrics.json.
"""
import json

import numpy as np

from common import ROOT

MODELS = ROOT / "models"


def chemin(mid, version="base"):
    return MODELS / mid / version


def lire_spec(d):
    return json.loads((d / "spec.json").read_text(encoding="utf-8"))


def colonnes_requises(spec):
    """Toutes les colonnes de variables utilisées par un modèle et ses amonts (récursif)."""
    cols = list(spec["vars"])
    for u in spec.get("ups", []):
        cols += colonnes_requises(lire_spec(chemin(u["id"], u.get("version", "base"))))
    return list(dict.fromkeys(cols))


class Predicteur:
    """Enveloppe commune : .proba(X) -> tableau (n, nb_classes)."""

    def __init__(self, kind, obj, scaler=None, device="cpu"):
        self.kind, self.obj, self.scaler, self.device = kind, obj, scaler, device

    def proba(self, X):
        if self.kind == "mlp":
            import torch
            Xs = self.scaler.transform(X).astype("float32")
            out = []
            self.obj.eval()
            with torch.no_grad():
                for i in range(0, len(Xs), 8192):
                    xb = torch.from_numpy(Xs[i:i + 8192]).to(self.device)
                    out.append(torch.softmax(self.obj(xb), dim=1).cpu().numpy())
            return np.concatenate(out) if out else np.zeros((0, self.obj[-1].out_features))
        return self.obj.predict_proba(X)


def charger(d):
    spec = lire_spec(d)
    if spec["kind"] == "mlp":
        import joblib
        import torch
        pack = torch.load(d / "model.pt", map_location="cpu", weights_only=False)
        from creerModeles import construire_mlp
        net = construire_mlp(pack["sizes"], pack["acts"], 0.0)
        net.load_state_dict(pack["state"])
        return spec, Predicteur("mlp", net, joblib.load(d / "scaler.joblib"))
    import joblib
    return spec, Predicteur(spec["kind"], joblib.load(d / "model.joblib"))


def entrees(spec, df, surcharges=None):
    """Matrice d'entrée d'un modèle pour les lignes de `df` : variables, puis probabilités des amonts."""
    parts = [df[spec["vars"]].to_numpy(dtype="float32")] if spec["vars"] else []
    for u in spec.get("ups", []):
        if surcharges and u["id"] in surcharges:
            parts.append(surcharges[u["id"]])
        else:
            parts.append(predire(chemin(u["id"], u.get("version", "base")), df))
    return np.concatenate(parts, axis=1) if len(parts) > 1 else parts[0]


def predire(d, df):
    spec, pred = charger(d)
    return pred.proba(entrees(spec, df))


def cibles_requises(spec):
    """Colonnes de cibles (axes) du modèle et de ses amonts : nécessaires à la validation croisée."""
    t = [spec["target"]] if spec["target"] != "label" else []
    for u in spec.get("ups", []):
        t += cibles_requises(lire_spec(chemin(u["id"], u.get("version", "base"))))
    return list(dict.fromkeys(t))
