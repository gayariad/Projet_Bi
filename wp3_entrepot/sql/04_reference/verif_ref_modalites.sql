-- WP3-04 : requêtes de vérification après chargement de entrepot.ref_modalites
-- Données : wp3_entrepot/donnees/ref_modalites.csv (295 codes)
-- Le test de couverture (codes de propre absents de la référence) est fait par
-- wp3_entrepot/verifier_couverture_ref.py

-- 1. Volumétrie : attendu 295
SELECT COUNT(*) AS nb_modalites
FROM entrepot.ref_modalites;

-- 2. Répartition par famille : attendu caracteristiques 36, lieux 57, usagers 91, vehicules 111
SELECT
    famille,
    COUNT(*) AS nb_modalites
FROM entrepot.ref_modalites
GROUP BY famille
ORDER BY famille;

-- 3. label_en vides : attendu 0
SELECT COUNT(*) AS nb_label_en_vides
FROM entrepot.ref_modalites
WHERE label_en IS NULL OR TRIM(label_en) = '';

-- 4. Doublons (variable, code) : attendu 0 ligne
SELECT
    variable,
    code,
    COUNT(*) AS nb
FROM entrepot.ref_modalites
GROUP BY variable, code
HAVING COUNT(*) > 1;

-- 5. label_en en double dans une même variable : attendu 0 ligne
SELECT
    variable,
    label_en,
    COUNT(*) AS nb
FROM entrepot.ref_modalites
GROUP BY variable, label_en
HAVING COUNT(*) > 1;

-- 6. Traductions modifiées par le WP3 (note_traduction remplie) : pour information
SELECT
    famille,
    variable,
    code,
    label_en,
    note_traduction
FROM entrepot.ref_modalites
WHERE note_traduction IS NOT NULL AND TRIM(note_traduction) <> ''
ORDER BY famille, variable, code;

-- 7. Modalités dont le statut n'est pas ONISR_DOCUMENTE : pour information
SELECT
    famille,
    variable,
    code,
    statut,
    source
FROM entrepot.ref_modalites
WHERE statut IS DISTINCT FROM 'ONISR_DOCUMENTE'
ORDER BY statut, famille, variable, code;
