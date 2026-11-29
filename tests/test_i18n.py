"""Every literal tr("...") text in the package has an English entry with the same placeholders."""
import ast
import re
from pathlib import Path

from birdcull.i18n_en import EN

PKG = Path(__file__).resolve().parent.parent / "birdcull"
_CJK = re.compile(r"[一-鿿]")


def _tr_literals():
    for f in sorted(PKG.rglob("*.py")):
        tree = ast.parse(f.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "tr"
                    and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)):
                yield f.relative_to(PKG.parent), node.lineno, node.args[0].value


def test_every_chinese_text_has_an_english_entry():
    missing = [f"{f}:{line} {s!r}" for f, line, s in _tr_literals() if _CJK.search(s) and s not in EN]
    assert not missing, "\n".join(missing)


def test_placeholders_match():
    field = re.compile(r"\{(\w+)[^}]*\}")
    bad = [k for k, v in EN.items() if set(field.findall(k)) != set(field.findall(v))]
    assert not bad, bad
