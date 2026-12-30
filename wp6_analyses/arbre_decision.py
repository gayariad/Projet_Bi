"""WP6 - Tâche 3 : arbre de décision et recherche par grille
"""

import argparse
from pathlib import Path
import time
import pandas as pd
from sklearn.model_selection import GridSearchCV, StratifiedKFold
from sklearn.pipeline import Pipeline
from sklearn.tree import DecisionTreeClassifier
from wp6_analyses.reequilibrage import charger_apprentissage, encodeur

SORTIES = Path(__file__).resolve().parent / "sorties"
N_FOLDS = 5
GRAINE_CV = 42

# Grille d'hyperparamètres pour la recherche par grille
GRILLE = {
    "arbre__criterion": ["gini"],
    "arbre__max_depth": [5, 10, 15, 20, None],
    "arbre__min_samples_leaf": [25, 50, 100, 200],
}

# Fonction pour lancer la recherche par grille
def lancer_grille(X, y, cv):
    """Recherche par grille des meilleurs hyperparamètres"""
    # class_weight="balanced" (décidé en tâche 2)
    pipeline = Pipeline(
        [
            ("prep", encodeur()),
            ("arbre", DecisionTreeClassifier(class_weight="balanced", random_state=0)),
        ]
    )
    # Optimisation sur PR-AUC
    recherche = GridSearchCV(
        estimator=pipeline,
        param_grid=GRILLE,
        scoring={
            "pr_auc": "average_precision",
            "recall": "recall",
            "f1": "f1",
            "precision": "precision",
        },
        refit="pr_auc",
        cv=cv,
        n_jobs=4,
        verbose=1,
    )
    debut = time.time()
    recherche.fit(X, y)
    duree = time.time() - debut
    return recherche, duree


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--echantillon",
        type=int,
        help="nombre d'accidents à garder pour un essai rapide",
    )
    args = parser.parse_args()

    # Chargement des données d'apprentissage
    SORTIES.mkdir(exist_ok=True)
    X, y = charger_apprentissage(args.echantillon)
    print(f"Données chargées : {X.shape[0]} accidents, {X.shape[1]} variables")
    print(f"Taux d'accidents graves : {y.mean():.3f}")

    # Validation croisée stratifiée
    cv = StratifiedKFold(n_splits=N_FOLDS, shuffle=True, random_state=GRAINE_CV)
    recherche, duree = lancer_grille(X, y, cv)

    # Résultats de la recherche par grille
    colonnes_utiles = [
        "rank_test_pr_auc",
        "param_arbre__criterion",
        "param_arbre__max_depth",
        "param_arbre__min_samples_leaf",
        # métriques garantes de la qualité de l'arbre :
        "mean_test_pr_auc",
        "std_test_pr_auc",
        # permet de vérifier qu'un bon PR AUC s'accompagne d'un bon rappel et d'une bonne précision :
        "mean_test_recall",
        "mean_test_f1",
        "mean_test_precision",
        # si deux configurations ont des résultats similaires, on préférera la plus rapide :
        "mean_fit_time",
    ]
    resultats = pd.DataFrame(recherche.cv_results_)[colonnes_utiles].sort_values("rank_test_pr_auc")
    resultats.to_csv(SORTIES / "grille_resultats.csv", index=False)

    print(f"\nRecherche terminée en {duree:.1f} s")
    print("Meilleurs hyperparamètres :", recherche.best_params_)
    print("\nTop 5 de la grille :")
    print(resultats.head(5).to_string(index=False))


if __name__ == "__main__":
    main()
