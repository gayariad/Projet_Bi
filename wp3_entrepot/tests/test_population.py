"""Tests du WP3-10 : libellés et populations INSEE dans dim_lieu et ref_population_dep."""

import pandas as pd

from wp3_entrepot.population import completer_lieu, ref_population_dep

# un petit dim_lieu comme celui de construire.py, avant la ligne -1
LIEU = pd.DataFrame(
    {
        "lieu_id": [1, 2, 3, 4, 5, 6, 7, 8],
        "dep": ["75", "75", "13", "01", "976", "988", "2A", "69"],
        "com": ["75116", "75056", "13055", "01039", "97601", "98818", "2A004", "69123"],
        "metropole": [True, True, True, True, False, False, True, True],
    }
)


def ligne(lieu, com):
    return lieu[lieu["com"] == com].iloc[0]


def test_colonnes_et_lignes():
    lieu = completer_lieu(LIEU)
    assert list(lieu.columns) == [
        "lieu_id",
        "dep",
        "libelle_dep",
        "region",
        "com",
        "libelle_commune",
        "metropole",
        "population_com_2023",
    ]
    assert lieu["lieu_id"].tolist() == LIEU["lieu_id"].tolist()


def test_departement_et_region():
    lieu = completer_lieu(LIEU)
    assert ligne(lieu, "2A004")["libelle_dep"] == "Corse-du-Sud"
    assert ligne(lieu, "2A004")["region"] == "Corse"
    assert ligne(lieu, "75116")["region"] == "Île-de-France"


def test_arrondissement_trouve_directement():
    lieu = completer_lieu(LIEU)
    assert ligne(lieu, "75116")["libelle_commune"] == "Paris 16e Arrondissement"
    assert ligne(lieu, "75116")["population_com_2023"] > 100_000


def test_villes_entieres_somme_des_arrondissements():
    lieu = completer_lieu(LIEU)
    assert ligne(lieu, "75056")["libelle_commune"] == "Paris"
    assert ligne(lieu, "75056")["population_com_2023"] == 2_103_778
    assert ligne(lieu, "13055")["population_com_2023"] == 886_040
    assert ligne(lieu, "69123")["population_com_2023"] == 519_127


def test_ancien_code_via_table_de_passage():
    lieu = completer_lieu(LIEU)
    assert ligne(lieu, "01039")["libelle_commune"] == "Culoz-Béon"
    assert pd.notna(ligne(lieu, "01039")["population_com_2023"])


def test_mayotte_et_collectivites_sans_population():
    lieu = completer_lieu(LIEU)
    mayotte = ligne(lieu, "97601")
    assert mayotte["libelle_dep"] == "Mayotte"
    assert mayotte["libelle_commune"] == "Acoua"
    assert pd.isna(mayotte["population_com_2023"])
    com = ligne(lieu, "98818")
    assert pd.isna(com["libelle_dep"])
    assert pd.isna(com["population_com_2023"])


def test_ref_population_dep():
    pop = ref_population_dep()
    assert len(pop) == 606
    assert not pop.duplicated(["dep", "annee"]).any()
    assert pop.loc[pop["annee"] == 2019, "population"].sum() == 67_257_982
