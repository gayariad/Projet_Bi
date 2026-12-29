"""WP6 - Tâche 3 : arbre de décision et recherche par grille.
"""

import argparse
from pathlib import Path

from wp6_analyses.reequilibrage import charger_apprentissage

SORTIES = Path(__file__).resolve().parent / "sorties"
N_FOLDS = 5
GRAINE_CV = 42


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--echantillon",
        type=int,
        help="nombre d'accidents à garder pour un essai rapide",
    )
    args = parser.parse_args()

    SORTIES.mkdir(exist_ok=True)
    X, y = charger_apprentissage(args.echantillon)
    print(f"Données chargées : {X.shape[0]} accidents, {X.shape[1]} variables")
    print(f"Taux d'accidents graves : {y.mean():.3f}")


if __name__ == "__main__":
    main()