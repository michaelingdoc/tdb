# ============================================================
# TDB - Séance 1 : première application Streamlit
# Lancer avec :  streamlit run app.py
# ============================================================

import pandas as pd        # pandas : la bibliothèque qui manipule les tableaux de données
import streamlit as st     # streamlit : la bibliothèque qui crée la page Web

# --- 1. Réglages de la page -------------------------------------
st.set_page_config(page_title="TDB Bibliothèque", page_icon="📚", layout="wide")
st.title("📚 Tableau de bord - Prêts")
st.caption("Séance 1 : données fictives, à remplacer par un vrai export Koha")


# --- 2. Chargement du CSV ---------------------------------------
# @st.cache_data : Streamlit garde le fichier en mémoire,
# il ne le relit pas à chaque clic sur un filtre.
@st.cache_data
def charger_donnees(chemin):
    df = pd.read_csv(
        chemin,
        sep=";",               # séparateur des CSV « à la française »
        encoding="utf-8-sig",  # UTF-8 tel qu'enregistré par Excel
    )
    # On transforme le texte "2025-01" en vraie date
    df["mois"] = pd.to_datetime(df["mois"], format="%Y-%m")
    df["annee"] = df["mois"].dt.year
    return df


df = charger_donnees("data/prets_exemple.csv")


# --- 3. Filtres dans la barre latérale --------------------------
st.sidebar.header("Filtres")

annees = sorted(df["annee"].unique())
annee_choisie = st.sidebar.selectbox("Année", annees, index=len(annees) - 1)

sites = sorted(df["site"].unique())
sites_choisis = st.sidebar.multiselect("Sites", sites, default=sites)

types = sorted(df["type_document"].unique())
types_choisis = st.sidebar.multiselect("Types", types, default=types)

# On ne garde que les lignes qui correspondent aux filtres
df_filtre = df[(df["annee"] == annee_choisie) & (df["site"].isin(sites_choisis)) & (df["type_document"].isin(types_choisis))]



# --- 4. Indicateurs chiffrés (tuiles) ---------------------------
total = int(df_filtre["prets"].sum())
moyenne_mensuelle = total / df_filtre["mois"].nunique() if not df_filtre.empty else 0

col1, col2, col3 = st.columns(3)
col1.metric("Prêts sur l'année", f"{total:,}".replace(",", " "))
col2.metric("Moyenne mensuelle", f"{moyenne_mensuelle:,.0f}".replace(",", " "))
col3.metric("Sites sélectionnés", len(sites_choisis))


# --- 5. Graphiques ----------------------------------------------
st.subheader("Évolution mensuelle des prêts")
# On fait la somme par mois et par site, puis on met les sites en colonnes
par_mois = df_filtre.pivot_table(index="mois", columns="site", values="prets", aggfunc="sum")
st.line_chart(par_mois)

st.subheader("Répartition par type de document")
par_type = df_filtre.groupby("type_document")["prets"].sum()
st.bar_chart(par_type)


# --- 6. Données brutes ------------------------------------------
with st.expander("Voir les données détaillées"):
    st.dataframe(df_filtre, width="stretch", hide_index=True)
