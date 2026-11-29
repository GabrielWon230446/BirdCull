"""BirdCull desktop app (PySide6 + Fluent widgets, Windows 11 style)."""
import sys


def _fix_typing_self():
    """Give typing_extensions its own Self even if shiboken6 was imported first.

    On Python < 3.11 shiboken6 (PySide6) puts a stand-in typing.Self (a typing._SpecialForm)
    into the typing module. typing_extensions adopts typing.Self when it exists, and then
    torch._dynamo, pulled in while the models run, fails on Union[..., Self] with
    "Plain typing.Self is not valid as type argument". In the packaged app PyInstaller's
    start-up hooks may import shiboken6 before any of our code, so the import order
    cannot be relied on: hide the stand-in, (re)load typing_extensions, put it back.
    """
    if sys.version_info >= (3, 11):
        return
    import typing
    fake = typing.__dict__.pop("Self", None)
    try:
        import typing_extensions
        if fake is not None and getattr(typing_extensions, "Self", None) is fake:
            import importlib
            importlib.reload(typing_extensions)
    finally:
        if fake is not None:
            typing.Self = fake


_fix_typing_self()
