"""WP6 - Tâche 3 (partie 2) : élagage de l'arbre de décision

On compare l'arbre de la tâche 2 à un arbre complet qu'on élague avec ccp_alpha.
Seules les données d'apprentissage sont utilisées, pas le jeu de test.

Essai rapide :
    python -m wp6_analyses.elagage --echantillon 3000 --graines 2
Lancement complet :
    python -m wp6_analyses.elagage
"""

import argparse

import numpy as np
import pandas as pd
from joblib import Parallel, delayed
from sklearn.metrics import average_precision_score, f1_score, precision_score, recall_score
from sklearn.model_selection import StratifiedKFold, cross_validate
from sklearn.pipeline import Pipeline
from sklearn.tree import DecisionTreeClassifier

from wp6_analyses.reequilibrage import (
    GRAINES,
    N_FOLDS,
    SORTIES,
    arbre,
    charger_apprentissage,
    encodeur,
    meilleur_seuil,
)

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


# Calcule les métriques de chaque fold avec le seuil qui donne le meilleur F1
def evaluer(modele, X, y, graine):
    cv = plis(graine)
    ajustes = cross_validate(modele, X, y, cv=cv, return_estimator=True, n_jobs=4)["estimator"]
    folds = [valid for _, valid in cv.split(X, y)]

    proba = np.empty(len(y))
    for ajuste, valid in zip(ajustes, folds):
        proba[valid] = ajuste.predict_proba(X.iloc[valid])[:, 1]
    seuil = meilleur_seuil(y, proba)
    pred = (proba >= seuil).astype(int)

    return [
        {
            "graine": graine,
            "fold": fold,
            "seuil": seuil,
            "f1": f1_score(y[valid], pred[valid]),
            "rappel": recall_score(y[valid], pred[valid]),
            "precision": precision_score(y[valid], pred[valid]),
            "pr_auc": average_precision_score(y[valid], proba[valid]),
            "feuilles": ajuste.named_steps["arbre"].get_n_leaves(),
        }
        for fold, (ajuste, valid) in enumerate(zip(ajustes, folds))
    ]


# Évalue tous les arbres sur toutes les graines
def valider(modeles, X, y, graines):
    lignes = []
    for graine in graines:
        for nom, modele in modeles.items():
            resultats = pd.DataFrame(evaluer(modele, X, y, graine)).assign(modele=nom)
            lignes.append(resultats)
            print(f"graine {graine}, {nom} : F1 {resultats['f1'].mean():.3f}", flush=True)
    return pd.concat(lignes, ignore_index=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--echantillon", type=int, help="nombre d'accidents (essai rapide)")
    parser.add_argument("--graines", type=int, default=len(GRAINES), help="nombre de graines")
    args = parser.parse_args()

    SORTIES.mkdir(exist_ok=True)
    X, y = charger_apprentissage(args.echantillon)
    print(f"{len(X)} accidents, taux Grave = {y.mean():.3f}")
    comparer_surapprentissage(X, y)

    alphas = alphas_a_tester(X, y)
    print(f"{len(alphas)} valeurs de ccp_alpha, de {alphas[0]:.1e} à {alphas[-1]:.1e}")

    modeles = {"tâche 2": arbre_tache_2()} | {f"{a:.2e}": arbre_elague(a) for a in alphas}
    detail = valider(modeles, X, y, GRAINES[: args.graines])
    detail.to_csv(SORTIES / "elagage_detail.csv", index=False)

    colonnes = ["f1", "rappel", "precision", "pr_auc", "seuil", "feuilles"]
    print(detail.groupby("modele", sort=False)[colonnes].mean().round(3).to_string())


if __name__ == "__main__":
    main()
