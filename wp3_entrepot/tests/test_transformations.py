"""Tests des transformations propres à l'entrepôt (WP3-08) : dates, vacances, heures, âges, clés.

Lancer depuis la racine du repo :
    python -m pytest wp3_entrepot/tests/test_transformations.py -v

Les tests n'ont pas besoin de la base : ils utilisent de petites tables construites à la main.
"""

from datetime import date
from itertools import pairwise

import pandas as pd
import pytest

from wp3_entrepot.calendrier_scolaire import (
    VACANCES,
    generer_depuis_csv,
    vacances_scolaires,
    zones_en_vacances,
)
from wp3_entrepot.construire import (
    INCONNU,
    TRANCHES_AGE,
    TRANCHES_HORAIRES,
    ajouter_inconnu,
    dim_date,
    dimension,
    jours_feries,
    paques,
    preparer_accidents,
    preparer_usagers,
    rattacher,
    saison,
    tranche_horaire,
)

ANNEES = [2019, 2020, 2021, 2022, 2023, 2024]


# ---------- dates ----------


@pytest.mark.parametrize(
    "annee, attendu",
    [
        (2019, date(2019, 4, 21)),
        (2020, date(2020, 4, 12)),
        (2021, date(2021, 4, 4)),
        (2022, date(2022, 4, 17)),
        (2023, date(2023, 4, 9)),
        (2024, date(2024, 3, 31)),
    ],
)
def test_paques(annee, attendu):
    assert paques(annee) == attendu


def test_jours_feries_2024():
    feries = jours_feries(2024)
    assert len(feries) == 11
    assert len(set(feries)) == 11
    assert date(2024, 4, 1) in feries  # lundi de Pâques
    assert date(2024, 5, 9) in feries  # Ascension
    assert date(2024, 5, 20) in feries  # lundi de Pentecôte
    assert date(2024, 7, 14) in feries


@pytest.fixture(scope="module")
def dd():
    return dim_date(ANNEES)


def test_dim_date_un_jour_par_ligne(dd):
    # 6 ans dont 2 bissextiles (2020, 2024)
    assert len(dd) == 365 * 6 + 2
    assert dd["date_id"].is_unique
    assert dd["date_id"].min() == 20190101
    assert dd["date_id"].max() == 20241231
    assert 20240229 in set(dd["date_id"])


def test_dim_date_colonnes_du_schema(dd):
    attendues = {
        "date_id",
        "date_accident",
        "annee",
        "trimestre",
        "mois",
        "nom_mois",
        "semaine_iso",
        "annee_iso",
        "jour",
        "jour_semaine",
        "nom_jour",
        "nom_jour_en",
        "nom_mois_en",
        "saison_en",
        "est_weekend",
        "est_ferie",
        "saison",
        "vacances_scolaires",
    }
    assert attendues <= set(dd.columns)


def test_dim_date_valeurs(dd):
    ligne = dd.set_index("date_id").loc[20240101]  # lundi 1er janvier 2024
    assert ligne["jour_semaine"] == 1
    assert not ligne["est_weekend"]
    assert ligne["est_ferie"]
    assert ligne["trimestre"] == 1
    assert ligne["nom_mois"] == "janvier"
    assert ligne["saison"] == "hiver"

    samedi = dd.set_index("date_id").loc[20240106]
    assert samedi["jour_semaine"] == 6
    assert samedi["est_weekend"]

    assert dd["jour_semaine"].between(1, 7).all()
    assert dd["trimestre"].between(1, 4).all()
    # 11 fériés par an
    assert dd["est_ferie"].sum() == 11 * 6


def test_semaine_iso_debut_annee(dd):
    # le 1er janvier 2021 (vendredi) est dans la semaine 53 de 2020 en ISO
    ligne = dd.set_index("date_id").loc[20210101]
    assert ligne["semaine_iso"] == 53
    assert ligne["annee_iso"] == 2020
    assert ligne["annee"] == 2021
    # et le 31/12/2024 (mardi) est déjà en semaine 1 de 2025
    ligne = dd.set_index("date_id").loc[20241231]
    assert (ligne["semaine_iso"], ligne["annee_iso"]) == (1, 2025)


def test_semaines_iso_completes(dd):
    # (annee_iso, semaine_iso) : chaque semaine entière a 7 jours
    taille = dd.groupby(["annee_iso", "semaine_iso"]).size()
    assert (taille.iloc[1:-1] == 7).all()


def test_saison():
    assert [saison(m) for m in range(1, 13)] == (
        ["hiver"] * 2 + ["printemps"] * 3 + ["été"] * 3 + ["automne"] * 3 + ["hiver"]
    )


def test_libelles_anglais(dd):
    ligne = dd.set_index("date_id").loc[20240101]
    assert (ligne["nom_jour_en"], ligne["nom_mois_en"], ligne["saison_en"]) == (
        "Monday",
        "January",
        "winter",
    )
    for col in ["nom_jour_en", "nom_mois_en", "saison_en"]:
        assert dd[col].notna().all()
    # une seule traduction par libellé français
    assert (dd.groupby("nom_jour")["nom_jour_en"].nunique() == 1).all()
    assert (dd.groupby("saison")["saison_en"].nunique() == 1).all()


def test_nom_jour(dd):
    jours = dd.set_index("date_id")["nom_jour"]
    assert jours.loc[20240101] == "lundi"
    assert jours.loc[20240107] == "dimanche"
    assert (dd["nom_jour"].isin(["samedi", "dimanche"]) == dd["est_weekend"]).all()


@pytest.mark.parametrize(
    "heure, attendu",
    [
        (0, "nuit"),
        (6, "nuit"),
        (7, "pointe matin"),
        (9, "pointe matin"),
        (10, "journée"),
        (16, "journée"),
        (17, "pointe soir"),
        (19, "pointe soir"),
        (20, "soirée"),
        (23, "soirée"),
    ],
)
def test_tranche_horaire_bornes(heure, attendu):
    assert tranche_horaire(heure) == attendu


def test_tranche_horaire_heure_manquante():
    assert tranche_horaire(float("nan")) == "Unknown"
    assert tranche_horaire(pd.NA) == "Unknown"


def test_tranche_horaire_valeurs_connues():
    # chaque heure tombe dans une tranche de la liste, et une tranche est un seul bloc d'heures
    tranches = [tranche_horaire(h) for h in range(24)]
    assert set(tranches) <= set(TRANCHES_HORAIRES)
    deja_vues = set()
    for avant, apres in pairwise(tranches):
        if apres != avant:
            assert apres not in deja_vues, f"la tranche {apres} est coupée en deux"
            deja_vues.add(avant)


# ---------- vacances scolaires ----------


@pytest.mark.parametrize(
    "jour, attendu",
    [
        ("2019-01-06", True),  # dernier jour des vacances de Noël 2018
        ("2019-01-07", False),  # jour de la rentrée
        ("2019-11-03", True),  # Toussaint 2019
        ("2019-11-04", False),
        ("2023-03-05", True),  # hiver 2023 : seule la zone C est encore en vacances
        ("2023-03-07", False),  # plus aucune zone en vacances
        ("2024-08-15", True),  # été
        ("2024-12-31", True),  # Noël 2024
        ("2024-06-12", False),
    ],
)
def test_vacances_scolaires_dates_connues(jour, attendu):
    assert bool(vacances_scolaires([jour])[0]) is attendu


def test_zones_decalees_en_hiver():
    z = zones_en_vacances(["2024-02-12"]).iloc[0]
    assert (z["A"], z["B"], z["C"]) == (False, False, True)


def test_printemps_2020_zones_b_et_c():
    # vérifié dans le CSV du ministère : C (Paris...) du 4 au 20/04, B du 11 au 27/04
    assert ("2020-04-04", "2020-04-20") in VACANCES["C"]
    assert ("2020-04-11", "2020-04-27") in VACANCES["B"]


def test_generer_depuis_csv_dates_en_utc(tmp_path, capsys):
    # même vacances écrites en heure de Paris et en UTC : le résultat doit être identique
    entete = "Description;Population;Date de début;Date de fin;Académies;Zones;annee_scolaire\n"
    paris = "Vacances de Printemps;-;2020-04-04T00:00:00+02:00;2020-04-20T00:00:00+02:00;"
    utc = "Vacances de Printemps;-;2020-04-03T22:00:00+00:00;2020-04-19T22:00:00+00:00;"
    for nom, ligne in [("paris.csv", paris), ("utc.csv", utc)]:
        (tmp_path / nom).write_text(entete + ligne + "Paris;Zone C;2019-2020\n", encoding="utf-8")

    generer_depuis_csv(tmp_path / "paris.csv", ["2019-2020"])
    sortie_paris = capsys.readouterr().out
    generer_depuis_csv(tmp_path / "utc.csv", ["2019-2020"])
    sortie_utc = capsys.readouterr().out
    assert '("2020-04-04", "2020-04-20")' in sortie_paris
    assert sortie_utc == sortie_paris


def test_periodes_bien_formees():
    for zone, periodes in VACANCES.items():
        assert len(periodes) == 35, zone  # 5 périodes x 7 années scolaires
        for debut, reprise in periodes:
            assert debut < reprise
        # dans l'ordre et sans chevauchement
        for (_, reprise), (debut_suivant, _) in pairwise(periodes):
            assert reprise <= debut_suivant


def test_periodes_couvrent_2019_2024():
    for periodes in VACANCES.values():
        assert periodes[0][0] <= "2019-01-01"
        assert periodes[-1][1] >= "2024-12-31"


def test_dim_date_vacances(dd):
    assert dd["vacances_scolaires"].notna().all()
    par_an = dd.groupby("annee")["vacances_scolaires"].sum()
    # 130 à 160 jours par an avec au moins une zone en vacances
    # (2021 est plus bas : printemps commun aux 3 zones à cause du Covid)
    assert par_an.between(130, 160).all(), par_an.to_dict()


# ---------- heure ----------


def test_preparer_accidents_heure():
    t = {
        "caracteristiques": pd.DataFrame(
            {
                "num_acc": ["202400000001", "202400000002"],
                "annee": [2024, 2024],
                "date_accident": pd.to_datetime(["2024-01-01", "2024-01-02"]),
                "datetime_accident": pd.to_datetime(["2024-01-01 00:15", "2024-01-02 17:45"]),
                "lat": [48.8, 45.7],
                "long": [2.3, 4.8],
            }
        ),
        "lieux": pd.DataFrame(
            {
                "num_acc": ["202400000001", "202400000002", "202400000002"],
                "annee": [2024, 2024, 2024],
                "catr": [1, 3, 4],
                "lieu_principal": [True, True, False],
            }
        ),
    }
    acc = preparer_accidents(t)
    assert len(acc) == 2  # le lieu secondaire n'est pas repris
    assert list(acc["heure"]) == [0, 17]
    assert list(acc["date_id"]) == [20240101, 20240102]


def test_preparer_accidents_heure_vide():
    # datetime_accident vide : heure NULL et tranche "Unknown", sans planter
    t = {
        "caracteristiques": pd.DataFrame(
            {
                "num_acc": ["202400000001"],
                "annee": [2024],
                "date_accident": pd.to_datetime(["2024-01-01"]),
                "datetime_accident": pd.to_datetime([None]),
                "lat": [48.8],
                "long": [2.3],
            }
        ),
        "lieux": pd.DataFrame(
            {"num_acc": ["202400000001"], "annee": [2024], "catr": [1], "lieu_principal": [True]}
        ),
    }
    acc = preparer_accidents(t)
    assert pd.isna(acc.loc[0, "heure"])
    assert pd.isna(acc.loc[0, "heure_accident"])
    assert acc.loc[0, "tranche_horaire"] == "Unknown"
    assert pd.api.types.is_integer_dtype(acc["heure"])


# ---------- âge et tranches d'âge ----------


def usagers_test(annees_naissance, annee=2020):
    n = len(annees_naissance)
    return pd.DataFrame(
        {
            "num_acc": [f"2020000{i:05d}" for i in range(n)],
            "id_usager": pd.array([None] * n, dtype="string"),
            "annee": pd.array([annee] * n, dtype="Int64"),
            "an_nais": pd.array(annees_naissance, dtype="Int64"),
            "doublon_suspect": [False] * n,
        }
    )


@pytest.mark.parametrize(
    "an_nais, age, tranche",
    [
        (2020, 0, "0-14"),  # bébé né l'année de l'accident
        (2006, 14, "0-14"),
        (2005, 15, "15-17"),
        (2003, 17, "15-17"),
        (2002, 18, "18-24"),
        (1996, 24, "18-24"),
        (1995, 25, "25-34"),
        (1946, 74, "65-74"),
        (1945, 75, "75+"),
        (1920, 100, "75+"),
    ],
)
def test_age_et_tranche(an_nais, age, tranche):
    u = preparer_usagers({"usagers": usagers_test([an_nais])})
    assert u.loc[0, "age_accident"] == age
    assert u.loc[0, "tranche_age"] == tranche


def test_age_manquant_ou_impossible_reste_vide():
    # an_nais vide (usager en fuite depuis 2021) ou né après l'accident -> NULL, pas de tranche
    u = preparer_usagers({"usagers": usagers_test([None, 2021])})
    assert u["age_accident"].isna().all()
    assert u["tranche_age"].isna().all()


def test_toutes_les_tranches_sont_atteignables():
    naissances = list(range(1900, 2021))
    u = preparer_usagers({"usagers": usagers_test(naissances)})
    assert set(u["tranche_age"].dropna()) == set(TRANCHES_AGE)


def test_preparer_usagers_ne_perd_aucune_ligne():
    naissances = [1980, 1980, None, 2010]
    u = preparer_usagers({"usagers": usagers_test(naissances)})
    assert len(u) == len(naissances)


# ---------- clés ----------


def test_dimension_cles_1_a_n_et_sans_ligne_vide():
    df = pd.DataFrame(
        {
            "lum": pd.array([1, 1, 2, None], dtype="Int64"),
            "atm": pd.array([1, 1, 3, None], dtype="Int64"),
        }
    )
    dim = dimension(df, ["lum", "atm"], "conditions_id")
    assert list(dim["conditions_id"]) == [1, 2]  # (1,1) et (2,3), la ligne toute vide n'en a pas
    assert dim.columns[0] == "conditions_id"


def test_rattacher_envoie_les_lignes_vides_sur_inconnu():
    df = pd.DataFrame(
        {
            "lum": pd.array([1, 2, None], dtype="Int64"),
            "atm": pd.array([1, 3, None], dtype="Int64"),
        }
    )
    dim = dimension(df, ["lum", "atm"], "conditions_id")
    res = rattacher(df, dim, ["lum", "atm"], "conditions_id")
    assert list(res["conditions_id"]) == [1, 2, INCONNU]
    assert res["conditions_id"].notna().all()


def test_ajouter_inconnu():
    dim = pd.DataFrame(
        {
            "route_id": [1, 2],
            "catr": pd.array([1, 3], dtype="Int64"),
            "libelle_catr_fr": ["Autoroute", "Départementale"],
        }
    )
    res = ajouter_inconnu(dim, "route_id")
    assert res.loc[0, "route_id"] == INCONNU
    assert res.loc[0, "libelle_catr_fr"] == "Unknown"
    assert pd.isna(res.loc[0, "catr"])
    assert res["route_id"].is_unique
    # les codes restent des entiers (sinon ils deviennent du texte dans PostgreSQL)
    assert pd.api.types.is_integer_dtype(res["catr"])


def test_dim_date_avec_inconnu(dd):
    res = ajouter_inconnu(dd, "date_id")
    assert res.loc[0, "date_id"] == INCONNU
    assert len(res) == len(dd) + 1
    assert res["date_id"].is_unique
