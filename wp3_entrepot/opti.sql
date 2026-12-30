-- Contraintes, Index, Vues analytiques & Accès Power BI

-- Travail dans le schéma entrepot
SET search_path = entrepot, public;

-- Suppression des contraintes existantes pour éviter les conflits lors de la création des nouvelles contraintes
ALTER TABLE IF EXISTS entrepot.fait_usager
DROP CONSTRAINT IF EXISTS pk_fait_usager,
DROP CONSTRAINT IF EXISTS fk_fait_usager_date,
DROP CONSTRAINT IF EXISTS fk_fait_usager_conditions,
DROP CONSTRAINT IF EXISTS fk_fait_usager_usager,
DROP CONSTRAINT IF EXISTS fk_fait_usager_lieu,
DROP CONSTRAINT IF EXISTS fk_fait_usager_route,
DROP CONSTRAINT IF EXISTS fk_fait_usager_vehicule,
DROP CONSTRAINT IF EXISTS fk_fait_usager_gravite,
DROP CONSTRAINT IF EXISTS ck_fait_usager_compteurs,
DROP CONSTRAINT IF EXISTS ck_fait_usager_age,
DROP CONSTRAINT IF EXISTS ck_fait_usager_annee_source,
DROP CONSTRAINT IF EXISTS ck_fait_usager_tranche_horaire;

ALTER TABLE IF EXISTS entrepot.dim_date
DROP CONSTRAINT IF EXISTS pk_dim_date,
DROP CONSTRAINT IF EXISTS uk_dim_date_accident,
DROP CONSTRAINT IF EXISTS ck_dim_date_mois,
DROP CONSTRAINT IF EXISTS ck_dim_date_trimestre,
DROP CONSTRAINT IF EXISTS ck_dim_date_jour_semaine;

ALTER TABLE IF EXISTS entrepot.dim_route
DROP CONSTRAINT IF EXISTS pk_dim_route,
DROP CONSTRAINT IF EXISTS ck_dim_route_vma;

ALTER TABLE IF EXISTS entrepot.dim_conditions
DROP CONSTRAINT IF EXISTS pk_dim_conditions;

ALTER TABLE IF EXISTS entrepot.dim_usager
DROP CONSTRAINT IF EXISTS pk_dim_usager;

ALTER TABLE IF EXISTS entrepot.dim_lieu
DROP CONSTRAINT IF EXISTS pk_dim_lieu;

ALTER TABLE IF EXISTS entrepot.dim_vehicule
DROP CONSTRAINT IF EXISTS pk_dim_vehicule;

ALTER TABLE IF EXISTS entrepot.ref_gravite
DROP CONSTRAINT IF EXISTS pk_ref_gravite;

ALTER TABLE IF EXISTS entrepot.ref_population_dep
DROP CONSTRAINT IF EXISTS pk_ref_population_dep,
DROP CONSTRAINT IF EXISTS ck_ref_population_dep_positif;

ALTER TABLE IF EXISTS entrepot.ref_modalites
DROP CONSTRAINT IF EXISTS pk_ref_modalites;

-- Création des clés primaires
ALTER TABLE entrepot.dim_date
ADD CONSTRAINT pk_dim_date PRIMARY KEY (date_id),
ADD CONSTRAINT uk_dim_date_accident UNIQUE (date_accident);

ALTER TABLE entrepot.dim_conditions
ADD CONSTRAINT pk_dim_conditions PRIMARY KEY (conditions_id);

ALTER TABLE entrepot.dim_usager
ADD CONSTRAINT pk_dim_usager PRIMARY KEY (usager_id);

ALTER TABLE entrepot.dim_lieu
ADD CONSTRAINT pk_dim_lieu PRIMARY KEY (lieu_id);

ALTER TABLE entrepot.dim_route
ADD CONSTRAINT pk_dim_route PRIMARY KEY (route_id);

ALTER TABLE entrepot.dim_vehicule
ADD CONSTRAINT pk_dim_vehicule PRIMARY KEY (vehicule_id);

ALTER TABLE entrepot.ref_gravite
ADD CONSTRAINT pk_ref_gravite PRIMARY KEY (code);

ALTER TABLE entrepot.fait_usager
ADD CONSTRAINT pk_fait_usager PRIMARY KEY (fait_usager_id);

ALTER TABLE entrepot.ref_population_dep
ADD CONSTRAINT pk_ref_population_dep PRIMARY KEY (dep, annee);

ALTER TABLE entrepot.ref_modalites
ADD CONSTRAINT pk_ref_modalites PRIMARY KEY (variable, code);

-- Ajout des contraintes de clés étrangères
ALTER TABLE entrepot.fait_usager
ADD CONSTRAINT fk_fait_usager_date FOREIGN KEY (date_id) REFERENCES entrepot.dim_date (date_id),
ADD CONSTRAINT fk_fait_usager_conditions FOREIGN KEY (conditions_id) REFERENCES entrepot.dim_conditions (conditions_id),
ADD CONSTRAINT fk_fait_usager_usager FOREIGN KEY (usager_id) REFERENCES entrepot.dim_usager (usager_id),
ADD CONSTRAINT fk_fait_usager_lieu FOREIGN KEY (lieu_id) REFERENCES entrepot.dim_lieu (lieu_id),
ADD CONSTRAINT fk_fait_usager_route FOREIGN KEY (route_id) REFERENCES entrepot.dim_route (route_id),
ADD CONSTRAINT fk_fait_usager_vehicule FOREIGN KEY (vehicule_id) REFERENCES entrepot.dim_vehicule (vehicule_id),
ADD CONSTRAINT fk_fait_usager_gravite FOREIGN KEY (grav) REFERENCES entrepot.ref_gravite (code);

-- Ajout des contraintes métiers
ALTER TABLE entrepot.fait_usager
ADD CONSTRAINT ck_fait_usager_compteurs
CHECK (
    nb_indemnes >= 0
    AND nb_tues >= 0
    AND nb_blesses_hospitalises >= 0
    AND nb_blesses_legers >= 0
    AND nb_grav_non_renseignee >= 0
),
ADD CONSTRAINT ck_fait_usager_age
CHECK (age_accident IS NULL OR (age_accident >= 0 AND age_accident <= 120)),
ADD CONSTRAINT ck_fait_usager_annee_source
CHECK (annee_source BETWEEN 2019 AND 2024),
ADD CONSTRAINT ck_fait_usager_tranche_horaire
CHECK (tranche_horaire IS NULL OR tranche_horaire IN ('journée', 'pointe soir', 'pointe matin', 'soirée', 'nuit', 'Unknown'));

ALTER TABLE entrepot.dim_date
ADD CONSTRAINT ck_dim_date_mois
CHECK (mois BETWEEN 1 AND 12),
ADD CONSTRAINT ck_dim_date_trimestre
CHECK (trimestre BETWEEN 1 AND 4),
ADD CONSTRAINT ck_dim_date_jour_semaine
CHECK (jour_semaine BETWEEN 1 AND 7);

ALTER TABLE entrepot.dim_route
ADD CONSTRAINT ck_dim_route_vma
CHECK (vma IS NULL OR vma = -1 OR vma >= 0);

ALTER TABLE entrepot.ref_population_dep
ADD CONSTRAINT ck_ref_population_dep_positif
CHECK (population IS NULL OR population >= 0);

-- Partie INDEX :
-- INDEXES sur les tables de faits et de dimensions pour améliorer les performances des requêtes d'analyse

-- Index sur la table de fait (fait_usager)
CREATE INDEX IF NOT EXISTS idx_fait_usager_date_id
ON entrepot.fait_usager (date_id);

CREATE INDEX IF NOT EXISTS idx_fait_usager_lieu_id
ON entrepot.fait_usager (lieu_id);

CREATE INDEX IF NOT EXISTS idx_fait_usager_conditions_id
ON entrepot.fait_usager (conditions_id);

CREATE INDEX IF NOT EXISTS idx_fait_usager_route_id
ON entrepot.fait_usager (route_id);

CREATE INDEX IF NOT EXISTS idx_fait_usager_vehicule_id
ON entrepot.fait_usager (vehicule_id);

CREATE INDEX IF NOT EXISTS idx_fait_usager_usager_id
ON entrepot.fait_usager (usager_id);

CREATE INDEX IF NOT EXISTS idx_fait_usager_grav
ON entrepot.fait_usager (grav);

CREATE INDEX IF NOT EXISTS idx_fait_usager_num_acc
ON entrepot.fait_usager (num_acc);

CREATE INDEX IF NOT EXISTS idx_fait_usager_heure
ON entrepot.fait_usager (heure_accident);

CREATE INDEX IF NOT EXISTS idx_fait_usager_tranche_horaire
ON entrepot.fait_usager (tranche_horaire);

-- Index sur les dimensions répondant aux KPIs

-- pour la table dim_date
CREATE INDEX IF NOT EXISTS idx_dim_date_annee_mois
ON entrepot.dim_date (annee, mois);

CREATE INDEX IF NOT EXISTS idx_dim_date_jour_semaine
ON entrepot.dim_date (jour_semaine, est_weekend);

-- pour la table dim_lieu
CREATE INDEX IF NOT EXISTS idx_dim_lieu_dep_region
ON entrepot.dim_lieu (dep, region, metropole);

CREATE INDEX IF NOT EXISTS idx_dim_lieu_dep_com
ON entrepot.dim_lieu (dep, com);

-- pour la table dim_conditions
CREATE INDEX IF NOT EXISTS idx_dim_conditions_facteurs
ON entrepot.dim_conditions (lum, atm);

-- pour la table dim_route
CREATE INDEX IF NOT EXISTS idx_dim_route_catr_agg_surf
ON entrepot.dim_route (catr, agg, surf);

-- pour la table dim_usager
CREATE INDEX IF NOT EXISTS idx_dim_usager_catu_sexe_age
ON entrepot.dim_usager (catu, sexe, tranche_age);

-- pour la table dim_vehicule
CREATE INDEX IF NOT EXISTS idx_dim_vehicule_catv_groupe
ON entrepot.dim_vehicule (catv, groupe_vehicule);

-- Partie VUES :

DROP VIEW IF EXISTS
entrepot.v_departement_annee,
entrepot.v_commune,
entrepot.v_temporel,
entrepot.v_route_condition,
entrepot.v_usager_vehicule;

/* Vue sur le bilan annuel par département et région
On vise les KPI sur l'évolution annuelle, la répartition géographique et les taux qui sont rapportés à la population
*/
CREATE OR REPLACE VIEW entrepot.v_departement_annee AS
SELECT
    d.annee,
    l.dep,
    l.libelle_dep,
    l.region,
    p.population,
    COUNT(DISTINCT f.num_acc) AS nb_accidents,
    COUNT(DISTINCT f.num_acc) FILTER (WHERE f.grav = 2) AS nb_accidents_mortels,
    SUM(f.nb_tues) AS nb_tues,
    SUM(f.nb_blesses_hospitalises + f.nb_blesses_legers) AS nb_blesses,
    ROUND(SUM(f.nb_tues) * 1000000.0 / NULLIF(p.population, 0), 2) AS taux_tues_million_hab,
    ROUND(COUNT(DISTINCT f.num_acc) * 100000.0 / NULLIF(p.population, 0), 2) AS taux_accidents_100k_hab
FROM entrepot.fait_usager AS f
INNER JOIN entrepot.dim_date AS d ON f.date_id = d.date_id
INNER JOIN entrepot.dim_lieu AS l ON f.lieu_id = l.lieu_id
LEFT JOIN entrepot.ref_population_dep AS p ON l.dep = p.dep AND d.annee = p.annee
WHERE f.date_id <> -1 AND f.lieu_id <> -1 AND NOT f.copie_doublon
GROUP BY d.annee, l.dep, l.libelle_dep, l.region, p.population;


/* Vue sur le bilan global par commune
On vise les KPI sur l'identification des zones urbaines et des communes les plus touchées
*/
CREATE OR REPLACE VIEW entrepot.v_commune AS
SELECT
    l.dep,
    l.libelle_dep,
    l.region,
    l.com,
    l.libelle_commune,
    l.population_com_2023,
    COUNT(DISTINCT f.num_acc) AS nb_accidents,
    COUNT(DISTINCT f.num_acc) FILTER (WHERE f.grav = 2) AS nb_accidents_mortels,
    SUM(f.nb_tues) AS nb_tues,
    SUM(f.nb_blesses_hospitalises + f.nb_blesses_legers) AS nb_blesses
FROM entrepot.fait_usager AS f
INNER JOIN entrepot.dim_lieu AS l ON f.lieu_id = l.lieu_id
WHERE f.lieu_id <> -1 AND NOT f.copie_doublon
GROUP BY l.dep, l.libelle_dep, l.region, l.com, l.libelle_commune, l.population_com_2023;


/* Vue sur la répartition temporelle
On vise les KPI sur la saisonnalité et l'impact des jours, week-ends, jours fériés et vacances
*/
CREATE OR REPLACE VIEW entrepot.v_temporel AS
SELECT
    d.annee,
    d.mois,
    d.nom_mois,
    d.jour_semaine,
    d.nom_jour,
    d.est_weekend,
    d.est_ferie,
    d.saison,
    d.vacances_scolaires,
    f.heure,
    f.tranche_horaire,
    COUNT(DISTINCT f.num_acc) AS nb_accidents,
    COUNT(DISTINCT f.num_acc) FILTER (WHERE f.grav = 2) AS nb_accidents_mortels,
    SUM(f.nb_tues) AS nb_tues,
    SUM(f.nb_blesses_hospitalises + f.nb_blesses_legers) AS nb_blesses
FROM entrepot.fait_usager AS f
INNER JOIN entrepot.dim_date AS d ON f.date_id = d.date_id
WHERE f.date_id <> -1 AND NOT f.copie_doublon
GROUP BY
    d.annee,
    d.mois,
    d.nom_mois,
    d.jour_semaine,
    d.nom_jour,
    d.est_weekend,
    d.est_ferie,
    d.saison,
    d.vacances_scolaires,
    f.heure,
    f.tranche_horaire;

/* Vue sur les facteurs routiers et conditions de l'environnement
On vise les KPI sur l'impact du type de route, de la vma, de la météo, de la luminosité et du type de collision
*/
CREATE OR REPLACE VIEW entrepot.v_route_condition AS
SELECT
    d.annee,
    r.catr,
    r.libelle_catr_en,
    r.agg,
    r.vma,
    r.surf,
    r.libelle_surf_en,
    c.lum,
    c.libelle_lum_en,
    c.atm,
    c.libelle_atm_en,
    c.col,
    c.libelle_col_en,
    COUNT(DISTINCT f.num_acc) AS nb_accidents,
    COUNT(DISTINCT f.num_acc) FILTER (WHERE f.grav = 2) AS nb_accidents_mortels,
    SUM(f.nb_tues) AS nb_tues,
    SUM(f.nb_blesses_hospitalises + f.nb_blesses_legers) AS nb_blesses,
    ROUND(COUNT(DISTINCT f.num_acc) FILTER (WHERE f.grav = 2) * 100.0 / NULLIF(COUNT(DISTINCT f.num_acc), 0), 2) AS taux_accidents_mortels_pourcent
FROM entrepot.fait_usager AS f
INNER JOIN entrepot.dim_date AS d ON f.date_id = d.date_id
INNER JOIN entrepot.dim_route AS r ON f.route_id = r.route_id
INNER JOIN entrepot.dim_conditions AS c ON f.conditions_id = c.conditions_id
WHERE f.date_id <> -1 AND f.route_id <> -1 AND f.conditions_id <> -1 AND NOT f.copie_doublon
GROUP BY
    d.annee,
    r.catr,
    r.libelle_catr_en,
    r.agg,
    r.vma,
    r.surf,
    r.libelle_surf_en,
    c.lum,
    c.libelle_lum_en,
    c.atm,
    c.libelle_atm_en,
    c.col,
    c.libelle_col_en;

/* Vue sur le profil des usagers et des véhicules
On vise les KPI sur la Vulnérabilité par catégorie d'usager et par type de véhicule
*/
CREATE OR REPLACE VIEW entrepot.v_usager_vehicule AS
SELECT
    d.annee,
    u.catu,
    u.libelle_catu_en,
    u.sexe,
    u.libelle_sexe_en,
    u.tranche_age,
    v.groupe_vehicule,
    v.catv,
    v.libelle_catv_en,
    v.obs,
    v.libelle_obs_en,
    v.choc,
    v.libelle_choc_en,
    COUNT(*) AS nb_usagers,
    SUM(f.nb_tues) AS nb_tues,
    SUM(f.nb_blesses_hospitalises) AS nb_blesses_hospitalises,
    SUM(f.nb_blesses_legers) AS nb_blesses_legers,
    SUM(f.nb_indemnes) AS nb_indemnes,
    ROUND(SUM(f.nb_tues) * 100.0 / NULLIF(COUNT(*), 0), 2) AS taux_letalite_usagers_pourcent
FROM entrepot.fait_usager AS f
INNER JOIN entrepot.dim_date AS d ON f.date_id = d.date_id
INNER JOIN entrepot.dim_usager AS u ON f.usager_id = u.usager_id
INNER JOIN entrepot.dim_vehicule AS v ON f.vehicule_id = v.vehicule_id
WHERE f.date_id <> -1 AND f.usager_id <> -1 AND NOT f.copie_doublon
GROUP BY
    d.annee,
    u.catu,
    u.libelle_catu_en,
    u.sexe,
    u.libelle_sexe_en,
    u.tranche_age,
    v.groupe_vehicule,
    v.catv,
    v.libelle_catv_en,
    v.obs,
    v.libelle_obs_en,
    v.choc,
    v.libelle_choc_en;


-- Donner l'accès lecture pour la partie Power BI:
DO $$
BEGIN
    IF NOT EXISTS(SELECT FROM pg_roles WHERE rolname = 'lecture') THEN
        CREATE ROLE lecture;
    END IF;
END
$$;

GRANT USAGE ON SCHEMA entrepot TO lecture;
GRANT SELECT ON ALL TABLES IN SCHEMA entrepot TO lecture;

-- Donner les droits même pour les tables et vues créées dans le futur
ALTER DEFAULT PRIVILEGES IN SCHEMA entrepot GRANT SELECT ON TABLES TO lecture;
