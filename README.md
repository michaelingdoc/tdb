# TDB – Tableau de bord des bibliothèques

Tableau de bord réalisé avec [Streamlit](https://streamlit.io), alimenté par des fichiers CSV.
En ligne : https://scdamu-tdb.streamlit.app

## Organisation

```
app.py              # point d'entrée : réglages et menu des pages
pages/              # une page par thème
  grandschiffres.py # Grands chiffres : fichier + API + pages web (config/sources.toml)
  entrees.py        # Entrées (data/entrees.csv)
  virtuelles.py     # Visites virtuelles (data/virtuelles.csv)
  personnels.py     # Personnels : vue publique (data/effectifs_*.csv) et,
                    # sur le poste seulement, vue détaillée (data/personnels*.csv)
  esgbu.py          # ESGBU (data/esgbu.csv) : par catégorie, comparaison de deux années
  prets.py, commandes.py   # pages à venir
src/                # briques partagées par toutes les pages
  donnees.py        # lecture et préparation des CSV
  filtres.py        # filtres de la barre latérale
  indicateurs.py    # calculs (N / N-1, classements, parts…)
  graphiques.py     # graphiques et charte des couleurs
  agregation.py     # personnels : agrégation et secret statistique
  collecte.py       # récupération sécurisée : fichier, API, pages web (avec cache)
config/
  sources.toml      # LISTE DES SOURCES des grands chiffres (à modifier ici, pas dans le code)
outils/
  agreger_personnels.py   # génère les fichiers publics des personnels
  tester_sources.py       # teste toutes les sources de config/sources.toml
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

## Grands chiffres : ajouter ou modifier une source

1. Les chiffres annuels et mensuels : `data/synthese.csv` (LIBELLÉ,VALEUR,PÉRIODE).
   Mettre aussi à jour `[fichier.periodes]` et `date_des_chiffres` dans `config/sources.toml`.
2. Nouvelle API, nouvelle page web, nouvelle ligne du fichier : copier un bloc
   `[[indicateur]]` dans `config/sources.toml` et l'adapter. Pour un nouveau site,
   ajouter son domaine dans `domaines_autorises` (sinon il est refusé).
3. Vérifier : `python outils\tester_sources.py` (chaque source est interrogée pour de vrai).
4. Clés d'accès éventuelles : uniquement dans `.streamlit/secrets.toml` (non publié)
   et dans les « Secrets » de Streamlit Cloud, jamais dans le dépôt.

## Mettre à jour l'ESGBU

Compléter la colonne de la nouvelle année (2026, 2027…) dans `data/esgbu.csv` :
la page la prend en compte automatiquement (les colonnes d'années vides sont ignorées).

## Mettre à jour les personnels

1. Exporter le fichier détaillé dans `data/personnels.csv` (il reste sur le poste : `.gitignore`).
2. Générer les fichiers publics : `python outils\agreger_personnels.py`
   (le script refuse d'écrire si le secret statistique n'est pas respecté).
3. Vérifier la page Personnels en « Vue publique », puis `git add .`, `git commit`, `git push`.

## Règles

- Les comparaisons N / N-1 se font **à périmètre constant** : seules les bibliothèques et mois (ou sites et mesures) renseignés les deux années sont comparés.
- Le dépôt est public : **aucune donnée nominative ou individuelle** (personnels, lecteurs).
  Les fichiers `data/personnels*.csv` sont exclus par `.gitignore` ; seuls les fichiers
  agrégés `data/effectifs_structures.csv` et `data/effectifs_repartitions.csv` sont publiés.
- Personnels : groupes de moins de 3 agents masqués, aucune case retrouvable par
  soustraction ; ETP effectif publié par structure seulement ; sexe et âge au niveau
  du SCD seulement, jamais croisés ; mesure incomplète ou incohérente non publiée.
