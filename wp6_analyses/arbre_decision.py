"""WP6 - Tâche 3 (partie 1) : arbre de décision et recherche par grille

Entraîne un arbre de décision sur les données d'apprentissage via une recherche par grille optimisée sur le PR-AUC.
Le script évalue ensuite le meilleur modèle en ajustant le seuil de décision pour maximiser le F1-score.
Enfin il exporte le détail des combinaisons testées et les meilleurs hyperparamètres pour l'élagage.
"""

import argparse
import time
import json
from pathlib import Path
import pandas as pd
from sklearn.model_selection import GridSearchCV, StratifiedKFold, cross_val_predict
from sklearn.metrics import average_precision_score, f1_score, precision_score, recall_score
from sklearn.pipeline import Pipeline
from sklearn.tree import DecisionTreeClassifier

from wp6_analyses.reequilibrage import charger_apprentissage, encodeur, meilleur_seuil

SORTIES = Path(__file__).resolve().parent / "sorties"
N_FOLDS = 5
GRAINE_CV = 42

# Grille d'hyperparamètres pour la recherche par grille
GRILLE = {
    "arbre__criterion": ["gini", "entropy"],
    "arbre__max_depth": [10, 15, 20, None],
    "arbre__min_samples_leaf": [100, 200, 300, 400, 500],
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


def evaluer_meilleur_modele(modele, X, y, cv):
    """Calcule le seuil optimal et les métriques du meilleur modèle"""
    # Basé uniquement sur les folds de validation croisée
    proba = cross_val_predict(modele, X, y, cv=cv, method="predict_proba", n_jobs=4)[:, 1]
    seuil = meilleur_seuil(y, proba)
    pred = (proba >= seuil).astype(int)
    return {
        "seuil_optimal": round(seuil, 4),
        "rappel": round(float(recall_score(y, pred)), 4),
        "precision": round(float(precision_score(y, pred)), 4),
        "f1": round(float(f1_score(y, pred)), 4),
        "pr_auc": round(float(average_precision_score(y, proba)), 4),
    }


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

    # Évaluation du meilleur modèle et export pour l'élagage
    metriques = evaluer_meilleur_modele(recherche.best_estimator_, X, y, cv)
    meilleurs_params = {k.replace("arbre__", ""): v for k, v in recherche.best_params_.items()}
    resume = {
        "meilleurs_parametres": meilleurs_params,
        "metriques_cv": metriques,
        "temps_grille_s": round(duree, 1),
    }
    (SORTIES / "meilleurs_parametres.json").write_text(
        json.dumps(resume, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print("Métriques :", metriques)


if __name__ == "__main__":
    main()
