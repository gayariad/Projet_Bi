"""Recherche des parametres KNN par validation croisee sur l'apprentissage.

Depuis la racine du depot :
    python -m wp7_analyses.knn

La recherche compare K, la distance, le seuil de vote, plusieurs tailles
d'echantillon et des listes reduites issues de l'analyse des liens. Les scores
complets sont ecrits dans wp7_analyses/sorties/recherche_parametres_knn.csv.

Pour verifier que le resultat ne depend pas du tirage, repeter sur plusieurs graines :
    python -m wp7_analyses.knn --graines 42 7 123 2024 31415
Un second CSV, recherche_parametres_knn_multigraines.csv, resume alors les graines.

Pour predire le jeu de test avec le reglage retenu (les options de recherche sont ignorees) :
    python -m wp7_analyses.knn --predire
Le CSV (num_acc, prediction) est ecrit dans wp7_analyses/sorties/predictions_knn.csv.
"""

# ---------------------------------------------------------------------------
# Résultats de la recherche de paramètres (validation croisée, apprentissage seul)
#
# Protocole : 5 folds stratifiés x 5 graines (42, 7, 123, 2024, 31415).
# La graine pilote l'échantillon et les folds ; le jeu de test n'a pas servi.
#
# Réglage retenu : tout l'apprentissage (247 804 accidents), toutes les
# variables, K = 201, distance euclidienne, poids uniformes, seuil 0,30.
# F1 moyen (classe grave) : 0,6338 (graine 42 seule, 20 000 accidents,
# K = 15 : 0,6058).
#
# - Le F1 plafonne entre K = 75 et K = 301 ; plus d'accidents aide un peu.
# - Euclidienne et Manhattan sont à égalité ; euclidienne est plus rapide.
# - Sans gain : poids selon la distance, pondération des variables,
#   listes réduites (top_catr, top_vma, top_agg).
# - Seuil 0,30 contre 0,449 pour l'arbre de WP6 (rééquilibré par poids de
#   classe) : à comparer avec prudence, les modèles diffèrent.
# - Le seuil est choisi et évalué sur les mêmes prédictions hors-fold,
#   donc le F1 est légèrement optimiste.
# ---------------------------------------------------------------------------

import argparse
import time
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
SORTIE_PREDICTIONS = SORTIE_DEFAUT.with_name("predictions_knn.csv")
# Le CSV agrege est ecrit dans le meme dossier que le CSV detaille.
NOM_SORTIE_AGREGEE = "recherche_parametres_knn_multigraines.csv"
# Une configuration = une combinaison testee, independamment de la graine.
COLONNES_CONFIGURATION = [
    "echantillon",
    "variables",
    "nb_colonnes_encodees",
    "k",
    "distance",
    "seuil",
]
# Seuils exprimes comme proportion de voisins graves, de 5 % a 80 %.
SEUILS_DEFAUT = [round(i / 100, 2) for i in range(5, 81, 5)]

# Reglage retenu (voir les resultats en tete de fichier), utilise par --predire.
VARIABLES_RETENUES = "toutes"
K_RETENU = 201
DISTANCE_RETENUE = "euclidean"
SEUIL_RETENU = 0.30

# Trois listes reduites comparent catr, vma et agg, variables assez liees a grave
# mais aussi fortement liees entre elles. "toutes" sert de point de comparaison.
LISTES_VARIABLES = {
    "top_catr": ["catr", "situ", "col", "circ", "plan", "lum", "nbv"],
    "top_vma": ["vma", "situ", "col", "circ", "plan", "lum", "nbv"],
    "top_agg": ["agg", "situ", "col", "circ", "plan", "lum", "nbv"],
    "toutes": CATEGORIELLES + NUMERIQUES + INDICATEURS,
    "sans_faibles": [
        v
        for v in (CATEGORIELLES + NUMERIQUES + INDICATEURS)
        if v not in {"an", "pieton", "deux_roues", "poids_lourd", "surf", "mois"}
    ],
}


def echantillon_stratifie(X, y, taille=20_000, graine=GRAINE):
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
    X_ech, _, y_ech, _ = train_test_split(X, y, train_size=taille, stratify=y, random_state=graine)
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


def validation_croisee(X, y, ks, distance="euclidean", seuils=None, folds=5, graine=GRAINE):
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

    cv = StratifiedKFold(n_splits=folds, shuffle=True, random_state=graine)
    decoupages = list(cv.split(X, y))
    k_max = max(ks)
    if k_max > min(len(indices_train) for indices_train, _ in decoupages):
        raise ValueError(f"K maximal ({k_max}) depasse la taille d'un pli d'apprentissage.")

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
        indices_voisins = voisins.kneighbors(X.iloc[indices_val], return_distance=False)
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
    graine=GRAINE,
):
    """Compare les tailles, variables, distances, K et seuils par validation croisee.

    La graine pilote le tirage de l'echantillon et la creation des plis. Elle ne
    touche pas au decoupage apprentissage/test, fixe dans wp5_analyses.preparation.
    """
    resultats = []
    for taille in tailles:
        X_ech, y_ech = echantillon_stratifie(X, y, taille, graine=graine)
        for nom_liste, variables in listes_variables.items():
            # Selectionner toutes les colonnes one-hot correspondant aux variables.
            colonnes = colonnes_pour_variables(X_ech, variables)
            X_sel = X_ech.loc[:, colonnes]
            for distance in distances:
                debut = time.perf_counter()
                scores = validation_croisee(
                    X_sel,
                    y_ech,
                    ks=ks,
                    distance=distance,
                    seuils=seuils,
                    folds=folds,
                    graine=graine,
                )
                # Duree commune a tous les K et seuils, evalues en une seule passe.
                duree = time.perf_counter() - debut
                for score in scores:
                    resultats.append(
                        {
                            "graine": graine,
                            "echantillon": len(X_ech),
                            "variables": nom_liste,
                            "nb_colonnes_encodees": len(colonnes),
                            **score,
                            "duree_cv_s": round(duree, 3),
                        }
                    )

    # Le meilleur F1 est prioritaire ; en cas d'egalite, favoriser la stabilite.
    return (
        pd.DataFrame(resultats)
        .sort_values(["f1_moyen", "f1_ecart_type"], ascending=[False, True])
        .reset_index(drop=True)
    )


def agreger_graines(resultats):
    """Resume les scores de plusieurs graines, une ligne par configuration.

    f1_ecart_type_graines mesure la variation du F1 moyen d'une graine a l'autre,
    a ne pas confondre avec f1_ecart_type, calcule entre les plis d'une graine.
    Il est vide (NaN) s'il n'y a qu'une seule graine.
    """
    agrege = resultats.groupby(COLONNES_CONFIGURATION, as_index=False).agg(
        f1_moyen=("f1_moyen", "mean"),
        f1_ecart_type_graines=("f1_moyen", "std"),
        f1_min_graine=("f1_moyen", "min"),
        f1_max_graine=("f1_moyen", "max"),
        nb_graines=("graine", "nunique"),
    )
    return agrege.sort_values(
        ["f1_moyen", "f1_ecart_type_graines"], ascending=[False, True]
    ).reset_index(drop=True)


def predire(X_app, y_app, X_test, k=K_RETENU, distance=DISTANCE_RETENUE, seuil=SEUIL_RETENU):
    """Predit la gravite de X_test a partir de tout l'apprentissage.

    Un accident est predit grave (1) si la part de graves parmi ses K voisins
    atteint le seuil, comme dans la validation croisee. Renvoie un DataFrame
    num_acc, prediction (l'index de X_test contient les num_acc).
    """
    voisins = NearestNeighbors(n_neighbors=k, metric=distance, n_jobs=-1)
    voisins.fit(X_app.astype(np.float32))
    indices_voisins = voisins.kneighbors(X_test.astype(np.float32), return_distance=False)
    part_graves = y_app.to_numpy()[indices_voisins].mean(axis=1)
    return pd.DataFrame({"num_acc": X_test.index, "prediction": (part_graves >= seuil).astype(int)})


def generer_predictions(sortie):
    """Predit le jeu de test avec le reglage retenu, ecrit le CSV et affiche les durees."""
    debut = time.perf_counter()
    print("Chargement de la table d'analyse commune...")
    ta = table_analyse()
    colonnes = colonnes_pour_variables(ta.X_app, LISTES_VARIABLES[VARIABLES_RETENUES])
    print(
        f"KNN : K = {K_RETENU}, distance {DISTANCE_RETENUE}, seuil {SEUIL_RETENU:.2f}, "
        f"variables : {VARIABLES_RETENUES} ({len(colonnes)} colonnes encodees)\n"
        f"Apprentissage : {len(ta.X_app)} accidents, test : {len(ta.X_test)} accidents",
        flush=True,
    )

    debut_knn = time.perf_counter()
    predictions = predire(ta.X_app[colonnes], ta.y_app, ta.X_test[colonnes])
    duree_knn = time.perf_counter() - debut_knn

    sortie.parent.mkdir(parents=True, exist_ok=True)
    predictions.to_csv(sortie, index=False)
    print(f"Accidents predits graves : {predictions['prediction'].mean():.2%}")
    print(f"Temps d'execution du KNN : {duree_knn:.1f} s")
    print(f"Temps total (avec chargement) : {time.perf_counter() - debut:.1f} s")
    print(f"Predictions : {sortie}")


def main():
    # Les options permettent de reduire la grille ou de faire un essai cible.
    parser = argparse.ArgumentParser(
        description="Recherche les parametres du KNN, ou predit le jeu de test (--predire)."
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
    parser.add_argument(
        "--graines",
        nargs="+",
        type=int,
        default=[GRAINE],
        help="graines de l'echantillon et des plis (le jeu de test reste inchange)",
    )
    parser.add_argument(
        "--predire",
        action="store_true",
        help="predit le jeu de test avec le reglage retenu, sans lancer de recherche",
    )
    parser.add_argument("--sortie", type=Path, help="chemin du CSV de sortie")
    args = parser.parse_args()

    if args.predire:
        generer_predictions(args.sortie or SORTIE_PREDICTIONS)
        return
    args.sortie = args.sortie or SORTIE_DEFAUT

    # Eviter de lancer une CV invalide ou un seuil hors de l'intervalle des votes.
    if args.folds < 2:
        parser.error("--folds doit etre au moins egal a 2.")
    seuils = args.seuils or SEUILS_DEFAUT
    if any(seuil < 0 or seuil > 1 for seuil in seuils):
        parser.error("Tous les seuils doivent etre compris entre 0 et 1.")
    # Retirer les doublons en gardant l'ordre donne.
    graines = list(dict.fromkeys(args.graines))
    sortie_agregee = args.sortie.with_name(NOM_SORTIE_AGREGEE)
    if len(graines) > 1 and args.sortie.name == NOM_SORTIE_AGREGEE:
        parser.error(f"--sortie ne peut pas etre {NOM_SORTIE_AGREGEE}, reserve a l'agregat.")

    print("Chargement de la table d'analyse commune...")
    ta = table_analyse()
    listes = {nom: LISTES_VARIABLES[nom] for nom in args.variables}
    print(
        f"Apprentissage : {len(ta.X_app)} accidents "
        f"({ta.y_app.mean():.2%} graves). Le jeu de test n'est pas utilise."
    )

    # Les donnees sont chargees une seule fois ; seuls l'echantillon et les plis changent.
    debut = time.perf_counter()
    par_graine = []
    for graine in graines:
        debut_graine = time.perf_counter()
        par_graine.append(
            rechercher_parametres(
                ta.X_app,
                ta.y_app,
                tailles=args.echantillons,
                ks=sorted(set(args.k)),
                distances=args.distances,
                listes_variables=listes,
                seuils=seuils,
                folds=args.folds,
                graine=graine,
            )
        )
        print(f"Graine {graine} terminee en {time.perf_counter() - debut_graine:.1f} s", flush=True)
    resultats = (
        pd.concat(par_graine, ignore_index=True)
        .sort_values(["f1_moyen", "f1_ecart_type"], ascending=[False, True])
        .reset_index(drop=True)
    )
    print(f"Duree totale de la recherche : {time.perf_counter() - debut:.1f} s")

    # Le CSV contient une ligne par combinaison et par graine, triee du meilleur F1 au moins bon.
    args.sortie.parent.mkdir(parents=True, exist_ok=True)
    resultats.to_csv(args.sortie, index=False)
    print(f"\nMeilleures configurations ({args.folds} folds) :")
    print(resultats.head(10).to_string(index=False, float_format=lambda x: f"{x:.4f}"))
    print(f"\nResultats complets : {args.sortie}")

    if len(graines) > 1:
        agrege = agreger_graines(resultats)
        agrege.to_csv(sortie_agregee, index=False)
        print(f"\nMeilleures configurations en moyenne sur {len(graines)} graines :")
        print(agrege.head(10).to_string(index=False, float_format=lambda x: f"{x:.4f}"))
        print(f"\nResultats agreges : {sortie_agregee}")


if __name__ == "__main__":
    main()
