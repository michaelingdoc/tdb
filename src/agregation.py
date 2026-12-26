# ============================================================
# TDB - Agrégation des personnels pour une publication en ligne
#
# Transforme le fichier DÉTAILLÉ (une ligne par agent et par site)
# en deux tableaux PUBLICS, sans aucune ligne individuelle :
#   - STRUCTURES   : une ligne par année et par bibliothèque ou service ;
#   - REPARTITIONS : une ligne par année, périmètre, dimension et modalité.
#
# Règles (voir le document « structure-personnels-agrege ») :
#   - secret primaire   : moins de SEUIL_SECRET agents -> valeurs vides ;
#   - secret secondaire : une valeur masquée ne doit pas pouvoir être
#     retrouvée par soustraction (on masque alors une 2e valeur) ;
#   - l'ETP effectif (reflet des absences) n'est publié que par structure ;
#   - sexe et âge ne sont publiés qu'au niveau de l'ensemble du SCD ;
#   - une mesure incomplète ou incohérente une année n'est pas publiée.
# ============================================================

import pandas as pd

from src.indicateurs import PREMIERE_ANNEE_SUIVIE, SEUIL_SECRET

MESURES_ETP = ["ETP", "ETP temps actif", "ETP effectif"]

# Dimensions publiées : code dans le fichier public -> colonne du fichier détaillé
DIMENSIONS = {
    "ENSEMBLE": None,                 # le total du périmètre
    "CATEGORIE": "Catégorie",
    "STATUT": "Statut",
    "FILIERE": "Filière",
    "FONCTION": "Fonction",
    "SEXE": "Sexe",
    "TRANCHE_AGE": "Tranche d’âge",
}
# Le croisement âge × sexe (pyramide des âges) n'est PAS publié : trop de cases
# de moins de 3 agents, et leur masquage faisait disparaître des tranches entières.
# La pyramide reste disponible dans la vue détaillée, sur le poste de travail.
# Dimensions trop identifiantes pour descendre sous le niveau du SCD
DIMENSIONS_SCD_SEULEMENT = {"SEXE", "TRANCHE_AGE"}


# --- 1. Fiabilité des mesures -------------------------------------------
def raison_non_disponible(mesure, annee):
    """Texte expliquant pourquoi une mesure n'est pas disponible une année."""
    premiere = PREMIERE_ANNEE_SUIVIE.get(mesure)
    if premiere and annee < premiere:
        return f"mesure suivie depuis {premiere}"
    return "valeurs manquantes ou incohérentes dans le fichier source"


def mesures_non_fiables(df):
    """Repère, pour chaque année, les mesures qu'on ne peut pas publier :
    - avant leur première année de suivi (PREMIERE_ANNEE_SUIVIE) ;
    - « ETP temps actif » : une valeur manque ou dépasse l'ETP de la ligne ;
    - « ETP effectif »    : une valeur manque ou dépasse l'ETP temps actif
                            (ou l'ETP temps actif n'est lui-même pas fiable).
    Renvoie un dictionnaire {année: [mesures non fiables]}."""
    resultat = {}
    for annee, lignes in df.groupby("Année"):
        problemes = [m for m, premiere in PREMIERE_ANNEE_SUIVIE.items() if annee < premiere]
        actif, effectif = lignes["ETP temps actif"], lignes["ETP effectif"]
        if "ETP temps actif" not in problemes and (
                actif.isna().any() or (actif > lignes["ETP"] + 1e-9).any()):
            problemes.append("ETP temps actif")
        if "ETP effectif" not in problemes and (
                effectif.isna().any() or (effectif > actif + 1e-9).any()
                or "ETP temps actif" in problemes):
            problemes.append("ETP effectif")
        if problemes:
            resultat[int(annee)] = problemes
    return resultat


# --- 2. Calcul de base : effectifs par groupe ---------------------------
def _agreger(df, colonnes):
    """Pour chaque groupe : agents rattachés (comptés une fois, sur leur ligne
    principale), agents présents (toutes lignes) et somme des trois ETP."""
    agents = (df[df["Ligne principale"]].groupby(colonnes, observed=True)["ID agent"]
              .nunique().rename("Agents"))
    presents = df.groupby(colonnes, observed=True)["ID agent"].nunique().rename("Présents")
    etp = df.groupby(colonnes, observed=True)[MESURES_ETP].sum(min_count=1)
    tableau = pd.concat([agents, presents, etp], axis=1).reset_index()
    tableau["Agents"] = tableau["Agents"].fillna(0).astype(int)
    return tableau


def _mode(valeurs):
    """Valeur la plus fréquente (None si tout est vide)."""
    valeurs = valeurs.dropna()
    return valeurs.mode().iloc[0] if len(valeurs) else None


def regroupement_des_structures(df):
    """Regroupement de chaque structure, par année : le plus représenté parmi
    ses lignes, sinon « SERVICES COMMUNS ». Sert de PÉRIMÈTRE commun aux deux
    fichiers publics : le regroupement DSP-EG réunit toutes les personnes
    des structures de DSP-EG."""
    lignes = df[df["Bibliothèque"].notna()]
    principal = lignes.groupby(["Année", "Bibliothèque"])["Regroupement"].agg(_mode)
    return principal.fillna("SERVICES COMMUNS")


def _perimetre(df):
    """Périmètre de chaque ligne = regroupement de sa structure.
    Agents sans structure (ex. congé parental) : rattachés aux services communs."""
    correspondance = regroupement_des_structures(df)
    cles = pd.MultiIndex.from_frame(df[["Année", "Bibliothèque"]])
    return pd.Series(correspondance.reindex(cles).values, index=df.index).fillna(
        "SERVICES COMMUNS")


# --- 3. Secret secondaire -----------------------------------------------
def _secret_secondaire(tableau, groupes, taille="Présents"):
    """Dans chaque groupe, si UNE SEULE valeur est masquée, on masque aussi
    la plus petite des autres : sinon le total du groupe permettrait de
    retrouver la valeur masquée par soustraction.
    Renvoie True si au moins une case a été masquée en plus."""
    modifie = False
    for _, index in tableau.groupby(groupes).groups.items():
        groupe = tableau.loc[index]
        if groupe["Masqué"].sum() == 1 and (~groupe["Masqué"]).any():
            cible = groupe.loc[~groupe["Masqué"], taille].idxmin()
            tableau.loc[cible, "Masqué"] = True
            modifie = True
    return modifie


def _equations(tableau):
    """Toutes les additions qu'un lecteur peut faire avec le fichier des répartitions.
    Chaque équation : (ligne du total, [lignes qui s'additionnent pour le former]).
      1. les modalités d'une dimension forment le total du périmètre (« Ensemble ») ;
      2. les regroupements forment le SCD, pour une même dimension et modalité ;
      3. femmes + hommes d'une tranche d'âge forment la tranche d'âge ;
      4. les tranches d'âge d'un sexe forment le total de ce sexe."""
    t = tableau
    position = {(a, p, d, m): i for i, a, p, d, m in
                zip(t.index, t["Année"], t["Périmètre"], t["Dimension"], t["Modalité"])}
    equations = []

    def ajouter(total, membres):
        if total in position:
            equations.append((position[total], [position[m] for m in membres if m in position]))

    detail = t[~t["Dimension"].isin(["ENSEMBLE", "TRANCHE_AGE_SEXE"])]
    for (a, p, d), g in detail.groupby(["Année", "Périmètre", "Dimension"]):
        ajouter((a, p, "ENSEMBLE", "Ensemble"), [(a, p, d, m) for m in g["Modalité"]])
    for (a, d, m), g in t[t["Périmètre"] != "SCD"].groupby(["Année", "Dimension", "Modalité"]):
        ajouter((a, "SCD", d, m), [(a, p, d, m) for p in g["Périmètre"]])
    pyramide = t[t["Dimension"] == "TRANCHE_AGE_SEXE"]
    morceaux = pyramide["Modalité"].str.split(" / ", expand=True)
    if not pyramide.empty:
        for (a, tranche), g in pyramide.groupby([pyramide["Année"], morceaux[0]]):
            ajouter((a, "SCD", "TRANCHE_AGE", tranche), [(a, "SCD", "TRANCHE_AGE_SEXE", m)
                                                         for m in g["Modalité"]])
        for (a, sexe), g in pyramide.groupby([pyramide["Année"], morceaux[1]]):
            ajouter((a, "SCD", "SEXE", sexe), [(a, "SCD", "TRANCHE_AGE_SEXE", m)
                                               for m in g["Modalité"]])
    return equations


def _proteger(tableau, equations):
    """Tant qu'une addition contient UNE SEULE case masquée (elle serait alors
    retrouvable par soustraction), on masque en plus la plus petite case visible
    de cette addition. On recommence jusqu'à ce que plus rien ne change."""
    modifie = True
    while modifie:
        modifie = False
        for total, membres in equations:
            cases = [total] + membres
            masquees = tableau.loc[cases, "Masqué"]
            if masquees.sum() == 1 and len(membres) > 1:
                visibles = [c for c in membres if not tableau.at[c, "Masqué"]]
                if visibles:
                    cible = tableau.loc[visibles, "Présents"].idxmin()
                    tableau.at[cible, "Masqué"] = True
                    modifie = True


# --- 4. Tableau public n° 1 : STRUCTURES --------------------------------
def table_structures(df):
    """Une ligne par année et par bibliothèque ou service.
    Les agents sans structure (ex. congé parental) sont comptés dans le total
    du SCD (fichier des répartitions) mais n'apparaissent pas ici."""
    lignes = df[df["Bibliothèque"].notna()]
    cles = ["Année", "Bibliothèque"]
    tableau = _agreger(lignes, cles)

    attributs = lignes.groupby(cles).agg(Pôle=("Pôle", _mode), Ville=("Ville", _mode))
    attributs["Regroupement"] = regroupement_des_structures(df)
    tableau = tableau.merge(attributs.reset_index(), on=cles)

    # Secret sur l'ETP effectif uniquement (les effectifs et ETP théoriques
    # d'une structure relèvent de l'organisation, pas de la vie des personnes)
    tableau["Masqué"] = tableau["Présents"] < SEUIL_SECRET
    while _secret_secondaire(tableau, ["Année", "Regroupement"]):
        pass
    tableau.loc[tableau["Masqué"], "ETP effectif"] = None

    for annee, mesures in mesures_non_fiables(df).items():
        tableau.loc[tableau["Année"] == annee, mesures] = None

    tableau = tableau.rename(columns={
        "Année": "ANNEE", "Bibliothèque": "STRUCTURE", "Pôle": "POLE",
        "Regroupement": "REGROUPEMENT", "Ville": "VILLE", "Agents": "NB_AGENTS",
        "Présents": "NB_AGENTS_PRESENTS", "ETP": "ETP",
        "ETP temps actif": "ETP_TEMPS_ACTIF", "ETP effectif": "ETP_EFFECTIF",
    })
    colonnes = ["ANNEE", "STRUCTURE", "POLE", "REGROUPEMENT", "VILLE", "NB_AGENTS",
                "NB_AGENTS_PRESENTS", "ETP", "ETP_TEMPS_ACTIF", "ETP_EFFECTIF"]
    return (tableau[colonnes].round({"ETP": 2, "ETP_TEMPS_ACTIF": 2, "ETP_EFFECTIF": 2})
            .sort_values(["ANNEE", "ETP"], ascending=[True, False]).reset_index(drop=True))


# --- 5. Tableau public n° 2 : REPARTITIONS ------------------------------
def table_repartitions(df):
    """Une ligne par année, périmètre (SCD ou regroupement), dimension et modalité."""
    df = df.copy()
    df["Regroupement"] = _perimetre(df)          # périmètre = regroupement de la structure
    df["ENSEMBLE"] = "Ensemble"

    perimetres = {"SCD": df}
    for regroupement in sorted(df["Regroupement"].unique()):
        perimetres[regroupement] = df[df["Regroupement"] == regroupement]

    morceaux = []
    for perimetre, lignes in perimetres.items():
        for code, colonne in DIMENSIONS.items():
            if perimetre != "SCD" and code in DIMENSIONS_SCD_SEULEMENT:
                continue
            colonne = colonne or code               # ENSEMBLE
            tableau = _agreger(lignes.dropna(subset=[colonne]), ["Année", colonne])
            tableau = tableau.rename(columns={colonne: "Modalité"})
            tableau.insert(1, "Périmètre", perimetre)
            tableau.insert(2, "Dimension", code)
            morceaux.append(tableau)
    tableau = pd.concat(morceaux, ignore_index=True)
    tableau["Modalité"] = tableau["Modalité"].astype(str)

    # Secret primaire : moins de SEUIL_SECRET agents (rattachés ou présents)
    tableau["Masqué"] = (tableau["Agents"] < SEUIL_SECRET) | (tableau["Présents"] < SEUIL_SECRET)

    # Secret secondaire : aucune case masquée ne doit pouvoir être retrouvée
    # par soustraction, quelle que soit l'addition utilisée (voir _equations).
    _proteger(tableau, _equations(tableau))

    tableau.loc[tableau["Masqué"], ["Agents", "ETP", "ETP temps actif"]] = None
    for annee, mesures in mesures_non_fiables(df).items():
        if "ETP temps actif" in mesures:
            tableau.loc[tableau["Année"] == annee, "ETP temps actif"] = None

    tableau = tableau.rename(columns={
        "Année": "ANNEE", "Périmètre": "PERIMETRE", "Dimension": "DIMENSION",
        "Modalité": "MODALITE", "Agents": "NB_AGENTS", "ETP temps actif": "ETP_TEMPS_ACTIF",
    })
    colonnes = ["ANNEE", "PERIMETRE", "DIMENSION", "MODALITE", "NB_AGENTS", "ETP",
                "ETP_TEMPS_ACTIF"]
    tableau["NB_AGENTS"] = tableau["NB_AGENTS"].astype("Int64")   # entier, vide possible
    return tableau[colonnes].round({"ETP": 2, "ETP_TEMPS_ACTIF": 2}).reset_index(drop=True)


# --- 6. Contrôle final avant publication ----------------------------------
def verifier_secret(structures, repartitions):
    """Dernière vérification : renvoie la liste des problèmes (vide si tout va bien)."""
    problemes = []
    petites = structures[(structures["NB_AGENTS_PRESENTS"] < SEUIL_SECRET)
                         & structures["ETP_EFFECTIF"].notna()]
    if not petites.empty:
        problemes.append(f"ETP effectif publié pour {len(petites)} structure(s) de moins "
                         f"de {SEUIL_SECRET} agents.")
    publie = repartitions["NB_AGENTS"].dropna()
    if (publie < SEUIL_SECRET).any():
        problemes.append(f"Répartitions : {(publie < SEUIL_SECRET).sum()} case(s) de moins "
                         f"de {SEUIL_SECRET} agents publiée(s).")
    # Aucune case masquée ne doit être retrouvable par soustraction
    t = repartitions.rename(columns={"ANNEE": "Année", "PERIMETRE": "Périmètre",
                                     "DIMENSION": "Dimension", "MODALITE": "Modalité"})
    t = t.assign(Masqué=t["NB_AGENTS"].isna())
    for total, membres in _equations(t):
        if t.loc[[total] + membres, "Masqué"].sum() == 1 and len(membres) > 1:
            problemes.append(f"Case masquée retrouvable par soustraction : "
                             f"{t.loc[total, 'Dimension']} {t.loc[total, 'Modalité']} "
                             f"({t.loc[total, 'Année']}).")
    hors_scd = repartitions[(repartitions["PERIMETRE"] != "SCD")
                            & repartitions["DIMENSION"].isin(DIMENSIONS_SCD_SEULEMENT)]
    if not hors_scd.empty:
        problemes.append("Sexe ou âge publiés en dessous du niveau du SCD.")
    return problemes


# --- 7. Les fichiers publics sont-ils à jour ? ----------------------------
FORMAT_CSV = dict(sep=";", index=False, decimal=",")


def texte_csv(tableau):
    """Contenu CSV d'un tableau, tel que le script l'écrit (fins de ligne unifiées)."""
    return tableau.to_csv(**FORMAT_CSV).replace("\r\n", "\n")


def fichiers_publics_a_jour(detail, chemin_structures, chemin_repartitions):
    """Vrai si les deux fichiers publics existent et correspondent exactement
    à ce que le script produirait à partir du fichier détaillé actuel."""
    from pathlib import Path
    for chemin, tableau in [(chemin_structures, table_structures(detail)),
                            (chemin_repartitions, table_repartitions(detail))]:
        chemin = Path(chemin)
        if not chemin.exists():
            return False
        contenu = chemin.read_text(encoding="utf-8-sig").replace("\r\n", "\n")
        if contenu != texte_csv(tableau):
            return False
    return True
