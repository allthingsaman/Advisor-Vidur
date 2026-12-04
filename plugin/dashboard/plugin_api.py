"""The Vidur tab's small web API. Hermes' configuration page mounts it at /api/plugins/vidur/.

Every route only calls Vidur's own code (vidur/tab.py); the page that uses it is dist/index.js. Hermes lets in only
requests from its own signed-in page, and the page listens only inside the server (reached through the SSH link).
Nothing here publishes: posting stays with /post on Telegram.
"""
import functools
import importlib
import importlib.util
import sys
from pathlib import Path

from fastapi import APIRouter

HERE = Path(__file__).resolve().parent
CORE = "vidur_tab_core"          # Vidur's code under its own name, so it never meets another module called "vidur"


def _core():
    if CORE in sys.modules:
        return sys.modules[CORE]
    for folder in (HERE.parent / "vidur", HERE.parent.parent / "vidur"):    # on the server; in the repository
        if (folder / "__init__.py").exists():
            spec = importlib.util.spec_from_file_location(CORE, folder / "__init__.py",
                                                          submodule_search_locations=[str(folder)])
            module = importlib.util.module_from_spec(spec)
            sys.modules[CORE] = module
            try:
                spec.loader.exec_module(module)
            except Exception:
                sys.modules.pop(CORE, None)
                raise
            return module
    raise ImportError("Vidur's code isn't next to the tab")


_core()
tab = importlib.import_module(CORE + ".tab")
paths = importlib.import_module(CORE + ".paths")
keys = importlib.import_module(CORE + ".keys")

router = APIRouter()


def _safe(fn):
    """Any failure becomes {"ok": false, "error": one plain line}, with keys taken out, instead of a server error."""
    @functools.wraps(fn)
    def run(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except Exception as e:
            return {"ok": False, "error": keys.scrub(f"{type(e).__name__}: {e}")[:500]}
    return run


def _home():
    return paths.home()


def _get(body, name, default=""):
    return body.get(name, default) if isinstance(body, dict) else default


@router.get("/setup")
@_safe
def setup():
    return tab.setup(_home())


@router.post("/setup/test")
@_safe
def setup_test():
    return {"ok": True, "tests": tab.tests(_home())}


@router.get("/connections")
@_safe
def connections():
    return tab.connections_view(_home())


@router.post("/linkedin/start")
@_safe
def linkedin_start():
    return tab.linkedin_start(_home())


@router.post("/linkedin/finish")
@_safe
def linkedin_finish(body: dict):
    if not isinstance(body, dict):
        raise ValueError("send {\"address\": …}")
    return tab.linkedin_finish(_home(), _get(body, "address"))


@router.post("/linkedin/remove")
@_safe
def linkedin_remove():
    return tab.linkedin_remove(_home())


@router.get("/you")
@_safe
def you():
    return tab.you(_home())


@router.get("/settings-file")
@_safe
def settings_file():
    return tab.settings_file(_home())


@router.post("/settings-file")
@_safe
def settings_file_save(body: dict):
    return tab.save_settings(_home(), _get(body, "text"), save=bool(_get(body, "save", False)))


@router.get("/posts")
@_safe
def posts():
    return tab.posts(_home())


@router.get("/persona")
@_safe
def persona():
    return tab.persona(_home())


@router.post("/persona")
@_safe
def persona_save(body: dict):
    return tab.save_persona(_home(), _get(body, "text"))
