# ============================================================
# TDB - Page « Visites virtuelles »
# Fréquentation annuelle des sites Web et ressources (saisie Excel)
# ============================================================

import pandas as pd
import streamlit as st

from src.donnees import MESURES_VIRTUELLES, charger_virtuelles
from src.filtres import appliquer_filtres, choisir_annee_comparee, choisir_filtres
from src.graphiques import COULEURS_TYPOLOGIE, anneau, barres_classement, barres_par_annee
from src.indicateurs import (
    changements_de_perimetre,
    classement,
    comparaison_n_moins_1,
    evolution_annuelle,
    nombre_fr,
    pourcentage_fr,
)

st.title("🖱️ Visites virtuelles")

df = charger_virtuelles()

# Pour la comparaison N / N-1 : même site, même mesure
CLES_COMPARAISON = ["Site", "Mesure"]
VISITES = "Visites virtuelles (définition retenue)"


# --- 1. Choix de l'indicateur ------------------------------------
# On ne mélange jamais des sessions et des pages vues : une seule mesure à la fois.
indicateur = st.sidebar.radio(
    "Indicateur",
    [VISITES] + list(MESURES_VIRTUELLES.values()),
    help="« Visites virtuelles » = les lignes marquées X dans la colonne "
         "VISITES_VIRTUELLES du fichier source.",
)
if indicateur == VISITES:
    donnees = df[df["Compté en visites virtuelles"]]
else:
    donnees = df[df["Mesure"] == indicateur]

# Les valeurs s'appellent « Valeur » dans le fichier ; on leur donne
# le nom de l'indicateur pour que les graphiques soient bien titrés.
NOM = "Visites virtuelles" if indicateur == VISITES else indicateur
donnees = donnees.rename(columns={"Valeur": NOM})


# --- 2. Filtres --------------------------------------------------
choix = choisir_filtres(donnees, {
    "Année": "Années",
    "Site": "Sites",
    "Typologie": "Typologies",
    "Type": "Types",
    "Hébergement": "Hébergements",
    "Source": "Outils de mesure",
})
df_perimetre = appliquer_filtres(donnees, choix, sauf=["Année"])
df_filtre = appliquer_filtres(donnees, choix)

if df_filtre.empty:
    st.warning("Aucune donnée ne correspond à ces filtres.")
    st.stop()

annee_reference = choisir_annee_comparee(df_perimetre["Année"].unique(), choix["Année"])


# --- 3. Alertes sur la comparabilité ----------------------------
changements = changements_de_perimetre(df_perimetre, "Site", ["Mesure", "Source"])
ruptures_de_mesure = changements[changements["Changement"].str.startswith("Mesure")]
annees_affichees = set(df_filtre["Année"])
ruptures_visibles = ruptures_de_mesure[
    ruptures_de_mesure["Année"].isin(annees_affichees)
    & (ruptures_de_mesure["Année"] - 1).isin(annees_affichees)
]
for _, rupture in ruptures_visibles.iterrows():
    st.warning(
        f"**Rupture de série en {rupture['Année']}** : {rupture['Site']} change de mesure "
        f"({rupture['Changement'].removeprefix('Mesure : ')}). Les totaux avant et après "
        f"{rupture['Année']} ne sont pas comparables directement ; la comparaison N / N-1 "
        f"ci-dessous neutralise ce changement (périmètre constant).",
        icon="⚠️",
    )

partiels = df_filtre[df_filtre["Mois couverts"] < 12]
if not partiels.empty:
    liste = ", ".join(f"{l['Site']} {l['Année']} ({l['Mois couverts']} mois)"
                      for _, l in partiels.drop_duplicates(["Site", "Année"]).iterrows())
    st.caption(f"ℹ️ Années incomplètes dans la sélection : {liste}.")


# --- 4. Indicateurs chiffrés ------------------------------------
col1, col2, col3 = st.columns(3)
col1.metric(f"Total : {NOM.lower()}", nombre_fr(df_filtre[NOM].sum()))
col2.metric("Sites ou ressources", df_filtre["Site"].nunique())
col3.metric("Années", df_filtre["Année"].nunique())


# --- 5. Comparaison avec l'année précédente ---------------------
st.subheader("Comparaison avec l'année précédente")
comparaison = None
if annee_reference:
    comparaison = comparaison_n_moins_1(df_perimetre, annee_reference, CLES_COMPARAISON, NOM)

if comparaison is None:
    st.info("Pas assez de données pour comparer deux années consécutives.")
else:
    n = comparaison["annee"]
    c1, c2, c3 = st.columns(3)
    c1.metric(f"{NOM} {n}", nombre_fr(comparaison["total_n"]),
              delta=pourcentage_fr(comparaison["evolution"]))
    c2.metric(f"{NOM} {n - 1}", nombre_fr(comparaison["total_n1"]))
    c3.metric("Écart", f"{comparaison['ecart']:+,.0f}".replace(",", " "))
    st.caption(
        f"Périmètre constant : {comparaison['nb_elements']} site(s) mesuré(s) "
        f"de la même façon les deux années."
    )

with st.expander("Évolution année par année"):
    tableau = evolution_annuelle(df_perimetre, CLES_COMPARAISON, NOM)
    if not tableau.empty:
        st.dataframe(
            pd.DataFrame({
                "Année": tableau["annee"],
                "Sites comparés": tableau["nb_elements"],
                f"{NOM} N": tableau["total_n"],
                f"{NOM} N-1": tableau["total_n1"],
                "Évolution": tableau["evolution"].apply(pourcentage_fr),
            }).sort_values("Année", ascending=False),
            hide_index=True,
            width="stretch",
            column_config={
                "Année": st.column_config.NumberColumn(format="%d"),
                f"{NOM} N": st.column_config.NumberColumn(format="localized"),
                f"{NOM} N-1": st.column_config.NumberColumn(format="localized"),
            },
        )


# --- 6. Graphiques ----------------------------------------------
st.subheader(f"{NOM} par année et par typologie")
st.altair_chart(barres_par_annee(df_filtre, NOM, "Typologie", COULEURS_TYPOLOGIE),
                width="stretch")

colonne_gauche, colonne_droite = st.columns([3, 2])
with colonne_gauche:
    st.subheader("Classement des sites")
    rangs = classement(df_filtre, "Site", NOM)
    rattachement = df[["Site", "Typologie"]].drop_duplicates()
    rangs = rangs.merge(rattachement, on="Site")
    st.altair_chart(
        barres_classement(rangs, "Site", NOM, "Typologie", COULEURS_TYPOLOGIE),
        width="stretch",
    )
with colonne_droite:
    st.subheader("Part de chaque typologie")
    st.altair_chart(
        anneau(classement(df_filtre, "Typologie", NOM), "Typologie", NOM,
               COULEURS_TYPOLOGIE),
        width="stretch",
    )


# --- 7. Notes sur les données -----------------------------------
with st.expander("Notes sur les données : changements de périmètre, de mesure ou d'outil"):
    st.caption(
        "Un changement d'outil de mesure (par exemple Google Analytics → Matomo) "
        "modifie souvent les chiffres sans que la fréquentation réelle ait changé."
    )
    st.dataframe(changements.sort_values(["Année", "Site"], ascending=[False, True]),
                 hide_index=True, width="stretch",
                 column_config={"Année": st.column_config.NumberColumn(format="%d")})


# --- 8. Liste détaillée -----------------------------------------
st.subheader(f"Liste détaillée ({len(df_filtre)} lignes)")
colonnes_affichees = ["Site", "Année", "Mesure", NOM, "Mois couverts", "Source",
                      "Hébergement", "Typologie", "Type"]
st.dataframe(
    df_filtre[colonnes_affichees].sort_values(["Site", "Année"]),
    hide_index=True,
    width="stretch",
    column_config={
        "Année": st.column_config.NumberColumn(format="%d"),
        NOM: st.column_config.NumberColumn(format="localized"),
    },
)
csv_export = df_filtre[colonnes_affichees].to_csv(sep=";", index=False)
st.download_button("⬇️ Télécharger la liste (CSV)", csv_export.encode("utf-8-sig"),
                   file_name="visites_virtuelles_filtrees.csv", mime="text/csv")
