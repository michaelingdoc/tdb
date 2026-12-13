# TDB – Tableau de bord des bibliothèques

Tableau de bord réalisé avec [Streamlit](https://streamlit.io), alimenté par des fichiers CSV.
En ligne : https://scdamu-tdb.streamlit.app

## Organisation

```
app.py              # point d'entrée : réglages et menu des pages
pages/              # une page par thème
  entrees.py        # Entrées (data/entrees.csv)
  virtuelles.py     # Visites virtuelles (data/virtuelles.csv)
  esgbu.py, prets.py, commandes.py, personnels.py   # pages à venir
src/                # briques partagées par toutes les pages
  donnees.py        # lecture et préparation des CSV
  filtres.py        # filtres de la barre latérale
  indicateurs.py    # calculs (N / N-1, classements, parts…)
  graphiques.py     # graphiques et charte des couleurs
data/               # fichiers CSV
```

## Lancer en local (Windows)

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

## Mettre à jour les données

1. Exporter le tableur en CSV (UTF-8, séparateur `;`).
2. Remplacer le fichier dans `data/` en gardant les mêmes noms de colonnes.
3. `git add .`, `git commit -m "Mise à jour des données"`, `git push`.

## Règles

- Les comparaisons N / N-1 se font **à périmètre constant** : seules les bibliothèques et mois (ou sites et mesures) renseignés les deux années sont comparés.
- Le dépôt est public : **aucune donnée nominative** (personnels, lecteurs).
