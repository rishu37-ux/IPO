"""Every argparse help string must render.

Python 3.15+ checks help strings when add_argument runs, so a single unescaped
"%" (write "%%") stops every `python -m tradebrain …` command from starting.
Older Pythons only fail on --help, so this test formats all help text explicitly.
"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tradebrain.cli import build_parser  # noqa: E402


def _walk(parser, name, bad):
    try:
        parser.format_help()
    except Exception as e:  # noqa: BLE001
        bad.append(f"{name}: {e}")
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            for choice in action._choices_actions:
                try:
                    argparse.HelpFormatter(name)._expand_help(choice)
                except Exception as e:  # noqa: BLE001
                    bad.append(f"{name} {choice.dest}: {e}")
            for sub_name, sub in action.choices.items():
                _walk(sub, f"{name} {sub_name}", bad)


def test_all_help_strings_render():
    bad = []
    _walk(build_parser(), "tradebrain", bad)
    assert not bad, "bad help strings (escape % as %%):\n" + "\n".join(bad)
