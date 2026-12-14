"""Calendrier des vacances scolaires (WP3-08), pour la colonne dim_date.vacances_scolaires.

Source : ministère de l'Éducation nationale, jeu « Calendrier scolaire »
(data.education.gouv.fr, fr-en-calendrier-scolaire), export CSV du 06/12/2026.
Les dates sont recopiées ici, dans le code, parce que le dépôt n'accepte aucun fichier
de données (ni CSV, ni Excel). Pour les régénérer : voir generer_depuis_csv() en bas.

Règles retenues :
- zones A, B et C de métropole seulement (la Corse et l'outre-mer ont leur propre calendrier) ;
- 5 périodes par an : Toussaint, Noël, hiver, printemps, été (dates des élèves) ;
- le pont de l'Ascension n'est pas compté comme des vacances ;
- (debut, reprise) : debut = 1er jour de vacances, reprise = jour de la rentrée,
  donc un jour est en vacances si debut <= jour < reprise ;
- vacances_scolaires = VRAI si au moins une zone est en vacances ce jour-là.

Attention : en 2020, les écoles ont été fermées pendant le confinement (mars à mai)
sans que ce soient des vacances. Ces jours restent à FAUX.
"""

import pandas as pd

VACANCES = {
    "A": [
        ("2018-10-20", "2018-11-05"),  # Toussaint 2018-2019
        ("2018-12-22", "2019-01-07"),  # Noël 2018-2019
        ("2019-02-16", "2019-03-04"),  # hiver 2018-2019
        ("2019-04-13", "2019-04-29"),  # printemps 2018-2019
        ("2019-07-06", "2019-09-02"),  # été 2018-2019
        ("2019-10-19", "2019-11-04"),  # Toussaint 2019-2020
        ("2019-12-21", "2020-01-06"),  # Noël 2019-2020
        ("2020-02-22", "2020-03-09"),  # hiver 2019-2020
        ("2020-04-18", "2020-05-04"),  # printemps 2019-2020
        ("2020-07-04", "2020-09-01"),  # été 2019-2020
        ("2020-10-17", "2020-11-02"),  # Toussaint 2020-2021
        ("2020-12-19", "2021-01-04"),  # Noël 2020-2021
        ("2021-02-06", "2021-02-22"),  # hiver 2020-2021
        ("2021-04-10", "2021-04-26"),  # printemps 2020-2021
        ("2021-07-06", "2021-09-02"),  # été 2020-2021
        ("2021-10-23", "2021-11-08"),  # Toussaint 2021-2022
        ("2021-12-18", "2022-01-03"),  # Noël 2021-2022
        ("2022-02-12", "2022-02-28"),  # hiver 2021-2022
        ("2022-04-16", "2022-05-02"),  # printemps 2021-2022
        ("2022-07-07", "2022-09-01"),  # été 2021-2022
        ("2022-10-22", "2022-11-07"),  # Toussaint 2022-2023
        ("2022-12-17", "2023-01-03"),  # Noël 2022-2023
        ("2023-02-04", "2023-02-20"),  # hiver 2022-2023
        ("2023-04-08", "2023-04-24"),  # printemps 2022-2023
        ("2023-07-08", "2023-09-04"),  # été 2022-2023
        ("2023-10-21", "2023-11-06"),  # Toussaint 2023-2024
        ("2023-12-23", "2024-01-08"),  # Noël 2023-2024
        ("2024-02-17", "2024-03-04"),  # hiver 2023-2024
        ("2024-04-13", "2024-04-29"),  # printemps 2023-2024
        ("2024-07-06", "2024-09-02"),  # été 2023-2024
        ("2024-10-19", "2024-11-04"),  # Toussaint 2024-2025
        ("2024-12-21", "2025-01-06"),  # Noël 2024-2025
        ("2025-02-22", "2025-03-10"),  # hiver 2024-2025
        ("2025-04-19", "2025-05-05"),  # printemps 2024-2025
        ("2025-07-05", "2025-09-01"),  # été 2024-2025
    ],
    "B": [
        ("2018-10-20", "2018-11-05"),  # Toussaint 2018-2019
        ("2018-12-22", "2019-01-07"),  # Noël 2018-2019
        ("2019-02-09", "2019-02-25"),  # hiver 2018-2019
        ("2019-04-06", "2019-04-23"),  # printemps 2018-2019
        ("2019-07-06", "2019-09-02"),  # été 2018-2019
        ("2019-10-19", "2019-11-04"),  # Toussaint 2019-2020
        ("2019-12-21", "2020-01-06"),  # Noël 2019-2020
        ("2020-02-15", "2020-03-02"),  # hiver 2019-2020
        ("2020-04-11", "2020-04-27"),  # printemps 2019-2020
        ("2020-07-04", "2020-09-01"),  # été 2019-2020
        ("2020-10-17", "2020-11-02"),  # Toussaint 2020-2021
        ("2020-12-19", "2021-01-04"),  # Noël 2020-2021
        ("2021-02-20", "2021-03-08"),  # hiver 2020-2021
        ("2021-04-10", "2021-04-26"),  # printemps 2020-2021
        ("2021-07-06", "2021-09-02"),  # été 2020-2021
        ("2021-10-23", "2021-11-08"),  # Toussaint 2021-2022
        ("2021-12-18", "2022-01-03"),  # Noël 2021-2022
        ("2022-02-05", "2022-02-21"),  # hiver 2021-2022
        ("2022-04-09", "2022-04-25"),  # printemps 2021-2022
        ("2022-07-07", "2022-09-01"),  # été 2021-2022
        ("2022-10-22", "2022-11-07"),  # Toussaint 2022-2023
        ("2022-12-17", "2023-01-03"),  # Noël 2022-2023
        ("2023-02-11", "2023-02-27"),  # hiver 2022-2023
        ("2023-04-15", "2023-05-02"),  # printemps 2022-2023
        ("2023-07-08", "2023-09-04"),  # été 2022-2023
        ("2023-10-21", "2023-11-06"),  # Toussaint 2023-2024
        ("2023-12-23", "2024-01-08"),  # Noël 2023-2024
        ("2024-02-24", "2024-03-11"),  # hiver 2023-2024
        ("2024-04-20", "2024-05-06"),  # printemps 2023-2024
        ("2024-07-06", "2024-09-02"),  # été 2023-2024
        ("2024-10-19", "2024-11-04"),  # Toussaint 2024-2025
        ("2024-12-21", "2025-01-06"),  # Noël 2024-2025
        ("2025-02-08", "2025-02-24"),  # hiver 2024-2025
        ("2025-04-05", "2025-04-22"),  # printemps 2024-2025
        ("2025-07-05", "2025-09-01"),  # été 2024-2025
    ],
    "C": [
        ("2018-10-20", "2018-11-05"),  # Toussaint 2018-2019
        ("2018-12-22", "2019-01-07"),  # Noël 2018-2019
        ("2019-02-23", "2019-03-11"),  # hiver 2018-2019
        ("2019-04-20", "2019-05-06"),  # printemps 2018-2019
        ("2019-07-06", "2019-09-02"),  # été 2018-2019
        ("2019-10-19", "2019-11-04"),  # Toussaint 2019-2020
        ("2019-12-21", "2020-01-06"),  # Noël 2019-2020
        ("2020-02-08", "2020-02-24"),  # hiver 2019-2020
        ("2020-04-04", "2020-04-20"),  # printemps 2019-2020
        ("2020-07-04", "2020-09-01"),  # été 2019-2020
        ("2020-10-17", "2020-11-02"),  # Toussaint 2020-2021
        ("2020-12-19", "2021-01-04"),  # Noël 2020-2021
        ("2021-02-13", "2021-03-01"),  # hiver 2020-2021
        ("2021-04-10", "2021-04-26"),  # printemps 2020-2021
        ("2021-07-06", "2021-09-02"),  # été 2020-2021
        ("2021-10-23", "2021-11-08"),  # Toussaint 2021-2022
        ("2021-12-18", "2022-01-03"),  # Noël 2021-2022
        ("2022-02-19", "2022-03-07"),  # hiver 2021-2022
        ("2022-04-23", "2022-05-09"),  # printemps 2021-2022
        ("2022-07-07", "2022-09-01"),  # été 2021-2022
        ("2022-10-22", "2022-11-07"),  # Toussaint 2022-2023
        ("2022-12-17", "2023-01-03"),  # Noël 2022-2023
        ("2023-02-18", "2023-03-06"),  # hiver 2022-2023
        ("2023-04-22", "2023-05-09"),  # printemps 2022-2023
        ("2023-07-08", "2023-09-04"),  # été 2022-2023
        ("2023-10-21", "2023-11-06"),  # Toussaint 2023-2024
        ("2023-12-23", "2024-01-08"),  # Noël 2023-2024
        ("2024-02-10", "2024-02-26"),  # hiver 2023-2024
        ("2024-04-06", "2024-04-22"),  # printemps 2023-2024
        ("2024-07-06", "2024-09-02"),  # été 2023-2024
        ("2024-10-19", "2024-11-04"),  # Toussaint 2024-2025
        ("2024-12-21", "2025-01-06"),  # Noël 2024-2025
        ("2025-02-15", "2025-03-03"),  # hiver 2024-2025
        ("2025-04-12", "2025-04-28"),  # printemps 2024-2025
        ("2025-07-05", "2025-09-01"),  # été 2024-2025
    ],
}


def zones_en_vacances(jours):
    """Une colonne par zone (A, B, C) : VRAI si la zone est en vacances ce jour-là."""
    jours = pd.DatetimeIndex(jours).normalize()
    res = pd.DataFrame(index=jours)
    for zone, periodes in VACANCES.items():
        en_vacances = pd.Series(False, index=jours)
        for debut, reprise in periodes:
            en_vacances |= (jours >= pd.Timestamp(debut)) & (jours < pd.Timestamp(reprise))
        res[zone] = en_vacances
    return res


def vacances_scolaires(jours):
    """VRAI si au moins une zone (A, B ou C) est en vacances. Renvoie une liste de booléens."""
    return zones_en_vacances(jours).any(axis=1).to_numpy()


def generer_depuis_csv(chemin, annees_scolaires):
    """Affiche le dictionnaire VACANCES à partir du CSV du ministère (séparateur ;).

    Exemple : generer_depuis_csv("fr-en-calendrier-scolaire.csv", ["2018-2019", "2019-2020"])
    Le CSV est à télécharger soi-même et ne doit pas être ajouté au dépôt.
    """
    d = pd.read_csv(chemin, sep=";")
    d = d[d["Zones"].isin(["Zone A", "Zone B", "Zone C"])]
    d = d[d["annee_scolaire"].isin(annees_scolaires)]
    d = d[~d["Description"].str.contains("Pont")]
    d = d[d["Population"].isin(["-", "Élèves"])]  # été : on garde la rentrée des élèves
    # les dates du ministère sont à minuit heure de Paris (ex : 2020-04-04T00:00:00+02:00) ;
    # on repasse quand même en heure de Paris au cas où un export serait en UTC
    # (2020-04-03T22:00:00+00:00 donnerait sinon la veille)
    for col, nom in [("Date de début", "debut"), ("Date de fin", "reprise")]:
        heure_paris = pd.to_datetime(d[col], utc=True).dt.tz_convert("Europe/Paris")
        d[nom] = heure_paris.dt.strftime("%Y-%m-%d")
    d = d.drop_duplicates(["Zones", "annee_scolaire", "Description"])
    d = d.sort_values(["Zones", "debut"])
    for zone, g in d.groupby("Zones"):
        print(f'    "{zone[-1]}": [')
        for _, r in g.iterrows():
            commentaire = f"{r.Description} {r.annee_scolaire}"
            print(f'        ("{r.debut}", "{r.reprise}"),  # {commentaire}')
        print("    ],")
