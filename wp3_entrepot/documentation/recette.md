# Recette de l'entrepôt (WP3-12)

## OBjectif

Vérifier que l'entrepôt chargé sur Neon est juste avant que le WP4 et les WP5 à 7 s'en servent pour de bon. On regarde 4 choses, comme prévu dans la tâche :
- l'intégrité (clés, liens entre le fait et les dimensions)
- la cohérence (l'entrepôt dit la même chose que les données du WP2, et les vues disent la même chose que les tables)
- le seuil de 50 000 lignes demandé par le sujet
- 5 KPIs du WP1, comparés aux chiffres officiels de l'ONISR quand c'est possible

## Comment ça a été fait

Tout est dans le script wp3_entrepot/recette.py. Il se connecte avec le compte lecture, il ne modifie rien dans la base. Pour le relancer (par exemple après un rechargement) :

    python -m wp3_entrepot.recette

Il affiche chaque contrôle avec OK ou KO, et renvoie le code 1 s'il y a au moins un KO

Recette passée le 18/12/2026 sur l'entrepôt chargé le 11/12/2026 (commit afa74f3, données propre-v3 du WP2).

**Résultat : 65 contrôles, 65 OK, 0 KO.**

## Intégrité

| Contrôle                                                          | Attendu    | Obtenu | OK ? |
| ----------------------------------------------------------------- | ---------- | ------ | ---- |
| Clés primaires déclarées dans la base                             | 10         | 10     | OK   |
| Clés étrangères déclarées dans la base                            | 7          | 7      | OK   |
| Clé unique dans les 6 dimensions et dans fait_usager              | 0 doublon  | 0      | OK   |
| Clés de fait_usager jamais vides (les 6)                          | 0          | 0      | OK   |
| Clés de fait_usager sans orphelin dans leur dimension (les 6)     | 0          | 0      | OK   |
| Chaque dimension a sa ligne -1 (Unknown)                          | 1 par dim  | 1      | OK   |
| grav toujours présent dans ref_gravite                            | 0 hors réf | 0      | OK   |
| Usagers à clé -1 = lignes de la table rejets (dernier chargement) | 22         | 22     | OK   |

Les contraintes sont déclarées dans la base depuis opti.sql (PR #38), mais je les revérifie quand même par requête. Comme ça, si un jour une contrainte saute au rechargement, la recette le voit.

## Cohérence

| Contrôle                                                          | Attendu          | Obtenu           | OK ? |
| ----------------------------------------------------------------- | ---------------- | ---------------- | ---- |
| Usagers : entrepôt = données propres WP2                          | 745 158          | 745 158          | OK   |
| Accidents : entrepôt = données propres WP2                        | 327 628          | 327 628          | OK   |
| Chaque usager compté une seule fois dans les compteurs de gravité | 0 erreur         | 0                | OK   |
| Compteurs (nb_tues...) d'accord avec grav                         | 0 erreur         | 0                | OK   |
| Année de la date = annee_source                                   | 0 erreur         | 0                | OK   |
| tranche_horaire d'accord avec l'heure                             | 0 erreur         | 0                | OK   |
| v_accidents : accidents / tués = fait_usager                      | 327 628 / 19 877 | 327 628 / 19 877 | OK   |
| 4 vues d'Amar (département, commune, temporel, route) : accidents | 327 628          | 327 628          | OK   |
| 4 vues d'Amar : tués                                              | 19 874           | 19 874           | OK   |
| v_usager_vehicule : usagers                                       | 744 419          | 744 419          | OK   |
| Dernier chargement noté OK dans le journal                        | OK               | OK               | OK   |

Attention à l'écart de 3 tués entre v_accidents (19 877) et les vues d'Amar (19 874). Ce n'est pas une erreur : les vues d'Amar enlèvent les copies de doublons (copie_doublon), v_accidents les garde. Du coup pour les vues on compare avec fait_usager sans les copies, et ça tombe juste. Par contre il faudra que l'équipe choisisse une seule règle pour les dashboards (c'était aussi une question de Baptiste), sinon deux pages peuvent afficher 3 tués d'écart.

## Seuil de 50 000 lignes

| Contrôle | Attendu | Obtenu | OK ? |
|---|---|---|---|
| Lignes dans fait_usager | au moins 50 000 | 745 158 | OK |
| Accidents | au moins 50 000 | 327 628 | OK |

Largement au dessus, même avec une seule année (58 840 accidents en 2019).

## Les 5 KPIs

J'ai pris les KPIs "indispensables" du WP1 qu'on peut comparer à une source officielle (01, 02, 03), plus deux qui passent par les vues et la population (04, 14). Pour 01 à 03 on compte sur fait_usager entier, doublons compris, parce que c'est comme ça que l'ONISR compte.

| KPI | Contrôle | Attendu (source) | Obtenu | OK ? |
|---|---|---|---|---|
| 01 Accidents | 2019, France | 58 840 (ONISR) | 58 840 | OK |
| 01 Accidents | 2019, métropole | 56 016 (ONISR) | 56 016 | OK |
| 02 Tués | 2019, France | 3 498 (ONISR) | 3 498 | OK |
| 02 Tués | 2020, France | 2 780 (ONISR) | 2 780 | OK |
| 02 Tués | 2021, France | 3 219 (ONISR) | 3 219 | OK |
| 02 Tués | 2022, France | 3 550 (ONISR) | 3 550 | OK |
| 02 Tués | 2023, France | 3 398 (ONISR) | 3 398 | OK |
| 02 Tués | 2024, France | 3 432 (ONISR) | 3 432 | OK |
| 02 Tués | 2019 / 2023 / 2024, métropole | 3 244 / 3 167 / 3 193 (ONISR) | 3 244 / 3 167 / 3 193 | OK |
| 03 Blessés | 2019, France (hospitalisés + légers) | 74 165 (ONISR) | 74 165 | OK |
| 04 Tués / million d'hab. | v_departement_annee = calcul direct, 2019 à 2024 | 50,6 · 40,1 · 46,2 · 50,5 · 48,3 · 48,9 | pareil | OK |
| 04 Tués / million d'hab. | départements sans population | seulement les COM (975, 977, 978, 986, 987, 988) | pareil | OK |
| 14 Répartition temporelle | heatmap jour × heure complète | 7 × 24 = 168 cases | 168 | OK |
| 14 Répartition temporelle | somme de la heatmap = accidents | 327 628 | 327 628 | OK |

Quelques remarques :
- Le KPI 02 métropole ne vérifie que 3 années, parce que je n'ai trouvé le chiffre métropole seul que dans ces bilans là. Mais ça suffit pour voir que la colonne metropole de dim_lieu est juste.
- Pour le KPI 04 il n'y a pas de chiffre ONISR directement comparable (ils prennent d'autres populations). Du coup on vérifie que la vue d'Amar donne le même taux qu'un calcul fait à la main avec les sommes (et pas la moyenne des taux des départements, comme le demande le WP1 pour le KPI 08).
- Les taux du KPI 04 ci-dessus sont France entière (métropole + DOM). Les COM n'ont pas de population INSEE, donc pas de taux pour elles, c'est normal.

## Sources ONISR

Bilans définitifs (tués à 30 jours) :
- [Synthèse bilan définitif 2019](https://www.onisr.securite-routiere.gouv.fr/sites/default/files/2020-06/2020%2005%2031%20Synth%C3%A8se%20ONISR%20Bilan%20d%C3%A9finitif%202019%20vMS.pdf) et [présentation bilan définitif 2019](https://www.onisr.securite-routiere.gouv.fr/sites/default/files/2020-05/2020%2005%2030%20Pr%C3%A9sentation%20Bilan%20D%C3%A9finitif%20ONISR%202019%20vMS.pdf) : 58 840 accidents, 3 498 tués, 74 165 blessés (France), 56 016 accidents et 3 244 tués (métropole)
- [Bilan 2020](https://www.onisr.securite-routiere.gouv.fr/etat-de-l-insecurite-routiere/bilans-annuels-de-la-securite-routiere/bilan-2020-de-la-securite-routiere), [bilan 2021](https://www.onisr.securite-routiere.gouv.fr/etat-de-l-insecurite-routiere/bilans-annuels-de-la-securite-routiere/bilan-2021-de-la-securite-routiere), [bilan définitif 2022](https://www.onisr.securite-routiere.gouv.fr/sites/default/files/2023-06/2023%2005%2031_ONISR_Accidentalit%C3%A9_Bilan_d%C3%A9finitif_2022_vMS_vOM_31%20mai%2018h00.pdf)
- [Bilan 2023](https://www.onisr.securite-routiere.gouv.fr/etat-de-linsecurite-routiere/bilans-annuels-de-la-securite-routiere/bilan-2023-de-la-securite-routiere) : 3 398 tués, dont 3 167 en métropole
- [Bilan 2024](https://www.onisr.securite-routiere.gouv.fr/etat-de-linsecurite-routiere/bilans-annuels-de-la-securite-routiere/bilan-2024-de-la-securite-routiere) : 3 432 tués, dont 3 193 en métropole

## A retenir

- L'entrepôt est bon : aucun KO, et les chiffres officiels de l'ONISR tombent pile.
- A relancer après chaque rechargement de l'entrepôt. Les chiffres du WP2 sont relus à chaque fois, donc rien à toucher si le WP2 fait une nouvelle livraison. Par contre si on ajoute des tables ou des clés au schéma, il faudra changer le 10 et le 7 (nombre de clés primaires et étrangères) dans recette.py.
