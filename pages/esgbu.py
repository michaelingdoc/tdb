# ============================================================
# TDB - Page « ESGBU » (enquête statistique des bibliothèques universitaires)
# Données publiques : data/esgbu.csv, un indicateur par ligne, une colonne par année.
# ============================================================

import streamlit as st

from src.donnees import charger_esgbu
from src.graphiques import barres_deux_annees
from src.indicateurs import comparer_deux_annees, nombre_auto, pourcentage_fr

st.title("📊 ESGBU")

df = charger_esgbu()
annees = sorted(df["Année"].unique())


# --- 1. Choix dans la barre latérale ------------------------------
# D'abord la catégorie, puis les années à comparer
categorie = st.sidebar.selectbox("Catégorie", sorted(df["Catégorie"].unique()))
st.sidebar.divider()
st.sidebar.subheader("Comparer deux années")
annee_depart = st.sidebar.selectbox("Année de départ", annees, index=len(annees) - 2)
annee_arrivee = st.sidebar.selectbox("Année d'arrivée", annees, index=len(annees) - 1)
masquer_zeros = st.sidebar.checkbox(
    "Masquer les indicateurs à 0 les deux années", value=True,
    help="Un 0 peut être une vraie valeur nulle ou un indicateur non demandé cette "
         "année-là par l'enquête.")

if annee_depart == annee_arrivee:
    st.warning("Choisissez deux années différentes dans la barre latérale.")
    st.stop()

donnees = df[df["Catégorie"] == categorie]
st.caption(f"Catégorie : {categorie} · comparaison {annee_depart} → {annee_arrivee}.")


# --- 2. Tableau de la catégorie : les deux années + tendance --------
comparaison = comparer_deux_annees(donnees, annee_depart, annee_arrivee)
# Tendance : la liste des valeurs de toutes les années, pour une mini-courbe
tendance = donnees.groupby("Indicateur", sort=False)["Valeur"].apply(list)
comparaison["Tendance"] = comparaison["Indicateur"].map(tendance)
if masquer_zeros:
    comparaison = comparaison[(comparaison["Départ"] != 0) | (comparaison["Arrivée"] != 0)]

st.subheader(f"Indicateurs de la catégorie ({len(comparaison)})")
tableau = comparaison.rename(columns={"Départ": str(annee_depart),
                                      "Arrivée": str(annee_arrivee)})
tableau["Évolution"] = tableau["Évolution"].apply(pourcentage_fr)
st.dataframe(
    tableau,
    hide_index=True,
    width="stretch",
    column_config={
        "Indicateur": st.column_config.TextColumn(width="large"),
        str(annee_depart): st.column_config.NumberColumn(format="localized"),
        str(annee_arrivee): st.column_config.NumberColumn(format="localized"),
        "Écart": st.column_config.NumberColumn(format="localized"),
        "Tendance": st.column_config.LineChartColumn(
            f"Tendance {annees[0]}-{annees[-1]}", width="small"),
    },
)
st.caption("Évolution « - » : non calculable (valeur de départ égale à 0).")
export = tableau.drop(columns="Tendance").to_csv(sep=";", index=False, decimal=",")
st.download_button("⬇️ Télécharger le tableau (CSV)", export.encode("utf-8-sig"),
                   file_name=f"esgbu_{annee_depart}_{annee_arrivee}.csv", mime="text/csv")


# --- 3. Zoom sur un indicateur --------------------------------------
st.subheader("Zoom sur un indicateur")
if comparaison.empty:
    st.info("Aucun indicateur à afficher (tous à 0 les deux années).")
    st.stop()
indicateur = st.selectbox("Indicateur", comparaison["Indicateur"].tolist())
ligne = comparaison[comparaison["Indicateur"] == indicateur].iloc[0]

c1, c2, c3 = st.columns(3)
c1.metric(str(annee_depart), nombre_auto(ligne["Départ"]))
c2.metric(str(annee_arrivee), nombre_auto(ligne["Arrivée"]))
ecart = ligne["Écart"]
c3.metric("Évolution", pourcentage_fr(ligne["Évolution"]),
          delta=("+" if ecart > 0 else "") + nombre_auto(ecart) if ecart else "0",
          delta_color="off",
          help="Écart en nombre sous le pourcentage. Couleur neutre : selon "
               "l'indicateur, une hausse n'est pas forcément positive.")

serie = donnees[donnees["Indicateur"] == indicateur][["Année", "Valeur"]].copy()
serie["Valeur (texte)"] = serie["Valeur"].apply(nombre_auto)
st.altair_chart(barres_deux_annees(serie, annee_depart, annee_arrivee), width="stretch")
code = donnees.loc[donnees["Indicateur"] == indicateur, "Code"].iloc[0]
st.caption(f"Code ESGBU : {code} · source : enquête ESGBU (données publiques).")
