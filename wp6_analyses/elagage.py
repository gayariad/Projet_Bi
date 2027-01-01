"""WP6 - Tâche 3 (partie 2) : élagage de l'arbre de décision

On part du meilleur arbre de la grille (arbre_decision.py) et on l'élague avec ccp_alpha.
On le compare ensuite à l'arbre de la tâche 2 et à l'arbre de la grille non élagué.
Seules les données d'apprentissage sont utilisées, pas le jeu de test.

Essai rapide :
    python -m wp6_analyses.elagage --echantillon 30000 --graines 1
Lancement complet :
    python -m wp6_analyses.elagage
Refaire le tableau et la courbe sans relancer les calculs :
    python -m wp6_analyses.elagage --relire
"""

import argparse

import matplotlib.pyplot as plt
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

# Meilleurs paramètres trouvés par la grille
PARAMS_GRILLE = {"criterion": "gini", "max_depth": None, "min_samples_leaf": 200}

# Perte de F1 acceptée par rapport à l'arbre de la grille
PERTE_MAX = 0.002


# Arbre retenu dans la tâche 2
def arbre_tache_2():
    return Pipeline([("prep", encodeur()), ("arbre", arbre("balanced"))])


# Arbre sans aucune limite
def arbre_complet():
    modele = DecisionTreeClassifier(class_weight="balanced", random_state=0)
    return Pipeline([("prep", encodeur()), ("arbre", modele)])


# Arbre de la grille. Plus ccp_alpha est grand, plus on coupe de branches (0 = pas d'élagage).
def arbre_grille(ccp_alpha=0.0):
    modele = DecisionTreeClassifier(
        class_weight="balanced", ccp_alpha=ccp_alpha, random_state=0, **PARAMS_GRILLE
    )
    return Pipeline([("prep", encodeur()), ("arbre", modele)])


# Validation croisée
def plis(graine):
    return StratifiedKFold(n_splits=N_FOLDS, shuffle=True, random_state=graine)


# On compare le F1 sur l'apprentissage et sur la validation pour voir le surapprentissage
def comparer_surapprentissage(X, y):
    train, valid = next(plis(0).split(X, y))
    modeles = {"tâche 2": arbre_tache_2(), "grille": arbre_grille(), "complet": arbre_complet()}
    for nom, modele in modeles.items():
        modele.fit(X.iloc[train], y[train])
        f1_train = f1_score(y[train], modele.predict(X.iloc[train]))
        f1_valid = f1_score(y[valid], modele.predict(X.iloc[valid]))
        feuilles = modele.named_steps["arbre"].get_n_leaves()
        print(f"{nom} : {feuilles} feuilles, F1 train {f1_train:.3f}, F1 valid {f1_valid:.3f}")


# Liste des ccp_alpha pour lesquels l'arbre de la grille perd une branche
def chemin_elagage(X, y):
    donnees = encodeur().fit_transform(X)
    modele = arbre_grille().named_steps["arbre"]
    alphas = modele.cost_complexity_pruning_path(donnees, y).ccp_alphas
    return alphas[alphas > 1e-10]


# Choix des ccp_alpha à tester, sans utiliser les données de validation
def alphas_a_tester(X, y):
    chemins = Parallel(n_jobs=4)(
        delayed(chemin_elagage)(X.iloc[train], y[train]) for train, _ in plis(0).split(X, y)
    )
    # On garde les 400 dernières coupes, avant l'arbre n'est presque pas élagué
    mini = np.median([chemin[-400:][0] for chemin in chemins])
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


# Moyenne de chaque arbre sur tous les folds
def resumer(detail):
    colonnes = ["f1", "rappel", "precision", "pr_auc", "seuil", "feuilles"]
    return detail.groupby("modele", sort=False)[colonnes].mean()


# F1 et nombre de feuilles selon ccp_alpha
def tracer(resume, retenu):
    elagues = resume.drop(["tâche 2", "grille"])
    alphas = elagues.index.astype(float)
    fig, axes = plt.subplots(2, 1, figsize=(8, 7), sharex=True)
    for ax, colonne in zip(axes, ["f1", "feuilles"]):
        ax.plot(alphas, elagues[colonne], marker="o", label="arbre élagué")
        ax.axhline(resume.loc["tâche 2", colonne], color="grey", ls="--", label="tâche 2")
        ax.axhline(resume.loc["grille", colonne], color="green", ls="-.", label="grille")
        ax.axvline(float(retenu), color="tab:orange", ls=":", label="ccp_alpha retenu")
        ax.grid(alpha=0.3)
    axes[0].set_title("Effet de l'élagage sur le F1 et la taille de l'arbre")
    axes[0].set_ylabel("F1 (validation croisée)")
    axes[0].legend()
    axes[1].set_ylabel("Nombre de feuilles")
    axes[1].set_yscale("log")
    axes[1].set_xlabel("ccp_alpha")
    axes[1].set_xscale("log")
    fig.tight_layout()
    fig.savefig(SORTIES / "elagage_courbe.png", dpi=150)
    plt.close(fig)


# On garde le plus petit arbre élagué qui perd au plus PERTE_MAX de F1 sur l'arbre de la grille
def comparer(detail):
    resume = resumer(detail)
    print(resume.round(3).to_string())

    autres = ["tâche 2", "grille"]
    elagues = resume.drop(autres)
    aussi_bons = elagues[elagues["f1"] >= resume.loc["grille", "f1"] - PERTE_MAX]
    retenu = aussi_bons["feuilles"].idxmin()
    tracer(resume, retenu)

    comparaison = resume.loc[autres + [retenu]]
    comparaison.to_csv(SORTIES / "elagage_comparaison.csv")
    print(f"\nccp_alpha retenu : {retenu}")
    print(comparaison.round(3).to_string())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--echantillon", type=int, help="nombre d'accidents (essai rapide)")
    parser.add_argument("--graines", type=int, default=len(GRAINES), help="nombre de graines")
    parser.add_argument("--relire", action="store_true", help="relit les résultats enregistrés")
    args = parser.parse_args()

    if args.relire:
        comparer(pd.read_csv(SORTIES / "elagage_detail.csv"))
        return

    SORTIES.mkdir(exist_ok=True)
    X, y = charger_apprentissage(args.echantillon)
    print(f"{len(X)} accidents, taux Grave = {y.mean():.3f}")
    comparer_surapprentissage(X, y)

    alphas = alphas_a_tester(X, y)
    print(f"{len(alphas)} valeurs de ccp_alpha, de {alphas[0]:.1e} à {alphas[-1]:.1e}")

    modeles = {"tâche 2": arbre_tache_2(), "grille": arbre_grille()}
    modeles |= {f"{a:.2e}": arbre_grille(a) for a in alphas}
    detail = valider(modeles, X, y, GRAINES[: args.graines])
    detail.to_csv(SORTIES / "elagage_detail.csv", index=False)
    comparer(detail)


if __name__ == "__main__":
    main()
