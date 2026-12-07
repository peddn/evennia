"""
German commands and grammar - peddn, 2026

"""

from .german import (  # noqa
    CmdAusruestung,
    CmdBeschreibe,
    CmdEnde,
    CmdFluester,
    CmdGib,
    CmdGrammatik,
    CmdHilfe,
    CmdKuerzel,
    CmdLeg,
    CmdMime,
    CmdNachricht,
    CmdNimm,
    CmdPasswort,
    CmdRechte,
    CmdSag,
    CmdSchau,
    CmdVerbindungen,
    CmdWer,
    GermanAccountCmdSet,
    GermanCmdSet,
    GermanObjectMixin,
    named,
    numbered_names,
)
from .grammar import matches_phrase, noun_phrase, strip_article  # noqa
