# Guide de l'entrepôt (WP3-13)

**Pour qui :** le WP4 (Power BI) et les WP5 à WP7 (modèles), et toute personne qui interroge l'entrepôt.
**But :** écrire une requête juste sans avoir à demander au WP3.
**Données décrites :** livraison `propre-v3` du WP2. Premier chargement le 05/12/2026, rechargé à chaque
changement de l'entrepôt (numéro du dernier chargement : requête R11).
**Rédigé par :** Mouad Sahraoui Doukkali (WP3-13). Relecture : chef du WP3.

Ce guide explique comment **utiliser** l'entrepôt. La construction est décrite dans
`construction_entrepot.md` (WP3-07), les populations dans `population_insee.md` (WP3-05),
et les règles de nommage dans `CONVENTIONS_SQL.md` (WP3-02).

## Sommaire

1. Se connecter
2. Les 8 règles à connaître avant toute requête
3. Le schéma en un coup d'œil
4. Les tables, une par une
5. Requêtes types
6. Limites connues des données
7. Mises à jour, journal et rejets
8. Chiffres de référence

## 1. Se connecter

| Paramètre | Valeur |
|---|---|
| Serveur | celui du README racine (variable `URL_LECTURE` du `.env`) |
| Base | `neondb` |
| Compte | `lecture`, lecture seule, partagé par la promo |
| Schéma à utiliser | **`entrepot` uniquement** |

- **Power BI :** connecteur PostgreSQL, voir `wp4_dashboards/LISEZMOI.md`. Les identifiants restent
  dans Power BI Desktop, jamais dans le projet.
- **PyCharm / DBeaver :** nouvelle connexion PostgreSQL avec les mêmes paramètres, puis
  Refresh sur la connexion pour voir les tables.
- **Python :** `creer_engine("URL_LECTURE")` de `commun/recuperer_donnees.py`.
- Les schémas `brut_2019` à `brut_2024` contiennent les données brutes : ne pas les utiliser
  pour les indicateurs.

## 2. Les 8 règles à connaître avant toute requête

1. **Une ligne de `fait_usager` = un usager, pas un accident.** Pour compter des accidents,
   utiliser `COUNT(DISTINCT num_acc)`. `COUNT(*)` donne un nombre d'usagers, environ 2,3 fois
   plus grand.
2. **Pour dédoublonner, filtrer `copie_doublon = FALSE`, jamais `doublon_suspect = FALSE`.**
   `doublon_suspect` (WP2) est vrai pour toutes les lignes d'un groupe identique, original compris.
   `copie_doublon` (WP3) n'est vrai que pour les copies en plus. Les doublons ne sont que
   *suspects* : par défaut, on les garde.
3. **Gravité non renseignée :** `grav = -1` (419 usagers). Les exclure des taux de gravité
   (`WHERE grav <> -1`).
4. **Clé -1 = « Unknown ».** Aucune clé de `fait_usager` n'est vide. Quand l'information manque,
   la clé pointe sur la ligne -1 de la dimension, dont les libellés valent `Unknown`.
   Sur propre-v3, cela concerne 22 usagers (`vehicule_id = -1`).
5. **Code vide = non renseigné.** Dans les dimensions, un code BAAC non renseigné est NULL, et son
   libellé aussi. Dans Power BI, remplacer « (Vide) » par « Non renseigné ».
6. **Un piéton est rattaché au véhicule qui l'a heurté.** Pour les KPI par type d'usager,
   filtrer d'abord `catu = 3` (piéton) dans `dim_usager`, puis regarder le véhicule.
7. **Les attributs de la route viennent du lieu principal** (un seul lieu par accident).
   Les lieux secondaires de 2023-2024 ne sont pas chargés.
8. **Les populations viennent de `ref_population_dep`**, à joindre sur `dep` **et** `annee`.
   Pas de population pour les collectivités d'outre-mer (975, 977, 978, 986, 987, 988).

## 3. Le schéma en un coup d'œil

Schéma en étoile : une table de faits au centre, six dimensions autour, et des tables hors étoile.

```
                         dim_date
                            |
   dim_conditions ---- fait_usager ---- dim_lieu ...... ref_population_dep (dep, annee)
                       /    |    \
              dim_route  dim_usager  dim_vehicule
                            |
                     ref_gravite (grav)

   Hors étoile : v_accidents et 5 vues analytiques (WP3-11), ref_modalites, journal_chargement,
   rejets, version
```

Toutes les jointures se font sur la clé de la dimension : `fait_usager.date_id = dim_date.date_id`,
`fait_usager.lieu_id = dim_lieu.lieu_id`, et ainsi de suite. `grav` se joint sur
`ref_gravite.code`. Ces liens sont déclarés dans la base (clés étrangères d'`opti.sql`, WP3-11) :
Power BI peut les détecter seul. Relations un-à-plusieurs, direction de filtre simple,
de la dimension vers le fait.

**Types :** dans PostgreSQL, tous les codes et compteurs sont en `bigint` (le schéma v06 prévoyait
`SMALLINT`). Ça ne change rien aux requêtes. Les identifiants (`num_acc`, `id_vehicule`,
`id_usager`) et les codes géographiques (`dep`, `com`) sont en texte : garder les guillemets
(`dep = '01'`, `dep = '2A'`).

## 4. Les tables, une par une

### fait_usager : la table de faits (745 158 lignes)

| Colonne | Contenu |
|---|---|
| `fait_usager_id` | Clé de la ligne. Stable pour une même livraison du WP2, **pas d'une version à l'autre** : ne pas la stocker ailleurs. |
| `date_id`, `lieu_id`, `conditions_id`, `route_id`, `vehicule_id`, `usager_id` | Clés vers les 6 dimensions, jamais vides (-1 = Unknown). |
| `num_acc` | Identifiant BAAC de l'accident. Sert à compter les accidents et au découpage train/test des WP5-7 (sur `num_acc`, schéma `protocole`). |
| `id_vehicule`, `id_usager` | Identifiants BAAC du véhicule et de l'usager. `id_usager` est vide en 2019-2020. |
| `annee_source` | Année de l'accident (= `dim_date.annee`). |
| `heure_accident` | Heure exacte (type `time`). |
| `heure` | Heure seule, de 0 à 23 (vide si l'heure manque). Pour la carte de chaleur jour × heure du KPI 14 (requête R10). |
| `tranche_horaire` | `nuit` (0h-6h), `pointe matin` (7h-9h), `journée` (10h-16h), `pointe soir` (17h-19h), `soirée` (20h-23h), selon l'heure pleine (6h59 = nuit). `Unknown` si l'heure manque (aucun cas sur propre-v3). Découpage avec les heures de pointe, PR #31 (WP3-07). |
| `grav` | Gravité de l'usager : 1 indemne, 2 tué, 3 blessé hospitalisé, 4 blessé léger, -1 non renseigné. Libellés dans `ref_gravite`. |
| `nb_indemnes`, `nb_tues`, `nb_blesses_hospitalises`, `nb_blesses_legers`, `nb_grav_non_renseignee` | Compteurs à 0 ou 1 : exactement un vaut 1 par ligne. Dans Power BI, une simple somme donne le nombre de tués, de blessés… |
| `age_accident` | Âge au moment de l'accident (année - année de naissance). Vide si absurde (< 0 ou > 120). Depuis 2021, les usagers en fuite n'ont pas d'année de naissance, donc pas d'âge. |
| `doublon_suspect` | Indicateur du WP2 (voir règle 2). |
| `copie_doublon` | Indicateur du WP3 : vrai pour les 739 copies en plus (voir règle 2). |
| `latitude`, `longitude` | Coordonnées de l'accident. |
| `coordonnees_suspectes` | Indicateur du WP2 : coordonnées jugées douteuses. À exclure des cartes. |
| `vma_suspecte` | Indicateur du WP2 : vitesse maximale autorisée jugée douteuse (457 lignes dans la livraison, seuil provisoire). |
| `etl_batch_id`, `dt_chargement` | Numéro et date du chargement qui a écrit la ligne. |

**Accident grave** (définition à utiliser par tous) : accident avec au moins un tué ou un
blessé hospitalisé, soit `nb_tues + nb_blesses_hospitalises > 0` sur au moins un de ses usagers.

### dim_date (2 193 lignes)

Un jour par ligne, du 01/01/2019 au 31/12/2024, plus la ligne -1. `date_id` vaut `AAAAMMJJ`
(par exemple `20240131`).

| Colonne | Contenu |
|---|---|
| `date_accident` | La date. |
| `annee`, `trimestre`, `mois`, `nom_mois`, `nom_mois_en`, `jour` | Découpage du calendrier. Nom du mois en français (`janvier`) et en anglais (`January`). Dans Power BI, trier `nom_mois` et `nom_mois_en` par `mois`. |
| `semaine_iso`, `annee_iso` | Numéro de semaine ISO et l'année à laquelle cette semaine appartient. Le 01/01/2021 est en semaine 53 de **2020**, le 31/12/2024 en semaine 1 de **2025**. Pour un graphique par semaine, utiliser (`annee_iso`, `semaine_iso`), jamais (`annee`, `semaine_iso`). |
| `jour_semaine`, `nom_jour`, `nom_jour_en` | 1 = lundi … 7 = dimanche, et le nom du jour en français (`lundi` … `dimanche`) et en anglais (`Monday` … `Sunday`). **Dans Power BI, trier `nom_jour` et `nom_jour_en` par `jour_semaine`** (Outils de colonne → Trier par colonne), sinon les jours s'affichent par ordre alphabétique (heatmap du KPI 14). |
| `est_weekend` | Samedi ou dimanche. |
| `est_ferie` | Les 11 jours fériés nationaux. Les jours propres à l'Alsace-Moselle et aux DROM n'y sont pas. |
| `saison`, `saison_en` | Saison météorologique : hiver (déc.-fév.), printemps (mars-mai), été (juin-août), automne (sept.-nov.). En anglais : `winter`, `spring`, `summer`, `autumn`. |
| `vacances_scolaires` | Vrai si **au moins une** zone (A, B ou C) est en vacances ce jour-là, d'après le calendrier officiel du ministère : Toussaint, Noël, hiver, printemps, été (sans le pont de l'Ascension). La Corse et l'outre-mer ne sont pas pris en compte. Les fermetures d'écoles du confinement 2020 ne sont pas des vacances (faux). Entre 137 et 153 jours par an. |

### dim_lieu (24 397 lignes)

Une ligne par combinaison département + commune + métropole.

| Colonne | Contenu |
|---|---|
| `dep`, `libelle_dep` | Code (texte : `01`, `2A`, `971`) et nom du département. |
| `region` | Nom de la région (découpage 2016). |
| `com`, `libelle_commune` | Code INSEE de la commune et son nom, en géographie 2025. |
| `metropole` | Vrai pour la France métropolitaine (indicateur du WP2). |
| `population_com_2023` | Population municipale 2023 de la commune. Sert de **contexte** (pas de taux par commune). |

- Paris et Lyon sont codés par arrondissement (`75116`, `69387`…). Marseille aussi, sauf 292 accidents
  codés en ville entière (`13055`), qui reçoivent la somme des 16 arrondissements (886 040 habitants).
- Les codes anciens sont rattachés à leur commune 2025 par la table de passage de l'INSEE.
- Pas de population pour Mayotte au niveau communal, ni pour les collectivités d'outre-mer.
  98,8 % des accidents ont une population communale.

### dim_route (61 445 lignes)

Combinaisons des caractéristiques de la route du lieu principal : `catr` (catégorie de route),
`surf` (état de la surface), `circ` (régime de circulation), `nbv` (nombre de voies), `vosp`
(voie réservée), `prof` (profil), `plan` (tracé), `infra` (aménagement), `situ` (situation),
`vma` (vitesse maximale autorisée), `agg` (en / hors agglomération), `int` (type d'intersection).
Libellés FR/EN pour `catr`, `surf` et `int`. Pour les autres codes, voir `ref_modalites` (requête R7).

- `nbv` vide ne veut **pas** dire « route sans voie » : c'est une valeur non renseignée.
- La table est grande surtout à cause de `vma`.

### dim_conditions (343 lignes)

Combinaisons de `lum` (luminosité), `atm` (conditions atmosphériques) et `col` (type de collision),
avec leurs libellés FR/EN.

### dim_usager (33 034 lignes)

Profils d'usager : `place`, `catu` (1 conducteur, 2 passager, 3 piéton), `sexe`, `tranche_age`,
`trajet` (motif du déplacement), `secu1` à `secu3` (équipements de sécurité), `locp`, `actp` et
`etatp` (situation du piéton). Libellés FR/EN pour `catu` et `sexe`.

- `tranche_age` : `0-14`, `15-17`, `18-24`, `25-34`, `35-44`, `45-54`, `55-64`, `65-74`, `75+`
  (tranches de l'ONISR). Vide si l'âge est inconnu.
- `secu3` : rupture de série en 2024 pour la valeur 0. Ne pas comparer 2024 aux autres années sur ce code.
- `actp` : texte (codes `A`, `B`…). Les modalités 7 et 8 sont historiques, à confirmer avec le WP2.
- Les libellés de `place` ont été traduits par le WP3 (pas de source officielle anglaise).

### dim_vehicule (63 498 lignes)

Profils de véhicule : `senc` (sens de circulation), `catv` (catégorie), `groupe_vehicule`,
`obs` (obstacle fixe heurté), `obsm` (obstacle mobile), `choc` (point de choc), `manv` (manœuvre),
`motor` (motorisation). Libellés FR/EN pour `catv`, `obs`, `choc` et `manv`.

`groupe_vehicule` regroupe les `catv` pour les KPI 21 à 23 :

| Groupe | Codes `catv` |
|---|---|
| `vélo` | 1, 80 |
| `EDPM` | 50 |
| `2RM` | 2, 30, 31, 32, 33, 34 |
| `VL` | 3, 7 |
| `VU` | 10 |
| `PL` | 13, 14, 15, 16, 17 |
| `bus/car` | 37, 38 |
| `autre` | 0, 20, 21, 35, 36, 39, 40, 41, 42, 43, 60, 99 |
| vide | `catv` non renseigné |

Les 4 009 véhicules sans usager ne sont pas dans `fait_usager`. Les nombres de véhicules calculés
depuis le fait sont donc des « véhicules avec au moins un usager ».

### ref_gravite (5 lignes)

`code` (1, 2, 3, 4, -1), `libelle_fr`, `libelle_en`. À joindre sur `fait_usager.grav = ref_gravite.code`.

### ref_population_dep (606 lignes)

Une ligne par département (101) et par année (2019-2024) : `dep`, `libelle_dep`, `reg`,
`libelle_region`, `annee`, `population`, `statut`.

- Population au 1er janvier de l'année. Le taux de l'année N utilise la population de N.
- `statut` : `definitif` ou `provisoire`. **2024 et Mayotte sont provisoires** : à signaler dans les
  dashboards et le rapport.
- Formule des taux : `accidents ÷ population × 100 000` (requête R4).

### ref_modalites (295 lignes)

Tous les codes BAAC avec leurs libellés : `variable`, `code` (texte), `libelle` (FR), `label_en`, et la
source de chaque libellé. Sert pour les codes qui n'ont pas de libellé dans leur dimension.
Attention : `code` est du texte, il faut convertir (`CAST(u.secu1 AS TEXT)`, requête R7).

### v_accidents (vue, 327 628 lignes)

Une ligne par accident, calculée depuis `fait_usager` : `num_acc`, `nb_vehicules`, `nb_usagers`,
`nb_tues`, `nb_blesses_hospitalises`, `nb_blesses_legers`, `nb_indemnes`, `gravite_max`.

- `gravite_max` utilise les codes de `grav` : la pire gravité de l'accident (2 si au moins un tué,
  puis 3, puis 4, puis 1, et -1 si aucune gravité n'est renseignée).
- `nb_accidents` vaut toujours 1 (une ligne = un accident) : `COUNT(*)` sur la vue donne le nombre
  d'accidents.
- **La vue n'a ni date ni lieu.** Pour filtrer par année, département, etc., partir de
  `fait_usager` avec `COUNT(DISTINCT num_acc)` (requêtes R1 et R2), ou d'une vue analytique.

### Les 5 vues analytiques (WP3-11, `opti.sql`)

Des tableaux déjà agrégés, prêts pour Power BI. Elles sont recréées à chaque chargement.

| Vue | Une ligne par | Contenu | KPI visés |
|---|---|---|---|
| `v_departement_annee` | département × année | accidents, accidents mortels, tués, blessés, population, taux de tués par million d'habitants, taux d'accidents pour 100 000 habitants | évolution annuelle, carte, taux |
| `v_commune` | commune | accidents, accidents mortels, tués, blessés, `population_com_2023` | communes les plus touchées |
| `v_temporel` | année × mois × jour × heure (avec week-end, férié, saison, vacances, tranche horaire) | accidents, accidents mortels, tués, blessés | saisonnalité, jours, heures |
| `v_route_condition` | année × route (`catr`, `agg`, `vma`, `surf`) × conditions (`lum`, `atm`, `col`) | accidents, accidents mortels, tués, blessés, % d'accidents mortels | route, VMA, météo, luminosité, collision |
| `v_usager_vehicule` | année × profil d'usager × type de véhicule | **usagers** (pas accidents), tués, blessés, indemnes, % de tués parmi les usagers | vulnérabilité par usager et véhicule |

À savoir avant de les utiliser :

- Les **copies en plus** (`copie_doublon`) sont **exclues**, ainsi que les lignes à clé -1 de la
  dimension de la vue. Les tués et blessés peuvent donc être un peu plus bas que sur `fait_usager`.
  `v_usager_vehicule` garde les 22 usagers à véhicule inconnu (-1).
- **Accident mortel** = accident avec au moins un tué.
- Dans `v_departement_annee`, `v_commune`, `v_temporel` et `v_route_condition`, chaque accident est
  dans une seule ligne : on peut **additionner** `nb_accidents` dans Power BI. Dans `v_usager_vehicule`,
  on compte des usagers, pas des accidents.
- Les taux de `v_departement_annee` sont vides pour les collectivités d'outre-mer (pas de population).
  Ne pas faire la moyenne des taux entre départements : recalculer à partir des sommes.
- `v_route_condition` et `v_usager_vehicule` n'ont que les libellés **anglais** (`libelle_..._en`).

## 5. Requêtes types

Toutes ont été testées sur PostgreSQL.

**R1. Accidents et tués par année**

```sql
SELECT d.annee, COUNT(DISTINCT f.num_acc) AS nb_accidents, SUM(f.nb_tues) AS nb_tues
FROM entrepot.fait_usager AS f
INNER JOIN entrepot.dim_date AS d ON f.date_id = d.date_id
GROUP BY d.annee
ORDER BY d.annee;
```

**R2. Accidents graves par année** (au moins un tué ou un hospitalisé)

```sql
SELECT d.annee, COUNT(DISTINCT f.num_acc) AS nb_accidents_graves
FROM entrepot.fait_usager AS f
INNER JOIN entrepot.dim_date AS d ON f.date_id = d.date_id
WHERE f.nb_tues + f.nb_blesses_hospitalises > 0
GROUP BY d.annee
ORDER BY d.annee;
```

**R3. Part de tués ou hospitalisés par catégorie d'usager** (gravités vides et copies exclues)

```sql
SELECT
    u.libelle_catu_fr,
    SUM(f.nb_tues + f.nb_blesses_hospitalises) AS tues_ou_hospitalises,
    COUNT(*) AS usagers,
    ROUND(100.0 * SUM(f.nb_tues + f.nb_blesses_hospitalises) / COUNT(*), 1) AS taux_pct
FROM entrepot.fait_usager AS f
INNER JOIN entrepot.dim_usager AS u ON f.usager_id = u.usager_id
WHERE f.grav <> -1 AND f.copie_doublon = FALSE
GROUP BY u.libelle_catu_fr
ORDER BY taux_pct DESC;
```

**R4. Accidents pour 100 000 habitants par département et par année**

```sql
SELECT
    acc.dep,
    acc.libelle_dep,
    acc.annee,
    acc.nb_accidents,
    p.population,
    ROUND(100000.0 * acc.nb_accidents / p.population, 1) AS accidents_pour_100k_hab
FROM (
    SELECT l.dep, l.libelle_dep, d.annee, COUNT(DISTINCT f.num_acc) AS nb_accidents
    FROM entrepot.fait_usager AS f
    INNER JOIN entrepot.dim_lieu AS l ON f.lieu_id = l.lieu_id
    INNER JOIN entrepot.dim_date AS d ON f.date_id = d.date_id
    GROUP BY l.dep, l.libelle_dep, d.annee
) AS acc
INNER JOIN entrepot.ref_population_dep AS p ON acc.dep = p.dep AND acc.annee = p.annee
ORDER BY accidents_pour_100k_hab DESC;
```

On compte d'abord les accidents, puis on joint la population. Joindre la population directement
sur `fait_usager` la répéterait sur chaque usager. Les collectivités d'outre-mer disparaissent du
résultat (pas de population), c'est voulu.

**R5. Piétons tués selon le groupe du véhicule qui les a heurtés**

```sql
SELECT v.groupe_vehicule, COUNT(*) AS pietons_tues
FROM entrepot.fait_usager AS f
INNER JOIN entrepot.dim_usager AS u ON f.usager_id = u.usager_id
INNER JOIN entrepot.dim_vehicule AS v ON f.vehicule_id = v.vehicule_id
WHERE u.catu = 3 AND f.nb_tues = 1
GROUP BY v.groupe_vehicule
ORDER BY pietons_tues DESC;
```

**R6. Accidents par tranche horaire, semaine ou week-end**

```sql
SELECT
    f.tranche_horaire,
    d.est_weekend,
    COUNT(DISTINCT f.num_acc) AS nb_accidents
FROM entrepot.fait_usager AS f
INNER JOIN entrepot.dim_date AS d ON f.date_id = d.date_id
GROUP BY f.tranche_horaire, d.est_weekend
ORDER BY f.tranche_horaire, d.est_weekend;
```

**R7. Libellé d'un code sans libellé dans sa dimension** (ici `secu1`, via `ref_modalites`)

```sql
SELECT
    u.secu1,
    m.libelle AS libelle_secu1,
    COUNT(*) AS usagers
FROM entrepot.fait_usager AS f
INNER JOIN entrepot.dim_usager AS u ON f.usager_id = u.usager_id
LEFT JOIN entrepot.ref_modalites AS m
    ON m.variable = 'secu1' AND m.code = CAST(u.secu1 AS TEXT)
GROUP BY u.secu1, m.libelle
ORDER BY usagers DESC;
```

**R8. Accidents mortels avec la vue** (toutes années)

```sql
SELECT COUNT(*) AS nb_accidents, SUM(nb_tues) AS nb_tues
FROM entrepot.v_accidents
WHERE gravite_max = 2;
```

**R9. Points pour une carte des accidents mortels en métropole** (coordonnées fiables seulement)

```sql
SELECT f.latitude, f.longitude, f.num_acc
FROM entrepot.fait_usager AS f
INNER JOIN entrepot.dim_lieu AS l ON f.lieu_id = l.lieu_id
WHERE f.nb_tues = 1 AND f.coordonnees_suspectes = FALSE AND l.metropole = TRUE;
```

**R10. Carte de chaleur jour × heure (KPI 14)**

```sql
SELECT d.jour_semaine, d.nom_jour, f.heure, COUNT(DISTINCT f.num_acc) AS nb_accidents
FROM entrepot.fait_usager AS f
INNER JOIN entrepot.dim_date AS d ON f.date_id = d.date_id
WHERE f.heure IS NOT NULL
GROUP BY d.jour_semaine, d.nom_jour, f.heure
ORDER BY d.jour_semaine, f.heure;
```

## 6. Limites connues des données

| Sujet | Ce qu'il faut savoir |
|---|---|
| Doublons | 1 280 lignes `doublon_suspect`, dont 739 copies en plus. Doublons *suspects* seulement (WP2, 25/11) : on garde tout par défaut. |
| Gravité vide | 419 usagers (`grav = -1`), à exclure des taux de gravité. |
| `id_usager` | Vide en 2019-2020. |
| Lieux secondaires | Non chargés : seul le lieu principal compte. |
| Véhicules sans usager | 4 009, absents du fait. |
| `nbv` | Vide = non renseigné, pas « 0 voie ». |
| `secu3` | Rupture de série en 2024 pour la valeur 0. |
| `actp` 7 et 8 | Modalités historiques, à confirmer avec le WP2. |
| Libellés de `place` | Traduits par le WP3, sans source officielle anglaise. |
| VMA | Seuil de `vma_suspecte` provisoire. `vma` est gardée telle quelle. |
| `lartpc` | Non chargée dans l'entrepôt (vide à 99,8 % dans la source). |
| Populations | 2024 et Mayotte provisoires. Rien pour les collectivités d'outre-mer. Communes : un seul millésime (2023). |
| `vacances_scolaires` | Vrai dès qu'une seule zone est en vacances (137 à 153 jours par an) : l'écart « vacances / hors vacances » est dilué. La zone de chaque département n'est pas encore rattachée. À signaler dans le rapport. |
| Année 2020 | Moins d'accidents à cause des confinements (Covid-19) : année atypique pour les tendances. |
| `groupe_vehicule` | Regroupement proposé par le WP3, susceptible d'évoluer : vérifier ce guide après chaque mise à jour. |

## 7. Mises à jour, journal et rejets

L'entrepôt est entièrement reconstruit à chaque nouvelle livraison du WP2, avec
`python -m wp3_entrepot.construire` (compte d'écriture du WP3 seulement). Le script :

1. relance le contrôle de livraison du WP3-06 et s'arrête s'il échoue ;
2. construit et vérifie toutes les tables ;
3. remplace tout dans une seule transaction : en cas de panne, l'ancien entrepôt reste en place ;
4. supprime les tables de l'entrepôt avec `CASCADE`, ce qui retire aussi les vues et les clés
   étrangères qui en dépendent ;
5. relance `opti.sql` (WP3-11) à la fin, dans la même transaction : clés primaires (dont
   `ref_population_dep` et `ref_modalites`), clés étrangères, contrôles métier, index, les 5 vues
   analytiques et les droits de lecture. L'entrepôt n'est donc jamais visible sans ses index.
   Si une donnée ne respecte pas un contrôle, le chargement échoue, rien n'est modifié, et le
   journal note ECHEC.

Trois tables permettent de savoir ce qui est chargé :

- **`version`** : date et commit Git du dernier chargement.
- **`journal_chargement`** : une ligne par table et par chargement (`etl_batch_id`, `dt_chargement`,
  `table_nom`, `nb_lignes`, `statut` OK ou ECHEC, `duree_secondes`, `commit_git`, `version_wp2`,
  `message`). L'historique est conservé.
- **`rejets`** : les usagers chargés avec une clé -1, et la raison (`motif`). Malgré son nom, cette
  table ne contient **pas** de lignes écartées : aucune ligne n'est supprimée du fait, ce sont des
  lignes rattachées au membre Unknown. En anglais (rapport) : « rows defaulted to the Unknown member »,
  pas « rejected rows ». Historique conservé.

`journal_chargement` et `rejets` gardent **tous** les chargements : pour le dernier, filtrer sur le
plus grand `etl_batch_id` (requêtes R11 et R12). `etl_batch_id` est l'horodatage du chargement à la
seconde (`AAAAMMJJhhmmss`).

```sql
-- R11. Dernier chargement
SELECT etl_batch_id, dt_chargement, table_nom, nb_lignes, statut
FROM entrepot.journal_chargement
WHERE etl_batch_id = (SELECT MAX(etl_batch_id) FROM entrepot.journal_chargement)
ORDER BY table_nom;

-- R12. Rejets du dernier chargement
SELECT motif, COUNT(*) AS nb
FROM entrepot.rejets
WHERE etl_batch_id = (SELECT MAX(etl_batch_id) FROM entrepot.rejets)
GROUP BY motif;
```

Si un dashboard affiche des chiffres différents d'un jour à l'autre, regarder d'abord ces deux requêtes :
l'entrepôt a peut-être été rechargé avec une nouvelle version du WP2.

## 8. Chiffres de référence (propre-v3)

Pour vérifier qu'une requête ou un dashboard est juste :

| Mesure | Valeur |
|---|---:|
| Usagers (`fait_usager`) | 745 158 |
| Accidents (`COUNT(DISTINCT num_acc)`, `v_accidents`) | 327 628 |
| Copies en plus (`copie_doublon`) | 739 |
| Gravités non renseignées (`grav = -1`) | 419 |
| Rejets (clé -1) | 22 (`vehicule_id = -1`) |
| `dim_date` / `dim_lieu` / `dim_route` | 2 193 / 24 397 / 61 445 |
| `dim_conditions` / `dim_usager` / `dim_vehicule` | 343 / 33 034 / 63 498 |
| `ref_population_dep` / `ref_modalites` / `ref_gravite` | 606 / 295 / 5 |

Accidents et tués par année (requête R1, France entière) :

| Année | Accidents | Tués |
|---|---:|---:|
| 2019 | 58 840 | 3 498 |
| 2020 | 47 744 | 2 780 |
| 2021 | 56 518 | 3 219 |
| 2022 | 55 302 | 3 550 |
| 2023 | 54 822 | 3 398 |
| 2024 | 54 402 | 3 432 |
| **Total** | **327 628** | **19 877** |

2019 correspond aux chiffres de l'ONISR. La baisse de 2020 vient des confinements liés au Covid-19 :
à rappeler dans les dashboards avant toute comparaison entre années.

## Historique

| Version | Date | Changements |
|---|---|---|
| 1.0 | 05/12/2026 | Première version, après le premier chargement réel (propre-v3) |
| 1.1 | 06/12/2026 | Relecture de Jules : tranches horaires alignées sur la PR #31 (heures de pointe) |
| 1.2 | 06/12/2026 | Remarques d'Abderrahmane (PR #30) : sens de la table rejets, historique du journal. Tranche `Unknown` |
| 1.3 | 07/12/2026 | Colonnes du WP3-08 (PR #33) : `heure`, `nom_jour`, `annee_iso`, `vacances_scolaires`. Tri de `nom_jour` dans Power BI, requête R10 (heatmap) |
| 1.4 | 10/12/2026 | Suivi du WP3-08 (Maxime) : libellés anglais `nom_jour_en`, `nom_mois_en`, `saison_en` dans `dim_date` |
| 1.5 | 11/12/2026 | Après la PR #38 (WP3-11) : les 5 vues analytiques, clés déclarées dans la base, rechargement avec `CASCADE` et `opti.sql` automatique |
