"""Tests du WP3-09 : contrôle avant chargement, rejets et journal de chargement.

La base est un SQLite en mémoire avec un schéma « entrepot » : pas besoin de PostgreSQL.
"""

from datetime import datetime

import pandas as pd
import pytest
from sqlalchemy import create_engine, event

from wp3_entrepot import journal

LOT = 20261205101500


def tables_de_test():
    fait = pd.DataFrame(
        {
            "fait_usager_id": [1, 2, 3],
            "date_id": [20190101, 20190101, -1],
            "lieu_id": [1, 1, 1],
            "conditions_id": [1, 1, 1],
            "route_id": [1, -1, -1],
            "vehicule_id": [1, 2, 1],
            "usager_id": [1, 1, 1],
            "num_acc": ["201900000001", "201900000002", "201900000003"],
            "id_vehicule": ["1 000", "2 000", "3 000"],
            "id_usager": [None, None, None],
            "etl_batch_id": LOT,
            "dt_chargement": datetime(2026, 12, 5, 10, 15),
        }
    )
    return {"dim_lieu": pd.DataFrame({"lieu_id": [-1, 1]}), "fait_usager": fait}


def base_de_test():
    engine = create_engine("sqlite://")

    # SQLite valide les CREATE TABLE tout de suite par défaut : on lui fait faire de vraies
    # transactions, comme PostgreSQL (recette de la documentation SQLAlchemy)
    @event.listens_for(engine, "connect")
    def schema_entrepot(connexion, _):
        connexion.isolation_level = None
        connexion.execute("ATTACH DATABASE ':memory:' AS entrepot")

    @event.listens_for(engine, "begin")
    def debut_transaction(conn):
        conn.exec_driver_sql("BEGIN")

    return engine


def lire(engine, requete):
    with engine.connect() as conn:
        return pd.read_sql(requete, conn)


def test_lister_rejets():
    rejets = journal.lister_rejets(tables_de_test())
    assert len(rejets) == 3  # 1 date inconnue + 2 routes inconnues
    assert rejets["motif"].str.startswith("route_id = -1").sum() == 2
    assert set(rejets["num_acc"]) == {"201900000002", "201900000003"}
    assert list(rejets.columns) == [
        "table_source",
        "num_acc",
        "id_vehicule",
        "id_usager",
        "motif",
        "action",
    ]


def test_chargement_ok_note_dans_le_journal():
    tables = tables_de_test()
    rejets = journal.lister_rejets(tables)
    engine = base_de_test()

    with journal.suivi_chargement(engine, tables, rejets, "propre-v3", "abc1234") as conn:
        tables["dim_lieu"].to_sql("dim_lieu", conn, schema="entrepot", index=False)

    lignes = lire(engine, "SELECT * FROM entrepot.journal_chargement")
    assert sorted(lignes["table_nom"]) == ["dim_lieu", "fait_usager"]
    assert (lignes["statut"] == "OK").all()
    assert (lignes["etl_batch_id"] == LOT).all()
    assert lire(engine, "SELECT COUNT(*) AS n FROM entrepot.rejets")["n"][0] == 3


def test_chargement_en_echec_annule_tout_et_note_echec():
    tables = tables_de_test()
    rejets = journal.lister_rejets(tables)
    engine = base_de_test()

    with pytest.raises(RuntimeError):
        with journal.suivi_chargement(engine, tables, rejets, "propre-v3", "abc1234") as conn:
            tables["dim_lieu"].to_sql("dim_lieu", conn, schema="entrepot", index=False)
            raise RuntimeError("panne au milieu du chargement")

    lignes = lire(engine, "SELECT * FROM entrepot.journal_chargement")
    assert lignes["statut"].tolist() == ["ECHEC"]
    assert pd.isna(lignes["nb_lignes"][0])
    assert "panne" in lignes["message"][0]
    tables_creees = lire(engine, "SELECT name FROM entrepot.sqlite_master")["name"].tolist()
    assert "dim_lieu" not in tables_creees  # la transaction a bien été annulée
    assert "rejets" not in tables_creees


def test_livraison_refusee_arrete_tout(monkeypatch):
    monkeypatch.setattr(journal, "verifier", lambda t, ref: [("ECHEC", "4 tables attendues")])
    with pytest.raises(SystemExit, match="4 tables attendues"):
        journal.controler_livraison({})


def test_livraison_acceptee(monkeypatch):
    monkeypatch.setattr(journal, "verifier", lambda t, ref: [("OK", "tout va bien")])
    assert journal.controler_livraison({}) == "propre-v3"
