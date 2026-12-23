"""Expand bounded literal graphics commands, without any TeX evaluation."""
import re

_MACRO_DEF = re.compile(
    r"\\(?:(?:newcommand|renewcommand|providecommand)\*?\s*\{?\s*\\([A-Za-z@]+)\s*\}?"
    r"\s*(?:\[([0-9])\]\s*(?:\[([^\]]*)\]\s*)?)?|def\s*\\([A-Za-z@]+)((?:#[1-9])*)\s*)\{"
)


def _group(text, start, left="{", right="}"):
    if text[start:start+1] != left:
        return None
    depth = 1
    pos = start + 1
    while pos < len(text):
        if text[pos] == "\\":
            pos += 2
            continue
        depth += (text[pos] == left) - (text[pos] == right)
        if depth == 0:
            return text[start+1:pos], pos+1
        pos += 1
    return None


def _definitions(text):
    pos = 0
    while match := _MACRO_DEF.search(text, pos):
        group = _group(text, match.end()-1)
        if not group:
            break
        body, pos = group
        name = match[1] or match[4]
        yield match.start(), pos, name, (int(match[2] or len(match[5] or "")//2), match[3], body)


def expand_graphics(text, context=""):
    r"""Resolve literal graphic wrappers and dimensions, without executing any TeX.

    Dynamic control flow or file I/O remains opaque. An unused wrapper is not
    evidence of a figure. Bound recursive calls and potential expansion size.
    """
    defs = {}
    for _, _, key, spec in _definitions(context):
        defs[key] = spec
    out = []
    pos = 0
    for start, end, key, spec in _definitions(text):
        out.extend((text[pos:start], "\n"*text[start:end].count("\n")))
        defs[key] = spec
        pos = end
    out.append(text[pos:])
    clean = "".join(out)
    if not defs:
        return clean
    # Only expand commands reachable from a graphics path, its width/height
    # or a wrapper. Other macros can redefine ordinary TeX syntax.
    relevant = {key for key, (_, _, body) in defs.items() if r"\includegraphics" in body}
    commands = re.compile(r"\\([A-Za-z@]+)")
    for _ in range(8):
        old = len(relevant)
        for name, (_, _, body) in defs.items():
            refs = set(commands.findall(body))
            if refs & relevant:
                relevant.add(name)
        if old == len(relevant):
            break
    for body in [clean] + [defs[name][2] for name in relevant]:
        for fragment in re.findall(r"\\includegraphics\*?\s*(?:\[[^\]]*\])?\s*\{[^{}]*\}", body):
            relevant.update(commands.findall(fragment))
    for _ in range(8):
        old = len(relevant)
        for name in relevant.copy() & defs.keys():
            relevant.update(commands.findall(defs[name][2]))
            relevant.update(commands.findall(defs[name][1] or ""))
        if old == len(relevant):
            break
    relevant.intersection_update(defs)
    relevant.discard("includegraphics")
    for _ in range(8):
        pos = 0
        out = []
        size = 0
        for m in commands.finditer(clean):
            if m.start() < pos or m[1] not in relevant:
                continue
            n, default, body = defs[m[1]]
            if re.search(r"\\(?:if|else|csname|input|write|open|read|loop|catcode|directlua)", body):
                continue
            idx, args = m.end(), []
            for j in range(n):
                while idx < len(clean) and clean[idx].isspace():
                    idx += 1
                optional = j == 0 and default is not None
                arg = _group(clean, idx, "[", "]") if optional else _group(clean, idx)
                if not arg and optional:
                    args.append(default)
                elif not arg:
                    break
                else:
                    item, idx = arg
                    args.append(item)
            if len(args) != n:
                continue
            size += len(body) + sum(body.count("#"+str(k)) * len(v) for k, v in enumerate(args, 1))
            if size > 4_000_000:
                return clean
            replacement = re.sub(r"#([1-9])", lambda a: args[int(a[1])-1] if int(a[1]) <= n else a[0], body)
            out.extend((clean[pos:m.start()], replacement))
            pos = idx
        if pos == 0:
            break
        clean = "".join(out) + clean[pos:]
    return clean
