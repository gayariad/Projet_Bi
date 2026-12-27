"""Construction de l'entrepôt (schéma en étoile) à partir des données propres du WP2.

Suit le schéma final v05 : fait_usager (1 ligne par usager) + 6 dimensions,
plus ref_gravite et la vue v_accidents (hors étoile).

Lancer depuis la racine du repo :
    python -m wp3_entrepot.construire --test    -> construit + vérifie, n'écrit rien
    python -m wp3_entrepot.construire           -> écrit dans entrepot (besoin de URL_ETL_WP3)
"""

import argparse
import subprocess
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd

from commun.recuperer_donnees import RACINE, creer_engine
from wp3_entrepot.calendrier_scolaire import vacances_scolaires
from wp3_entrepot.journal import controler_livraison, lister_rejets, suivi_chargement
from wp3_entrepot.population import completer_lieu, ref_population_dep
from wp2_nettoyage.pipeline import donnees_propres

SCHEMA = "entrepot"

# fichier de Sidi (WP3-04), codes BAAC + libellés fr/en
REF_MODALITES = Path(__file__).parent / "donnees" / "ref_modalites.csv"

# colonnes de chaque dimension
COLONNES_LIEU = ["dep", "com", "metropole"]
COLONNES_ROUTE = [
    "catr",
    "surf",
    "circ",
    "nbv",
    "vosp",
    "prof",
    "plan",
    "infra",
    "situ",
    "vma",
    "agg",
    "int",
]
COLONNES_CONDITIONS = ["lum", "atm", "col"]
COLONNES_USAGER = [
    "place",
    "catu",
    "sexe",
    "tranche_age",
    "trajet",
    "secu1",
    "secu2",
    "secu3",
    "locp",
    "actp",
    "etatp",
]
COLONNES_VEHICULE = ["senc", "catv", "groupe_vehicule", "obs", "obsm", "choc", "manv", "motor"]

# colonnes qui ont droit à un libellé fr/en, par dim
LIBELLES = {
    "dim_route": ["catr", "surf", "int"],
    "dim_conditions": ["lum", "atm", "col"],
    "dim_usager": ["catu", "sexe"],
    "dim_vehicule": ["catv", "obs", "choc", "manv"],
}

# regroupement des catv pour les KPI 21 à 23 (cf notice ONISR pour les codes)
GROUPES_VEHICULE = {
    "vélo": [1, 80],  # 80 = vélo électrique
    "EDPM": [50],  # trottinettes etc. à moteur
    "2RM": [2, 30, 31, 32, 33, 34],  # cyclos, scooters, motos
    "VL": [3, 7],
    "VU": [10],
    "PL": [13, 14, 15, 16, 17],
    "bus/car": [37, 38],
    "autre": [0, 20, 21, 35, 36, 39, 40, 41, 42, 43, 60, 99],  # quads, trains, tram, 3RM...
}

# grav BAAC : 1 indemne, 2 tué, 3 hospitalisé, 4 blessé léger (-1 = pas renseigné)
GRAVITE = {"nb_indemnes": 1, "nb_tues": 2, "nb_blesses_hospitalises": 3, "nb_blesses_legers": 4}

# table ref_gravite du schéma (hors étoile)
REF_GRAVITE = pd.DataFrame(
    {
        "code": [-1, 1, 2, 3, 4],
        "libelle_fr": ["Non renseigné", "Indemne", "Tué", "Blessé hospitalisé", "Blessé léger"],
        "libelle_en": ["Not specified", "Unharmed", "Killed", "Hospitalised", "Slightly injured"],
    }
)

# clé du membre "Unknown" qu'on ajoute dans chaque dimension
INCONNU = -1

MOIS = [
    "janvier",
    "février",
    "mars",
    "avril",
    "mai",
    "juin",
    "juillet",
    "août",
    "septembre",
    "octobre",
    "novembre",
    "décembre",
]

JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]

# libellés anglais (le rapport et les livrables sont en anglais)
MOIS_EN = [
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]
JOURS_EN = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
SAISONS_EN = {"hiver": "winter", "printemps": "spring", "été": "summer", "automne": "autumn"}

TRANCHES_AGE = ["0-14", "15-17", "18-24", "25-34", "35-44", "45-54", "55-64", "65-74", "75+"]
BORNES_AGE = [-1, 14, 17, 24, 34, 44, 54, 64, 74, 120]  # -1 pour que les bébés (0 an) passent


################ dates ################


def paques(annee):
    # algo de Meeus, trouvé sur wikipedia, pas besoin de chercher à comprendre les calculs
    a = annee % 19
    b = annee // 100
    c = annee % 100
    d = b // 4
    e = b % 4
    g = (8 * b + 13) // 25
    h = (19 * a + b - d - g + 15) % 30
    i = c // 4
    k = c % 4
    n = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 19 * n) // 433
    mois = (h + n - 7 * m + 90) // 25
    jour = (h + n - 7 * m + 33 * mois + 19) % 32
    return date(annee, mois, jour)


def jours_feries(annee):
    feries = []
    for mois, jour in [(1, 1), (5, 1), (5, 8), (7, 14), (8, 15), (11, 1), (11, 11), (12, 25)]:
        feries.append(date(annee, mois, jour))

    # les fériés qui bougent dépendent de Pâques
    p = paques(annee)
    feries.append(p + timedelta(days=1))  # lundi de Pâques
    feries.append(p + timedelta(days=39))  # Ascension
    feries.append(p + timedelta(days=50))  # lundi de Pentecôte
    return feries


def saison(mois):
    if mois in (12, 1, 2):
        return "hiver"
    elif mois in (3, 4, 5):
        return "printemps"
    elif mois in (6, 7, 8):
        return "été"
    else:
        return "automne"


def dim_date(annees):
    jours = pd.date_range(f"{min(annees)}-01-01", f"{max(annees)}-12-31")

    feries = []
    for a in annees:
        feries += jours_feries(a)

    d = pd.DataFrame()
    d["date_id"] = jours.strftime("%Y%m%d").astype(int)  # ex 20240131
    d["date_accident"] = jours.date
    d["annee"] = jours.year
    d["trimestre"] = jours.quarter
    d["mois"] = jours.month
    d["nom_mois"] = [MOIS[m - 1] for m in jours.month]
    d["nom_mois_en"] = [MOIS_EN[m - 1] for m in jours.month]
    d["semaine_iso"] = jours.isocalendar().week.to_numpy()
    # année de la semaine ISO : le 01/01/2021 est en semaine 53 de 2020, pas de 2021
    d["annee_iso"] = jours.isocalendar().year.to_numpy()
    d["jour"] = jours.day
    d["jour_semaine"] = jours.day_of_week + 1  # 1 = lundi
    d["nom_jour"] = [JOURS[j] for j in jours.day_of_week]
    d["nom_jour_en"] = [JOURS_EN[j] for j in jours.day_of_week]
    d["est_weekend"] = jours.day_of_week >= 5
    d["est_ferie"] = [j in feries for j in jours.date]
    d["saison"] = [saison(m) for m in jours.month]
    d["saison_en"] = d["saison"].map(SAISONS_EN)
    # au moins une zone (A, B ou C) en vacances, voir calendrier_scolaire.py
    d["vacances_scolaires"] = vacances_scolaires(jours)
    return d


TRANCHES_HORAIRES = ["nuit", "pointe matin", "journée", "pointe soir", "soirée", "Unknown"]


def tranche_horaire(h):
    # attention si l'heure manque, h vaut NaN et toutes les comparaisons sont fausses
    # -> sans ce test on tomberait dans "soirée"
    if pd.isna(h):
        return "Unknown"
    if h <= 6:
        return "nuit"
    elif h <= 9:
        return "pointe matin"
    elif h <= 16:
        return "journée"
    elif h <= 19:
        return "pointe soir"
    else:
        return "soirée"


############ outils pour les dimensions ############


def dimension(df, colonnes, cle):
    """Garde les combinaisons distinctes des colonnes et leur donne un numéro (1, 2, 3...)."""
    # how="all" : une ligne où tout est vide n'a pas sa propre combinaison,
    # elle ira sur le membre Unknown (-1)
    dim = df[colonnes].drop_duplicates().dropna(how="all")
    dim = dim.sort_values(colonnes).reset_index(drop=True)
    dim.insert(0, cle, dim.index + 1)
    return dim


def ajouter_inconnu(dim, cle):
    # la ligne -1 "Unknown" du schéma, toutes les colonnes vides sauf les libellés
    ligne = {}
    for col in dim.columns:
        if col.startswith("libelle_"):
            ligne[col] = "Unknown"
        else:
            ligne[col] = pd.NA
    ligne[cle] = INCONNU

    # Sans ça pandas passe les colonnes en "object" à cause des NA de la ligne -1,
    # et dans Postgres les codes deviendraient du texte. Donc on prend des types
    # qui acceptent les vides (Int64, boolean) et on les garde
    dim = dim.copy()
    for col in dim.columns:
        if pd.api.types.is_bool_dtype(dim[col]):
            dim[col] = dim[col].astype("boolean")
        elif pd.api.types.is_integer_dtype(dim[col]):
            dim[col] = dim[col].astype("Int64")
    inconnu = pd.DataFrame([ligne]).astype(dim.dtypes.to_dict())

    return pd.concat([inconnu, dim], ignore_index=True)


def ajouter_libelles(dim, colonnes, ref):
    for col in colonnes:
        # petite table code -> libellé pour cette variable
        codes = ref[ref["variable"] == col].set_index("code")

        # les codes sont en texte dans ref_modalites, donc on convertit avant de chercher
        code_txt = dim[col].astype("string")

        # on met les libellés juste à droite de la colonne du code, c'est plus lisible
        pos = dim.columns.get_loc(col) + 1
        dim.insert(pos, f"libelle_{col}_fr", code_txt.map(codes["libelle"]))
        dim.insert(pos + 1, f"libelle_{col}_en", code_txt.map(codes["label_en"]))
    return dim


def rattacher(df, dim, colonnes, cle):
    # ajoute la clé de la dimension à chaque ligne (jointure sur les codes)
    # validate="many_to_one" = pandas plante si une combinaison existe 2 fois dans la dim
    res = df.merge(dim[[cle] + colonnes], on=colonnes, how="left", validate="many_to_one")

    # pas trouvé = tout était vide -> membre Unknown, comme ça aucune FK n'est NULL
    res[cle] = res[cle].fillna(INCONNU).astype(int)
    return res


############# préparation des données du WP2 ###############


def preparer_accidents(t):
    # 1 seul lieu par accident : celui marqué lieu_principal par le WP2
    # (sinon les accidents 2023-2024 avec plusieurs lieux seraient comptés 2 fois)
    lieux = t["lieux"]
    lieux = lieux[lieux["lieu_principal"]]
    lieux = lieux.drop(columns=["annee", "lieu_principal"])

    acc = t["caracteristiques"].merge(lieux, on="num_acc", how="left", validate="one_to_one")
    acc = acc.rename(columns={"lat": "latitude", "long": "longitude"})

    acc["date_id"] = acc["date_accident"].dt.strftime("%Y%m%d").astype(int)
    acc["heure_accident"] = acc["datetime_accident"].dt.time
    # 0 à 23, pour la heatmap jour x heure (KPI 14) ; Int64 = reste un entier même si vide
    acc["heure"] = acc["datetime_accident"].dt.hour.astype("Int64")
    acc["tranche_horaire"] = [tranche_horaire(h) for h in acc["datetime_accident"].dt.hour]

    acc = acc.sort_values("num_acc").reset_index(drop=True)
    return acc


def preparer_vehicules(t):
    veh = t["vehicules"].copy()

    # on inverse GROUPES_VEHICULE pour avoir code -> groupe
    groupe_du_code = {}
    for groupe, codes in GROUPES_VEHICULE.items():
        for code in codes:
            groupe_du_code[code] = groupe

    veh["groupe_vehicule"] = veh["catv"].map(groupe_du_code).astype("string")
    return veh


def preparer_usagers(t):
    usagers = t["usagers"]

    # On trie sur toutes les colonnes pour que fait_usager_id soit toujours le même
    # tant que le WP2 ne change pas ses données (cf réponse au contrat, point 7).
    # mergesort = tri stable
    usagers = usagers.sort_values(list(usagers.columns), kind="mergesort")
    usagers = usagers.reset_index(drop=True)

    # copie_doublon : True seulement pour les copies EN PLUS de la 1re ligne.
    # Même comparaison que le WP2 (toutes les colonnes sauf id_usager).
    a_comparer = [c for c in usagers.columns if c != "id_usager" and c != "doublon_suspect"]
    usagers["copie_doublon"] = usagers.duplicated(subset=a_comparer, keep="first")

    # âge = année de l'accident - année de naissance, on vire les valeurs absurdes
    age = usagers["annee"] - usagers["an_nais"]
    usagers["age_accident"] = age.where((age >= 0) & (age <= 120))
    tranche = pd.cut(usagers["age_accident"], bins=BORNES_AGE, labels=TRANCHES_AGE)
    usagers["tranche_age"] = tranche.astype("string")

    return usagers


# ---------- tables de faits ----------


def fait_usager(usagers, accidents, vehicules):
    # on récupère ce qui vient de l'accident, puis la clé du véhicule
    cols_acc = ["num_acc", "date_id", "lieu_id", "conditions_id", "route_id"]
    cols_acc += ["heure_accident", "heure", "tranche_horaire", "latitude", "longitude"]
    cols_acc += ["coordonnees_suspectes", "vma_suspecte"]
    df = usagers.merge(accidents[cols_acc], on="num_acc", how="left", validate="many_to_one")

    cles_veh = vehicules[["num_acc", "id_vehicule", "vehicule_id"]]
    df = df.merge(cles_veh, on=["num_acc", "id_vehicule"], how="left", validate="many_to_one")
    # usager dont le véhicule n'existe pas dans la table véhicules -> Unknown
    df["vehicule_id"] = df["vehicule_id"].fillna(INCONNU).astype(int)

    # grav vide (419 usagers) -> -1, comme ça elle pointe toujours sur ref_gravite
    df["grav"] = df["grav"].fillna(-1).astype(int)

    # Compteurs à 0/1 => dans Power BI une simple somme donne le nb de tués, de blessés...
    for colonne, code in GRAVITE.items():
        df[colonne] = (df["grav"] == code).astype(int)
    df["nb_grav_non_renseignee"] = (df["grav"] == -1).astype(int)

    # pour savoir de quel chargement vient la ligne
    now = datetime.now()
    df["etl_batch_id"] = int(now.strftime("%Y%m%d%H%M%S"))
    df["dt_chargement"] = now

    df.insert(0, "fait_usager_id", df.index + 1)

    colonnes = [
        "fait_usager_id",
        "date_id",
        "lieu_id",
        "conditions_id",
        "route_id",
        "vehicule_id",
        "usager_id",
        "num_acc",
        "id_vehicule",
        "id_usager",
        "annee",
        "heure_accident",
        "heure",
        "tranche_horaire",
        "grav",
        "nb_indemnes",
        "nb_tues",
        "nb_blesses_hospitalises",
        "nb_blesses_legers",
        "nb_grav_non_renseignee",
        "age_accident",
        "doublon_suspect",
        "copie_doublon",
        "latitude",
        "longitude",
        "coordonnees_suspectes",
        "vma_suspecte",
        "etl_batch_id",
        "dt_chargement",
    ]
    df = df[colonnes].rename(columns={"annee": "annee_source"})
    return df


# Vue v_accidents du schéma : 1 ligne par accident, calculée depuis fait_usager.
# gravite_max = la pire gravité de l'accident. On ne peut pas faire MAX(grav) parce que
# les codes ne sont pas dans l'ordre (2 = tué, 3 = hospitalisé, 4 = léger, 1 = indemne),
# donc on passe par un rang : 1 tué, 2 hospitalisé, 3 léger, 4 indemne, 5 pas renseigné.
# Les indicateurs has_pedestrian, has_2rm, has_edpm (du KPI 21 à 23), calculés hors les 
# doublons (copie_doublon) ainsi : 1 = présence, 0 = absence confirmée, NULL = indéterminé
# (au moins un -1 ou NULL sans aucun cas positif).
# Les 4009 véhicules sans usager ne sont pas dans fait_usager donc ils ne sont pas 
# pris en compte dans has_2rm et has_edpm.
VUE_ACCIDENTS = """
CREATE VIEW entrepot.v_accidents AS
SELECT
    f.num_acc,
    MIN(f.date_id) AS date_id,
    MIN(d.jour) AS jour,
    MIN(d.mois) AS mois,
    MIN(d.annee) AS annee,
    COUNT(DISTINCT f.num_acc) AS nb_accidents,
    COUNT(DISTINCT f.id_vehicule) AS nb_vehicules,
    COUNT(*) AS nb_usagers,
    SUM(f.nb_tues) AS nb_tues,
    SUM(f.nb_blesses_hospitalises) AS nb_blesses_hospitalises,
    SUM(f.nb_blesses_legers) AS nb_blesses_legers,
    SUM(f.nb_indemnes) AS nb_indemnes,
    CASE MIN(CASE f.grav WHEN 2 THEN 1 WHEN 3 THEN 2 WHEN 4 THEN 3 WHEN 1 THEN 4 ELSE 5 END)
        WHEN 1 THEN 2
        WHEN 2 THEN 3
        WHEN 3 THEN 4
        WHEN 4 THEN 1
        ELSE -1
    END AS gravite_max,
    CASE
        WHEN BOOL_OR(NOT f.copie_doublon AND u.catu = 3) THEN 1
        WHEN BOOL_OR(NOT f.copie_doublon AND (f.usager_id = -1 OR u.catu = -1 OR u.catu IS NULL)) THEN NULL
        ELSE 0
    END AS has_pedestrian,
    CASE
        WHEN BOOL_OR(NOT f.copie_doublon AND v.groupe_vehicule = '2RM') THEN 1
        WHEN BOOL_OR(NOT f.copie_doublon AND (f.vehicule_id = -1 OR v.groupe_vehicule IS NULL)) THEN NULL
        ELSE 0
    END AS has_2rm,
    CASE 
        WHEN BOOL_OR(NOT f.copie_doublon AND v.groupe_vehicule = 'EDPM') THEN 1
        WHEN BOOL_OR(NOT f.copie_doublon AND (f.vehicule_id = -1 OR v.groupe_vehicule IS NULL)) THEN NULL
        ELSE 0
    END AS has_edpm
FROM entrepot.fait_usager f
LEFT JOIN entrepot.dim_usager u ON f.usager_id = u.usager_id
LEFT JOIN entrepot.dim_vehicule v ON f.vehicule_id = v.vehicule_id
LEFT JOIN entrepot.dim_date d ON f.date_id = d.date_id
GROUP BY f.num_acc
"""


########## assemblage #############


def construire(t):
    ref = pd.read_csv(REF_MODALITES, sep=";", dtype=str, keep_default_na=False)

    accidents = preparer_accidents(t)
    vehicules = preparer_vehicules(t)
    usagers = preparer_usagers(t)

    tables = {}
    tables["dim_date"] = dim_date(sorted(accidents["annee"].unique()))
    tables["dim_lieu"] = dimension(accidents, COLONNES_LIEU, "lieu_id")
    tables["dim_route"] = dimension(accidents, COLONNES_ROUTE, "route_id")
    tables["dim_conditions"] = dimension(accidents, COLONNES_CONDITIONS, "conditions_id")
    tables["dim_usager"] = dimension(usagers, COLONNES_USAGER, "usager_id")
    tables["dim_vehicule"] = dimension(vehicules, COLONNES_VEHICULE, "vehicule_id")

    # chaque ligne récupère ses clés de dimension
    accidents = rattacher(accidents, tables["dim_lieu"], COLONNES_LIEU, "lieu_id")
    accidents = rattacher(accidents, tables["dim_route"], COLONNES_ROUTE, "route_id")
    accidents = rattacher(accidents, tables["dim_conditions"], COLONNES_CONDITIONS, "conditions_id")
    vehicules = rattacher(vehicules, tables["dim_vehicule"], COLONNES_VEHICULE, "vehicule_id")
    usagers = rattacher(usagers, tables["dim_usager"], COLONNES_USAGER, "usager_id")

    # libellés après les rattachements (sinon les colonnes en plus gênent les jointures)
    for nom_dim, colonnes in LIBELLES.items():
        tables[nom_dim] = ajouter_libelles(tables[nom_dim], colonnes, ref)

    # dim_lieu : libellés et population INSEE (WP3-10, voir population.py)
    lieu = completer_lieu(tables["dim_lieu"])

    # et enfin la ligne -1 "Unknown" dans chaque dimension
    tables["dim_date"] = ajouter_inconnu(tables["dim_date"], "date_id")
    tables["dim_lieu"] = ajouter_inconnu(lieu, "lieu_id")
    tables["dim_route"] = ajouter_inconnu(tables["dim_route"], "route_id")
    tables["dim_conditions"] = ajouter_inconnu(tables["dim_conditions"], "conditions_id")
    tables["dim_usager"] = ajouter_inconnu(tables["dim_usager"], "usager_id")
    tables["dim_vehicule"] = ajouter_inconnu(tables["dim_vehicule"], "vehicule_id")

    tables["fait_usager"] = fait_usager(usagers, accidents, vehicules)
    tables["ref_gravite"] = REF_GRAVITE
    tables["ref_modalites"] = ref
    tables["ref_population_dep"] = ref_population_dep()
    return tables


def verifier(t, tables):
    """Si un de ces contrôles rate, on n'écrit rien dans la base."""
    fu = tables["fait_usager"]
    erreurs = []

    if len(fu) != len(t["usagers"]):
        erreurs.append(
            f"fait_usager : {len(fu)} lignes alors qu'il y a {len(t['usagers'])} usagers"
        )
    if fu["num_acc"].nunique() != t["caracteristiques"]["num_acc"].nunique():
        erreurs.append("des accidents n'ont aucun usager dans fait_usager")
    if len(fu) < 50000:
        erreurs.append("moins de 50 000 lignes (minimum demandé par le sujet)")

    # chaque usager doit tomber dans une seule case de gravité
    compteurs = list(GRAVITE) + ["nb_grav_non_renseignee"]
    if (fu[compteurs].sum(axis=1) != 1).any():
        erreurs.append("des usagers ne sont pas comptés une fois et une seule")

    # FK jamais vides (au pire -1) et qui existent bien dans leur dimension
    fk = {
        "date_id": "dim_date",
        "lieu_id": "dim_lieu",
        "conditions_id": "dim_conditions",
        "route_id": "dim_route",
        "vehicule_id": "dim_vehicule",
        "usager_id": "dim_usager",
    }
    for cle, nom_dim in fk.items():
        if fu[cle].isna().any():
            erreurs.append(f"fait_usager.{cle} a des valeurs vides")
        elif not fu[cle].isin(tables[nom_dim][cle]).all():
            erreurs.append(f"fait_usager.{cle} pointe vers des lignes absentes de {nom_dim}")
    if not fu["grav"].isin(REF_GRAVITE["code"]).all():
        erreurs.append("fait_usager.grav a des codes absents de ref_gravite")
    if not fu["tranche_horaire"].isin(TRANCHES_HORAIRES).all():
        erreurs.append("fait_usager.tranche_horaire a des valeurs inattendues")

    # la 1re colonne de chaque dim / fait = sa clé, elle doit être unique
    for nom, table in tables.items():
        if nom.startswith("dim_") or nom.startswith("fait_"):
            cle = table.columns[0]
            if table[cle].duplicated().any():
                erreurs.append(f"{nom} : clé {cle} en double")

    if erreurs:
        raise ValueError("Vérifications KO :\n- " + "\n- ".join(erreurs))


def hash_commit():
    # pour savoir avec quelle version du code l'entrepôt a été construit
    try:
        res = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=RACINE, capture_output=True, text=True, check=True
        )
        return res.stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "inconnu"


def main():
    parser = argparse.ArgumentParser(description="Construit le schéma entrepot")
    parser.add_argument("--test", action="store_true", help="construit et vérifie sans écrire")
    parser.add_argument("--rafraichir", action="store_true", help="relit la base au lieu du cache")
    args = parser.parse_args()

    t = donnees_propres(rafraichir=args.rafraichir)
    version_wp2 = controler_livraison(t)  # WP3-09 : contrôle de livraison WP3-06
    tables = construire(t)
    verifier(t, tables)
    rejets = lister_rejets(tables)  # WP3-09

    for nom, df in tables.items():
        print(f"{SCHEMA}.{nom:<16}{len(df):>9} lignes  {df.shape[1]:>3} colonnes")

    if args.test:
        print("Mode test, rien n'est écrit")
        return

    # une seule transaction, si ça plante en route rien n'est modifié
    # suivi_chargement (WP3-09) = engine.begin() + journal_chargement et rejets
    engine = creer_engine("URL_ETL_WP3")
    with suivi_chargement(engine, tables, rejets, version_wp2, hash_commit()) as conn:
        # la vue dépend de fait_usager, Postgres refuse de remplacer la table si la vue existe
        noms_tables = ", ".join(f"{SCHEMA}.{nom}" for nom in tables)
        conn.exec_driver_sql(f"DROP TABLE IF EXISTS {noms_tables} CASCADE;")

        for nom, df in tables.items():
            df.to_sql(nom, conn, schema=SCHEMA, if_exists="replace", index=False, chunksize=50000)

        conn.exec_driver_sql(VUE_ACCIDENTS)

        # Contraintes, index et vues analytiques
        chemin_opti = Path(__file__).parent / "opti.sql"
        conn.exec_driver_sql(chemin_opti.read_text(encoding="utf-8"))

        version = pd.DataFrame([{"date": datetime.now(), "commit": hash_commit()}])
        version.to_sql("version", conn, schema=SCHEMA, if_exists="replace", index=False)
    engine.dispose()

    print("Entrepôt écrit, commit", hash_commit()[:7])


if __name__ == "__main__":
    main()