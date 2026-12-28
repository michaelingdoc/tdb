# ============================================================
# TDB - Point d'entrée du tableau de bord (séance 7 : plusieurs pages)
# Lancer avec :  streamlit run app.py
#
# Ce fichier ne contient plus de graphiques : il règle la page
# et déclare le MENU. Chaque page est un fichier du dossier pages/.
# ============================================================

import streamlit as st

st.set_page_config(page_title="TDB bibliothèques", page_icon="📚", layout="wide")

# Une ligne par page : fichier, titre affiché dans le menu, icône
pages = [
    st.Page("pages/grandschiffres.py", title="Grands chiffres", icon="🏛️", default=True),
    st.Page("pages/entrees.py", title="Entrées", icon="🚪"),
    st.Page("pages/virtuelles.py", title="Visites virtuelles", icon="🖱️"),
    st.Page("pages/esgbu.py", title="ESGBU", icon="📊"),
    st.Page("pages/prets.py", title="Prêts", icon="📖"),
    st.Page("pages/commandes.py", title="Commandes", icon="🛒"),
    st.Page("pages/personnels.py", title="Personnels", icon="👥"),
]

page_choisie = st.navigation(pages)   # affiche le menu en haut de la barre latérale
page_choisie.run()                    # exécute la page sélectionnée
