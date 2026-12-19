"""WP6 - Tâche 2 : comparer des stratégies de rééquilibrage de la classe Grave.

Suit le protocole commun v1.1 avec la table, le découpage et la préparation du WP5
(wp5_analyses/preparation.py) : une ligne par accident de métropole, 80/20 stratifié,
graine 42, seuil choisi au meilleur F1, rappel des accidents graves comme métrique principale.

Décision (validée par le chef de WP6) : les 5 stratégies sont à égalité ; on retient
le poids de classe (class_weight="balanced"), plus stable, avec un seuil moyen de 0,449.

Lancement depuis la racine du repo :
    python -m wp6_analyses.reequilibrage --echantillon 3000 --graines 2   (essai rapide)
    python -m wp6_analyses.reequilibrage                                  (tout l'apprentissage)
"""

## bloc 1 : imports et réglages
import argparse
import time
from pathlib import Path

import numpy as np
import pandas as pd
from imblearn.over_sampling import RandomOverSampler
from imblearn.pipeline import Pipeline
from imblearn.under_sampling import RandomUnderSampler
from sklearn.metrics import (
    average_precision_score,
    f1_score,
    precision_recall_curve,
    precision_score,
    recall_score,
)
from sklearn.model_selection import StratifiedKFold, cross_val_predict
from sklearn.tree import DecisionTreeClassifier

# Table, découpage et préparation communs, fournis par le WP5 (protocole commun)
from wp5_analyses.preparation import (
    CATEGORIELLES,
    CIBLE,
    INDICATEURS,
    NON_RENSEIGNE_NUM,
    NUMERIQUES,
    construire_table,
    creer_preparateur,
    decouper,
    empreinte,
    verifier_empreinte,
)

SORTIES = Path(__file__).resolve().parent / "sorties"
GRAINES = [0, 1, 2, 3, 4]
N_FOLDS = 5
VARIABLES = CATEGORIELLES + NUMERIQUES + NON_RENSEIGNE_NUM + INDICATEURS


## bloc 2 : récupérer les 80 % d'apprentissage (table et découpage du WP5)
def charger_apprentissage(n_accidents=None):
    """Renvoie X et y pour les 80 % d'apprentissage du découpage commun.

    La table (une ligne par accident de métropole) et le découpage 80/20 viennent
    de wp5_analyses/preparation.py. Les 20 % de test ne sont jamais utilisés ici.
    """
    table = construire_table()
    app, test = decouper(table)
    verifier_empreinte(empreinte(test.index))  # même test que les autres WP, sinon erreur

    if n_accidents:
        app = app.sample(n=n_accidents, random_state=42)
    return app[VARIABLES], app[CIBLE].to_numpy()


## bloc 3 : préparer les variables et figer l'arbre
def encodeur():
    """Préparation commune du WP5 (one-hot, moyenne, standardisation), refaite dans chaque fold."""
    return creer_preparateur()


def arbre(poids=None):
    """Arbre volontairement figé : l'optimisation est le sujet de la tâche 3."""
    return DecisionTreeClassifier(
        max_depth=10, min_samples_leaf=50, class_weight=poids, random_state=0
    )


## bloc 4 : les techniques de rééquilibrage
def construire_strategies():
    return {
        "aucune": Pipeline([("prep", encodeur()), ("arbre", arbre())]),
        "poids_de_classe": Pipeline([("prep", encodeur()), ("arbre", arbre("balanced"))]),
        "sur_echantillonnage_1_1": Pipeline(
            [
                ("prep", encodeur()),
                ("reeq", RandomOverSampler(sampling_strategy=1.0, random_state=0)),
                ("arbre", arbre()),
            ]
        ),
        "sous_echantillonnage_1_1": Pipeline(
            [
                ("prep", encodeur()),
                ("reeq", RandomUnderSampler(sampling_strategy=1.0, random_state=0)),
                ("arbre", arbre()),
            ]
        ),
        "sous_echantillonnage_4_5": Pipeline(
            [
                ("prep", encodeur()),
                ("reeq", RandomUnderSampler(sampling_strategy=0.8, random_state=0)),
                ("arbre", arbre()),
            ]
        ),
    }


## bloc 5 : choisir le seuil au meilleur F1 et vérifier les folds
def meilleur_seuil(y, proba):
    """Seuil de probabilité qui donne le meilleur F1 sur les accidents graves."""
    precision, rappel, seuils = precision_recall_curve(y, proba)
    f1 = 2 * precision * rappel / np.maximum(precision + rappel, 1e-12)
    return float(seuils[np.argmax(f1[:-1])])


def verifier_folds(X, y, cv):
    for i, (train, valid) in enumerate(cv.split(X, y)):
        assert not set(X.index[train]) & set(X.index[valid]), f"accident partagé au fold {i}"
        print(
            f"  fold {i} : train={len(train)}  valid={len(valid)}  "
            f"taux Grave train={y[train].mean():.3f}  valid={y[valid].mean():.3f}"
        )


## bloc 6 : lancer et enregistrer l'expérience
def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--echantillon", type=int, help="nombre d'accidents à garder (essai rapide)"
    )
    parser.add_argument("--graines", type=int, default=len(GRAINES), help="nombre de graines")
    args = parser.parse_args()

    SORTIES.mkdir(exist_ok=True)
    X, y = charger_apprentissage(args.echantillon)
    print(f"{len(X)} accidents d'apprentissage, taux Grave = {y.mean():.3f}")

    lignes = []
    for graine in GRAINES[: args.graines]:
        cv = StratifiedKFold(n_splits=N_FOLDS, shuffle=True, random_state=graine)
        print(f"Graine {graine}")
        verifier_folds(X, y, cv)
        for nom, modele in construire_strategies().items():
            debut = time.time()
            proba = cross_val_predict(modele, X, y, cv=cv, method="predict_proba", n_jobs=4)[:, 1]
            duree = time.time() - debut
            seuil = meilleur_seuil(y, proba)
            for fold, (_, valid) in enumerate(cv.split(X, y)):
                pred = (proba[valid] >= seuil).astype(int)
                lignes.append(
                    {
                        "strategie": nom,
                        "graine": graine,
                        "fold": fold,
                        "seuil": seuil,
                        "rappel": recall_score(y[valid], pred),
                        "precision": precision_score(y[valid], pred),
                        "f1": f1_score(y[valid], pred),
                        "pr_auc": average_precision_score(y[valid], proba[valid]),
                        "rappel_seuil_0_5": recall_score(y[valid], proba[valid] >= 0.5),
                        "temps_s": duree,
                    }
                )
            moy_rappel = np.mean([ligne["rappel"] for ligne in lignes[-N_FOLDS:]])
            moy_f1 = np.mean([ligne["f1"] for ligne in lignes[-N_FOLDS:]])
            print(
                f"  {nom:<26} seuil={seuil:.2f}  rappel={moy_rappel:.3f}  F1={moy_f1:.3f}  ({duree:.0f} s)"
            )

    detail = pd.DataFrame(lignes)
    detail.to_csv(SORTIES / "reequilibrage_detail.csv", index=False)
    colonnes = ["rappel", "precision", "f1", "pr_auc", "seuil", "rappel_seuil_0_5", "temps_s"]
    resume = detail.groupby("strategie")[colonnes].agg(["mean", "std"]).round(4)
    resume = resume.sort_values(("rappel", "mean"), ascending=False)
    resume.to_csv(SORTIES / "reequilibrage_resume.csv")
    pd.set_option("display.width", 250, "display.max_columns", 50)
    print(
        detail.groupby("strategie")[colonnes].mean().round(3).sort_values("rappel", ascending=False)
    )


if __name__ == "__main__":
    main()
