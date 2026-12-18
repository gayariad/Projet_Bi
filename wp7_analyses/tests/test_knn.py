import numpy as np
import pandas as pd

from wp7_analyses.knn import (
    colonnes_pour_variables,
    scores_par_seuils,
    validation_croisee,
)


def test_colonnes_pour_variables_garde_encodage_et_indicateur_manquant():
    X = pd.DataFrame(
        columns=[
            "catr_1",
            "catr_2",
            "vma",
            "vma_non_renseigne",
            "col_1",
        ]
    )

    assert colonnes_pour_variables(X, ["catr", "vma"]) == [
        "catr_1",
        "catr_2",
        "vma",
        "vma_non_renseigne",
    ]


def test_scores_par_seuils_choisit_les_voisins_graves_a_un_seuil_inferieur_a_50():
    y = pd.Series([1, 1, 0, 0, 1, 0, 1, 0])
    probabilites = np.array([0.25, 0.4, 0.1, 0.2, 0.3, 0.1, 0.6, 0.2])
    plis = [np.array([0, 1, 2, 3]), np.array([4, 5, 6, 7])]

    scores = scores_par_seuils(y, probabilites, plis, [0.25, 0.5])

    assert scores[0]["f1_moyen"] == 1.0
    assert scores[1]["f1_moyen"] < scores[0]["f1_moyen"]


def test_validation_croisee_calcule_les_scores_pour_chaque_k_et_seuil():
    X = pd.DataFrame({"x": [0.0, 0.1, 0.2, 0.3, 10.0, 10.1, 10.2, 10.3]})
    y = pd.Series([0, 0, 0, 0, 1, 1, 1, 1])

    scores = validation_croisee(
        X,
        y,
        ks=[1, 3],
        distance="manhattan",
        seuils=[0.25, 0.5],
        folds=2,
    )

    assert len(scores) == 4
    assert all(0 <= score["f1_moyen"] <= 1 for score in scores)
