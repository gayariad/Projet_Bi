# Populations INSEE pour l'entrepôt (WP3-05)

Rédigé par Kare Elhadji Ndiouga, WP3-05, le 30/11/2026.
Statut : **proposition**, choix à valider par le chef du WP3 (voir « À valider »).

## Pourquoi

Les KPI 04 (tués par million d'habitants), 08 (écart du taux de mortalité avec la France),
16 (accidents pour 100 000 habitants) et 20 (taux moyen sur 3 ans) ont besoin d'une population
**par département et par année**, et du total France. Aucun KPI validé ne calcule de taux par commune.
La population par commune sert seulement de contexte (WP3-10, `dim_lieu`).

## Choix du millésime (proposition)

| Niveau | Source INSEE | Millésime | Raison |
|---|---|---|---|
| Département + France | Estimations de population au 1er janvier (fichier du 23/12/2025) | une valeur par année, 2019 à 2024 | le taux de l'année N utilise la population de l'année N ; les évolutions restent comparables |
| Commune | Populations de référence 2023 (géographie au 01/01/2025) | un seul, 2023 | dernier millésime officiel ; l'INSEE déconseille de comparer des millésimes proches (moins de 5 ans d'écart, 6 pour le millésime 2023) ; le millésime 2024 sort après le gel du 11/12 |
| Codes commune | Table de passage des communes 2003 → 2025 | géographie 2025 | ramener les codes `com` de la BAAC 2019-2024 dans la géographie des populations |

Statut des estimations : 2019 à 2023 définitives, **2024 provisoire**, **Mayotte (976) provisoire
pour toutes les années** (pas de recensement à Mayotte depuis 2017). La colonne `statut` le dit ligne par ligne.

## Fichiers produits (`wp3_entrepot/donnees/`, séparateur `;`, UTF-8)

| Fichier | Lignes | Colonnes |
|---|---:|---|
| `population_dep.csv` | 606 (101 dép. × 6 ans) | `dep`, `libelle_dep`, `reg`, `libelle_region`, `annee`, `population`, `statut` |
| `population_com_2023.csv` | 34 900 | `com`, `dep`, `libelle_commune`, `population_municipale`, `population_totale` |
| `passage_com_2025.csv` | 36 743 | `codgeo_ini`, `codgeo_2025`, `libgeo_2025`, `nb_correspondances` |

- 101 départements : 96 de métropole (avec 2A, 2B) + 971, 972, 973, 974, 976. Leur somme est égale au
  total « France métropolitaine et DOM » de l'INSEE (contrôlé par le script pour chaque année).
- Pour les taux, utiliser `population_municipale` (population sans doubles comptes).
- `dep` et `com` sont en texte. Les CSV sont dans le `.gitignore` (`*.csv`) : ils sont ajoutés
  avec `git add -f`, comme les fichiers de référence du WP2 et `ref_modalites.csv`.

## Refaire les fichiers

Télécharger les 3 fichiers INSEE dans un dossier **hors du dépôt** (les fichiers bruts ne vont pas sur GitHub) :

- `estim-pop-dep-sexe-gca-1975-2026.xlsx` : https://www.insee.fr/fr/statistiques/8721456
- `ensemble.zip` (« Fichier d'ensemble, France hors Mayotte », format csv) : https://insee.fr/fr/statistiques/8681011
- `table_passage_geo2003_geo2025.zip` : https://www.insee.fr/fr/information/7671867

```
python -m wp3_entrepot.preparer_insee --source "C:/chemin/vers/insee"
python -m pytest wp3_entrepot/tests/test_insee.py -q
```

Le script n'écrit rien dans la base.

## Pièges pour la jointure (WP3-10)

1. **Paris, Lyon, Marseille** : les populations sont données par **arrondissement** (75101-75120,
   13201-13216, 69381-69389), la table de passage donne la **ville entière** (75056, 13055, 69123).
   Il faut voir quels codes la BAAC utilise.
2. **23 communes scindées** (`nb_correspondances > 1`) : la correspondance n'est pas unique.
3. **Mayotte** : population départementale oui, population par commune non.
4. **Collectivités d'outre-mer** (975, 977, 978, 986, 987, 988) : pas d'estimation départementale.

Mesure de la jointure avec la BAAC (lecture seule, nécessite `URL_LECTURE` dans `.env`) :

```
python -m wp3_entrepot.preparer_insee --mesurer
```

**Pas encore exécutée** au 30/11/2026 : pas d'accès à la base dans le clone de l'auteur.

## Tests (exécutés le 30/11/2026)

`wp3_entrepot/tests/test_insee.py` : 14 tests, tous réussis. Ils vérifient une ligne par
(département, année), les 101 codes attendus en texte, le total France 2019 (67 257 982),
les statuts (2024 et Mayotte provisoires), l'unicité des communes, le total des populations
municipales (68 094 280), les 23 scissions et les codes 2025 sans population (Paris, Lyon, Marseille, Mayotte).
`ruff check` et `ruff format --check` passent.

## À valider

1. Une population par année pour les départements, un seul millésime 2023 pour les communes.
2. Taux calculés sur « France métropolitaine et DOM » ; collectivités d'outre-mer sans taux.
3. Taux de l'année N = population au 1er janvier N.
4. Nom de la table dans l'entrepôt (proposition : `ref_population_dep`, hors étoile, car `dim_lieu` n'a pas d'année).
5. Partage : WP3-05 livre ces fichiers et le script ; WP3-10 les intègre dans `construire.py` et `dim_lieu`.
