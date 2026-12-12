# ============================================================
# TDB - Séance 6 : entrées + N / N-1 + classement et parts par regroupement
# Lancer avec :  streamlit run app.py
# ============================================================

import altair as alt   # altair : la bibliothèque de graphiques utilisée par Streamlit
import pandas as pd
import streamlit as st

# Nos propres fonctions de calcul, rangées dans src/indicateurs.py
from src.indicateurs import (
    classement,
    comparaison_n_moins_1,
    evolution_annuelle,
    nombre_fr,
    part_fr,
    pourcentage_fr,
)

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

# Les filtres de période (années) sont mis à part : la comparaison N / N-1
# a besoin de toutes les années, même si l'on n'en affiche qu'une.
FILTRES_PERIODE = ["Année", "Année universitaire"]

# 1) « Périmètre » : tous les filtres SAUF ceux de période
df_perimetre = df
for colonne, valeurs in choix.items():
    if valeurs and colonne not in FILTRES_PERIODE:
        df_perimetre = df_perimetre[df_perimetre[colonne].isin(valeurs)]

# 2) Données affichées : le périmètre + les filtres de période
df_filtre = df_perimetre
for colonne in FILTRES_PERIODE:
    if choix[colonne]:
        df_filtre = df_filtre[df_filtre[colonne].isin(choix[colonne])]

# Année comparée à la précédente :
# - si une seule année est cochée dans le filtre « Années », c'est elle ;
# - sinon, par défaut, la dernière année saisie.
st.sidebar.divider()
annees_saisies = sorted(df_perimetre.dropna(subset=["Entrées"])["Année"].unique())
annees_comparables = annees_saisies[1:]   # la toute première année n'a pas de N-1

if not annees_comparables:
    annee_reference = None
else:
    if len(choix["Année"]) == 1 and choix["Année"][0] in annees_comparables:
        position = annees_comparables.index(choix["Année"][0])
    else:
        position = len(annees_comparables) - 1   # la dernière de la liste
    annee_reference = st.sidebar.selectbox(
        "Année comparée à la précédente", annees_comparables, index=position
    )

if df_filtre.empty:
    st.warning("Aucune donnée ne correspond à ces filtres.")
    st.stop()  # on arrête la page ici


# --- 4. Indicateurs chiffrés ------------------------------------
total = df_filtre["Entrées"].sum()
mois_saisis = df_filtre.dropna(subset=["Entrées"])["Mois"].nunique()

col1, col2, col3 = st.columns(3)
col1.metric("Total des entrées", nombre_fr(total))
col2.metric("Moyenne par mois", nombre_fr(total / mois_saisis) if mois_saisis else "-")
col3.metric("Bibliothèques", df_filtre["Bibliothèque"].nunique())


# --- 4 bis. Comparaison avec l'année précédente ------------------
st.subheader("Comparaison avec l'année précédente")
comparaison = comparaison_n_moins_1(df_perimetre, annee_reference) if annee_reference else None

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
        f"périmètre constant : {comparaison['nb_bibliotheques']} bibliothèque(s) "
        f"et mois renseignés les deux années."
    )

with st.expander("Évolution année par année"):
    tableau = evolution_annuelle(df_perimetre)
    if not tableau.empty:
        tableau_affiche = pd.DataFrame({
            "Année": tableau["annee"],
            "Période comparée": tableau["periode"],
            "Entrées N": tableau["total_n"],
            "Entrées N-1": tableau["total_n1"],
            "Évolution": tableau["evolution"].apply(pourcentage_fr),
        })
        st.dataframe(
            tableau_affiche.sort_values("Année", ascending=False),
            hide_index=True,
            width="stretch",
            column_config={
                "Année": st.column_config.NumberColumn(format="%d"),
                "Entrées N": st.column_config.NumberColumn(format="localized"),
                "Entrées N-1": st.column_config.NumberColumn(format="localized"),
            },
        )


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

# Une couleur fixe par regroupement, la même dans tous les graphiques
# (palette vérifiée pour rester lisible par les personnes daltoniennes)
COULEURS_REGROUPEMENT = alt.Scale(
    domain=["ALLSH-PLURI", "DSP-EG", "SANTE-SCIENCES"],
    range=["#257de0", "#f47230", "#00b894"],
)

colonne_gauche, colonne_droite = st.columns([3, 2])   # 3/5 et 2/5 de la largeur

# --- Classement des bibliothèques (barres horizontales décroissantes) ---
with colonne_gauche:
    st.subheader("Classement des bibliothèques")
    rangs = classement(df_filtre, "Bibliothèque")
    # On rattache à chaque bibliothèque son regroupement, pour la couleur
    rattachement = df[["Bibliothèque", "Regroupement"]].drop_duplicates()
    rangs = rangs.merge(rattachement, on="Bibliothèque")
    rangs["Entrées (texte)"] = rangs["Entrées"].apply(nombre_fr)
    rangs["Part du total"] = rangs["Part"].apply(part_fr)

    base = alt.Chart(rangs).encode(
        # sort = l'ordre du tableau, déjà trié du plus grand au plus petit
        y=alt.Y("Bibliothèque:N", sort=list(rangs["Bibliothèque"]), title=None),
        # on prolonge l'axe de 15 % pour laisser la place aux nombres
        x=alt.X("Entrées:Q", title="Entrées",
                scale=alt.Scale(domain=[0, rangs["Entrées"].max() * 1.15])),
    )
    barres = base.mark_bar(cornerRadiusEnd=4).encode(
        color=alt.Color("Regroupement:N", scale=COULEURS_REGROUPEMENT,
                        legend=alt.Legend(orient="bottom")),
        tooltip=["Rang:O", "Bibliothèque:N", "Regroupement:N",
                 alt.Tooltip("Entrées (texte):N", title="Entrées"),
                 "Part du total:N"],
    )
    valeurs = base.mark_text(align="left", dx=4).encode(text="Entrées (texte):N")

    graphique_classement = (
        (barres + valeurs)                        # + = superposer deux couches
        .properties(height=alt.Step(26))          # 26 pixels par barre
        .configure(locale=LOCALE_FR)
    )
    st.altair_chart(graphique_classement, width="stretch")

# --- Part de chaque regroupement (anneau) -----------------------------
with colonne_droite:
    st.subheader("Part de chaque regroupement")
    parts = classement(df_filtre, "Regroupement")
    parts["Part du total"] = parts["Part"].apply(part_fr)
    parts["Entrées (texte)"] = parts["Entrées"].apply(nombre_fr)

    base = alt.Chart(parts).encode(
        theta=alt.Theta("Entrées:Q", stack=True),               # taille des parts
        order=alt.Order("Entrées:Q", sort="descending"),         # la plus grande d'abord
        detail="Regroupement:N",                                 # une part par regroupement
    )
    anneau = base.mark_arc(innerRadius=65, outerRadius=115, padAngle=0.02,
                           cornerRadius=4).encode(
        color=alt.Color("Regroupement:N", scale=COULEURS_REGROUPEMENT,
                        legend=alt.Legend(orient="bottom", title=None)),
        tooltip=["Regroupement:N",
                 alt.Tooltip("Entrées (texte):N", title="Entrées"),
                 "Part du total:N"],
    )
    etiquettes = base.mark_text(radius=140, fontSize=13).encode(text="Part du total:N")

    graphique_parts = (anneau + etiquettes).properties(height=340).configure(
        locale=LOCALE_FR
    )
    st.altair_chart(graphique_parts, width="stretch")

    # --- part de chaque discipline (second anneau) ---
    st.subheader("Part de chaque discipline")
    parts_disc = classement(df_filtre, "Discipline")
    parts_disc["Part du total"] = parts_disc["Part"].apply(part_fr)

    base_disc = alt.Chart(parts_disc).encode(
        theta=alt.Theta("Entrées:Q", stack=True),
        order=alt.Order("Entrées:Q", sort="descending"),
        detail="Discipline:N",
    )
    anneau_disc = base_disc.mark_arc(innerRadius=65, outerRadius=115, padAngle=0.02,
                                     cornerRadius=4).encode(
        color=alt.Color("Discipline:N", legend=alt.Legend(orient="bottom", title=None)),
        tooltip=["Discipline:N", "Part du total:N"],
    )
    etiquettes_disc = base_disc.mark_text(radius=140, fontSize=13).encode(
        text="Part du total:N"
    )
    graphique_disc = (anneau_disc + etiquettes_disc).properties(height=340).configure(
        locale=LOCALE_FR
    )
    st.altair_chart(graphique_disc, width="stretch")
    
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
