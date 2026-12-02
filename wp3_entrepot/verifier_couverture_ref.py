"""Test de couverture WP3-04 : codes présents dans propre mais absents de ref_modalites.csv.

Pour chaque (famille, variable) de la référence, liste les codes non vides des données
propres (wp2_nettoyage.pipeline.donnees_propres) qui n'existent pas dans la référence.
Comparaison en texte, après strip. Attendu : 0 ligne.

Lancement : python -m wp3_entrepot.verifier_couverture_ref
"""

import csv
import sys
from pathlib import Path

import pandas as pd

from wp2_nettoyage.pipeline import donnees_propres

FICHIER_REF = Path(__file__).resolve().parent / "donnees" / "ref_modalites.csv"


def lire_reference():
    """Renvoie {(famille, variable): set(codes)} depuis ref_modalites.csv."""
    reference = {}
    with open(FICHIER_REF, encoding="utf-8", newline="") as f:
        for ligne in csv.DictReader(f, delimiter=";"):
            cle = (ligne["famille"], ligne["variable"])
            reference.setdefault(cle, set()).add(ligne["code"].strip())
    return reference


def codes_texte(serie):
    """Codes distincts non vides d'une colonne, en texte (1.0 -> 1 pour les entiers)."""
    codes = set()
    for valeur in serie.dropna().unique():
        if isinstance(valeur, float) and valeur.is_integer():
            valeur = int(valeur)
        texte = str(valeur).strip()
        if texte:
            codes.add(texte)
    return codes


def main():
    reference = lire_reference()
    tables = donnees_propres()

    manquants = []
    for (famille, variable), codes_ref in sorted(reference.items()):
        if famille not in tables:
            print(f"ATTENTION : famille {famille} absente de propre")
            continue
        df = tables[famille]
        if variable not in df.columns:
            print(f"ATTENTION : variable {famille}.{variable} absente de propre")
            continue
        effectifs = df[variable].dropna().astype(str).str.strip()
        effectifs = effectifs.str.replace(r"^(-?\d+)\.0$", r"\1", regex=True)
        for code in sorted(codes_texte(df[variable]) - codes_ref):
            manquants.append((famille, variable, code, int((effectifs == code).sum())))

    print(f"Variables de la référence vérifiées : {len(reference)}")
    if manquants:
        print(pd.DataFrame(manquants, columns=["famille", "variable", "code", "nb_lignes"]))
    print(f"Codes présents dans propre mais absents de la référence : {len(manquants)}")
    return 1 if manquants else 0


if __name__ == "__main__":
    sys.exit(main())
