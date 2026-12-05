"""WP5-05 : score de silhouette pour le choix de k (échantillon de l'apprentissage).

Usage :
    python -m wp5_analyses.silhouette
    python -m wp5_analyses.silhouette --k-min 2 --k-max 20 --sauver
"""

import argparse

import matplotlib.pyplot as plt
import pandas as pd
from sklearn.metrics import silhouette_score

from wp5_analyses.kmeans import CACHE, N_INIT, lancer_kmeans
from wp5_analyses.preparation import GRAINE, table_analyse

K_MIN = 2
K_MAX = 12
TAILLE_ECHANTILLON = 10_000


def score_silhouette(X, groupes, taille=TAILLE_ECHANTILLON, graine=GRAINE):
    echantillon = min(taille, len(X))
    if echantillon < len(X):
        return float(silhouette_score(X, groupes, sample_size=echantillon, random_state=graine))
    return float(silhouette_score(X, groupes))


def calculer_silhouettes(
    X_app, k_min=K_MIN, k_max=K_MAX, graine=GRAINE, n_init=N_INIT, taille=TAILLE_ECHANTILLON
):
    resultats = []
    for k in range(k_min, k_max + 1):
        modele = lancer_kmeans(X_app, k, graine=graine, n_init=n_init)
        score = score_silhouette(X_app, modele.labels_, taille=taille, graine=graine)
        resultats.append({"k": k, "silhouette": round(score, 4)})
        print(f"k = {k:>2} | silhouette = {score:.4f}")
    return pd.DataFrame(resultats).set_index("k")


def tracer_silhouettes(df, fichier_sortie=None, afficher=True):
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(df.index, df["silhouette"], marker="o", linewidth=2, color="#2a9d8f")
    meilleur = df["silhouette"].idxmax()
    ax.scatter([meilleur], [df.loc[meilleur, "silhouette"]], s=120, color="#e76f51", zorder=3)
    ax.set_title("Score de silhouette selon k")
    ax.set_xlabel("Nombre de groupes (k)")
    ax.set_ylabel("Silhouette moyenne")
    ax.set_xticks(df.index)
    ax.grid(True, linestyle="--", alpha=0.5)
    plt.tight_layout()

    if fichier_sortie is not None:
        fichier_sortie.parent.mkdir(exist_ok=True)
        plt.savefig(fichier_sortie, dpi=150)
        print(f"\nGraphique sauvegardé dans : {fichier_sortie}")

    if afficher:
        plt.show()
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description="WP5-05 : score de silhouette")
    parser.add_argument("--k-min", type=int, default=K_MIN, help="valeur minimale de k")
    parser.add_argument("--k-max", type=int, default=K_MAX, help="valeur maximale de k")
    parser.add_argument("--n-init", type=int, default=N_INIT, help="nombre d'initialisations")
    parser.add_argument(
        "--taille", type=int, default=TAILLE_ECHANTILLON, help="taille de l'échantillon"
    )
    parser.add_argument("--sauver", action="store_true", help="sauvegarder CSV et PNG dans cache/")
    args = parser.parse_args()

    print("Chargement de la table d'analyse...")
    ta = table_analyse()
    print(
        f"Silhouette pour k = {args.k_min} à {args.k_max} ({args.n_init} init, graine {GRAINE}, "
        f"échantillon de {args.taille})...\n"
    )

    df = calculer_silhouettes(
        ta.X_app, k_min=args.k_min, k_max=args.k_max, n_init=args.n_init, taille=args.taille
    )
    print("\nRésumé :")
    print(df.to_string())
    print(f"\nMeilleure silhouette : k = {df['silhouette'].idxmax()}")

    fichier_png = None
    if args.sauver:
        CACHE.mkdir(exist_ok=True)
        fichier_csv = CACHE / f"wp5_silhouette_k{args.k_min}_{args.k_max}.csv"
        df.to_csv(fichier_csv)
        print(f"\nTableau écrit dans : {fichier_csv}")
        fichier_png = CACHE / f"wp5_silhouette_k{args.k_min}_{args.k_max}.png"

    tracer_silhouettes(df, fichier_sortie=fichier_png, afficher=not args.sauver)


if __name__ == "__main__":
    main()
