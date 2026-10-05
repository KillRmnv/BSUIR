"""Rule-based EN→FR translation by syntactic transfer (third mode).

The dictionary mode (translation_engine) translates token by token and keeps
the English word order, which produces literal but ungrammatical French. This
module instead *builds* a French sentence:

  1. every sentence is parsed into a constituency tree (spaCy universal POS +
     NLTK RegexpParser, see syntax_parser);
  2. the subject is resolved from spaCy dependencies (nsubj/expl), so verb
     conjugation and adjective agreement do not depend on traversal order;
  3. noun phrases are assembled (determiner, prenominal/postnominal
     adjectives, agreement, numerals), verb phrases are conjugated
     (present indicative and passé composé), negation becomes ne…pas;
  4. French surface rules are applied: contractions (du/des/au/aux/c'est),
     elisions (l', d', n', j', qu'), progressive and passive constructions,
     existential il y a, superlatives.

Leaves of the tree carry the index of the source token, so every generated
token can be written back to its exact source slot: the per-word table stays
aligned with the input without relying on positional bookkeeping.

No neural network is involved — the dictionary (translator.dictionary) plus
the morphological tables below are the only lexical resources. Some helpers
(conjugation of regular verbs, past participles, irregular verb tables) are
shared with translation_engine, the flat word-by-word engine.
"""
import re
import time
from typing import Dict, List, Optional, Tuple

from nltk import Tree

from translator import dictionary
from translator import translation_engine as eng
from translator.pos_tagger import get_pos_description
from translator.syntax_parser import (
    _EN_PARSER,
    _get_nlp,
    tree_to_constituency,
)

# ── Lexical tables ───────────────────────────────────────────────────

# EN pronoun → (FR pronoun, person, gender, plural)
PRONOUN_FR = {
    "i": ("je", "1sg", "m", False),
    "you": ("tu", "2sg", "m", False),
    "he": ("il", "3sg", "m", False),
    "she": ("elle", "3sg", "f", False),
    "it": ("il", "3sg", "m", False),
    "we": ("nous", "1pl", "m", True),
    "they": ("ils", "3pl", "m", True),
    "me": ("moi", "1sg", "m", False),
    "him": ("lui", "3sg", "m", False),
    "her": ("elle", "3sg", "f", False),
    "us": ("nous", "1pl", "m", True),
    "them": ("eux", "3pl", "m", True),
    "this": ("ce", "3sg", "m", False),
    "that": ("cela", "3sg", "m", False),
    "these": ("ceux", "3pl", "m", True),
    "those": ("ceux-là", "3pl", "m", True),
    "who": ("qui", "3sg", "m", False),
    "what": ("quoi", "3sg", "m", False),
    "which": ("lequel", "3sg", "m", False),
    "whose": ("dont", "3sg", "m", False),
    "someone": ("quelqu'un", "3sg", "m", False),
    "something": ("quelque chose", "3sg", "m", False),
    "nothing": ("rien", "3sg", "m", False),
    "everything": ("tout", "3sg", "m", False),
    "everyone": ("tout le monde", "3pl", "m", True),
    "nobody": ("personne", "3sg", "m", False),
    "myself": ("moi-même", "1sg", "m", False),
    "himself": ("lui-même", "3sg", "m", False),
    "herself": ("elle-même", "3sg", "f", False),
    "itself": ("lui-même", "3sg", "m", False),
    "ourselves": ("nous-mêmes", "1pl", "m", True),
    "themselves": ("eux-mêmes", "3pl", "m", True),
}

# EN possessive / demonstrative determiner → (masc. sg, fem. sg, plural)
DETERMINER_FR = {
    "a": ("un", "une", "des"),
    "an": ("un", "une", "des"),
    "one": ("un", "une", "des"),
    "the": ("le", "la", "les"),
    "this": ("ce", "cette", "ces"),
    "that": ("ce", "cette", "ces"),
    "these": ("ces", "ces", "ces"),
    "those": ("ces", "ces", "ces"),
    "my": ("mon", "ma", "mes"),
    "your": ("ton", "ta", "tes"),
    "his": ("son", "sa", "ses"),
    "her": ("son", "sa", "ses"),
    "its": ("son", "sa", "ses"),
    "our": ("notre", "notre", "nos"),
    "their": ("leur", "leur", "leurs"),
    "some": ("un", "une", "des"),
    "any": ("un", "une", "des"),
    "each": ("chaque", "chaque", "chaque"),
    "every": ("chaque", "chaque", "chaque"),
    "much": ("beaucoup de", "beaucoup de", "beaucoup de"),
    "many": ("beaucoup de", "beaucoup de", "beaucoup de"),
    "few": ("quelques", "quelques", "quelques"),
    "several": ("plusieurs", "plusieurs", "plusieurs"),
    "no": ("aucun", "aucune", "aucun"),
    "all": ("tout", "toute", "tous"),
    "both": ("les deux", "les deux", "les deux"),
    "half": ("la moitié", "la moitié", "la moitié"),
}

# EN cardinal → FR
NUMERAL_FR = {
    "one": "un", "two": "deux", "three": "trois", "four": "quatre",
    "five": "cinq", "six": "six", "seven": "sept", "eight": "huit",
    "nine": "neuf", "ten": "dix", "eleven": "onze", "twelve": "douze",
    "thirteen": "treize", "fourteen": "quatorze", "fifteen": "quinze",
    "sixteen": "seize", "twenty": "vingt", "thirty": "trente",
    "forty": "quarante", "fifty": "cinquante", "hundred": "cent",
    "thousand": "mille", "million": "million", "first": "premier",
    "second": "deuxième", "third": "troisième",
}

# EN modal → (FR modal per person, lemma handled as infinitive)
MODALS = {"can", "could", "will", "would", "shall", "should",
          "may", "might", "must", "ought"}

# EN modal → (French verb that replaces it, tense)
MODAL_SPECS = {
    "can": ("pouvoir", "present"),
    "may": ("pouvoir", "present"),
    "might": ("pouvoir", "conditional"),
    "could": ("pouvoir", "conditional"),
    "must": ("devoir", "present"),
    "shall": ("devoir", "present"),
    "should": ("devoir", "conditional"),
    "ought": ("devoir", "present"),
}
# will/would build the future/conditional of the verb that follows
FUTURE_TENSE = "future"
CONDITIONAL_TENSE = "conditional"

# stems that drop the infinitive ending in futur/conditionnel
FUTURE_STEMS = {
    "avoir": "aur", "être": "ser", "aller": "ir", "voir": "ver",
    "faire": "fer", "vouloir": "voudr", "pouvoir": "pouvr",
    "devoir": "devr", "savoir": "savr", "venir": "viendr",
    "prendre": "prendr", "mettre": "mett", "dire": "dir",
    "boire": "boivr", "venir": "viendr", "naître": "naîtr",
}
FUTURE_ENDINGS = {"1sg": "ai", "2sg": "as", "3sg": "a",
                  "1pl": "ons", "2pl": "ez", "3pl": "ont"}
CONDITIONAL_ENDINGS = {"1sg": "ais", "2sg": "ais", "3sg": "ait",
                       "1pl": "ions", "2pl": "iez", "3pl": "aient"}

BE_FORMS = {"is", "am", "are", "was", "were", "be", "been", "being"}
DO_FORMS = {"do", "does", "did"}
NEG_WORDS = {"not", "n't", "never", "no"}

BE_TAGS = {"VBZ", "VBP", "VBD", "VB"}

# Prepositions with a canonical French default (dictionary first, this as backup)
PREPOSITIONS_FR = {
    "to": "à", "at": "à", "in": "dans", "on": "sur", "of": "de",
    "with": "avec", "for": "pour", "from": "de", "by": "par",
    "about": "à propos de", "into": "dans", "onto": "sur",
    "under": "sous", "over": "sur", "between": "entre", "among": "parmi",
    "against": "contre", "without": "sans", "near": "près de",
    "behind": "derrière", "before": "avant", "after": "après",
    "during": "pendant", "since": "depuis", "through": "à travers",
    "across": "à travers", "along": "le long de", "toward": "vers",
    "towards": "vers", "up": "en haut de", "down": "en bas de",
    "off": "de", "out": "de", "than": "que", "as": "comme",
    "like": "comme", "but": "mais", "if": "si", "because": "parce que",
}

CONJUNCTIONS_FR = {
    "and": "et", "or": "ou", "but": "mais", "so": "donc", "yet": "pourtant",
    "because": "parce que", "although": "bien que", "while": "pendant que",
    "if": "si", "when": "quand", "that": "que", "than": "que",
}

# EN verb lemma → French infinitive. The dictionary ranks senses by
# frequency/id and often puts a rare one first (like → trouver) or returns
# an inflected form (goes → va); this table wins when the lemma is known.
VERB_CANONICAL = {
    "be": "être", "have": "avoir", "do": "faire", "go": "aller",
    "like": "aimer", "love": "aimer", "sleep": "dormir", "eat": "manger",
    "want": "vouloir", "know": "savoir", "see": "voir", "think": "penser",
    "make": "faire", "take": "prendre", "give": "donner", "come": "venir",
    "read": "lire", "write": "écrire", "run": "courir", "work": "travailler",
    "live": "vivre", "speak": "parler", "walk": "marcher", "play": "jouer",
    "open": "ouvrir", "close": "fermer", "start": "commencer",
    "stop": "arrêter", "create": "créer", "find": "trouver", "get": "obtenir",
    "become": "devenir", "keep": "garder", "put": "mettre", "send": "envoyer",
    "buy": "acheter", "sell": "vendre", "pay": "payer", "wait": "attendre",
    "help": "aider", "try": "essayer", "use": "utiliser", "call": "appeler",
    "ask": "demander", "tell": "dire", "say": "dire", "hear": "entendre",
    "feel": "sentir", "seem": "sembler", "leave": "quitter",
    "remain": "rester", "arrive": "arriver", "return": "retourner",
    "drink": "boire", "drive": "conduire", "lose": "perdre", "win": "gagner",
    "meet": "rencontrer", "follow": "suivre", "move": "bouger",
    "turn": "tourner", "break": "casser", "cut": "couper",
    "build": "construire", "hold": "tenir", "carry": "porter",
    "bring": "apporter", "show": "montrer", "mean": "signifier",
    "happen": "arriver", "exist": "exister", "believe": "croire",
    "understand": "comprendre", "learn": "apprendre", "teach": "enseigner",
    "study": "étudier", "explain": "expliquer", "describe": "décrire",
    "discuss": "discuter", "decide": "décider", "choose": "choisir",
    "prefer": "préférer", "change": "changer", "develop": "développer",
    "check": "vérifier", "search": "chercher", "add": "ajouter",
    "remove": "retirer", "delete": "supprimer", "copy": "copier",
    "print": "imprimer", "wish": "souhaiter", "hope": "espérer",
    "need": "nécessiter", "hate": "détester", "support": "soutenir",
    "contain": "contenir", "include": "inclure", "produce": "produire",
    "provide": "fournir", "receive": "recevoir", "report": "rapport",
    "suggest": "suggérer", "improve": "améliorer", "allow": "permettre",
    "consider": "considérer", "expect": "attendre", "avoid": "éviter",
    "chase": "poursuivre", "direct": "diriger", "translate": "traduire",
    "insert": "insérer", "print": "imprimer",
}

# French infinitive → présent indicatif (stems the regular -er/-ir/-re
# tables get wrong: dormir → dort, lire → lit, prendre → prend…)
PRESENT_IRREGULAR = {
    "être": ("suis", "es", "est", "sommes", "êtes", "sont"),
    "avoir": ("ai", "as", "a", "avons", "avez", "ont"),
    "faire": ("fais", "fais", "fait", "faisons", "faites", "font"),
    "aller": ("vais", "vas", "va", "allons", "allez", "vont"),
    "dormir": ("dorms", "dorms", "dort", "dormons", "dormez", "dorment"),
    "courir": ("cours", "cours", "court", "courons", "courez", "courent"),
    "partir": ("pars", "pars", "part", "partons", "partez", "partent"),
    "sortir": ("sors", "sors", "sort", "sortons", "sortez", "sortent"),
    "servir": ("sers", "sers", "sert", "servons", "servez", "servent"),
    "sentir": ("sens", "sens", "sent", "sentons", "sentez", "sentent"),
    "ouvrir": ("ouvre", "ouvres", "ouvre", "ouvrons", "ouvrez", "ouvrent"),
    "offrir": ("offre", "offres", "offre", "offrons", "offrez", "offrent"),
    "voir": ("vois", "vois", "voit", "voyons", "voyez", "voient"),
    "savoir": ("sais", "sais", "sait", "savons", "savez", "savent"),
    "vouloir": ("veux", "veux", "veut", "voulons", "voulez", "veulent"),
    "pouvoir": ("peux", "peux", "peut", "pouvons", "pouvez", "peuvent"),
    "devoir": ("dois", "dois", "doit", "devons", "devez", "doivent"),
    "venir": ("viens", "viens", "vient", "venons", "venez", "viennent"),
    "tenir": ("tiens", "tiens", "tient", "tenons", "tenez", "tiennent"),
    "prendre": ("prends", "prends", "prend", "prenons", "prenez", "prennent"),
    "lire": ("lis", "lis", "lit", "lisons", "lisez", "lisent"),
    "écrire": ("écris", "écris", "écrit", "écrivons", "écrivez", "écrivent"),
    "dire": ("dis", "dis", "dit", "disons", "dites", "disent"),
    "boire": ("bois", "bois", "boit", "buvons", "buvez", "boivent"),
    "croire": ("crois", "crois", "croit", "croyons", "croyez", "croient"),
    "mourir": ("meurs", "meurs", "meurt", "mourons", "mourez", "meurent"),
    "mettre": ("mets", "mets", "met", "mettons", "mettez", "mettent"),
    "vivre": ("vis", "vis", "vit", "vivons", "vivez", "vivent"),
    "suivre": ("suis", "suis", "suit", "suivons", "suivez", "suivent"),
    "naître": ("nais", "nais", "naît", "naissons", "naissez", "naissent"),
    "conduire": ("conduis", "conduis", "conduit", "conduisons",
                 "conduisez", "conduisent"),
    "construire": ("construis", "construis", "construit", "construisons",
                   "construisez", "construisent"),
    "recevoir": ("reçois", "reçois", "reçoit", "recevons", "recevez",
                 "reçoivent"),
    "connaître": ("connais", "connais", "connaît", "connaissons",
                  "connaissez", "connaissent"),
}
_PERSON_ORDER = ("1sg", "2sg", "3sg", "1pl", "2pl", "3pl")

# Verbs whose passé composé uses être (past participle agrees with the subject)
ETRE_COMPOUNDS = {
    "aller": "allé", "venir": "venu", "devenir": "devenu",
    "revenir": "revenu", "arriver": "arrivé", "monter": "monté",
    "descendre": "descendu", "rester": "resté", "tomber": "tombé",
    "partir": "parti", "sortir": "sorti", "entrer": "entré",
    "rentrer": "rentré", "retourner": "retourné", "aller": "allé",
    "naître": "né", "mourir": "mort", "passer": "passé",
}

# French adjectives normally placed before the noun (masculine singular base)
PRENOMINAL_ADJECTIVES = {
    "grand", "petit", "jeune", "vieux", "nouveau", "bon", "mauvais",
    "gros", "joli", "beau", "premier", "dernier", "autre", "même",
    "seul", "propre", "certain", "meilleur", "pire", "prochain",
    "long", "haut", "plein", "vaste", "seul", "public", "français",
}

ADJECTIVE_FORMS = {
    "bon": ("bon", "bonne", "bons", "bonnes"),
    "blanc": ("blanc", "blanche", "blancs", "blanches"),
    "vieux": ("vieux", "vieille", "vieux", "vieilles"),
    "beau": ("beau", "belle", "beaux", "belles"),
    "nouveau": ("nouveau", "nouvelle", "nouveaux", "nouvelles"),
    "faux": ("faux", "fausse", "faux", "fausses"),
    "gros": ("gros", "grosse", "gros", "grosses"),
    "heureux": ("heureux", "heureuse", "heureux", "heureuses"),
    "mauvais": ("mauvais", "mauvaise", "mauvais", "mauvaises"),
    "premier": ("premier", "première", "premiers", "premières"),
    "long": ("long", "longue", "longs", "longues"),
    "vaste": ("vaste", "vaste", "vastes", "vastes"),
    "public": ("public", "publique", "publics", "publiques"),
    "frais": ("frais", "fraîche", "frais", "fraîches"),
    "curieux": ("curieux", "curieuse", "curieux", "curieuses"),
    "amer": ("amer", "amère", "amers", "amères"),
    "mort": ("mort", "morte", "morts", "mortes"),
    "plein": ("plein", "pleine", "pleins", "pleines"),
    "haut": ("haut", "haute", "hauts", "hautes"),
}

# Masculine nouns ending in -e, feminine nouns ending in -on: the ending
# heuristic alone is wrong for them.
GENDER_EXCEPTIONS = {
    "livre": "m", "homme": "m", "système": "m", "problème": "m",
    "groupe": "m", "théâtre": "m", "musée": "m", "lycée": "m",
    "collège": "m", "garçon": "m", "enfant": "m", "journal": "m",
    "sage": "m", "message": "m", "voyage": "m", "usage": "m",
    "genre": "m", "siècle": "m", "terme": "m", "milieu": "m",
    "disque": "m", "morceau": "m", "passage": "m", "langage": "m",
    "fromage": "m", "mariage": "m", "ourage": "m", "nuage": "m",
    "nuit": "f", "fois": "f", "main": "f", "faim": "f", "peur": "f",
    "semaine": "f", "couleur": "f", "valeur": "f", "chanson": "f",
    "boisson": "f", "maison": "f", "raison": "f", "saison": "f",
    "nation": "f", "notion": "f", "version": "f", "question": "f",
    "condition": "f", "attention": "f", "intention": "f", "action": "f",
    "religion": "f", "vocation": "f", "séance": "f", "surface": "f",
}

# Contractions and elisions applied to the assembled French token stream
CONTRACTIONS = {
    ("de", "le"): "du", ("de", "les"): "des",
    ("à", "le"): "au", ("à", "les"): "aux",
    ("ce", "est"): "c'est", ("ce", "sont"): "c'ont",
    ("de", "ce"): "de ce", ("que", "le"): "que le",
}
ELISIONS = {
    "le": "l'", "la": "l'", "de": "d'", "ne": "n'", "je": "j'",
    "me": "m'", "te": "t'", "se": "s'", "que": "qu'", "sa": "s'",
    "ma": "m'", "ta": "t'", "moi": "m'", "ton": "t'",
}
VOWELS = "aeiouyàâéèêëîïôöùûüœæhâê"

UNPLURALISABLE = {"oeil": "yeux"}


def available() -> bool:
    """True when the spaCy English model needed for parsing is installed."""
    return _get_nlp("en") is not None


# ── Morphology ───────────────────────────────────────────────────────

class Subject:
    """Linguistic features of the clause subject (drives agreement)."""

    __slots__ = ("person", "gender", "plural", "lemma", "index")

    def __init__(self, person="3sg", gender="m", plural=False, lemma="", index=-1):
        self.person = person
        self.gender = gender
        self.plural = plural
        self.lemma = lemma
        self.index = index

    def __repr__(self):  # pragma: no cover - debugging aid
        return (f"Subject(person={self.person}, gender={self.gender}, "
                f"plural={self.plural}, lemma={self.lemma!r})")


def fr_gender(word: str) -> str:
    """Guess the gender of a French noun from its ending."""
    low = (word or "").lower().strip()
    if low in GENDER_EXCEPTIONS:
        return GENDER_EXCEPTIONS[low]
    if low.endswith(("s", "x")) and len(low) > 3 and not low.endswith(("ss",)):
        low = low[:-1]
    if low in GENDER_EXCEPTIONS:
        return GENDER_EXCEPTIONS[low]
    # feminine first: -son/-tion would otherwise match the masculine -on
    if low.endswith(("aison", "ison", "tion", "sion", "son", "onne",
                      "ure", "ence", "ance", "ette", "ie", "ée", "ière",
                      "ique", "ale", "ole", "té", "esse", "trice",
                      "aille", "euse")):
        return "f"
    if low.endswith(("age", "ment", "eur", "eau", "ien", "isme", "oir",
                     "é", "in", "an", "ème")):
        return "m"
    if low.endswith("e") and not low.endswith("ème"):
        return "f"
    return "m"


def pluralize(word: str) -> str:
    low = (word or "").lower()
    if low in UNPLURALISABLE:
        return UNPLURALISABLE[low]
    if low.endswith(("s", "x", "z")):
        return word
    if low.endswith(("au", "eu", "eau")):
        return word + "x"
    if low.endswith("al"):
        return word + "s"
    return word + "s"


def singularize(word: str) -> str:
    low = (word or "").lower()
    if low.endswith("aux") and len(low) > 4:
        return word[:-3] + "al"
    if low.endswith("x") and not low.endswith(("eux", "oux")):
        return word[:-1]
    if low.endswith("s") and not low.endswith("ss"):
        return word[:-1]
    return word


def feminine_form(word: str) -> str:
    low = (word or "").lower()
    if low.endswith("eux") and not low.endswith("ieux"):
        return word[:-3] + "euse"
    if low.endswith("eur"):
        return word[:-3] + "euse"
    if low.endswith("er"):
        return word[:-2] + "ère"
    if low.endswith("el"):
        return word[:-2] + "elle"
    if low.endswith("en"):
        return word[:-2] + "enne"
    if low.endswith("on"):
        return word[:-2] + "onne"
    if low.endswith("et"):
        return word[:-2] + "ette"
    if low.endswith("c"):
        return word[:-1] + "que"
    if low.endswith("g"):
        return word + "ue"
    if low.endswith("e"):
        return word
    return word + "e"


def agree_adjective(word: str, gender: str, plural: bool) -> str:
    """Gender/number agreement of a French adjective."""
    low = (word or "").lower()
    if low in ADJECTIVE_FORMS:
        m, f, mp, fp = ADJECTIVE_FORMS[low]
        table = {"ms": m, "fs": f, "mp": mp, "fp": fp}
        key = ("m" if gender == "m" else "f") + ("p" if plural else "s")
        return table.get(key, word)
    # the dictionary may already store a plural form
    base = low[:-1] if (low.endswith("s") and not low.endswith("ss")) else low
    form = base if gender == "m" else feminine_form(base)
    if plural and not form.endswith(("s", "x")):
        form += "s"
    return form


def is_prenominal(word: str) -> bool:
    low = (word or "").lower()
    if low in PRENOMINAL_ADJECTIVES:
        return True
    base = low
    for candidate in PRENOMINAL_ADJECTIVES:
        if base.startswith(candidate) and len(base) - len(candidate) <= 2:
            return True
    return False


def determiner_for(en_det: str, gender: str, plural: bool,
                   next_word: str = "") -> str:
    """French determiner for an English determiner, matched to gender/number."""
    key = (en_det or "").lower()
    forms = DETERMINER_FR.get(key)
    if not forms:
        return None
    if plural:
        det = forms[2]
    elif gender == "f":
        det = forms[1]
    else:
        det = forms[0]
    # elision before a vowel: le arbre → l'arbre
    if next_word and next_word[0] in VOWELS and det in ("le", "la", "les", "ce"):
        det = "l'"
        if key in ("this", "that") and gender == "f":
            det = "cette"
    return det


def verb_infinitive(en_word: str, penn: str = "") -> str:
    """French infinitive for an English verb token."""
    low = (en_word or "").lower()
    if not low:
        return ""
    lemma = eng._lemmatize(low, penn or "VB")
    for key in (low, lemma):
        if key in VERB_CANONICAL:
            return VERB_CANONICAL[key]
    entries = eng._lookup_with_lemma(low, penn) if penn else []
    if entries:
        return entries[0]["target"]
    if lemma != low:
        entries = eng._lookup_with_lemma(lemma, penn or "VB")
        if entries:
            return entries[0]["target"]
    entries = dictionary.lookup(low)
    if entries:
        return entries[0]["target"]
    return ""


def conjugate_present(fr_infinitive: str, person: str) -> str:
    """French présent indicatif; returns input unchanged if not an infinitive."""
    low = (fr_infinitive or "").lower()
    if not low:
        return fr_infinitive
    if low in PRESENT_IRREGULAR:
        try:
            return PRESENT_IRREGULAR[low][_PERSON_ORDER.index(person)]
        except ValueError:
            return fr_infinitive
    if low.endswith("er"):
        stem = low[:-2]
        if stem.endswith("g"):
            return {"1sg": stem + "e", "2sg": stem + "es", "3sg": stem + "e",
                    "1pl": stem + "eons", "2pl": stem + "ez",
                    "3pl": stem + "ent"}.get(person, fr_infinitive)
        if stem.endswith("c"):
            stem = stem[:-1] + "ç"
        return {"1sg": stem + "e", "2sg": stem + "es", "3sg": stem + "e",
                "1pl": stem + "ons", "2pl": stem + "ez",
                "3pl": stem + "ent"}.get(person, fr_infinitive)
    if low.endswith("ir"):
        stem = low[:-2]
        return {"1sg": stem + "is", "2sg": stem + "is", "3sg": stem + "it",
                "1pl": stem + "issons", "2pl": stem + "issez",
                "3pl": stem + "issent"}.get(person, fr_infinitive)
    if low.endswith("re"):
        stem = low[:-2]
        return {"1sg": stem + "s", "2sg": stem + "s", "3sg": stem,
                "1pl": stem + "ons", "2pl": stem + "ez",
                "3pl": stem + "ent"}.get(person, fr_infinitive)
    return fr_infinitive


def tense_form(fr_infinitive: str, person: str, tense: str) -> str:
    """Futur simple or conditionnel present of a French infinitive."""
    low = (fr_infinitive or "").lower()
    if not low:
        return fr_infinitive
    if low in FUTURE_STEMS:
        stem = FUTURE_STEMS[low]
    elif low.endswith("re") and not low.endswith("oire"):
        stem = low[:-2]
    else:
        # -er and -ir verbs keep the infinitive (aimer → aimerai)
        stem = low
    endings = FUTURE_ENDINGS if tense == FUTURE_TENSE else CONDITIONAL_ENDINGS
    return stem + endings.get(person, "")


def etre_present(person: str, plural_hint: bool = False) -> str:
    return PRESENT_IRREGULAR["être"][_PERSON_ORDER.index(person)]


def avoir_present(person: str) -> str:
    return PRESENT_IRREGULAR["avoir"][_PERSON_ORDER.index(person)]


# French past participles that the regular endings get wrong
PARTICIPLE_IRREGULAR = {
    "prendre": "pris", "boire": "bu", "vouloir": "voulu", "pouvoir": "pu",
    "devoir": "dû", "savoir": "su", "voir": "vu", "croire": "cru",
    "dire": "dit", "faire": "fait", "mettre": "mis", "tenir": "tenu",
    "lire": "lu", "écrire": "écrit", "vivre": "vécu", "naître": "né",
    "venir": "venu", "plevoir": "plu", "suivre": "suivi",
    "poursuivre": "poursuivi", "recevoir": "reçu", "connaître": "connu",
    "paraître": "paru", "traître": "trahi", "circonscrire": "circonscrit",
}


def past_participle(fr_infinitive: str) -> str:
    """French past participle for a French infinitive."""
    low = (fr_infinitive or "").lower()
    if low in ETRE_COMPOUNDS:
        return ETRE_COMPOUNDS[low]
    if low in PARTICIPLE_IRREGULAR:
        return PARTICIPLE_IRREGULAR[low]
    lemma = _english_lemma_for_fr(low)
    if lemma and lemma in eng.IRREGULAR_PAST_PARTICIPLES:
        return eng.IRREGULAR_PAST_PARTICIPLES[lemma]
    if low.endswith("er"):
        return low[:-2] + "é"
    if low.endswith("oire"):        # boire → bu, apercevoir → aperçu
        return low[:-4] + "u"
    if low.endswith("re"):
        return low[:-2] + "u"
    if low.endswith("ir"):
        return low[:-2] + "i"
    return low


_FR_TO_EN = None


def _english_lemma_for_fr(fr_infinitive: str) -> str:
    """Reverse lookup EN verb lemma for a French infinitive (lazy, cached)."""
    global _FR_TO_EN
    if _FR_TO_EN is None:
        _FR_TO_EN = {}
        for en, fr in VERB_CANONICAL.items():
            _FR_TO_EN.setdefault(fr, en)
    return _FR_TO_EN.get((fr_infinitive or "").lower(), "")


def agree_past_participle(pp: str, gender: str, plural: bool) -> str:
    """Agreement of a past participle (gender first, then plural)."""
    low = (pp or "").lower()
    if not low:
        return pp
    if gender == "f":
        if low.endswith("eux") and not low.endswith("ieux"):
            low = low[:-3] + "euse"
        elif low.endswith("en"):
            low = low[:-2] + "enne"
        elif not low.endswith("e"):
            low += "e"
    if plural and not low.endswith("s"):
        low += "s"
    return low


def past_compound(en_verb: str, subject: Subject, penn: str = "") -> str:
    """Passé composé for an English past-tense verb token."""
    inf = verb_infinitive(en_verb, penn or "VBD") or (en_verb or "").lower()
    pp = past_participle(inf)
    if inf in ETRE_COMPOUNDS:
        aux = etre_present(subject.person)
        return f"{aux} {agree_past_participle(pp, subject.gender, subject.plural)}"
    return f"{avoir_present(subject.person)} {pp}"


def negate(verb_phrase: str) -> str:
    """Wrap a verb in ne…pas with elision (ne aime → n'aime)."""
    parts = verb_phrase.split(" ", 1)
    head = parts[0]
    rest = parts[1] if len(parts) > 1 else ""
    if head[:1] in VOWELS:
        head = "n'" + head
    else:
        head = "ne " + head
    out = f"{head} pas"
    if rest:
        out += " " + rest
    return out


# ── Lexical lookup ───────────────────────────────────────────────────

def lookup_word(word: str, penn: str = "", upos: str = "") -> Tuple[str, bool]:
    """Translate a single content word. Returns (french, found)."""
    if not word:
        return "", False
    if upos == "PUNCT" or (len(word) <= 1 and not word.isalpha()):
        return word, False
    low = word.lower()
    if low in PRONOUN_FR:
        return PRONOUN_FR[low][0], True
    if upos == "DET" and low in DETERMINER_FR:
        return determiner_for(low, "m", False) or word, True
    entries = eng._lookup_with_lemma(word, penn)
    if entries:
        return entries[0]["target"], True
    return word, False


def lookup_phrase(words: List[str]) -> Optional[Tuple[str, int]]:
    """Multi-word expression lookup: returns (french, word_count)."""
    for length in (3, 2):
        if len(words) >= length:
            hit = dictionary.lookup_phrase(tuple(w.lower() for w in words[:length]))
            if hit:
                return hit["target"], length
    return None


# ── Generation context ───────────────────────────────────────────────

class Context:
    """Per-sentence generation state (token-indexed, no positional cursors)."""

    def __init__(self, tokens):
        self.tokens = tokens
        self.count = len(tokens)
        self.fr = [""] * self.count
        self.role = [""] * self.count
        self.subject = Subject()
        self.pending_negation = False
        self.pending_partitive = False
        self.existential = False
        self.notes: List[str] = []

    def mark(self, index: int, french: str, role: str) -> None:
        if 0 <= index < self.count:
            self.fr[index] = french
            self.role[index] = role

    def token(self, index: int):
        if 0 <= index < self.count:
            return self.tokens[index]
        return None

    def penn(self, index: int) -> str:
        token = self.token(index)
        return token.tag_ if token is not None else ""


# ── Tree helpers ─────────────────────────────────────────────────────

def is_leaf(node) -> bool:
    return not isinstance(node, Tree)


def label_of(node) -> str:
    return node.label() if isinstance(node, Tree) else ""


def children_of(node) -> List:
    return list(node) if isinstance(node, Tree) else []


def leaf_index(leaf) -> int:
    """Source token index carried by a tree leaf."""
    return leaf[2] if len(leaf) > 2 else -1


def leaf_upos(leaf) -> str:
    return leaf[1] if len(leaf) > 1 else ""


def resolve_subject(ctx: Context) -> Subject:
    """Find the clause subject and its agreement features via spaCy deps."""
    root = None
    for token in ctx.tokens:
        if token.dep_ == "ROOT":
            root = token
            break
    if root is None:
        for token in ctx.tokens:
            if token.dep_ in ("nsubj", "nsubjpass", "expl", "ROOT"):
                root = token
                break

    subject_token = None
    if root is not None:
        for child in root.children:
            if child.dep_ in ("nsubj", "nsubjpass", "expl"):
                subject_token = child
                break
    if subject_token is None:
        for token in ctx.tokens:
            if token.text.lower() == "there":
                subject_token = token
                break
    if subject_token is None:
        for token in ctx.tokens:
            if token.pos_ == "PRON" and token.i < (root.i if root is not None else 0):
                subject_token = token
                break
    if subject_token is None:
        for token in ctx.tokens:
            if token.pos_ in ("NOUN", "PROPN"):
                subject_token = token
                break
    if subject_token is None:
        return Subject()

    word = subject_token.text
    low = word.lower()
    index = subject_token.i
    if low == "there":
        return Subject("3sg", "m", False, "there", index)
    if low in PRONOUN_FR:
        _, person, gender, plural = PRONOUN_FR[low]
        return Subject(person, gender, plural, low, index)

    # noun subject: number from tag, gender from the French translation
    plural = subject_token.tag_ in ("NNS", "NNPS")
    fr_word, found = lookup_word(word, subject_token.tag_, subject_token.pos_)
    gender = fr_gender(fr_word) if found else "m"
    person = "3pl" if plural else "3sg"
    return Subject(person, gender, plural, low, index)


# ── Noun phrase ──────────────────────────────────────────────────────

def gen_np(node, ctx: Context, article: bool = True,
           det_override: Optional[str] = None,
           superlative: Optional[List[str]] = None) -> List[str]:
    """Assemble a French noun phrase: determiner, adjectives, head noun."""
    items = []
    for leaf in node.leaves():
        items.append((leaf_index(leaf), leaf[0], leaf_upos(leaf)))
    if not items:
        return []

    out: List[str] = []

    # multi-word expression covering the whole phrase
    hit = lookup_phrase([w for _, w, _ in items])
    if hit and hit[1] == len(items):
        target = hit[0]
        for index, _, _ in items:
            ctx.mark(index, target, "phrase")
        return [target]

    # after a negated verb the direct object takes de/du/de la/des
    partitive = ctx.pending_partitive
    ctx.pending_partitive = False

    dets = [it for it in items if it[2] == "DET"]
    nums = [it for it in items if it[2] == "NUM" or it[1].lower() in NUMERAL_FR]
    adjs = [it for it in items if it[2] == "ADJ"]
    nouns = [it for it in items if it[2] in ("NOUN", "PROPN")]
    prons = [it for it in items if it[2] == "PRON"]

    # bare pronoun: "il", "elle", "nous"…
    if prons and not nouns and not dets and len(items) == len(prons):
        index, word, _ = prons[0]
        french, found = lookup_word(word, ctx.penn(index), "PRON")
        ctx.mark(index, french, "pronoun")
        for i2, w2, u2 in items:
            if i2 != index:
                ctx.mark(i2, w2, "other")
        return [french]

    if not nouns:
        # no head noun: translate what is there, determiners included
        for index, word, upos in items:
            french, found = lookup_word(word, ctx.penn(index), upos)
            ctx.mark(index, french, "pronoun" if upos == "PRON" else
                     ("determiner" if upos == "DET" else
                      ("number" if upos == "NUM" else
                       ("adjective" if upos == "ADJ" else "word"))))
            out.append(french)
        return out

    head_index, head_word, head_upos = nouns[-1]
    head_penn = ctx.penn(head_index)
    plural = head_penn in ("NNS", "NNPS")
    proper = head_upos == "PROPN"

    french_head, found = lookup_word(head_word, head_penn, head_upos)
    base_head = singularize(french_head) if plural else french_head
    if plural and found:
        french_head = pluralize(french_head)
    gender = fr_gender(base_head) if found else "m"

    # ── adjectives: agree with the head, place before or after it ──
    prenominal: List[str] = []
    postnominal: List[str] = []
    for index, word, upos in adjs:
        french, adj_found = lookup_word(word, ctx.penn(index), upos)
        if not adj_found:
            ctx.mark(index, word, "other")
            continue
        agreed = agree_adjective(french, gender, plural)
        ctx.mark(index, agreed, "adjective")
        if is_prenominal(french):
            prenominal.append(agreed)
        else:
            postnominal.append(agreed)

    # ── determiner ──
    determinant = det_override
    det_index = -1
    det_word = ""
    inserted_article = False
    if dets:
        det_index, det_word, _ = dets[0]
        if determinant is None:
            following = prenominal[0] if prenominal else french_head
            determinant = determiner_for(det_word, gender, plural, following)
        ctx.mark(det_index, determinant or "", "determiner")
    elif determinant is None and article and not nums and not proper:
        # English dropped the article ("cats") — French needs one
        determinant = "les" if plural else ("la" if gender == "f" else "le")
        inserted_article = True
    if partitive and (det_word in ("a", "an", "one", "some", "any")
                   or (inserted_article and not plural)):
        # after ne…pas an indefinite article is dropped: "ne boit pas le café"
        # → "ne boit pas de café"; a bare plural keeps "les livres"
        determinant = "des" if plural else "de"
    if determinant:
        out.append(determinant)

    # ── numerals ──
    for index, word, upos in nums:
        french = NUMERAL_FR.get(word.lower())
        if french is None:
            french, found = lookup_word(word, ctx.penn(index), upos or "NUM")
        ctx.mark(index, french, "number")
        out.append(french)

    out.extend(prenominal)
    out.append(french_head)
    ctx.mark(head_index, french_head, "noun")

    if superlative is not None:
        # "the most expensive wine" → le vin le plus cher
        inner = determiner_for("the", gender, plural, postnominal[0]
                               if postnominal else french_head)
        out.extend([inner, "plus"])
        out.extend(superlative)

    out.extend(postnominal)

    # remaining modifiers keep their order
    for index, word, upos in items:
        if ctx.role[index]:
            continue
        french, found = lookup_word(word, ctx.penn(index), upos)
        ctx.mark(index, french,
                 "noun" if upos in ("NOUN", "PROPN") else "other")
        out.append(french)

    return out


# ── Prepositional phrase ─────────────────────────────────────────────

def gen_pp(node, ctx: Context) -> List[str]:
    out: List[str] = []
    for child in children_of(node):
        if is_leaf(child):
            index = leaf_index(child)
            word = child[0]
            low = word.lower()
            french, found = lookup_word(word, ctx.penn(index), leaf_upos(child))
            if not found and low in PREPOSITIONS_FR:
                french = PREPOSITIONS_FR[low]
                found = True
            ctx.mark(index, french,
                     "preposition" if found else "other")
            out.append(french)
        else:
            label = label_of(child)
            if label == "NP":
                out.extend(gen_np(child, ctx))
            else:
                out.extend(generate(child, ctx))
    return out


# ── Adjective / adverb phrases ───────────────────────────────────────

def gen_adjp(node, ctx: Context, agree_with_subject: bool = False) -> List[str]:
    gender = ctx.subject.gender if agree_with_subject else "m"
    plural = ctx.subject.plural if agree_with_subject else False
    out: List[str] = []
    adverbs: List[str] = []
    for leaf in node.leaves():
        index = leaf_index(leaf)
        word = leaf[0]
        upos = leaf_upos(leaf)
        french, found = lookup_word(word, ctx.penn(index), upos)
        if upos == "ADV" or ctx.penn(index).startswith("RB"):
            ctx.mark(index, french, "adverb")
            adverbs.append(french)
            continue
        if found:
            french = agree_adjective(french, gender, plural)
        ctx.mark(index, french, "adjective")
        out.append(french)
    return adverbs + out


def gen_advp(node, ctx: Context) -> List[str]:
    out: List[str] = []
    for leaf in node.leaves():
        index = leaf_index(leaf)
        word = leaf[0]
        french, found = lookup_word(word, ctx.penn(index), leaf_upos(leaf))
        ctx.mark(index, french, "adverb" if found else "other")
        out.append(french)
    return out


# ── Verb phrase ──────────────────────────────────────────────────────

def gen_vp(node, ctx: Context, negation: Optional[bool] = None) -> List[str]:
    """Generate a verb phrase; `negation` overrides pending do-support state."""
    children = children_of(node)
    out: List[str] = []
    negate_flag = ctx.pending_negation if negation is None else negation
    ctx.pending_negation = False

    finite = None  # (index, word, upos, penn)
    for child in children:
        if is_leaf(child) and leaf_upos(child) in ("AUX", "VERB"):
            finite = (leaf_index(child), child[0], leaf_upos(child),
                      ctx.penn(leaf_index(child)))
            break
    if finite is None:
        # no verb head: pass every child through
        for child in children:
            out.extend(generate(child, ctx))
        return out

    index, word, upos, penn = finite
    low = word.lower()

    # ── do-support: "does not like" → the real verb follows ──
    if low in DO_FORMS:
        ctx.mark(index, "", "auxiliary")
        for child in children:
            if is_leaf(child):
                ci = leaf_index(child)
                cl = child[0].lower()
                if cl in NEG_WORDS or leaf_upos(child) == "PART":
                    ctx.mark(ci, "", "negation")
                    negate_flag = True
        ctx.pending_negation = negate_flag
        # "did not" may keep the main verb in the same VP
        rest = []
        for child in children:
            if is_leaf(child):
                ci = leaf_index(child)
                if ci == index or ctx.role[ci] == "negation":
                    continue
                if leaf_upos(child) == "VERB":
                    form = gen_english_verb(child, ctx, negate_flag)
                    out.append(form)
                    negate_flag = False
                    ctx.pending_negation = False
                    continue
                french, found = lookup_word(child[0], ctx.penn(ci), leaf_upos(child))
                ctx.mark(ci, french, "word" if found else "other")
                rest.append(french)
        out.extend(rest)
        out.extend(gen_vp_objects(children, ctx))
        return out

    # ── modal: "can read" → peut lire; "will go" → ira ──
    if low in MODALS:
        person = ctx.subject.person
        main_verb = None  # the infinitive governed by will/would
        for child in children:
            if is_leaf(child) and leaf_upos(child) == "VERB" \
                    and ctx.penn(leaf_index(child)) in ("VB", "VBP", "VBZ"):
                main_verb = child
                break
        if low in ("will", "would"):
            tense = FUTURE_TENSE if low == "will" else CONDITIONAL_TENSE
            if main_verb is not None:
                infinitive = (verb_infinitive(main_verb[0], "VB")
                              or main_verb[0].lower())
                form = tense_form(infinitive, person, tense)
                ctx.mark(leaf_index(main_verb), "", "verb")
                if negate_flag:
                    ctx.pending_partitive = True
                ctx.mark(index, negate(form) if negate_flag else form, "verb")
            else:
                form = tense_form("aller", person, tense)
                ctx.mark(index, form, "verb")
            out.append(ctx.fr[index])
        else:
            fr_verb, tense = MODAL_SPECS.get(low, ("", "present"))
            if tense == "present":
                form = conjugate_present(fr_verb, person)
            else:
                form = tense_form(fr_verb, person, CONDITIONAL_TENSE)
            ctx.mark(index, form, "verb")
            out.append(form)
            out.extend(gen_vp_modal_infinitive(children, ctx, index))
        out.extend(gen_vp_rest(children, ctx, index))
        out.extend(gen_vp_objects(children, ctx))
        return out

    # ── present perfect: "has become" → a devenu (not a passive) ──
    if low in ("has", "have", "had"):
        perfect = next((leaf_index(c) for c in children
                        if is_leaf(c)
                        and ctx.penn(leaf_index(c)) == "VBN"), None)
        if perfect is not None:
            token = ctx.token(perfect)
            infinitive = verb_infinitive(token.text, "VBN")
            pp = past_participle(infinitive) if infinitive else token.text.lower()
            aux = "avait" if low == "had" else avoir_present(ctx.subject.person)
            body = f"{aux} {pp}"
            ctx.mark(index, negate(body) if negate_flag else body, "verb")
            ctx.mark(perfect, "", "verb")
            out = [ctx.fr[index]]
            out.extend(gen_vp_rest(children, ctx, index, skip={perfect}))
            out.extend(gen_vp_objects(children, ctx))
            return out

    # ── be: copula, progressive, passive, existential ──
    if low in BE_FORMS or (ctx.penn(index) in BE_TAGS and
                           verb_infinitive(word, ctx.penn(index)) == "être"):
        return gen_vp_be(children, ctx, finite, negate_flag)

    # ── ordinary verb: present or passé composé ──
    form = gen_english_verb_at(finite, ctx, negate_flag)
    ctx.mark(index, form, "verb")
    out.append(form)
    out.extend(gen_vp_rest(children, ctx, index))
    out.extend(gen_vp_objects(children, ctx))
    return out


def gen_english_verb_at(finite, ctx: Context, negate_flag: bool) -> str:
    index, word, upos, penn = finite
    if penn == "VBD":
        form = past_compound(word, ctx.subject, penn)
    else:
        infinitive = verb_infinitive(word, penn)
        if not infinitive:
            infinitive = word.lower()
        form = conjugate_present(infinitive, ctx.subject.person)
    if negate_flag:
        # a following direct object switches to de/du/de la/des
        ctx.pending_partitive = True
    return negate(form) if negate_flag else form


def gen_english_verb(leaf, ctx: Context, negate_flag: bool) -> str:
    index = leaf_index(leaf)
    finite = (index, leaf[0], leaf_upos(leaf), ctx.penn(index))
    form = gen_english_verb_at(finite, ctx, negate_flag)
    ctx.mark(index, form, "verb")
    return form


def gen_vp_be(children, ctx: Context, finite, negate_flag: bool) -> List[str]:
    """être: il y a / en train de / passive / copula."""
    index, word, upos, penn = finite
    low = word.lower()
    is_past = penn == "VBD" or low in ("was", "were")

    # existential "there is/are" → il y a
    if ctx.subject.lemma == "there":
        ctx.mark(index, "avait" if is_past else "a", "verb")
        out = [ctx.fr[index]]
        out.extend(gen_vp_rest(children, ctx, index))
        out.extend(gen_vp_objects(children, ctx))
        return out

    participle = next((leaf_index(c) for c in children
                       if is_leaf(c) and ctx.penn(leaf_index(c)) == "VBG"), None)
    passive = next((leaf_index(c) for c in children
                    if is_leaf(c) and ctx.penn(leaf_index(c)) == "VBN"), None)

    if participle is not None:
        token = ctx.token(participle)
        infinitive = verb_infinitive(token.text, "VB") or token.text.lower()
        finite_form = (PRESENT_IRREGULAR["être"][2] if is_past
                       else etre_present(ctx.subject.person))
        if is_past:
            # "was reading" → était en train de lire
            finite_form = "était"
        body = f"{finite_form} en train de {infinitive}"
        ctx.mark(index, negate(body) if negate_flag else body, "verb")
        ctx.mark(participle, "", "verb")
        out = [ctx.fr[index]]
        out.extend(gen_vp_rest(children, ctx, index, skip={participle}))
        out.extend(gen_vp_objects(children, ctx))
        return out

    if passive is not None:
        token = ctx.token(passive)
        infinitive = verb_infinitive(token.text, "VBN")
        pp = past_participle(infinitive) if infinitive else token.text.lower()
        # an explicit agent ("par …") reads better in passé composé: a été …
        has_agent = any(
            not is_leaf(c) and label_of(c) == "PP"
            and any(l[0].lower() == "by" for l in c.leaves())
            for c in children
        )
        if has_agent:
            finite_form = "a été"
        else:
            finite_form = ("était" if is_past
                           else etre_present(ctx.subject.person))
        body = f"{finite_form} {pp}"
        ctx.mark(index, negate(body) if negate_flag else body, "verb")
        ctx.mark(passive, "", "verb")
        out = [ctx.fr[index]]
        out.extend(gen_vp_rest(children, ctx, index, skip={passive}))
        out.extend(gen_vp_objects(children, ctx))
        return out

    finite_form = etre_present(ctx.subject.person, ctx.subject.plural)
    if is_past:
        if ctx.subject.person in ("1sg",):
            finite_form = "étais"
        elif ctx.subject.person in ("1pl", "2pl"):
            finite_form = "étions" if ctx.subject.person == "1pl" else "étiez"
        elif ctx.subject.plural:
            finite_form = "étaient"
        else:
            finite_form = "était"
    body = negate(finite_form) if negate_flag else finite_form
    ctx.mark(index, body, "verb")
    out = [body]
    out.extend(gen_vp_rest(children, ctx, index))
    out.extend(gen_vp_objects(children, ctx))
    return out


def gen_vp_modal_infinitive(children, ctx: Context, finite_index: int) -> List[str]:
    """After a modal: the bare verb keeps its infinitive form."""
    out: List[str] = []
    for child in children:
        if not is_leaf(child):
            continue
        index = leaf_index(child)
        if index == finite_index or ctx.role[index]:
            continue
        # an infinitive after a modal is tagged VERB or AUX ("can be read")
        if leaf_upos(child) in ("AUX", "VERB") \
                and ctx.penn(index) in ("VB", "VBP", "VBZ", "VBN"):
            if ctx.penn(index) == "VBN":
                # passive under a modal: "can be read" → peut être lu
                infinitive = verb_infinitive(child[0], "VBN")
                form = (past_participle(infinitive) if infinitive
                        else child[0].lower())
                form = agree_past_participle(form, ctx.subject.gender,
                                             ctx.subject.plural)
            else:
                infinitive = verb_infinitive(child[0], "VB") or child[0].lower()
                form = infinitive
            ctx.mark(index, form, "verb")
            out.append(form)
    return out


def gen_vp_rest(children, ctx: Context, finite_index: int,
                skip: Optional[set] = None) -> List[str]:
    """Bare leaves after the verb: negation, adverbs, other words."""
    skip = skip or set()
    out: List[str] = []
    adverbs: List[str] = []
    for child in children:
        if not is_leaf(child):
            continue
        index = leaf_index(child)
        if index == finite_index or index in skip or ctx.role[index]:
            continue
        word = child[0]
        low = word.lower()
        upos = leaf_upos(child)
        if low in NEG_WORDS or upos == "PART":
            ctx.mark(index, "", "negation")
            continue
        french, found = lookup_word(word, ctx.penn(index), upos)
        ctx.mark(index, french, "adverb" if (upos == "ADV" or
                                             ctx.penn(index).startswith("RB"))
                 else ("word" if found else "other"))
        adverbs.append(french)
    out.extend(adverbs)
    return out


def gen_vp_objects(children, ctx: Context) -> List[str]:
    """Subtree complements of the VP: objects, PPs, adjective phrases."""
    out: List[str] = []
    for child in children_of_object(children):
        out.extend(generate(child, ctx))
    return out


def children_of_object(children):
    for child in children:
        if not is_leaf(child):
            yield child


def gen_clause(node, ctx: Context) -> List[str]:
    out: List[str] = []
    for child in children_of(node):
        label = label_of(child)
        if label == "NP":
            leaves = [l[0].lower() for l in child.leaves()]
            if leaves and leaves[0] == "there":
                # existential subject: "there is a book" → "il y a un livre"
                for leaf in child.leaves():
                    ctx.mark(leaf_index(leaf), "", "existential")
                out.extend(["il", "y"])
            else:
                out.extend(gen_np(child, ctx, article=True))
        elif label == "VP":
            out.extend(gen_vp(child, ctx))
        else:
            out.extend(generate(child, ctx))
    return out


def generate(node, ctx: Context) -> List[str]:
    """Dispatch on the node label."""
    if is_leaf(node):
        return gen_leaf(node, ctx)
    label = label_of(node)
    if label == "NP":
        return gen_np(node, ctx)
    if label == "VP":
        return gen_vp(node, ctx)
    if label == "PP":
        return gen_pp(node, ctx)
    if label == "ADJP":
        return gen_adjp(node, ctx, agree_with_subject=True)
    if label == "ADVP":
        return gen_advp(node, ctx)
    if label == "CLAUSE":
        return gen_clause(node, ctx)
    return gen_sequence(children_of(node), ctx)


def gen_leaf(node, ctx: Context) -> List[str]:
    index = leaf_index(node)
    if index < 0:
        return []
    if ctx.role[index]:
        return []
    word = node[0]
    upos = leaf_upos(node)
    penn = ctx.penn(index)
    if upos == "PUNCT" or (len(word) <= 1 and not word.isalpha()):
        ctx.mark(index, word, "punctuation")
        return [word]
    low = word.lower()
    if low in NEG_WORDS or upos == "PART":
        ctx.mark(index, "", "negation")
        ctx.pending_negation = True
        return []
    if low in CONJUNCTIONS_FR:
        ctx.mark(index, CONJUNCTIONS_FR[low], "conjunction")
        return [CONJUNCTIONS_FR[low]]
    if upos == "DET":
        determiner = determiner_for(low, ctx.subject.gender, ctx.subject.plural)
        if determiner is None:
            determiner, _ = lookup_word(word, penn, upos)
        ctx.mark(index, determiner, "determiner")
        return [determiner]
    if upos == "NUM":
        french = NUMERAL_FR.get(low)
        if french is None:
            french, _ = lookup_word(word, penn, upos)
        ctx.mark(index, french, "number")
        return [french]
    french, found = lookup_word(word, penn, upos)
    ctx.mark(index, french,
             "pronoun" if upos == "PRON" else ("word" if found else "other"))
    return [french]


def gen_sequence(children: List, ctx: Context) -> List[str]:
    """Sequence of constituents, with phrase-level French constructions."""
    out: List[str] = []
    position = 0
    while position < len(children):
        child = children[position]

        # "one of the most widely consumed beverages"
        if is_leaf(child) and child[0].lower() == "one":
            built = gen_one_of_the(children, position, ctx)
            if built is not None:
                words, consumed = built
                out.extend(words)
                position += consumed
                continue

        # "the most expensive wine"
        if (is_leaf(child) and leaf_upos(child) == "DET") or \
                label_of(child) == "ADVP":
            built = gen_superlative(children, position, ctx)
            if built is not None:
                words, consumed = built
                out.extend(words)
                position += consumed
                continue

        if label_of(child) == "VP" and ctx.pending_negation:
            out.extend(gen_vp(child, ctx, negation=True))
            position += 1
            continue

        out.extend(generate(child, ctx))
        position += 1
    return out


def gen_one_of_the(children: List, position: int,
                   ctx: Context) -> Optional[Tuple[List[str], int]]:
    """one of the most [ADV] PART NP → l'un(e) des NP les plus [ADV] PART.

    Returns (french_tokens, children_consumed) or None when the pattern
    does not match (nothing is written to the context in that case).
    """
    cursor = position
    consumed_indices: List[int] = []

    def take(expected: Optional[str] = None) -> Optional[str]:
        nonlocal cursor
        if cursor >= len(children):
            return None
        child = children[cursor]
        if not is_leaf(child):
            return None
        if expected and child[0].lower() != expected:
            return None
        consumed_indices.append(leaf_index(child))
        cursor += 1
        return child[0]

    if take("one") is None or take("of") is None or take("the") is None:
        return None

    adverbs: List[str] = []
    modifiers: List[str] = []
    noun_node = None

    while cursor < len(children):
        child = children[cursor]
        label = label_of(child)
        if label == "ADVP":
            for leaf in child.leaves():
                index = leaf_index(leaf)
                if leaf[0].lower() == "most":
                    ctx.mark(index, "", "adverb")
                    continue
                french, _ = lookup_word(leaf[0], ctx.penn(index), leaf_upos(leaf))
                ctx.mark(index, french, "adverb")
                adverbs.append(french)
            cursor += 1
            continue
        if label == "VP":
            for sub in children_of(child):
                if is_leaf(sub):
                    index = leaf_index(sub)
                    if ctx.role[index]:
                        continue
                    if leaf_upos(sub) == "VERB":
                        infinitive = verb_infinitive(sub[0], ctx.penn(index))
                        modifiers.append(past_participle(infinitive)
                                         if infinitive else sub[0].lower())
                        ctx.mark(index, modifiers[-1], "verb")
                        consumed_indices.append(index)
                        continue
                    french, found = lookup_word(sub[0], ctx.penn(index),
                                                leaf_upos(sub))
                    ctx.mark(index, french, "word" if found else "other")
                    modifiers.append(french)
                    consumed_indices.append(index)
                elif label_of(sub) == "NP":
                    noun_node = sub
            cursor += 1
            break
        if label == "NP":
            noun_node = child
            cursor += 1
            break
        break

    if noun_node is None:
        return None

    consumed = cursor - position

    for index in consumed_indices:
        if not ctx.role[index]:
            ctx.role[index] = "other"

    noun_words = gen_np(noun_node, ctx, article=False)
    head = noun_words[-1] if noun_words else ""
    gender = fr_gender(singularize(head))
    plural = (head.lower().endswith("s")
              and not head.lower().endswith(("ss", "ais")))
    modifiers = [agree_past_participle(m, gender, plural) for m in modifiers]

    return (["l'une" if gender == "f" else "l'un", "des"]
            + noun_words + ["les", "plus"] + adverbs + modifiers, consumed)


def gen_superlative(children: List, position: int,
                    ctx: Context) -> Optional[Tuple[List[str], int]]:
    """[the] most [ADV] NP → le N le plus [ADV] adj.

    Returns (french_tokens, children_consumed) or None when it does not match.
    """
    cursor = position
    start = position
    determiner = None
    if is_leaf(children[cursor]) and leaf_upos(children[cursor]) == "DET":
        determiner = children[cursor][0].lower()
        ctx.mark(leaf_index(children[cursor]), "", "determiner")
        cursor += 1
    if cursor >= len(children) or label_of(children[cursor]) != "ADVP":
        return None
    advp = children[cursor]
    adverbs: List[str] = []
    for leaf in advp.leaves():
        index = leaf_index(leaf)
        if leaf[0].lower() == "most":
            ctx.mark(index, "", "adverb")
            continue
        french, _ = lookup_word(leaf[0], ctx.penn(index), leaf_upos(leaf))
        ctx.mark(index, french, "adverb")
        adverbs.append(french)
    cursor += 1
    if cursor >= len(children) or label_of(children[cursor]) != "NP":
        return None
    noun_node = children[cursor]
    cursor += 1
    noun_words = gen_np(noun_node, ctx, article=True, det_override=determiner,
                        superlative=adverbs)
    return noun_words, cursor - start


def apply_surface_rules(tokens: List[str]) -> List[str]:
    """Contractions (du/des/au/aux/c'est) and elisions (l', d', n', j')."""
    merged: List[str] = []
    position = 0
    while position < len(tokens):
        head = tokens[position]
        nxt = tokens[position + 1] if position + 1 < len(tokens) else ""
        key = (head.lower(), nxt.lower())
        if key in CONTRACTIONS and key != ("de", "ce"):
            merged.append(CONTRACTIONS[key])
            position += 2
            continue
        merged.append(head)
        position += 1

    out: List[str] = []
    for position, token in enumerate(merged):
        nxt = merged[position + 1] if position + 1 < len(merged) else ""
        replacement = None
        # h muet triggers elision in French too (l'homme, n'habite)
        if nxt and nxt[:1] in VOWELS:
            replacement = ELISIONS.get(token.lower())
        if replacement:
            if token[:1].isupper():
                replacement = replacement[0].upper() + replacement[1:]
            out.append(replacement)
            continue
        out.append(token)
    return out


def join_tokens(tokens: List[str]) -> str:
    """Join French tokens respecting elided forms and punctuation."""
    if not tokens:
        return ""
    no_space_before = {".", ",", ";", "!", "?", ")", "]", "}", ":", "»", "%"}
    space_before = {":", ";", "!", "?", "»"}
    result = tokens[0]
    for position in range(1, len(tokens)):
        token = tokens[position]
        previous = tokens[position - 1]
        if token in no_space_before or token.startswith(("'", "’")):
            result += token
        elif previous in {"(", "[", "{", "«", "“", "«"}:
            result += token
        elif token in space_before:
            result += " " + token
        elif previous.endswith("'"):
            result += token if token[:1].isalpha() else " " + token
        else:
            result += " " + token
    result = re.sub(r"\s+([.,;:!?])", r"\1", result)
    result = re.sub(r"\s{2,}", " ", result).strip()
    if result:
        result = result[0].upper() + result[1:]
    return result


def translate_sentence(sentence: str) -> Dict:
    """Translate a single sentence by syntactic transfer."""
    nlp = _get_nlp("en")
    if nlp is None:
        raise RuntimeError("spaCy English model is not available")

    doc = nlp(sentence)
    tokens = [token for token in doc if not token.is_space]
    if not tokens:
        return {"source": sentence, "target": "", "words": [], "tree": None}

    # leaves carry their token index: no positional bookkeeping downstream
    tagged = [(token.text, token.pos_, token.i) for token in tokens]
    tree = _EN_PARSER.parse(tagged)
    if not isinstance(tree, Tree):
        tree = Tree("S", list(tagged))

    ctx = Context(tokens)
    ctx.subject = resolve_subject(ctx)
    ctx.existential = ctx.subject.lemma == "there"

    pieces = generate(tree, ctx)
    if ctx.pending_negation and pieces:
        pieces = [pieces[0]] + ["pas"] + pieces[1:]

    # safety net: anything the walk missed is appended so no source word is lost
    for index, token in enumerate(tokens):
        if not ctx.role[index]:
            french, _ = lookup_word(token.text, token.tag_, token.pos_)
            ctx.mark(index, french, "other")
            pieces.append(french)
            ctx.notes.append("fallback-word")

    pieces = apply_surface_rules(pieces)
    target = join_tokens(pieces)

    words = []
    for index, token in enumerate(tokens):
        french = ctx.fr[index] or token.text
        role = ctx.role[index] or "other"
        words.append({
            "en": token.text,
            "fr": french,
            "pos_en": token.tag_,
            "pos_en_desc": get_pos_description(token.tag_),
            "translated": bool(ctx.fr[index]) and role != "punctuation",
            "role": role,
        })

    return {
        "source": sentence,
        "target": target,
        "words": words,
        "tree": tree_to_constituency(tree),
        "notes": ctx.notes,
    }


def translate_text(text: str) -> Dict:
    """Translate a text by sentence, returning the API payload."""
    from nltk.tokenize import sent_tokenize

    started = time.time()
    stripped = (text or "").strip()
    if not stripped:
        raise ValueError("text is required")

    try:
        sentences = [s.strip() for s in sent_tokenize(stripped) if s.strip()]
    except Exception:
        sentences = [stripped]
    if not sentences:
        sentences = [stripped]

    results = []
    for sentence in sentences:
        try:
            results.append(translate_sentence(sentence))
        except Exception:
            # never fail the whole request because of one odd sentence
            flat = eng.translate_text(sentence)
            results.append({
                "source": sentence,
                "target": flat["translated_text"],
                "words": flat["words"],
                "tree": None,
                "notes": ["fallback-word-by-word"],
            })

    words: List[Dict] = []
    for result in results:
        words.extend(result["words"])

    translated = [r["target"] for r in results if r["target"]]
    translated_count = sum(1 for w in words if w.get("translated"))
    word_count = sum(1 for w in words if any(c.isalpha() for c in w["en"]))

    return {
        "translated_text": " ".join(translated),
        "word_count": word_count,
        "translated_count": translated_count,
        "words": words,
        "sentences": [
            {
                "sentence": r["source"],
                "target": r["target"],
                "constituency_tree": r["tree"],
                "notes": r.get("notes", []),
            }
            for r in results
        ],
        "stats": {
            "total_words": word_count,
            "translated": translated_count,
            "coverage": round(translated_count / word_count * 100, 1)
            if word_count else 0,
            "processing_time": round(time.time() - started, 4),
            "method": "syntax",
            "sentences": len(results),
        },
    }