# ============================================================
# TDB - Chargement des données
# Une fonction par source. Chaque fonction lit le CSV, renomme
# les colonnes et prépare les types (dates, nombres).
# ============================================================

from pathlib import Path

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


# --- Personnels ----------------------------------------------------
# Correspondances avec les codes utilisés pour les entrées,
# pour pouvoir réutiliser la même charte de couleurs.
DISCIPLINES_PERSONNELS = {"ST": "SCIENCES"}          # les autres codes sont identiques
REGROUPEMENTS_PERSONNELS = {
    "BSP - ALLSH & Pluri": "ALLSH-PLURI",
    "BSP - DSP & EG": "DSP-EG",
    "BSP - Santé & Sciences": "SANTE-SCIENCES",
}
COLONNES_ETP = ["ETP_GESTION", "ETP", "ETP_TEMPS_ACTIF", "ETP_EFFECTIF"]


@st.cache_data
def charger_personnels(dossier="data"):
    """Version « mise en cache » pour les pages Streamlit."""
    return lire_personnels(dossier)


def lire_personnels(dossier="data"):
    """Effectifs au mois de décembre (fichier(s) DÉTAILLÉ(S), non publiés) :
    data/personnels.csv, data/personnels_2027.csv, ... (tous sont lus et réunis ;
    un même fichier peut contenir plusieurs années, colonne ANNEE).
    Renvoie None si aucun fichier n'est présent (cas du site en ligne).
    Sans cache : utilisable aussi par le script outils/agreger_personnels.py."""
    fichiers = sorted(Path(dossier).glob("personnels*.csv"))
    if not fichiers:
        return None
    df = pd.concat(
        [pd.read_csv(f, sep=";", encoding="utf-8-sig", dtype=str) for f in fichiers],
        ignore_index=True,
    )

    # Nombres saisis avec une virgule décimale (« 0,8 ») -> 0.8
    for colonne in COLONNES_ETP:
        df[colonne] = pd.to_numeric(df[colonne].str.replace(",", "."))
    df["AGE"] = pd.to_numeric(df["AGE"], errors="coerce")   # « ????? » -> vide
    df["ANNEE"] = df["ANNEE"].astype(int)

    df = df.rename(columns={
        "ID_AGENT": "ID agent", "ANNEE": "Année", "BIB": "Bibliothèque",
        "PÔLE": "Pôle", "DEPARTEMENT": "Discipline", "REGROUPEMENT": "Regroupement",
        "CAT": "Catégorie", "CORPS": "Corps", "GRADE": "Grade",
        "TIT-CONT": "Statut", "CDD/CDI": "Contrat", "FILIERE": "Filière",
        "VILLE": "Ville", "CAMPUS": "Campus", "FONCTION": "Fonction",
        "TRANSVERSE": "Transverse", "SEXE": "Sexe", "AGE": "Âge", "BUDGET": "Budget",
        "ETP_TEMPS_ACTIF": "ETP temps actif", "ETP_EFFECTIF": "ETP effectif",
    })
    df["Discipline"] = df["Discipline"].replace(DISCIPLINES_PERSONNELS)
    df["Regroupement"] = df["Regroupement"].map(REGROUPEMENTS_PERSONNELS)
    df["Stagiaire"] = df["STAGIAIRE"].eq("X")
    df["Sexe"] = df["Sexe"].replace({"F": "Femmes", "H": "Hommes"})

    # Ligne principale d'un agent : AGENT_GESTION = 1, ou sa seule ligne de l'année.
    # Elle sert à compter chaque agent UNE seule fois, dans sa structure de rattachement.
    nb_lignes = df.groupby(["Année", "ID agent"])["ID agent"].transform("size")
    df["Ligne principale"] = df["AGENT_GESTION"].eq("1") | (nb_lignes == 1)

    # Tranches d'âge
    df["Tranche d’âge"] = pd.cut(
        df["Âge"], bins=[0, 29, 39, 49, 59, 120],
        labels=["moins de 30 ans", "30-39 ans", "40-49 ans", "50-59 ans", "60 ans et plus"],
    ).cat.add_categories("non renseigné").fillna("non renseigné")
    return df


# --- Fichiers PUBLICS des personnels (agrégés, secret statistique appliqué) ---
FICHIER_STRUCTURES = "data/effectifs_structures.csv"
FICHIER_REPARTITIONS = "data/effectifs_repartitions.csv"


def charger_effectifs_publics(structures=FICHIER_STRUCTURES,
                              repartitions=FICHIER_REPARTITIONS):
    """Lit les deux fichiers produits par outils/agreger_personnels.py.
    Renvoie (structures, repartitions), ou (None, None) s'ils n'existent pas.
    Pas de cache : les fichiers sont petits, et on veut voir tout de suite
    le résultat d'une nouvelle exécution du script."""
    if not (Path(structures).exists() and Path(repartitions).exists()):
        return None, None
    lire = dict(sep=";", encoding="utf-8-sig", decimal=",")
    return pd.read_csv(structures, **lire), pd.read_csv(repartitions, **lire)


# --- ESGBU ---------------------------------------------------------------
@st.cache_data
def charger_esgbu(chemin="data/esgbu.csv"):
    """Indicateurs de l'enquête ESGBU (base publique), un indicateur par ligne
    et une colonne par année (2013, 2014, …). Les colonnes d'années vides
    (années futures) sont ignorées : elles apparaîtront dès qu'elles seront remplies.

    Renvoie un tableau « long » : Catégorie, Indicateur, Code, Année, Valeur."""
    df = pd.read_csv(chemin, sep=";", encoding="utf-8-sig", dtype=str)
    annees = [c for c in df.columns if c.strip().isdigit()]

    # Libellés : espaces ou tabulations parasites retirés ; si deux indicateurs
    # portent le même libellé, on ajoute leur code (ITEMS_2) pour les distinguer.
    df["ITEMS"] = df["ITEMS"].str.strip()
    doublons = df["ITEMS"].duplicated(keep=False)
    df.loc[doublons, "ITEMS"] = df.loc[doublons, "ITEMS"] + " (" + df.loc[doublons, "ITEMS_2"] + ")"

    long = df.melt(id_vars=["ITEMS", "ITEMS_2", "CATEGORIE"], value_vars=annees,
                   var_name="Année", value_name="Valeur")
    long = long.dropna(subset=["Valeur"])
    # Nombres saisis « à la française » : espaces de milliers, virgule décimale
    long["Valeur"] = pd.to_numeric(
        long["Valeur"].str.replace("[\\s\xa0\u202f]", "", regex=True)
                      .str.replace(",", ".", regex=False)
    )
    long["Année"] = long["Année"].astype(int)
    long = long.rename(columns={"ITEMS": "Indicateur", "ITEMS_2": "Code",
                                "CATEGORIE": "Catégorie"})
    # Ordre d'origine des indicateurs dans le fichier (pour les listes)
    ordre = {nom: i for i, nom in enumerate(df["ITEMS"])}
    long["Ordre"] = long["Indicateur"].map(ordre)
    return long.sort_values(["Ordre", "Année"]).reset_index(drop=True)
