# ============================================================
# TDB - Graphiques réutilisables et charte des couleurs
# Chaque fonction reçoit un tableau déjà calculé et renvoie
# un graphique Altair prêt à afficher avec st.altair_chart.
# ============================================================

import altair as alt

from src.indicateurs import nombre_fr, part_fr

# --- Réglages « à la française » --------------------------------
LOCALE_FR = {
    "number": {"decimal": ",", "thousands": " ", "grouping": [3], "currency": ["", " €"]},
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

# --- Charte des couleurs ----------------------------------------
# Principe : une TEINTE par regroupement, et deux NUANCES de cette teinte
# pour ses deux disciplines (foncée / claire). Ainsi, d'un coup d'œil :
#   bleu = ALLSH-PLURI, orange = DSP-EG, vert d'eau = SANTE-SCIENCES.
# Palettes vérifiées pour rester distinguables par les personnes daltoniennes.
COULEUR_UNIQUE = "#257de0"        # graphiques à une seule série

COULEURS_REGROUPEMENT = alt.Scale(
    domain=["ALLSH-PLURI", "DSP-EG", "SANTE-SCIENCES"],
    range=["#257de0", "#f47230", "#00b894"],
)

COULEURS_DISCIPLINE = alt.Scale(
    domain=["ALLSH", "PLURI", "DSP", "EG", "SANTE", "SCIENCES"],
    range=["#1d66c2", "#6aabf1",      # bleu foncé / clair   (ALLSH-PLURI)
           "#c9531c", "#f6995f",      # orange foncé / clair (DSP-EG)
           "#00876c", "#4fc9a8"],     # vert foncé / clair   (SANTE-SCIENCES)
)

# Visites virtuelles : des teintes DIFFÉRENTES de celles des bibliothèques,
# pour ne pas laisser croire à un lien avec les regroupements.
COULEURS_TYPOLOGIE = alt.Scale(
    domain=["DOCUMENTATION", "PRODUCTION_ACADEMIQUE", "PRODUCTION_PATRIMONIALE",
            "SIGNALEMENT", "WEB"],
    range=["#6a4ce2", "#ee7fac", "#008a17", "#f2a600", "#ec4647"],
)


# Personnels
# Structures sans regroupement (direction, services communs) : gris neutre
COULEURS_REGROUPEMENT_ETENDU = alt.Scale(
    domain=["ALLSH-PLURI", "DSP-EG", "SANTE-SCIENCES", "SERVICES COMMUNS"],
    range=["#257de0", "#f47230", "#00b894", "#8c8c8c"],
)
# Catégories A / B / C : une seule teinte, du plus foncé au plus clair (ordre)
COULEURS_CATEGORIE = alt.Scale(domain=["A", "B", "C"],
                               range=["#0e3d7e", "#2370cd", "#84b9f3"])
COULEURS_SEXE = alt.Scale(domain=["Femmes", "Hommes"], range=["#6a4ce2", "#f2a600"])


def _legende(valeurs_presentes=None):
    """Légende sous le graphique. Si `valeurs_presentes` est donnée, la légende
    ne montre que les catégories réellement présentes dans les données."""
    if valeurs_presentes is None:
        return alt.Legend(orient="bottom", title=None)
    return alt.Legend(orient="bottom", title=None, values=sorted(valeurs_presentes))


# --- Barres verticales par année (empilées si `couleur` est donnée) ---
def barres_par_annee(df, valeur, couleur=None, echelle=None):
    par_annee = df.groupby(["Année"] + ([couleur] if couleur else []),
                           as_index=False)[valeur].sum()
    encodage = {
        "x": alt.X("Année:O", title=None, axis=alt.Axis(labelAngle=0)),
        "y": alt.Y(f"{valeur}:Q", title=valeur),
        "tooltip": ["Année:O"] + ([f"{couleur}:N"] if couleur else [])
                   + [alt.Tooltip(f"{valeur}:Q", format=",.0f")],
    }
    if couleur:
        encodage["color"] = alt.Color(f"{couleur}:N", scale=echelle,
                                      legend=_legende(par_annee[couleur].unique()))
        barres = alt.Chart(par_annee).mark_bar().encode(**encodage)
    else:
        barres = alt.Chart(par_annee).mark_bar(color=COULEUR_UNIQUE).encode(**encodage)
    return barres.configure(locale=LOCALE_FR)


# --- Courbe mensuelle -------------------------------------------
def courbe_mensuelle(df, valeur):
    par_mois = df.groupby("Mois", as_index=False)[valeur].sum()
    return alt.Chart(par_mois).mark_line(point=True, color=COULEUR_UNIQUE).encode(
        x=alt.X("Mois:T", title=None),
        y=alt.Y(f"{valeur}:Q", title=valeur),
        tooltip=[alt.Tooltip("Mois:T", format="%B %Y"),
                 alt.Tooltip(f"{valeur}:Q", format=",.0f")],
    ).configure(locale=LOCALE_FR)


# --- Classement : barres horizontales décroissantes ---------------
def barres_classement(rangs, etiquette, valeur, couleur, echelle, decimales=0):
    """rangs : tableau produit par classement(), déjà trié.
    etiquette : colonne affichée à gauche (ex. « Bibliothèque »)
    couleur / echelle : colonne et charte utilisées pour colorer les barres"""
    rangs = rangs.copy()
    rangs["Valeur (texte)"] = rangs[valeur].apply(nombre_fr, decimales=decimales)
    rangs["Part du total"] = rangs["Part"].apply(part_fr)

    base = alt.Chart(rangs).encode(
        y=alt.Y(f"{etiquette}:N", sort=list(rangs[etiquette]), title=None),
        x=alt.X(f"{valeur}:Q", title=valeur,
                scale=alt.Scale(domain=[0, rangs[valeur].max() * 1.15])),
    )
    barres = base.mark_bar(cornerRadiusEnd=4).encode(
        color=alt.Color(f"{couleur}:N", scale=echelle,
                        legend=_legende(rangs[couleur].unique())),
        tooltip=["Rang:O", f"{etiquette}:N", f"{couleur}:N",
                 alt.Tooltip("Valeur (texte):N", title=valeur), "Part du total:N"],
    )
    valeurs = base.mark_text(align="left", dx=4).encode(text="Valeur (texte):N")
    return (barres + valeurs).properties(height=alt.Step(26)).configure(locale=LOCALE_FR)


# --- Anneau des parts -------------------------------------------
def anneau(parts, colonne, valeur, echelle, decimales=0):
    """parts : tableau produit par classement(df, colonne, valeur)."""
    parts = parts.copy()
    parts["Part du total"] = parts["Part"].apply(part_fr)
    parts["Valeur (texte)"] = parts[valeur].apply(nombre_fr, decimales=decimales)
    # Étiquette seulement pour les parts d'au moins 3 % (sinon elles se chevauchent) ;
    # les petites parts restent consultables au survol.
    parts["Étiquette"] = parts["Part du total"].where(parts["Part"] >= 0.03, "")

    base = alt.Chart(parts).encode(
        theta=alt.Theta(f"{valeur}:Q", stack=True),
        order=alt.Order(f"{valeur}:Q", sort="descending"),
        detail=f"{colonne}:N",
    )
    arcs = base.mark_arc(innerRadius=65, outerRadius=115, padAngle=0.02,
                         cornerRadius=4).encode(
        color=alt.Color(f"{colonne}:N", scale=echelle,
                        legend=_legende(parts[colonne].unique())),
        tooltip=[f"{colonne}:N", alt.Tooltip("Valeur (texte):N", title=valeur),
                 "Part du total:N"],
    )
    etiquettes = base.mark_text(radius=140, fontSize=13).encode(text="Étiquette:N")
    return (arcs + etiquettes).properties(height=340).configure(locale=LOCALE_FR)


# --- Barres empilées (ex. tranches d'âge par sexe) -----------------
def barres_empilees(tableau, x, couleur, valeur, echelle, ordre_x, decimales=0):
    """tableau : une ligne par couple (x, couleur) avec la colonne `valeur`.
    ordre_x : ordre d'affichage des barres (ex. tranches d'âge croissantes).
    couleur = None : barres d'une seule couleur (une seule série)."""
    tableau = tableau.copy()
    tableau["Valeur (texte)"] = tableau[valeur].apply(nombre_fr, decimales=decimales)
    encodage = {
        "x": alt.X(f"{x}:N", sort=ordre_x, title=None, axis=alt.Axis(labelAngle=0)),
        "y": alt.Y(f"{valeur}:Q", title=valeur),
        "tooltip": [f"{x}:N"] + ([f"{couleur}:N"] if couleur else [])
                   + [alt.Tooltip("Valeur (texte):N", title=valeur)],
    }
    if couleur:
        encodage["color"] = alt.Color(f"{couleur}:N", scale=echelle,
                                      legend=_legende(tableau[couleur].unique()))
        barres = alt.Chart(tableau).mark_bar().encode(**encodage)
    else:
        barres = alt.Chart(tableau).mark_bar(color=COULEUR_UNIQUE).encode(**encodage)
    return barres.configure(locale=LOCALE_FR)


# --- ESGBU : série annuelle, deux années mises en évidence -------------------
COULEUR_ATTENUEE = "#c5d9f1"      # même teinte, très claire : les autres années


def barres_deux_annees(serie, annee_depart, annee_arrivee):
    """serie : tableau Année / Valeur / Valeur (texte) pour UN indicateur.
    Les deux années comparées sont en couleur pleine, les autres atténuées."""
    comparees = [annee_depart, annee_arrivee]
    base = alt.Chart(serie).encode(
        x=alt.X("Année:O", title=None, axis=alt.Axis(labelAngle=0)),
        y=alt.Y("Valeur:Q", title=None),
    )
    barres = base.mark_bar(cornerRadiusEnd=4).encode(
        color=alt.condition(alt.FieldOneOfPredicate(field="Année", oneOf=comparees),
                            alt.value(COULEUR_UNIQUE), alt.value(COULEUR_ATTENUEE)),
        tooltip=["Année:O", alt.Tooltip("Valeur (texte):N", title="Valeur")],
    )
    # Valeur écrite au-dessus des deux barres comparées seulement
    etiquettes = base.transform_filter(
        alt.FieldOneOfPredicate(field="Année", oneOf=comparees)
    ).mark_text(dy=-8).encode(text="Valeur (texte):N")
    return (barres + etiquettes).properties(height=320).configure(locale=LOCALE_FR)
