"""Offline concept search, plus optional cosine similarity against local text vectors."""
from collections import Counter
from functools import lru_cache
from math import isfinite, sqrt
import os
import re
import unicodedata

# A small bilingual vocabulary. config.json can extend it without a model download.
CONCEPTS = """
memory memories memoires memoire
share shares shared sharing partage partagee partages partagees partager commun commune mutualiser
create created creation building build develop developper developpe construit construire cree creee creer creees creees
switch switching passer passage transition changer changement basculer bascule relay relais handoff transfert transfer
resume resumed resuming reprendre reprise continue continuer poursuivre continuity continuite
agent agents assistant assistants
session sessions conversation conversations discussion discussions fil fils thread threads echanges
install installation installer installe setup
remove delete deletion supprimer effacer suppression retrait
deploy deployed deployment deploiement deployer deploie publier publication release
test tests testing tester verification verifier validation valider
error errors erreur erreurs panne bug bugs defect dysfonctionnement incident echec failure
fix fixed repair correction corriger resoudre reparer
documentation docs documenter guide readme
security securite proteger protection
access acces permissions droits autorisation authorization
login authentication authentification connecter connexion identification
backup backups sauvegarde sauvegardes sauvegarder
restore restauration restaurer recuperer recovery
sync synchroniser synchronisation synchronize synchronization
performance speed rapidite vitesse latence lenteur slow lent optimize optimiser optimisation
decision decisions choix choisi choose choice
status etat situation
waiting attente bloque bloquant blocage blocker blockers
folder folders directory directories dossier dossiers repertoire
file files fichier fichiers
search recherche chercher trouver retrouver find
update modification change modifier actualiser mise
price prix tarif tarifs pricing cout cost budget
database bdd sql
interface ui dashboard tableau bord
design maquette maquettes mockup prototype
site sites website websites
mail email courriel courriels mails emails
"""
STOP = set(("de du des avec et un une le les la en ce que qui nos notre mes ton ta ses sa mon pour sur a d l au aux "
            "the on for from to in a my our and is of an i we how can what comment quel peux tu je qu "
            "projet project systeme system").split())


# Common accents following NFKD. U+034F has combining class zero.
_ACCENTS = re.compile(r"[\u0300-\u034e\u0350-\u036f]+")


def normalize(text):
    if text.isascii():
        return text.casefold()
    folded = _ACCENTS.sub("", unicodedata.normalize("NFKD", text.casefold()))
    if folded.isascii():
        return folded
    return "".join(c for c in folded if not unicodedata.combining(c))


def tokens(text):
    return re.findall(r"[^\W_]+", normalize(text))


@lru_cache(maxsize=2)
def dictionary(extra):
    result = {}
    for line in (CONCEPTS + "\n" + extra).splitlines():
        words = tokens(line)
        if words:
            key = result.get(words[0], words[0])
            for w in words:
                result[w] = key
    return result


def cosine(a, b):
    return sum(x * y for x, y in zip(a, b))


@lru_cache(maxsize=1)
def read_vectors(path, modified):
    """Word2vec text format. Only a small local vocabulary is needed."""
    result = {}
    dim = None
    with open(path, encoding="utf8") as file:
        for i, line in enumerate(file):
            row = line.split()
            if i == 0 and len(row) == 2 and all(x.isdigit() for x in row):
                dim = int(row[1])
                continue
            if not row:
                continue
            dim = dim or len(row) - 1
            if len(row) != dim + 1 or not 1 <= dim <= 1024:
                raise ValueError("Invalid vector, line %d" % (i + 1))
            vector = [float(x) for x in row[1:]]
            norm = sqrt(cosine(vector, vector))
            if not norm or not isfinite(norm):
                raise ValueError("Invalid vector, line %d" % (i + 1))
            result[normalize(row[0])] = tuple(x / norm for x in vector)
    return result


def distance_one(a, b):
    if len(a) < 5 or abs(len(a) - len(b)) > 1:
        return False
    if len(a) < len(b):
        a, b = b, a
    for i, (x, y) in enumerate(zip(a, b)):
        if x != y:
            return (a[i+1:] == b[i + int(len(a) == len(b)):] or
                    (len(a) == len(b) and a[i:i+2][::-1] == b[i:i+2] and a[i+2:] == b[i+2:]))
    return True


class Query:
    def __init__(self, text, config, exact=False):
        self.text = normalize(text.strip())
        self.exact = exact
        extra = config.get("synonyms", [])
        self.alias = dictionary("\n".join(row for row in extra if isinstance(row, str)) if isinstance(extra, list) else "")
        self.words = list(dict.fromkeys(tokens(text)))
        self.terms = {self.alias.get(t, t) for t in self.words if t not in STOP} or set(self.words)
        path = config.get("vectors")
        self.vectors = {}
        if path and not exact:
            path = os.path.expanduser(path)
            self.vectors = read_vectors(path, os.stat(path).st_mtime_ns)

    def score(self, title, body):
        title, body = normalize(title), normalize(body)
        if self.exact or not self.terms:
            words = self.text.split()
            return sum(20 + 8 * (w in title) for w in words) if all(w in title or w in body for w in words) else 0
        head = {self.alias.get(t, t) for t in tokens(title)}
        counts = Counter(self.alias.get(t, t) for t in tokens(body))
        vocabulary = head | counts.keys()
        score = 0
        matched = 0
        for t in self.terms:
            if t in vocabulary:
                score += 12 + 5 * (t in head) + min(3, counts[t])
            elif len(t) >= 5 and any(distance_one(t, other) for other in vocabulary):
                score += 8
            elif self.vectors and t in self.vectors and any(
                    cosine(self.vectors[t], self.vectors[u]) >= 0.72 for u in vocabulary if u in self.vectors):
                score += 7
            elif len(t) >= 4 and (t in body or t in title):
                score += 6
            else:
                continue
            matched += 1
        if matched < len(self.terms) and (len(self.terms) < 3 or matched / len(self.terms) < 0.66):
            return 0
        return score + 15 * (self.text in title) + 6 * (self.text in body) + 5 * (matched == len(self.terms))
