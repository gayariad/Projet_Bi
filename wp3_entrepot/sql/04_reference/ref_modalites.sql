-- WP3-04 : table de référence des codes BAAC (libellés FR et EN)
-- Données : wp3_entrepot/donnees/ref_modalites.csv (295 codes, séparateur ;)

DROP TABLE IF EXISTS entrepot.ref_modalites;

CREATE TABLE entrepot.ref_modalites (
    famille TEXT NOT NULL,
    variable TEXT NOT NULL,
    code TEXT NOT NULL,
    effectif_total INTEGER,
    annees_presentes INTEGER,
    libelle TEXT NOT NULL,
    type TEXT,
    statut TEXT,
    source TEXT,
    annees TEXT,
    remarque TEXT,
    label_en TEXT NOT NULL,
    note_traduction TEXT,
    PRIMARY KEY (variable, code),
    CONSTRAINT ck_ref_modalites_label_en CHECK (TRIM(label_en) <> ''),
    CONSTRAINT ck_ref_modalites_famille CHECK (
        famille IN ('caracteristiques', 'lieux', 'usagers', 'vehicules')
    )
);
