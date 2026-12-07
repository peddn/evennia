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
    named,
    numbered_names,
)
from .grammar import matches_phrase, noun_phrase, strip_article  # noqa
