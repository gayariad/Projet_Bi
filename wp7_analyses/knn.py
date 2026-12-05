import argparse
import numpy as np
from sklearn.model_selection import StratifiedKFold, cross_val_score, train_test_split
from sklearn.neighbors import KNeighborsClassifier

from wp5_analyses.preparation import GRAINE, table_analyse


def echantillon_stratifie(X, y, taille=20_000):
    # Tire un sous-échantillon stratifié depuis la partie apprentissage
    if taille <= 0 or taille >= len(X):
        return X.astype(np.float32), y.astype(int)

    # stratify=y garantit la même proportion d'accidents graves que dans X_app
    X_ech, _, y_ech, _ = train_test_split(X, y, train_size=taille, stratify=y, random_state=GRAINE)
    return X_ech.astype(np.float32), y_ech.astype(int)


def knn_validation_croisee(X_ech, y_ech, k=5, folds=5):
    # Découpage stratifié en folds reproductible grâce à la graine commune
    cv = StratifiedKFold(n_splits=folds, shuffle=True, random_state=GRAINE)
    # n_jobs=-1 utilise tous les cœurs du processeur pour accélérer les distances
    modele = KNeighborsClassifier(n_neighbors=k, n_jobs=-1)
    return cross_val_score(modele, X_ech, y_ech, cv=cv, scoring="accuracy")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--echantillon", type=int, default=20_000)
    parser.add_argument("--k", type=int, default=5)
    parser.add_argument("--folds", type=int, default=5)
    args = parser.parse_args()

    # Chargement de la table commune on n'utilise que X_app et y_app et jamais le test
    ta = table_analyse()
    X_ech, y_ech = echantillon_stratifie(ta.X_app, ta.y_app, args.echantillon)
    print(f"Echantillon : {len(X_ech)} / {len(ta.X_app)} lignes (grave = {y_ech.mean():.2%})")

    scores = knn_validation_croisee(X_ech, y_ech, k=args.k, folds=args.folds)
    print(f"Scores CV ({args.folds} folds, k={args.k}) : {np.round(scores, 4)}")
    print(f"Score moyen : {scores.mean():.4f} (+/- {scores.std():.4f})")


if __name__ == "__main__":
    main()
