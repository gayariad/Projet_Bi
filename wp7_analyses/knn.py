"""Recherche des parametres KNN par validation croisee sur l'apprentissage.

Depuis la racine du depot :
    python -m wp7_analyses.knn

La recherche compare K, la distance, le seuil de vote, plusieurs tailles
d'echantillon et des listes reduites issues de l'analyse des liens. Les scores
complets sont ecrits dans wp7_analyses/sorties/recherche_parametres_knn.csv.
"""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import f1_score
from sklearn.model_selection import StratifiedKFold, train_test_split
from sklearn.neighbors import NearestNeighbors

from wp5_analyses.preparation import (
    CATEGORIELLES,
    GRAINE,
    INDICATEURS,
    NUMERIQUES,
    table_analyse,
)

SORTIE_DEFAUT = Path(__file__).resolve().parent / "sorties" / "recherche_parametres_knn.csv"
# Seuils exprimes comme proportion de voisins graves, de 5 % a 80 %.
SEUILS_DEFAUT = [round(i / 100, 2) for i in range(5, 81, 5)]

# Trois listes reduites comparent catr, vma et agg, variables assez liees a grave
# mais aussi fortement liees entre elles. "toutes" sert de point de comparaison.
LISTES_VARIABLES = {
    "top_catr": ["catr", "situ", "col", "circ", "plan", "lum", "nbv"],
    "top_vma": ["vma", "situ", "col", "circ", "plan", "lum", "nbv"],
    "top_agg": ["agg", "situ", "col", "circ", "plan", "lum", "nbv"],
    "toutes": CATEGORIELLES + NUMERIQUES + INDICATEURS,
}


def echantillon_stratifie(X, y, taille=20_000):
    """Tire un sous-echantillon stratifie depuis la partie apprentissage.

    La stratification conserve la proportion de la classe grave. Cette fonction
    ne recoit que X_app et y_app ; le jeu de test n'entre donc jamais dans le tirage.
    """
    if taille <= 0:
        raise ValueError("La taille de l'echantillon doit etre positive.")

    # Si la taille demandee depasse l'apprentissage disponible, utiliser tout X.
    if taille >= len(X):
        return X.astype(np.float32), y.astype(int)

    # La meme graine rend les sous-echantillons reproductibles.
    X_ech, _, y_ech, _ = train_test_split(
        X, y, train_size=taille, stratify=y, random_state=GRAINE
    )
    return X_ech.astype(np.float32), y_ech.astype(int)


def colonnes_pour_variables(X, variables):
    """Retient les colonnes preparees qui correspondent aux variables brutes.

    Une categorielle telle que catr devient plusieurs colonnes (catr_...). La
    recherche par prefixe les conserve toutes, y compris les indicateurs de
    valeur manquante comme vma_non_renseigne.
    """
    colonnes = []
    absentes = []
    for variable in variables:
        correspondantes = [
            colonne
            for colonne in X.columns
            if colonne == variable or colonne.startswith(f"{variable}_")
        ]
        if not correspondantes:
            absentes.append(variable)
        colonnes.extend(correspondantes)

    if absentes:
        raise ValueError(f"Variables absentes des donnees preparees : {absentes}")
    return list(dict.fromkeys(colonnes))


def scores_par_seuils(y, probabilites, folds, seuils):
    """Calcule le F1 moyen et son ecart-type hors-fold pour chaque seuil.

    Les probabilites de chaque accident proviennent du pli ou il etait en
    validation, jamais d'un modele entraine sur cet accident.
    """
    resultats = []
    for seuil in seuils:
        f1_folds = [
            f1_score(
                y.iloc[indices],
                (probabilites[indices] >= seuil).astype(int),
                zero_division=0,
            )
            for indices in folds
        ]
        resultats.append(
            {
                "seuil": seuil,
                "f1_moyen": float(np.mean(f1_folds)),
                "f1_ecart_type": float(np.std(f1_folds)),
            }
        )
    return resultats


def validation_croisee(X, y, ks, distance="euclidean", seuils=None, folds=5):
    """Evalue les K et seuils a partir des probabilites hors-fold.

    Les voisins du plus grand K sont cherches une seule fois par pli. Les votes
    cumulables de ces voisins donnent ensuite les probabilites pour chaque K.
    """
    if seuils is None:
        seuils = SEUILS_DEFAUT
    if not ks or min(ks) <= 0:
        raise ValueError("Les valeurs de K doivent etre des entiers positifs.")
    if not seuils or any(seuil < 0 or seuil > 1 for seuil in seuils):
        raise ValueError("Les seuils doivent etre compris entre 0 et 1.")

    cv = StratifiedKFold(n_splits=folds, shuffle=True, random_state=GRAINE)
    decoupages = list(cv.split(X, y))
    k_max = max(ks)
    if k_max > min(len(indices_train) for indices_train, _ in decoupages):
        raise ValueError(
            f"K maximal ({k_max}) depasse la taille d'un pli d'apprentissage."
        )

    # Chaque tableau sera rempli aux positions du pli de validation correspondant.
    probabilites = {k: np.empty(len(y), dtype=float) for k in ks}
    indices_validation = []
    y_array = y.to_numpy()

    for indices_train, indices_val in decoupages:
        # Le modele ne voit que le pli d'apprentissage courant.
        voisins = NearestNeighbors(
            n_neighbors=k_max,
            metric=distance,
            n_jobs=-1,
        )
        voisins.fit(X.iloc[indices_train])
        indices_voisins = voisins.kneighbors(
            X.iloc[indices_val], return_distance=False
        )
        # Cumul des votes graves : pour K voisins, ceci donne la proportion grave.
        etiquettes_voisins = y_array[indices_train][indices_voisins]
        cumul_graves = np.cumsum(etiquettes_voisins, axis=1)

        for k in ks:
            probabilites[k][indices_val] = cumul_graves[:, k - 1] / k
        indices_validation.append(indices_val)

    resultats = []
    for k in ks:
        for score in scores_par_seuils(y, probabilites[k], indices_validation, seuils):
            resultats.append(
                {
                    "k": k,
                    "distance": distance,
                    **score,
                }
            )
    return resultats


def rechercher_parametres(
    X,
    y,
    tailles,
    ks,
    distances,
    listes_variables,
    seuils,
    folds=5,
):
    """Compare les tailles, variables, distances, K et seuils par validation croisee."""
    resultats = []
    for taille in tailles:
        X_ech, y_ech = echantillon_stratifie(X, y, taille)
        for nom_liste, variables in listes_variables.items():
            # Selectionner toutes les colonnes one-hot correspondant aux variables.
            colonnes = colonnes_pour_variables(X_ech, variables)
            X_sel = X_ech.loc[:, colonnes]
            for distance in distances:
                scores = validation_croisee(
                    X_sel,
                    y_ech,
                    ks=ks,
                    distance=distance,
                    seuils=seuils,
                    folds=folds,
                )
                for score in scores:
                    resultats.append(
                        {
                            "echantillon": len(X_ech),
                            "variables": nom_liste,
                            "nb_colonnes_encodees": len(colonnes),
                            **score,
                        }
                    )

    # Le meilleur F1 est prioritaire ; en cas d'egalite, favoriser la stabilite.
    return pd.DataFrame(resultats).sort_values(
        ["f1_moyen", "f1_ecart_type"], ascending=[False, True]
    ).reset_index(drop=True)


def main():
    # Les options permettent de reduire la grille ou de faire un essai cible.
    parser = argparse.ArgumentParser(
        description="Recherche les parametres du KNN par validation croisee."
    )
    parser.add_argument(
        "--echantillons",
        "--echantillon",
        dest="echantillons",
        nargs="+",
        type=int,
        default=[5_000, 10_000, 20_000],
        help="tailles des sous-echantillons stratifies de l'apprentissage",
    )
    parser.add_argument(
        "--k",
        nargs="+",
        type=int,
        default=[3, 5, 7, 11, 15],
        help="valeurs de K a tester",
    )
    parser.add_argument(
        "--distances",
        nargs="+",
        choices=["euclidean", "manhattan"],
        default=["euclidean", "manhattan"],
    )
    parser.add_argument(
        "--variables",
        nargs="+",
        choices=sorted(LISTES_VARIABLES),
        default=["top_catr", "top_vma", "top_agg", "toutes"],
        help="listes de variables candidates a comparer",
    )
    parser.add_argument("--seuils", nargs="+", type=float)
    parser.add_argument("--folds", type=int, default=5)
    parser.add_argument("--sortie", type=Path, default=SORTIE_DEFAUT)
    args = parser.parse_args()

    # Eviter de lancer une CV invalide ou un seuil hors de l'intervalle des votes.
    if args.folds < 2:
        parser.error("--folds doit etre au moins egal a 2.")
    seuils = args.seuils or SEUILS_DEFAUT
    if any(seuil < 0 or seuil > 1 for seuil in seuils):
        parser.error("Tous les seuils doivent etre compris entre 0 et 1.")

    print("Chargement de la table d'analyse commune...")
    ta = table_analyse()
    listes = {nom: LISTES_VARIABLES[nom] for nom in args.variables}
    print(
        f"Apprentissage : {len(ta.X_app)} accidents "
        f"({ta.y_app.mean():.2%} graves). Le jeu de test n'est pas utilise."
    )

    resultats = rechercher_parametres(
        ta.X_app,
        ta.y_app,
        tailles=args.echantillons,
        ks=sorted(set(args.k)),
        distances=args.distances,
        listes_variables=listes,
        seuils=seuils,
        folds=args.folds,
    )

    # Le CSV contient une ligne par combinaison testee, triee du meilleur F1 au moins bon.
    args.sortie.parent.mkdir(parents=True, exist_ok=True)
    resultats.to_csv(args.sortie, index=False)
    print(f"\nMeilleures configurations ({args.folds} folds) :")
    print(resultats.head(10).to_string(index=False, float_format=lambda x: f"{x:.4f}"))
    print(f"\nResultats complets : {args.sortie}")


if __name__ == "__main__":
    main()
