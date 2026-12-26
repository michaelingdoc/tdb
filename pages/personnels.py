# ============================================================
# TDB - Page « Personnels »
#
# Deux vues :
#  - VUE PUBLIQUE  : lit les fichiers agrégés data/effectifs_*.csv
#                    (secret statistique appliqué). C'est la seule vue en ligne.
#  - VUE DÉTAILLÉE : lit data/personnels*.csv, uniquement sur le poste de travail
#                    (ces fichiers ne sont jamais publiés, voir .gitignore).
# ============================================================

from io import StringIO

import pandas as pd
import streamlit as st

from src.agregation import (
    fichiers_publics_a_jour,
    mesures_non_fiables,
    raison_non_disponible,
    table_repartitions,
    table_structures,
    texte_csv,
)
from src.donnees import (
    FICHIER_REPARTITIONS,
    FICHIER_STRUCTURES,
    charger_effectifs_publics,
    charger_personnels,
)
from src.filtres import appliquer_filtres, choisir_filtres
from src.graphiques import (
    COULEURS_CATEGORIE,
    COULEURS_REGROUPEMENT_ETENDU,
    COULEURS_SEXE,
    anneau,
    barres_classement,
    barres_empilees,
    barres_par_annee,
)
from src.indicateurs import (
    MESURES_PERSONNELS,
    SEUIL_SECRET,
    classement,
    controle_qualite_personnels,
    effectifs,
    nombre_fr,
    part_fr,
    pourcentage_fr,
    tableau_par_structure,
)

AIDE_MESURES = (
    "**Agents** : nombre d'agents différents, chacun compté une fois dans sa "
    "structure de rattachement (AGENT_GESTION = 1).  \n"
    "**ETP** : quotité théorique.  \n"
    "**ETP temps actif** : au prorata du temps passé dans la structure "
    "(ex. 0,5 pour une arrivée le 15 du mois).  \n"
    "**ETP effectif** : déduction faite des absences (maladie…)."
)
ORDRE_AGES = ["moins de 30 ans", "30-39 ans", "40-49 ans", "50-59 ans",
              "60 ans et plus", "non renseigné"]
FORMATS = {
    "ETP": st.column_config.NumberColumn(format="%.1f"),
    "ETP temps actif": st.column_config.NumberColumn(format="%.1f"),
    "ETP effectif": st.column_config.NumberColumn(format="%.1f"),
    "Taux de présence": st.column_config.NumberColumn(format="percent"),
    "Année": st.column_config.NumberColumn(format="%d"),
}


def variation(valeur, valeur_avant):
    """Évolution en % pour une tuile, ou None si on ne peut pas la calculer."""
    if valeur is None or valeur_avant is None or pd.isna(valeur) or pd.isna(valeur_avant) \
            or valeur_avant == 0:
        return None
    return pourcentage_fr((valeur - valeur_avant) / valeur_avant)


# ============================================================
# VUE PUBLIQUE (fichiers agrégés)
# ============================================================
def vue_publique(structures, repartitions):
    # Noms de colonnes lisibles (les fichiers publics gardent des codes)
    structures = structures.rename(columns={
        "ANNEE": "Année", "STRUCTURE": "Bibliothèque", "POLE": "Pôle",
        "REGROUPEMENT": "Regroupement", "VILLE": "Ville", "NB_AGENTS": "Agents",
        "NB_AGENTS_PRESENTS": "Agents présents", "ETP_TEMPS_ACTIF": "ETP temps actif",
        "ETP_EFFECTIF": "ETP effectif"})
    repartitions = repartitions.rename(columns={
        "ANNEE": "Année", "PERIMETRE": "Périmètre", "DIMENSION": "Dimension",
        "MODALITE": "Modalité", "NB_AGENTS": "Agents", "ETP_TEMPS_ACTIF": "ETP temps actif"})

    # --- Choix dans la barre latérale ---
    mesure = st.sidebar.radio("Mesure", MESURES_PERSONNELS, help=AIDE_MESURES)
    decimales = 0 if mesure == "Agents" else 1
    annees = sorted(repartitions["Année"].unique())
    annee = st.sidebar.selectbox("Année (situation au 31 décembre)", annees,
                                 index=len(annees) - 1)
    perimetres = ["SCD"] + sorted(p for p in repartitions["Périmètre"].unique() if p != "SCD")
    perimetre = st.sidebar.selectbox("Périmètre", perimetres,
                                     help="L'ensemble du SCD ou un regroupement.")

    struct_annee = structures[structures["Année"] == annee]
    if perimetre != "SCD":
        struct_annee = struct_annee[struct_annee["Regroupement"] == perimetre]

    def total(an, mesure_totale):
        """Total du périmètre pour une année (ligne « Ensemble » des répartitions)."""
        ligne = repartitions[(repartitions["Année"] == an)
                             & (repartitions["Périmètre"] == perimetre)
                             & (repartitions["Dimension"] == "ENSEMBLE")]
        return ligne[mesure_totale].iloc[0] if not ligne.empty else None

    st.caption(f"Situation au 31 décembre {annee} · périmètre : {perimetre}.")

    # --- Tuiles ---
    c1, c2, c3, c4 = st.columns(4)
    for case, nom, dec in [(c1, "Agents", 0), (c2, "ETP", 1), (c3, "ETP temps actif", 1)]:
        valeur = total(annee, nom)
        if valeur is None or pd.isna(valeur):
            case.metric(nom, "non disponible",
                        help=raison_non_disponible(nom, annee).capitalize() + ".")
        else:
            case.metric(nom, nombre_fr(valeur, dec),
                        delta=variation(valeur, total(annee - 1, nom)),
                        help=f"Évolution par rapport au 31 décembre {annee - 1}.")
    effectif_publie = struct_annee["ETP effectif"]
    if effectif_publie.notna().any():
        c4.metric("ETP effectif", nombre_fr(effectif_publie.sum(), 1),
                  help="Somme des structures publiées. L'ETP effectif des structures "
                       f"de moins de {SEUIL_SECRET} agents est masqué.")
        masquees = effectif_publie.isna().sum()
        if masquees:
            st.caption(f"ETP effectif : hors {masquees} structure(s) masquée(s) "
                       "(secret statistique).")
    else:
        c4.metric("ETP effectif", "non disponible",
                  help=raison_non_disponible("ETP effectif", annee).capitalize() + ".")

    # --- Évolution ---
    st.subheader(f"{mesure} par année")
    if mesure == "ETP effectif":
        par_annee = (structures if perimetre == "SCD"
                     else structures[structures["Regroupement"] == perimetre])
        par_annee = par_annee.dropna(subset=["ETP effectif"])[["Année", "ETP effectif"]]
        st.caption("Somme des structures publiées, hors structures masquées.")
    else:
        par_annee = repartitions[(repartitions["Périmètre"] == perimetre)
                                 & (repartitions["Dimension"] == "ENSEMBLE")]
        par_annee = par_annee.dropna(subset=[mesure])[["Année", mesure]]
    if par_annee["Année"].nunique() < 2:
        st.info("Pas encore assez d'années disponibles pour cette mesure.")
    else:
        st.altair_chart(barres_par_annee(par_annee, mesure), width="stretch")

    # --- Répartitions ---
    colonne_gauche, colonne_droite = st.columns([3, 2])
    with colonne_gauche:
        st.subheader("Par bibliothèque ou service")
        donnees = struct_annee.dropna(subset=[mesure])
        if donnees.empty:
            st.info("Mesure non disponible pour cette année.")
        else:
            rangs = classement(donnees, "Bibliothèque", mesure).merge(
                donnees[["Bibliothèque", "Regroupement"]], on="Bibliothèque")
            st.altair_chart(barres_classement(rangs, "Bibliothèque", mesure, "Regroupement",
                                              COULEURS_REGROUPEMENT_ETENDU, decimales),
                            width="stretch")

    # Les répartitions ne contiennent pas l'ETP effectif : on montre alors les agents
    mesure_rep = mesure if mesure != "ETP effectif" else "Agents"
    dec_rep = 0 if mesure_rep == "Agents" else 1

    def repartition(dimension, perim):
        lignes = repartitions[(repartitions["Année"] == annee)
                              & (repartitions["Périmètre"] == perim)
                              & (repartitions["Dimension"] == dimension)]
        return lignes.dropna(subset=[mesure_rep])

    with colonne_droite:
        if mesure == "ETP effectif":
            st.caption("L'ETP effectif n'est publié que par structure : "
                       "les répartitions ci-dessous sont en nombre d'agents.")
        st.subheader("Par catégorie")
        cat = repartition("CATEGORIE", perimetre).rename(columns={"Modalité": "Catégorie"})
        if not cat.empty:
            st.altair_chart(anneau(classement(cat, "Catégorie", mesure_rep), "Catégorie",
                                   mesure_rep, COULEURS_CATEGORIE, dec_rep), width="stretch")
        st.subheader("Femmes et hommes")
        sexe = repartition("SEXE", "SCD").rename(columns={"Modalité": "Sexe"})
        if not sexe.empty:
            st.altair_chart(anneau(classement(sexe, "Sexe", mesure_rep), "Sexe", mesure_rep,
                                   COULEURS_SEXE, dec_rep), width="stretch")
        if perimetre != "SCD":
            st.caption("Sexe et âge : publiés pour l'ensemble du SCD uniquement.")

    st.subheader("Par tranche d'âge (ensemble du SCD)")
    ages = repartition("TRANCHE_AGE", "SCD").rename(columns={"Modalité": "Tranche d’âge"})
    if not ages.empty:
        st.altair_chart(barres_empilees(ages, "Tranche d’âge", None, mesure_rep, None,
                                        ORDRE_AGES, dec_rep), width="stretch")
        st.caption("Le croisement âge × sexe n'est pas publié (trop de petits effectifs).")

    # --- Tableau ---
    st.subheader("Tableau par bibliothèque ou service")
    tableau = struct_annee[["Bibliothèque", "Pôle", "Regroupement", "Agents",
                            "Agents présents", "ETP", "ETP temps actif", "ETP effectif"]]
    st.dataframe(tableau, hide_index=True, width="stretch", column_config=FORMATS)

    with st.expander("Méthode et secret statistique"):
        st.markdown(
            f"- Données agrégées : aucune information individuelle n'est publiée.\n"
            f"- **Secret statistique** : les groupes de moins de {SEUIL_SECRET} agents ne "
            "sont pas publiés ; une deuxième valeur est masquée quand la première "
            "pourrait être retrouvée par soustraction.\n"
            "- L'**ETP effectif**, qui reflète les absences, n'est publié que par "
            "structure ; le **sexe et l'âge** seulement pour l'ensemble du SCD, "
            "et jamais croisés entre eux.\n"
            "- Une mesure incomplète ou incohérente pour une année n'est pas publiée "
            "(« non disponible »).\n"
            "- Un agent présent sur deux sites compte pour 1 agent, dans sa structure "
            "de rattachement ; son ETP est réparti entre ses deux sites.")


# ============================================================
# VUE DÉTAILLÉE (poste de travail uniquement)
# ============================================================
def vue_detaillee(df):
    df = df.fillna({"Bibliothèque": "non renseigné", "Pôle": "non renseigné",
                    "Regroupement": "SERVICES COMMUNS", "Discipline": "SERVICES COMMUNS",
                    "Fonction": "non renseignée"})
    non_fiables = mesures_non_fiables(df)

    mesure = st.sidebar.radio("Mesure", MESURES_PERSONNELS, help=AIDE_MESURES)
    decimales = 0 if mesure == "Agents" else 1

    choix = choisir_filtres(df, {
        "Année": "Années", "Bibliothèque": "Bibliothèques et services", "Pôle": "Pôles",
        "Regroupement": "Regroupements", "Discipline": "Disciplines",
        "Catégorie": "Catégories", "Statut": "Statuts", "Filière": "Filières",
        "Fonction": "Fonctions", "Budget": "Budgets",
    })
    df_filtre = appliquer_filtres(df, choix)
    if df_filtre.empty:
        st.warning("Aucune donnée ne correspond à ces filtres.")
        st.stop()

    annees = sorted(df_filtre["Année"].unique())
    derniere = annees[-1]
    df_annee = df_filtre[df_filtre["Année"] == derniere]
    df_avant = df_filtre[df_filtre["Année"] == derniere - 1]
    st.caption(f"Situation au 31 décembre {derniere}.")

    def fiable(nom, an):
        return nom not in non_fiables.get(int(an), [])

    # --- Tuiles (avec évolution par rapport à l'année précédente) ---
    def valeur(lignes, nom):
        if lignes.empty:
            return None
        if nom == "Agents":
            return effectifs(lignes, ["Année"], "Agents")["Agents"].sum()
        return lignes[nom].sum()

    presents = df_annee["ID agent"].nunique()
    sur_deux_lignes = (df_annee.groupby("ID agent").size() > 1).sum()
    cases = st.columns(4)
    for case, nom in zip(cases, MESURES_PERSONNELS):
        dec = 0 if nom == "Agents" else 1
        if not fiable(nom, derniere):
            case.metric(nom, "non disponible",
                        help=raison_non_disponible(nom, derniere).capitalize() + ".")
        elif nom == "ETP effectif" and presents < SEUIL_SECRET:
            case.metric(nom, "masqué",
                        help=f"Moins de {SEUIL_SECRET} agents : secret statistique.")
        else:
            avant = valeur(df_avant, nom) if fiable(nom, derniere - 1) else None
            case.metric(nom, nombre_fr(valeur(df_annee, nom), dec),
                        delta=variation(valeur(df_annee, nom), avant),
                        help=f"Évolution par rapport au 31 décembre {derniere - 1}.")
    st.caption(
        f"{nombre_fr(presents)} agent(s) présent(s) dans la sélection, dont "
        f"{sur_deux_lignes} réparti(s) sur deux sites ou services. Un agent sur deux "
        "sites compte pour 1 agent (dans sa structure de rattachement), mais son ETP "
        "est réparti entre ses deux lignes."
    )
    if fiable("ETP effectif", derniere) and presents >= SEUIL_SECRET:
        taux = df_annee["ETP effectif"].sum() / df_annee["ETP temps actif"].sum()
        st.caption(f"Taux de présence (ETP effectif / ETP temps actif) : {part_fr(taux)}.")

    # --- Évolution ---
    st.subheader(f"{mesure} par année")
    annees_fiables = [a for a in annees if fiable(mesure, a)]
    if len(annees_fiables) < 2:
        st.info("Pas encore deux années disponibles et fiables pour cette mesure.")
    else:
        par_annee = effectifs(df_filtre[df_filtre["Année"].isin(annees_fiables)],
                              ["Année"], mesure)
        st.altair_chart(barres_par_annee(par_annee, mesure), width="stretch")
    exclues = [a for a in annees if a not in annees_fiables]
    if exclues:
        st.caption(f"{mesure} non disponible pour : "
                   + ", ".join(f"{a} ({raison_non_disponible(mesure, a)})" for a in exclues)
                   + ".")

    if not fiable(mesure, derniere):
        st.warning(f"{mesure} non disponible pour {derniere} : les graphiques "
                   "ci-dessous sont vides.")

    # --- Répartitions (dernière année) ---
    colonne_gauche, colonne_droite = st.columns([3, 2])
    with colonne_gauche:
        st.subheader("Par bibliothèque ou service")
        rangs = classement(effectifs(df_annee, ["Bibliothèque"], mesure), "Bibliothèque",
                           mesure)
        if not rangs.empty:
            principal = (df_annee[df_annee["Regroupement"] != "SERVICES COMMUNS"]
                         .groupby("Bibliothèque")["Regroupement"].agg(lambda r: r.mode()[0]))
            rangs["Regroupement"] = (rangs["Bibliothèque"].map(principal)
                                     .fillna("SERVICES COMMUNS"))
            st.altair_chart(barres_classement(rangs, "Bibliothèque", mesure, "Regroupement",
                                              COULEURS_REGROUPEMENT_ETENDU, decimales),
                            width="stretch")
    with colonne_droite:
        for titre, colonne, couleurs in [("Par catégorie", "Catégorie", COULEURS_CATEGORIE),
                                         ("Femmes et hommes", "Sexe", COULEURS_SEXE)]:
            st.subheader(titre)
            parts = classement(effectifs(df_annee, [colonne], mesure), colonne, mesure)
            if not parts.empty:
                st.altair_chart(anneau(parts, colonne, mesure, couleurs, decimales),
                                width="stretch")

    st.subheader("Par tranche d'âge")
    ages = effectifs(df_annee, ["Tranche d’âge", "Sexe"], mesure)
    if not ages.empty and ages[mesure].sum() > 0:
        st.altair_chart(barres_empilees(ages, "Tranche d’âge", "Sexe", mesure, COULEURS_SEXE,
                                        ORDRE_AGES, decimales), width="stretch")

    # --- Tableaux de synthèse ---
    st.subheader("Tableaux de synthèse")
    st.caption(f"Secret statistique : l'ETP effectif et le taux de présence sont masqués "
               f"quand moins de {SEUIL_SECRET} agents sont présents.")
    onglets = st.tabs(["Par bibliothèque ou service", "Par pôle", "Par catégorie", "Par corps"])
    for onglet, colonne in zip(onglets, ["Bibliothèque", "Pôle", "Catégorie", "Corps"]):
        with onglet:
            st.dataframe(tableau_par_structure(df_annee, colonne), hide_index=True,
                         width="stretch", column_config=FORMATS)

    # --- Contrôle qualité (toutes les années du fichier) ---
    with st.expander("Contrôle qualité du fichier source"):
        anomalies = controle_qualite_personnels(df.replace(
            {"Bibliothèque": {"non renseigné": None}, "Pôle": {"non renseigné": None},
             "Fonction": {"non renseignée": None}}))
        if anomalies.empty:
            st.success("Aucune anomalie détectée.")
        else:
            st.dataframe(anomalies, hide_index=True, width="stretch")


# ============================================================
# Aiguillage entre les deux vues
# ============================================================
st.title("👥 Personnels")

detail = charger_personnels()
structures, repartitions = charger_effectifs_publics()

if detail is None:
    # Cas du site en ligne : seule la vue publique existe
    if structures is None:
        st.info("Les données des personnels ne sont pas encore publiées.", icon="🔒")
    else:
        vue_publique(structures, repartitions)
    st.stop()

# Sur le poste de travail : choix de la vue
vue = st.sidebar.radio("Vue", ["Détaillée (poste de travail)", "Publique (telle qu'en ligne)"],
                       help="La vue publique montre exactement ce qui sera visible en ligne.")
st.sidebar.divider()

# Les fichiers publics sont-ils à jour par rapport au fichier détaillé ?
a_jour = fichiers_publics_a_jour(detail, FICHIER_STRUCTURES, FICHIER_REPARTITIONS)
if not a_jour:
    st.warning(
        "Les fichiers publics sont absents ou ne correspondent plus au fichier détaillé. "
        "Avant de publier, lancez dans le terminal :  \n"
        "`python outils\\agreger_personnels.py`",
        icon="⚠️",
    )

if vue.startswith("Publique"):
    if a_jour:
        vue_publique(structures, repartitions)
    else:
        st.caption("Aperçu calculé à partir du fichier détaillé (fichiers publics pas à jour).")
        # Relecture au format des fichiers, pour un aperçu identique au site en ligne
        lire = dict(sep=";", decimal=",")
        vue_publique(pd.read_csv(StringIO(texte_csv(table_structures(detail))), **lire),
                     pd.read_csv(StringIO(texte_csv(table_repartitions(detail))), **lire))
else:
    vue_detaillee(detail)
