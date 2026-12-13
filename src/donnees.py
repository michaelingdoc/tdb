# ============================================================
# TDB - Chargement des données
# Une fonction par source. Chaque fonction lit le CSV, renomme
# les colonnes et prépare les types (dates, nombres).
# ============================================================

import pandas as pd
import streamlit as st


@st.cache_data
def charger_entrees(chemin="data/entrees.csv"):
    """Entrées mensuelles par bibliothèque (saisie Excel)."""
    df = pd.read_csv(chemin, sep=";", encoding="utf-8-sig")
    df = df.rename(columns={
        "BIB": "Bibliothèque",
        "NB": "Entrées",
        "MOIS": "Mois",
        "AN": "Année",
        "ANNEE_UNIV": "Année universitaire",
        "MOIS_SEUL": "Nom du mois",
        "TYPE": "Type",
        "DEPARTEMENT": "Discipline",
        "SOUS-PÔLE": "Regroupement",
        "VIVANTES_2026": "Vivante",
    })
    df["Mois"] = pd.to_datetime(df["Mois"], format="%Y-%m")
    df["Numéro du mois"] = df["Mois"].dt.month     # 1 à 12, utile pour N / N-1
    return df


# Libellés lisibles pour les mesures du fichier des visites virtuelles
MESURES_VIRTUELLES = {
    "SESSIONS": "Sessions",
    "PAGES_VUES": "Pages vues",
    "VISITEURS": "Visiteurs",
    "RECHERCHES": "Recherches",
    "TEXTE_INTEGRAL": "Texte intégral",
}


@st.cache_data
def charger_virtuelles(chemin="data/virtuelles.csv"):
    """Visites virtuelles annuelles par site Web ou ressource (saisie Excel)."""
    df = pd.read_csv(chemin, sep=";", encoding="utf-8-sig", dtype={"VALEUR": str})
    df = df.rename(columns={
        "SITE": "Site",
        "TYPE": "Type",
        "SOURCE": "Source",
        "HEBERGEMENT": "Hébergement",
        "TYPOLOGIE": "Typologie",
        "Nb_MOIS": "Mois couverts",
        "ANNEE": "Année",
        "ITEM": "Mesure",
        "VALEUR": "Valeur",
    })
    # Les nombres ont été saisis avec des espaces (« 1 096 676 ») :
    # on retire tous les types d'espaces avant de les convertir en nombres.
    df["Valeur"] = pd.to_numeric(
        df["Valeur"].str.replace(r"[\s  ]", "", regex=True)
    )
    df["Mesure"] = df["Mesure"].map(MESURES_VIRTUELLES)
    # Colonnes « X » ou vide  ->  Vrai / Faux
    df["Compté en visites virtuelles"] = df["VISITES_VIRTUELLES"].eq("X")
    # RA = indicateur repris dans le rapport d'activité (conservé, non affiché)
    df["RA"] = df["RA"].eq("X")
    return df.drop(columns=["VISITES_VIRTUELLES"])
