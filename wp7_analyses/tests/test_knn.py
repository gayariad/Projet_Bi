from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
from sklearn.metrics import f1_score
from sklearn.model_selection import StratifiedKFold, train_test_split
from sklearn.neighbors import KNeighborsClassifier

from wp7_analyses import knn
from wp7_analyses.knn import (
    agreger_graines,
    colonnes_pour_variables,
    echantillon_stratifie,
    generer_predictions,
    predire,
    rechercher_parametres,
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


def donnees_fictives(n=200):
    rng = np.random.default_rng(0)
    y = pd.Series((np.arange(n) % 4 == 0).astype(int))
    X = pd.DataFrame({"a": rng.normal(size=n) + y, "b": rng.normal(size=n)})
    return X, y


def rechercher(X, y, **options):
    return rechercher_parametres(
        X,
        y,
        tailles=[100],
        ks=[1, 3],
        distances=["euclidean", "manhattan"],
        listes_variables={"a_seule": ["a"], "toutes": ["a", "b"]},
        seuils=[0.25, 0.5],
        folds=2,
        **options,
    )


def test_graine_par_defaut_reproduit_le_tirage_et_les_plis_de_la_graine_42():
    X, y = donnees_fictives()
    # Reference calculee sans passer par knn.py, avec 42 ecrit en dur comme avant.
    X_ref, _, y_ref, _ = train_test_split(X, y, train_size=100, stratify=y, random_state=42)
    X_ech, y_ech = echantillon_stratifie(X, y, 100)
    pd.testing.assert_frame_equal(X_ech, X_ref.astype(np.float32))
    pd.testing.assert_series_equal(y_ech, y_ref.astype(int))

    plis = StratifiedKFold(n_splits=2, shuffle=True, random_state=42).split(X_ech, y_ech)
    f1 = []
    for app, val in plis:
        modele = KNeighborsClassifier(n_neighbors=3).fit(X_ech.iloc[app], y_ech.iloc[app])
        f1.append(f1_score(y_ech.iloc[val], modele.predict(X_ech.iloc[val])))
    score = validation_croisee(X_ech, y_ech, ks=[3], seuils=[0.5], folds=2)[0]
    assert score["f1_moyen"] == pytest.approx(np.mean(f1))

    defaut = rechercher(X, y).drop(columns="duree_cv_s")
    explicite = rechercher(X, y, graine=42).drop(columns="duree_cv_s")
    pd.testing.assert_frame_equal(defaut, explicite)


def test_une_autre_graine_change_l_echantillon():
    X, y = donnees_fictives()
    X_42, _ = echantillon_stratifie(X, y, 100)
    X_7, _ = echantillon_stratifie(X, y, 100, graine=7)
    assert set(X_42.index) != set(X_7.index)


def test_agregation_donne_une_ligne_par_configuration_et_seuil():
    X, y = donnees_fictives()
    detail = pd.concat([rechercher(X, y, graine=g) for g in (42, 7, 123)])
    agrege = agreger_graines(detail)

    # 1 taille x 2 listes x 2 distances x 2 K x 2 seuils
    assert len(agrege) == 16
    assert len(detail) == 3 * 16
    assert (agrege["nb_graines"] == 3).all()
    assert agrege["f1_moyen"].is_monotonic_decreasing

    ligne = agrege.iloc[0]
    cles = ["echantillon", "variables", "nb_colonnes_encodees", "k", "distance", "seuil"]
    f1 = detail.loc[(detail[cles] == ligne[cles]).all(axis=1), "f1_moyen"]
    assert ligne["f1_moyen"] == pytest.approx(f1.mean())
    assert ligne["f1_ecart_type_graines"] == pytest.approx(f1.std())
    assert ligne["f1_min_graine"] == f1.min()
    assert ligne["f1_max_graine"] == f1.max()


def test_predire_applique_le_seuil_a_la_part_de_voisins_graves():
    X, y = donnees_fictives()
    X_app, y_app, X_test = X.iloc[:150], y.iloc[:150], X.iloc[150:]
    modele = KNeighborsClassifier(n_neighbors=11).fit(X_app, y_app)
    attendu = (modele.predict_proba(X_test)[:, 1] >= 0.3).astype(int)

    predictions = predire(X_app, y_app, X_test, k=11, seuil=0.3)

    assert predictions["num_acc"].tolist() == X_test.index.tolist()
    assert predictions["prediction"].tolist() == attendu.tolist()
    assert set(attendu) == {0, 1}


def test_generer_predictions_ecrit_num_acc_et_prediction(tmp_path, monkeypatch):
    X, y = donnees_fictives(400)
    X.index = pd.Index([f"2024{i:08d}" for i in range(400)], name="num_acc")
    y.index = X.index
    ta = SimpleNamespace(X_app=X.iloc[:300], y_app=y.iloc[:300], X_test=X.iloc[300:])
    monkeypatch.setattr(knn, "table_analyse", lambda: ta)
    monkeypatch.setitem(knn.LISTES_VARIABLES, "toutes", ["a", "b"])

    sortie = tmp_path / "sorties" / "predictions.csv"
    generer_predictions(sortie)

    csv = pd.read_csv(sortie, dtype={"num_acc": str})
    assert list(csv.columns) == ["num_acc", "prediction"]
    assert csv["num_acc"].tolist() == ta.X_test.index.tolist()
    assert csv["prediction"].isin([0, 1]).all()
