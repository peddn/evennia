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
    CmdKuerzel,
    CmdLeg,
    CmdMime,
    CmdNimm,
    CmdRechte,
    CmdSag,
    CmdSchau,
    CmdWer,
    GermanAccountCmdSet,
    GermanCmdSet,
    GermanObjectMixin,
    named,
    numbered_names,
)
from .grammar import matches_phrase, noun_phrase, strip_article  # noqa
