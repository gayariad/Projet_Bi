import numpy as np
from wp5_analyses.preparation import (
    CATEGORIELLES,
    NUMERIQUES,
    CIBLE,
    table_analyse,
)
from wp5_analyses.protocole import (
    lire_decoupage,
    controler,
    verifier_table_analyse,
)


def charger_donnees():
    """Charge les données préparées selon le protocole commun"""
    return table_analyse()


def charger_decoupage():
    """Récupère le découpage commun enregistré dans PostgreSQL"""
    return lire_decoupage()


def verifier_decoupage(donnees, decoupage):
    """Vérifie la conformité du découpage au protocole commun"""

    # Validité du découpage enregistré en base
    empreinte = controler(decoupage)
    print("Validité du découpage : OK")
    print("Empreinte du test :", empreinte)

    # Correspondance exacte avec le découpage en base
    verifier_table_analyse(donnees, decoupage)
    print("Correspondance avec la base : OK")

    # Absence d'accidents communs entre apprentissage et test
    ids_app = set(donnees.X_app.index)
    ids_test = set(donnees.X_test.index)

    communs = ids_app.intersection(ids_test)

    if communs:
        raise ValueError("Des accidents figurent dans les deux ensembles.")

    print("Nombre d'identifiants communs :", len(communs))

    # Vérification de la couverture de la table commune
    if not donnees.table.index.is_unique:
        raise ValueError("Identifiants en double dans la table commune.")

    if not donnees.X_app.index.is_unique or not donnees.X_test.index.is_unique:
        raise ValueError("Identifiants en double dans les ensembles.")

    if ids_app.union(ids_test) != set(donnees.table.index):
        raise ValueError("Le découpage ne couvre pas exactement la table commune.")

    print("Couverture de la table commune : OK")

    # Vérification des proportions
    total = len(donnees.table)
    print(f"Part apprentissage : {len(ids_app) / total:.2%}")
    print(f"Part test : {len(ids_test) / total:.2%}")

    # Vérification de la stratification
    part_grave_app = donnees.y_app.mean()
    part_grave_test = donnees.y_test.mean()

    print(f"Part grave apprentissage : {part_grave_app:.4%}")
    print(f"Part grave test : {part_grave_test:.4%}")

    ecart = abs(part_grave_app - part_grave_test) 
    if ecart > 0.001:
        raise ValueError("Stratification non respectée")

    print("Stratification : OK")


def verifier_transformations(donnees):
    """Vérifie la conformité des données après transformation"""

    X_app = donnees.X_app
    X_test = donnees.X_test

    # Vérification des colonnes
    if not X_app.columns.equals(X_test.columns):
        raise ValueError("Les colonnes des deux ensembles diffèrent.")

    print("Colonnes identiques : OK")

    # Absence de la cible dans les variables explicatives
    if CIBLE in X_app.columns or CIBLE in X_test.columns:
        raise ValueError("Fuite de données : présence de la cible.")

    print("Absence de la cible dans X : OK")

    # Correspondance entre les données et leurs cibles
    if not X_app.index.equals(donnees.y_app.index):
        raise ValueError("Indices X_app et y_app différents.")

    if not X_test.index.equals(donnees.y_test.index):
        raise ValueError("Indices X_test et y_test différents.")

    print("Correspondance entre X et y : OK")

    # Absence de valeurs manquantes
    if X_app.isna().any().any() or X_test.isna().any().any():
        raise ValueError("Valeurs manquantes après transformation.")

    print("Absence de valeurs manquantes : OK")

    # Vérification de la standardisation
    for colonne in NUMERIQUES:
        moyenne = X_app[colonne].mean()
        ecart_type = X_app[colonne].std(ddof=0)

        print(f"{colonne} : moyenne = {moyenne:.6f}, "
              f"écart-type = {ecart_type:.6f}")

        if not np.isclose(moyenne, 0, atol=1e-6):
            raise ValueError(f"{colonne} : moyenne différente de 0.")

        if not np.isclose(ecart_type, 1, atol=1e-6):
            raise ValueError(f"{colonne} : écart-type différent de 1.")

    print("Standardisation de l'apprentissage : OK")
    
    # Vérification de l'encodage One-Hot
    for variable in CATEGORIELLES:
        colonnes = [
            c for c in X_app.columns
            if c.startswith(f"{variable}_")
        ]

        if not colonnes:
            raise ValueError(f"{variable} : encodage absent.")

        for X in [X_app, X_test]:
            if not X[colonnes].isin([0, 1]).all().all():
                raise ValueError(f"{variable} : valeurs non binaires.")

        if not X_app[colonnes].sum(axis=1).eq(1).all():
            raise ValueError(f"{variable} : encodage incorrect.")

        if not X_test[colonnes].sum(axis=1).le(1).all():
            raise ValueError(f"{variable} : encodage test incorrect.")

    print("Encodage One-Hot : OK")


if __name__ == "__main__":
    donnees = charger_donnees()
    decoupage = charger_decoupage()

    print("Nombre total d'accidents :", len(donnees.table))
    print("Apprentissage :", donnees.X_app.shape)
    print("Test :", donnees.X_test.shape)

    print("\nDécoupage enregistré en base :")
    print(decoupage.value_counts())

    print("\nExtrait du découpage :")
    print(decoupage.head())

    print("\n--- Vérification du découpage ---")
    verifier_decoupage(donnees, decoupage)

    print("\n--- Vérification des transformations ---")
    verifier_transformations(donnees)