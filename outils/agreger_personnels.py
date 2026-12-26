# ============================================================
# TDB - Génération des fichiers PUBLICS des personnels
#
# À lancer sur le poste, depuis le dossier D:\tdb, environnement activé :
#     python outils\agreger_personnels.py
#
# Lit      : data\personnels*.csv  (détaillé, jamais publié)
# Produit  : data\effectifs_structures.csv et data\effectifs_repartitions.csv
#            (agrégés, secret statistique appliqué, publiables sur GitHub)
# ============================================================

import sys
from pathlib import Path

# Permet d'importer le dossier src/ quand on lance ce fichier directement
RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))

from src.agregation import (  # noqa: E402
    mesures_non_fiables,
    raison_non_disponible,
    table_repartitions,
    table_structures,
    texte_csv,
    verifier_secret,
)
from src.donnees import FICHIER_REPARTITIONS, FICHIER_STRUCTURES, lire_personnels  # noqa: E402


def main():
    detail = lire_personnels(RACINE / "data")
    if detail is None:
        print("Aucun fichier data\\personnels*.csv trouvé : rien à faire.")
        return

    structures = table_structures(detail)
    repartitions = table_repartitions(detail)

    problemes = verifier_secret(structures, repartitions)
    if problemes:
        print("ARRÊT : le secret statistique n'est pas respecté, aucun fichier écrit.")
        for probleme in problemes:
            print("  -", probleme)
        sys.exit(1)

    # Format « Excel français » : séparateur ; et virgule décimale (UTF-8 avec BOM)
    (RACINE / FICHIER_STRUCTURES).write_text(texte_csv(structures), encoding="utf-8-sig")
    (RACINE / FICHIER_REPARTITIONS).write_text(texte_csv(repartitions), encoding="utf-8-sig")

    # Résumé
    print("Fichiers publics générés :")
    print(f"  {FICHIER_STRUCTURES}   : {len(structures)} lignes")
    print(f"  {FICHIER_REPARTITIONS} : {len(repartitions)} lignes")
    for annee in sorted(detail["Année"].unique()):
        s = structures[structures["ANNEE"] == annee]
        r = repartitions[repartitions["ANNEE"] == annee]
        if "ETP effectif" in mesures_non_fiables(detail).get(int(annee), []):
            effectif = "ETP effectif non publié"
        else:
            effectif = f"{s['ETP_EFFECTIF'].isna().sum()} ETP effectif(s) masqué(s)"
        print(f"  {annee} : {s['STRUCTURE'].nunique()} structures, {effectif}, "
              f"{r['NB_AGENTS'].isna().sum()} case(s) de répartition masquée(s)")
    for annee, mesures in mesures_non_fiables(detail).items():
        for mesure in mesures:
            print(f"  {annee} : {mesure} non publié ({raison_non_disponible(mesure, annee)}).")
    print("Vérification du secret statistique : OK.")


if __name__ == "__main__":
    main()
