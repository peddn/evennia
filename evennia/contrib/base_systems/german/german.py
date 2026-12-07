"""
German commands and grammar

Contribution by peddn, 2026

German versions of player commands, with correct articles, cases and
adjective endings for the things they mention. See the README for setup.

"""

from django.utils.translation import gettext as _

from evennia import CmdSet, default_cmds
from evennia.typeclasses.attributes import AttributeProperty
from evennia.utils.utils import iter_to_str

from .grammar import matches_phrase, noun_phrase, strip_article

_SELF_WORDS = {"ich": "me", "mich": "me", "mir": "me", "hier": "here"}
_GRAMMAR = ("gender", "plural", "adjective", "oblique", "genitive")


class GermanObjectMixin:
    """
    Add this to your Object, Character and Room typeclasses, before the
    Evennia parent class.

    """

    gender = AttributeProperty(None, autocreate=False)
    plural = AttributeProperty(None, autocreate=False)
    adjective = AttributeProperty(None, autocreate=False)
    oblique = AttributeProperty(None, autocreate=False)
    genitive = AttributeProperty(None, autocreate=False)

    def set_grammar(self, gender=None, plural=None, adjective=None, oblique=None, genitive=None):
        """
        Set the grammar of this object's key. Only what is given is stored,
        everything else is removed, so calling this without arguments
        leaves no trace of grammar on the object.

        Args:
            gender (str, optional): One of "m", "f" or "n". `None` for proper names.
            plural (str, optional): Nominative plural, like "Dolche".
            adjective (str, optional): Adjective stems without ending, separated
                by spaces, like "alt rostig".
            oblique (str, optional): Singular form used outside the nominative,
                for nouns like "Drache" -> "Drachen".
            genitive (str, optional): Genitive singular, if it is irregular,
                like "Herzens".

        """
        for name, value in zip(_GRAMMAR, (gender, plural, adjective, oblique, genitive)):
            if value:
                setattr(self, name, value)
            else:
                self.attributes.remove(name)

    def get_numbered_name(self, count, looker, **kwargs):
        """
        Evennia hook, returning this object's name with article or number.

        Args:
            count (int): Number of objects of this type.
            looker (DefaultObject): Onlooker.

        Keyword Args:
            key (str): Noun to use instead of the object's display name.
            return_string (bool): Return only the form matching `count`
                instead of a tuple.
            no_article (bool): Return the bare noun if `count` is 1.
            case (str): One of "nom" (default), "akk", "dat" or "gen".
            definite (bool): Use the definite article.

        Returns:
            tuple or str: `(singular, plural)` or, with `return_string`, one of them.

        """
        key = kwargs.get("key", self.get_display_name(looker))
        grammar = dict(
            gender=self.gender,
            plural=self.plural,
            adjective=self.adjective,
            oblique=self.oblique,
            genitive=self.genitive,
            case=kwargs.get("case", "nom"),
            definite=kwargs.get("definite", False),
        )
        singular = key if kwargs.get("no_article") else noun_phrase(key, **grammar)
        plural = noun_phrase(key, count=count, **grammar) if count > 1 else singular
        if kwargs.get("return_string"):
            return plural
        return singular, plural

    def get_search_query_replacement(self, searchdata, **kwargs):
        """
        Evennia hook. Lets players search with a leading article.

        Args:
            searchdata (str): The search string.
            **kwargs: Same as passed to `search`.

        Returns:
            str: The search string to use.

        """
        searchdata = super().get_search_query_replacement(searchdata, **kwargs)
        return strip_article(searchdata) if isinstance(searchdata, str) else searchdata

    def get_search_direct_match(self, searchdata, **kwargs):
        """
        Evennia hook. Adds "ich", "mich", "mir" and "hier" to "me" and "here".

        Args:
            searchdata (str): The search string.
            **kwargs: Same as passed to `search`.

        Returns:
            tuple: `(should_return, str or Obj)`, see the parent method.

        """
        if isinstance(searchdata, str):
            searchdata = _SELF_WORDS.get(searchdata.lower(), searchdata)
        return super().get_search_direct_match(searchdata, **kwargs)

    def get_search_result(self, searchdata, candidates=None, **kwargs):
        """
        Evennia hook, doing the actual search. Among the things nearby, this
        looks for inflected forms like "rostigen Dolchen" before it lets
        Evennia match the beginnings of names. The forms are worked out from
        the grammar of each candidate, nothing is stored for them.

        The order is: an exact key or alias, then an inflected form, then
        Evennia's partial match. So "Dolche" finds the "Dolch" and not a
        "Dolchetui" lying next to it.

        Args:
            searchdata (str): The search string.
            candidates (list, optional): Objects to search among.
            **kwargs: Same as for the parent method.

        Returns:
            queryset or list: The matching objects.

        Notes:
            Global searches have no candidates and only find the uninflected
            key, as do searches by attribute, typeclass or tag. Multimatch
            numbers are used with the key, like "Dolch-2".

        """
        search = super().get_search_result
        if (
            not candidates
            or not isinstance(searchdata, str)
            or any(kwargs.get(limit) for limit in ("attribute_name", "typeclass", "tags"))
        ):
            return search(searchdata, candidates=candidates, **kwargs)
        return (
            search(searchdata, candidates=candidates, **{**kwargs, "exact": True})
            or [
                obj
                for obj in candidates
                if matches_phrase(
                    searchdata, obj.key, *(getattr(obj, name, None) for name in _GRAMMAR)
                )
            ]
            or search(searchdata, candidates=candidates, **kwargs)
        )

    def get_display_things(self, looker, **kwargs):
        """
        Evennia hook, the things line of the description. Same as the
        parent method, but with the names in the accusative: "Du siehst:
        einen Dolch". Things are counted together if they share both name
        and grammar.

        Args:
            looker (DefaultObject): Object doing the looking.
            **kwargs: Arbitrary data for use when overriding.

        Returns:
            str: The things line.

        """
        groups = {}
        for thing in self.filter_visible(
            self.contents_get(content_type="object"), looker, **kwargs
        ):
            grammar = tuple(str(getattr(thing, name, None) or "") for name in _GRAMMAR)
            groups.setdefault((thing.get_display_name(looker, **kwargs), grammar), []).append(thing)
        names = iter_to_str(
            (
                things[0].get_numbered_name(len(things), looker, key=name, case="akk")[
                    len(things) > 1
                ]
                for (name, _grammar), things in sorted(groups.items())
            ),
            endsep=_(", and"),
        )
        return f"|w{_('You see')}:|n {names}" if names else ""


class CmdSchau(default_cmds.CmdLook):
    """
    Umgebung oder Gegenstand ansehen

    Verwendung:
      schau
      schau <Gegenstand>
      schau <Detail>

    Betrachtet deinen Aufenthaltsort, etwas in deiner Nähe oder ein Detail
    der Umgebung.
    """

    # Evennia's help for "look" also lists "look *<account>". That form does
    # not work there either (it is searched for as an object named
    # "*<account>"), so it is left out here.
    key = "schau"
    aliases = ["schaue", "sieh", "betrachte", "b"]
    help_category = "Allgemein"

    def look_detail(self):
        """
        Show a detail of the current room, something to look at that is not
        an object. Rooms offer details with a `get_detail` method, as those
        of Evennia's extended_room contrib do.

        Returns:
            bool: True if the room had a detail of this name.

        """
        get_detail = getattr(self.caller.location, "get_detail", None)
        detail = get_detail(strip_article(self.args), looker=self.caller) if get_detail else None
        if detail:
            self.msg(detail)
        return bool(detail)

    def func(self):
        """Handle the looking."""
        caller = self.caller
        if not self.args:
            target = caller.location
            if not target:
                caller.msg("Du bist nirgendwo, es gibt nichts zu sehen!")
                return
        else:
            # search quietly first, so a detail can stand in for a missing object
            results = caller.search(self.args, quiet=True)
            if not results and self.look_detail():
                return
            # Evennia's usual handling: one result, or its message for none or several
            target = caller.handle_search_results(
                caller.get_search_query_replacement(self.args), results
            )
            if not target:
                return
        self.msg(text=(caller.at_look(target), {"type": "look"}), options=None)


class CmdGrammatik(default_cmds.MuxCommand):
    """
    Grammatik eines Gegenstands festlegen

    Verwendung:
      grammatik <Gegenstand>
      grammatik <Gegenstand> = <Geschlecht>[, <Mehrzahl>[, <Adjektive>[, <Beugung>[, <Genitiv>]]]]
      grammatik/löschen <Gegenstand>

    Beispiele:
      grammatik Dolch = m, Dolche, alt rostig
      grammatik Drache = m, Drachen, , Drachen
      grammatik Herz = n, Herzen, , , Herzens

    Das Geschlecht ist m, f oder n. Adjektive werden ohne Endung und durch
    Leerzeichen getrennt angegeben ("rostig", "teur"). Die Beugung ist nur für
    Wörter nötig, die außerhalb des Nominativs eine Endung bekommen ("der
    Drache", aber "den Drachen"), der Genitiv nur, wenn er unregelmäßig ist.
    Ohne Angaben wird die aktuelle Grammatik angezeigt. Mit /löschen wird sie
    restlos entfernt, der Gegenstand hat dann wieder keinen Artikel.
    """

    key = "grammatik"
    switch_options = ("löschen",)
    locks = "cmd:perm(Builder)"
    help_category = "Building"

    def func(self):
        """Set or show the grammar."""
        delete = "löschen" in self.switches
        if not self.lhs or (delete and self.rhs):
            self.msg(
                "Verwendung: grammatik <Gegenstand> = <Geschlecht>"
                "[, <Mehrzahl>[, <Adjektive>[, <Beugung>[, <Genitiv>]]]]"
            )
            return
        obj = self.caller.search(self.lhs)
        if not obj:
            return
        if delete:
            obj.set_grammar()
            self.msg(f"Grammatik von {obj.key} entfernt.")
            return
        if self.rhs:
            gender, *rest = (part.strip() or None for part in self.rhs.split(","))
            if gender not in ("m", "f", "n"):
                self.msg("Das Geschlecht muss m, f oder n sein.")
                return
            obj.set_grammar(gender, *rest[:4])
        self.msg(f"{obj.key}: " + ", ".join(obj.get_numbered_name(2, self.caller, key=obj.key)))


class GermanCmdSet(CmdSet):
    """
    German player commands. They are added next to the English ones.

    """

    def at_cmdset_creation(self):
        """Populate the cmdset."""
        self.add(CmdSchau)
        self.add(CmdGrammatik)
