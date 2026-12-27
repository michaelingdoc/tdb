# ============================================================
# TDB - Module des indicateurs
# Ici, uniquement des CALCULS : pas d'affichage Streamlit.
# Les pages importent ces fonctions et se chargent de les afficher.
# ============================================================

import unicodedata

import pandas as pd

NOMS_MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet",
             "août", "septembre", "octobre", "novembre", "décembre"]


# --- Mise en forme des nombres « à la française » ---------------
def nombre_fr(n, decimales=0):
    """1234567 -> '1 234 567'   ;   nombre_fr(39.6, 1) -> '39,6'"""
    texte = f"{n:,.{decimales}f}"
    return texte.replace(",", " ").replace(".", ",")


def pourcentage_fr(x):
    """0.0523 -> '+5,2 %'   et   -0.031 -> '-3,1 %'"""
    if x is None or pd.isna(x):
        return "-"
    return f"{x * 100:+.1f} %".replace(".", ",")


def part_fr(x):
    """0.453 -> '45,3 %'   (une part, donc sans signe + ou -)"""
    if x is None or pd.isna(x):
        return "-"
    return f"{x * 100:.1f} %".replace(".", ",")


def periode_fr(numeros_mois):
    """[1, 2, ..., 10] -> 'de janvier à octobre' ; [1, ..., 12] -> 'année complète'"""
    numeros_mois = sorted(numeros_mois)
    if numeros_mois == list(range(1, 13)):
        return "année complète"
    if numeros_mois == list(range(numeros_mois[0], numeros_mois[-1] + 1)):
        return f"de {NOMS_MOIS[numeros_mois[0] - 1]} à {NOMS_MOIS[numeros_mois[-1] - 1]}"
    return f"{len(numeros_mois)} mois"


# --- Indicateur 1 : comparaison d'une année avec la précédente ---
def comparaison_n_moins_1(df, annee, cles, valeur):
    """Compare l'année `annee` (N) avec l'année précédente (N-1),
    À PÉRIMÈTRE CONSTANT : on ne garde que les lignes dont les `cles`
    existent LES DEUX années, avec une valeur renseignée.

    Exemples d'utilisation :
      Entrées  : cles = ["Bibliothèque", "Numéro du mois"], valeur = "Entrées"
                 -> même bibliothèque, même mois (période comparable)
      Virtuel  : cles = ["Site", "Mesure"], valeur = "Valeur"
                 -> même site, même mesure

    Renvoie un dictionnaire, ou None s'il n'y a rien à comparer."""
    donnees = df.dropna(subset=[valeur])
    annee_n = donnees[donnees["Année"] == annee]
    annee_n1 = donnees[donnees["Année"] == annee - 1]

    # merge = « RECHERCHEV » de pandas : on aligne N et N-1 sur les mêmes clés
    communs = annee_n[cles + [valeur]].merge(
        annee_n1[cles + [valeur]], on=cles, suffixes=(" N", " N-1")
    )
    if communs.empty:
        return None

    total_n = communs[f"{valeur} N"].sum()
    total_n1 = communs[f"{valeur} N-1"].sum()
    resultat = {
        "annee": annee,
        "total_n": total_n,
        "total_n1": total_n1,
        "ecart": total_n - total_n1,
        "evolution": (total_n - total_n1) / total_n1 if total_n1 else None,
        "nb_elements": communs[cles[0]].nunique(),   # bibliothèques ou sites
        "periode": "année complète",
    }
    if "Numéro du mois" in cles:
        resultat["periode"] = periode_fr(communs["Numéro du mois"].unique())
    return resultat


# --- Indicateur 2 : évolution année par année --------------------
def evolution_annuelle(df, cles, valeur):
    """Applique comparaison_n_moins_1 à chaque année disponible."""
    lignes = []
    for annee in sorted(df["Année"].unique()):
        resultat = comparaison_n_moins_1(df, annee, cles, valeur)
        if resultat is not None:
            lignes.append(resultat)
    return pd.DataFrame(lignes)


# --- Indicateur 3 : classement et parts ---------------------------
def classement(df, colonne, valeur):
    """Total de `valeur` par `colonne`, du plus grand au plus petit,
    avec le rang et la part de chacun dans le total."""
    tableau = df.groupby(colonne, as_index=False)[valeur].sum()
    tableau = tableau[tableau[valeur] > 0]                    # rien à classer si 0
    tableau = tableau.sort_values(valeur, ascending=False)
    tableau["Rang"] = range(1, len(tableau) + 1)
    tableau["Part"] = tableau[valeur] / tableau[valeur].sum()
    return tableau.reset_index(drop=True)


# --- Indicateur 4 : changements de périmètre et ruptures de série ---
def changements_de_perimetre(df, element, colonnes_suivies):
    """Repère, année après année, ce qui rend deux années difficiles à comparer :
      - un `element` (ex. un site) qui entre dans le périmètre ou en sort ;
      - une `colonne_suivie` qui change de valeur (ex. la mesure ou l'outil).
    Renvoie un tableau : Année, élément, Changement (texte lisible)."""
    annees = sorted(df["Année"].unique())
    lignes = []
    for annee_avant, annee in zip(annees, annees[1:]):     # couples d'années consécutives
        avant = df[df["Année"] == annee_avant]
        apres = df[df["Année"] == annee]
        elements_avant = set(avant[element])
        elements_apres = set(apres[element])

        for nom in sorted(elements_apres - elements_avant):
            lignes.append({"Année": annee, element: nom, "Changement": "entre dans le périmètre"})
        for nom in sorted(elements_avant - elements_apres):
            lignes.append({"Année": annee, element: nom, "Changement": "sort du périmètre"})
        for nom in sorted(elements_avant & elements_apres):
            for colonne in colonnes_suivies:
                valeur_avant = ", ".join(sorted(avant.loc[avant[element] == nom, colonne].astype(str).unique()))
                valeur_apres = ", ".join(sorted(apres.loc[apres[element] == nom, colonne].astype(str).unique()))
                if valeur_avant != valeur_apres:
                    lignes.append({"Année": annee, element: nom,
                                   "Changement": f"{colonne} : {valeur_avant} → {valeur_apres}"})
    return pd.DataFrame(lignes, columns=["Année", element, "Changement"])


# --- Indicateur 5 : effectifs des personnels ------------------------
MESURES_PERSONNELS = ["Agents", "ETP", "ETP temps actif", "ETP effectif"]
SEUIL_SECRET = 3   # en dessous de 3 agents, on masque ce qui touche aux absences

# Première année où chaque mesure est suivie. Avant, elle n'est ni affichée
# ni publiée (et ne sera pas reconstituée rétrospectivement).
PREMIERE_ANNEE_SUIVIE = {"ETP temps actif": 2026, "ETP effectif": 2026}


def effectifs(df, colonnes, mesure):
    """Effectifs par groupe (`colonnes` : une liste de colonnes).
    - « Agents » : nombre d'agents DIFFÉRENTS (ID agent), chacun compté une fois,
      sur sa ligne principale (structure de rattachement) ;
    - « ETP », « ETP temps actif », « ETP effectif » : somme des lignes
      (un agent sur deux sites a son ETP réparti entre ses deux lignes)."""
    if mesure == "Agents":
        principal = df[df["Ligne principale"]]
        resultat = principal.groupby(colonnes, observed=True)["ID agent"].nunique()
    else:
        resultat = df.groupby(colonnes, observed=True)[mesure].sum()
    resultat = resultat.reset_index(name=mesure)

    # SECRET STATISTIQUE : l'ETP effectif révèle les absences (maladie…).
    # On retire les groupes de moins de SEUIL_SECRET agents présents.
    if mesure == "ETP effectif":
        presents = (df.groupby(colonnes, observed=True)["ID agent"].nunique()
                    .reset_index(name="présents"))
        resultat = resultat.merge(presents, on=colonnes)
        resultat = resultat[resultat["présents"] >= SEUIL_SECRET].drop(columns="présents")
    return resultat


def tableau_par_structure(df, colonne):
    """Tableau de synthèse par structure (ex. « Bibliothèque ») :
    agents rattachés, agents présents, ETP, ETP temps actif, ETP effectif et
    taux de présence (ETP effectif / ETP temps actif).
    SECRET STATISTIQUE : si moins de SEUIL_SECRET agents sont présents, l'ETP
    effectif et le taux sont masqués (ils pourraient révéler l'absence d'une personne)."""
    rattaches = effectifs(df, [colonne], "Agents").rename(columns={"Agents": "Agents rattachés"})
    presents = (df.groupby(colonne)["ID agent"].nunique()
                .reset_index(name="Agents présents"))
    etp = df.groupby(colonne)[["ETP", "ETP temps actif", "ETP effectif"]].sum().reset_index()
    tableau = presents.merge(rattaches, on=colonne, how="left").merge(etp, on=colonne)
    tableau["Agents rattachés"] = tableau["Agents rattachés"].fillna(0).astype(int)
    tableau["Taux de présence"] = tableau["ETP effectif"] / tableau["ETP temps actif"]

    trop_petit = tableau["Agents présents"] < SEUIL_SECRET
    tableau.loc[trop_petit, ["ETP effectif", "Taux de présence"]] = None
    return tableau.sort_values("ETP", ascending=False).reset_index(drop=True)


def controle_qualite_personnels(df):
    """Liste les anomalies de saisie à vérifier dans le fichier source (toutes années)."""
    def resume(masque):
        lignes = df.loc[masque]
        ids = sorted(lignes["ID agent"].unique(), key=int)
        texte = ", ".join(ids[:15]) + (" …" if len(ids) > 15 else "")
        annees = ", ".join(str(a) for a in sorted(lignes["Année"].unique()))
        return annees, texte

    suivi_actif = df["Année"] >= PREMIERE_ANNEE_SUIVIE["ETP temps actif"]
    suivi_effectif = df["Année"] >= PREMIERE_ANNEE_SUIVIE["ETP effectif"]
    controles = [
        ("Âge non renseigné ou illisible", df["Âge"].isna()),
        ("Bibliothèque non renseignée", df["Bibliothèque"].isna()),
        ("Pôle non renseigné", df["Pôle"].isna()),
        ("Fonction non renseignée", df["Fonction"].isna()),
        ("ETP égal à 0 (congé parental, disponibilité… : à vérifier)", df["ETP"] == 0),
        # Ces deux mesures ne sont contrôlées qu'à partir de leur première année de suivi
        ("ETP temps actif non renseigné", suivi_actif & df["ETP temps actif"].isna()),
        ("ETP temps actif supérieur à l'ETP",
         suivi_actif & (df["ETP temps actif"] > df["ETP"] + 1e-9)),
        ("ETP effectif non renseigné", suivi_effectif & df["ETP effectif"].isna()),
        ("ETP effectif supérieur à l'ETP temps actif",
         suivi_effectif & (df["ETP effectif"] > df["ETP temps actif"] + 1e-9)),
        ("Agent sur une seule ligne sans AGENT_GESTION = 1",
         df["AGENT_GESTION"].isna() & df["Ligne principale"]),
    ]
    lignes = []
    for nom, masque in controles:
        if masque.any():
            annees, ids = resume(masque)
            lignes.append({"Contrôle": nom, "Années": annees,
                           "Lignes": int(masque.sum()), "ID agent": ids})

    # Même grade écrit de plusieurs façons (majuscules / minuscules, accents)
    doublons = {}
    for grade in df["Grade"].dropna().unique():
        cle = unicodedata.normalize("NFKD", grade).encode("ascii", "ignore").decode().upper()
        doublons.setdefault(cle, []).append(grade)
    variantes = [" / ".join(sorted(v)) for v in doublons.values() if len(v) > 1]
    if variantes:
        lignes.append({"Contrôle": "Grade écrit de plusieurs façons", "Années": "",
                       "Lignes": len(variantes), "ID agent": " ; ".join(variantes)})
    return pd.DataFrame(lignes)


# --- ESGBU : comparaison de deux années quelconques ------------------------
def nombre_auto(n):
    """Nombre à la française, avec des décimales seulement si nécessaire :
    1234 -> '1 234' ; 182.8 -> '182,8' ; 188.25 -> '188,25'."""
    if n is None or pd.isna(n):
        return "-"
    if float(n).is_integer():
        return nombre_fr(n)
    return nombre_fr(n, 2).rstrip("0").rstrip(",")


def comparer_deux_annees(df, annee_depart, annee_arrivee):
    """Pour chaque indicateur : valeur de l'année de départ, de l'année
    d'arrivée, écart (arrivée - départ) et évolution en %.
    L'évolution est vide si la valeur de départ vaut 0 (non calculable).
    df : tableau long (Indicateur, Année, Valeur)."""
    large = df.pivot_table(index="Indicateur", columns="Année", values="Valeur",
                           aggfunc="sum", sort=False)
    resultat = pd.DataFrame({
        "Indicateur": large.index,
        "Départ": large[annee_depart].values,
        "Arrivée": large[annee_arrivee].values,
    })
    resultat["Écart"] = resultat["Arrivée"] - resultat["Départ"]
    resultat["Évolution"] = (resultat["Écart"] / resultat["Départ"]).where(
        resultat["Départ"] != 0)
    return resultat
