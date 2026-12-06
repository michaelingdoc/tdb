# TDB – Tableau de bord des bibliothèques

Tableau de bord réalisé avec [Streamlit](https://streamlit.io), alimenté par des fichiers CSV.

## Contenu

- `app.py` : l'application (page « Entrées »)
- `data/entrees.csv` : entrées mensuelles par bibliothèque depuis 2012
- `requirements.txt` : bibliothèques Python nécessaires

## Lancer en local (Windows)

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

## Mettre à jour les données

1. Exporter le tableur en CSV (UTF-8, séparateur `;`).
2. Remplacer `data/entrees.csv` en gardant les mêmes noms de colonnes.
3. Enregistrer la modification avec Git, puis l'envoyer sur GitHub (`git add`, `git commit`, `git push`).
