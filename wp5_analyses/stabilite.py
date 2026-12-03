"""WP5-06 : stabilité et validation des groupes du K-means.

Stabilité (apprentissage seul) : chaque variante (initialisation, sous-échantillon, retrait
de variables) est comparée au modèle de référence de WP5-05 (k = 4, graine 42, 10 init.).
Sous-échantillons et retraits utilisent 50 initialisations, pour ne mesurer que leur effet.
Validation : le test est rattaché aux groupes (sans rien régler) pour vérifier que tailles et
parts de graves s'y retrouvent. --voisins compare la stabilité de k avec celle de k - 1 et k + 1.

    python -m wp5_analyses.stabilite [--k 4] [--repetitions 10] [--voisins] [--sauver]
"""

import argparse
import time

import numpy as np
import pandas as pd
from scipy.optimize import linear_sum_assignment
from sklearn.metrics import adjusted_rand_score

from wp5_analyses.kmeans import CACHE, K_PROVISOIRE, lancer_kmeans
from wp5_analyses.preparation import CATEGORIELLES, GRAINE, INDICATEURS, NUMERIQUES, table_analyse

REPETITIONS = 10
N_INIT_ROBUSTE = 50
PART_SOUS_ECHANTILLON = 0.8
BLOCS = {
    "moment": ["tranche_horaire", "jour_semaine", "mois", "an"],
    "conditions": ["lum", "agg", "int", "atm", "col"],
    "route": ["catr", "circ", "vosp", "prof", "plan", "surf", "infra", "situ", "nbv", "vma"],
    "usagers et véhicules": INDICATEURS,
}


def colonnes_de(X, variables):
    """Colonnes encodées issues des variables (one-hot, numérique et son indicateur)."""
    return [c for c in X.columns if any(c == v or c.startswith(v + "_") for v in variables)]


def accord(groupes, reference):
    """Part des accidents retrouvés dans le groupe apparié : au total et par groupe."""
    # Les numéros de groupe sont arbitraires : on apparie d'abord les groupes deux à deux.
    table = pd.crosstab(np.asarray(groupes), np.asarray(reference))
    lignes, colonnes = linear_sum_assignment(-table.to_numpy())
    communs = table.to_numpy()[lignes, colonnes]
    par_groupe = pd.Series(communs, index=table.columns[colonnes]) / table.sum(axis=0)
    return communs.sum() / len(groupes), par_groupe


def comparer(groupes, reference, y):
    parts = y.groupby(np.asarray(groupes)).mean()
    tailles = pd.Series(np.asarray(groupes)).value_counts(normalize=True)
    total, par_groupe = accord(groupes, reference)
    return {
        "ari": adjusted_rand_score(reference, groupes),
        "accord": total,
        **{f"accord_groupe_{g}": v for g, v in par_groupe.sort_index().items()},
        "part_grave_max": parts.max(),
        "taille_groupe_grave": tailles[parts.idxmax()],
    }


def initialisations(X, y, reference, k, repetitions):
    for graine in range(GRAINE + 1, GRAINE + 1 + repetitions):
        for n_init in (1, 10, N_INIT_ROBUSTE):
            modele = lancer_kmeans(X, k, graine=graine, n_init=n_init)
            yield f"init. {n_init}", f"graine {graine}", comparer(modele.labels_, reference, y)


def sous_echantillons(X, y, reference, k, repetitions):
    rng = np.random.default_rng(GRAINE)
    n = round(len(X) * PART_SOUS_ECHANTILLON)
    for i in range(1, repetitions + 1):
        tirage = rng.choice(len(X), size=n, replace=False)
        modele = lancer_kmeans(X.iloc[tirage], k, n_init=N_INIT_ROBUSTE)
        # Appris sur 80 %, chaque accident de l'apprentissage est ensuite rattaché à un groupe.
        yield "sous-échantillon 80 %", f"tirage {i}", comparer(modele.predict(X), reference, y)


def variables(X, y, reference, k):
    retraits = {f"bloc {nom}": membres for nom, membres in BLOCS.items()}
    retraits |= {v: [v] for v in CATEGORIELLES + NUMERIQUES + INDICATEURS}
    for nom, membres in retraits.items():
        Xr = X.drop(columns=colonnes_de(X, membres))
        modele = lancer_kmeans(Xr, k, n_init=N_INIT_ROBUSTE)
        experience = "retrait d'un bloc" if nom.startswith("bloc ") else "retrait d'une variable"
        yield experience, nom.removeprefix("bloc "), comparer(modele.labels_, reference, y)


def stabilite(k=K_PROVISOIRE, repetitions=REPETITIONS, ta=None):
    ta = table_analyse() if ta is None else ta
    X, y = ta.X_app, ta.y_app
    reference = lancer_kmeans(X, k).labels_
    lignes = [("référence", "WP5-05", comparer(reference, reference, y))]
    for etape in (
        initialisations(X, y, reference, k, repetitions),
        sous_echantillons(X, y, reference, k, repetitions),
        variables(X, y, reference, k),
    ):
        for experience, variante, mesures in etape:
            lignes.append((experience, variante, mesures))
            ari, part = mesures["ari"], mesures["accord"]
            print(f"{experience:<24} {variante:<22} ARI {ari:.3f}  accord {part:.1%}")
    return pd.DataFrame([{"experience": e, "variante": v, **m} for e, v, m in lignes]).round(4)


def validation_test(ta, k=K_PROVISOIRE):
    """Tailles et parts de graves par groupe, apprentissage contre test (rien n'est réglé)."""
    modele = lancer_kmeans(ta.X_app, k)
    app = pd.Series(modele.labels_, index=ta.X_app.index)
    test = pd.Series(modele.predict(ta.X_test), index=ta.X_test.index)
    df = pd.DataFrame(
        {
            "part_app": app.value_counts(normalize=True),
            "part_test": test.value_counts(normalize=True),
            "grave_app": ta.y_app.groupby(app).mean(),
            "grave_test": ta.y_test.groupby(test).mean(),
        }
    ).sort_index()
    df["ecart_grave"] = df["grave_test"] - df["grave_app"]
    df.index.name = "groupe"
    return df.round(4)


def stabilite_voisins(X, k=K_PROVISOIRE, repetitions=REPETITIONS):
    """k - 1, k et k + 1 : graines (10 init.) et sous-échantillons (50 init.) comparés."""
    rng = np.random.default_rng(GRAINE)
    n = round(len(X) * PART_SOUS_ECHANTILLON)
    tirages = [rng.choice(len(X), size=n, replace=False) for _ in range(repetitions)]
    lignes = []
    for kv in range(max(2, k - 1), k + 2):
        reference = lancer_kmeans(X, kv, n_init=N_INIT_ROBUSTE).labels_
        graines = [
            adjusted_rand_score(reference, lancer_kmeans(X, kv, graine=g, n_init=10).labels_)
            for g in range(GRAINE + 1, GRAINE + 1 + repetitions)
        ]
        tirages_ari = [
            adjusted_rand_score(
                reference,
                lancer_kmeans(X.iloc[t], kv, n_init=N_INIT_ROBUSTE).predict(X),
            )
            for t in tirages
        ]
        lignes.append(
            {
                "k": kv,
                "graines_identiques_init10": sum(a >= 0.99 for a in graines),
                "ari_min_init10": min(graines),
                "ari_min_sous_echantillons": min(tirages_ari),
                "ari_moyen_sous_echantillons": float(np.mean(tirages_ari)),
            }
        )
        print(f"k = {kv} : {lignes[-1]}")
    return pd.DataFrame(lignes).set_index("k").round(4)


def resumer(df):
    return (
        df[df["experience"] != "référence"]
        .groupby("experience", sort=False)
        .agg(
            essais=("ari", "size"),
            ari_min=("ari", "min"),
            ari_moyen=("ari", "mean"),
            accord_min=("accord", "min"),
            part_grave_max_min=("part_grave_max", "min"),
            part_grave_max_max=("part_grave_max", "max"),
        )
        .round(3)
    )


def main():
    parser = argparse.ArgumentParser(description="WP5-06 : stabilité des groupes")
    parser.add_argument("--k", type=int, default=K_PROVISOIRE, help="nombre de groupes")
    parser.add_argument("--repetitions", type=int, default=REPETITIONS, help="graines et tirages")
    parser.add_argument("--voisins", action="store_true", help="comparer avec k - 1 et k + 1")
    parser.add_argument("--sauver", action="store_true", help="écrire le détail dans cache/")
    args = parser.parse_args()

    debut = time.time()
    ta = table_analyse()
    df = stabilite(k=args.k, repetitions=args.repetitions, ta=ta)
    print("\nRésumé :")
    print(resumer(df).to_string())
    print("\nAccord minimal par groupe de référence :")
    groupes = [c for c in df.columns if c.startswith("accord_groupe_")]
    print(df.groupby("experience", sort=False)[groupes].min().round(3).to_string())
    print("\nVariables dont le retrait change le plus les groupes :")
    seules = df[df["experience"] == "retrait d'une variable"].nsmallest(5, "ari")
    print(seules[["variante", "ari", "accord", "part_grave_max"]].to_string(index=False))
    print("\nValidation sur le test (parts et parts de graves par groupe) :")
    test = validation_test(ta, k=args.k)
    print(test.to_string())
    voisins = None
    if args.voisins:
        print("\nStabilité des sous-échantillons selon k :")
        voisins = stabilite_voisins(ta.X_app, k=args.k, repetitions=args.repetitions)
        print(voisins.to_string())
    if args.sauver:
        CACHE.mkdir(exist_ok=True)
        fichier = CACHE / f"wp5_stabilite_k{args.k}.csv"
        df.to_csv(fichier, index=False)
        test.to_csv(CACHE / f"wp5_stabilite_test_k{args.k}.csv")
        if voisins is not None:
            voisins.to_csv(CACHE / f"wp5_stabilite_voisins_k{args.k}.csv")
        print(f"\nDétail écrit dans {CACHE}")
    print(f"\n{len(df) - 1} variantes en {time.time() - debut:.0f} s")


if __name__ == "__main__":
    main()
