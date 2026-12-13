# ============================================================
# TDB - Filtres de la barre latérale, communs à toutes les pages
# ============================================================

import streamlit as st


def choisir_filtres(df, colonnes):
    """Affiche une liste de choix par colonne dans la barre latérale.

    colonnes : dictionnaire {colonne du tableau: libellé affiché}
    Renvoie  : dictionnaire {colonne: valeurs cochées} (liste vide = tout)"""
    st.sidebar.header("Filtres")
    st.sidebar.caption("Laisser un filtre vide = tout afficher")
    choix = {}
    for colonne, libelle in colonnes.items():
        options = sorted(df[colonne].dropna().unique())
        choix[colonne] = st.sidebar.multiselect(libelle, options)
    return choix


def appliquer_filtres(df, choix, sauf=()):
    """Garde les lignes qui correspondent aux valeurs cochées.
    Les colonnes listées dans `sauf` sont ignorées (utile pour N / N-1)."""
    for colonne, valeurs in choix.items():
        if valeurs and colonne not in sauf:
            df = df[df[colonne].isin(valeurs)]
    return df


def choisir_annee_comparee(annees_disponibles, choix_annees):
    """Liste « Année comparée à la précédente » dans la barre latérale.
    Par défaut : l'année cochée si une seule l'est, sinon la dernière."""
    annees = sorted(annees_disponibles)[1:]     # la 1re année n'a pas de N-1
    if not annees:
        return None
    if len(choix_annees) == 1 and choix_annees[0] in annees:
        position = annees.index(choix_annees[0])
    else:
        position = len(annees) - 1
    st.sidebar.divider()
    return st.sidebar.selectbox("Année comparée à la précédente", annees, index=position)
