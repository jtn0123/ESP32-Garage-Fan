"""Minimal S-expression reader/writer for KiCad files.

Atoms keep their source spelling: a quoted string stays a Str, anything else is
a plain str token. That is enough to copy library symbols verbatim.
"""


class Str(str):
    """A quoted string atom."""


def parse(text):
    pos = 0
    n = len(text)
    stack = [[]]
    while pos < n:
        c = text[pos]
        if c in " \t\r\n":
            pos += 1
        elif c == "(":
            new = []
            stack[-1].append(new)
            stack.append(new)
            pos += 1
        elif c == ")":
            stack.pop()
            pos += 1
        elif c == '"':
            j = pos + 1
            out = []
            while text[j] != '"':
                if text[j] == "\\":
                    out.append(text[j : j + 2])
                    j += 2
                else:
                    out.append(text[j])
                    j += 1
            stack[-1].append(Str("".join(out)))
            pos = j + 1
        else:
            j = pos
            while j < n and text[j] not in " \t\r\n()":
                j += 1
            stack[-1].append(text[pos:j])
            pos = j
    return stack[0][0]


def dump(node, indent=0):
    if isinstance(node, Str):
        return '"' + node + '"'
    if isinstance(node, str):
        return node
    simple = all(not isinstance(c, list) for c in node)
    if simple:
        return "(" + " ".join(dump(c) for c in node) + ")"
    pad = "\t" * (indent + 1)
    head = []
    rest = list(node)
    while rest and not isinstance(rest[0], list):
        head.append(dump(rest.pop(0)))
    lines = ["(" + " ".join(head)]
    for c in rest:
        lines.append(pad + dump(c, indent + 1))
    lines.append("\t" * indent + ")")
    return "\n".join(lines)


def find(node, tag):
    return [c for c in node if isinstance(c, list) and c and c[0] == tag]


def first(node, tag):
    r = find(node, tag)
    return r[0] if r else None
