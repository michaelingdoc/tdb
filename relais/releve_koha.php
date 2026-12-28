<?php
/*
 * Relais Koha -> tableau de bord du SCD AMU (https://scdamu-tdb.streamlit.app)
 * ===========================================================================
 * À déposer sur le serveur de l'université, à côté de recup_valeurs2.php :
 *   https://erd-miquel.univ-amu.fr/_Tableau_de_bord/scripts_php/releve_koha.php
 *
 * Pourquoi : catalogue.univ-amu.fr est protégé par un anti-robots (Anubis) qui
 * bloque Streamlit Cloud, mais pas ce serveur. Ce script interroge Koha à la
 * place du tableau de bord et publie seulement des totaux, en JSON.
 *
 * Fonctionnement (sans cron) :
 *   - les chiffres sont gardés dans un fichier cache ;
 *   - Koha n'est interrogé que si le cache a plus de DUREE_CACHE secondes,
 *     et par un seul visiteur à la fois (verrou) : impossible de surcharger Koha,
 *     même avec des milliers d'appels ;
 *   - si Koha ne répond pas, on garde la dernière valeur connue et sa date.
 *
 * Sécurité :
 *   - le script ne lit AUCUN paramètre de l'URL : la liste des rapports est fixe,
 *     écrite ci-dessous. Personne ne peut faire exécuter un autre rapport ;
 *   - seules les valeurs numériques sont publiées ;
 *   - pas de redirection suivie, délai et taille de réponse limités ;
 *   - les erreurs détaillées vont dans le journal du serveur, pas dans la réponse.
 *
 * Ajouter un rapport : une ligne dans RAPPORTS (clé publiée => [n°, colonne]),
 * puis un bloc [[indicateur]] dans config/sources.toml du tableau de bord.
 * Le rapport doit être public dans Koha et sa 1re ligne contenir la colonne.
 *
 * Réponse :
 *   {"genere_le": "2026-12-28T16:30:00+01:00",
 *    "valeurs":    {"prets_en_cours": 43915},
 *    "mis_a_jour": {"prets_en_cours": "2026-12-28T16:30:00+01:00"}}
 */
declare(strict_types=1);

// ------------------------------------------------------------ Configuration
const KOHA_RAPPORT = 'https://catalogue.univ-amu.fr/cgi-bin/koha/svc/report';

const RAPPORTS = [
    // clé publiée      => [n° du rapport Koha, nom de la colonne à lire]
    'prets_en_cours' => [1198, 'Nombre de prets en cours'],
];

const DUREE_CACHE   = 900;        // secondes entre deux interrogations de Koha (15 min)
const DELAI         = 10;         // secondes maximum par rapport
const TAILLE_MAX    = 1000000;    // octets maximum lus par rapport
const DOSSIER_CACHE = __DIR__ . '/_cache_releve';

// ------------------------------------------------- Rien à modifier en dessous

date_default_timezone_set('Europe/Paris');

function repondre(int $code, array $contenu): void
{
    http_response_code($code);
    header('Content-Type: application/json; charset=utf-8');
    header('X-Content-Type-Options: nosniff');
    header('Cache-Control: public, max-age=300');
    if ($_SERVER['REQUEST_METHOD'] !== 'HEAD') {
        echo json_encode($contenu, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES);
    }
    exit;
}

function preparer_dossier(): void
{
    if (!is_dir(DOSSIER_CACHE)) {
        @mkdir(DOSSIER_CACHE, 0750, true);
    }
    // Le cache n'a rien de secret, mais on évite qu'il soit servi ou listé directement.
    $htaccess = DOSSIER_CACHE . '/.htaccess';
    if (is_dir(DOSSIER_CACHE) && !is_file($htaccess)) {
        @file_put_contents($htaccess, "Require all denied\nDeny from all\n");
        @file_put_contents(DOSSIER_CACHE . '/index.html', '');
    }
}

/** Lit le cache ; renvoie une structure vide s'il est absent ou abîmé. */
function lire_cache(): array
{
    $vide = ['genere_le' => null, 'valeurs' => [], 'mis_a_jour' => []];
    $texte = @file_get_contents(DOSSIER_CACHE . '/releve.json');
    if ($texte === false) {
        return $vide;
    }
    $donnees = json_decode($texte, true);
    if (!is_array($donnees) || !is_array($donnees['valeurs'] ?? null) || !is_array($donnees['mis_a_jour'] ?? null)) {
        return $vide;
    }
    // On ne garde que des clés connues et des nombres.
    $propre = $vide;
    $propre['genere_le'] = is_string($donnees['genere_le'] ?? null) ? $donnees['genere_le'] : null;
    foreach (array_keys(RAPPORTS) as $cle) {
        $v = $donnees['valeurs'][$cle] ?? null;
        $d = $donnees['mis_a_jour'][$cle] ?? null;
        if ((is_int($v) || is_float($v)) && is_string($d)) {
            $propre['valeurs'][$cle] = $v;
            $propre['mis_a_jour'][$cle] = $d;
        }
    }
    return $propre;
}

function ecrire_cache(array $donnees): void
{
    $final = DOSSIER_CACHE . '/releve.json';
    $temp = $final . '.' . bin2hex(random_bytes(4)) . '.tmp';
    if (@file_put_contents($temp, json_encode($donnees, JSON_UNESCAPED_UNICODE)) !== false) {
        @rename($temp, $final);   // remplacement d'un coup : jamais de fichier à moitié écrit
    } else {
        error_log('releve_koha : écriture du cache impossible dans ' . DOSSIER_CACHE);
    }
}

/** Interroge un rapport Koha et renvoie le nombre de la colonne demandée (1re ligne). */
function interroger(int $numero, string $colonne): int|float
{
    $url = KOHA_RAPPORT . '?' . http_build_query(['id' => $numero, 'annotated' => 1]);
    $contexte = stream_context_create([
        'http' => [
            'method'          => 'GET',
            'timeout'         => DELAI,
            'follow_location' => 0,
            'ignore_errors'   => true,
            'header'          => "Accept: application/json\r\n",
        ],
        'ssl' => ['verify_peer' => true, 'verify_peer_name' => true],
    ]);
    $texte = @file_get_contents($url, false, $contexte, 0, TAILLE_MAX);
    if ($texte === false) {
        throw new RuntimeException('Koha injoignable');
    }
    $entetes = function_exists('http_get_last_response_headers')
        ? (http_get_last_response_headers() ?? [])
        : ($http_response_header ?? []);
    if (!preg_match('#^HTTP/\S+\s+200\b#', $entetes[0] ?? '')) {
        throw new RuntimeException('réponse ' . ($entetes[0] ?? 'inconnue'));
    }
    $texte = ltrim($texte, "\xEF\xBB\xBF \t\r\n");
    if (str_starts_with($texte, '<')) {
        throw new RuntimeException('page HTML au lieu de JSON (anti-robots ?)');
    }
    $donnees = json_decode($texte, true, 32, JSON_THROW_ON_ERROR);
    $valeur = $donnees[0][$colonne] ?? null;
    if (!is_numeric($valeur)) {
        throw new RuntimeException("colonne « $colonne » absente ou non numérique");
    }
    return $valeur + 0;   // chaîne "43915" -> nombre 43915
}

// ------------------------------------------------------------------ Programme

if (!in_array($_SERVER['REQUEST_METHOD'] ?? 'GET', ['GET', 'HEAD'], true)) {
    header('Allow: GET, HEAD');
    repondre(405, ['erreur' => 'méthode non autorisée']);
}

preparer_dossier();
$cache = lire_cache();
$age = $cache['genere_le'] ? time() - (int) strtotime($cache['genere_le']) : PHP_INT_MAX;

if ($age >= DUREE_CACHE) {
    $verrou = @fopen(DOSSIER_CACHE . '/releve.lock', 'c');
    // Un seul visiteur rafraîchit ; les autres reçoivent le cache existant.
    if ($verrou && flock($verrou, LOCK_EX | LOCK_NB)) {
        $cache = lire_cache();   // relu : un autre visiteur a pu le mettre à jour entre-temps
        $age = $cache['genere_le'] ? time() - (int) strtotime($cache['genere_le']) : PHP_INT_MAX;
        if ($age >= DUREE_CACHE) {
            $maintenant = date('c');
            foreach (RAPPORTS as $cle => [$numero, $colonne]) {
                try {
                    $cache['valeurs'][$cle] = interroger($numero, $colonne);
                    $cache['mis_a_jour'][$cle] = $maintenant;
                } catch (Throwable $e) {
                    // On garde l'ancienne valeur (et sa date) si elle existe.
                    error_log("releve_koha : rapport $numero ($cle) : " . $e->getMessage());
                }
            }
            $cache['genere_le'] = $maintenant;
            ecrire_cache($cache);
        }
        flock($verrou, LOCK_UN);
    }
    if ($verrou) {
        fclose($verrou);
    }
}

if (!$cache['valeurs']) {
    repondre(503, ['erreur' => 'chiffres momentanément indisponibles']);
}
repondre(200, $cache);
