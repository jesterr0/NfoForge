"""`nfoforge completion SHELL`: a script that has the shell complete commands.

Written from the parser itself, so a new command or option is in it without
being listed twice. The script holds the words and does not start NfoForge, so
Tab answers at once; it is made again after an update. Where no word fits, the
shell completes paths.
"""

from __future__ import annotations

import argparse
from collections.abc import Iterator
import re

SHELLS = ("bash", "zsh", "fish", "powershell")


def _commands(parser: argparse.ArgumentParser) -> dict[str, argparse.ArgumentParser]:
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            return dict(action.choices)
    return {}


def words(
    parser: argparse.ArgumentParser, at: tuple[str, ...] = ()
) -> Iterator[tuple[str, list[str]]]:
    """Each command ("" for the program, then "jobs", "jobs list") with what can
    follow it."""
    commands = _commands(parser)
    options = [
        name
        for action in parser._actions
        if action.help != argparse.SUPPRESS
        for name in action.option_strings
        if name.startswith("--")
    ]
    choices = [
        str(choice)
        for action in parser._actions
        if not action.option_strings
        and not isinstance(action, argparse._SubParsersAction)
        for choice in action.choices or ()
    ]
    yield " ".join(at), [*commands, *choices, *options]
    for name, command in commands.items():
        yield from words(command, (*at, name))


_BASH = """\
# {prog} completion for {shell}
_{func}() {{
    local at="" word next i
    local cur="${{COMP_WORDS[COMP_CWORD]}}"
    for ((i = 1; i < COMP_CWORD; i++)); do
        word="${{COMP_WORDS[i]}}"
        next="${{at:+$at }}$word"
        case "$next" in
            {known}) at="$next" ;;
        esac
    done
    local words=""
    case "$at" in
{cases}
    esac
    COMPREPLY=($(compgen -W "$words" -- "$cur"))
}}
complete -o default -F _{func} {prog}
"""

_FISH = """\
# {prog} completion for fish
function __{func}_at
    set -l at ''
    for word in (commandline -opc)[2..-1]
        set -l next (string trim "$at $word")
        switch "$next"
            case {known}
                set at "$next"
        end
    end
    test "$at" = "$argv[1]"
end
{lines}
"""

_POWERSHELL = """\
# {prog} completion for PowerShell
Register-ArgumentCompleter -Native -CommandName '{prog}' -ScriptBlock {{
    param($wordToComplete, $commandAst, $cursorPosition)
    $words = @{{
{table}
    }}
    $at = ''
    foreach ($element in $commandAst.CommandElements | Select-Object -Skip 1) {{
        if ($element.Extent.EndOffset -ge $cursorPosition) {{ break }}
        $next = "$at $element".Trim()
        if ($words.ContainsKey($next)) {{ $at = $next }}
    }}
    $words[$at] | Where-Object {{ $_ -like "$wordToComplete*" }} | ForEach-Object {{
        [System.Management.Automation.CompletionResult]::new($_, $_, 'ParameterValue', $_)
    }}
}}
"""


def script(parser: argparse.ArgumentParser, shell: str) -> str:
    prog = parser.prog
    func = re.sub(r"\W", "_", prog)
    table = list(words(parser))
    known = [at for at, _words in table if at]
    if shell == "powershell":
        rows = (
            f"        '{at}' = @({', '.join(f"'{word}'" for word in follow)})"
            for at, follow in table
        )
        return _POWERSHELL.format(prog=prog, table="\n".join(rows))
    if shell == "fish":
        lines = (
            f"complete -c {prog} -n \"__{func}_at '{at}'\" "
            + (f"-l {word[2:]}" if word.startswith("--") else f"-a {word}")
            for at, follow in table
            for word in follow
        )
        quoted = " ".join(f"'{at}'" for at in known)
        return _FISH.format(prog=prog, func=func, known=quoted, lines="\n".join(lines))
    cases = (f'        "{at}") words="{" ".join(follow)}" ;;' for at, follow in table)
    text = _BASH.format(
        prog=prog,
        shell=shell,
        func=func,
        known="|".join(f'"{at}"' for at in known),
        cases="\n".join(cases),
    )
    if shell == "zsh":
        # zsh runs bash's completions through this
        text = f"autoload -U +X bashcompinit && bashcompinit\n{text}"
    return text
