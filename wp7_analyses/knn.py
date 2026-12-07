
import argparse
import numpy as np

from sklearn.model_selection import (
    StratifiedKFold,
    cross_validate,
    train_test_split
)
from sklearn.neighbors import KNeighborsClassifier

from wp5_analyses.preparation import GRAINE, table_analyse


def echantillon_stratifie(X, y, taille=20_000):
    # Tire un sous-echantillon stratifie depuis la partie apprentissage
    if taille <= 0:
        raise ValueError("La taille de l'echantillon doit etre positive.")

    if taille >= len(X):
        return X.astype(np.float32), y.astype(int)

    # Conserve la proportion d'accidents graves
    X_ech, _, y_ech, _ = train_test_split(
        X,
        y,
        train_size=taille,
        stratify=y,
        random_state=GRAINE
    )

    return X_ech.astype(np.float32), y_ech.astype(int)


def knn_validation_croisee(X_ech, y_ech, k=5, folds=5):
    # Decoupage stratifie en folds
    cv = StratifiedKFold(
        n_splits=folds,
        shuffle=True,
        random_state=GRAINE
    )

    # Creation du modele KNN
    modele = KNeighborsClassifier(
        n_neighbors=k,
        n_jobs=-1
    )

    # Calcul des quatre metriques pour chaque fold
    resultats = cross_validate(
        modele,
        X_ech,
        y_ech,
        cv=cv,
        scoring={
            "accuracy": "accuracy",
            "recall": "recall",
            "precision": "precision",
            "f1": "f1"
        }
    )

    return resultats


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument("--echantillon", type=int, default=20_000)
    parser.add_argument("--k", type=int, default=5)
    parser.add_argument("--folds", type=int, default=5)

    args = parser.parse_args()

    # Chargement de la table commune
    # On utilise uniquement X_app et y_app, jamais le test
    ta = table_analyse()

    X_ech, y_ech = echantillon_stratifie(
        ta.X_app,
        ta.y_app,
        args.echantillon
    )

    print(
        f"Echantillon : {len(X_ech)} / {len(ta.X_app)} lignes "
        f"(grave = {y_ech.mean():.2%})"
    )

    resultats = knn_validation_croisee(
        X_ech,
        y_ech,
        k=args.k,
        folds=args.folds
    )

    print(f"\nValidation croisee ({args.folds} folds, k={args.k})")

    metriques = ["accuracy", "recall", "precision", "f1"]

    for metrique in metriques:
        scores = resultats[f"test_{metrique}"]

        print(f"\n{metrique.upper()}")
        print(f"Scores par fold : {np.round(scores, 4)}")
        print(f"Score moyen : {scores.mean():.4f}")
        print(f"Ecart-type : {scores.std():.4f}")


if __name__ == "__main__":
    main()
