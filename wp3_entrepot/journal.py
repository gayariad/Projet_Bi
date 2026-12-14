"""WP3-09 : contrôle avant chargement, journal de chargement et table des rejets.

Utilisé par construire.py, à trois endroits :
- controler_livraison(t) : relance le contrôle de livraison du WP3-06 avant de construire,
  et arrête tout si un contrôle bloquant échoue ;
- lister_rejets(tables) : les usagers chargés avec au moins une clé -1 (membre « Unknown ») ;
- suivi_chargement(...) : s'utilise à la place de engine.begin(). Dans la même transaction,
  il note le chargement dans entrepot.journal_chargement et les rejets dans entrepot.rejets.
  Si le chargement plante, rien n'est écrit, et une ligne ECHEC est ajoutée au journal.

Aucune ligne n'est retirée de fait_usager (contrat WP2-WP3) : ici, un « rejet » est une ligne
chargée avec une clé -1, à surveiller. Les deux tables gardent l'historique de tous les
chargements : pour le dernier, filtrer sur le plus grand etl_batch_id.
"""

import time
from contextlib import contextmanager

import pandas as pd

from wp3_entrepot.verifier_livraison_wp2 import charger_reference, verifier

SCHEMA = "entrepot"

# clé du fait -> pourquoi elle vaut -1
MOTIFS = {
    "date_id": "date inconnue",
    "lieu_id": "lieu inconnu (dep, com et metropole vides)",
    "conditions_id": "conditions inconnues (lum, atm et col vides)",
    "route_id": "route inconnue (pas de lieu principal, ou attributs tous vides)",
    "vehicule_id": "vehicule inconnu (absent de vehicules, ou attributs tous vides)",
    "usager_id": "profil d'usager inconnu (attributs tous vides)",
}

JOURNAL = """
CREATE TABLE IF NOT EXISTS entrepot.journal_chargement (
    etl_batch_id BIGINT,
    dt_chargement TIMESTAMP,
    table_nom TEXT,
    nb_lignes BIGINT,
    statut TEXT,
    duree_secondes NUMERIC(10, 1),
    commit_git TEXT,
    version_wp2 TEXT,
    message TEXT
)
"""

REJETS = """
CREATE TABLE IF NOT EXISTS entrepot.rejets (
    etl_batch_id BIGINT,
    dt_chargement TIMESTAMP,
    table_source TEXT,
    num_acc TEXT,
    id_vehicule TEXT,
    id_usager TEXT,
    motif TEXT,
    action TEXT
)
"""


def controler_livraison(t):
    """Contrôle de livraison WP3-06 : renvoie la version du WP2, ou arrête le script."""
    reference = charger_reference()
    echecs = [message for statut, message in verifier(t, reference) if statut == "ECHEC"]
    if echecs:
        details = "\n- ".join(echecs)
        raise SystemExit(f"Livraison WP2 refusée, rien n'est écrit :\n- {details}")
    print(f"Livraison {reference['version_wp2']} acceptée (contrôle WP3-06)")
    return reference["version_wp2"]


def lister_rejets(tables):
    """Une ligne par usager et par clé qui vaut -1 dans fait_usager."""
    fait = tables["fait_usager"]
    morceaux = []
    for cle, motif in MOTIFS.items():
        lignes = fait.loc[fait[cle] == -1, ["num_acc", "id_vehicule", "id_usager"]]
        morceaux.append(lignes.assign(motif=f"{cle} = -1 : {motif}"))
    rejets = pd.concat(morceaux, ignore_index=True)
    rejets.insert(0, "table_source", "fait_usager")
    rejets["action"] = "chargee avec la cle -1"

    print(f"Rejets : {len(rejets)} (lignes chargées avec une clé -1)")
    for motif, nombre in rejets["motif"].value_counts().items():
        print(f"  {nombre:>7}  {motif}")
    return rejets


@contextmanager
def suivi_chargement(engine, tables, rejets, version_wp2, commit):
    """Comme engine.begin(), plus le journal et les rejets dans la même transaction."""
    fait = tables["fait_usager"]
    infos = {
        "etl_batch_id": int(fait["etl_batch_id"].iloc[0]),
        "dt_chargement": fait["dt_chargement"].iloc[0],
        "commit_git": commit,
        "version_wp2": version_wp2,
    }
    debut = time.perf_counter()
    try:
        with engine.begin() as conn:
            yield conn
            duree = round(time.perf_counter() - debut, 1)
            journaliser(conn, infos, tables, rejets, duree)
    except Exception as erreur:
        noter_echec(engine, infos, erreur)
        raise


def journaliser(conn, infos, tables, rejets, duree):
    conn.exec_driver_sql(JOURNAL)
    conn.exec_driver_sql(REJETS)

    lignes = [
        {**infos, "table_nom": nom, "nb_lignes": len(df), "statut": "OK"}
        for nom, df in tables.items()
    ]
    journal = pd.DataFrame(lignes).assign(duree_secondes=duree, message=None)
    journal.to_sql("journal_chargement", conn, schema=SCHEMA, if_exists="append", index=False)

    rejets = rejets.assign(etl_batch_id=infos["etl_batch_id"], dt_chargement=infos["dt_chargement"])
    rejets.to_sql("rejets", conn, schema=SCHEMA, if_exists="append", index=False, chunksize=50000)
    print(f"Journal : chargement {infos['etl_batch_id']} noté OK, {len(rejets)} rejets notés")


def noter_echec(engine, infos, erreur):
    """Ajoute une ligne ECHEC au journal, dans une transaction à part (l'autre est annulée)."""
    ligne = {**infos, "table_nom": None, "nb_lignes": None, "statut": "ECHEC"}
    ligne.update(duree_secondes=None, message=str(erreur)[:2000])
    try:
        with engine.begin() as conn:
            conn.exec_driver_sql(JOURNAL)
            echec = pd.DataFrame([ligne])
            # colonnes vides : sans type précis, pandas les enverrait comme du texte
            echec = echec.astype({"nb_lignes": "Int64", "duree_secondes": "Float64"})
            echec.to_sql("journal_chargement", conn, schema=SCHEMA, if_exists="append", index=False)
        print(f"Journal : chargement {infos['etl_batch_id']} noté ECHEC, entrepôt inchangé")
    except Exception as autre:
        print(f"Journal : impossible de noter l'échec ({autre})")
