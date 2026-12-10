"""WP7 - Tâche A : analyse des liens entre variables (et avec la gravité).

Objectif : repérer les variables redondantes entre elles et celles qui sont liées
à la gravité, pour aider à choisir les variables du K-NN (tâche D).

Données : la table d'analyse commune WP5/WP6/WP7 (wp5_analyses/preparation.py),
une ligne par accident, avec le découpage commun apprentissage/test.
L'analyse porte uniquement sur les accidents d'APPRENTISSAGE, pour ne pas choisir
les variables en regardant les données de test.

Variables analysées : celles du protocole commun, importées de preparation.py
(CATEGORIELLES, NUMERIQUES, INDICATEURS) et la cible `grave` (0/1).

Une mesure adaptée à chaque type de paire, toutes comprises entre 0 et 1 :
    numérique  - numérique      : |Spearman|            (relation monotone, robuste aux valeurs extrêmes)
    catégorielle - catégorielle : V de Cramér corrigé  (khi-deux, correction de Bergsma 2013)
    numérique  - catégorielle   : rapport de corrélation η (part de variance expliquée par la catégorie)
Attention : ces trois mesures vont toutes de 0 à 1 mais ne sont pas strictement
comparables entre elles. On doit le préciser dans le rapport.

Comme dans le préparateur commun, une valeur catégorielle vide devient la catégorie
"non_renseigne" (protocole : « non renseigné » est une catégorie). Les indicateurs
0/1 sont traités comme des catégorielles. Les numériques vides (nbv, vma) sont
ignorés paire par paire.

Lancement depuis la racine du repo :
    python -m wp7_analyses.analyse_liens
    python -m wp7_analyses.analyse_liens --echantillon 200000   (plus rapide)
    python -m wp7_analyses.analyse_liens --verifier             (contrôle du découpage dans la base)

Sorties (dossier wp7_analyses/sorties/, jamais envoyé sur GitHub) :
    matrice_liens.csv, heatmap_liens.png, liens_avec_gravite.csv,
    paires_redondantes.csv, resume.md
"""

import argparse
import itertools
import time
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import chi2_contingency, spearmanr

from wp5_analyses.preparation import (
    CATEGORIELLES,
    CIBLE,
    GRAINE,
    INDICATEURS,
    NON_RENSEIGNE,
    NUMERIQUES,
    table_analyse,
)

SORTIES = Path(__file__).resolve().parent / "sorties"
SEUIL_REDONDANCE = 0.5

# Variables traitées comme catégorielles : codes BAAC + indicateurs 0/1
VARIABLES_CAT = CATEGORIELLES + INDICATEURS


# --------------------------------------------------------------------------- données
def table_apprentissage(ta):
    """Accidents d'apprentissage communs, depuis la table lisible (avant encodage)."""
    t = ta.table.loc[ta.y_app.index].copy()
    t[VARIABLES_CAT] = t[VARIABLES_CAT].astype("string").fillna(NON_RENSEIGNE)
    t[NUMERIQUES] = t[NUMERIQUES].astype("float64")
    t[CIBLE] = t[CIBLE].astype(int)
    return t[NUMERIQUES + VARIABLES_CAT + [CIBLE]]


# --------------------------------------------------------------------------- mesures
def v_cramer(x, y):
    """V de Cramér avec correction de biais (Bergsma, 2013)."""
    m = pd.crosstab(x, y)
    if m.shape[0] < 2 or m.shape[1] < 2:
        return np.nan
    chi2 = chi2_contingency(m, correction=False)[0]
    n = m.to_numpy().sum()
    r, k = m.shape
    phi2 = chi2 / n
    phi2c = max(0.0, phi2 - (k - 1) * (r - 1) / (n - 1))
    rc = r - (r - 1) ** 2 / (n - 1)
    kc = k - (k - 1) ** 2 / (n - 1)
    denom = min(kc - 1, rc - 1)
    return float(np.sqrt(phi2c / denom)) if denom > 0 else np.nan


def rapport_correlation(categories, valeurs):
    """η : racine de la part de variance de `valeurs` expliquée par `categories`."""
    d = pd.DataFrame({"c": categories, "v": valeurs}).dropna()
    if d["c"].nunique() < 2:
        return np.nan
    moy = d["v"].mean()
    ss_tot = ((d["v"] - moy) ** 2).sum()
    if ss_tot == 0:
        return np.nan
    g = d.groupby("c")["v"].agg(["mean", "size"])
    ss_inter = (g["size"] * (g["mean"] - moy) ** 2).sum()
    return float(np.sqrt(ss_inter / ss_tot))


def spearman_abs(x, y):
    d = pd.DataFrame({"x": x, "y": y}).dropna()
    if len(d) < 3:
        return np.nan
    return float(abs(spearmanr(d["x"], d["y"]).statistic))


def lien(df, a, b):
    """Choisit la mesure selon le type des deux variables."""
    num_a, num_b = a in NUMERIQUES, b in NUMERIQUES
    if num_a and num_b:
        return spearman_abs(df[a], df[b]), "Spearman"
    if num_a != num_b:
        cat, num = (b, a) if num_a else (a, b)
        return rapport_correlation(df[cat], df[num]), "eta"
    d = df[[a, b]].dropna()
    return v_cramer(d[a], d[b]), "Cramer"


def matrice_liens(df, variables):
    m = pd.DataFrame(np.eye(len(variables)), index=variables, columns=variables)
    mesures = {}
    for a, b in itertools.combinations(variables, 2):
        valeur, mesure = lien(df, a, b)
        m.loc[a, b] = m.loc[b, a] = valeur
        mesures[(a, b)] = mesure
    return m, mesures


def part_manquante(serie):
    """Part de valeurs vides (numériques) ou "non_renseigne" (catégorielles)."""
    if serie.name in NUMERIQUES:
        return serie.isna().mean()
    return serie.eq(NON_RENSEIGNE).mean()


# --------------------------------------------------------------------------- sorties
def heatmap(m, fichier):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import seaborn as sns

    masque = np.triu(np.ones_like(m, dtype=bool), k=1)
    fig, ax = plt.subplots(figsize=(14, 12))
    sns.heatmap(
        m.astype(float),
        mask=masque,
        cmap="Blues",
        vmin=0,
        vmax=1,
        square=True,
        annot=True,
        fmt=".2f",
        annot_kws={"size": 7},
        linewidths=0.3,
        cbar_kws={"label": "force du lien (0 = aucun, 1 = parfait)", "shrink": 0.6},
        ax=ax,
    )
    ax.set_title(
        "Liens entre variables (|Spearman|, V de Cramér, η) - accidents d'apprentissage",
        fontsize=13,
    )
    fig.tight_layout()
    fig.savefig(fichier, dpi=150)
    plt.close(fig)


def analyser(train, sorties=SORTIES):
    sorties.mkdir(exist_ok=True)
    variables = NUMERIQUES + VARIABLES_CAT + [CIBLE]
    print(f"Calcul des liens entre {len(variables)} variables...")
    m, mesures = matrice_liens(train, variables)
    m.round(4).to_csv(sorties / "matrice_liens.csv", sep=";", decimal=",")
    heatmap(m, sorties / "heatmap_liens.png")

    # Lien de chaque variable avec la gravité
    cible = m[CIBLE].drop(CIBLE).rename("lien_avec_gravite").sort_values(ascending=False).to_frame()
    cible["mesure"] = [mesures.get((v, CIBLE), mesures.get((CIBLE, v))) for v in cible.index]
    cible["part_non_renseignee"] = [part_manquante(train[v]) for v in cible.index]
    cible.round(4).to_csv(sorties / "liens_avec_gravite.csv", sep=";", decimal=",")

    # Paires redondantes (hors cible)
    paires = [
        (a, b, m.loc[a, b], mesures[(a, b)])
        for (a, b) in mesures
        if CIBLE not in (a, b) and m.loc[a, b] >= SEUIL_REDONDANCE
    ]
    redond = pd.DataFrame(paires, columns=["variable_1", "variable_2", "lien", "mesure"])
    redond = redond.sort_values("lien", ascending=False)
    redond.round(4).to_csv(sorties / "paires_redondantes.csv", sep=";", decimal=",", index=False)

    # Résumé lisible
    part_grave = train[CIBLE].mean()
    lignes = [
        "# Analyse des liens entre variables (WP7, tâche A)",
        "",
        f"- Accidents utilisés (apprentissage commun) : {len(train)}",
        f"- Part d'accidents graves : {part_grave:.1%}",
        f"- Seuil de redondance : {SEUIL_REDONDANCE}",
        "- Mesures : |Spearman|, V de Cramér corrigé, η (de 0 à 1, pas strictement comparables)",
        "",
        "## Variables les plus liées à la gravité",
        "",
        "| Variable | Lien | Mesure | Non renseigné |",
        "|---|---|---|---|",
    ]
    for v, r in cible.iterrows():
        lignes.append(
            f"| {v} | {r['lien_avec_gravite']:.3f} | {r['mesure']} | {r['part_non_renseignee']:.1%} |"
        )
    lignes += ["", f"## Paires redondantes (lien >= {SEUIL_REDONDANCE})", ""]
    if redond.empty:
        lignes.append("Aucune.")
    else:
        lignes += ["| Variable 1 | Variable 2 | Lien | Mesure |", "|---|---|---|---|"]
        lignes += [
            f"| {r.variable_1} | {r.variable_2} | {r.lien:.3f} | {r.mesure} |"
            for r in redond.itertuples()
        ]
    (sorties / "resume.md").write_text("\n".join(lignes), encoding="utf-8")

    print("\nTop 10 des variables liées à la gravité :")
    print(cible.head(10).round(3).to_string())
    print(f"\n{len(redond)} paire(s) redondante(s) (lien >= {SEUIL_REDONDANCE})")
    if not redond.empty:
        print(redond.head(15).round(3).to_string(index=False))
    return m, cible, redond


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--echantillon",
        type=int,
        default=0,
        help="nombre d'accidents tirés au hasard (0 = tout l'apprentissage)",
    )
    parser.add_argument(
        "--verifier",
        action="store_true",
        help="vérifie que le découpage est celui enregistré dans la base (protocole.decoupage)",
    )
    args = parser.parse_args()
    debut = time.time()

    print("Chargement de la table d'analyse commune...")
    ta = table_analyse()
    if args.verifier:
        from wp5_analyses.protocole import verifier_table_analyse

        verifier_table_analyse(ta)
        print("  découpage identique à protocole.decoupage : OK")

    train = table_apprentissage(ta)
    if args.echantillon and args.echantillon < len(train):
        train = train.sample(args.echantillon, random_state=GRAINE)
    print(f"  {len(ta.table)} accidents, {len(train)} utilisés (apprentissage)")
    print(f"  part d'accidents graves : {train[CIBLE].mean():.1%}")

    analyser(train)
    print(f"\nRésultats dans {SORTIES}  ({time.time() - debut:.0f} s)")


if __name__ == "__main__":
    main()
