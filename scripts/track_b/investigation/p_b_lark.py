"""Prototype B: the same language written as a Lark LALR grammar. Lark compiles its terminals (NUMBER, WORD) to regular expressions INTERNALLY."""
from datetime import datetime

from lark import Lark, Token, Transformer
from lark.exceptions import LarkError, VisitError

from common import reject
from p_a_peg_ast import LEVELS, Event, LogLine, ParseError, Reading, Readings, lower

GRAMMAR = r"""
start: NUMBER NUMBER "/" NUMBER "/" NUMBER NUMBER ":" NUMBER ":" NUMBER WORD ":" WORD body "." field (","? field)*
?body: readings | event
readings: "recorded" reading ("," reading)*
reading: name ":" NUMBER unit
name: WORD+
unit: (WORD | SYMBOL | "/")*
event: (WORD | NUMBER | SYMBOL | "," | ":" | "/")+
field: "Loc" ":" name -> loc
     | "Lat" ":" NUMBER "deg" WORD -> lat
     | "Log" ":" NUMBER "deg" WORD -> log
NUMBER: /-?\d+(\.\d+)?/
WORD: /[^\W\d]\w*(-\w+)*/
SYMBOL: /[^\w\s.,:\/]/
%ignore /\s+/
"""


class Build(Transformer):
    def name(self, t):
        return " ".join(t)

    def unit(self, t):
        return "".join(t)

    def reading(self, t):
        return Reading(t[0], float(t[1]), t[2])

    def readings(self, t):
        return Readings(t)

    def event(self, t):
        return Event(" ".join("<n>" if x.type == "NUMBER" else x for x in t), [float(x) for x in t if x.type == "NUMBER"])

    def loc(self, t):
        return "Loc", t[0]

    def lat(self, t):
        return "Lat", float(t[0]), str(t[1]) in "NS"

    def log(self, t):
        return "Log", float(t[0]), str(t[1]) in "EW"

    def start(self, t):
        n = [int(x) for x in t[:7]]
        if t[7] not in LEVELS:
            raise ParseError(f"unknown level '{t[7]}'")
        place = {}
        for f in t[10:]:
            if f[0] in place or not f[-1]:
                raise ParseError(f"bad or repeated field {f[0]}")
            place[f[0]] = f[1]
        return LogLine(n[0], datetime(n[3], n[2], n[1], *n[4:]), str(t[7]), str(t[8]), t[9], "", place)


class LarkGrammar:
    name = "B. Lark grammar (LALR)"

    def __init__(self):
        # keep_all_tokens only inside events/units so that ',' ':' '/' stay in the wording
        grammar = GRAMMAR.replace("\nevent:", "\n!event:").replace("\nunit:", "\n!unit:")
        self.parser, self.build = Lark(grammar, parser="lalr", propagate_positions=True), Build()

    def fit(self, lines):
        self.known = None
        self.known = {r["message_type"] for r in self.parse(lines) if r["status"] == "ok"}
        return self

    def parse(self, lines):
        rows = []
        for line in lines:
            try:
                tree = self.parser.parse(line)
                body = tree.children[9]
                node = self.build.transform(tree)
                node.message = line[body.meta.start_pos:body.meta.end_pos]
                rows.append(lower(node, self.known))
            except VisitError as error:
                rows.append(reject(str(error.orig_exc)))
            except (LarkError, ParseError, ValueError) as error:
                rows.append(reject(str(error).splitlines()[0]))
        return rows
