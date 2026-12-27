"""WP6 - Tâche 3 : élagage de l'arbre de décision

On compare l'arbre de la tâche 2 à un arbre complet qu'on élague avec ccp_alpha.
Seules les données d'apprentissage sont utilisées, pas le jeu de test.

Essai rapide :
    python -m wp6_analyses.elagage --echantillon 3000
Lancement complet :
    python -m wp6_analyses.elagage
"""

import argparse

import numpy as np
from joblib import Parallel, delayed
from sklearn.metrics import f1_score
from sklearn.model_selection import StratifiedKFold
from sklearn.pipeline import Pipeline
from sklearn.tree import DecisionTreeClassifier

from wp6_analyses.reequilibrage import N_FOLDS, arbre, charger_apprentissage, encodeur

N_ALPHAS = 15


# Arbre retenu dans la tâche 2
def arbre_tache_2():
    return Pipeline([("prep", encodeur()), ("arbre", arbre("balanced"))])


# Arbre sans limite de profondeur
# Plus ccp_alpha est grand, plus on coupe de branches. Avec 0 on garde l'arbre complet.
def arbre_elague(ccp_alpha):
    modele = DecisionTreeClassifier(class_weight="balanced", ccp_alpha=ccp_alpha, random_state=0)
    return Pipeline([("prep", encodeur()), ("arbre", modele)])


# Validation croisée
def plis(graine):
    return StratifiedKFold(n_splits=N_FOLDS, shuffle=True, random_state=graine)


# On compare le F1 sur l'apprentissage et sur la validation pour voir le surapprentissage
def comparer_surapprentissage(X, y):
    train, valid = next(plis(0).split(X, y))
    for nom, modele in {"tâche 2": arbre_tache_2(), "complet": arbre_elague(0.0)}.items():
        modele.fit(X.iloc[train], y[train])
        f1_train = f1_score(y[train], modele.predict(X.iloc[train]))
        f1_valid = f1_score(y[valid], modele.predict(X.iloc[valid]))
        feuilles = modele.named_steps["arbre"].get_n_leaves()
        print(f"{nom} : {feuilles} feuilles, F1 train {f1_train:.3f}, F1 valid {f1_valid:.3f}")


# Liste des ccp_alpha pour lesquels l'arbre complet perd une branche
def chemin_elagage(X, y):
    donnees = encodeur().fit_transform(X)
    arbre_complet = arbre_elague(0.0).named_steps["arbre"]
    alphas = arbre_complet.cost_complexity_pruning_path(donnees, y).ccp_alphas
    return alphas[alphas > 1e-10]


# Choix des ccp_alpha à tester, sans utiliser les données de validation
def alphas_a_tester(X, y):
    chemins = Parallel(n_jobs=4)(
        delayed(chemin_elagage)(X.iloc[train], y[train]) for train, _ in plis(0).split(X, y)
    )
    # On garde les 1000 dernières coupes, avant l'arbre est encore beaucoup trop grand
    mini = np.median([chemin[-1000:][0] for chemin in chemins])
    maxi = np.median([chemin[-10] for chemin in chemins])
    return np.geomspace(mini, maxi, N_ALPHAS)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--echantillon", type=int, help="nombre d'accidents (essai rapide)")
    args = parser.parse_args()

    X, y = charger_apprentissage(args.echantillon)
    print(f"{len(X)} accidents, taux Grave = {y.mean():.3f}")
    comparer_surapprentissage(X, y)

    alphas = alphas_a_tester(X, y)
    print(f"{len(alphas)} valeurs de ccp_alpha, de {alphas[0]:.1e} à {alphas[-1]:.1e}")


if __name__ == "__main__":
    main()
