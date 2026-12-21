"""
German commands and grammar

Contribution by peddn, 2026

German versions of player commands, with correct articles, cases and
adjective endings for the things they mention. See the README for setup.

"""

import re
import time

from django.conf import settings
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext as _

import evennia
from evennia import CmdSet, create_message, default_cmds
from evennia.comms.models import Msg
from evennia.typeclasses.attributes import AttributeProperty, NickTemplateInvalid
from evennia.utils import class_from_module, logger, search
from evennia.utils.evmenu import get_input
from evennia.utils.utils import (
    crop,
    datetime_format,
    dedent,
    format_grid,
    is_iter,
    iter_to_str,
    make_iter,
    pad,
    time_format,
)

from .grammar import matches_phrase, noun_phrase, strip_article

# `sag zu <someone> <text>`: the word after `sag` and what it stands for
_SAY_TO = re.compile(r"(zu|zum|zur)\s+(.+)", re.IGNORECASE | re.DOTALL)
_SAY_TO_ARTICLES = {"zu": "", "zum": "dem ", "zur": "der "}
_SELF_WORDS = {"ich": "me", "mich": "me", "mir": "me", "hier": "here"}
_GRAMMAR = ("gender", "plural", "adjective", "oblique", "genitive")
# switch of `kürzel` -> (Evennia's nick category, name shown to the player)
_NICK_TYPES = {
    "eingabe": ("inputline", "Eingabe"),
    "objekt": ("object", "Objekt"),
    "konto": ("account", "Konto"),
}
# sentences Evennia's `help` writes into the help text itself -> German
_HELP_TEXTS = (
    (r"^There is no help topic matching '(.*)'\.", r"Es gibt kein Hilfethema zu '\1'."),
    (
        r"\n\.\.\. But matches were found within the help texts of the suggestions below\.$",
        "\n... In den Texten der Vorschläge unten kommt es aber vor.",
    ),
    (r"^No help entry found for '(.*)'$", r"Kein Hilfeeintrag zu '\1' gefunden."),
)


def numbered_names(things, looker, case="akk", **kwargs):
    """
    Name things with article or number, counting those together that share
    both name and grammar: "einen Dolch", "zwei rote Äpfel".

    Args:
        things (iterable): The objects to name.
        looker (DefaultObject): Who they are named for.
        case (str): One of "nom", "akk", "dat" or "gen".
        **kwargs: Passed on to `get_display_name`.

    Returns:
        list: The names, sorted.

    """
    groups = {}
    for thing in things:
        grammar = tuple(str(getattr(thing, name, None) or "") for name in _GRAMMAR)
        groups.setdefault((thing.get_display_name(looker, **kwargs), grammar), []).append(thing)
    return [
        group[0].get_numbered_name(len(group), looker, key=name, case=case)[len(group) > 1]
        for (name, _grammar), group in sorted(groups.items())
    ]


def _leading_name(caller, text, words=6):
    """
    Split text that begins with the name of something at the caller's
    location: "dem dicken Wirt 250 Lapis" names the Wirt and leaves "250
    Lapis". The longest run of words that names exactly one thing wins. Only
    full names count, in any case and with or without article and
    adjectives, not their beginnings.

    Args:
        caller (DefaultObject): Who is looking.
        text (str): The text.
        words (int): How many words a name may have.

    Returns:
        tuple: `(obj, rest)`, or `(None, None)` if the text does not begin
        with such a name or nothing follows it.

    """
    if not caller.location:
        return None, None
    for count in range(min(len(text.split()) - 1, words), 0, -1):
        *name, rest = text.split(None, count)
        found = caller.search(" ".join(name), location=caller.location, exact=True, quiet=True)
        found = [obj for obj in make_iter(found) if obj != caller]
        if len(found) == 1:
            return found[0], rest
    return None, None


def _portion(objs, number):
    """
    Take a part of a pile. A pile is one object standing for many units,
    like coins; it has a method `split_off(number)` that returns an object
    holding just that many units: itself for all of them, a new object next
    to it for fewer, None if it has not that many.

    Args:
        objs (list): What a command found.
        number (int): The number the player gave, or 0.

    Returns:
        list or None: What to move: the part of the pile, or `objs` as they
        are if there is no number or no pile. None if the pile is too small.

    """
    if not number or len(objs) != 1 or not callable(getattr(objs[0], "split_off", None)):
        return objs
    part = objs[0].split_off(number)
    return [part] if part else None


def _to_whom(obj, looker):
    """
    Name the one spoken to: "zum alten Händler", "zur Wirtin", "zu Anna".

    Args:
        obj (DefaultObject): Who is spoken to.
        looker (DefaultObject): Who it is named for.

    Returns:
        str: The name in the dative, with "zu".

    """
    whom = f"zu {named(obj, looker, case='dat')}"
    for long, short in (("zu dem ", "zum "), ("zu der ", "zur ")):
        if whom.startswith(long):
            return short + whom[len(long) :]
    return whom


def named(obj, looker, case="nom", definite=True):
    """
    Name one object in a case: "dem alten Händler", or just "Anna" for
    proper names and for objects without the mixin.

    Args:
        obj (DefaultObject): The object to name.
        looker (DefaultObject): Who it is named for.
        case (str): One of "nom", "akk", "dat" or "gen".
        definite (bool): Use the definite article.

    Returns:
        str: The name.

    """
    if isinstance(obj, GermanObjectMixin):
        return obj.get_numbered_name(1, looker, case=case, definite=definite, return_string=True)
    return obj.get_display_name(looker)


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

    def get_display_characters(self, looker, **kwargs):
        """
        Evennia hook, the characters line of the description. Same as the
        parent method, but with article and adjectives, and counting those
        together that share both name and grammar: "Personen: Anna, eine
        graue Ratte und zwei braune Ratten". A character without grammar,
        like a player's, is listed by its bare name.

        Args:
            looker (DefaultObject): Object doing the looking.
            **kwargs: Arbitrary data for use when overriding.

        Returns:
            str: The characters line.

        """
        characters = self.filter_visible(
            self.contents_get(content_type="character"), looker, **kwargs
        )
        names = iter_to_str(
            numbered_names(characters, looker, case="nom", **kwargs), endsep=_(", and")
        )
        return f"|w{_('Characters')}:|n {names}" if names else ""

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
        things = self.filter_visible(self.contents_get(content_type="object"), looker, **kwargs)
        names = iter_to_str(numbered_names(things, looker, **kwargs), endsep=_(", and"))
        return f"|w{_('You see')}:|n {names}" if names else ""


class GermanAccountMixin:
    """
    Add this to your Account typeclass, before the Evennia parent class.
    It turns the screen for choosing a character into German.

    """

    ooc_appearance_template = """
--------------------------------------------------------------------
{header}

{sessions}

  |whilfe|n - weitere Befehle
  |werschaffe <Name> [= Beschreibung]|n - neue Figur erstellen
  |wlösche <Name>|n - eine Figur löschen
  |wspiele <Name>|n - das Spiel als diese Figur betreten (|wverlasse|n führt zurück)
  |wspiele|n - das Spiel als zuletzt gespielte Figur betreten

{characters}
{footer}
--------------------------------------------------------------------
""".strip()

    def at_look(self, target=None, session=None, **kwargs):
        """
        Evennia hook, called when the account looks around. Same as the
        parent method, with German texts. Characters with a `chargen_step`
        Attribute, as the character_creator contrib sets it while a
        character is being made, are listed as unfinished.

        Args:
            target (Object or list, optional): One object to look at, or the
                characters of the account to list.
            session (Session, optional): The session doing the looking.
            **kwargs: Arbitrary data for use when overriding.

        Returns:
            str: What the account sees.

        """
        if target and not is_iter(target):
            if hasattr(target, "return_appearance"):
                return target.return_appearance(self)
            return f"{target} lässt sich nicht ansehen."
        characters = [character for character in target if character] if target else []
        sessions = self.sessions.all()
        if not sessions:
            return ""

        lines = ["|wVerbindungen:|n"]
        for number, sess in enumerate(sessions, start=1):
            address = sess.address[0] if isinstance(sess.address, tuple) else sess.address
            mark = f"|w* {number}|n" if session and session.sessid == sess.sessid else f"  {number}"
            lines.append(f"{mark} {sess.protocol_key} ({address})")
        text_sessions = "\n".join(lines)

        if not characters:
            text_characters = "Du hast noch keine Figur. Erstelle eine mit |werschaffe|n."
        else:
            limit = settings.MAX_NR_CHARACTERS
            limit = "unbegrenzt" if self.is_superuser or limit is None else limit
            lines = [
                f"|wDeine Figuren|n ({len(characters)}/{limit}, |wspiele <Name>|n zum Spielen):"
            ]
            for character in characters:
                if character.db.chargen_step:
                    # unfinished, and its name is only a placeholder
                    lines.append(" - |Yin Arbeit|n (|werschaffe|n zum Weitermachen)")
                    continue
                permissions = ", ".join(character.permissions.all())
                permissions = f" [{permissions}]" if permissions else ""
                playing = character.sessions.all()
                if not playing:
                    lines.append(f" - {character.name}{permissions}")
                for sess in playing:
                    if sess in sessions:
                        lines.append(
                            f" - |G{character.name}|n{permissions}"
                            f" (gespielt von dir in Verbindung {sessions.index(sess) + 1})"
                        )
                    else:
                        lines.append(
                            f" - |R{character.name}|n{permissions} (gespielt von jemand anderem)"
                        )
            text_characters = "\n".join(lines)

        return self.ooc_appearance_template.format(
            header=f"Konto |g{self.name}|n (du spielst gerade keine Figur)",
            sessions=text_sessions,
            characters=text_characters,
            footer="",
        )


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


class CmdNimm(default_cmds.CmdGet):
    """
    Etwas aufheben

    Verwendung:
      nimm <Gegenstand>
      nimm <Anzahl> <Gegenstände>

    Hebt etwas von deinem Aufenthaltsort auf und steckt es ein.
    """

    key = "nimm"
    aliases = ["nehme"]
    help_category = "Allgemein"

    def func(self):
        """Pick things up. Same steps as the parent command, with German texts."""
        caller = self.caller
        if not self.args:
            self.msg("Was willst du nehmen?")
            return
        # of several things alike one is taken, without asking which
        objs = caller.search(self.args, location=caller.location, stacked=self.number or 1)
        if not objs:
            return
        objs = make_iter(objs)
        if len(objs) == 1 and caller == objs[0]:
            self.msg("Du kannst dich nicht selbst nehmen.")
            return
        for obj in objs:
            if not obj.access(caller, "get"):
                self.msg(obj.db.get_err_msg or "Das kannst du nicht nehmen.")
                return
            if not obj.at_pre_get(caller):
                return
        objs = _portion(objs, self.number)
        if objs is None:
            self.msg("So viel ist nicht da.")
            return
        # named before moving: a pile may merge with another where it arrives
        name = objs[0].get_numbered_name(len(objs), caller, case="akk", return_string=True)
        moved = []
        for obj in objs:
            if obj.move_to(caller, quiet=True, move_type="get"):
                moved.append(obj)
                obj.at_get(caller)
        if not moved:
            self.msg("Das lässt sich nicht aufheben.")
            return
        if len(moved) != len(objs):
            name = moved[0].get_numbered_name(len(moved), caller, case="akk", return_string=True)
        caller.msg(f"Du nimmst {name}.")
        caller.location.msg_contents(
            f"{{actor}} nimmt {name}.", exclude=caller, mapping={"actor": caller}
        )


class CmdLeg(default_cmds.CmdDrop):
    """
    Etwas ablegen

    Verwendung:
      leg <Gegenstand>
      leg <Anzahl> <Gegenstände>

    Legt etwas, das du bei dir trägst, an deinem Aufenthaltsort ab.
    """

    key = "leg"
    aliases = ["lege"]
    help_category = "Allgemein"

    def func(self):
        """Put things down. Same steps as the parent command, with German texts."""
        caller = self.caller
        if not self.args:
            self.msg("Was willst du ablegen?")
            return
        objs = caller.search(
            self.args,
            location=caller,
            nofound_string=f"Du trägst nichts bei dir, das '{self.args}' heißt.",
            multimatch_string=f"Du trägst mehr als eines bei dir, das '{self.args}' heißt:",
            stacked=self.number or 1,
        )
        if not objs:
            return
        objs = make_iter(objs)
        for obj in objs:
            if not obj.at_pre_drop(caller):
                return
        objs = _portion(objs, self.number)
        if objs is None:
            self.msg("So viel hast du nicht.")
            return
        # named before moving: a pile may merge with another where it arrives
        name = objs[0].get_numbered_name(len(objs), caller, case="akk", return_string=True)
        moved = []
        for obj in objs:
            if obj.move_to(caller.location, quiet=True, move_type="drop"):
                moved.append(obj)
                obj.at_drop(caller)
        if not moved:
            self.msg("Das lässt sich nicht ablegen.")
            return
        if len(moved) != len(objs):
            name = moved[0].get_numbered_name(len(moved), caller, case="akk", return_string=True)
        caller.msg(f"Du legst {name} ab.")
        caller.location.msg_contents(
            f"{{actor}} legt {name} ab.", exclude=caller, mapping={"actor": caller}
        )


class CmdGib(default_cmds.CmdGive):
    """
    Jemandem etwas geben

    Verwendung:
      gib <Gegenstand> an <Person>
      gib <Person> <Gegenstand>
      gib <Gegenstand> = <Person>

    Gibt etwas, das du bei dir trägst, an jemanden in deiner Nähe. Mit einer
    Zahl gibst du mehrere gleiche Dinge oder einen Teil von einem Haufen:
    "gib dem Wirt 250 Lapis".
    """

    key = "gib"
    aliases = ["gebe"]
    rhs_split = ("=", " an ")
    help_category = "Allgemein"

    def func(self):
        """Give things away. Same steps as the parent command, with German texts."""
        caller = self.caller
        what, wanted, target = self.lhs, self.number, None
        if self.args and not self.rhs:
            # `gib <Person> <Gegenstand>`: the one who gets it comes first
            target, what = _leading_name(caller, self.args.strip())
            if target:
                count, *more = what.split(maxsplit=1)
                wanted = int(count) if more and count.isdecimal() else 0
                what = more[0] if wanted else what
        if not self.args or not (self.rhs or target):
            self.msg("Verwendung: gib <Gegenstand> an <Person>")
            return
        to_give = caller.search(
            what,
            location=caller,
            nofound_string=f"Du trägst nichts bei dir, das '{what}' heißt.",
            multimatch_string=f"Du trägst mehr als eines bei dir, das '{what}' heißt:",
            stacked=wanted or 1,
        )
        if not to_give:
            return
        target = target or caller.search(self.rhs)
        if not target:
            return
        to_give = make_iter(to_give)
        number = len(to_give)
        if target == caller:
            name = to_give[0].get_numbered_name(number, caller, case="akk", return_string=True)
            self.msg(f"Du behältst {name}.")
            return
        for obj in to_give:
            if not obj.at_pre_give(caller, target):
                return
        to_give = _portion(to_give, wanted)
        if to_give is None:
            self.msg("So viel hast du nicht.")
            return
        # named before moving: a pile may merge with another where it arrives
        name = to_give[0].get_numbered_name(len(to_give), caller, case="akk", return_string=True)
        moved = []
        for obj in to_give:
            if obj.move_to(target, quiet=True, move_type="give"):
                moved.append(obj)
                obj.at_give(caller, target)
        receiver = named(target, caller, case="dat")
        if not moved:
            self.msg(f"Das kannst du {receiver} nicht geben.")
            return
        if len(moved) != len(to_give):
            name = moved[0].get_numbered_name(len(moved), caller, case="akk", return_string=True)
        caller.msg(f"Du gibst {receiver} {name}.")
        target.msg(f"{named(caller, target)} gibt dir {name}.")


class CmdBesitz(default_cmds.CmdInventory):
    """
    Zeigen, was du bei dir trägst

    Verwendung:
      besitz
      bes
    """

    key = "besitz"
    aliases = ["bes"]
    help_category = "Allgemein"

    def func(self):
        """List what the caller carries."""
        names = iter_to_str(numbered_names(self.caller.contents, self.caller), endsep=" und")
        text = f"|wDu trägst bei dir:|n {names}." if names else "Du trägst nichts bei dir."
        self.msg(text=(text, {"type": "inventory"}))


class CmdSag(default_cmds.CmdSay):
    """
    Etwas sagen

    Verwendung:
      sag <Text>
      sag zu <Person> <Text>

    Sprich zu allen an deinem Aufenthaltsort. Mit "zu" sprichst du jemanden
    dort an; die anderen hören es trotzdem. Auch "zum" und "zur" gehen:
    "sag zum Wirt Guten Abend".
    """

    key = "sag"
    aliases = ["sage"]
    # the parent takes text right after the command word, for `"Hallo` and `:lacht`
    arg_regex = r"\s|$"
    help_category = "Allgemein"

    def func(self):
        """
        Say something. Evennia builds the sentences, see its `at_say` hook;
        speech addressed to someone passes that hook the one spoken to as
        `receivers`, so a game can let them react.
        """
        if not self.args:
            self.msg("Was willst du sagen?")
            return
        target, speech = self.addressed()
        if not target:
            super().func()
            return
        caller = self.caller
        speech = caller.at_pre_say(speech)
        if not speech:
            return
        caller.at_say(
            speech,
            msg_self='Du sagst {whom}: "|n{speech}|n"',
            msg_location='{object} sagt {whom}: "{speech}"',
            receivers=target,
            msg_receivers='{object} sagt zu dir: "|n{speech}|n"',
            mapping={"whom": _to_whom(target, caller)},
        )

    def addressed(self):
        """
        Find out if the speech begins with "zu <someone here>".

        The name ends where the words after "zu" name exactly one thing at
        the caller's location, trying the longest run of words first:
        "zu dem dicken Wirt angebot" speaks "angebot" to the Wirt. Only full
        names count, in any case and with or without article and adjectives,
        not their beginnings, so "zu viel gegessen" stays plain speech next
        to a "Vielfraß".

        Returns:
            tuple: `(target, speech)`, or `(None, None)` for plain speech.

        """
        match = _SAY_TO.match(self.args.strip())
        if not match:
            return None, None
        # "zum Wirt" is "zu dem Wirt"
        rest = f"{_SAY_TO_ARTICLES[match.group(1).lower()]}{match.group(2)}"
        return _leading_name(self.caller, rest)


class CmdFluester(default_cmds.CmdWhisper):
    """
    Jemandem etwas zuflüstern

    Verwendung:
      flüster <Person> = <Text>
      flüster <Person>, <Person> = <Text>

    Sprich leise zu einer oder mehreren Personen an deinem Aufenthaltsort.
    Die anderen bekommen davon nichts mit.
    """

    key = "flüster"
    aliases = ["flüstere"]
    help_category = "Allgemein"

    def func(self):
        """Whisper. Evennia builds the sentences, see its `at_say` hook."""
        if not self.lhs or not self.rhs:
            self.msg("Verwendung: flüster <Person> = <Text>")
            return
        super().func()


class CmdMime(default_cmds.CmdPose):
    """
    Eine Handlung beschreiben

    Verwendung:
      mime <Text>

    Beispiel:
      mime lehnt an der Wand und lächelt.
       -> die anderen sehen:
      Tom lehnt an der Wand und lächelt.

    Der Text wird mit deinem Namen davor an alle an deinem Aufenthaltsort
    ausgegeben.
    """

    key = "mime"
    aliases = []
    # the parent takes text right after the command word, for `"Hallo` and `:lacht`
    arg_regex = r"\s|$"
    help_category = "Allgemein"

    def func(self):
        """Show the action to the room."""
        if not self.args:
            self.msg("Was willst du tun?")
            return
        super().func()


class CmdBeschreibe(default_cmds.CmdSetDesc):
    """
    Dich selbst beschreiben

    Verwendung:
      beschreibe <Text>

    Legt fest, was andere sehen, wenn sie dich ansehen.
    """

    key = "beschreibe"
    help_category = "Allgemein"

    def func(self):
        """Set the caller's description."""
        if not self.args:
            self.msg("Du musst eine Beschreibung angeben.")
            return
        self.caller.db.desc = self.args.strip()
        self.msg("Deine Beschreibung ist gesetzt.")


class CmdKuerzel(default_cmds.CmdNick):
    """
    Eigene Kürzel festlegen

    Verwendung:
      kürzel
      kürzel[/Schalter] <Kürzel> = <Ersetzung>
      kürzel[/Schalter] <Kürzel>
      kürzel/löschen <Kürzel> oder <Nummer>

    Schalter:
      eingabe - ersetzt in dem, was du eintippst (Vorgabe)
      objekt  - ersetzt beim Suchen nach Dingen und Personen
      konto   - ersetzt beim Suchen nach Konten
      liste   - zeigt alle Kürzel (wie "kürzel" ohne Angaben)
      löschen - löscht ein Kürzel, nach Name oder nach Nummer in der Liste
      leeren  - löscht alle Kürzel

    Beispiele:
      kürzel hi = sag Hallo, ich bin Sarah!
      kürzel/objekt tom = der große Mann
      kürzel ruf $1 $2 = flüster $1 = $2

    Ein Kürzel ist eine Ersetzung, die nur für dich gilt. Mit $1, $2, ...
    fängst du Angaben ein und setzt sie in die Ersetzung ein. Niemand wird
    dadurch umbenannt.
    """

    key = "kürzel"
    aliases = []
    switch_options = ("eingabe", "objekt", "konto", "liste", "löschen", "leeren")
    help_category = "Allgemein"

    def func(self):
        """
        Set, show, list or delete nicks. Does what the parent command does,
        with German switches and texts.

        """
        caller = self.caller
        chosen = [switch for switch in self.switches if switch in _NICK_TYPES]
        # without a switch, new nicks are for the input line; lookups cover all
        types = [_NICK_TYPES[switch] for switch in chosen] or list(_NICK_TYPES.values())
        nicks = [
            nick
            for category, _name in _NICK_TYPES.values()
            for nick in make_iter(caller.nicks.get(category=category, return_obj=True) or [])
            if nick
        ]
        names = {category: name for category, name in _NICK_TYPES.values()}

        def marked(text):
            """Color the markers $1, *, ? and [..]."""
            return re.sub(r"(\$[0-9]+|\*|\?|\[.+?\])", r"|Y\1|n", text)

        if "liste" in self.switches or not (self.switches or self.args):
            if not nicks:
                self.msg("|wKeine Kürzel festgelegt.|n")
                return
            table = self.styled_table("#", "Art", "Kürzel", "Ersetzung")
            for number, nick in enumerate(nicks, start=1):
                _, _, pattern, replacement = nick.value
                table.add_row(
                    str(number), names[nick.db_category], marked(pattern), marked(replacement)
                )
            self.msg(f"|wFestgelegte Kürzel:|n\n{table}")
            return

        if "leeren" in self.switches:
            caller.nicks.clear()
            if caller.account:
                caller.account.nicks.clear()
            self.msg("Alle Kürzel gelöscht.")
            return

        if "löschen" in self.switches:
            if not self.lhs:
                self.msg("Verwendung: kürzel/löschen <Kürzel> oder <Nummer>")
                return
            wanted = self.lhs.lstrip("#")
            if wanted.isdigit():
                if not 0 < int(wanted) <= len(nicks):
                    self.msg("Diese Nummer gibt es nicht. Die Liste zeigt 'kürzel'.")
                    return
                found = [nicks[int(wanted) - 1]]
            else:
                found = [
                    nick
                    for category, _name in types
                    if (nick := caller.nicks.get(wanted, category=category, return_obj=True))
                ]
            if not found:
                self.msg("Kein passendes Kürzel gefunden.")
                return
            for nick in found:
                _, _, pattern, replacement = nick.value
                caller.nicks.remove(pattern, category=nick.db_category)
                self.msg(
                    f"{names[nick.db_category]}-Kürzel gelöscht:"
                    f" '|w{pattern}|n' -> '|w{replacement}|n'."
                )
            return

        if not self.lhs:
            self.msg("Verwendung: kürzel[/Schalter] <Kürzel> = <Ersetzung>")
            return

        if not self.rhs:
            # show what the nicks beginning like this stand for
            lines = [
                f"{names[nick.db_category]}-Kürzel: '{nick.value[2]}' -> '{nick.value[3]}'"
                for nick in nicks
                if nick.db_category in dict(types) and nick.value[2].startswith(self.lhs)
            ]
            self.msg("\n".join(lines) if lines else f"Kein Kürzel beginnt mit '{self.lhs}'.")
            return

        if self.rhs == self.lhs:
            self.msg("Ein Kürzel für sich selbst ergibt keinen Sinn.")
            return

        lines = []
        for category, name in [_NICK_TYPES[switch] for switch in chosen or ["eingabe"]]:
            old = caller.nicks.get(key=self.lhs, category=category, return_obj=True)
            previous = old.value[3] if old else None
            if previous == self.rhs:
                lines.append(f"Dieses {name}-Kürzel gibt es schon.")
                continue
            try:
                caller.nicks.add(self.lhs, self.rhs, category=category)
            except NickTemplateInvalid:
                self.msg("Im Kürzel und in der Ersetzung müssen dieselben $-Platzhalter stehen.")
                return
            line = f"{name}-Kürzel '|w{self.lhs}|n' steht jetzt für '|w{self.rhs}|n'"
            lines.append(f"{line} (vorher '|w{previous}|n')." if previous else f"{line}.")
        self.msg(marked("\n".join(lines)))


class CmdRechte(default_cmds.CmdAccess):
    """
    Deine Berechtigungen anzeigen

    Verwendung:
      rechte

    Zeigt die Rangfolge der Berechtigungen und welche du hast.
    """

    key = "rechte"
    aliases = []
    help_category = "Allgemein"

    def func(self):
        """Show the permission hierarchy and the caller's permissions."""
        caller = self.caller
        account = caller.account
        lines = [
            f"|wRangfolge der Berechtigungen|n (aufsteigend):\n"
            f" {', '.join(settings.PERMISSION_HIERARCHY)}",
            "|wDeine Berechtigungen|n:",
        ]
        if account and account.is_superuser:
            lines.append(f"Figur |c{caller.key}|n: <Superuser>")
            lines.append(f"Konto |c{account.key}|n: <Superuser>")
        else:
            lines.append(f"Figur |c{caller.key}|n: {', '.join(caller.permissions.all())}")
            if account:
                lines.append(f"Konto |c{account.key}|n: {', '.join(account.permissions.all())}")
        self.msg("\n".join(lines))


class CmdWer(default_cmds.CmdWho):
    """
    Zeigen, wer gerade angemeldet ist

    Verwendung:
      wer
    """

    key = "wer"
    aliases = []
    help_category = "Allgemein"

    def func(self):
        """List connected accounts, with more columns for developers and admins."""
        account = self.account
        full = account.check_permstring("Developer") or account.check_permstring("Admins")
        headers = ["|wKonto", "|wAngemeldet seit", "|wUntätig"]
        if full:
            headers += ["|wFigur", "|wRaum", "|wBefehle", "|wProtokoll", "|wRechner"]
        table = self.styled_table(*headers)
        sessions = evennia.SESSION_HANDLER.get_sessions()
        for session in sorted(sessions, key=lambda sess: sess.account.key):
            if not session.logged_in:
                continue
            row = [
                crop(session.get_account().get_display_name(account), width=25),
                time_format(time.time() - session.conn_time, 0),
                time_format(time.time() - session.cmd_last_visible, 1),
            ]
            if full:
                puppet = session.get_puppet()
                address = session.address
                row += [
                    crop(puppet.get_display_name(account) if puppet else "-", width=25),
                    crop(puppet.location.key if puppet and puppet.location else "-", width=25),
                    session.cmd_total,
                    session.protocol_key,
                    address[0] if isinstance(address, tuple) else address,
                ]
            table.add_row(*row)
        number = evennia.SESSION_HANDLER.account_count()
        count = "Ein Konto ist" if number == 1 else f"{number} Konten sind"
        self.msg(f"|wKonten:|n\n{table}\n{count} angemeldet.")


class CmdEnde(default_cmds.CmdQuit):
    """
    Das Spiel verlassen

    Verwendung:
      ende
      ende/alle

    Trennt deine Verbindung. Mit /alle werden alle deine Verbindungen
    getrennt, falls du mehrfach angemeldet bist.
    """

    key = "ende"
    aliases = ["beenden"]
    switch_options = ("alle",)
    help_category = "Allgemein"

    def func(self):
        """Disconnect this session, or all sessions of the account."""
        account = self.account
        sessions = account.sessions.all()
        leaving = sessions if "alle" in self.switches else [self.session]
        remaining = len(sessions) - len(leaving)
        if remaining == 1:
            rest = "Eine weitere Verbindung bleibt bestehen."
        elif remaining > 1:
            rest = f"{remaining} weitere Verbindungen bleiben bestehen."
        else:
            rest = "Bis bald!"
        account.msg(f"|RVerbindung wird getrennt.|n {rest}", session=self.session)
        for session in leaving:
            account.disconnect_session_from_account(session, "quit")


def _only_one_character():
    """
    Check if the game is set up for one character per account that is
    played at once after logging in. There is no screen for choosing a
    character then.

    Returns:
        bool: True for such a game.

    """
    return settings.AUTO_PUPPET_ON_LOGIN and settings.MAX_NR_CHARACTERS == 1


class CmdSchauKonto(default_cmds.CmdOOCLook):
    """
    Deine Figuren ansehen

    Verwendung:
      schau

    Zeigt deine Verbindungen und deine Figuren, solange du keine Figur
    spielst.
    """

    key = "schau"
    aliases = ["schaue", "sieh", "betrachte", "b"]
    help_category = "Allgemein"

    def func(self):
        """Show the screen for choosing a character."""
        if self.session.puppet:
            # only reached if the puppet has no command of this name itself
            self.msg("Du kannst dich gerade nicht umsehen.")
        elif _only_one_character() and self.playable:
            self.msg("Du spielst gerade keine Figur.\nMit |wspiele|n kommst du zurück ins Spiel.")
        else:
            self.msg(self.account.at_look(target=self.playable, session=self.session))


class CmdSpiele(default_cmds.CmdIC):
    """
    Das Spiel als eine deiner Figuren betreten

    Verwendung:
      spiele <Figur>
      spiele

    Ohne Namen betrittst du das Spiel als die Figur, die du zuletzt gespielt
    hast. Eine Figur, die gerade jemand anderes spielt, kannst du nicht
    übernehmen.
    """

    key = "spiele"
    aliases = []
    help_category = "Allgemein"

    def func(self):
        """Become a character. Same steps as the parent command, with German texts."""
        account = self.account
        session = self.session
        if not self.args:
            candidates = [account.db._last_puppet] if account.db._last_puppet else []
            if not candidates:
                self.msg("Verwendung: spiele <Figur>")
                return
        else:
            candidates = []
            if account.characters:
                candidates = make_iter(
                    account.search(
                        self.args, candidates=account.characters, search_object=True, quiet=True
                    )
                )
            if account.locks.check_lockstring(account, "perm(Builder)"):
                # builders may become other objects too, those nearby first
                nearby = [
                    obj
                    for obj in (
                        session.puppet.search(self.args, quiet=True) if session.puppet else []
                    )
                    if obj.access(account, "puppet")
                ]
                candidates = (
                    nearby
                    or candidates
                    or [
                        obj
                        for obj in search.object_search(self.args)
                        if obj.access(account, "puppet")
                    ]
                )
        if not candidates:
            self.msg("Eine solche Figur hast du nicht.")
            return
        if len(candidates) > 1:
            names = ", ".join(f"{obj.key}(#{obj.id})" for obj in candidates)
            self.msg(f"Mehrere tragen diesen Namen:\n {names}")
            return
        character = candidates[0]
        try:
            account.puppet_object(session, character)
            account.db._last_puppet = character
            logger.log_sec(
                f"Puppet Success: (Caller: {account}, Target: {character}, IP: {session.address})."
            )
        except RuntimeError as exc:
            self.msg(f"|rDu kannst |C{character.name}|r nicht spielen:|n {exc}")
            logger.log_sec(
                f"Puppet Failed: {exc} (Caller: {account}, Target: {character},"
                f" IP: {session.address})."
            )


class CmdVerlasse(default_cmds.CmdOOC):
    """
    Deine Figur verlassen

    Verwendung:
      verlasse

    Du verlässt deine Figur und kommst zur Übersicht deiner Figuren. Die
    Verbindung zum Spiel bleibt bestehen.
    """

    key = "verlasse"
    aliases = []
    help_category = "Allgemein"

    def func(self):
        """Stop playing the character and show the screen for choosing one."""
        account = self.account
        session = self.session
        character = account.get_puppet(session)
        if not character:
            self.msg("Du spielst gerade keine Figur.")
            return
        account.db._last_puppet = character
        try:
            account.unpuppet_object(session)
        except RuntimeError as exc:
            self.msg(f"|rDu kannst |c{character}|r nicht verlassen:|n {exc}")
            return
        self.msg("\n|GDu verlässt deine Figur.|n\n")
        if _only_one_character() and self.playable:
            self.msg("Mit |wspiele|n kommst du zurück ins Spiel.")
        else:
            self.msg(account.at_look(target=self.playable, session=session))


class CmdErschaffe(default_cmds.CmdCharCreate):
    """
    Eine neue Figur erstellen

    Verwendung:
      erschaffe <Name> [= Beschreibung]

    Erstellt eine neue Figur, auf Wunsch gleich mit einer Beschreibung.
    """

    key = "erschaffe"
    aliases = []
    help_category = "Allgemein"

    def func(self):
        """Create the character."""
        if not self.args:
            self.msg("Verwendung: erschaffe <Name> [= Beschreibung]")
            return
        character, errors = self.account.create_character(
            key=self.lhs,
            description=self.rhs or "Das ist eine Spielfigur.",
            ip=self.session.address,
        )
        if errors:
            self.msg("\n".join(make_iter(errors)))
        if character:
            self.msg(
                f"Figur {character.key} erstellt. Mit |wspiele {character.key}|n betrittst du"
                " das Spiel als diese Figur."
            )


class CmdLoesche(default_cmds.CmdCharDelete):
    """
    Eine deiner Figuren löschen - das lässt sich nicht rückgängig machen!

    Verwendung:
      lösche <Figur>

    Löscht eine deiner Figuren endgültig, nach einer Rückfrage.
    """

    key = "lösche"
    aliases = []
    help_category = "Allgemein"

    def func(self):
        """Delete a character of the account, after asking."""
        account = self.account
        address = self.session.address
        if not self.args:
            self.msg("Verwendung: lösche <Figur>")
            return
        found = [
            character
            for character in make_iter(account.characters)
            if character.key.lower() == self.args.lower()
        ]
        if not found:
            self.msg("Eine solche Figur hast du nicht.")
            return
        if len(found) > 1:
            self.msg(
                "Abgebrochen: Zwei deiner Figuren tragen diesen Namen. Bitte die Verwaltung,"
                " die richtige zu löschen."
            )
            return
        character = found[0]
        if not character.access(account, "delete"):
            self.msg("Du darfst diese Figur nicht löschen.")
            return

        def answered(caller, prompt, answer):
            """Delete if the answer is "ja"."""
            if answer.strip().lower() != "ja":
                self.msg("Nichts gelöscht.")
                return
            key = character.key
            account.characters.remove(character)
            character.delete()
            self.msg(f"Die Figur '{key}' ist endgültig gelöscht.")
            logger.log_sec(f"Character Deleted: {key} (Caller: {account}, IP: {address}).")

        get_input(
            account,
            f"|rDas löscht '{character.key}' endgültig und lässt sich nicht rückgängig machen.|n"
            " Fortfahren? ja/[nein]",
            answered,
        )


class CmdNachricht(default_cmds.CmdPage):
    """
    Jemandem eine private Nachricht schicken

    Verwendung:
      nachricht <Konto> <Text>
      nachricht <Konto>, <Konto>, ... = <Text>
      nachricht <Text>
      nachricht
      nachricht <Anzahl>
      nachricht/letzte

    Schalter:
      letzte - zeigt, wem du zuletzt geschrieben hast
      liste  - zeigt deine letzten Nachrichten (wie "nachricht" ohne Angaben)

    Schickt eine Nachricht an ein Konto, egal wo dessen Figur gerade ist. Wer
    nicht angemeldet ist, findet sie später in seiner Liste. Ohne Empfänger
    geht der Text an den, dem du zuletzt geschrieben hast. Das
    Gleichheitszeichen brauchst du für mehrere Empfänger.
    """

    key = "nachricht"
    aliases = []
    switch_options = ("letzte", "liste")
    help_category = "Allgemein"

    def get_pages(self, sent):
        """
        Get the private messages of the caller.

        Args:
            sent (bool): Those the caller sent, otherwise those received.

        Returns:
            list: The messages the caller may read, newest first.

        """
        caller = self.caller
        get = Msg.objects.get_messages_by_sender if sent else Msg.objects.get_messages_by_receiver
        # tagged as pages, or not tagged at all as older versions of Evennia left them
        pages = get(caller).filter(
            Q(db_tags__db_key__iexact="page", db_tags__db_category__iexact="comms")
            | Q(db_tags__isnull=True)
        )
        return [
            page
            for page in pages.order_by("-db_date_created")
            if page.access(caller, "read", default=True)
        ]

    def list_pages(self, pages, number=None):
        """
        Show the latest messages.

        Args:
            pages (list): Messages sent and received, oldest first.
            number (int, optional): Show only this many of the latest.

        """
        caller = self.caller
        if number is not None and len(pages) > number:
            pages = pages[-number:]
        lines = []
        second_of_pair = False
        for page in pages:
            sending = caller in page.senders
            # a message to oneself is in the list twice; the second one counts as received
            if sending and caller in page.receivers:
                sending = not second_of_pair
                second_of_pair = not second_of_pair
            color = "|c" if sending else "|g"
            others = page.receivers if sending else page.senders
            names = f"|n,{color}".join(obj.key for obj in others)
            # the date is in the time zone of the game; compare it with now in the same one
            when = datetime_format(page.date_created, timezone.get_current_timezone())
            lines.append(
                f"|w{when}|n {'an' if sending else 'von'} {color}{names}|n: {page.message}"
            )
        if lines:
            self.msg("Deine letzten Nachrichten:\n " + "\n ".join(lines))
        else:
            self.msg("Du hast noch keine Nachrichten geschickt oder bekommen.")

    def func(self):
        """
        Send a private message or list the latest ones. Does what the parent
        command does, with German switches and texts.

        """
        caller = self.caller
        sent = self.get_pages(sent=True)

        if "letzte" in self.switches:
            if sent:
                names = ", ".join(obj.key for obj in sent[0].receivers)
                self.msg(f"Deine letzte Nachricht ging an |c{names}|n: {sent[0].message}")
            else:
                self.msg("Du hast noch niemandem geschrieben.")
            return

        targets, message, number = [], None, None
        if self.rhs:
            for name in self.lhslist:
                target = caller.search(name)
                if not target:
                    return
                targets.append(target)
            message = self.rhs.strip()
        elif self.args and "liste" not in self.switches:
            first, _, rest = self.args.strip().partition(" ")
            found = caller.search(first, quiet=True) if rest else None
            if first.isnumeric():
                number = int(first)
            elif found:
                targets, message = [found[0]], rest.strip()
            else:
                # no account of that name: all of it is the text
                message = self.args.strip()

        if not message:
            pages = sorted(sent + self.get_pages(sent=False), key=lambda page: page.date_created)
            self.list_pages(pages, number)
            return

        # without a receiver, write to the one written to last
        targets = targets or (sent[0].receivers if sent else [])
        if not targets:
            self.msg("Wem willst du schreiben?")
            return
        allowed = [target for target in targets if target.access(caller, "msg")]
        for target in targets:
            if target not in allowed:
                self.msg(f"Du darfst {target.key} keine Nachricht schicken.")
        if not allowed:
            return
        if message.startswith(":"):
            message = f"{caller.key} {message.strip(':').strip()}"
        readers = " or ".join(f"id({obj.id})" for obj in allowed + [caller])
        create_message(
            caller,
            message,
            receivers=allowed,
            locks=(
                f"read:{readers} or perm(Admin);"
                f"delete:id({caller.id}) or perm(Admin);"
                f"edit:id({caller.id}) or perm(Admin)"
            ),
            tags=[("page", "comms")],
        )
        names = []
        for target in allowed:
            target.msg(f"|c{caller.key}|n |wschreibt dir:|n {message}")
            online = not hasattr(target, "sessions") or target.sessions.count()
            names.append(f"|c{target.key}|n" if online else f"|C{target.key}|n")
            if not online:
                self.msg(
                    f"{names[-1]} ist nicht angemeldet. Die Nachricht steht dann dort in der"
                    " Liste der Nachrichten."
                )
        self.msg(f"Du schreibst an {', '.join(names)}: '{message}'.")


class CmdPasswort(default_cmds.CmdPassword):
    """
    Dein Passwort ändern

    Verwendung:
      passwort <altes Passwort> = <neues Passwort>

    Ändert das Passwort deines Kontos. Wähle ein sicheres.
    """

    key = "passwort"
    aliases = []
    help_category = "Allgemein"

    def func(self):
        """Change the password, if the old one is right and the new one is good enough."""
        account = self.account
        if not self.rhs:
            self.msg("Verwendung: passwort <altes Passwort> = <neues Passwort>")
            return
        old, new = self.lhslist[0], self.rhslist[0]
        valid, error = account.validate_password(new)
        if not account.check_password(old):
            self.msg("Das alte Passwort stimmt nicht.")
        elif not valid:
            # Django says what is wrong, in the language of the game
            self.msg("\n".join(error.messages))
        else:
            account.set_password(new)
            account.save()
            self.msg("Passwort geändert.")
            logger.log_sec(
                f"Password Changed: {account} (Caller: {account}, IP: {self.session.address})."
            )


class CmdVerbindungen(default_cmds.CmdSessions):
    """
    Deine Verbindungen anzeigen

    Verwendung:
      verbindungen

    Zeigt alle Verbindungen, mit denen dein Konto gerade angemeldet ist.
    """

    key = "verbindungen"
    aliases = []
    help_category = "Allgemein"

    def func(self):
        """List the sessions of the account."""
        account = self.account
        table = self.styled_table("|wNr.", "|wProtokoll", "|wRechner", "|wFigur", "|wRaum")
        for session in sorted(account.sessions.all(), key=lambda sess: sess.sessid):
            puppet = account.get_puppet(session)
            address = session.address
            table.add_row(
                str(session.sessid),
                str(session.protocol_key),
                address[0] if isinstance(address, tuple) else address,
                puppet.key if puppet else "-",
                puppet.location.key if puppet and puppet.location else "-",
            )
        self.msg(f"|wDeine Verbindungen:|n\n{table}")


class CmdHilfe(default_cmds.CmdHelp):
    """
    Hilfe anzeigen

    Verwendung:
      hilfe
      hilfe <Thema, Befehl oder Rubrik>
      hilfe <Thema>/<Unterthema>
      hilfe <Thema>/<Unterthema>/<Unterthema> ...

    Ohne Angaben zeigt "hilfe" alle Hilfethemen, nach Rubriken geordnet.
    Große Themen können Unterthemen haben.
    """

    key = "hilfe"
    aliases = []
    help_category = "Allgemein"

    def format_help_entry(
        self,
        topic="",
        help_text="",
        aliases=None,
        suggested=None,
        subtopics=None,
        click_topics=True,
    ):
        """
        Evennia hook, laying out one help entry. Same layout as the parent
        method, with German labels and with links that call `hilfe`.

        Args:
            topic (str, optional): Title of the entry. Without it, the entry
                says that nothing was found.
            help_text (str, optional): Text of the entry.
            aliases (list, optional): Other names of the topic.
            suggested (list, optional): Other topics to suggest.
            subtopics (list, optional): Subtopics of this entry.
            click_topics (bool, optional): Make topics clickable.

        Returns:
            str: The entry, ready to send.

        """
        width = self.client_width()

        def grid(names, path=""):
            """Lay out topic names in columns, as links if wanted."""
            names = [
                (
                    f"|lc{self.key} {path}{name}|lt|w{path}{name}|n|le"
                    if click_topics
                    else f"|w{path}{name}|n"
                )
                for name in names
            ]
            return "\n  ".join(format_grid(names, width=width, line_prefix=self.index_topic_clr))

        separator = "|C" + "-" * width + "|n"
        title = f"|CHilfe zu |w{topic}|n" if topic else "|rKeine Hilfe gefunden|n"
        if aliases:
            title += " |C(auch: {}|C)|n".format("|C,|n ".join(f"|w{alias}|n" for alias in aliases))
        text = dedent(help_text.strip("\n")) if help_text else ""
        for pattern, german in _HELP_TEXTS:
            text = re.sub(pattern, german, text)
        parts = (
            separator,
            title,
            "\n" + text if text else "",
            "\n|CUnterthemen:|n\n  " + grid(subtopics, f"{topic}/") if subtopics else "",
            "\n|CWeitere Vorschläge:|n\n" + grid(sorted(suggested)) if suggested else "",
            separator,
        )
        return "\n".join(part.rstrip() for part in parts if part)

    def format_help_index(
        self, cmd_help_dict=None, db_help_dict=None, title_lone_category=False, click_topics=True
    ):
        """
        Evennia hook, laying out the list of all topics. The parent method
        does the work, once for the commands and once for the other topics;
        this adds the German headings between them.

        Args:
            cmd_help_dict (dict): `{"category": [topic, ...]}` for commands.
            db_help_dict (dict): The same for all other help topics.
            title_lone_category (bool, optional): Show the name of a category
                even if it is the only one.
            click_topics (bool, optional): Make topics clickable.

        Returns:
            str: The index, ready to send.

        """
        parts = []
        for heading, topics in (("Befehle", cmd_help_dict), ("Spiel & Welt", db_help_dict)):
            index = super().format_help_index(
                topics or {}, {}, title_lone_category, click_topics=click_topics
            )
            if index:
                # the parent's links call `help`
                parts.append((heading, str(index).replace("|lchelp ", f"|lc{self.key} ")))
        if len(parts) < 2:
            return "".join(index for _heading, index in parts)
        width = self.client_width()
        return "\n".join(
            f"{self.index_type_separator_clr}{pad(heading, width=width, fillchar='-')}"
            f"{self.index_topic_clr}\n{index}"
            for heading, index in parts
        )


class CmdRegistriere(default_cmds.CmdUnconnectedCreate):
    """
    Ein neues Konto anlegen

    Verwendung (vor dem Anmelden):
      registriere <Name> <Passwort>
      registriere "Name mit Leerzeichen" "Passwort mit Leerzeichen"

    Legt ein neues Konto an. Enthält der Name oder das Passwort Leerzeichen,
    setze es in doppelte Anführungszeichen.
    """

    key = "registriere"
    aliases = []
    help_category = "Allgemein"

    def at_pre_cmd(self):
        """
        Evennia hook, run before the command. Stops it if the game takes no
        new accounts.

        Returns:
            bool: True to stop the command.

        """
        if not settings.NEW_ACCOUNT_REGISTRATION_ENABLED:
            self.msg("Neue Konten können zurzeit nicht angelegt werden.")
            return True
        return default_cmds.MuxCommand.at_pre_cmd(self)

    def func(self):
        """
        Check the name, ask if it is meant like this, and create the account.
        Same steps as the parent command, with German texts.

        """
        session = self.caller
        account_class = class_from_module(settings.BASE_ACCOUNT_TYPECLASS)

        # parts in double quotes may hold spaces
        parts = [part.strip() for part in re.split(r"\"", self.args.strip()) if part.strip()]
        if len(parts) == 1:
            parts = parts[0].split(None, 1)
        if len(parts) != 2:
            session.msg(
                "\n Verwendung (ohne <>): registriere <Name> <Passwort>"
                "\nEnthält <Name> oder <Passwort> Leerzeichen, setze es in doppelte"
                " Anführungszeichen."
            )
            return
        typed, password = parts
        username = account_class.normalize_username(typed)
        if username != typed:
            session.msg(
                "Hinweis: Dein Name wurde bereinigt, überzählige Leerzeichen und leicht"
                " verwechselbare Zeichen sind entfernt."
            )

        answer = yield (
            f"Du willst ein Konto '{username}' mit dem Passwort '{password}' anlegen."
            "\nIst das so gewollt? [J]/N?"
        )
        if (answer or "").strip().lower() in ("n", "nein"):
            session.msg(
                "Abgebrochen. Enthält dein Name Leerzeichen, setze ihn in doppelte"
                " Anführungszeichen."
            )
            return

        account, errors = account_class.create(
            username=username, password=password, ip=session.address, session=session
        )
        if not account:
            session.msg("|R%s|n" % "\n".join(errors))
            return
        name = f'"{username}"' if " " in username else username
        session.msg(
            f"Das Konto '{username}' ist angelegt. Willkommen!"
            f"\n\nDu kannst dich jetzt mit 'connect {name} <dein Passwort>' anmelden."
        )


class GermanCmdSet(CmdSet):
    """
    German player commands. They are added next to the English ones. None
    of them shares an alias with an English command, as that would replace
    it: the short forms `"`, `'` and `:` stay with `say` and `pose`.

    """

    def at_cmdset_creation(self):
        """Populate the cmdset."""
        for command in (
            CmdSchau,
            CmdNimm,
            CmdLeg,
            CmdGib,
            CmdBesitz,
            CmdSag,
            CmdFluester,
            CmdMime,
            CmdBeschreibe,
            CmdKuerzel,
            CmdRechte,
            CmdHilfe,
            CmdGrammatik,
        ):
            self.add(command)


class GermanAccountCmdSet(CmdSet):
    """
    German commands of the account, for the `AccountCmdSet`. Players use
    them in the middle of the game just like those of the character.

    """

    def at_cmdset_creation(self):
        """Populate the cmdset."""
        for command in (
            CmdSchauKonto,
            CmdSpiele,
            CmdVerlasse,
            CmdErschaffe,
            CmdLoesche,
            CmdWer,
            CmdEnde,
            CmdNachricht,
            CmdPasswort,
            CmdVerbindungen,
            CmdHilfe,
        ):
            self.add(command)


class GermanUnloggedinCmdSet(CmdSet):
    """
    German commands before logging in, for the `UnloggedinCmdSet`.

    """

    def at_cmdset_creation(self):
        """Populate the cmdset."""
        self.add(CmdRegistriere)
