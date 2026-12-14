"""WP5-05 : méthode du coude pour le choix de k.

Usage :
    python -m wp5_analyses.coude
    python -m wp5_analyses.coude --k-min 2 --k-max 12 --sauver
"""

import argparse

import matplotlib.pyplot as plt
import pandas as pd

from wp5_analyses.kmeans import CACHE, N_INIT, lancer_kmeans
from wp5_analyses.preparation import GRAINE, table_analyse

K_MIN = 2
K_MAX = 12


def calculer_coude(X_app, k_min=K_MIN, k_max=K_MAX, graine=GRAINE, n_init=N_INIT):
    resultats = []
    for k in range(k_min, k_max + 1):
        modele = lancer_kmeans(X_app, k, graine=graine, n_init=n_init)
        resultats.append(
            {
                "k": k,
                "inertie": modele.inertia_,
                "iterations": modele.n_iter_,
            }
        )
        inertie = f"{modele.inertia_:>12,.0f}".replace(",", " ")
        print(f"k = {k:>2} | inertie = {inertie} | itérations = {modele.n_iter_:>3}")

    df = pd.DataFrame(resultats).set_index("k")
    # Gain relatif d'inertie par rapport à k-1
    df["baisse_pct"] = (-df["inertie"].pct_change() * 100).round(2)
    return df


def tracer_coude(df, fichier_sortie=None, afficher=True):
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(df.index, df["inertie"], marker="o", linewidth=2, color="#1f77b4")
    ax.set_title("Méthode du coude — Inertie intra-classe selon k")
    ax.set_xlabel("Nombre de groupes (k)")
    ax.set_ylabel("Inertie")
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
    parser = argparse.ArgumentParser(description="WP5-05 : méthode du coude")
    parser.add_argument("--k-min", type=int, default=K_MIN, help="valeur minimale de k")
    parser.add_argument("--k-max", type=int, default=K_MAX, help="valeur maximale de k")
    parser.add_argument("--sauver", action="store_true", help="sauvegarder CSV et PNG dans cache/")
    args = parser.parse_args()

    print("Chargement de la table d'analyse...")
    ta = table_analyse()
    print(f"Coude pour k = {args.k_min} à {args.k_max} ({N_INIT} init, graine {GRAINE})...\n")

    df = calculer_coude(ta.X_app, k_min=args.k_min, k_max=args.k_max)
    print("\nRésumé :")
    print(df.to_string())

    fichier_png = None
    if args.sauver:
        CACHE.mkdir(exist_ok=True)
        fichier_csv = CACHE / f"wp5_coude_k{args.k_min}_{args.k_max}.csv"
        df.to_csv(fichier_csv)
        print(f"\nTableau écrit dans : {fichier_csv}")
        fichier_png = CACHE / f"wp5_coude_k{args.k_min}_{args.k_max}.png"

    tracer_coude(df, fichier_sortie=fichier_png, afficher=not args.sauver)


if __name__ == "__main__":
    main()
