# ============================================================
# TDB - Test de toutes les sources de config/sources.toml
#
# À lancer sur le poste, depuis D:\tdb, environnement activé :
#     python outils\tester_sources.py
#
# À utiliser après CHAQUE modification de la configuration (nouvelle API,
# nouvelle ligne du fichier, nouveau motif de scraping) : chaque indicateur
# est interrogé pour de vrai, sans cache, et le résultat est affiché.
#
# Pour voir ce que renvoient les sources en échec :
#     python outils\tester_sources.py --diagnostic
# ============================================================

import csv
import logging
import sys
from collections import Counter
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))

from src.collecte import (  # noqa: E402
    ErreurSource,
    charger_configuration,
    diagnostiquer,
    recuperer,
)

# Les messages du journal feraient doublon avec l'affichage ci-dessous
logging.getLogger("tdb.collecte").setLevel(logging.ERROR)

# Identifiants essayés en mode diagnostic (None = celui de Python par défaut)
IDENTIFIANTS = {
    "tableau de bord": "config",
    "Python par défaut": None,
    "navigateur": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/131.0 Safari/537.36",
}


def diagnostic(ind, parametres):
    """Affiche ce que le serveur renvoie, avec plusieurs identifiants."""
    for nom, ua in IDENTIFIANTS.items():
        ua = parametres.get("user_agent") if ua == "config" else ua
        try:
            d = diagnostiquer(ind["url"], parametres, ua)
            debut = " ".join(d["debut"].split())[:160]
            print(f"        - identifiant « {nom} » : code {d['code']}, type {d['type']}")
            print(f"          début de la réponse : {debut!r}")
        except ErreurSource as e:
            print(f"        - identifiant « {nom} » : refusé ({e})")
        except Exception as e:                      # réseau : on affiche le type
            print(f"        - identifiant « {nom} » : {type(e).__name__}")


def main():
    parametres, fichier, indicateurs, erreurs = charger_configuration()

    print("1. Configuration")
    if erreurs:
        for erreur in erreurs:
            print("   ✗", erreur)
    else:
        print(f"   ✓ {len(indicateurs)} indicateurs, configuration valide")

    print("\n2. Fichier", fichier.get("chemin"))
    chemin = RACINE / fichier.get("chemin", "")
    if chemin.exists():
        with open(chemin, encoding="utf-8-sig", newline="") as f:
            cles = Counter((l[0].strip(), l[2].strip()) for l in csv.reader(f) if len(l) >= 3)
        for (ligne, periode), nombre in cles.items():
            if nombre > 1:
                print(f"   ⚠ « {ligne} / {periode} » apparaît {nombre} fois : préciser "
                      "« occurrence = n » dans les indicateurs qui l'utilisent")
        print(f"   ✓ {sum(cles.values())} lignes lues")
    else:
        print("   ✗ fichier introuvable")

    print("\n3. Récupération de chaque indicateur (sans cache)")
    en_echec = en_attente = 0
    for ind in indicateurs:
        r = recuperer(ind, parametres, fichier)
        if r.disponible:
            print(f"   ✓ {r.id:<18} {r.type:<9} {r.valeur!s:>14} {r.unite}")
        elif r.type == "csv" and r.message == "valeur non renseignée dans le fichier":
            en_attente += 1           # ligne prévue mais pas encore remplie : normal
            print(f"   ○ {r.id:<18} {r.type:<9} {'en attente':>14}  (pas encore renseigné)")
        else:
            en_echec += 1
            print(f"   ✗ {r.id:<18} {r.type:<9} {'indisponible':>14}  ({r.message})")
            if "--diagnostic" in sys.argv and ind.get("type") in ("api", "scraping"):
                diagnostic(ind, parametres)

    disponibles = len(indicateurs) - en_echec - en_attente
    print(f"\nBilan : {disponibles} disponible(s), {en_attente} en attente de saisie, "
          f"{en_echec} en échec.")
    sys.exit(1 if (erreurs or en_echec) else 0)


if __name__ == "__main__":
    main()
