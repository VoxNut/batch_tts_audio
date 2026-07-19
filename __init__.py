"""Batch TTS Audio add-on entry point."""

try:
    import aqt  # noqa: F401
except ModuleNotFoundError:
    # Keep the pure modules importable by the test suite outside Anki.
    pass
else:
    if aqt.mw is not None:
        from .addon import register

        register()
