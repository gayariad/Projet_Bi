"""Recette de l'entrepôt (WP3-12) : intégrité, cohérence, seuil de 50 000 lignes et 5 KPIs.

Lit l'entrepôt avec le compte lecture, ne modifie rien.
Compare aussi avec les données propres du WP2 et avec les chiffres officiels de l'ONISR.

Lancer depuis la racine du repo :
    python -m wp3_entrepot.recette
    python -m wp3_entrepot.recette --rafraichir   -> relit la base WP2 au lieu du cache

Code de sortie 0 si tout est OK, 1 si au moins un contrôle est KO.
Les résultats sont commentés dans documentation/recette.md.
"""

import argparse
import sys

from sqlalchemy import text

from commun.recuperer_donnees import creer_engine
from wp2_nettoyage.pipeline import donnees_propres

# Chiffres officiels ONISR (bilans définitifs, tués à 30 jours, France métropole + outre-mer)
ONISR_TUES_FRANCE = {2019: 3498, 2020: 2780, 2021: 3219, 2022: 3550, 2023: 3398, 2024: 3432}
# métropole seule, seulement les années où on a trouvé le chiffre dans les bilans
ONISR_TUES_METRO = {2019: 3244, 2023: 3167, 2024: 3193}
ONISR_ACCIDENTS_2019 = {"France": 58840, "métropole": 56016}
ONISR_BLESSES_2019_FRANCE = 74165

DIMENSIONS = {
    "dim_date": "date_id",
    "dim_lieu": "lieu_id",
    "dim_conditions": "conditions_id",
    "dim_route": "route_id",
    "dim_vehicule": "vehicule_id",
    "dim_usager": "usager_id",
}

resultats = []  # (thème, contrôle, attendu, obtenu, ok)


def note(theme, controle, attendu, obtenu, ok=None):
    if ok is None:
        ok = attendu == obtenu
    resultats.append((theme, controle, attendu, obtenu, ok))


def val(conn, sql):
    # une requête qui renvoie une seule valeur
    res = conn.execute(text(sql)).scalar()
    # SUM() renvoie un Decimal, plus simple de tout ramener en int
    return int(res) if res is not None else None


############ intégrité ############


def integrite(conn):
    t = "Intégrité"

    # clés primaires et étrangères bien déclarées dans la base (opti.sql)
    nb_pk = val(
        conn,
        "SELECT COUNT(*) FROM pg_constraint WHERE connamespace = 'entrepot'::regnamespace AND contype = 'p'",
    )
    nb_fk = val(
        conn,
        "SELECT COUNT(*) FROM pg_constraint WHERE connamespace = 'entrepot'::regnamespace AND contype = 'f'",
    )
    note(t, "Clés primaires déclarées", 10, nb_pk)
    note(t, "Clés étrangères déclarées", 7, nb_fk)

    # on revérifie quand même à la main, au cas où une contrainte saute un jour
    for dim, cle in list(DIMENSIONS.items()) + [("fait_usager", "fait_usager_id")]:
        doublons = val(conn, f"SELECT COUNT(*) - COUNT(DISTINCT {cle}) FROM entrepot.{dim}")
        note(t, f"{dim} : clé {cle} unique", 0, doublons)

    for dim, cle in DIMENSIONS.items():
        vides = val(conn, f"SELECT COUNT(*) FROM entrepot.fait_usager WHERE {cle} IS NULL")
        orphelins = val(
            conn,
            f"""SELECT COUNT(*) FROM entrepot.fait_usager f
            LEFT JOIN entrepot.{dim} d ON f.{cle} = d.{cle}
            WHERE d.{cle} IS NULL""",
        )
        inconnu = val(conn, f"SELECT COUNT(*) FROM entrepot.{dim} WHERE {cle} = -1")
        note(t, f"fait_usager.{cle} jamais vide", 0, vides)
        note(t, f"fait_usager.{cle} sans orphelin dans {dim}", 0, orphelins)
        note(t, f"{dim} a sa ligne -1 (Unknown)", 1, inconnu)

    grav_hors_ref = val(
        conn,
        """SELECT COUNT(*) FROM entrepot.fait_usager
        WHERE grav NOT IN (SELECT code FROM entrepot.ref_gravite)""",
    )
    note(t, "grav toujours présent dans ref_gravite", 0, grav_hors_ref)

    # les rejets (clé -1) doivent correspondre à ce qui est noté dans la table rejets
    nb_moins_un = val(
        conn,
        "SELECT COUNT(*) FROM entrepot.fait_usager WHERE "
        + " OR ".join(f"{cle} = -1" for cle in DIMENSIONS.values()),
    )
    dernier = val(conn, "SELECT MAX(etl_batch_id) FROM entrepot.rejets")
    nb_rejets = val(conn, f"SELECT COUNT(*) FROM entrepot.rejets WHERE etl_batch_id = {dernier}")
    note(t, "Usagers à clé -1 = rejets du dernier chargement", nb_moins_un, nb_rejets)


############ cohérence ############


def coherence(conn, wp2):
    t = "Cohérence"

    nb_usagers = val(conn, "SELECT COUNT(*) FROM entrepot.fait_usager")
    nb_acc = val(conn, "SELECT COUNT(DISTINCT num_acc) FROM entrepot.fait_usager")
    note(t, "Usagers : entrepôt = données propres WP2", len(wp2["usagers"]), nb_usagers)
    note(
        t,
        "Accidents : entrepôt = données propres WP2",
        wp2["caracteristiques"]["num_acc"].nunique(),
        nb_acc,
    )

    # chaque usager tombe dans une seule case de gravité, et la bonne
    pas_une_fois = val(
        conn,
        """SELECT COUNT(*) FROM entrepot.fait_usager
        WHERE nb_indemnes + nb_tues + nb_blesses_hospitalises + nb_blesses_legers
              + nb_grav_non_renseignee <> 1""",
    )
    note(t, "Chaque usager compté une seule fois en gravité", 0, pas_une_fois)
    mauvaise_case = val(
        conn,
        """SELECT COUNT(*) FROM entrepot.fait_usager
        WHERE (nb_indemnes = 1 AND grav <> 1) OR (nb_tues = 1 AND grav <> 2)
           OR (nb_blesses_hospitalises = 1 AND grav <> 3) OR (nb_blesses_legers = 1 AND grav <> 4)
           OR (nb_grav_non_renseignee = 1 AND grav <> -1)""",
    )
    note(t, "Compteurs de gravité d'accord avec grav", 0, mauvaise_case)

    # l'année de la date = l'année du fichier BAAC
    mauvaise_annee = val(
        conn,
        """SELECT COUNT(*) FROM entrepot.fait_usager f
        JOIN entrepot.dim_date d ON f.date_id = d.date_id
        WHERE d.annee <> f.annee_source""",
    )
    note(t, "Année de la date = annee_source", 0, mauvaise_annee)

    # tranche horaire recalculée depuis l'heure
    mauvaise_tranche = val(
        conn,
        """SELECT COUNT(*) FROM entrepot.fait_usager
        WHERE tranche_horaire IS DISTINCT FROM CASE
            WHEN heure IS NULL THEN 'Unknown'
            WHEN heure <= 6 THEN 'nuit'
            WHEN heure <= 9 THEN 'pointe matin'
            WHEN heure <= 16 THEN 'journée'
            WHEN heure <= 19 THEN 'pointe soir'
            ELSE 'soirée' END""",
    )
    note(t, "tranche_horaire d'accord avec l'heure", 0, mauvaise_tranche)

    # v_accidents doit retomber sur les mêmes totaux que fait_usager
    note(
        t,
        "v_accidents : accidents = fait_usager",
        nb_acc,
        val(conn, "SELECT SUM(nb_accidents) FROM entrepot.v_accidents"),
    )
    tues_fait = val(conn, "SELECT SUM(nb_tues) FROM entrepot.fait_usager")
    note(
        t,
        "v_accidents : tués = fait_usager",
        tues_fait,
        val(conn, "SELECT SUM(nb_tues) FROM entrepot.v_accidents"),
    )

    # les vues d'Amar enlèvent les copies de doublons : on compare avec fait_usager sans copies
    acc_sans_copie = val(
        conn, "SELECT COUNT(DISTINCT num_acc) FROM entrepot.fait_usager WHERE NOT copie_doublon"
    )
    tues_sans_copie = val(
        conn, "SELECT SUM(nb_tues) FROM entrepot.fait_usager WHERE NOT copie_doublon"
    )
    usagers_sans_copie = val(
        conn, "SELECT COUNT(*) FROM entrepot.fait_usager WHERE NOT copie_doublon"
    )
    for vue in ["v_departement_annee", "v_commune", "v_temporel", "v_route_condition"]:
        note(
            t,
            f"{vue} : accidents = fait_usager sans copies",
            acc_sans_copie,
            val(conn, f"SELECT SUM(nb_accidents) FROM entrepot.{vue}"),
        )
        note(
            t,
            f"{vue} : tués = fait_usager sans copies",
            tues_sans_copie,
            val(conn, f"SELECT SUM(nb_tues) FROM entrepot.{vue}"),
        )
    note(
        t,
        "v_usager_vehicule : usagers = fait_usager sans copies",
        usagers_sans_copie,
        val(conn, "SELECT SUM(nb_usagers) FROM entrepot.v_usager_vehicule"),
    )

    # le dernier chargement s'est bien passé
    statut = conn.execute(
        text(
            """SELECT DISTINCT statut FROM entrepot.journal_chargement
            WHERE etl_batch_id = (SELECT MAX(etl_batch_id) FROM entrepot.journal_chargement)"""
        )
    ).fetchall()
    note(t, "Dernier chargement noté OK dans le journal", "OK", ", ".join(s[0] for s in statut))


############ seuil ############


def seuil(conn):
    t = "Seuil"
    nb_usagers = val(conn, "SELECT COUNT(*) FROM entrepot.fait_usager")
    nb_acc = val(conn, "SELECT COUNT(DISTINCT num_acc) FROM entrepot.fait_usager")
    note(t, "fait_usager : au moins 50 000 lignes", ">= 50000", nb_usagers, nb_usagers >= 50000)
    note(t, "Au moins 50 000 accidents", ">= 50000", nb_acc, nb_acc >= 50000)


############ KPIs ############


def par_annee(conn, mesure, metropole=None):
    # {année: valeur} sur fait_usager (toutes les lignes, comme l'ONISR)
    filtre = ""
    if metropole is not None:
        filtre = f"WHERE l.metropole = {str(metropole).upper()}"
    rows = conn.execute(
        text(
            f"""SELECT d.annee, {mesure}
            FROM entrepot.fait_usager f
            JOIN entrepot.dim_date d ON f.date_id = d.date_id
            JOIN entrepot.dim_lieu l ON f.lieu_id = l.lieu_id
            {filtre}
            GROUP BY d.annee"""
        )
    ).fetchall()
    return {int(a): int(v) for a, v in rows}


def kpis(conn):
    t = "KPI"

    # KPI 01 accidents corporels
    acc = "COUNT(DISTINCT f.num_acc)"
    note(
        t,
        "KPI 01 accidents 2019, France (ONISR)",
        ONISR_ACCIDENTS_2019["France"],
        par_annee(conn, acc)[2019],
    )
    note(
        t,
        "KPI 01 accidents 2019, métropole (ONISR)",
        ONISR_ACCIDENTS_2019["métropole"],
        par_annee(conn, acc, metropole=True)[2019],
    )

    # KPI 02 tués
    tues = par_annee(conn, "SUM(f.nb_tues)")
    for annee, attendu in ONISR_TUES_FRANCE.items():
        note(t, f"KPI 02 tués {annee}, France (ONISR)", attendu, tues.get(annee))
    tues_metro = par_annee(conn, "SUM(f.nb_tues)", metropole=True)
    for annee, attendu in ONISR_TUES_METRO.items():
        note(t, f"KPI 02 tués {annee}, métropole (ONISR)", attendu, tues_metro.get(annee))

    # KPI 03 blessés (hospitalisés + légers)
    blesses = par_annee(conn, "SUM(f.nb_blesses_hospitalises + f.nb_blesses_legers)")
    note(t, "KPI 03 blessés 2019, France (ONISR)", ONISR_BLESSES_2019_FRANCE, blesses[2019])

    # KPI 04 tués par million d'habitants : la vue doit donner la même chose qu'un calcul direct
    # (on compare les sommes, pas la moyenne des taux départementaux)
    direct = conn.execute(
        text(
            """SELECT d.annee, ROUND(SUM(f.nb_tues) * 1000000.0 / MAX(p.pop), 1)
            FROM entrepot.fait_usager f
            JOIN entrepot.dim_date d ON f.date_id = d.date_id
            JOIN entrepot.dim_lieu l ON f.lieu_id = l.lieu_id
            JOIN (SELECT annee, SUM(population) AS pop FROM entrepot.ref_population_dep
                  GROUP BY annee) p ON p.annee = d.annee
            WHERE NOT f.copie_doublon
              AND l.dep IN (SELECT dep FROM entrepot.ref_population_dep)
            GROUP BY d.annee ORDER BY d.annee"""
        )
    ).fetchall()
    vue = conn.execute(
        text(
            """SELECT annee, ROUND(SUM(nb_tues) * 1000000.0 / SUM(population), 1)
            FROM entrepot.v_departement_annee
            WHERE population IS NOT NULL
            GROUP BY annee ORDER BY annee"""
        )
    ).fetchall()
    note(
        t,
        "KPI 04 tués / million d'hab. : vue = calcul direct (6 ans)",
        [float(v) for _, v in direct],
        [float(v) for _, v in vue],
    )
    sans_pop = conn.execute(
        text(
            "SELECT DISTINCT dep FROM entrepot.v_departement_annee WHERE population IS NULL ORDER BY dep"
        )
    ).fetchall()
    note(
        t,
        "KPI 04 départements sans population = seulement les COM",
        "975, 977, 978, 986, 987, 988",
        ", ".join(d[0] for d in sans_pop),
    )

    # KPI 14 répartition temporelle (heatmap jour x heure)
    cases = val(
        conn,
        """SELECT COUNT(*) FROM (SELECT DISTINCT jour_semaine, heure FROM entrepot.v_temporel
        WHERE heure IS NOT NULL) x""",
    )
    note(t, "KPI 14 heatmap : 7 jours x 24 heures remplis", 168, cases)
    note(
        t,
        "KPI 14 somme de la heatmap = accidents sans copies",
        val(
            conn, "SELECT COUNT(DISTINCT num_acc) FROM entrepot.fait_usager WHERE NOT copie_doublon"
        ),
        val(conn, "SELECT SUM(nb_accidents) FROM entrepot.v_temporel"),
    )


############ affichage ############


def afficher():
    theme_courant = None
    for theme, controle, attendu, obtenu, ok in resultats:
        if theme != theme_courant:
            print(f"\n== {theme}")
            theme_courant = theme
        etat = "OK" if ok else "KO"
        print(f"  [{etat}] {controle} : attendu {attendu}, obtenu {obtenu}")

    nb_ko = sum(1 for r in resultats if not r[4])
    print(f"\n{len(resultats)} contrôles, {len(resultats) - nb_ko} OK, {nb_ko} KO")
    return nb_ko


def main():
    parser = argparse.ArgumentParser(description="Recette de l'entrepôt (WP3-12)")
    parser.add_argument(
        "--rafraichir", action="store_true", help="relit la base WP2 au lieu du cache"
    )
    args = parser.parse_args()

    wp2 = donnees_propres(rafraichir=args.rafraichir)
    engine = creer_engine("URL_LECTURE")
    with engine.connect() as conn:
        version = conn.execute(text("SELECT date, commit FROM entrepot.version")).fetchone()
        print(f"Entrepôt chargé le {version[0]:%d/%m/%Y %H:%M}, commit {version[1][:7]}")
        integrite(conn)
        coherence(conn, wp2)
        seuil(conn)
        kpis(conn)
    engine.dispose()

    nb_ko = afficher()
    sys.exit(1 if nb_ko else 0)


if __name__ == "__main__":
    main()
