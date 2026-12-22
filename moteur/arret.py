"""« Arrêter ce calcul » : la page donne un numéro à chaque demande ; le bouton demande l'arrêt de
ce numéro. Les calculs longs passent par `point()` entre deux étapes (un réglage essayé, un nombre
de groupes, une époque) et s'y arrêtent, avant d'avoir rien enregistré. L'étape en cours, elle,
va jusqu'au bout."""
import contextvars
from collections import deque

from reglages import ErreurImport

JETON = contextvars.ContextVar("calcul", default=None)
_demandes = deque(maxlen=50)


class CalculArrete(ErreurImport):
    pass


def demander(jeton):
    _demandes.append(str(jeton)[:60])


def point():
    """À placer entre deux étapes d'un calcul long."""
    jeton = JETON.get()
    if jeton and jeton in _demandes:
        raise CalculArrete("Calcul arrêté : rien n'a été enregistré.")
