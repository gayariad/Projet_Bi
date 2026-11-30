"""Prépare les populations INSEE pour l'entrepôt (tâche WP3-05).

Lit les 3 fichiers INSEE téléchargés à la main (gardés HORS du dépôt) et écrit
3 petits CSV de référence dans wp3_entrepot/donnees/ :

- population_dep.csv      population au 1er janvier par département, 2019 à 2024
                          (estimations de population, une valeur par année)
- population_com_2023.csv populations de référence 2023 par commune (géographie 2025)
- passage_com_2025.csv    ancien code commune (depuis 2003) -> code commune 2025

Fichiers INSEE attendus dans le dossier --source (noms tels que téléchargés) :
- estim-pop-dep-sexe-gca-1975-2026.xlsx   https://www.insee.fr/fr/statistiques/8721456
- ensemble.zip                            https://insee.fr/fr/statistiques/8681011
- table_passage_geo2003_geo2025.zip       https://www.insee.fr/fr/information/7671867

Lancer depuis la racine du repo :
    python -m wp3_entrepot.preparer_insee --source "C:/chemin/vers/insee"
    python -m wp3_entrepot.preparer_insee --mesurer   # correspondance avec la BAAC (lecture seule)

Les codes (dep, com) restent en texte : zéros en tête, 2A / 2B.
Le script n'écrit rien dans la base.
"""

import argparse
import re
import zipfile
from pathlib import Path

import pandas as pd

DONNEES = Path(__file__).resolve().parent / "donnees"
ANNEES = range(2019, 2025)  # années de la BAAC

FICHIER_ESTIM = "estim-pop-dep-sexe-gca-1975-2026.xlsx"
FICHIER_ENSEMBLE = "ensemble.zip"
FICHIER_PASSAGE = "table_passage_geo2003_geo2025.zip"

SORTIE_DEP = DONNEES / "population_dep.csv"
SORTIE_COM = DONNEES / "population_com_2023.csv"
SORTIE_PASSAGE = DONNEES / "passage_com_2025.csv"

# un code département : 01..95, 2A, 2B ou 971..976
CODE_DEP = re.compile(r"\d{2}|2A|2B|97\d")
LIGNE_TOTAL = "France métropolitaine et DOM"


################ estimations par département ################


def statut_annee(note_source):
    """Statut d'une année d'après la note 'Source : ...' en bas de l'onglet INSEE."""
    note = note_source.lower()
    if "provisoire" in note:
        return "provisoire"
    if "précoce" in note:
        return "precoce"
    # sans mention (2019, 2020) ou "résultats définitifs" : calé sur les recensements
    return "definitif"


def lire_annee(chemin, annee):
    """Un onglet du fichier d'estimations -> une ligne par département."""
    brut = pd.read_excel(chemin, sheet_name=str(annee), header=None, dtype=object)

    # colonne "Total" du bloc "Ensemble" (la 1re colonne "Total" de la ligne des titres)
    ligne_titres = brut.index[brut.eq("Total").any(axis=1)][0]
    col_total = list(brut.loc[ligne_titres]).index("Total")

    codes = brut[0].astype("string").str.strip()
    lignes = brut[codes.str.fullmatch(CODE_DEP.pattern).fillna(False)]

    dep = pd.DataFrame(
        {
            "dep": lignes[0].astype(str).str.strip(),
            "libelle_dep": lignes[1].astype(str).str.strip(),
            "annee": annee,
            "population": lignes[col_total].astype(int),
        }
    )

    # contrôle : la somme des départements doit redonner le total France de l'INSEE
    total = int(brut.loc[codes == LIGNE_TOTAL, col_total].iloc[0])
    if dep["population"].sum() != total:
        raise ValueError(
            f"{annee} : somme des départements {dep['population'].sum()} != total INSEE {total}"
        )

    notes = [str(v) for v in brut[0].dropna() if str(v).startswith("Source")]
    dep["statut"] = statut_annee(notes[-1] if notes else "")
    return dep


def population_dep(dossier, regions):
    chemin = dossier / FICHIER_ESTIM
    dep = pd.concat([lire_annee(chemin, a) for a in ANNEES], ignore_index=True)

    # Avertissement INSEE : Mayotte est provisoire pour toutes les années après 2017
    # (dernier recensement disponible), même quand l'onglet dit "définitif".
    dep.loc[(dep["dep"] == "976") & (dep["annee"] > 2017), "statut"] = "provisoire"

    # région du département (populations de référence 2023). Mayotte n'y est pas -> vide.
    dep = dep.merge(regions, on="dep", how="left", validate="many_to_one")
    colonnes = ["dep", "libelle_dep", "reg", "libelle_region", "annee", "population", "statut"]
    return dep[colonnes].sort_values(["annee", "dep"]).reset_index(drop=True)


################ populations de référence 2023 ################


def lire_csv_zip(chemin_zip, nom):
    with zipfile.ZipFile(chemin_zip) as z, z.open(nom) as f:
        return pd.read_csv(f, sep=";", dtype=str, encoding="utf-8")


def regions_des_departements(dossier):
    d = lire_csv_zip(dossier / FICHIER_ENSEMBLE, "donnees_departements.csv")
    return d.rename(columns={"DEP": "dep", "REG": "reg", "Région": "libelle_region"})[
        ["dep", "reg", "libelle_region"]
    ]


def population_com(dossier):
    c = lire_csv_zip(dossier / FICHIER_ENSEMBLE, "donnees_communes.csv")
    c = c.rename(
        columns={
            "COM": "com",
            "DEP": "dep",
            "Commune": "libelle_commune",
            "PMUN": "population_municipale",
            "PTOT": "population_totale",
        }
    )
    c = c[["com", "dep", "libelle_commune", "population_municipale", "population_totale"]]
    for col in ["population_municipale", "population_totale"]:
        c[col] = c[col].astype(int)
    return c.sort_values("com").reset_index(drop=True)


################ table de passage ################


def passage_com(dossier):
    with zipfile.ZipFile(dossier / FICHIER_PASSAGE) as z:
        nom = [n for n in z.namelist() if n.endswith(".xlsx")][0]
        with z.open(nom) as f:
            # les 5 premières lignes sont des titres, les noms de variables sont en ligne 6
            p = pd.read_excel(f, sheet_name="Table de passage", header=5, dtype=str)

    p = p.rename(
        columns={
            "CODGEO_INI": "codgeo_ini",
            "CODGEO_2025": "codgeo_2025",
            "LIBGEO_2025": "libgeo_2025",
        }
    )[["codgeo_ini", "codgeo_2025", "libgeo_2025"]]

    # > 1 quand une ancienne commune a été scindée : correspondance pas unique
    p["nb_correspondances"] = p.groupby("codgeo_ini")["codgeo_2025"].transform("size")
    return p.sort_values(["codgeo_ini", "codgeo_2025"]).reset_index(drop=True)


################ mesure sur la BAAC (lecture seule) ################


def mesurer():
    """Part des dep / com de la BAAC qui trouvent une population. N'écrit rien."""
    from wp2_nettoyage.pipeline import donnees_propres

    acc = donnees_propres()["caracteristiques"][["num_acc", "annee", "dep", "com"]]
    dep = pd.read_csv(SORTIE_DEP, sep=";", dtype={"dep": str})
    com = pd.read_csv(SORTIE_COM, sep=";", dtype={"com": str, "dep": str})
    passage = pd.read_csv(SORTIE_PASSAGE, sep=";", dtype=str)

    acc = acc.assign(dep=acc["dep"].astype("string"), com=acc["com"].astype("string"))

    print("Départements :")
    connus = acc["dep"].isin(set(dep["dep"]))
    print(f"  accidents avec une population départementale : {connus.mean():.2%}")
    print("  dep sans population :", acc.loc[~connus, "dep"].value_counts().head(15).to_dict())

    print("Communes :")
    direct = acc["com"].isin(set(com["com"]))
    unique = passage[passage["nb_correspondances"] == "1"]
    via = acc["com"].map(unique.set_index("codgeo_ini")["codgeo_2025"]).isin(set(com["com"]))
    print(f"  code trouvé directement                 : {direct.mean():.2%}")
    print(f"  trouvé directement ou via la table      : {(direct | via).mean():.2%}")
    restants = acc.loc[~(direct | via), "com"]
    print("  codes non trouvés (les plus fréquents)  :", restants.value_counts().head(20).to_dict())
    for prefixe in ["75", "13", "69"]:
        codes = acc.loc[acc["dep"] == prefixe, "com"].value_counts().head(5).to_dict()
        print(f"  codes com les plus fréquents du dep {prefixe} : {codes}")
    print("  par année (direct ou via la table) :")
    print((direct | via).groupby(acc["annee"]).mean().map("{:.2%}".format).to_string())


################ main ################


def ecrire(df, chemin):
    chemin.parent.mkdir(exist_ok=True)
    df.to_csv(chemin, sep=";", index=False, encoding="utf-8")
    print(f"{chemin.relative_to(chemin.parents[2])} : {len(df)} lignes")


def main():
    parser = argparse.ArgumentParser(description="Prépare les populations INSEE (WP3-05)")
    parser.add_argument("--source", type=Path, help="dossier des fichiers INSEE téléchargés")
    parser.add_argument("--mesurer", action="store_true", help="mesure la jointure avec la BAAC")
    args = parser.parse_args()

    if args.mesurer:
        mesurer()
        return
    if args.source is None:
        parser.error("--source est obligatoire (dossier des fichiers INSEE)")

    ecrire(population_dep(args.source, regions_des_departements(args.source)), SORTIE_DEP)
    ecrire(population_com(args.source), SORTIE_COM)
    ecrire(passage_com(args.source), SORTIE_PASSAGE)


if __name__ == "__main__":
    main()
