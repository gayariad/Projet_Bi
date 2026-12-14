"""WP5-05 / WP5-09 : visualisation 2D des clusters K-means via ACP (PCA).

Usage :
    python -m wp5_analyses.visualiser_clusters --k 6
    python -m wp5_analyses.visualiser_clusters --k 6 --sauver
"""

import argparse

import matplotlib.pyplot as plt
import numpy as np
from sklearn.decomposition import PCA

from wp5_analyses.kmeans import CACHE, K_PROVISOIRE, kmeans_sur_table
from wp5_analyses.preparation import GRAINE, table_analyse

TAILLE_ECHANTILLON = 15_000
# Couleur fixe par rang de gravité (rouge = groupe le plus grave), quel que soit k.
COULEURS = ["#c0392b", "#e67e22", "#f1c40f", "#27ae60", "#2e86c1", "#8e44ad", "#7f8c8d"]


def tracer_clusters_pca(
    ta, res, taille_echantillon=TAILLE_ECHANTILLON, fichier_sortie=None, afficher=True
):
    """Projette X_app et les barycentres en 2D via ACP et trace le nuage de points."""
    k = res.modele.n_clusters

    # 1. Réduction de 131 dimensions à 2 dimensions (ACP)
    pca = PCA(n_components=2, random_state=GRAINE)
    coords_app = pca.fit_transform(ta.X_app)
    coords_centres = pca.transform(res.centres)
    var_pc1, var_pc2 = pca.explained_variance_ratio_ * 100

    # 2. Échantillonnage pour garder un graphique lisible
    rng = np.random.default_rng(GRAINE)
    n = min(taille_echantillon, len(ta.X_app))
    idx_ech = rng.choice(len(ta.X_app), size=n, replace=False)

    x_ech = coords_app[idx_ech, 0]
    y_ech = coords_app[idx_ech, 1]
    groupes_ech = res.groupes_app.iloc[idx_ech].to_numpy()

    # 3. Tracé
    fig, ax = plt.subplots(figsize=(10, 7))
    rang = res.resume["part_grave"].rank(ascending=False, method="first").astype(int) - 1

    for g in res.resume.sort_values("part_grave", ascending=False).index:
        masque = groupes_ech == g
        part = res.resume.loc[g, "part"] * 100
        grav = res.resume.loc[g, "part_grave"] * 100
        label = f"Groupe {g} ({part:.1f} % | graves : {grav:.1f} %)"

        ax.scatter(
            x_ech[masque],
            y_ech[masque],
            s=8,
            alpha=0.35,
            color=COULEURS[rang[g] % len(COULEURS)],
            label=label,
        )

    # Barycentres projetés
    ax.scatter(
        coords_centres[:, 0],
        coords_centres[:, 1],
        s=180,
        c="black",
        marker="X",
        edgecolors="white",
        linewidths=1.5,
        zorder=5,
        label="Barycentres",
    )

    ax.set_title(f"Les {k} groupes du K-means, projetés sur les deux premiers axes de l'ACP")
    ax.set_xlabel(f"Axe principal 1 ({var_pc1:.1f} % de variance)")
    ax.set_ylabel(f"Axe principal 2 ({var_pc2:.1f} % de variance)")
    legende = ax.legend(loc="best", fontsize=9, frameon=True)
    for symbole in legende.legend_handles:
        symbole.set_sizes([40])
    echantillon = f"{n:,}".replace(",", " ")
    fig.text(
        0.01,
        0.01,
        f"{echantillon} accidents d'apprentissage tirés au hasard (graine {GRAINE}). "
        f"Les deux axes résument {var_pc1 + var_pc2:.1f} % de la variance :\n"
        "des groupes qui se chevauchent ici peuvent être bien séparés dans les 131 dimensions.",
        fontsize=8,
        color="#555555",
    )
    ax.grid(True, linestyle="--", alpha=0.4)
    plt.tight_layout(rect=(0, 0.06, 1, 1))

    if fichier_sortie is not None:
        fichier_sortie.parent.mkdir(exist_ok=True)
        plt.savefig(fichier_sortie, dpi=150)
        print(f"Graphique sauvegardé dans : {fichier_sortie}")

    if afficher:
        plt.show()
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description="Visualisation 2D des clusters K-means (ACP)")
    parser.add_argument("--k", type=int, default=K_PROVISOIRE, help="nombre de groupes")
    parser.add_argument("--sauver", action="store_true", help="sauvegarder le PNG dans cache/")
    args = parser.parse_args()

    print("Chargement de la table d'analyse et lancement du K-means...")
    ta = table_analyse()
    res = kmeans_sur_table(k=args.k, ta=ta)

    fichier_png = CACHE / f"wp5_clusters_pca_k{args.k}.png" if args.sauver else None
    tracer_clusters_pca(ta, res, fichier_sortie=fichier_png, afficher=not args.sauver)


if __name__ == "__main__":
    main()
