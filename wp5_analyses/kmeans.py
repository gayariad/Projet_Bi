"""WP5-05 : K-means sur la table d'analyse commune.

Entraîné sur l'apprentissage seulement, test rattaché au centre le plus proche,
gravité utilisée uniquement pour décrire les groupes. Choix de k : coude.py et silhouette.py.

    python -m wp5_analyses.kmeans --k 4 [--sauver]
"""

import argparse
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
from sklearn.cluster import KMeans

from wp5_analyses.preparation import GRAINE, table_analyse

N_INIT = 10
MAX_ITER = 300
K_PROVISOIRE = 4
CACHE = Path(__file__).resolve().parents[1] / "cache"


@dataclass
class ResultatKmeans:
    modele: KMeans
    groupes_app: pd.Series
    groupes_test: pd.Series
    centres: pd.DataFrame
    resume: pd.DataFrame
    empreinte: str


def lancer_kmeans(X, k, graine=GRAINE, n_init=N_INIT):
    if not 2 <= k <= len(X):
        raise ValueError(f"k = {k} impossible : il faut 2 <= k <= {len(X)} lignes")
    modele = KMeans(n_clusters=k, n_init=n_init, max_iter=MAX_ITER, random_state=graine)
    return modele.fit(X)


def affecter_groupes(modele, X):
    return pd.Series(modele.predict(X), index=X.index, name="groupe")


def resumer_groupes(groupes, y):
    resume = pd.DataFrame(
        {
            "accidents": groupes.value_counts().sort_index(),
            "part": groupes.value_counts(normalize=True).sort_index().round(3),
            "part_grave": y.groupby(groupes).mean().round(3),
        }
    )
    resume.index.name = "groupe"
    return resume


def kmeans_sur_table(k=K_PROVISOIRE, ta=None, graine=GRAINE, n_init=N_INIT):
    ta = table_analyse() if ta is None else ta
    modele = lancer_kmeans(ta.X_app, k, graine=graine, n_init=n_init)
    groupes_app = pd.Series(modele.labels_, index=ta.X_app.index, name="groupe")
    centres = pd.DataFrame(modele.cluster_centers_, columns=ta.X_app.columns)
    centres.index.name = "groupe"
    return ResultatKmeans(
        modele=modele,
        groupes_app=groupes_app,
        groupes_test=affecter_groupes(modele, ta.X_test),
        centres=centres,
        resume=resumer_groupes(groupes_app, ta.y_app),
        empreinte=ta.empreinte,
    )


def sauver_groupes(res, dossier=CACHE):
    dossier.mkdir(exist_ok=True)
    sortie = pd.concat(
        [
            res.groupes_app.to_frame().assign(partie="apprentissage"),
            res.groupes_test.to_frame().assign(partie="test"),
        ]
    ).sort_index()
    fichier = dossier / f"wp5_kmeans_k{res.modele.n_clusters}.csv"
    sortie.to_csv(fichier, index_label="num_acc")
    return fichier


def afficher_kmeans(res):
    m = res.modele
    print(f"K-means k = {m.n_clusters}, {m.n_init} initialisations, graine {GRAINE}")
    print(f"empreinte du test  {res.empreinte}")
    print(f"itérations         {m.n_iter_}")
    print(f"inertie            {m.inertia_:,.0f}".replace(",", " "))
    print("\nGroupes sur l'apprentissage :")
    print(res.resume.to_string())
    print("\nRépartition du test par groupe :")
    print(res.groupes_test.value_counts(normalize=True).sort_index().round(3).to_string())


def main():
    parser = argparse.ArgumentParser(description="WP5-05 : K-means")
    parser.add_argument("--k", type=int, default=K_PROVISOIRE, help="nombre de groupes")
    parser.add_argument("--n-init", type=int, default=N_INIT, help="nombre d'initialisations")
    parser.add_argument("--sauver", action="store_true", help="écrire les groupes dans cache/")
    args = parser.parse_args()

    res = kmeans_sur_table(k=args.k, n_init=args.n_init)
    afficher_kmeans(res)
    if args.sauver:
        print(f"\nGroupes écrits dans {sauver_groupes(res)}")


if __name__ == "__main__":
    main()