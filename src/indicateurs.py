# ============================================================
# TDB - Module des indicateurs
# Ici, uniquement des CALCULS : pas d'affichage Streamlit.
# app.py importe ces fonctions et se charge de les afficher.
# ============================================================

import pandas as pd

NOMS_MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet",
             "août", "septembre", "octobre", "novembre", "décembre"]


# --- Mise en forme des nombres « à la française » ---------------
def nombre_fr(n):
    """1234567 -> '1 234 567'"""
    return f"{n:,.0f}".replace(",", " ")


def pourcentage_fr(x):
    """0.0523 -> '+5,2 %'   et   -0.031 -> '-3,1 %'"""
    if x is None or pd.isna(x):
        return "-"
    return f"{x * 100:+.1f} %".replace(".", ",")


def part_fr(x):
    """0.453 -> '45,3 %'   (une part, donc sans signe + ou -)"""
    if x is None or pd.isna(x):
        return "-"
    return f"{x * 100:.1f} %".replace(".", ",")


def periode_fr(numeros_mois):
    """[1, 2, ..., 10] -> 'de janvier à octobre' ; [1, ..., 12] -> 'année complète'"""
    numeros_mois = sorted(numeros_mois)
    if numeros_mois == list(range(1, 13)):
        return "année complète"
    if numeros_mois == list(range(numeros_mois[0], numeros_mois[-1] + 1)):
        return f"de {NOMS_MOIS[numeros_mois[0] - 1]} à {NOMS_MOIS[numeros_mois[-1] - 1]}"
    return f"{len(numeros_mois)} mois"


# --- Indicateur 1 : comparaison d'une année avec la précédente ---
def comparaison_n_moins_1(df, annee):
    """Compare l'année `annee` (N) avec l'année précédente (N-1),
    À PÉRIODE COMPARABLE ET À PÉRIMÈTRE CONSTANT :
    on ne garde que les couples (bibliothèque, mois) renseignés LES DEUX années.

    Exemples : si 2026 s'arrête en octobre, on compare janvier-octobre 2026
    à janvier-octobre 2025 ; une bibliothèque fermée en cours de route
    ou un mois non saisi est retiré des deux côtés.

    Renvoie un dictionnaire, ou None s'il n'y a rien à comparer."""
    donnees = df.dropna(subset=["Entrées"]).copy()
    donnees["Numéro du mois"] = donnees["Mois"].dt.month

    annee_n = donnees[donnees["Année"] == annee]
    annee_n1 = donnees[donnees["Année"] == annee - 1]

    # merge = « RECHERCHEV » de pandas : on aligne N et N-1
    # sur la même bibliothèque et le même mois
    communs = annee_n.merge(
        annee_n1,
        on=["Bibliothèque", "Numéro du mois"],
        suffixes=(" N", " N-1"),
    )
    if communs.empty:
        return None

    total_n = communs["Entrées N"].sum()
    total_n1 = communs["Entrées N-1"].sum()

    return {
        "annee": annee,
        "total_n": total_n,
        "total_n1": total_n1,
        "ecart": total_n - total_n1,
        "evolution": (total_n - total_n1) / total_n1 if total_n1 else None,
        "periode": periode_fr(communs["Numéro du mois"].unique()),
        "nb_bibliotheques": communs["Bibliothèque"].nunique(),
    }


# --- Indicateur 2 : évolution année par année --------------------
def evolution_annuelle(df):
    """Applique comparaison_n_moins_1 à chaque année disponible
    et rassemble les résultats dans un tableau."""
    lignes = []
    for annee in sorted(df["Année"].unique()):
        resultat = comparaison_n_moins_1(df, annee)
        if resultat is not None:
            lignes.append(resultat)
    return pd.DataFrame(lignes)


# --- Indicateur 3 : classement et parts ---------------------------
def classement(df, colonne):
    """Total des entrées par valeur de `colonne`, du plus grand au plus petit,
    avec le rang et la part de chacun dans le total.

    La même fonction sert deux fois :
      classement(df, "Bibliothèque")  -> classement des bibliothèques
      classement(df, "Regroupement")  -> part de chaque regroupement"""
    tableau = df.groupby(colonne, as_index=False)["Entrées"].sum()
    tableau = tableau[tableau["Entrées"] > 0]                 # rien à classer si 0
    tableau = tableau.sort_values("Entrées", ascending=False)
    tableau["Rang"] = range(1, len(tableau) + 1)
    tableau["Part"] = tableau["Entrées"] / tableau["Entrées"].sum()
    return tableau.reset_index(drop=True)
