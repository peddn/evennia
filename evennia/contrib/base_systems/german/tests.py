"""
Tests for the German contrib.

"""

from datetime import datetime, timezone
from unittest import TestCase
from unittest.mock import patch

from django.test import override_settings
from django.utils.translation import trans_real

from evennia import (
    AccountDB,
    DefaultAccount,
    DefaultCharacter,
    DefaultExit,
    DefaultObject,
    DefaultRoom,
    create_help_entry,
    create_object,
    default_cmds,
    search_tag,
)
from evennia.accounts.accounts import CREATION_THROTTLE
from evennia.commands.cmdparser import cmdparser
from evennia.comms.models import Msg
from evennia.contrib.grid.extended_room.extended_room import ExtendedRoom
from evennia.utils.batchprocessors import BATCHCODE
from evennia.utils.test_resources import BaseEvenniaCommandTest

from .german import (
    CmdBeschreibe,
    CmdBesitz,
    CmdEnde,
    CmdErschaffe,
    CmdFluester,
    CmdGib,
    CmdGrammatik,
    CmdHilfe,
    CmdKuerzel,
    CmdLeg,
    CmdLoesche,
    CmdMime,
    CmdNachricht,
    CmdNimm,
    CmdPasswort,
    CmdRechte,
    CmdRegistriere,
    CmdSag,
    CmdSchau,
    CmdSchauKonto,
    CmdSpiele,
    CmdVerbindungen,
    CmdVerlasse,
    CmdWer,
    GermanAccountCmdSet,
    GermanAccountMixin,
    GermanCmdSet,
    GermanObjectMixin,
    GermanUnloggedinCmdSet,
)
from .grammar import matches_phrase, noun_phrase, strip_article


class TestNounPhrase(TestCase):
    """Pure grammar, no database."""

    def test_no_gender_gives_bare_noun(self):
        self.assertEqual(noun_phrase("Anna", case="akk"), "Anna")

    def test_indefinite_article_by_gender_and_case(self):
        self.assertEqual(noun_phrase("Apfel", "m"), "ein Apfel")
        self.assertEqual(noun_phrase("Apfel", "m", case="akk"), "einen Apfel")
        self.assertEqual(noun_phrase("Lampe", "f", case="dat"), "einer Lampe")
        self.assertEqual(noun_phrase("Schwert", "n", case="akk"), "ein Schwert")

    def test_definite_article(self):
        self.assertEqual(noun_phrase("Apfel", "m", case="akk", definite=True), "den Apfel")
        self.assertEqual(noun_phrase("Lampe", "f", case="dat", definite=True), "der Lampe")
        self.assertEqual(noun_phrase("Schwert", "n", case="dat", definite=True), "dem Schwert")

    def test_adjective_endings(self):
        dolch = dict(noun="Dolch", gender="m", adjective="rostig")
        self.assertEqual(noun_phrase(**dolch), "ein rostiger Dolch")
        self.assertEqual(noun_phrase(**dolch, case="akk"), "einen rostigen Dolch")
        self.assertEqual(noun_phrase(**dolch, definite=True), "der rostige Dolch")
        self.assertEqual(noun_phrase(**dolch, case="dat", definite=True), "dem rostigen Dolch")
        self.assertEqual(noun_phrase("Schwert", "n", adjective="alt"), "ein altes Schwert")
        self.assertEqual(
            noun_phrase("Lampe", "f", adjective="klein", case="akk"), "eine kleine Lampe"
        )

    def test_plural(self):
        apfel = dict(noun="Apfel", gender="m", plural="Äpfel")
        self.assertEqual(noun_phrase(**apfel, count=2), "zwei Äpfel")
        self.assertEqual(noun_phrase(**apfel, count=13), "13 Äpfel")
        self.assertEqual(noun_phrase(**apfel, count=3, case="dat"), "drei Äpfeln")
        self.assertEqual(noun_phrase(**apfel, count=2, definite=True), "die zwei Äpfel")
        self.assertEqual(noun_phrase("Lampe", "f", "Lampen", count=2, case="dat"), "zwei Lampen")
        self.assertEqual(noun_phrase("Messer", "n", count=2), "zwei Messer")

    def test_plural_adjective(self):
        dolch = dict(noun="Dolch", gender="m", plural="Dolche", adjective="rostig", count=2)
        self.assertEqual(noun_phrase(**dolch), "zwei rostige Dolche")
        self.assertEqual(noun_phrase(**dolch, case="dat"), "zwei rostigen Dolchen")
        self.assertEqual(noun_phrase(**dolch, definite=True), "die zwei rostigen Dolche")

    def test_oblique_form(self):
        drache = dict(noun="Drache", gender="m", oblique="Drachen")
        self.assertEqual(noun_phrase(**drache), "ein Drache")
        self.assertEqual(noun_phrase(**drache, case="akk"), "einen Drachen")
        self.assertEqual(noun_phrase(**drache, case="dat", definite=True), "dem Drachen")

    def test_several_adjectives(self):
        dolch = dict(noun="Dolch", gender="m", plural="Dolche", adjective="alt rostig")
        self.assertEqual(noun_phrase(**dolch), "ein alter rostiger Dolch")
        self.assertEqual(noun_phrase(**dolch, case="akk"), "einen alten rostigen Dolch")
        self.assertEqual(noun_phrase(**dolch, count=2), "zwei alte rostige Dolche")

    def test_genitive(self):
        self.assertEqual(noun_phrase("Dolch", "m", case="gen", definite=True), "des Dolchs")
        self.assertEqual(noun_phrase("Schloss", "n", case="gen"), "eines Schlosses")
        self.assertEqual(noun_phrase("Lampe", "f", case="gen", definite=True), "der Lampe")
        self.assertEqual(
            noun_phrase("Dolch", "m", adjective="rostig", case="gen"), "eines rostigen Dolchs"
        )
        self.assertEqual(
            noun_phrase("Drache", "m", oblique="Drachen", case="gen", definite=True), "des Drachen"
        )
        self.assertEqual(
            noun_phrase("Herz", "n", genitive="Herzens", case="gen", definite=True), "des Herzens"
        )
        self.assertEqual(noun_phrase("Herz", "n", genitive="Herzens", case="akk"), "ein Herz")
        self.assertEqual(noun_phrase("Anna", case="gen"), "Annas")
        self.assertEqual(noun_phrase("Hans", case="gen"), "Hans'")
        apfel = dict(noun="Apfel", gender="m", plural="Äpfel", adjective="rot", count=2, case="gen")
        self.assertEqual(noun_phrase(**apfel), "zwei roter Äpfel")
        self.assertEqual(noun_phrase(**apfel, definite=True), "der zwei roten Äpfel")

    def test_matches_phrase(self):
        dolch = dict(noun="Dolch", gender="m", plural="Dolche", adjective="alt rostig")
        for text in (
            "Dolch",
            "dolch",
            "rostigen Dolch",
            "alten rostigen Dolch",
            "rostiger alter Dolch",
            "Dolche",
            "rostigen Dolchen",
            "alten Dolchs",
            "rostigem Dolch",
        ):
            self.assertTrue(matches_phrase(text, **dolch), text)
        for text in ("roten Dolch", "rostigen", "Dolchx", "rostigen Dolch alten", ""):
            self.assertFalse(matches_phrase(text, **dolch), text)

    def test_matches_phrase_noun_forms(self):
        drache = dict(noun="Drache", gender="m", plural="Drachen", oblique="Drachen")
        self.assertTrue(matches_phrase("Drachen", **drache))
        self.assertTrue(matches_phrase("Herzens", "Herz", gender="n", genitive="Herzens"))
        self.assertFalse(matches_phrase("Lampes", "Lampe", gender="f", plural="Lampen"))
        self.assertTrue(matches_phrase("Annas", "Anna"))
        self.assertTrue(
            matches_phrase("altes Schwert aus Stahl", "Schwert aus Stahl", adjective="alt")
        )

    def test_empty_name(self):
        # a room on a map can have an empty key; searching must not fail on it
        self.assertEqual(noun_phrase("", count=2, case="dat"), "zwei ")
        self.assertFalse(matches_phrase("Tür", ""))
        self.assertFalse(matches_phrase("n", ""))
        self.assertFalse(matches_phrase("Tür", " "))

    def test_names_of_several_words(self):
        schwert = dict(noun="Schwert aus Stahl", gender="n", plural="Schwerter aus Stahl")
        self.assertEqual(noun_phrase(**schwert, case="gen"), "eines Schwerts aus Stahl")
        self.assertEqual(noun_phrase(**schwert, count=2, case="dat"), "zwei Schwertern aus Stahl")
        self.assertEqual(noun_phrase(**schwert, case="akk"), "ein Schwert aus Stahl")
        self.assertEqual(
            noun_phrase("Schloss am See", "n", case="gen", definite=True), "des Schlosses am See"
        )
        self.assertEqual(noun_phrase("Anna von Furtheim", case="gen"), "Annas von Furtheim")
        self.assertTrue(matches_phrase("Schwerts aus Stahl", **schwert))
        self.assertTrue(matches_phrase("Schwertern aus Stahl", **schwert))

    def test_strip_article(self):
        self.assertEqual(strip_article("den rostigen Dolch"), "rostigen Dolch")
        self.assertEqual(strip_article("Eine Lampe"), "Lampe")
        self.assertEqual(strip_article("Dolch"), "Dolch")
        self.assertEqual(strip_article("der"), "der")


class GermanObject(GermanObjectMixin, DefaultObject):
    """Test typeclass."""


class GermanPile(GermanObjectMixin, DefaultObject):
    """A pile of coins, as a game might write it: one object for many units."""

    def get_numbered_name(self, count, looker, **kwargs):
        text = f"{self.db.amount} {self.key}"
        return text if kwargs.get("return_string") else (text, text)

    def split_off(self, number):
        if number > self.db.amount:
            return None
        if number == self.db.amount:
            return self
        self.db.amount -= number
        # placed without the move hooks, or it would merge right back
        part = create_object(GermanPile, key=self.key)
        part.db.amount = number
        part.location = self.location
        return part

    def at_post_move(self, source_location, **kwargs):
        # merges with a pile that is already there
        for other in list(self.location.contents):
            if other is not self and isinstance(other, GermanPile):
                self.db.amount += other.db.amount
                other.delete()


class GermanCharacter(GermanObjectMixin, DefaultCharacter):
    """Test typeclass."""


class GermanRoom(GermanObjectMixin, DefaultRoom):
    """Test typeclass."""


class GermanExit(GermanObjectMixin, DefaultExit):
    """Test typeclass."""


class GermanExtendedRoom(GermanObjectMixin, ExtendedRoom):
    """Test typeclass, a room with details."""


class TestGermanUnloggedin(BaseEvenniaCommandTest):
    """Commands before logging in. The session is the caller there."""

    def setUp(self):
        super().setUp()
        # Evennia allows few new accounts from one address in a short time
        address = self.session.address
        CREATION_THROTTLE.remove(address[0] if isinstance(address, (tuple, list)) else address)

    def registriere(self, args, text=None, **kwargs):
        """Run `registriere` as a session that is not logged in."""
        return self.call(CmdRegistriere(), args, text, caller=self.session, **kwargs)

    def test_usage(self):
        usage = "Verwendung (ohne <>): registriere <Name> <Passwort>"
        self.registriere("", usage)
        self.registriere("Anna", usage)
        self.assertIn("in doppelte Anführungszeichen", self.registriere(""))

    @override_settings(NEW_ACCOUNT_REGISTRATION_ENABLED=False)
    def test_disabled(self):
        self.registriere("Anna geheimesWort77", "Neue Konten können zurzeit nicht angelegt werden.")
        self.assertFalse(AccountDB.objects.filter(username="Anna").exists())

    def question(self, args):
        """Run `registriere` up to its question and return that."""
        cmd = CmdRegistriere()
        cmd.caller = cmd.session = self.session
        cmd.args = args
        return next(cmd.func())

    def test_asks(self):
        self.assertEqual(
            self.question(" Anna geheimesWort77"),
            "Du willst ein Konto 'Anna' mit dem Passwort 'geheimesWort77' anlegen."
            "\nIst das so gewollt? [J]/N?",
        )
        self.assertIn(
            "ein Konto 'Anna Lena' mit dem Passwort 'geheimes Wort 77'",
            self.question(' "Anna    Lena" "geheimes Wort 77"'),
        )

    def test_creates(self):
        text = self.registriere("Anna geheimesWort77", inputs=["j"])
        self.assertIn("Das Konto 'Anna' ist angelegt. Willkommen!", text)
        self.assertIn("Du kannst dich jetzt mit 'connect Anna <dein Passwort>' anmelden.", text)
        self.assertTrue(AccountDB.objects.get(username="Anna").check_password("geheimesWort77"))

    def test_enter_alone_means_yes(self):
        self.registriere("Berta geheimesWort77", inputs=[""])
        self.assertTrue(AccountDB.objects.filter(username="Berta").exists())

    def test_no_aborts(self):
        for number, answer in enumerate(("n", "N", "nein", "Nein")):
            text = self.registriere(f"Clara{number} geheimesWort77", inputs=[answer])
            self.assertIn("Abgebrochen.", text)
            self.assertIn("Anführungszeichen", text)
        self.assertFalse(AccountDB.objects.filter(username__startswith="Clara").exists())

    def test_name_with_space(self):
        # Evennia's default rules for names allow no spaces, so creating is faked here
        with patch.object(DefaultAccount, "create", return_value=(self.account, [])) as create:
            text = self.registriere('"Anna Lena" "geheimes Wort 77"', inputs=["j"])
        self.assertEqual(create.call_args.kwargs["username"], "Anna Lena")
        self.assertEqual(create.call_args.kwargs["password"], "geheimes Wort 77")
        self.assertIn("mit 'connect \"Anna Lena\" <dein Passwort>' anmelden", text)
        # and for real, Evennia says what is wrong with such a name
        text = self.registriere('"Anna Lena" "geheimes Wort 77"', inputs=["j"])
        self.assertIn("Enter a valid username.", text)

    def test_normalized_name_is_announced(self):
        text = self.registriere('"Anna    Lena" geheimesWort77', inputs=["n"])
        self.assertIn("Hinweis: Dein Name wurde bereinigt", text)
        self.assertNotIn("Hinweis", self.registriere("Anna geheimesWort77", inputs=["n"]))

    def test_evennia_says_what_is_wrong(self):
        text = self.registriere("Dora 123", inputs=["j"])
        self.assertIn("This password is too short.", text)
        self.assertNotIn("angelegt", text)
        self.assertFalse(AccountDB.objects.filter(username="Dora").exists())

    def test_cmdset(self):
        cmdset = default_cmds.UnloggedinCmdSet()
        cmdset.at_cmdset_creation()
        cmdset.add(GermanUnloggedinCmdSet)
        for key in ("registriere", "create", "connect"):
            self.assertTrue(cmdset.get(key), key)
        self.assertEqual(CmdRegistriere.aliases, [])


class GermanAccount(GermanAccountMixin, DefaultAccount):
    """Test typeclass."""


class TestGermanAccount(BaseEvenniaCommandTest):
    """The account outside of a character: the screen for choosing one, and its commands."""

    account_typeclass = GermanAccount
    character_typeclass = GermanCharacter

    def setUp(self):
        super().setUp()
        self.account.characters.add(self.char1)
        self.char1.permissions.clear()

    def call_ooc(self, cmd, args, text=None, **kwargs):
        """Run a command as the account."""
        return self.call(cmd, args, text, caller=self.account, **kwargs)

    def test_overview(self):
        self.account.unpuppet_all()
        with self.settings(MAX_NR_CHARACTERS=3):
            text = self.account.at_look(target=self.account.characters, session=self.session)
        for part in (
            "Konto |gTestAccount|n (du spielst gerade keine Figur)",
            "|wVerbindungen:|n\n|w* 1|n telnet (",
            "|wDeine Figuren|n (1/3, |wspiele <Name>|n zum Spielen):\n - Char\n",
            "|werschaffe <Name> [= Beschreibung]|n",
            "|wlösche <Name>|n",
            "|wverlasse|n",
        ):
            self.assertIn(part, text)
        for english in ("Account |g", "session", "charcreate", "ic <name>", "Out-of-Character"):
            self.assertNotIn(english, text)

    def test_overview_counts_and_marks(self):
        self.account.permissions.remove("Developer")
        self.account.permissions.add("Player")
        self.char1.permissions.add("Builder")
        unfinished = create_object(GermanCharacter, key="x7Gh2", location=None)
        unfinished.db.chargen_step = "menunode_welcome"
        self.account.characters.add(unfinished)
        with self.settings(MAX_NR_CHARACTERS=3):
            text = self.account.at_look(target=self.account.characters, session=self.session)
        self.assertIn("(2/3, ", text)
        self.assertIn(" - |GChar|n [builder] (gespielt von dir in Verbindung 1)", text)
        self.assertIn(" - |Yin Arbeit|n (|werschaffe|n zum Weitermachen)", text)
        self.assertNotIn("x7Gh2", text)

    def test_overview_without_characters(self):
        text = self.account.at_look(target=[], session=self.session)
        self.assertIn("Du hast noch keine Figur. Erstelle eine mit |werschaffe|n.", text)
        # one object is simply looked at
        self.assertIn("Char", self.account.at_look(target=self.char1, session=self.session))

    def test_schau_as_account(self):
        self.account.unpuppet_all()
        with self.settings(AUTO_PUPPET_ON_LOGIN=False, MAX_NR_CHARACTERS=3):
            self.call_ooc(CmdSchauKonto(), "", "Konto TestAccount (du spielst gerade keine Figur)")
        with self.settings(AUTO_PUPPET_ON_LOGIN=True, MAX_NR_CHARACTERS=1):
            self.call_ooc(
                CmdSchauKonto(),
                "",
                "Du spielst gerade keine Figur.\nMit spiele kommst du zurück ins Spiel.",
            )

    def test_schau_of_the_character_wins(self):
        # as Evennia does it for `look`: the account's command only shows without a character
        self.assertLess(default_cmds.AccountCmdSet.priority, default_cmds.CharacterCmdSet.priority)
        self.assertEqual(CmdSchauKonto.key, CmdSchau.key)
        self.assertEqual(sorted(CmdSchauKonto.aliases), sorted(CmdSchau.aliases))

    def test_spiele_and_verlasse(self):
        with self.settings(AUTO_PUPPET_ON_LOGIN=False, MAX_NR_CHARACTERS=3):
            text = self.call_ooc(CmdVerlasse(), "", "Du verlässt deine Figur.")
            self.assertIn("Konto TestAccount", text)
            self.assertIsNone(self.account.get_puppet(self.session))
            self.call_ooc(CmdVerlasse(), "", "Du spielst gerade keine Figur.")
            self.call_ooc(CmdSpiele(), "Niemand", "Eine solche Figur hast du nicht.")
            self.call_ooc(CmdSpiele(), "Char", "You become Char.", receiver=self.char1)
            self.assertEqual(self.account.get_puppet(self.session), self.char1)
            # without a name: the one played last
            self.call_ooc(CmdVerlasse(), "", "Du verlässt deine Figur.")
            self.call_ooc(CmdSpiele(), "", "You become Char.", receiver=self.char1)

    def test_spiele_without_last_character(self):
        self.account.unpuppet_all()
        self.account.db._last_puppet = None
        self.call_ooc(CmdSpiele(), "", "Verwendung: spiele <Figur>")

    def test_verlasse_with_one_character(self):
        with self.settings(AUTO_PUPPET_ON_LOGIN=True, MAX_NR_CHARACTERS=1):
            text = self.call_ooc(CmdVerlasse(), "", "Du verlässt deine Figur.")
            self.assertIn("Mit spiele kommst du zurück ins Spiel.", text)
            self.assertNotIn("Konto TestAccount", text)

    def test_erschaffe(self):
        self.call_ooc(CmdErschaffe(), "", "Verwendung: erschaffe <Name> [= Beschreibung]")
        with self.settings(MAX_NR_CHARACTERS=3):
            self.call_ooc(
                CmdErschaffe(),
                "Tom = Ein großer Mann.",
                "Figur Tom erstellt. Mit spiele Tom betrittst du das Spiel als diese Figur.",
            )
        tom = [character for character in self.account.characters if character.key == "Tom"][0]
        self.assertEqual(tom.db.desc, "Ein großer Mann.")

    def test_loesche(self):
        self.call_ooc(CmdLoesche(), "", "Verwendung: lösche <Figur>")
        self.call_ooc(CmdLoesche(), "Niemand", "Eine solche Figur hast du nicht.")
        prompt = (
            "Das löscht 'Char' endgültig und lässt sich nicht rückgängig machen."
            " Fortfahren? ja/[nein]"
        )
        self.call_ooc(CmdLoesche(), "Char", prompt)
        answer = self.account.ndb._getinput._callback
        answer(self.account, prompt, "yes")
        self.assertIn(self.char1, self.account.characters)
        self.call_ooc(CmdLoesche(), "char", prompt)
        self.account.ndb._getinput._callback(self.account, prompt, "Ja")
        self.assertNotIn(self.char1, self.account.characters)
        self.assertIsNone(self.char1.pk)

    def test_loesche_refused(self):
        self.account.permissions.remove("Developer")
        self.account.permissions.add("Player")
        self.char1.locks.add("delete:none()")
        self.call_ooc(CmdLoesche(), "Char", "Du darfst diese Figur nicht löschen.")


class TestGermanCommands(BaseEvenniaCommandTest):
    """Mixin and commands against real objects."""

    object_typeclass = GermanObject
    character_typeclass = GermanCharacter
    room_typeclass = GermanRoom

    def setUp(self):
        super().setUp()
        self.obj1.key = "Dolch"
        self.obj1.set_grammar("m", "Dolche", "rostig")
        self.obj2.key = "Lampe"
        self.obj2.set_grammar("f", "Lampen")

    def test_numbered_name(self):
        name = self.obj1.get_numbered_name
        self.assertEqual(
            name(1, self.char2, case="akk", return_string=True), "einen rostigen Dolch"
        )
        self.assertEqual(name(2, self.char2), ("ein rostiger Dolch", "zwei rostige Dolche"))
        self.assertEqual(name(1, self.char2, no_article=True, return_string=True), "Dolch")

    def test_schau_room(self):
        create_object(GermanObject, key="Lampe", location=self.room1).set_grammar("f", "Lampen")
        create_object(GermanObject, key="Stein", location=self.room1)
        self.call(
            CmdSchau(),
            "",
            "Room\nroom_desc\nExits: out\nCharacters: Char\n"
            "You see: einen rostigen Dolch, zwei Lampen, and Stein",
            caller=self.char2,
        )

    def test_schau_room_characters(self):
        # characters get article and adjectives and are counted like things;
        # one without grammar, like a player's, keeps its bare name
        for adjective in ("grau", "braun", "braun"):
            rat = create_object(GermanCharacter, key="Ratte", location=self.room1)
            rat.set_grammar("f", "Ratten", adjective=adjective)
        text = self.room1.get_display_characters(self.char2)
        self.assertEqual(text, "|wCharacters:|n Char, zwei braune Ratten, and eine graue Ratte")

    def test_schau_room_translated(self):
        # the test settings have no translations, so they are switched on by hand
        trans_real.activate("de")
        self.addCleanup(trans_real.deactivate)
        create_object(GermanObject, key="Lampe", location=self.room1).set_grammar("f", "Lampen")
        create_object(GermanObject, key="Stein", location=self.room1)
        with (
            patch("evennia.objects.objects._", trans_real.gettext),
            patch("evennia.contrib.base_systems.german.german._", trans_real.gettext),
        ):
            self.call(
                CmdSchau(),
                "",
                "Room\nroom_desc\nAusgänge: out\nPersonen: Char\n"
                "Du siehst: einen rostigen Dolch, zwei Lampen und Stein",
                caller=self.char2,
            )

    def test_schau_object(self):
        self.obj1.db.desc = "Scharf ist er nicht mehr."
        for query in ("Dolch", "den Dolch", "den rostigen Dolch", "rostiger dolch"):
            self.call(CmdSchau(), query, "Dolch\nScharf ist er nicht mehr.", caller=self.char2)

    def test_search_several_adjectives(self):
        self.obj1.set_grammar("m", "Dolche", "alt rostig")
        for query in ("alten Dolch", "den rostigen Dolch", "alten rostigen Dolch"):
            self.assertEqual(self.char2.search(query), self.obj1)
        self.assertEqual(self.char2.search("rostigen alten Dolch"), self.obj1)
        self.assertEqual(self.char2.search("roten Dolch", quiet=True), [])

    def test_search_inflected_noun(self):
        for query in ("Dolche", "den rostigen Dolchen", "des Dolchs"):
            self.assertEqual(self.char2.search(query), self.obj1)

    def test_search_inflected_before_partial(self):
        # "Dolche" is also the beginning of "Dolchetui"
        etui = create_object(GermanObject, key="Dolchetui", location=self.room1)
        etui.set_grammar("n", "Dolchetuis")
        self.assertEqual(self.char2.search("Dolche"), self.obj1)
        self.assertEqual(self.char2.search("die rostigen Dolche"), self.obj1)
        # an exact name still comes first, a partial one still works
        self.assertEqual(self.char2.search("Dolchetui"), etui)
        self.assertEqual(self.char2.search("Dolchet"), etui)

    def test_things_are_grouped_by_name_and_grammar(self):
        for _ in range(2):
            create_object(GermanObject, key="Apfel", location=self.room1).set_grammar(
                "m", "Äpfel", "rot"
            )
        create_object(GermanObject, key="Apfel", location=self.room1)
        self.obj1.location = self.obj2.location = None
        self.assertEqual(
            self.room1.get_display_things(self.char2),
            "|wYou see:|n Apfel and zwei rote Äpfel",
        )

    def test_search_stores_nothing(self):
        self.assertEqual(self.obj1.aliases.all(), [])
        self.obj1.key = "Messer"
        self.assertEqual(self.char2.search("rostigen Messer"), self.obj1)
        self.assertEqual(self.char2.search("rostigen Dolch", quiet=True), [])

    def test_search_global_is_not_inflected(self):
        self.assertEqual(self.char2.search("Dolch", global_search=True), self.obj1)
        self.assertEqual(self.char2.search("rostigen Dolch", global_search=True, quiet=True), [])

    def test_search_numbered(self):
        second = create_object(GermanObject, key="Dolch", location=self.room1)
        second.set_grammar("m", "Dolche", "rostig")
        self.assertEqual(len(self.char2.search("rostigen Dolch", quiet=True)), 2)
        self.assertEqual(self.char2.search("Dolch-2"), second)

    def test_schau_takes_no_trailing_particle(self):
        self.call(CmdSchau(), "den Dolch an", "Could not find 'Dolch an'.", caller=self.char2)

    def test_schau_help_has_no_account_form(self):
        self.assertNotIn("*<Konto>", CmdSchau.__doc__)

    def test_set_grammar_stores_only_what_is_given(self):
        self.assertTrue(self.obj2.attributes.has("gender"))
        self.assertFalse(self.obj2.attributes.has("adjective"))
        self.obj1.set_grammar("m", "Dolche")
        self.assertFalse(self.obj1.attributes.has("adjective"))
        self.assertEqual(self.obj1.get_numbered_name(1, self.char2)[0], "ein Dolch")

    def test_grammatik_delete(self):
        self.call(CmdGrammatik(), "/löschen Dolch", "Grammatik von Dolch entfernt.")
        for name in ("gender", "plural", "adjective", "oblique", "genitive"):
            self.assertFalse(self.obj1.attributes.has(name), name)
        self.assertEqual(self.obj1.get_numbered_name(1, self.char2)[0], "Dolch")
        self.call(CmdGrammatik(), "/löschen Dolch = m", "Verwendung: grammatik")

    def test_schau_detail(self):
        room = create_object(GermanExtendedRoom, key="Markt")
        room.add_detail("brunnen", "Ein Becken aus grauem Stein.")
        self.char2.location = self.obj1.location = room
        self.call(CmdSchau(), "brunnen", "Ein Becken aus grauem Stein.", caller=self.char2)
        self.call(CmdSchau(), "den Brunnen", "Ein Becken aus grauem Stein.", caller=self.char2)
        self.call(CmdSchau(), "bru", "Ein Becken aus grauem Stein.", caller=self.char2)
        self.call(CmdSchau(), "einhorn", "Could not find 'einhorn'.", caller=self.char2)

    def test_schau_object_before_detail(self):
        room = create_object(GermanExtendedRoom, key="Markt")
        room.add_detail("dolch", "Ein Detail, kein Ding.")
        self.char2.location = self.obj1.location = room
        self.obj1.db.desc = "Scharf ist er nicht mehr."
        self.call(CmdSchau(), "Dolch", "Dolch\nScharf ist er nicht mehr.", caller=self.char2)
        # several objects ask which one is meant, the detail stays hidden
        create_object(GermanObject, key="Dolch", location=room)
        self.call(CmdSchau(), "Dolch", "More than one match for 'Dolch'", caller=self.char2)

    def test_schau_room_without_details(self):
        self.assertFalse(hasattr(self.room1, "get_detail"))
        self.call(CmdSchau(), "brunnen", "Could not find 'brunnen'.", caller=self.char2)

    def test_schau_searches_once(self):
        search = GermanCharacter.search
        with patch.object(GermanCharacter, "search", autospec=True, side_effect=search) as counted:
            self.call(CmdSchau(), "Dolch", "Dolch", caller=self.char2)
            self.call(CmdSchau(), "einhorn", "Could not find 'einhorn'.", caller=self.char2)
        self.assertEqual(counted.call_count, 2)

    def test_schau_alias(self):
        self.assertIn("b", CmdSchau.aliases)

    def test_schau_self_and_here(self):
        self.call(CmdSchau(), "mich", "Char2", caller=self.char2)
        self.call(CmdSchau(), "hier", "Room", caller=self.char2)

    def test_grammatik(self):
        self.call(CmdGrammatik(), "Lampe = f, Lampen, klein", "Lampe: eine kleine Lampe, zwei")
        self.assertEqual(self.obj2.adjective, "klein")
        self.call(CmdGrammatik(), "Lampe", "Lampe: eine kleine Lampe, zwei kleine Lampen")
        self.call(
            CmdGrammatik(), "Lampe = f, Lampen, alt klein, , Lampes", "Lampe: eine alte kleine"
        )
        self.assertEqual(self.obj2.genitive, "Lampes")
        self.call(CmdGrammatik(), "Lampe = x", "Das Geschlecht muss m, f oder n sein.")
        self.call(
            CmdGrammatik(),
            "",
            "Verwendung: grammatik <Gegenstand> = <Geschlecht>[, <Mehrzahl>[, <Adjektive>[, "
            "<Beugung>[, <Genitiv>]]]]",
        )

    def test_nimm(self):
        self.call(CmdNimm(), "", "Was willst du nehmen?", caller=self.char2)
        self.call(CmdNimm(), "einhorn", "Could not find 'einhorn'.", caller=self.char2)
        self.call(CmdNimm(), "mich", "Du kannst dich nicht selbst nehmen.", caller=self.char2)
        self.call(
            CmdNimm(), "den rostigen Dolch", "Du nimmst einen rostigen Dolch.", caller=self.char2
        )
        self.assertEqual(self.obj1.location, self.char2)
        # the others in the room see it happen
        self.call(
            CmdNimm(), "Lampe", "Char2 nimmt eine Lampe.", caller=self.char2, receiver=self.char1
        )

    def test_nimm_refused(self):
        self.obj1.locks.add("get:false()")
        self.call(CmdNimm(), "Dolch", "Das kannst du nicht nehmen.", caller=self.char2)
        self.obj1.db.get_err_msg = "Der Dolch steckt fest."
        self.call(CmdNimm(), "Dolch", "Der Dolch steckt fest.", caller=self.char2)
        self.assertEqual(self.obj1.location, self.room1)

    def test_nimm_several(self):
        for _ in range(3):
            create_object(GermanObject, key="Apfel", location=self.room1).set_grammar(
                "m", "Äpfel", "rot"
            )
        self.call(CmdNimm(), "2 Äpfel", "Du nimmst zwei rote Äpfel.", caller=self.char2)
        self.assertEqual(len(self.char2.contents), 2)

    def test_of_several_alike_one_is_taken(self):
        # without a number the commands do not ask which of two apples is meant
        for _ in range(3):
            create_object(GermanObject, key="Apfel", location=self.room1).set_grammar("m", "Äpfel")
        call = self.call
        call(CmdNimm(), "Apfel", "Du nimmst einen Apfel.", caller=self.char2)
        call(CmdNimm(), "Apfel", "Du nimmst einen Apfel.", caller=self.char2)
        self.assertEqual(len(self.char2.contents), 2)
        call(CmdLeg(), "Apfel", "Du legst einen Apfel ab.", caller=self.char2)
        call(CmdGib(), "Apfel an Char", "Du gibst Char einen Apfel.", caller=self.char2)
        self.assertEqual(len(self.char2.contents), 0)
        # things of different names are still asked about
        create_object(GermanObject, key="Apfelkuchen", location=self.room1)
        text = call(CmdNimm(), "Apfe", caller=self.char2)
        self.assertNotIn("Du nimmst", text)

    def test_leg(self):
        self.obj1.location = self.char2
        self.call(CmdLeg(), "", "Was willst du ablegen?", caller=self.char2)
        self.call(
            CmdLeg(), "Besen", "Du trägst nichts bei dir, das 'Besen' heißt.", caller=self.char2
        )
        self.call(CmdLeg(), "den Dolch", "Du legst einen rostigen Dolch ab.", caller=self.char2)
        self.assertEqual(self.obj1.location, self.room1)
        self.obj1.location = self.char2
        self.call(
            CmdLeg(),
            "Dolch",
            "Char2 legt einen rostigen Dolch ab.",
            caller=self.char2,
            receiver=self.char1,
        )

    def test_gib(self):
        self.obj1.location = self.obj2.location = self.char2
        self.call(CmdGib(), "Dolch", "Verwendung: gib <Gegenstand> an <Person>", caller=self.char2)
        self.call(CmdGib(), "Dolch an mich", "Du behältst einen rostigen Dolch.", caller=self.char2)
        self.call(
            CmdGib(), "den Dolch an Char", "Du gibst Char einen rostigen Dolch.", caller=self.char2
        )
        self.assertEqual(self.obj1.location, self.char1)
        self.call(
            CmdGib(),
            "Lampe = Char",
            "Char2 gibt dir eine Lampe.",
            caller=self.char2,
            receiver=self.char1,
        )

    def test_gib_uses_the_dative(self):
        haendler = create_object(GermanCharacter, key="Händler", location=self.room1)
        haendler.set_grammar("m", "Händler", "alt")
        self.obj1.location = self.char2
        self.call(
            CmdGib(),
            "Dolch an den Händler",
            "Du gibst dem alten Händler einen rostigen Dolch.",
            caller=self.char2,
        )

    def test_ausruestung(self):
        self.call(CmdBesitz(), "", "Du trägst nichts bei dir.", caller=self.char2)
        self.obj1.location = self.obj2.location = self.char2
        self.call(
            CmdBesitz(),
            "",
            "Du trägst bei dir: einen rostigen Dolch und eine Lampe.",
            caller=self.char2,
        )

    def pile(self, amount, location):
        """A pile of coins somewhere."""
        pile = create_object(GermanPile, key="Taler", location=location)
        pile.db.amount = amount
        return pile

    def test_piles_split_and_merge(self):
        ground = self.pile(1000, self.room1)
        call = self.call
        call(CmdNimm(), "2000 Taler", "So viel ist nicht da.", caller=self.char2)
        # a part of it: named as what moves, not as what it becomes
        call(CmdNimm(), "250 Taler", "Du nimmst 250 Taler.", caller=self.char2)
        self.assertEqual(ground.db.amount, 750)
        (purse,) = self.char2.contents
        self.assertEqual(purse.db.amount, 250)
        call(CmdNimm(), "50 Taler", "Du nimmst 50 Taler.", caller=self.char2)
        (purse,) = self.char2.contents
        self.assertEqual(purse.db.amount, 300)
        # without a number, or with all of them, the whole pile moves
        call(CmdNimm(), "Taler", "Du nimmst 700 Taler.", caller=self.char2)
        (purse,) = self.char2.contents
        self.assertEqual(purse.db.amount, 1000)
        self.assertFalse([obj for obj in self.room1.contents if isinstance(obj, GermanPile)])
        call(CmdLeg(), "5000 Taler", "So viel hast du nicht.", caller=self.char2)
        call(CmdLeg(), "100 Taler", "Du legst 100 Taler ab.", caller=self.char2)
        call(CmdLeg(), "1 Taler", "Du legst 1 Taler ab.", caller=self.char2)
        (ground,) = [obj for obj in self.room1.contents if isinstance(obj, GermanPile)]
        self.assertEqual((ground.db.amount, self.char2.contents[0].db.amount), (101, 899))

    def test_gib_a_part_of_a_pile(self):
        self.pile(1000, self.char2)
        self.pile(10, self.char1)
        call = self.call
        call(CmdGib(), "5000 Taler an Char", "So viel hast du nicht.", caller=self.char2)
        call(CmdGib(), "250 Taler an Char", "Du gibst Char 250 Taler.", caller=self.char2)
        self.assertEqual(self.char2.contents[0].db.amount, 750)
        (purse,) = self.char1.contents
        self.assertEqual(purse.db.amount, 260)
        call(
            CmdGib(),
            "Char 50 Taler",
            "Char2 gibt dir 50 Taler.",
            caller=self.char2,
            receiver=self.char1,
        )

    def test_gib_with_the_receiver_first(self):
        keeper = create_object(GermanCharacter, key="Wirt", location=self.room1)
        keeper.set_grammar("m", "Wirte", "dick")
        self.obj1.location = self.obj2.location = self.char2
        call = self.call
        call(
            CmdGib(),
            "dem dicken Wirt den Dolch",
            "Du gibst dem dicken Wirt einen rostigen Dolch.",
            caller=self.char2,
        )
        self.assertEqual(self.obj1.location, keeper)
        call(CmdGib(), "Wirt Lampe", "Du gibst dem dicken Wirt eine Lampe.", caller=self.char2)
        # several of the same, with a number
        for _ in range(3):
            create_object(GermanObject, key="Apfel", location=self.char2).set_grammar("m", "Äpfel")
        call(CmdGib(), "Wirt 2 Äpfel", "Du gibst dem dicken Wirt zwei Äpfel.", caller=self.char2)
        self.assertEqual(len(self.char2.contents), 1)
        # nobody of that name here, or nothing named after them
        usage = "Verwendung: gib <Gegenstand> an <Person>"
        call(CmdGib(), "Anna Apfel", usage, caller=self.char2)
        call(CmdGib(), "Wirt", usage, caller=self.char2)
        call(
            CmdGib(),
            "Wirt Besen",
            "Du trägst nichts bei dir, das 'Besen' heißt.",
            caller=self.char2,
        )

    def test_sag(self):
        self.call(CmdSag(), "", "Was willst du sagen?", caller=self.char2)
        self.call(CmdSag(), "Hallo", 'You say, "Hallo"', caller=self.char2)

    def test_sag_zu(self):
        keeper = create_object(GermanCharacter, key="Wirt", location=self.room1)
        keeper.set_grammar("m", "Wirte", "dick")
        create_object(GermanCharacter, key="Vielfraß", location=self.room1)
        heard = []
        keeper.at_msg_receive = lambda text=None, from_obj=None, **kwargs: heard.append(text)
        call = self.call
        # the name ends where the words name someone here, longest first
        call(CmdSag(), "zu Wirt angebot", 'Du sagst zum dicken Wirt: "angebot"', caller=self.char2)
        call(
            CmdSag(),
            "zu dem dicken Wirt Was ist  im Keller los?",
            'Du sagst zum dicken Wirt: "Was ist  im Keller los?"',
            caller=self.char2,
        )
        call(CmdSag(), "zum Wirt Hallo", 'Du sagst zum dicken Wirt: "Hallo"', caller=self.char2)
        call(CmdSag(), "ZU wirt Hallo", 'Du sagst zum dicken Wirt: "Hallo"', caller=self.char2)
        # the one spoken to and the others read their own sentence
        call(
            CmdSag(),
            "zu Wirt Hallo",
            'Char2 sagt zum dicken Wirt: "Hallo"',
            caller=self.char2,
            receiver=self.char1,
        )
        self.assertEqual(heard[-1], ('Char2 sagt zu dir: "|nHallo|n"', {"type": "say"}))
        # a name without article keeps none
        call(CmdSag(), "zu Char Hallo", 'Du sagst zu Char: "Hallo"', caller=self.char2)

    def test_sag_zu_falls_back_to_plain_speech(self):
        create_object(GermanCharacter, key="Vielfraß", location=self.room1)
        call = self.call
        # only full names count, not their beginnings
        call(CmdSag(), "zu viel gegessen", 'You say, "zu viel gegessen"', caller=self.char2)
        # nobody of that name here, nothing to say to them, or oneself
        call(CmdSag(), "zu Anna Hallo", 'You say, "zu Anna Hallo"', caller=self.char2)
        call(CmdSag(), "zu Char", 'You say, "zu Char"', caller=self.char2)
        call(CmdSag(), "zu Char2 Hallo", 'You say, "zu Char2 Hallo"', caller=self.char2)
        call(CmdSag(), "zusammen sind wir stark", 'You say, "zusammen', caller=self.char2)
        # two of the same name: plain speech rather than a guess
        for _ in range(2):
            create_object(GermanCharacter, key="Ratte", location=self.room1)
        call(CmdSag(), "zu Ratte Hallo", 'You say, "zu Ratte Hallo"', caller=self.char2)

    def test_sag_zu_passes_the_one_spoken_to_on(self):
        # a game reacts in `at_say`, which gets them as `receivers`
        with patch.object(GermanCharacter, "at_say") as at_say:
            self.call(CmdSag(), "zu Char Hallo", caller=self.char2)
        self.assertEqual(at_say.call_args.args, ("Hallo",))
        self.assertEqual(at_say.call_args.kwargs["receivers"], self.char1)

    def test_short_forms_stay_with_the_english_commands(self):
        # a command sharing an alias with another would replace it
        cmdset = default_cmds.CharacterCmdSet()
        cmdset.at_cmdset_creation()
        cmdset.add(GermanCmdSet)
        for key in ("say", "pose", "sag", "mime", "nick", "kürzel", "inventory", "get"):
            self.assertTrue(cmdset.get(key), key)
        self.assertEqual(CmdSag.aliases, ["sage"])
        self.assertEqual(CmdMime.aliases, [])

    def test_sag_and_mime_need_a_space(self):
        # unlike `say` and `pose`, which allow `"Hallo` and `:lacht`
        cmdset = default_cmds.CharacterCmdSet()
        cmdset.at_cmdset_creation()
        cmdset.add(GermanCmdSet)
        for raw in ("sagt Hallo", "sagenhaft", "sageHallo", "mimen wir", "mimelacht"):
            self.assertEqual(cmdparser(raw, cmdset, self.char2), [], raw)
        for raw, key in (("sag Hallo", "sag"), ("sage Hallo", "sag"), ("mime lacht", "mime")):
            self.assertEqual([match[2].key for match in cmdparser(raw, cmdset, self.char2)], [key])
        self.assertTrue(cmdparser('"Hallo', cmdset, self.char2))
        self.assertTrue(cmdparser(":lacht", cmdset, self.char2))

    def test_sag_and_fluester_translated(self):
        # Evennia builds these sentences itself; the German comes from its translation
        trans_real.activate("de")
        self.addCleanup(trans_real.deactivate)
        with patch("evennia.objects.objects._", trans_real.gettext):
            self.call(CmdSag(), "Hallo", 'Du sagst: "Hallo"', caller=self.char2)
            self.call(
                CmdSag(), "Hallo", 'Char2 sagt: "Hallo"', caller=self.char2, receiver=self.char1
            )
            self.call(
                CmdFluester(), "Char = Psst", 'Du flüsterst Char zu: "Psst"', caller=self.char2
            )
            self.call(
                CmdFluester(),
                "Char = Psst",
                'Char2 flüstert dir zu: "Psst"',
                caller=self.char2,
                receiver=self.char1,
            )

    def test_fluester_usage(self):
        self.call(CmdFluester(), "Char", "Verwendung: flüster <Person> = <Text>", caller=self.char2)

    def test_mime(self):
        self.call(CmdMime(), "", "Was willst du tun?", caller=self.char2)
        self.call(CmdMime(), "lächelt.", "Char2 lächelt.", caller=self.char2)

    def test_beschreibe(self):
        self.call(CmdBeschreibe(), "", "Du musst eine Beschreibung angeben.", caller=self.char2)
        self.call(
            CmdBeschreibe(), "Groß und hager.", "Deine Beschreibung ist gesetzt.", caller=self.char2
        )
        self.assertEqual(self.char2.db.desc, "Groß und hager.")

    def test_rechte(self):
        self.call(CmdRechte(), "", "Rangfolge der Berechtigungen", caller=self.char2)

    def test_kuerzel_set_show_list(self):
        call = lambda args, text, **kw: self.call(CmdKuerzel(), args, text, caller=self.char2, **kw)
        call("", "Keine Kürzel festgelegt.")
        call("= sag Hallo", "Verwendung: kürzel[/Schalter] <Kürzel> = <Ersetzung>")
        call("hi = sag Hallo", "Eingabe-Kürzel 'hi' steht jetzt für 'sag Hallo'.")
        self.assertEqual(self.char2.nicks.nickreplace("hi", categories=("inputline",)), "sag Hallo")
        call("hi = sag Hallo", "Dieses Eingabe-Kürzel gibt es schon.")
        call(
            "hi = sag Moin", "Eingabe-Kürzel 'hi' steht jetzt für 'sag Moin' (vorher 'sag Hallo')."
        )
        call("hi", "Eingabe-Kürzel: 'hi' -> 'sag Moin'")
        call("ho", "Kein Kürzel beginnt mit 'ho'.")
        call("hi = hi", "Ein Kürzel für sich selbst ergibt keinen Sinn.")
        call(
            "/objekt tom = der große Mann", "Objekt-Kürzel 'tom' steht jetzt für 'der große Mann'."
        )
        call("", "Festgelegte Kürzel:")
        call("/liste", "Festgelegte Kürzel:")
        call(
            "bau $1 = create",
            "Im Kürzel und in der Ersetzung müssen dieselben $-Platzhalter stehen.",
        )

    def test_kuerzel_delete(self):
        call = lambda args, text: self.call(CmdKuerzel(), args, text, caller=self.char2)
        call("hi = sag Hallo", "Eingabe-Kürzel 'hi'")
        call("ho = sag Ho", "Eingabe-Kürzel 'ho'")
        call("/löschen", "Verwendung: kürzel/löschen <Kürzel> oder <Nummer>")
        call("/löschen 7", "Diese Nummer gibt es nicht. Die Liste zeigt 'kürzel'.")
        call("/löschen nix", "Kein passendes Kürzel gefunden.")
        call("/löschen hi", "Eingabe-Kürzel gelöscht: 'hi' -> 'sag Hallo'.")
        call("/löschen 1", "Eingabe-Kürzel gelöscht: 'ho' -> 'sag Ho'.")
        call("x = y", "Eingabe-Kürzel 'x'")
        call("/leeren", "Alle Kürzel gelöscht.")
        self.assertFalse(self.char2.nicks.get(category="inputline"))

    def test_wer(self):
        self.call(CmdWer(), "", "Konten:", caller=self.account)
        text = self.call(CmdWer(), "", caller=self.account)
        self.assertIn("Angemeldet seit", text)
        self.assertNotIn("Account Name", text)
        self.assertIn("angemeldet.", text)

    def test_ende(self):
        self.call(CmdEnde(), "", "Verbindung wird getrennt. Bis bald!", caller=self.account)

    def hilfe(self, args):
        """Run `hilfe` with all commands of a character, return what it sends."""

        class CmdHilfeUnpaged(CmdHilfe):
            """Sends the text at once instead of page by page."""

            help_more = False

        cmdset = default_cmds.CharacterCmdSet()
        cmdset.at_cmdset_creation()
        cmdset.add(GermanCmdSet)
        return self.call(CmdHilfeUnpaged(), args, caller=self.char2, cmdset=cmdset)

    def test_hilfe_index(self):
        text = self.hilfe("")
        self.assertIn("-- Allgemein ", text)
        self.assertIn("schau", text)
        self.assertNotIn("Commands", text)
        create_help_entry("kampf", "So wird gekämpft.", category="Regeln")
        text = self.hilfe("")
        for part in ("Befehle", "Spiel & Welt", "kampf", "-- General "):
            self.assertIn(part, text)
        self.assertNotIn("Commands", text)
        self.assertNotIn("Game & World", text)
        self.assertLess(text.index("Befehle"), text.index("schau"))
        self.assertLess(text.index("Spiel & Welt"), text.index("kampf"))

    def test_hilfe_command(self):
        text = self.hilfe("schau")
        self.assertIn("Hilfe zu schau (auch: ", text)
        self.assertIn("Umgebung oder Gegenstand ansehen", text)
        self.assertNotIn("Help for", text)
        self.assertNotIn("aliases", text)
        self.assertIn("Hilfe zu hilfe", self.hilfe("hilfe"))
        # English commands are found as well
        self.assertIn("Hilfe zu look", self.hilfe("look"))

    def test_hilfe_category(self):
        text = self.hilfe("allgemein")
        self.assertIn("-- Allgemein ", text)
        self.assertIn("nimm", text)
        self.assertNotIn("look", text)

    def test_hilfe_nothing_found(self):
        text = self.hilfe("qqxxzz")
        self.assertIn("Keine Hilfe gefunden", text)
        self.assertIn("Es gibt kein Hilfethema zu 'qqxxzz'.", text)
        self.assertNotIn("There is no", text)
        # a word that only occurs inside a help text
        text = self.hilfe("Aufenthaltsort")
        self.assertIn("In den Texten der Vorschläge unten kommt es aber vor.", text)
        self.assertIn("Weitere Vorschläge:", text)
        self.assertNotIn("But matches", text)

    def test_hilfe_subtopics(self):
        create_help_entry(
            "kampf",
            "So wird gekämpft.\n\n# subtopics\n\n## waffen\n\nSchwerter und Dolche.",
            category="Regeln",
        )
        text = self.hilfe("kampf")
        self.assertIn("Hilfe zu kampf", text)
        self.assertIn("Unterthemen:", text)
        self.assertIn("kampf/waffen", text)
        text = self.hilfe("kampf/waffen")
        self.assertIn("Hilfe zu kampf/waffen", text)
        self.assertIn("Schwerter und Dolche.", text)
        text = self.hilfe("kampf/rüstung")
        self.assertIn("Kein Hilfeeintrag zu 'kampf/rüstung' gefunden.", text)
        self.assertNotIn("No help entry", text)

    def test_hilfe_links_call_hilfe(self):
        cmd = CmdHilfe()
        cmd.session = None
        entry = cmd.format_help_entry("kampf", "Text", subtopics=["waffen"], suggested=["nimm"])
        self.assertIn("|lchilfe kampf/waffen|lt", entry)
        self.assertIn("|lchilfe nimm|lt", entry)
        self.assertNotIn("|lchelp", entry)
        plain = cmd.format_help_entry("kampf", "Text", suggested=["nimm"], click_topics=False)
        self.assertNotIn("|lc", plain)
        index = cmd.format_help_index({"allgemein": ["nimm"]}, {"regeln": ["kampf"]})
        self.assertIn("|lchilfe nimm|lt", index)
        self.assertIn("|lchilfe kampf|lt", index)
        self.assertNotIn("|lchelp", index)

    def test_nachricht(self):
        call = lambda args, text, **kwargs: self.call(
            CmdNachricht(), args, text, caller=self.account, **kwargs
        )
        call("", "Du hast noch keine Nachrichten geschickt oder bekommen.")
        call("/letzte", "Du hast noch niemandem geschrieben.")
        call("Hallo", "Wem willst du schreiben?")
        call(
            "TestAccount2 = Hallo",
            "TestAccount2 ist nicht angemeldet. Die Nachricht steht dann dort in der Liste der"
            " Nachrichten.|Du schreibst an TestAccount2: 'Hallo'.",
        )
        page = Msg.objects.get(db_tags__db_key="page", db_tags__db_category="comms")
        self.assertEqual(page.senders, [self.account])
        self.assertEqual(page.receivers, [self.account2])
        # no equal sign, and no receiver at all: the one written to last
        call("TestAccount2 wie geht es", "TestAccount2 ist nicht angemeldet")
        call("bist du da", "TestAccount2 ist nicht angemeldet")
        call("/letzte", "Deine letzte Nachricht ging an TestAccount2: bist du da")
        text = call("", "Deine letzten Nachrichten:")
        for part in ("an TestAccount2: Hallo", "an TestAccount2: wie geht es", "bist du da"):
            self.assertIn(part, text)
        self.assertNotIn("Hallo", call("2", "Deine letzten Nachrichten:"))
        self.assertIn("Hallo", call("/liste", "Deine letzten Nachrichten:"))
        # the other side
        text = self.call(CmdNachricht(), "", "Deine letzten Nachrichten:", caller=self.account2)
        self.assertIn("von TestAccount: Hallo", text)
        call("Niemand = Hallo", "Could not find 'Niemand'.")

    def test_nachricht_arrives(self):
        self.call(
            CmdNachricht(),
            "TestAccount = Hallo",
            "TestAccount2 schreibt dir: Hallo",
            caller=self.account2,
            receiver=self.account,
        )
        self.call(
            CmdNachricht(),
            "TestAccount = :winkt",
            "TestAccount2 schreibt dir: TestAccount2 winkt",
            caller=self.account2,
            receiver=self.account,
        )
        # the receiver has a session, so nothing is said about being offline
        self.call(
            CmdNachricht(),
            "TestAccount = Hallo",
            "Du schreibst an TestAccount: 'Hallo'.",
            caller=self.account2,
        )

    @override_settings(TIME_ZONE="Europe/Berlin")
    def test_nachricht_times_are_local(self):
        def listed(sent, now):
            """List one message sent at one time (UTC), looked at at another."""
            Msg.objects.all().delete()
            self.call(CmdNachricht(), "TestAccount2 = Hallo", caller=self.account)
            page = Msg.objects.get()
            page.db_date_created = datetime(*sent, tzinfo=timezone.utc)
            page.save()
            with patch("evennia.utils.utils.timezone.now") as mock_now:
                mock_now.return_value = datetime(*now, tzinfo=timezone.utc)
                return self.call(CmdNachricht(), "", caller=self.account)

        # Berlin is an hour ahead in winter: sent at 14:10, read at 16:30
        self.assertIn(" 14:10 an ", listed((2026, 12, 7, 13, 10), (2026, 12, 7, 15, 30)))
        # within the hour, with seconds
        self.assertIn(" 16:10:00 an ", listed((2026, 12, 7, 15, 10), (2026, 12, 7, 15, 30)))
        # sent at 23:30, read at 0:30 the next day, which is still the same day in UTC
        self.assertIn(" Dec 6 an ", listed((2026, 12, 6, 22, 30), (2026, 12, 6, 23, 30)))

    def test_nachricht_refused(self):
        self.account2.locks.add("msg:false()")
        self.call(
            CmdNachricht(),
            "TestAccount2 = Hallo",
            "Du darfst TestAccount2 keine Nachricht schicken.",
            caller=self.account,
        )
        self.assertFalse(Msg.objects.filter(db_tags__db_key="page").exists())

    def test_passwort(self):
        call = lambda args, text: self.call(CmdPasswort(), args, text, caller=self.account)
        call("", "Verwendung: passwort <altes Passwort> = <neues Passwort>")
        call("falsch = neuespasswort99", "Das alte Passwort stimmt nicht.")
        call("testpassword = 123", "This password is too short.")
        self.assertTrue(self.account.check_password("testpassword"))
        call("testpassword = neuespasswort99", "Passwort geändert.")
        self.assertTrue(self.account.check_password("neuespasswort99"))

    def test_passwort_says_each_fault_once(self):
        text = self.call(CmdPasswort(), "testpassword = 123", caller=self.account)
        self.assertEqual(text.count("This password is too short."), 1)
        self.assertGreater(len(text.split("\n")), 1)

    def test_verbindungen(self):
        text = self.call(CmdVerbindungen(), "", "Deine Verbindungen:", caller=self.account)
        for part in ("Nr.", "Protokoll", "Rechner", "Figur", "Raum", "Char", "Room"):
            self.assertIn(part, text)
        self.assertEqual(text.count("Deine Verbindungen:"), 1)

    def test_package_offers_all_commands(self):
        from evennia.contrib.base_systems import german

        for cmdset in (GermanCmdSet(), GermanAccountCmdSet(), GermanUnloggedinCmdSet()):
            cmdset.at_cmdset_creation()
            for command in cmdset.commands:
                name = type(command).__name__
                self.assertIs(getattr(german, name, None), type(command), name)

    def test_account_cmdset(self):
        cmdset = default_cmds.AccountCmdSet()
        cmdset.at_cmdset_creation()
        cmdset.add(GermanAccountCmdSet)
        german = ("wer", "ende", "hilfe", "nachricht", "passwort", "verbindungen")
        german += ("schau", "spiele", "verlasse", "erschaffe", "lösche")
        for key in german + (
            "who",
            "quit",
            "help",
            "page",
            "password",
            "look",
            "ic",
            "ooc",
            "charcreate",
        ):
            self.assertTrue(cmdset.get(key), key)

    def test_cmdset_has_all_commands(self):
        cmdset = GermanCmdSet()
        cmdset.at_cmdset_creation()
        keys = sorted(cmd.key for cmd in cmdset.commands)
        self.assertEqual(
            keys,
            [
                "beschreibe",
                "besitz",
                "flüster",
                "gib",
                "grammatik",
                "hilfe",
                "kürzel",
                "leg",
                "mime",
                "nimm",
                "rechte",
                "sag",
                "schau",
            ],
        )
        for cmd in cmdset.commands:
            self.assertNotIn("Usage", cmd.__doc__, cmd.key)

    @override_settings(
        BASE_OBJECT_TYPECLASS=f"{__name__}.GermanObject",
        BASE_CHARACTER_TYPECLASS=f"{__name__}.GermanCharacter",
        BASE_ROOM_TYPECLASS=f"{__name__}.GermanRoom",
        BASE_EXIT_TYPECLASS=f"{__name__}.GermanExit",
    )
    def test_example_world(self):
        codes = BATCHCODE.parse_file("base_systems.german.example_world")
        # without the German commands it stops with a hint and builds nothing
        error = BATCHCODE.code_exec(codes[-1], extra_environ={"caller": self.char2})
        self.assertIn("GermanCmdSet", error)
        self.assertEqual(search_tag("german_example").count(), 0)

        self.char2.cmdset.add(GermanCmdSet)
        for code in codes:
            self.assertIsNone(BATCHCODE.code_exec(code, extra_environ={"caller": self.char2}))
        # it leaves nothing behind on the caller and stores no empty descriptions
        self.assertNotIn("german", str(self.char2.cmdset_storage).lower())
        schwert = search_tag("german_example").get(db_key="Schwert")
        self.assertFalse(schwert.attributes.has("desc"))
        self.call(
            CmdSchau(),
            "",
            "Marktplatz\nEin staubiger Platz unter alten Linden.\nExits: Norden\n"
            "You see: drei rote Äpfel, einen alten rostigen Dolch, zwei Lampen, Stein, "
            "and eine schwere Truhe",
            caller=self.char2,
        )
        self.char2.execute_cmd("norden")
        self.call(CmdSchau(), "den kleinen Drachen", "Drache\nEr döst", caller=self.char2)
