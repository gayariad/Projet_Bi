"""Tests des fichiers INSEE préparés pour l'entrepôt (WP3-05).

Ils lisent les CSV de wp3_entrepot/donnees/ : pas besoin de la base ni des fichiers INSEE bruts.

    python -m pytest wp3_entrepot/tests/test_insee.py -q
"""

import pandas as pd
import pytest

from wp3_entrepot.preparer_insee import SORTIE_COM, SORTIE_DEP, SORTIE_PASSAGE, statut_annee

DEP_ATTENDUS = (
    {f"{i:02d}" for i in range(1, 96) if i != 20} | {"2A", "2B"} | {"971", "972", "973", "974"}
) | {"976"}


@pytest.fixture(scope="module")
def dep():
    return pd.read_csv(SORTIE_DEP, sep=";", dtype={"dep": str, "reg": str})


@pytest.fixture(scope="module")
def com():
    return pd.read_csv(SORTIE_COM, sep=";", dtype={"com": str, "dep": str})


@pytest.fixture(scope="module")
def passage():
    return pd.read_csv(SORTIE_PASSAGE, sep=";", dtype={"codgeo_ini": str, "codgeo_2025": str})


# ---------- population par département ----------


def test_une_ligne_par_departement_et_par_annee(dep):
    assert len(dep) == 101 * 6
    assert not dep.duplicated(["dep", "annee"]).any()
    assert sorted(dep["annee"].unique()) == list(range(2019, 2025))


def test_codes_departement_en_texte(dep):
    for annee, groupe in dep.groupby("annee"):
        assert set(groupe["dep"]) == DEP_ATTENDUS, annee
    assert dep["dep"].str.len().between(2, 3).all()


def test_populations_positives(dep):
    assert dep["population"].notna().all()
    assert (dep["population"] > 0).all()


def test_total_france_2019(dep):
    # total "France métropolitaine et DOM" de l'onglet 2019 du fichier INSEE
    assert dep.loc[dep["annee"] == 2019, "population"].sum() == 67_257_982


def test_statuts(dep):
    statut = dep.set_index(["dep", "annee"])["statut"]
    assert statut[("75", 2023)] == "definitif"
    assert (dep.loc[dep["annee"] == 2024, "statut"] == "provisoire").all()
    assert (dep.loc[dep["dep"] == "976", "statut"] == "provisoire").all()


def test_region_renseignee_sauf_mayotte(dep):
    sans_region = set(dep.loc[dep["reg"].isna(), "dep"])
    assert sans_region == {"976"}


# ---------- population par commune ----------


def test_communes_uniques_et_codes_sur_5_caracteres(com):
    assert com["com"].is_unique
    assert com["com"].str.len().eq(5).all()
    assert com["com"].str.startswith("2A").any() and com["com"].str.startswith("2B").any()


def test_total_communes(com):
    # somme des populations municipales = total des départements du fichier INSEE
    assert len(com) == 34_900
    assert com["population_municipale"].sum() == 68_094_280


# ---------- table de passage ----------


def test_passage_complet(passage):
    assert passage["codgeo_ini"].notna().all() and passage["codgeo_2025"].notna().all()
    scindees = passage.loc[passage["nb_correspondances"] > 1, "codgeo_ini"].nunique()
    assert scindees == 23


def test_codes_2025_absents_des_populations(passage, com):
    # attendus : Paris, Lyon, Marseille (populations par arrondissement) et Mayotte (976xx)
    absents = set(passage["codgeo_2025"]) - set(com["com"])
    assert {"75056", "13055", "69123"} <= absents
    assert all(c in {"75056", "13055", "69123"} or c.startswith("976") for c in absents)


# ---------- fonction ----------


@pytest.mark.parametrize(
    "note, attendu",
    [
        ("Source : Insee - Estimations de population", "definitif"),
        (
            "Source : Insee - Estimations de population (résultats définitifs arrêtés fin 2023)",
            "definitif",
        ),
        (
            "Source : Insee - Estimations de population (résultats provisoires arrêtés fin 2025)",
            "provisoire",
        ),
        (
            "Source : Insee - Estimations de population (résultats précoces arrêtés fin 2025)",
            "precoce",
        ),
    ],
)
def test_statut_annee(note, attendu):
    assert statut_annee(note) == attendu
