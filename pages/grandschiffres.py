# ============================================================
# TDB - Page « Grands chiffres »
# Trois origines, toutes décrites dans config/sources.toml :
#   📄 fichier data/synthese.csv · 🔌 API (temps réel) · 🌐 pages web
# ============================================================

import streamlit as st

from src.collecte import forcer_actualisation, recuperer_tout
from src.indicateurs import nombre_auto

st.title("🏛️ Grands chiffres")

ICONES = {"csv": "📄", "api": "🔌", "scraping": "🌐"}
ORIGINES = {"csv": "fichier", "api": "API, temps réel", "scraping": "page web"}
PAR_LIGNE = 4

with st.spinner("Récupération des données…"):
    resultats, parametres, fichier, erreurs = recuperer_tout()

st.caption(f"Chiffres du fichier au {fichier.get('date_des_chiffres', '?')} · "
           "📄 fichier · 🔌 API (temps réel) · 🌐 page web")

# Regroupement, dans l'ordre de la configuration
groupes = {}
for resultat in resultats:
    groupes.setdefault(resultat.groupe, []).append(resultat)

NON_RENSEIGNE = "valeur non renseignée dans le fichier"

for groupe, liste in groupes.items():
    st.subheader(groupe)
    # Groupe entièrement vide dans le fichier (ex. l'année en cours) : un message
    # suffit, plutôt qu'une rangée de tuiles « indisponible »
    if all(r.type == "csv" and r.message == NON_RENSEIGNE for r in liste):
        st.caption("Chiffres pas encore renseignés dans le fichier.")
        continue
    for debut in range(0, len(liste), PAR_LIGNE):
        colonnes = st.columns(PAR_LIGNE)
        for colonne, r in zip(colonnes, liste[debut:debut + PAR_LIGNE]):
            if r.disponible:
                valeur = (nombre_auto(r.valeur) if isinstance(r.valeur, float)
                          else r.valeur)
                valeur = f"{valeur} {r.unite}".strip()
            else:
                valeur = "indisponible"
            # Pas de HTML : le texte récupéré est toujours affiché tel quel
            colonne.metric(
                f"{ICONES.get(r.type, '')} {r.libelle}", valeur,
                help=(f"Source : {r.source} ({ORIGINES.get(r.type, r.type)}). "
                      + (f"Récupéré le {r.horodatage}." if r.disponible
                         else f"Indisponible : {r.message}.")),
            )

st.divider()
col1, col2 = st.columns([1, 3])
delai_min = parametres.get("actualisation_min_secondes", 60)
if col1.button("🔄 Actualiser", help=f"Au plus une actualisation par {delai_min} s "
               "pour tout le site, afin de ne pas surcharger les sources."):
    fait, attente = forcer_actualisation(delai_min)
    if fait:
        st.rerun()
    else:
        st.toast(f"Données actualisées il y a peu : réessayez dans {attente} s.")
horodatages = [r.horodatage for r in resultats if r.type != "csv" and r.disponible]
if horodatages:
    col2.caption(f"Données en temps réel récupérées au plus tard le {max(horodatages)} "
                 "(mises en cache de 15 minutes à 24 heures selon la source).")

# Problèmes de configuration : visibles seulement en local, pas en ligne
if erreurs and st.context.headers.get("Host", "").startswith(("localhost", "127.0.0.1")):
    with st.expander("⚠️ Configuration à corriger (visible seulement sur le poste)"):
        for erreur in erreurs:
            st.write(erreur)
