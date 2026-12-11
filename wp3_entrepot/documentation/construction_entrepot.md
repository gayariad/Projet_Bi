# Construction de l'entrepôt (WP3-07)

Petit document pour expliquer comment marche construire.py et pourquoi on l'a fait comme ça.

## Principe

Le script prend les données nettoyées par WP2 et construit le schéma en étoile dans entrepot, en suivant le schéma final v05.
On peut le relancer autant qu'on veut : quand le WP2 sort une nouvelle version, on relance la même commande et tout est reconstruit.
Tout est écrit d'un coup, donc si ça plante au milieu, l'ancien entrepôt reste en place.

Pour le lancer :

    python -m wp3_entrepot.construire --test   (vérifie sans rien écrire)
    python -m wp3_entrepot.construire          (écrit dans la base, il faut URL_ETL_WP3 dans le .env)

## Etapes

1. On récupère les 4 tables du WP2 : caractéristiques, lieux, véhicules, usagers.
2. On prépare les accidents : une ligne par accident, avec les infos de la route prises sur le lieu principal. Sinon les accidents 2023-2024 qui ont plusieurs lieux seraient comptés plusieurs fois. On calcule aussi l'heure et la tranche horaire.
3. On prépare les véhicules : on ajoute un groupe (vélo, EDPM, 2RM, VL, VU, PL, bus/car, autre) à partir de catv.
4. On prépare les usagers : âge au moment de l'accident, tranche d'âge et copie_doublon.
5. On construit les dimensions avec les combinaisons distinctes de leurs colonnes, numérotées de 1 à n.
6. On relie chaque accident, véhicule et usager à ses dimensions.
7. On ajoute les libellés FR et EN avec la table de Sidi (ref_modalites, WP3-04), puis la ligne -1 "Unknown" dans chaque dimension.
8. On construit fait_usager.
9. On vérifie, puis on écrit dans la base et on recrée la vue v_accidents.

## Tables de faits et tables de dim

Fait :

- fait_usager : une ligne par usager (745 158). On y trouve grav, l'heure, la tranche horaire, les coordonnées et des compteurs à 0 ou 1 (nb_tues, nb_blesses_hospitalises, nb_blesses_legers, nb_indemnes, nb_grav_non_renseignee), comme ça dans Power BI il suffit de faire des sommes.

Dimensions :

- dim_date : un jour de 2019 à 2024, avec les jours fériés, le week-end et la saison.
- dim_lieu : département et commune. Les libellés et la région seront ajoutés par le WP3-10.
- dim_route : type de route, état de la chaussée, vitesse max, profil, agglomération, intersection...
- dim_conditions : luminosité, météo, type de collision.
- dim_usager : catégorie, sexe, tranche d'âge, équipements de sécurité, trajet.
- dim_vehicule : catégorie et groupe de véhicule, obstacle, choc, manœuvre, motorisation.

Hors étoile :

- ref_gravite : les 5 codes de gravité avec leurs libellés (-1 = non renseigné).
- v_accidents : une vue avec une ligne par accident (nb de véhicules, d'usagers, de tués... et gravite_max). Pratique pour compter les accidents.
- ref_modalites : la table des codes BAAC avec leurs libellés, chargée pour le WP3-04.

## Choix réalisés

On suit le schéma v05, on n'a rien ajouté ni enlevé.

- La gravité est dans le fait et pas dans dim_usager, vu que c'est ce qu'on compte partout.
- Chaque dimension a une ligne -1 "Unknown". Aucune clé du fait n'est vide : quand la valeur manque, elle pointe sur -1. Pour l'instant ça arrive pour 22 usagers dont le véhicule n'a aucune info.
- grav vide (419 usagers) devient -1, comme ça elle pointe toujours sur ref_gravite.
- gravite_max dans la vue : on ne peut pas faire un MAX(grav) parce que les codes ne sont pas dans l'ordre de gravité (2 = tué, 3 = hospitalisé, 4 = léger, 1 = indemne). On passe par un classement : tué, puis hospitalisé, puis léger, puis indemne.
- Tranche horaire : nuit (00:00-06:59), pointe matin (07:00-09:59), journée (10:00-16:59), pointe soir (17:00-19:59), soirée (20:00-23:59). Si l'heure manque on met Unknown (pour l'instant ça n'arrive pas dans les données du WP2). Au début on avait juste matin / après-midi mais on perdait les heures de pointe.
- La clé fait_usager_id est donnée après un tri sur toutes les colonnes, comme dans notre réponse au contrat WP2. Elle ne bouge pas tant que la livraison du WP2 est la même.
- On ne supprime aucune ligne. Les doublons sont juste signalés (doublon_suspect du WP2, copie_doublon de notre côté). Pour dédoublonner, il faut filtrer sur copie_doublon = FALSE.

## Vérifications

Le script n'écrit rien si :
- fait_usager n'a pas autant de lignes que la table usagers du WP2
- des accidents n'ont aucun usager dans le fait
- il y a moins de 50 000 lignes
- un usager n'est pas compté exactement une fois dans les compteurs de gravité
- une clé du fait est vide ou pointe vers une ligne qui n'existe pas dans sa dimension
- un code grav n'existe pas dans ref_gravite
- une clé est en double

Sur propre-v3 tout passe, et on retrouve bien 3 498 tués en 2019, comme l'ONISR.

## Tests en local

J'ai testé au fur et à mesure pendant le développement. À chaque changement (nouveau modèle, passage à propre-v3, retours de Mouad, schéma final v05), je relançais le script en mode --test pour vérifier les volumes et les chiffres. Au début j'ai aussi testé quelques requêtes sur une base SQLite en mémoire.

Ensuite, avant d'écrire dans la vraie base, j'ai testé le script sur une base PostgreSQL 16 en local (dans Docker), avec le même schéma entrepot, une première fois sur la version d'avant du modèle puis sur la v05 :

- Chargement complet : toutes les tables + la vue + version sont écrites en 1 minute environ.
- Relance : on relance une 2e fois, les tables sont bien remplacées, pas de lignes en double (toujours 745 158 usagers). La vue ne bloque pas la relance (le script la supprime avant de remplacer les tables puis la recrée).
- Clés : aucune ligne de fait_usager sans sa ligne dans les dimensions ou dans ref_gravite.
- Types : dep, com et num_acc sont bien en texte, les codes en entier, les dates en date, l'heure en time, les indicateurs en booléen.
- Chiffres en SQL avec la vue : 58 840 accidents et 3 498 tués en 2019, c'est le total France entière de l'ONISR.
- Panne : sur la version d'avant, j'ai fait planter le script exprès au milieu de l'écriture (le but c'était de vérifier que la transaction marche : les tables sont écrites l'une après l'autre, donc sans transaction un plantage au milieu laisserait un entrepôt à moitié mis à jour). Résultat, rien n'a été modifié : la table qui venait d'être réécrite avait toujours son ancien etl_batch_id. La partie écriture n'a pas changé depuis, donc on peut relancer sans risque.

## A checker

- dim_route fait environ 61 000 lignes, surtout à cause de la vitesse max. On pourra faire des tranches si c'est trop lourd.
- Le découpage gravite_max est une proposition (point ouvert du schéma), à valider avec l'équipe.
- Attention pour les KPIs par type d'usager : un piéton est rattaché au véhicule qui l'a percuté. Il faut d'abord prendre les piétons (catu = 3), puis le groupe de véhicule.
- Le script a besoin du fichier ref_modalites.csv, qui arrive avec la PR WP3-04.

## Transformations propres à l'entrepôt (WP3-08)

Le nettoyage (formats, valeurs manquantes) reste au WP2. Le WP3 calcule seulement les colonnes
dont le modèle en étoile a besoin. Tout est dans `construire.py` et `calendrier_scolaire.py`,
et testé dans `tests/test_transformations.py` (sans connexion à la base) :

    python -m pytest wp3_entrepot/tests/test_transformations.py -v

### Dates (dim_date)

- Une ligne par jour du 01/01/2019 au 31/12/2024 (2 192 jours), plus la ligne -1 « Unknown ».
  Tous les jours sont présents, même sans accident, pour que les courbes n'aient pas de trous.
- `date_id` = AAAAMMJJ en entier (ex : 20240131). Le fait le calcule à partir de `date_accident`.
- `jour_semaine` : 1 = lundi … 7 = dimanche ; `nom_jour` : lundi … dimanche (pour la heatmap du KPI 14).
  Dans Power BI, trier `nom_jour` par `jour_semaine` et `nom_mois` par `mois`
  (Outils de colonne → Trier par colonne), sinon l'ordre est alphabétique.
- Libellés anglais pour le rapport et les dashboards en anglais : `nom_jour_en` (Monday…),
  `nom_mois_en` (January…) et `saison_en` (winter, spring, summer, autumn). Mêmes règles de tri.
- `semaine_iso` et `annee_iso` : numéro de semaine ISO et l'année à laquelle cette semaine
  appartient. Les premiers jours de janvier peuvent être dans la dernière semaine de l'année
  d'avant (le 01/01/2021 est en semaine 53 de 2020), et les derniers jours de décembre dans la
  semaine 1 de l'année suivante (le 31/12/2024 est en semaine 1 de 2025). Pour un graphique
  par semaine, utiliser le couple (`annee_iso`, `semaine_iso`), jamais (`annee`, `semaine_iso`).
- `saison` : saisons météorologiques (hiver = décembre à février, etc.).
- `est_ferie` : les 11 jours fériés nationaux. Pâques est calculé (algorithme de Meeus), d'où
  le lundi de Pâques, l'Ascension et le lundi de Pentecôte. Les 2 jours fériés propres à
  l'Alsace-Moselle (Vendredi saint, 26 décembre) ne sont pas comptés.
- `vacances_scolaires` : VRAI si au moins une zone (A, B ou C) est en vacances ce jour-là.
  Source : calendrier scolaire officiel du ministère (data.education.gouv.fr). Les dates sont
  écrites dans `calendrier_scolaire.py`, car le dépôt n'accepte aucun fichier de données.
  On compte les 5 périodes de vacances (Toussaint, Noël, hiver, printemps, été) ;
  le pont de l'Ascension, la Corse et l'outre-mer ne sont pas pris en compte.
  Les fermetures d'écoles du confinement de 2020 ne sont pas des vacances : ces jours restent à FAUX.
  Cela fait 137 à 153 jours par an selon les années (2021 est plus bas, car le printemps était
  commun aux 3 zones).
  Limite : comme les vacances d'hiver et de printemps sont décalées entre zones, environ 4 semaines
  sont marquées au lieu de 2 pour chaque zone. Une comparaison « pendant / hors vacances » est donc
  diluée en février et en avril. Pour être exact, il faudrait rattacher chaque département à sa zone
  (pas fait, faute de temps).
  Source vérifiée dans le CSV du ministère : par exemple, au printemps 2020, la zone C (Paris, Créteil,
  Versailles, Montpellier, Toulouse) était en vacances du 4 au 20 avril et la zone B du 11 au 27 avril.

### Heures (fait_usager)

- `heure_accident` (TIME) : l'heure exacte, prise dans `datetime_accident` du WP2.
- `heure` (0 à 23) : l'heure seule, pour la heatmap jour × heure du KPI 14. Vide si l'heure manque.
- `tranche_horaire` : découpage validé par l'équipe, qui fait ressortir les trajets domicile-travail :
  nuit (0h-6h), pointe matin (7h-9h), journée (10h-16h), pointe soir (17h-19h), soirée (20h-23h).
  « Unknown » si l'heure manque (n'arrive pas sur propre-v3).

### Âge et tranche d'âge

- `age_accident` (fait_usager) = année de l'accident − `an_nais`.
  Si `an_nais` est vide, ou si l'âge n'est pas entre 0 et 120 ans, l'âge reste NULL.
  Depuis 2021, les usagers en fuite n'ont pas d'année de naissance : ils sont donc sans âge.
- `tranche_age` (dim_usager) : les tranches de l'ONISR, pour comparer nos chiffres aux bilans
  officiels : 0-14, 15-17, 18-24, 25-34, 35-44, 45-54, 55-64, 65-74, 75+.
  Pas de tranche « Non renseigné » dans la base (NULL conservé, voir CONVENTIONS_SQL.md) :
  Power BI l'affiche « Non renseigné », à montrer à part sur la pyramide des âges (KPI 12).

### Clés

- Clés de substitution : chaque dimension numérote ses combinaisons distinctes de 1 à n
  (`lieu_id`, `route_id`, `conditions_id`, `usager_id`, `vehicule_id`).
  Elles sont stables tant que la livraison du WP2 ne change pas, mais pas d'une version
  à l'autre : on ne les stocke pas en dehors de l'entrepôt.
- Membre -1 « Unknown » dans chaque dimension : les clés du fait ne sont jamais NULL, ce qui
  évite de perdre des lignes dans les jointures. Une ligne du fait pointe sur -1 quand toutes
  les colonnes de sa dimension sont vides (ex : 22 usagers dont le véhicule n'a aucune
  information sur propre-v3).
- Les piétons ne sont pas sur -1 : la BAAC les rattache au véhicule qui les a heurtés.
  Pour les KPI par type d'usager, filtrer d'abord les piétons (`catu = 3`).
- Dimensions dégénérées gardées dans le fait : `num_acc`, `id_vehicule`, `id_usager`
  (`id_usager` est vide en 2019-2020).
