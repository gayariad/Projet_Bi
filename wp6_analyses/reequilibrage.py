"""WP6 - Tâche 2 : comparer des stratégies de rééquilibrage de la classe Grave.

Suit le protocole commun v1.1 : une ligne par accident, variables connues au moment
de l'accident, découpage 80/20 stratifié (graine 42), seuil choisi au meilleur F1,
rappel des accidents graves comme métrique principale.

Lancement depuis la racine du repo :
    python -m wp6_analyses.reequilibrage --echantillon 3000 --graines 2   (essai rapide)
    python -m wp6_analyses.reequilibrage                                  (tout l'apprentissage)
"""
## bloc 1 : imports et réglages
import argparse
import time
from pathlib import Path

import numpy as np
import pandas as pd
from imblearn.over_sampling import RandomOverSampler
from imblearn.pipeline import Pipeline
from imblearn.under_sampling import RandomUnderSampler
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.metrics import (average_precision_score, f1_score, precision_recall_curve,
                             precision_score, recall_score)
from sklearn.model_selection import StratifiedKFold, cross_val_predict, train_test_split
from sklearn.preprocessing import OneHotEncoder
from sklearn.tree import DecisionTreeClassifier

from wp2_nettoyage.pipeline import donnees_propres

SORTIES = Path(__file__).resolve().parent / "sorties"
GRAINES = [0, 1, 2, 3,4]
N_FOLDS = 5
CIBLE = "grave"

# Variables du protocole commun (connues au moment de l'accident)
NUMERIQUES = ["heure", "vma", "nbv"]
CATEGORIELLES = ["lum", "agg", "int", "atm", "col", "mois", "jour_semaine", "an",
                 "catr", "circ", "vosp", "prof", "plan", "surf", "infra", "situ"]
INDICATRICES = ["pieton", "sans_equipement", "deux_roues", "poids_lourd"]

# Codes catv : deux-roues (vélo, cyclomoteur, scooter, moto, VAE) et poids lourds
DEUX_ROUES = {1, 2, 30, 31, 32, 33, 34, 80}
POIDS_LOURDS = {13, 14, 15, 16, 17}

#preparer une ligne par accident
## bloc 2 : préparer une ligne par accident (PROVISOIRE, en attendant la table commune)
def _cle(df):
    return df["num_acc"].astype("string").str.replace("\xa0", "", regex=False).str.strip()


def _code(serie):
    """Texte BAAC -> nombre (' 06' -> 6) ; vide ou -1 -> NaN."""
    s = pd.to_numeric(serie.astype("string").str.replace("\xa0", "", regex=False).str.strip(),
                      errors="coerce")
    return s.where(s >= 0)


def preparer_accidents(t):
    """Une ligne par accident : variables du protocole + cible grave."""
    car, lieux, usa, veh = t["caracteristiques"], t["lieux"], t["usagers"], t["vehicules"]

    # Caractéristiques : date, heure, conditions
    acc = pd.DataFrame({"num_acc": _cle(car).to_numpy()})
    for c in ["lum", "agg", "int", "atm", "col", "mois", "an"]:
        acc[c] = _code(car[c]).to_numpy()
    jour = _code(car["jour"]).to_numpy()
    dates = pd.to_datetime(pd.DataFrame({"year": acc["an"], "month": acc["mois"], "day": jour}),
                           errors="coerce")
    acc["jour_semaine"] = dates.dt.day_of_week
    acc["heure"] = pd.to_numeric(car["hrmn"].astype("string").str.split(":").str[0],
                                 errors="coerce").to_numpy()

    # Lieux : une seule ligne par accident (la première)
    li = pd.DataFrame({"num_acc": _cle(lieux).to_numpy()})
    for c in ["catr", "circ", "vosp", "prof", "plan", "surf", "infra", "situ", "vma", "nbv"]:
        li[c] = _code(lieux[c]).to_numpy()
    li = li.drop_duplicates("num_acc", keep="first")
    li["vma"] = li["vma"].where(li["vma"].between(5, 130))
    li["nbv"] = li["nbv"].where(li["nbv"].between(1, 12))

    # Usagers : cible grave + piéton + sans équipement (au moins un dans l'accident)
    us = pd.DataFrame({"num_acc": _cle(usa).to_numpy(),
                       "grave": _code(usa["grav"]).isin([2, 3]).to_numpy(),
                       "pieton": (_code(usa["catu"]) == 3).to_numpy(),
                       "sans_equipement": (_code(usa["secu1"]) == 0).to_numpy()})
    us = us.groupby("num_acc").max()

    # Véhicules : deux-roues + poids lourd (au moins un dans l'accident)
    catv = _code(veh["catv"])
    ve = pd.DataFrame({"num_acc": _cle(veh).to_numpy(),
                       "deux_roues": catv.isin(DEUX_ROUES).to_numpy(),
                       "poids_lourd": catv.isin(POIDS_LOURDS).to_numpy()})
    ve = ve.groupby("num_acc").max()

    df = acc.merge(li, on="num_acc", how="left").merge(us, on="num_acc", how="left") \
            .merge(ve, on="num_acc", how="left")
    df[[CIBLE] + INDICATRICES] = df[[CIBLE] + INDICATRICES].fillna(False).astype(int)
    assert df["num_acc"].is_unique, "un accident apparaît sur plusieurs lignes"
    return df


#recuperer les 80% d'apprentissage 
## bloc 3 : récupérer les 80 % d'apprentissage
def charger_apprentissage(n_accidents=None):
    """Renvoie X et y pour les 80 % d'apprentissage.

    ====================================================================
    À CHANGER QUAND LA TÂCHE 1 SERA FINIE : remplacer les deux lignes
    marquées PROVISOIRE par la lecture de la table commune et des
    identifiants d'apprentissage du schéma protocole.
    Ne jamais charger ici les 20 % de test.
    ====================================================================
    """
    df = preparer_accidents(donnees_propres())                                  # PROVISOIRE
    train_ids, _ = train_test_split(df["num_acc"], test_size=0.2,               # PROVISOIRE
                                    stratify=df[CIBLE], random_state=42)
    df = df[df["num_acc"].isin(train_ids)]

    if n_accidents:
        df = df.sample(n=n_accidents, random_state=42)
    X = df[NUMERIQUES + CATEGORIELLES + INDICATRICES].copy()
    X[NUMERIQUES] = X[NUMERIQUES].astype(float)
    X[CATEGORIELLES] = X[CATEGORIELLES].astype("Int64").astype(str).replace("<NA>", "manquant")
    return X, df[CIBLE].to_numpy()


#preparer les variables et figer l'arbre
## bloc 4 : préparer les variables et figer l'arbre
def encodeur():
    """Médiane pour les numériques, one-hot pour les catégorielles, 0/1 gardés tels quels."""
    return ColumnTransformer([
        ("num", SimpleImputer(strategy="median"), NUMERIQUES),
        ("cat", OneHotEncoder(handle_unknown="infrequent_if_exist", min_frequency=0.01,
                              sparse_output=False, dtype=np.float32), CATEGORIELLES),
        ("ind", "passthrough", INDICATRICES),
    ])


def arbre(poids=None):
    """Arbre volontairement figé : l'optimisation est le sujet de la tâche 3."""
    return DecisionTreeClassifier(max_depth=10, min_samples_leaf=50, class_weight=poids, random_state=0)



#technique de reequilibrage 
## bloc 5 : les techniques de rééquilibrage
def construire_strategies():
    return {
        "aucune": Pipeline([("prep", encodeur()), ("arbre", arbre())]),
        "poids_de_classe": Pipeline([("prep", encodeur()), ("arbre", arbre("balanced"))]),
        "sur_echantillonnage_1_1": Pipeline([
            ("prep", encodeur()),
            ("reeq", RandomOverSampler(sampling_strategy=1.0, random_state=0)),
            ("arbre", arbre())]),
        "sous_echantillonnage_1_1": Pipeline([
            ("prep", encodeur()),
            ("reeq", RandomUnderSampler(sampling_strategy=1.0, random_state=0)),
            ("arbre", arbre())]),
        "sous_echantillonnage_4_5": Pipeline([
            ("prep", encodeur()),
            ("reeq", RandomUnderSampler(sampling_strategy=0.8, random_state=0)),
            ("arbre", arbre())]),
    }


#choisir le seuil et verifier les folds
## bloc 6 : choisir le seuil au meilleur F1 et vérifier les folds
def meilleur_seuil(y, proba):
    """Seuil de probabilité qui donne le meilleur F1 sur les accidents graves."""
    precision, rappel, seuils = precision_recall_curve(y, proba)
    f1 = 2 * precision * rappel / np.maximum(precision + rappel, 1e-12)
    return float(seuils[np.argmax(f1[:-1])])


def verifier_folds(X, y, cv):
    for i, (train, valid) in enumerate(cv.split(X, y)):
        assert not set(X.index[train]) & set(X.index[valid]), f"accident partagé au fold {i}"
        print(f"  fold {i} : train={len(train)}  valid={len(valid)}  "
              f"taux Grave train={y[train].mean():.3f}  valid={y[valid].mean():.3f}")

##lancer et enregistrer l'experience 
## bloc 7 : lancer et enregistrer l'expérience
def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--echantillon", type=int, help="nombre d'accidents à garder (essai rapide)")
    parser.add_argument("--graines", type=int, default=len(GRAINES), help="nombre de graines")
    args = parser.parse_args()

    SORTIES.mkdir(exist_ok=True)
    X, y = charger_apprentissage(args.echantillon)
    print(f"{len(X)} accidents d'apprentissage, taux Grave = {y.mean():.3f}")

    lignes = []
    for graine in GRAINES[:args.graines]:
        cv = StratifiedKFold(n_splits=N_FOLDS, shuffle=True, random_state=graine)
        print(f"Graine {graine}")
        verifier_folds(X, y, cv)
        for nom, modele in construire_strategies().items():
            debut = time.time()
            proba = cross_val_predict(modele, X, y, cv=cv, method="predict_proba", n_jobs=4)[:, 1]
            duree = time.time() - debut
            seuil = meilleur_seuil(y, proba)
            for fold, (_, valid) in enumerate(cv.split(X, y)):
                pred = (proba[valid] >= seuil).astype(int)
                lignes.append({
                    "strategie": nom, "graine": graine, "fold": fold, "seuil": seuil,
                    "rappel": recall_score(y[valid], pred),
                    "precision": precision_score(y[valid], pred),
                    "f1": f1_score(y[valid], pred),
                    "pr_auc": average_precision_score(y[valid], proba[valid]),
                    "rappel_seuil_0_5": recall_score(y[valid], proba[valid] >= 0.5),
                    "temps_s": duree,
                })
            print(f"  {nom:<26} seuil={seuil:.2f}  rappel={np.mean([l['rappel'] for l in lignes[-N_FOLDS:]]):.3f}"
                  f"  F1={np.mean([l['f1'] for l in lignes[-N_FOLDS:]]):.3f}  ({duree:.0f} s)")

    detail = pd.DataFrame(lignes)
    detail.to_csv(SORTIES / "reequilibrage_detail.csv", index=False)
    colonnes = ["rappel", "precision", "f1", "pr_auc", "seuil", "rappel_seuil_0_5", "temps_s"]
    resume = detail.groupby("strategie")[colonnes].agg(["mean", "std"]).round(4)
    resume = resume.sort_values(("rappel", "mean"), ascending=False)
    resume.to_csv(SORTIES / "reequilibrage_resume.csv")
    pd.set_option("display.width", 250, "display.max_columns", 50)
    print(detail.groupby("strategie")[colonnes].mean().round(3).sort_values("rappel", ascending=False))


if __name__ == "__main__":
    main()