# German commands and grammar

Contribution by peddn, 2026

German versions of player commands that work next to the English ones, with
grammatically correct names for the things they mention: "Du siehst: einen
rostigen Dolch, zwei Lampen und eine Truhe."

| Command        | Replaces     | Notes                                                |
| -------------- | ------------ | ---------------------------------------------------- |
| `schau`        | `look`       | aliases `schaue`, `sieh`, `betrachte`, `b`           |
| `nimm`         | `get`        | alias `nehme`; `nimm 2 Äpfel` takes several          |
| `leg`          | `drop`       | alias `lege`                                         |
| `gib`          | `give`       | alias `gebe`; `gib <thing> an <person>` or `gib <person> <thing>` |
| `besitz`       | `inventory`  | alias `bes`                                          |
| `sag`          | `say`        | alias `sage`; `sag zu <person> <text>` addresses one |
| `flüster`      | `whisper`    | alias `flüstere`; `flüster <person> = <text>`        |
| `mime`         | `pose`       |                                                      |
| `beschreibe`   | `setdesc`    |                                                      |
| `kürzel`       | `nick`       | switches `/objekt`, `/konto`, `/löschen`, `/leeren`  |
| `rechte`       | `access`     |                                                      |
| `wer`          | `who`        | account command, see Installation                    |
| `ende`         | `quit`       | alias `beenden`; account command, see Installation   |
| `schau`        | `look`       | account command: the screen for choosing a character |
| `spiele`       | `ic`         | account command; `spiele <character>`                |
| `verlasse`     | `ooc`        | account command                                      |
| `erschaffe`    | `charcreate` | account command; `erschaffe <name> [= description]`  |
| `lösche`       | `chardelete` | account command; asks, and only `ja` deletes         |
| `nachricht`    | `page`       | account command; switches `/letzte`, `/liste`        |
| `passwort`     | `password`   | account command                                      |
| `verbindungen` | `sessions`   | account command                                      |
| `hilfe`        | `help`       | character and account command; `?` stays with `help` |
| `registriere`  | `create`     | before logging in, see Installation                  |
| `grammatik`    | -            | builders set, show and remove an object's grammar    |

`nimm`, `leg` and `gib` take a number: `nimm 2 Äpfel` moves two things of the
same name. If the one thing found is a pile, an object that stands for many
units like coins, the number takes a part of it: `gib Wirt 250 Taler`. A pile
is any object with a method `split_off(number)`, which returns an object
holding just that many units (itself for all of them, a new object next to it
for fewer) or None if it has not that many. The commands name what they move
before moving it, so a pile is free to merge with another where it arrives.

The English commands stay available next to these. A command that shares
an alias with another would replace it, so none of the German commands does:
the short forms `"`, `'` and `:` stay with `say` and `pose`. With
`LANGUAGE_CODE = "de"` they answer in German all the same, because Evennia
builds those sentences itself.

Things are named in the case the sentence needs: "Du nimmst einen rostigen
Dolch", "Du gibst dem alten Händler einen rostigen Dolch".

Players can search with articles and inflected forms (`schau den rostigen
Dolch`, `schau die Dolche`) and use `ich`, `mich`, `mir` and `hier` like `me`
and `here`.

`schau` also shows details of rooms that have a `get_detail` method, like
the rooms of the `extended_room` contrib: `schau brunnen`.

## Installation

Add the mixin to `ObjectParent`, which all your objects, characters, rooms
and exits inherit from:

```python
# in mygame/typeclasses/objects.py
from evennia.contrib.base_systems.german import GermanObjectMixin

class ObjectParent(GermanObjectMixin):
    ...
```

Add the commands. Those of the character, those of the account and those
used before logging in go into their own command sets:

```python
# in mygame/commands/default_cmdsets.py
from evennia.contrib.base_systems.german import (
    GermanAccountCmdSet,
    GermanCmdSet,
    GermanUnloggedinCmdSet,
)

class CharacterCmdSet(default_cmds.CharacterCmdSet):
    def at_cmdset_creation(self):
        super().at_cmdset_creation()
        self.add(GermanCmdSet)

class AccountCmdSet(default_cmds.AccountCmdSet):
    def at_cmdset_creation(self):
        super().at_cmdset_creation()
        self.add(GermanAccountCmdSet)

class UnloggedinCmdSet(default_cmds.UnloggedinCmdSet):
    def at_cmdset_creation(self):
        super().at_cmdset_creation()
        self.add(GermanUnloggedinCmdSet)
```

For games where players choose between several characters after logging
in (`AUTO_PUPPET_ON_LOGIN = False`), add the mixin for accounts as well. It
turns the screen for choosing a character into German:

```python
# in mygame/typeclasses/accounts.py
from evennia.contrib.base_systems.german import GermanAccountMixin

class Account(GermanAccountMixin, DefaultAccount):
    ...
```

The screen lists characters that carry a `chargen_step` Attribute as
unfinished, as the `character_creator` contrib marks them. To use that
contrib's menu, give `erschaffe` its `ContribCmdCharCreate` as parent in
your game and write the menu in German.

### Recommended settings

The contrib only adds what Evennia cannot do itself. For the full effect,
let Evennia do the rest:

```python
# in mygame/server/conf/settings.py

# Evennia's own German texts, like "Ausgänge:", "Du siehst:", "Kann 'Besen'
# nicht finden." and the sentences of `sag` and `flüster`
USE_I18N = True
LANGUAGE_CODE = "de"

# pick one of several same-named things as "2. Apfel" instead of "Apfel-2"
SEARCH_MULTIMATCH_REGEX = r"^(?P<number>[0-9]+)\.\s*(?P<name>.*)(?P<args>)$"
SEARCH_MULTIMATCH_TEMPLATE = " {number}. {name}{aliases}{info}\n"
```

Without the first two, the room description keeps Evennia's English labels
("You see: einen rostigen Dolch") and `sag` answers "You say, ...": Evennia
builds those sentences itself, the contrib only adds the German command. With the last two, players can type `schau
den 2. Apfel`; note that these apply to all commands of the game and replace
the `Apfel-2` form.

## Example world

With the mixin and the commands in place and the server reloaded, build a
small test area and get moved there:

    batchcode base_systems.german.example_world

Remove it again with `py [o.delete() for o in evennia.search_tag("german_example")]`.

## Grammar

German articles and endings cannot be guessed, so every object needs its
grammar set once. The key is the bare noun in nominative singular.

```python
dolch = create_object(Object, key="Dolch")
dolch.set_grammar("m", "Dolche", "alt rostig")         # gender, plural, adjective stems
drache.set_grammar("m", "Drachen", oblique="Drachen")  # der Drache, den Drachen
herz.set_grammar("n", "Herzen", genitive="Herzens")    # only for irregular genitives
```

Without `genitive`, the genitive is the `oblique` form or else the noun with
"-s" ("-es" after s, ß, x, z); feminine nouns stay unchanged.

In a name of several words, the first word is the noun that gets inflected:
"Schwert aus Stahl" becomes "des Schwerts aus Stahl". Adjectives do not
belong in the key, they go into the grammar.

In-game, builders use `grammatik Dolch = m, Dolche, alt rostig`, and
`grammatik/löschen Dolch` (or `set_grammar()` without arguments) to remove it
again without a trace. An object without
a gender is shown without article, as proper names should be.

Your own commands get inflected names from the standard Evennia hook:

```python
obj.get_numbered_name(1, looker, case="akk", return_string=True)                 # einen alten rostigen Dolch
obj.get_numbered_name(1, looker, case="gen", definite=True, return_string=True)  # des alten rostigen Dolchs
obj.get_numbered_name(3, looker, case="dat", return_string=True)                 # drei alten rostigen Dolchen
```

The grammar itself is available as the plain function `grammar.noun_phrase`.

## Working with other contribs

The mixin overrides these hooks: `get_numbered_name`, the search hooks
`get_search_query_replacement`, `get_search_direct_match` and
`get_search_result`, and `get_display_things`. It combines with anything
that leaves those alone, for example the `wilderness`, `xyzgrid` and
`extended_room` rooms. Contribs that override the same hooks, like
`rpsystem` and `clothing`, need to be merged by hand.

## Limitations

- Inflected forms are found among the things nearby. They are worked out
  when searching and not stored. Global searches use the plain key, and so do
  multimatch numbers: `2. Dolch` (or `Dolch-2`), not `2. rostigen Dolch`.
- Commands follow Evennia's form of a command word and its arguments.
  Trailing verb particles are not understood: `schau Dolch`, not `schau
  den Dolch an`.
- Give adjective stems as they look before an ending: "hoh" for "hoch",
  "teur" for "teuer", "dunkl" for "dunkel".
- English default commands keep working, but they do not ask for a case and
  so get the nominative, which is often wrong: "You pick up ein rostiger
  Dolch." Use the German commands instead.
- Of the account commands the channel commands, `option` and a few more
  are still English, as are the builder and admin commands. Before logging
  in, only `registriere` is German: `connect` and the others are English,
  and the connection screen is your game's own text.
- `erschaffe <name>` turns umlauts into plain letters ("Jörg" becomes
  "Jorg"), as Evennia's `charcreate` does.
- `passwort` lets Django say what is wrong with a new password. That is
  German with `USE_I18N = True` and `LANGUAGE_CODE = "de"`.
- `nachricht` shows dates as Evennia formats them, with English month
  names for messages older than a day, and in the `TIME_ZONE` of the game.
- `hilfe` lists the English commands next to the German ones, under their
  English categories. With `HELP_MORE_ENABLED` (the default), long help
  texts are shown page by page with Evennia's own, English prompt.
- A number in front counts in digits: `nimm 2 Äpfel`, not `nimm zwei Äpfel`.
