# ============================================================
# TDB - Séance 2 : les entrées des bibliothèques (données réelles)
# Lancer avec :  streamlit run app.py
# ============================================================

import altair as alt   # altair : la bibliothèque de graphiques utilisée par Streamlit
import pandas as pd
import streamlit as st

# --- 1. Réglages de la page -------------------------------------
st.set_page_config(page_title="TDB - Entrées", page_icon="🚪", layout="wide")
st.title("🚪 Entrées dans les bibliothèques - version de travail")


# --- 2. Chargement et préparation du CSV ------------------------
@st.cache_data
def charger_entrees(chemin):
    df = pd.read_csv(chemin, sep=";", encoding="utf-8-sig")

    # On donne aux colonnes des noms plus parlants pour l'affichage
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

    # "2012-01" (texte) devient une vraie date : utile pour trier et tracer
    df["Mois"] = pd.to_datetime(df["Mois"], format="%Y-%m")

    # Les cellules vides de « Entrées » (mois non encore saisis) restent vides :
    # pandas les ignore automatiquement dans les sommes et les moyennes.
    return df


df = charger_entrees("data/entrees.csv")


# --- 3. Filtres dans la barre latérale --------------------------
st.sidebar.header("Filtres")
st.sidebar.caption("Laisser un filtre vide = tout afficher")


def filtre(colonne, libelle):
    """Crée une liste de choix à partir des valeurs d'une colonne.
    Renvoie la liste des valeurs cochées (vide si rien n'est coché)."""
    options = sorted(df[colonne].dropna().unique())
    return st.sidebar.multiselect(libelle, options)


# Un dictionnaire : colonne du tableau -> valeurs choisies par l'utilisateur
choix = {
    "Bibliothèque": filtre("Bibliothèque", "Bibliothèques"),
    "Année": filtre("Année", "Années"),
    "Année universitaire": filtre("Année universitaire", "Années universitaires"),
    "Type": filtre("Type", "Types"),
    "Discipline": filtre("Discipline", "Disciplines"),
    "Regroupement": filtre("Regroupement", "Regroupements"),
    "Vivante": filtre("Vivante", "Vivantes (2026)"),
}

# On applique les filtres un par un, uniquement ceux qui ne sont pas vides
df_filtre = df
for colonne, valeurs in choix.items():
    if valeurs:
        df_filtre = df_filtre[df_filtre[colonne].isin(valeurs)]

if df_filtre.empty:
    st.warning("Aucune donnée ne correspond à ces filtres.")
    st.stop()  # on arrête la page ici


# --- 4. Indicateurs chiffrés ------------------------------------
def nombre_fr(n):
    """Affiche 1234567 sous la forme 1 234 567."""
    return f"{n:,.0f}".replace(",", " ")


total = df_filtre["Entrées"].sum()
mois_saisis = df_filtre.dropna(subset=["Entrées"])["Mois"].nunique()

col1, col2, col3 = st.columns(3)
col1.metric("Total des entrées", nombre_fr(total))
col2.metric("Moyenne par mois", nombre_fr(total / mois_saisis) if mois_saisis else "-")
col3.metric("Bibliothèques", df_filtre["Bibliothèque"].nunique())


# --- 5. Graphiques ----------------------------------------------
# Réglages « à la française » pour les graphiques :
# noms des mois et des jours, séparateur de milliers (espace), virgule décimale.
LOCALE_FR = {
    "number": {"decimal": ",", "thousands": "\u00a0", "grouping": [3], "currency": ["", " €"]},
    "time": {
        "dateTime": "%A %e %B %Y à %X", "date": "%d/%m/%Y", "time": "%H:%M:%S",
        "periods": ["AM", "PM"],
        "days": ["dimanche", "lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi"],
        "shortDays": ["dim.", "lun.", "mar.", "mer.", "jeu.", "ven.", "sam."],
        "months": ["janvier", "février", "mars", "avril", "mai", "juin", "juillet",
                   "août", "septembre", "octobre", "novembre", "décembre"],
        "shortMonths": ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.",
                        "août", "sept.", "oct.", "nov.", "déc."],
    },
}

st.subheader("Entrées par année")
par_annee = df_filtre.groupby("Année", as_index=False)["Entrées"].sum()
graphique_annees = alt.Chart(par_annee).mark_bar().encode(
    x=alt.X("Année:O", title=None),                 # :O = valeurs ordonnées (catégories)
    y=alt.Y("Entrées:Q", title="Entrées"),          # :Q = valeurs numériques
    tooltip=["Année:O", alt.Tooltip("Entrées:Q", format=",.0f")],
).configure(locale=LOCALE_FR)
st.altair_chart(graphique_annees, width="stretch")

st.subheader("Entrées par bibliothèque")
par_annee = df_filtre.groupby("Bibliothèque", as_index=False)["Entrées"].sum()
graphique_bibliotheques = alt.Chart(par_annee).mark_bar().encode(
    x=alt.X("Bibliothèque:N", title=None),                 # :O = valeurs ordonnées (catégories)
    y=alt.Y("Entrées:Q", title="Entrées"),          # :Q = valeurs numériques
    tooltip=["Bibliothèque:N", alt.Tooltip("Entrées:Q", format=",.0f")],
).configure(locale=LOCALE_FR)
st.altair_chart(graphique_annees, width="stretch")

st.subheader("Évolution mensuelle")
par_mois = df_filtre.groupby("Mois", as_index=False)["Entrées"].sum()
graphique_mois = alt.Chart(par_mois).mark_line(point=True).encode(
    x=alt.X("Mois:T", title=None),                  # :T = dates
    y=alt.Y("Entrées:Q", title="Entrées"),
    tooltip=[alt.Tooltip("Mois:T", format="%B %Y"),
             alt.Tooltip("Entrées:Q", format=",.0f")],
).configure(locale=LOCALE_FR)
st.altair_chart(graphique_mois, width="stretch")


# --- 6. Liste détaillée -----------------------------------------
st.subheader(f"Liste des entrées ({len(df_filtre)} lignes)")

colonnes_affichees = ["Bibliothèque", "Mois", "Nom du mois", "Entrées", "Type",
                      "Discipline", "Regroupement", "Vivante"]

st.dataframe(
    df_filtre[colonnes_affichees].sort_values(["Bibliothèque", "Mois"]),
    hide_index=True,
    width="stretch",
    column_config={
        "Mois": st.column_config.DateColumn(format="YYYY-MM"),
        "Entrées": st.column_config.NumberColumn(format="localized"),
    },
)

# Bouton pour télécharger la liste filtrée, prête à ouvrir dans Excel
csv_export = df_filtre[colonnes_affichees].to_csv(
    sep=";", index=False, date_format="%Y-%m"
)
# "utf-8-sig" : l'encodage qui permet à Excel d'afficher correctement les accents
st.download_button("⬇️ Télécharger la liste (CSV)", csv_export.encode("utf-8-sig"),
                   file_name="entrees_filtrees.csv", mime="text/csv")
