"""
German commands and grammar - peddn, 2026

"""

from .german import (  # noqa
    CmdAusruestung,
    CmdBeschreibe,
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
    named,
    numbered_names,
)
from .grammar import matches_phrase, noun_phrase, strip_article  # noqa
