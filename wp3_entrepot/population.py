"""WP3-10 : ajoute les données INSEE du WP3-05 à l'entrepôt.

Appelé par construire.py :
- completer_lieu(dim_lieu) remplit libelle_dep, region, libelle_commune
  et ajoute population_com_2023 ;
- ref_population_dep() donne la table hors étoile ref_population_dep
  (une population par département et par année, pour les taux des KPI 04, 08, 16 et 20).

Règles validées par le chef du WP3 sur la PR #25 :
- libellés et population pris dans les fichiers de wp3_entrepot/donnees (WP3-05) ;
- commune : code BAAC cherché d'abord tel quel, puis via la table de passage 2003 -> 2025
  (seulement quand la correspondance est unique) ;
- pas de population pour les collectivités d'outre-mer ni pour les communes de Mayotte :
  la valeur reste vide (NULL), la ligne n'est pas rejetée.

Choix proposé par le WP3-10 (à valider) : Paris, Lyon et Marseille codés « ville entière »
(75056, 69123, 13055) reçoivent la somme de leurs arrondissements, qui est exactement la
population de la ville. Les codes d'arrondissement (75101...) sont trouvés directement.
"""

from pathlib import Path

import pandas as pd

DONNEES = Path(__file__).parent / "donnees"

# ville entière -> codes de ses arrondissements
ARRONDISSEMENTS = {
    "75056": [f"751{n:02d}" for n in range(1, 21)],  # Paris : 75101 à 75120
    "13055": [f"132{n:02d}" for n in range(1, 17)],  # Marseille : 13201 à 13216
    "69123": [f"6938{n}" for n in range(1, 10)],  # Lyon : 69381 à 69389
}


def lire(nom):
    # tout en texte pour garder les zéros devant (01, 01001) et 2A / 2B
    return pd.read_csv(DONNEES / nom, sep=";", dtype=str, keep_default_na=False)


def ref_population_dep():
    """Table ref_population_dep : dep, libelle_dep, reg, libelle_region, annee, population, statut."""
    pop = lire("population_dep.csv")
    pop["annee"] = pop["annee"].astype(int)
    pop["population"] = pop["population"].astype(int)
    return pop


def communes():
    """Une ligne par code commune connu : libellé (géographie 2025) et population 2023."""
    com = lire("population_com_2023.csv")
    com = com[["com", "libelle_commune", "population_municipale"]].rename(
        columns={"population_municipale": "population_com_2023"}
    )
    com["population_com_2023"] = com["population_com_2023"].astype(int)

    # Paris, Lyon, Marseille en ville entière = somme des arrondissements
    villes = []
    for ville, arrondissements in ARRONDISSEMENTS.items():
        total = com.loc[com["com"].isin(arrondissements), "population_com_2023"].sum()
        villes.append({"com": ville, "population_com_2023": total})
    villes = pd.DataFrame(villes)

    # libellés des codes sans population (villes entières, Mayotte) : table de passage
    passage = lire("passage_com_2025.csv")
    noms = passage[["codgeo_2025", "libgeo_2025"]].drop_duplicates("codgeo_2025")
    noms = noms.rename(columns={"codgeo_2025": "com", "libgeo_2025": "libelle_commune"})
    villes = villes.merge(noms, on="com", how="left")

    sans_population = noms[~noms["com"].isin(set(com["com"]) | set(villes["com"]))]
    return pd.concat([com, villes, sans_population], ignore_index=True)


def completer_lieu(lieu):
    """Remplit les colonnes INSEE de dim_lieu (avant l'ajout de la ligne -1)."""
    deps = ref_population_dep()
    deps = deps[["dep", "libelle_dep", "libelle_region"]].drop_duplicates("dep")
    deps = deps.rename(columns={"libelle_region": "region"})

    connues = communes().set_index("com")
    passage = lire("passage_com_2025.csv")
    unique = passage[passage["nb_correspondances"] == "1"]
    vers_2025 = unique.set_index("codgeo_ini")["codgeo_2025"]

    # code tel quel s'il est connu, sinon son code 2025 via la table de passage
    com = lieu["com"].astype("string")
    code = com.where(com.isin(connues.index), com.map(vers_2025))

    lieu = lieu.drop(columns=["libelle_dep", "region", "libelle_commune"], errors="ignore")
    lieu = lieu.merge(deps, on="dep", how="left", validate="many_to_one")
    lieu["libelle_commune"] = code.map(connues["libelle_commune"]).array
    lieu["population_com_2023"] = code.map(connues["population_com_2023"]).astype("Int64").array

    for col in ["libelle_dep", "region", "libelle_commune"]:
        lieu[col] = lieu[col].astype("string")

    ordre = ["lieu_id", "dep", "libelle_dep", "region", "com", "libelle_commune", "metropole"]
    return lieu[ordre + ["population_com_2023"]]
