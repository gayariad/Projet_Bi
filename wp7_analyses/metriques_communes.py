from wp5_analyses.preparation import table_analyse
from sklearn.metrics import recall_score, accuracy_score, f1_score, confusion_matrix
import pandas as pd
import sys


# Préparer les données de référence
ta = table_analyse()

table_verification = ta.y_test.to_frame(
    name="gravite_reelle"
).reset_index()

table_verification["num_acc"] = pd.to_numeric(
    table_verification["num_acc"], errors="raise"
)


# Récupérer le fichier CSV fourni dans le CMD
if len(sys.argv) != 2:
    raise ValueError(
        "Utilisation : python metriques_communes.py <fichier.csv>"
    )

chemin_csv = sys.argv[1]

try:
    predictions = pd.read_csv(chemin_csv)
except pd.errors.EmptyDataError:
    raise ValueError("Le fichier CSV est vide.")


# Vérifier le format du CSV
colonnes_attendues = ["num_acc", "prediction"]

if list(predictions.columns) != colonnes_attendues:
    raise ValueError(
        "Format CSV invalide : les colonnes attendues sont "
        "'num_acc' et 'prediction'."
    )

if predictions.empty:
    raise ValueError("Le fichier CSV ne contient aucune prédiction.")


# Convertir les identifiants en nombres
predictions["num_acc"] = pd.to_numeric(
    predictions["num_acc"], errors="raise"
)


# Vérifier les valeurs des prédictions
if not predictions["prediction"].isin([0, 1]).all():
    raise ValueError(
        "Valeurs invalides dans la colonne 'prediction' : "
        "seules les valeurs 0 et 1 sont autorisées."
    )


# Vérifier les identifiants manquants
if predictions["num_acc"].isna().any():
    raise ValueError(
        "Identifiants manquants dans la colonne 'num_acc'."
    )


# Vérifier les identifiants en double
if predictions["num_acc"].duplicated().any():
    raise ValueError(
        "Identifiants en double dans la colonne 'num_acc'."
    )


# Fusionner les vraies gravités et les prédictions
resultats = table_verification.merge(
    predictions,
    on="num_acc",
    how="inner"
)

if resultats.empty:
    raise ValueError(
        "Aucun identifiant du CSV ne correspond aux accidents du jeu de test."
    )


# Calculer les métriques
rappel_grave = recall_score(
    resultats["gravite_reelle"],
    resultats["prediction"],
    pos_label=1
)

rappel_non_grave = recall_score(
    resultats["gravite_reelle"],
    resultats["prediction"],
    pos_label=0
)

accuracy = accuracy_score(
    resultats["gravite_reelle"],
    resultats["prediction"]
)

f1_grave = f1_score(
    resultats["gravite_reelle"],
    resultats["prediction"],
    pos_label=1
)

f1_non_grave = f1_score(
    resultats["gravite_reelle"],
    resultats["prediction"],
    pos_label=0
)

f1_global = f1_score(
    resultats["gravite_reelle"],
    resultats["prediction"],
    average="macro"
)


# Calculer la matrice de confusion
matrice = confusion_matrix(
    resultats["gravite_reelle"],
    resultats["prediction"],
    labels=[0, 1]
)


# Afficher les résultats
print("\n=== RÉSULTATS DE L'ÉVALUATION ===")
print("Nombre d'accidents évalués :", len(resultats))

print("\n=== MÉTRIQUES ===")
print("Rappel des accidents graves :", rappel_grave)
print("Rappel des accidents non graves :", rappel_non_grave)
print("Accuracy :", accuracy)
print("F1-score des accidents graves :", f1_grave)
print("F1-score des accidents non graves :", f1_non_grave)
print("F1-score global (Macro) :", f1_global)

print("\n=== MATRICE DE CONFUSION ===")
print("                    Prédit non grave   Prédit grave")
print("Réel non grave          ", matrice[0][0], "              ", matrice[0][1])
print("Réel grave              ", matrice[1][0], "              ", matrice[1][1])

print("\nVrais négatifs (VN) :", matrice[0][0])
print("Faux positifs (FP)  :", matrice[0][1])
print("Faux négatifs (FN)  :", matrice[1][0])
print("Vrais positifs (VP) :", matrice[1][1])