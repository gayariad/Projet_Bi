"""Tests de la vue entrepot.v_accidents (WP3-11) : dates et indicateurs pour piéton, 2RM et EDPM.
La base est un SQLite en mémoire avec un schéma « entrepot ».
On lance depuis la racine avec : python -m pytest wp3_entrepot/tests/test_v_accidents.py -v
"""

import pandas as pd
import pytest
from sqlalchemy import create_engine, event

from wp3_entrepot.construire import VUE_ACCIDENTS


def tables_de_test():
    dim_date = pd.DataFrame(
        {
            "date_id": [20240115],
            "jour": [15],
            "mois": [1],
            "annee": [2024],
        }
    )
    # catu : 1 = conducteur, 3 = piéton, -1 ou NULL = inconnu
    dim_usager = pd.DataFrame(
        {
            "usager_id": [-1, 1, 2, 3, 4],
            "catu": [None, 1, 3, -1, None],
        }
    )
    dim_vehicule = pd.DataFrame(
        {
            "vehicule_id": [-1, 1, 2, 3, 4],
            "groupe_vehicule": [None, "VL", "2RM", "EDPM", None],
        }
    )
    fait_usager = pd.DataFrame(
        [
            # Cas simple d'un conducteur de voiture, on attend (0, 0, 0)
            ("acc_aucun", 20240115, "V1", 1, 1, 1, 0, 0, 0, 1, False),
            # Ici, un piéton, un 2RM et un EDPM, on attend (1, 1, 1)
            ("acc_tous_les_cas", 20240115, "V1", 2, 2, 3, 0, 1, 0, 0, False),
            ("acc_tous_les_cas", 20240115, "V2", 1, 3, 4, 0, 0, 1, 0, False),
            # Clés inconnues -1, on attend (NULL, NULL, NULL)
            ("acc_cles_inconnues", 20240115, "V1", -1, -1, 1, 0, 0, 0, 1, False),
            # Valeurs inconnues avec catu = -1 et groupe_vehicule NULL, on attend (NULL, NULL, NULL)
            ("acc_vals_inconnues", 20240115, "V1", 3, 4, 1, 0, 0, 0, 1, False),
            # Cas d'un inconnu + un cas positif : le 1 doit l'emporter, on attend (1, 1, 1)
            ("acc_inconnu_pos", 20240115, "V1", -1, -1, 1, 0, 0, 0, 1, False),
            ("acc_inconnu_pos", 20240115, "V2", 2, 2, 2, 1, 0, 0, 0, False),
            ("acc_inconnu_pos", 20240115, "V3", 1, 3, 4, 0, 0, 1, 0, False),
            # Les cas positifs dans des doublons (True), ignorés et on attend (0, 0, 0)
            ("acc_doublon_pos", 20240115, "V1", 1, 1, 1, 0, 0, 0, 1, False),
            ("acc_doublon_pos", 20240115, "V2", 2, 2, 3, 0, 1, 0, 0, True),
            ("acc_doublon_pos", 20240115, "V3", 1, 3, 4, 0, 0, 1, 0, True),
            # La ligne inconnue est un doublon (True), ignorée et on attend (0, 0, 0)
            ("acc_doublon_inconnu", 20240115, "V1", 1, 1, 1, 0, 0, 0, 1, False),
            ("acc_doublon_inconnu", 20240115, "V2", -1, -1, 1, 0, 0, 0, 1, True),
        ],
        columns=[
            "num_acc",
            "date_id",
            "id_vehicule",
            "usager_id",
            "vehicule_id",
            "grav",
            "nb_tues",
            "nb_blesses_hospitalises",
            "nb_blesses_legers",
            "nb_indemnes",
            "copie_doublon",
        ],
    )
    return {
        "dim_date": dim_date,
        "dim_usager": dim_usager,
        "dim_vehicule": dim_vehicule,
        "fait_usager": fait_usager,
    }


def base_de_test():
    engine = create_engine("sqlite://")

    @event.listens_for(engine, "connect")
    def schema_entrepot(connexion, _):
        connexion.execute("ATTACH DATABASE ':memory:' AS entrepot")

    return engine


@pytest.fixture(scope="module")
def v_accidents():
    engine = base_de_test()
    tables = tables_de_test()

    # BOOL_OR etant un agregat POSTGRESQL, on ne peut pas l'utiliser dans une vue SQLite. On remplace donc par MAX() pour les tests.
    sql_sqlite = VUE_ACCIDENTS.replace("BOOL_OR(", "MAX(")

    with engine.begin() as conn:
        for nom, df in tables.items():
            df.to_sql(nom, conn, schema="entrepot", index=False)
        conn.exec_driver_sql(sql_sqlite)
        df_vue = pd.read_sql("SELECT * FROM entrepot.v_accidents", conn)

    engine.dispose()
    return df_vue.set_index("num_acc")


def test_colonnes_date(v_accidents):
    ligne = v_accidents.loc["acc_aucun"]
    assert ligne["date_id"] == 20240115
    assert (ligne["jour"], ligne["mois"], ligne["annee"]) == (15, 1, 2024)


@pytest.mark.parametrize(
    "num_acc, attendu",
    [
        ("acc_aucun", (0, 0, 0)),
        ("acc_tous_les_cas", (1, 1, 1)),
        ("acc_cles_inconnues", (None, None, None)),
        ("acc_vals_inconnues", (None, None, None)),
        ("acc_inconnu_pos", (1, 1, 1)),
        ("acc_doublon_pos", (0, 0, 0)),
        ("acc_doublon_inconnu", (0, 0, 0)),
    ],
)
def test_indicateurs(v_accidents, num_acc, attendu):
    ligne = v_accidents.loc[num_acc]
    obtenu = tuple(
        None if pd.isna(ligne[c]) else int(ligne[c])
        for c in ("has_pedestrian", "has_2rm", "has_edpm")
    )
    assert obtenu == attendu
