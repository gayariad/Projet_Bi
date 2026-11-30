--Contraintes, Index, Vues analytiques & Accès Power BI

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
    DROP CONSTRAINT IF EXISTS ck_fait_usager_annee_source;



ALTER TABLE IF EXISTS entrepot.dim_date
    DROP CONSTRAINT IF EXISTS pk_dim_date,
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




-- Creation des clés primaires
ALTER TABLE entrepot.dim_date 
ADD CONSTRAINT pk_dim_date PRIMARY KEY (date_id);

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



-- Ajout des contraintes de clés étrangères
ALTER TABLE entrepot.fait_usager
    ADD CONSTRAINT fk_fait_usager_date FOREIGN KEY (date_id) REFERENCES entrepot.dim_date(date_id),
    ADD CONSTRAINT fk_fait_usager_conditions FOREIGN KEY (conditions_id) REFERENCES entrepot.dim_conditions(conditions_id),
    ADD CONSTRAINT fk_fait_usager_usager FOREIGN KEY (usager_id) REFERENCES entrepot.dim_usager(usager_id),
    ADD CONSTRAINT fk_fait_usager_lieu FOREIGN KEY (lieu_id) REFERENCES entrepot.dim_lieu(lieu_id),
    ADD CONSTRAINT fk_fait_usager_route FOREIGN KEY (route_id) REFERENCES entrepot.dim_route(route_id),
    ADD CONSTRAINT fk_fait_usager_vehicule FOREIGN KEY (vehicule_id) REFERENCES entrepot.dim_vehicule(vehicule_id),
    ADD CONSTRAINT fk_fait_usager_gravite FOREIGN KEY (grav) REFERENCES entrepot.ref_gravite(code);

-- Ajout des contraintes métiers
ALTER TABLE entrepot.fait_usager
   ADD CONSTRAINT ck_fait_usager_compteurs
    CHECK( nb_indemnes >=0
           AND nb_tues >=0
           AND nb_blesses_hospitalises >= 0
           AND nb_blesses_legers >=0
           AND nb_grav_non_renseignee >=0),
   ADD CONSTRAINT ck_fait_usager_age
    CHECK( age_accident IS NULL OR (age_accident >=0 AND age_accident <= 120) ),
   ADD CONSTRAINT ck_fait_usager_annee_source
    CHECK( annee_source BETWEEN 2019 AND 2024 );

ALTER TABLE entrepot.dim_date
   ADD CONSTRAINT ck_dim_date_mois
    CHECK( mois BETWEEN 1 AND 12 ),
   ADD CONSTRAINT ck_dim_date_trimestre
    CHECK( trimestre BETWEEN 1 AND 4 ),
   ADD CONSTRAINT ck_dim_date_jour_semaine
    CHECK( jour_semaine BETWEEN 1 AND 7 );


ALTER TABLE entrepot.dim_route
    ADD CONSTRAINT ck_dim_route_vma
    CHECK( vma IS NULL OR vma = -1 OR vma > 0 );



-- Partie INDEX:

-- INDEXES sur les tables de faits et de dimensions pour améliorer les performances des requêtes d'analyse


--Index sur la table de fait (fait_usager)
CREATE INDEX IF NOT EXISTS idx_fait_usager_date_id
    ON entrepot.fait_usager(date_id);
CREATE INDEX IF NOT EXISTS idx_fait_usager_lieu_id
    ON entrepot.fait_usager(lieu_id);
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



--Index sur les dimensions répondant au KPIs

-- pour la table dim_date
CREATE INDEX IF NOT EXISTS idx_dim_date_annee_mois
    ON entrepot.dim_date (annee, mois);
CREATE INDEX IF NOT EXISTS idx_dim_date_jour_semaine
    ON entrepot.dim_date (jour_semaine, est_weekend);

-- pour la table dim_lieu
CREATE INDEX IF NOT EXISTS idx_dim_lieu_dep_region
    ON entrepot.dim_lieu (dep, region, metropole);
CREATE INDEX IF NOT EXISTS idx_dim_lieu_com
    ON entrepot.dim_lieu (com);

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
