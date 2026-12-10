"""
German noun phrases.

Pure functions building phrases like "einen rostigen Dolch" or "zwei Äpfeln"
from a noun and its grammar data, in all four cases, and recognizing such
phrases in what a player types.

"""

_GENDERS = "mfn"
# per case: masculine, feminine, neuter, plural
_DEFINITE = {
    "nom": ("der", "die", "das", "die"),
    "akk": ("den", "die", "das", "die"),
    "dat": ("dem", "der", "dem", "den"),
    "gen": ("des", "der", "des", "der"),
}
_INDEFINITE = {
    "nom": ("ein", "eine", "ein"),
    "akk": ("einen", "eine", "ein"),
    "dat": ("einem", "einer", "einem"),
    "gen": ("eines", "einer", "eines"),
}
# adjective endings in singular, after a definite/indefinite article
_ENDINGS_DEFINITE = {
    "nom": ("e", "e", "e"),
    "akk": ("en", "e", "e"),
    "dat": ("en", "en", "en"),
    "gen": ("en", "en", "en"),
}
_ENDINGS_INDEFINITE = {
    "nom": ("er", "e", "es"),
    "akk": ("en", "e", "es"),
    "dat": ("en", "en", "en"),
    "gen": ("en", "en", "en"),
}
_ENDINGS_PLURAL = {"nom": "e", "akk": "e", "dat": "en", "gen": "er"}
_SIBILANTS = ("s", "ß", "x", "z")
_NUMBERS = dict(
    enumerate("zwei drei vier fünf sechs sieben acht neun zehn elf zwölf".split(), start=2)
)
# what a player may type after an adjective stem
_TYPED_ENDINGS = ("", "e", "er", "es", "en", "em")
_ARTICLES = {
    word for table in (_DEFINITE, _INDEFINITE) for forms in table.values() for word in forms
}


def _inflect_head(noun, inflect):
    """
    Change the first word of a noun, the part that is inflected in names
    of several words like "Schwert aus Stahl".

    Args:
        noun (str): One or more words.
        inflect (callable): Gets the first word, returns its new form.

    Returns:
        str: The noun with its first word changed.

    """
    head, space, rest = noun.partition(" ")
    return inflect(head) + space + rest


def noun_phrase(
    noun,
    gender=None,
    plural=None,
    adjective=None,
    oblique=None,
    genitive=None,
    count=1,
    case="nom",
    definite=False,
):
    """
    Build a German noun phrase with article, adjective and number.

    Args:
        noun (str): The noun in nominative singular, like "Dolch". In a name
            of several words, like "Schwert aus Stahl", the first word is
            the one that is inflected.
        gender (str, optional): One of "m", "f" or "n". Without it, a single
            thing gets no article or adjective (as for proper names).
        plural (str, optional): Nominative plural, like "Dolche". Defaults to `noun`.
        adjective (str, optional): Adjective stems without ending, separated
            by spaces, like "alt rostig".
        oblique (str, optional): Singular form used outside the nominative,
            for nouns like "Drache" -> "Drachen".
        genitive (str, optional): Genitive singular, like "Herzens". Defaults
            to `oblique` or else the noun with "-s" or "-es" (unchanged if feminine).
        count (int, optional): How many things there are.
        case (str, optional): One of "nom", "akk", "dat" or "gen".
        definite (bool, optional): Use the definite article.

    Returns:
        str: The phrase, like "einen rostigen Dolch" or "zwei Äpfeln".

    """
    if count == 1:
        if case == "gen":
            # suffix after a normal ending and after a sibilant
            suffixes = {None: ("s", "'"), "f": ("", "")}.get(gender, ("s", "es"))
            noun = (
                genitive
                or oblique
                or _inflect_head(noun, lambda head: head + suffixes[head.endswith(_SIBILANTS)])
            )
        elif case != "nom":
            noun = oblique or noun
        if not gender:
            return noun
        index = _GENDERS.index(gender)
        article = (_DEFINITE if definite else _INDEFINITE)[case][index]
        ending = (_ENDINGS_DEFINITE if definite else _ENDINGS_INDEFINITE)[case][index]
    else:
        number = _NUMBERS.get(count, str(count))
        article = f"{_DEFINITE[case][3]} {number}" if definite else number
        ending = "en" if definite else _ENDINGS_PLURAL[case]
        noun = plural or noun
        if case == "dat":
            # no ending after -n and -s, nor on an empty name
            noun = _inflect_head(
                noun, lambda head: head + "n" if head and head[-1] not in "ns" else head
            )
    return " ".join([article, *(f"{stem}{ending}" for stem in (adjective or "").split()), noun])


def strip_article(text):
    """
    Remove a leading article, so "den Dolch" can be searched for as "Dolch".

    Args:
        text (str): Text as typed by a player.

    Returns:
        str: The text without its leading article, if it had one.

    """
    first, _, rest = text.partition(" ")
    return rest.strip() if rest.strip() and first.lower() in _ARTICLES else text


def matches_phrase(
    text, noun, gender=None, plural=None, adjective=None, oblique=None, genitive=None
):
    """
    Check if typed text names a thing, in any case and number.

    Args:
        text (str): Text as typed by a player, without article, like
            "rostigen Dolch" or "Dolche".
        noun (str): The noun in nominative singular, like "Dolch".
        gender (str, optional): One of "m", "f" or "n".
        plural (str, optional): Nominative plural, like "Dolche".
        adjective (str, optional): Adjective stems without ending, separated
            by spaces, like "alt rostig".
        oblique (str, optional): Singular form used outside the nominative.
        genitive (str, optional): Genitive singular, if it is irregular.

    Returns:
        bool: True if the text ends with a form of the noun and all words
        before it are adjectives of the thing, in any order and with any ending.

    """
    forms = dict(plural=plural, oblique=oblique, genitive=genitive)
    nouns = {noun_phrase(noun, case=case, **forms) for case in ("nom", "akk")}
    # the genitive suffix depends on the gender, the article is cut off again
    nouns.add(noun_phrase(noun, gender, case="gen", **forms).split(" ", bool(gender))[-1])
    nouns.update(
        noun_phrase(noun, count=2, case=case, **forms).split(" ", 1)[1] for case in ("nom", "dat")
    )
    nouns = {form.lower() for form in nouns}
    adjectives = {
        stem + ending for stem in (adjective or "").lower().split() for ending in _TYPED_ENDINGS
    }
    words = text.lower().split()
    return any(
        " ".join(words[i:]) in nouns and adjectives.issuperset(words[:i]) for i in range(len(words))
    )
