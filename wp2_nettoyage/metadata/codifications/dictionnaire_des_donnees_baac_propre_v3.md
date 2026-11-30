# Dictionnaire des Données BAAC — Pipeline `propre-v3`

> **Note méthodologique :** L'ensemble des variables, typages, règles de gestion et volumétries présentés dans ce dictionnaire reflètent l'état exact des DataFrames retournés par la fonction `donnees_propres()` (**après exécution du pipeline de nettoyage `propre-v3`**).  
> *Note : Ce document constitue un complément documentaire au tag `propre-v3` déjà publié et s'articule avec les fichiers de référence du dépôt (`dictionnaire_baac_complet.csv` pour les statistiques historiques brutes, `registre_regles.csv` pour les règles R001 à R015, `LIMITES_CODIFICATIONS.md` et `contrat_interface_wp2_wp3.md`).*

---

## Vue d'ensemble des tables

| Table | Description | Clé primaire / Jointure | Nb. de colonnes |
| ----- | ----- | ----- | ----- |
| **`caracteristiques`** | Circonstances générales, date, heure et localisation de l'accident | `num_acc` (Unique) | 21 |
| **`lieux`** | Description de l'infrastructure routière sur le lieu de l'accident | `num_acc` (1:1 via `lieu_principal=True`) | 21 |
| **`vehicules`** | Caractéristiques des véhicules impliqués dans l'accident | `num_acc` + `id_vehicule` | 12 |
| **`usagers`** | Profil, statut et gravité des personnes impliquées | `num_acc` + `id_vehicule` (+ `id_usager` dès 2021) | 18 |

---

## 1. Table `caracteristiques` (21 colonnes)

| Variable | Type | Description & Modalités | Règles de nettoyage & Notes (`propre-v3`) |
| ----- | ----- | ----- | ----- |
| **`num_acc`** | `string` | Identifiant unique de l'accident sur 12 caractères (`AAAANNNNNNNN`). | Conservé en texte et harmonisé en minuscules dans les 4 tables (nommé `Accident_Id` dans le fichier brut 2022). |
| **`annee`** | `Int64` | Année d'origine des données BAAC (`2019` à `2024`). | **Ajoutée dans chaque table** : correspond au millésime source BAAC, conservée après harmonisation. |
| **`an`** | `Int64` | Année de l'accident issue de la table d'origine (`2019` à `2024`). | Conservée dans `caracteristiques`. |
| **`mois`** | `Int64` | Mois de l'accident (`1` à `12`). | **12 valeurs distinctes** après harmonisation des formats bruts (`"1"` / `"01"`). |
| **`jour`** | `Int64` | Jour du mois (`1` à `31`). | Type entier nullable `Int64`. |
| **`hrmn`** | `string` | Heure et minutes de l'accident au format `HH:MM`. | Standardisé sur 5 caractères. |
| **`lum`** | `Int64` | Conditions d'éclairage (`1` : Plein jour, `2` : Crépuscule/aube, `3` : Nuit sans éclairage public, `4` : Nuit avec éclairage non allumé, `5` : Nuit avec éclairage allumé). | `-1` : valeurs brutes qui passent en NA après nettoyage. |
| **`dep`** | `string` | Code INSEE du département (`01` à `95`, `2A`, `2B`, `971` à `988`). | Conservé en texte. **Normalisation `propre-v3`** : les départements sur un chiffre sont préfixés d'un zéro (`6` devient `06`), permettant de reclasser **2 966 accidents** en métropole. |
| **`com`** | `string` | Code INSEE de la commune (département + code commune sur 5 caractères). | Conservé en texte. |
| **`agg`** | `Int64` | Localisation (`1` : Hors agglomération, `2` : En agglomération). | `-1` : valeurs brutes qui passent en NA après nettoyage. |
| **`int`** | `Int64` | Type d'intersection (`1` : Hors intersection, `2` : En X, `3` : En T, `4` : En Y, `5` : À plus de 4 branches, `6` : Giratoire, `7` : Place, `8` : Passage à niveau, `9` : Autre). | `-1` : Non renseigné. |
| **`atm`** | `Int64` | Conditions atmosphériques (`1` : Normale, `2` : Pluie légère, `3` : Pluie forte, `4` : Neige/grêle, `5` : Brouillard/fumée, `6` : Vent fort/tempête, `7` : Temps éblouissant, `8` : Temps couvert, `9` : Autre). | `-1` : valeurs brutes qui passent en NA après nettoyage. |
| **`col`** | `Int64` | Type de collision (`1` : Deux véhicules - frontale, `2` : Par l'arrière, `3` : Par le côté, `4` : Trois véhicules et plus - en chaîne, `5` : Collisions multiples, `6` : Autre collision, `7` : Sans collision). | `-1` : valeurs brutes qui passent en NA après nettoyage. |
| **`adr`** | `string` | Adresse postale (pour les accidents en agglomération). | Texte libre nettoyé des espaces superflus. |
| **`lat`** | `Float64` | Latitude géographique (WGS84). | Conversion des virgules en points décimaux (`Float64`). |
| **`long`** | `Float64` | Longitude géographique (WGS84). | Conversion des virgules en points décimaux (`Float64`). |
| **`date_accident`** | `datetime64` | Date complète de l'accident (`AAAA-MM-JJ`). | **Colonne calculée (`datetime` pandas)** construite à partir de `an`, `mois`, `jour`. |
| **`heure_accident`** | `string` | Heure structurée de l'accident au format `HH:MM`. | **Colonne calculée (`string`)** au format `HH:MM` (et non un objet Python `time`). |
| **`datetime_accident`** | `datetime64` | Horodatage complet combinant date et heure. | **Colonne calculée (`datetime` pandas)** à partir de `date_accident` et `heure_accident`. |
| **`metropole`** | `bool` | Indicateur d'appartenance à la France métropolitaine (`True` / `False`). | **Colonne calculée** déduite du code département `dep` normalisé. |
| **`coordonnees_suspectes`** | `bool` | Indicateur d'anomalie sur les coordonnées GPS (`True` / `False`). | **Colonne calculée** : détecte les coordonnées `(0,0)` et celles hors limites physiques, **sans vérification croisée avec le département**. |

---

## 2. Table `lieux` (21 colonnes)

| Variable | Type | Description & Modalités | Règles de nettoyage & Notes (`propre-v3`) |
| ----- | ----- | ----- | ----- |
| **`num_acc`** | `string` | Identifiant unique de l'accident. | Conservé en texte ; clé de jointure avec `caracteristiques`. |
| **`annee`** | `Int64` | Année d'origine des données BAAC (`2019` à `2024`). | **Ajoutée dans chaque table** : correspond au millésime source BAAC. |
| **`catr`** | `Int64` | Catégorie de route (`1` : Autoroute, `2` : Route nationale, `3` : Route départementale, `4` : Voie communale, `5` : Hors réseau public, `6` : Parc de stationnement, `7` : Routes de métropole urbaine, `9` : Autre). | `-1` : valeurs brutes qui passent en NA après nettoyage. |
| **`voie`** | `string` | Numéro de la route. | Chaîne nettoyée. |
| **`v1`** | `string` | Indice numérique ou alphanumérique du numéro de route (ex. `2` bis, `3` ter). | **Typé en `string`**. **Règle `propre-v3`** : la valeur `-1` devient `NA` (**61 239 lignes** concernées). |
| **`v2`** | `string` | Lettre indice alphanumérique de la route (ex. `A`, `B`). | **Règle R004** : marqueurs invalides convertis en `pd.NA`. |
| **`circ`** | `Int64` | Régime de circulation (`1` : À sens unique, `2` : Bidirectionnelle, `3` : À chaussées séparées, `4` : Avec voies d'affectation variable). | `-1` : valeurs brutes qui passent en NA après nettoyage. |
| **`nbv`** | `Int64` | Nombre total de voies de circulation. | **Typé en `Int64`**. **Règle `propre-v3`** : la valeur `0` devient `NA` (**9 736 lignes**), considérée comme non renseignée et non comme une route sans voie. |
| **`vosp`** | `Int64` | Existence d'une voie réservée (`0` : Sans objet, `1` : Piste cyclable, `2` : Bande cyclable, `3` : Voie réservée). | `-1` : valeurs brutes qui passent en NA après nettoyage. |
| **`prof`** | `Int64` | Profil en long de la route (`1` : Plat, `2` : Pente, `3` : Sommet de côte, `4` : Bas de côte). | `-1` : valeurs brutes qui passent en NA après nettoyage. |
| **`pr`** | `string` | Numéro du PR de rattachement (borne amont). | **Typé en `string`**. Nettoyage des mentions parasites `"(1)"` présentes dans les fichiers bruts. |
| **`pr1`** | `string` | Distance en mètres au PR (par rapport à la borne amont). | **Typé en `string`**. Nettoyage des mentions parasites `"(1)"` présentes dans les fichiers bruts. |
| **`plan`** | `Int64` | Tracé en plan (`1` : Partie rectiligne, `2` : En courbe à gauche, `3` : En courbe à droite, `4` : En « S »). | `-1` : valeurs brutes qui passent en NA après nettoyage. |
| **`lartpc`** | `Float64` | Largeur du terre-plein central (en mètres). | **Règle R005** : typé en `Float64`, valeurs conservées après typage numérique. |
| **`larrout`** | `Float64` | Largeur de la chaussée affectée à la circulation des véhicules (en mètres). | **Règle R003** : typé en `Float64`, valeurs `-1` converties en `NA`. |
| **`surf`** | `Int64` | État de la surface (`1` : Normale, `2` : Mouillée, `3` : Flaques, `4` : Inondée, `5` : Enneigée, `6` : Boue, `7` : Verglacée, `8` : Corps gras/huile, `9` : Autre). | `-1` : Non renseigné. |
| **`infra`** | `Int64` | Aménagement - Infrastructure (`0` : Aucun, `1` : Souterrain/tunnel, `2` : Pont/autopont, `3` : Bretelle d'échangeur, `4` : Voie ferrée, `5` : Carrefour aménagé, `6` : Zone piétonne, `7` : Zone de péage, `8` : Chantier, `9` : Autres). | `-1` : valeurs brutes qui passent en NA après nettoyage. |
| **`situ`** | `Int64` | Situation de l'accident (`0` : Aucun, `1` : Sur chaussée, `2` : Sur bande d'arrêt d'urgence, `3` : Sur accotement, `4` : Sur trottoir, `5` : Sur piste cyclable, `6` : Sur autre voie spéciale, `8` : Autres). | `-1` : valeurs brutes qui passent en NA après nettoyage. |
| **`vma`** | `Int64` | Vitesse maximale autorisée sur le lieu et au moment de l'accident (en km/h). | **Typé en `Int64`**. **Règle `propre-v3`** : les valeurs `300`, `500`, `700`, `900` sont corrigées respectivement en `30`, `50`, `70`, `90` (**82 corrections** au total, avec `vma_suspecte=True` conservé). |
| **`lieu_principal`** | `bool` | Flag identifiant l'enregistrement principal en cas de multiplicité des lieux pour un même accident (`True` / `False`). | **Colonne calculée (Règle R008)** : filtrer sur `lieu_principal=True` garantit une cardinalité `1:1` par accident lors des jointures. |
| **`vma_suspecte`** | `bool` | Indicateur d'anomalie sur la VMA (`True` / `False`). | **Colonne calculée** : contrôle ciblant les valeurs `< 10` ou `> 130` km/h (ainsi que les valeurs corrigées `300`–`900`), **sans comparaison avec la catégorie de route**. |

---

## 3. Table `vehicules` (12 colonnes)

| Variable | Type | Description & Modalités | Règles de nettoyage & Notes (`propre-v3`) |
| ----- | ----- | ----- | ----- |
| **`num_acc`** | `string` | Identifiant unique de l'accident. | Conservé en texte ; clé de jointure avec `caracteristiques`. |
| **`annee`** | `Int64` | Année d'origine des données BAAC (`2019` à `2024`). | **Ajoutée dans chaque table** : correspond au millésime source BAAC. |
| **`id_vehicule`** | `string` | Identifiant unique du véhicule repris pour chacun des usagers occupant ce véhicule. | Conservé en texte ; clé de jointure avec `usagers`. |
| **`num_veh`** | `string` | Identifiant alphanumérique du véhicule (ex. `A01`, `B01`). | Conservé en texte, format standardisé. |
| **`senc`** | `Int64` | Sens de circulation (`0` : Inconnu, `1` : PK ou PR ou numéro d'adresse croissant, `2` : Décroissant, `3` : Absence de repère). | `-1` : valeurs brutes qui passent en NA après nettoyage. |
| **`catv`** | `Int64` | Catégorie du véhicule (`01` : Bicyclette, `02` : Cyclomoteur <50cm3, `07` : VL seul, `10` : VU seul, `13` à `15` : PL, `30` à `34` : Deux-roues motorisés, `37`–`38` : Bus/Car, `50`–`60` : EDP motorisé/non motorisé, `80` : VAE, `99` : Autre). | Nomenclature complète BAAC 2019–2024. |
| **`obs`** | `Int64` | Obstacle fixe heurté (`0` : Sans objet, `1` : Véhicule en stationnement, `2` : Arbre, `3` : Glissière métallique, `4` : Glissière béton, `6` : Bâtiment/mur/pile de pont, `8` : Poteau, `13` : Fossé/talus/paroi rocheuse, etc.). | `-1` : valeurs brutes qui passent en NA après nettoyage. |
| **`obsm`** | `Int64` | Obstacle mobile heurté (`0` : Aucun, `1` : Piéton, `2` : Véhicule, `4` : Véhicule sur rail, `5` : Animal domestique, `6` : Animal sauvage, `9` : Autre). | `-1` : valeurs brutes qui passent en NA après nettoyage. |
| **`choc`** | `Int64` | Point de choc initial (`0` : Aucun, `1` : Avant, `2` : Avant droit, `3` : Avant gauche, `4` : Arrière, `5` : Arrière droit, `6` : Arrière gauche, `7` : Côté droit, `8` : Côté gauche, `9` : Chocs multiples/tonneaux). | `-1` : valeurs brutes qui passent en NA après nettoyage. |
| **`manv`** | `Int64` | Manœuvre principale avant l'accident (`0` : Inconnue, `1` : Sans changement de direction, `2` : Même sens/même file, `13`–`14` : Déporté à gauche/droite, `15`–`16` : Tournant à gauche/droite, `17`–`18` : Dépassant, `23` : Arrêté, `24` : En stationnement, etc.). | `-1` : valeurs brutes qui passent en NA après nettoyage. |
| **`motor`** | `Int64` | Type de motorisation du véhicule (`0` : Inconnue, `1` : Hydrocarbures, `2` : Hybride électrique, `3` : Électrique, `4` : Hydrogène, `5` : Humaine, `6` : Autre). | `-1` : valeurs brutes qui passent en NA après nettoyage. |
| **`occutc`** | `Int64` | Nombre d'occupants dans le transport en commun. | **Règle R006** : typé en `Int64`, distinction préservée entre `0` (véhicule TC vide) et `NA` (non applicable aux véhicules hors TC). |

---

## 4. Table `usagers` (18 colonnes)

| Variable | Type | Description & Modalités | Règles de nettoyage & Notes (`propre-v3`) |
| ----- | ----- | ----- | ----- |
| **`num_acc`** | `string` | Identifiant unique de l'accident. | Conservé en texte ; clé de jointure avec `caracteristiques`. |
| **`annee`** | `Int64` | Année d'origine des données BAAC (`2019` à `2024`). | **Ajoutée dans chaque table** : correspond au millésime source BAAC. |
| **`id_usager`** | `string` | Identifiant unique de l'usager. | Conservé en texte. **Disponible uniquement à partir de 2021** ; reste vide (`NULL`/`NA`) pour **2019 et 2020** (le pipeline ne génère pas d'identifiants fictifs). |
| **`id_vehicule`** | `string` | Identifiant unique du véhicule associé à l'usager. | Conservé en texte ; clé de jointure avec `vehicules`. |
| **`num_veh`** | `string` | Identifiant alphanumérique du véhicule (ex. `A01`). | Conservé en texte ; rattaché au véhicule d'appartenance (ou véhicule heurtant pour un piéton). |
| **`place`** | `Int64` | Place occupée dans le véhicule au moment de l'accident (`1` : Conducteur, `2` à `9` : Passagers selon position, `10` : Piéton). | **`-1` : Non renseigné (concerne notamment les usagers en fuite)**. |
| **`catu`** | `Int64` | Catégorie d'usager (`1` : Conducteur, `2` : Passager, `3` : Piéton). | `-1` : valeurs brutes qui passent en NA après nettoyage. |
| **`grav`** | `Int64` | Gravité de blessure de l'usager (`1` : Indemne, `2` : Tué, `3` : Blessé hospitalisé, `4` : Blessé léger). | **`-1` : Non renseigné (concerne notamment les usagers en fuite)**. |
| **`sexe`** | `Int64` | Sexe de l'usager (`1` : Masculin, `2` : Féminin). | **`-1` : Non renseigné (concerne notamment les usagers en fuite)**. |
| **`an_nais`** | `Int64` | Année de naissance de l'usager (`AAAA`). | **Typé en `Int64`**. **Règle `propre-v3`** : les années `1900`, les âges supérieurs à `105` ans et les âges négatifs deviennent `NA` (**205 lignes** concernées). |
| **`trajet`** | `Int64` | Motif du déplacement (`0` : Non renseigné, `1` : Domicile – travail, `2` : Domicile – école, `3` : Courses – achats, `4` : Utilisation professionnelle, `5` : Promenade – loisirs, `9` : Autre). | `-1` : valeurs brutes qui passent en NA après nettoyage. |
| **`secu1`** | `Int64` | Équipement de sécurité principal (`0` : Aucun équipement, `1` : Ceinture, `2` : Casque, `3` : Dispositif enfants, `4` : Gilet réfléchissant, `5` : Airbag, `6` : Gants, `7` : Gants + Airbag, `8` : Non déterminable, `9` : Autre). | `-1` : valeurs brutes qui passent en NA après nettoyage. |
| **`secu2`** | `Int64` | Second équipement de sécurité (mêmes modalités que `secu1`). | `-1` : valeurs brutes qui passent en NA après nettoyage. |
| **`secu3`** | `Int64` | Troisième équipement de sécurité (mêmes modalités que `secu1`). | `-1` : valeurs brutes qui passent en NA après nettoyage. *(Voir limite d'utilisation sur la rupture 2024 ci-dessous)*. |
| **`locp`** | `Int64` | Localisation du piéton (`0` : Sans objet, `1`–`2` : Sur chaussée, `3`–`4` : Sur passage piéton, `5` : Sur trottoir, `6` : Sur accotement, `7` : Sur refuge/BAU, `8` : Sur contre-allée, `9` : Inconnue). | `-1` : Non renseigné. |
| **`actp`** | `string` | Action du piéton (`0` : Non renseigné ou sans objet, `1` : Se déplaçant sens véhicule heurtant, `2` : Sens inverse, `3` : Traversant, `4` : Masqué, `5` : Jouant/courant, `6` : Avec animal, `7`–`8` : Codes historiques conservés, `9` : Autre, `A` : Monte/descend du véhicule). | **Règle `propre-v3`** : le code `B` devient `NA` (**1 970 lignes**). Les codes `7` et `8` sont conservés, ainsi que `0` (*Non renseigné ou sans objet* pour les non-piétons, arbitrage Febbe). |
| **`etatp`** | `Int64` | Indique si le piéton accidenté était seul ou non (`1` : Seul, `2` : Accompagné, `3` : En groupe). | `-1` : Non renseigné ou non-piéton. |
| **`doublon_suspect`** | `bool` | Flag identifiant les lignes présentant des caractéristiques identiques (`True` / `False`). | **Colonne calculée (Règle R007 / `propre-v3`)** : la comparaison **exclut désormais `id_usager`**, identifiant **1 280 lignes suspectes** (contre 299 en v2). Deux lignes identiques ne correspondant pas forcément à une même personne, aucune ligne n'est supprimée automatiquement. |

---

## 5. Limites et précautions d'utilisation

Avant toute exploitation analytique ou modélisation (WP3), les points suivants doivent être pris en compte :

1. **Rupture de série sur `secu3` en 2024** :  
   On observe une rupture statistique importante sur la variable `secu3` en 2024 : le code `0` (*Aucun équipement*) apparaît **10 516 fois en 2024**, contre environ **200 à 800 fois par an** sur la période 2019–2023. Il convient d'éviter les comparaisons temporelles directes sur cette variable sans vérification préalable.
2. **Véhicules sans usagers associés (`vehicules`)** :  
   **4 009 véhicules** présents dans la table `vehicules` n'ont aucun enregistrement correspondant dans la table `usagers` (ex. véhicules en stationnement sans occupant, délits de fuite non identifiés). Il faut en tenir compte lors des jointures (`LEFT JOIN` vs `INNER JOIN`) afin de ne pas biaiser les comptages de véhicules impliqués.
3. **Multiplicité des enregistrements par accident (`lieux`)** :  
   Plusieurs lignes peuvent être rattachées à un même `num_acc` dans la table `lieux` (ex. accident survenu à une intersection impliquant plusieurs voies). Pour obtenir un unique lieu par accident et garantir une relation `1:1` avec `caracteristiques`, filtrer systématiquement sur **`lieu_principal=True`**.
4. **Modalités historiques `actp = 7` et `actp = 8`** :  
   Ces deux modalités sont conservées dans les données harmonisées `propre-v3`, mais leurs libellés historiques exacts ne sont pas confirmés par les notices méthodologiques récentes de l'ONISR. Leur interprétation doit rester prudente.
5. **Cohérence avec les statistiques historiques brutes** :  
   Les comptages indiqués dans le présent document concernent uniquement les transformations effectuées par le pipeline `propre-v3`. Ils ne doivent pas remplacer les statistiques descriptives brutes consignées dans `wp2_nettoyage/metadata/codifications/dictionnaire_baac_complet.csv`, qui constituent un niveau d'information distinct (données avant nettoyage).
