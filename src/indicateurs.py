# ============================================================
# TDB - Module des indicateurs
# Ici, uniquement des CALCULS : pas d'affichage Streamlit.
# Les pages importent ces fonctions et se chargent de les afficher.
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
def comparaison_n_moins_1(df, annee, cles, valeur):
    """Compare l'année `annee` (N) avec l'année précédente (N-1),
    À PÉRIMÈTRE CONSTANT : on ne garde que les lignes dont les `cles`
    existent LES DEUX années, avec une valeur renseignée.

    Exemples d'utilisation :
      Entrées  : cles = ["Bibliothèque", "Numéro du mois"], valeur = "Entrées"
                 -> même bibliothèque, même mois (période comparable)
      Virtuel  : cles = ["Site", "Mesure"], valeur = "Valeur"
                 -> même site, même mesure

    Renvoie un dictionnaire, ou None s'il n'y a rien à comparer."""
    donnees = df.dropna(subset=[valeur])
    annee_n = donnees[donnees["Année"] == annee]
    annee_n1 = donnees[donnees["Année"] == annee - 1]

    # merge = « RECHERCHEV » de pandas : on aligne N et N-1 sur les mêmes clés
    communs = annee_n[cles + [valeur]].merge(
        annee_n1[cles + [valeur]], on=cles, suffixes=(" N", " N-1")
    )
    if communs.empty:
        return None

    total_n = communs[f"{valeur} N"].sum()
    total_n1 = communs[f"{valeur} N-1"].sum()
    resultat = {
        "annee": annee,
        "total_n": total_n,
        "total_n1": total_n1,
        "ecart": total_n - total_n1,
        "evolution": (total_n - total_n1) / total_n1 if total_n1 else None,
        "nb_elements": communs[cles[0]].nunique(),   # bibliothèques ou sites
        "periode": "année complète",
    }
    if "Numéro du mois" in cles:
        resultat["periode"] = periode_fr(communs["Numéro du mois"].unique())
    return resultat


# --- Indicateur 2 : évolution année par année --------------------
def evolution_annuelle(df, cles, valeur):
    """Applique comparaison_n_moins_1 à chaque année disponible."""
    lignes = []
    for annee in sorted(df["Année"].unique()):
        resultat = comparaison_n_moins_1(df, annee, cles, valeur)
        if resultat is not None:
            lignes.append(resultat)
    return pd.DataFrame(lignes)


# --- Indicateur 3 : classement et parts ---------------------------
def classement(df, colonne, valeur):
    """Total de `valeur` par `colonne`, du plus grand au plus petit,
    avec le rang et la part de chacun dans le total."""
    tableau = df.groupby(colonne, as_index=False)[valeur].sum()
    tableau = tableau[tableau[valeur] > 0]                    # rien à classer si 0
    tableau = tableau.sort_values(valeur, ascending=False)
    tableau["Rang"] = range(1, len(tableau) + 1)
    tableau["Part"] = tableau[valeur] / tableau[valeur].sum()
    return tableau.reset_index(drop=True)


# --- Indicateur 4 : changements de périmètre et ruptures de série ---
def changements_de_perimetre(df, element, colonnes_suivies):
    """Repère, année après année, ce qui rend deux années difficiles à comparer :
      - un `element` (ex. un site) qui entre dans le périmètre ou en sort ;
      - une `colonne_suivie` qui change de valeur (ex. la mesure ou l'outil).
    Renvoie un tableau : Année, élément, Changement (texte lisible)."""
    annees = sorted(df["Année"].unique())
    lignes = []
    for annee_avant, annee in zip(annees, annees[1:]):     # couples d'années consécutives
        avant = df[df["Année"] == annee_avant]
        apres = df[df["Année"] == annee]
        elements_avant = set(avant[element])
        elements_apres = set(apres[element])

        for nom in sorted(elements_apres - elements_avant):
            lignes.append({"Année": annee, element: nom, "Changement": "entre dans le périmètre"})
        for nom in sorted(elements_avant - elements_apres):
            lignes.append({"Année": annee, element: nom, "Changement": "sort du périmètre"})
        for nom in sorted(elements_avant & elements_apres):
            for colonne in colonnes_suivies:
                valeur_avant = ", ".join(sorted(avant.loc[avant[element] == nom, colonne].astype(str).unique()))
                valeur_apres = ", ".join(sorted(apres.loc[apres[element] == nom, colonne].astype(str).unique()))
                if valeur_avant != valeur_apres:
                    lignes.append({"Année": annee, element: nom,
                                   "Changement": f"{colonne} : {valeur_avant} → {valeur_apres}"})
    return pd.DataFrame(lignes, columns=["Année", element, "Changement"])
