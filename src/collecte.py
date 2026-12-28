# ============================================================
# TDB - Moteur de collecte des données « Grands chiffres »
#
# Lit config/sources.toml et récupère chaque indicateur selon son type :
#   - « csv »      : une ligne du fichier data/synthese.csv ;
#   - « api »      : une valeur dans une réponse JSON ;
#   - « scraping » : une valeur repérée dans une page web.
#
# Ajouter ou modifier une source se fait dans config/sources.toml,
# sans toucher à ce fichier.
#
# SÉCURITÉ (le tableau de bord est public) :
#   - seuls les domaines listés dans la configuration sont interrogés, en https,
#     y compris après une redirection (protection contre les détournements) ;
#   - aucune donnée saisie par un visiteur n'entre dans une URL ;
#   - délai maximum, taille maximum des réponses, nombre de redirections limité ;
#   - les valeurs récupérées sont converties en nombres (ou en texte court)
#     et affichées sans HTML : un site piraté ne peut pas injecter de code ;
#   - les erreurs détaillées vont dans le journal du serveur, pas à l'écran ;
#   - mise en cache : chaque source est interrogée au plus une fois par
#     période (cache_minutes), quel que soit le nombre de visiteurs ;
#   - les clés d'accès éventuelles (futures API Koha) sont lues dans
#     st.secrets, jamais écrites dans le code ni dans la configuration.
# ============================================================

import csv
import json
import logging
import re
import time
import tomllib
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import requests
import streamlit as st

RACINE = Path(__file__).resolve().parent.parent

# Heure affichée : toujours celle de Paris. Les serveurs de Streamlit Cloud
# sont réglés en temps universel (UTC), soit une heure de moins en hiver.
# Sous Windows, il faut le paquet « tzdata » (dans requirements.txt).
try:
    FUSEAU = ZoneInfo("Europe/Paris")
except ZoneInfoNotFoundError:          # tzdata absent : heure locale de la machine
    FUSEAU = None
FICHIER_CONFIGURATION = RACINE / "config" / "sources.toml"
journal = logging.getLogger("tdb.collecte")

# Clés obligatoires pour chaque type d'indicateur
CLES_OBLIGATOIRES = {
    "csv": ["ligne", "periode"],
    "api": ["url", "chemin_json"],
    "scraping": ["url", "motif"],
}
LONGUEUR_MAX_TEXTE = 80          # une valeur non numérique est tronquée


class ErreurSource(Exception):
    """Erreur prévue, dont le message (court, sans détail technique) peut être affiché."""


@dataclass
class Resultat:
    id: str
    libelle: str
    groupe: str
    type: str
    source: str
    valeur: object = None        # nombre (float), texte court, ou None si indisponible
    unite: str = ""
    message: str = ""            # raison de l'indisponibilité
    horodatage: str = ""         # moment de la récupération

    @property
    def disponible(self):
        return self.valeur is not None


# ============================================================
# 1. Configuration
# ============================================================
def charger_configuration(chemin=FICHIER_CONFIGURATION):
    """Lit et vérifie la configuration.
    Renvoie (parametres, fichier, indicateurs, erreurs).
    Un indicateur mal configuré reçoit une clé « erreur » : il sera affiché
    comme indisponible, sans empêcher les autres de fonctionner."""
    with open(chemin, "rb") as f:
        config = tomllib.load(f)
    parametres = config.get("parametres", {})
    fichier = config.get("fichier", {})
    domaines = {d.lower() for d in parametres.get("domaines_autorises", [])}
    erreurs, ids = [], set()

    indicateurs = []
    for brut in config.get("indicateur", []):
        ind = dict(brut)
        ind.setdefault("id", f"sans_id_{len(indicateurs) + 1}")
        ind.setdefault("libelle", ind["id"])
        ind.setdefault("groupe", "Divers")
        ind.setdefault("unite", "")
        ind.setdefault("cache_minutes", 60)
        probleme = None
        type_ = ind.get("type")

        if ind["id"] in ids:
            probleme = "identifiant (id) en double"
        elif type_ not in CLES_OBLIGATOIRES:
            probleme = f"type inconnu : {type_!r} (attendu : csv, api ou scraping)"
        else:
            manquantes = [c for c in CLES_OBLIGATOIRES[type_] if c not in ind]
            if manquantes:
                probleme = f"clé(s) manquante(s) : {', '.join(manquantes)}"
        if not probleme and type_ in ("api", "scraping"):
            try:
                verifier_url(ind["url"], domaines)
            except ErreurSource as e:
                probleme = str(e)
        if not probleme and type_ == "scraping":
            try:
                if "valeur" not in re.compile(ind["motif"]).groupindex:
                    probleme = "le motif doit contenir un groupe (?P<valeur>…)"
            except re.error as e:
                probleme = f"motif invalide : {e}"
        if not probleme and type_ == "api":
            if not isinstance(ind["chemin_json"], list) or not all(
                    isinstance(c, (str, int)) for c in ind["chemin_json"]):
                probleme = "chemin_json doit être une liste de clés et de numéros"
        if not probleme and type_ == "csv":
            if ind["periode"] not in fichier.get("periodes", {}):
                probleme = f"période {ind['periode']!r} absente de [fichier.periodes]"

        # Libellé de la période dans le titre du groupe
        if type_ == "csv":
            libelle_periode = fichier.get("periodes", {}).get(ind.get("periode"), "")
            ind["groupe"] = ind["groupe"].replace("{periode}", libelle_periode).strip()
            ind.setdefault("source", f"Fichier {Path(fichier.get('chemin', '')).name}")
        ind.setdefault("source", urlsplit(ind.get("url", "")).hostname or "")

        if probleme:
            ind["erreur"] = probleme
            erreurs.append(f"{ind['id']} : {probleme}")
        ids.add(ind["id"])
        indicateurs.append(ind)
    return parametres, fichier, indicateurs, erreurs


def verifier_url(url, domaines_autorises):
    """Refuse toute URL qui n'est pas en https vers un domaine autorisé."""
    morceaux = urlsplit(url)
    if morceaux.scheme != "https":
        raise ErreurSource("URL refusée : seul https est autorisé")
    if morceaux.username or morceaux.password:
        raise ErreurSource("URL refusée : identifiants dans l'adresse")
    if morceaux.port not in (None, 443):
        raise ErreurSource("URL refusée : port non standard")
    hote = (morceaux.hostname or "").lower()
    if hote not in domaines_autorises:
        raise ErreurSource(f"URL refusée : domaine {hote!r} non autorisé")


# ============================================================
# 2. Les trois façons de récupérer une valeur
# ============================================================
def telecharger(url, parametres, entetes=None):
    """Télécharge une page ou une réponse d'API, en appliquant toutes les
    protections : domaine autorisé, https, redirections vérifiées, délai, taille."""
    domaines = {d.lower() for d in parametres.get("domaines_autorises", [])}
    delai = parametres.get("delai_max_secondes", 10)
    taille_max = parametres.get("taille_max_octets", 3_000_000)
    entetes = {"User-Agent": parametres.get("user_agent", "TDB"), **(entetes or {})}

    for _ in range(parametres.get("redirections_max", 3) + 1):
        verifier_url(url, domaines)                       # vérifié à CHAQUE étape
        reponse = requests.get(url, headers=entetes, timeout=(5, delai),
                               allow_redirects=False, stream=True)
        if reponse.is_redirect:                           # on suit nous-mêmes,
            url = urljoin(url, reponse.headers.get("Location", ""))  # pour vérifier
            reponse.close()
            continue
        if reponse.status_code != 200:
            reponse.close()
            raise ErreurSource(f"le site a répondu « erreur {reponse.status_code} »")
        annoncee = reponse.headers.get("Content-Length")
        if annoncee and annoncee.isdigit() and int(annoncee) > taille_max:
            reponse.close()
            raise ErreurSource("réponse trop volumineuse")
        contenu = b""
        for morceau in reponse.iter_content(chunk_size=65536):
            contenu += morceau
            if len(contenu) > taille_max:
                reponse.close()
                raise ErreurSource("réponse trop volumineuse")
        return contenu.decode(reponse.encoding or "utf-8", errors="replace")
    raise ErreurSource("trop de redirections")


def diagnostiquer(url, parametres, user_agent=None):
    """Pour l'outil de test UNIQUEMENT (jamais affiché en ligne) : ce que le
    serveur renvoie vraiment. Mêmes protections que telecharger()."""
    domaines = {d.lower() for d in parametres.get("domaines_autorises", [])}
    entetes = {"Accept": "application/json, text/html;q=0.9"}
    if user_agent is not None:
        entetes["User-Agent"] = user_agent
    for _ in range(parametres.get("redirections_max", 3) + 1):
        verifier_url(url, domaines)
        reponse = requests.get(url, headers=entetes, timeout=(5, parametres.get(
            "delai_max_secondes", 10)), allow_redirects=False, stream=True)
        if reponse.is_redirect:
            url = urljoin(url, reponse.headers.get("Location", ""))
            reponse.close()
            continue
        debut = reponse.raw.read(400, decode_content=True)
        reponse.close()
        return {"code": reponse.status_code, "url": url,
                "type": reponse.headers.get("Content-Type", "?"),
                "debut": debut.decode(reponse.encoding or "utf-8", errors="replace")}
    raise ErreurSource("trop de redirections")


def extraire_json(texte, chemin):
    """Suit le chemin (clés et numéros) dans la réponse JSON."""
    texte = texte.lstrip("\ufeff").strip()     # BOM ou espaces en tête : tolérés
    try:
        donnees = json.loads(texte)
    except json.JSONDecodeError:
        if texte.startswith("<"):
            raise ErreurSource("le site a renvoyé une page web au lieu de JSON "
                               "(blocage ou maintenance ?)") from None
        raise ErreurSource("la réponse n'est pas du JSON") from None
    for etape in chemin:
        try:
            donnees = donnees[etape]
        except (KeyError, IndexError, TypeError):
            raise ErreurSource(f"élément {etape!r} absent de la réponse") from None
    return donnees


def extraire_motif(texte, motif):
    """Cherche le motif dans la page et renvoie le groupe « valeur »."""
    trouve = re.search(motif, texte)
    if not trouve:
        raise ErreurSource("valeur non trouvée dans la page (structure modifiée ?)")
    return trouve.group("valeur")


def lire_csv(fichier, ligne, periode, occurrence=1):
    """Valeur de la n-ième ligne dont le libellé (1re colonne) et la période
    (3e colonne) correspondent. Les espaces et la casse sont ignorés."""
    chemin = (RACINE / fichier.get("chemin", "")).resolve()
    if RACINE / "data" not in chemin.parents:           # pas de fichier hors de data/
        raise ErreurSource("chemin de fichier refusé (hors du dossier data)")
    if not chemin.exists():
        raise ErreurSource("fichier introuvable")
    cle = (ligne.strip().casefold(), periode.strip().casefold())
    trouvees = []
    with open(chemin, encoding="utf-8-sig", newline="") as f:
        for colonnes in csv.reader(f):
            if len(colonnes) >= 3 and (colonnes[0].strip().casefold(),
                                       colonnes[2].strip().casefold()) == cle:
                trouvees.append(colonnes[1].strip())
    if len(trouvees) < occurrence:
        raise ErreurSource(f"ligne « {ligne} / {periode} » introuvable dans le fichier")
    valeur = trouvees[occurrence - 1]
    if valeur == "":
        raise ErreurSource("valeur non renseignée dans le fichier")
    return valeur


def en_valeur(brute):
    """Convertit en nombre ; sinon garde un texte court (jamais de HTML interprété)."""
    if isinstance(brute, bool):
        return float(brute)
    if isinstance(brute, (int, float)):
        return float(brute)
    if isinstance(brute, str):
        nettoyee = re.sub("[\\s\xa0\u202f]", "", brute).replace(",", ".")
        try:
            return float(nettoyee)
        except ValueError:
            texte = brute.strip()
            return texte[:LONGUEUR_MAX_TEXTE] if texte else None
    raise ErreurSource("valeur de type inattendu dans la réponse")


def secrets_entetes(indicateur):
    """En-têtes d'authentification lus dans st.secrets (jamais dans la config).
    Exemple dans la config : entetes_secrets = { Authorization = "koha_jeton" }
    et dans .streamlit/secrets.toml (non publié) : koha_jeton = "Bearer …"."""
    entetes = {}
    for entete, nom_secret in indicateur.get("entetes_secrets", {}).items():
        try:
            entetes[entete] = st.secrets[nom_secret]
        except (KeyError, FileNotFoundError):
            raise ErreurSource(f"secret « {nom_secret} » non configuré") from None
    return entetes


# ============================================================
# 3. Récupération d'un indicateur (sans cache)
# ============================================================
def recuperer(indicateur, parametres, fichier):
    """Récupère UN indicateur et renvoie toujours un Resultat (jamais d'exception)."""
    resultat = Resultat(
        id=indicateur["id"], libelle=indicateur["libelle"], groupe=indicateur["groupe"],
        type=indicateur.get("type", "?"), source=indicateur.get("source", ""),
        unite=indicateur.get("unite", ""),
        horodatage=datetime.now(FUSEAU).strftime("%d/%m/%Y %H:%M"),
    )
    if "erreur" in indicateur:
        resultat.message = "configuration à corriger"
        return resultat
    try:
        type_ = indicateur["type"]
        if type_ == "csv":
            brute = lire_csv(fichier, indicateur["ligne"], indicateur["periode"],
                             indicateur.get("occurrence", 1))
        elif type_ == "api":
            texte = telecharger(indicateur["url"], parametres,
                                {"Accept": "application/json", **secrets_entetes(indicateur)})
            brute = extraire_json(texte, indicateur["chemin_json"])
        else:
            brute = extraire_motif(telecharger(indicateur["url"], parametres),
                                   indicateur["motif"])
        resultat.valeur = en_valeur(brute)
        if resultat.valeur is None:
            resultat.message = "valeur vide"
    except ErreurSource as e:
        resultat.message = str(e)
    except requests.Timeout:
        resultat.message = "le site met trop de temps à répondre"
    except requests.RequestException:
        resultat.message = "site injoignable"
    except Exception:                                    # imprévu : journal seulement
        journal.exception("Erreur inattendue pour l'indicateur %s", indicateur["id"])
        resultat.message = "erreur inattendue"
    if resultat.message:
        journal.warning("Indicateur %s indisponible : %s", indicateur["id"], resultat.message)
    return resultat


# ============================================================
# 4. Version avec cache, pour les pages Streamlit
# ============================================================
@st.cache_data(ttl=24 * 3600, max_entries=1000, show_spinner=False)
def _recuperer_en_cache(empreinte, fenetre, _indicateur, _parametres, _fichier):
    """Mise en cache : tant que « fenetre » et « empreinte » ne changent pas,
    la source n'est pas réinterrogée. (Les arguments commençant par _ ne
    servent pas à reconnaître une demande déjà faite.)"""
    return recuperer(_indicateur, _parametres, _fichier)


def recuperer_tout(chemin=FICHIER_CONFIGURATION):
    """Tous les indicateurs de la configuration, avec cache.
    - API et pages web : réinterrogées au plus une fois par « cache_minutes » ;
    - fichier : relu dès qu'il est modifié."""
    parametres, fichier, indicateurs, erreurs = charger_configuration(chemin)
    chemin_csv = RACINE / fichier.get("chemin", "")
    version_csv = chemin_csv.stat().st_mtime if chemin_csv.exists() else 0
    resultats = []
    for ind in indicateurs:
        if ind.get("type") == "csv":
            fenetre = version_csv
        else:
            fenetre = int(time.time() // (max(1, ind["cache_minutes"]) * 60))
        empreinte = json.dumps(ind, sort_keys=True, ensure_ascii=False)
        resultats.append(_recuperer_en_cache(empreinte, fenetre, ind, parametres, fichier))
    return resultats, parametres, fichier, erreurs


@st.cache_resource
def _dernier_rafraichissement():
    """Partagé entre TOUS les visiteurs : moment de la dernière actualisation forcée."""
    return {"moment": 0.0}


def forcer_actualisation(delai_min_secondes=60):
    """Vide le cache, au plus une fois par « delai_min_secondes » pour tout le site :
    même si de nombreux visiteurs cliquent, les sources ne sont pas submergées.
    Renvoie (True, 0) si c'est fait, sinon (False, secondes à attendre)."""
    etat = _dernier_rafraichissement()
    ecoule = time.time() - etat["moment"]
    if ecoule < delai_min_secondes:
        return False, int(delai_min_secondes - ecoule)
    etat["moment"] = time.time()
    _recuperer_en_cache.clear()
    return True, 0
