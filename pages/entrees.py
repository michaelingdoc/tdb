# ============================================================
# TDB - Page « Entrées »
# Entrées mensuelles dans les bibliothèques (saisie Excel)
# ============================================================

import pandas as pd
import streamlit as st

from src.donnees import charger_entrees
from src.filtres import appliquer_filtres, choisir_annee_comparee, choisir_filtres
from src.graphiques import (
    COULEURS_DISCIPLINE,
    COULEURS_REGROUPEMENT,
    anneau,
    barres_classement,
    barres_par_annee,
    courbe_mensuelle,
)
from src.indicateurs import (
    classement,
    comparaison_n_moins_1,
    evolution_annuelle,
    nombre_fr,
    pourcentage_fr,
)

st.title("🚪 Entrées dans les bibliothèques")

df = charger_entrees()

# Pour la comparaison N / N-1 : même bibliothèque, même mois
CLES_COMPARAISON = ["Bibliothèque", "Numéro du mois"]
FILTRES_PERIODE = ["Année", "Année universitaire"]


# --- 1. Filtres --------------------------------------------------
choix = choisir_filtres(df, {
    "Bibliothèque": "Bibliothèques",
    "Année": "Années",
    "Année universitaire": "Années universitaires",
    "Type": "Types",
    "Discipline": "Disciplines",
    "Regroupement": "Regroupements",
    "Vivante": "Vivantes (2026)",
})
# Périmètre = tous les filtres sauf la période ; df_filtre = avec la période
df_perimetre = appliquer_filtres(df, choix, sauf=FILTRES_PERIODE)
df_filtre = appliquer_filtres(df, choix)

if df_filtre.empty:
    st.warning("Aucune donnée ne correspond à ces filtres.")
    st.stop()

annees_saisies = df_perimetre.dropna(subset=["Entrées"])["Année"].unique()
annee_reference = choisir_annee_comparee(annees_saisies, choix["Année"])


# --- 2. Indicateurs chiffrés ------------------------------------
total = df_filtre["Entrées"].sum()
mois_saisis = df_filtre.dropna(subset=["Entrées"])["Mois"].nunique()

col1, col2, col3 = st.columns(3)
col1.metric("Total des entrées", nombre_fr(total))
col2.metric("Moyenne par mois", nombre_fr(total / mois_saisis) if mois_saisis else "-")
col3.metric("Bibliothèques", df_filtre["Bibliothèque"].nunique())


# --- 3. Comparaison avec l'année précédente ---------------------
st.subheader("Comparaison avec l'année précédente")
comparaison = None
if annee_reference:
    comparaison = comparaison_n_moins_1(df_perimetre, annee_reference,
                                        CLES_COMPARAISON, "Entrées")

if comparaison is None:
    st.info("Pas assez de données pour comparer deux années consécutives.")
else:
    n = comparaison["annee"]
    c1, c2, c3 = st.columns(3)
    c1.metric(f"Entrées {n}", nombre_fr(comparaison["total_n"]),
              delta=pourcentage_fr(comparaison["evolution"]))
    c2.metric(f"Entrées {n - 1}", nombre_fr(comparaison["total_n1"]))
    c3.metric("Écart", f"{comparaison['ecart']:+,.0f}".replace(",", " "))
    st.caption(
        f"Période comparable : {comparaison['periode']} · "
        f"périmètre constant : {comparaison['nb_elements']} bibliothèque(s) "
        f"et mois renseignés les deux années."
    )

with st.expander("Évolution année par année"):
    tableau = evolution_annuelle(df_perimetre, CLES_COMPARAISON, "Entrées")
    if not tableau.empty:
        st.dataframe(
            pd.DataFrame({
                "Année": tableau["annee"],
                "Période comparée": tableau["periode"],
                "Entrées N": tableau["total_n"],
                "Entrées N-1": tableau["total_n1"],
                "Évolution": tableau["evolution"].apply(pourcentage_fr),
            }).sort_values("Année", ascending=False),
            hide_index=True,
            width="stretch",
            column_config={
                "Année": st.column_config.NumberColumn(format="%d"),
                "Entrées N": st.column_config.NumberColumn(format="localized"),
                "Entrées N-1": st.column_config.NumberColumn(format="localized"),
            },
        )


# --- 4. Graphiques ----------------------------------------------
st.subheader("Entrées par année")
st.altair_chart(barres_par_annee(df_filtre, "Entrées"), width="stretch")

colonne_gauche, colonne_droite = st.columns([3, 2])

with colonne_gauche:
    st.subheader("Classement des bibliothèques")
    rangs = classement(df_filtre, "Bibliothèque", "Entrées")
    # On rattache à chaque bibliothèque sa discipline, pour la couleur
    rattachement = df[["Bibliothèque", "Discipline"]].drop_duplicates()
    rangs = rangs.merge(rattachement, on="Bibliothèque")
    st.altair_chart(
        barres_classement(rangs, "Bibliothèque", "Entrées", "Discipline",
                          COULEURS_DISCIPLINE),
        width="stretch",
    )

with colonne_droite:
    st.subheader("Part de chaque regroupement")
    st.altair_chart(
        anneau(classement(df_filtre, "Regroupement", "Entrées"),
               "Regroupement", "Entrées", COULEURS_REGROUPEMENT),
        width="stretch",
    )

    st.subheader("Part de chaque discipline")
    st.altair_chart(
        anneau(classement(df_filtre, "Discipline", "Entrées"),
               "Discipline", "Entrées", COULEURS_DISCIPLINE),
        width="stretch",
    )

st.subheader("Évolution mensuelle")
st.altair_chart(courbe_mensuelle(df_filtre, "Entrées"), width="stretch")


# --- 5. Liste détaillée -----------------------------------------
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
csv_export = df_filtre[colonnes_affichees].to_csv(sep=";", index=False, date_format="%Y-%m")
st.download_button("⬇️ Télécharger la liste (CSV)", csv_export.encode("utf-8-sig"),
                   file_name="entrees_filtrees.csv", mime="text/csv")
