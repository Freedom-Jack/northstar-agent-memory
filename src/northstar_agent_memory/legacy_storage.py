"""Boundaries for older components that write ordinary files outside encrypted SQL stores."""

import os
import sys
from pathlib import Path

from . import paths
from .core import vault


def require_spool(root=None, *, destination=None):
    if vault.enrolled(root):
        raise ValueError("legacy JSONL capture needs volume protection; use northstar connect install for vault-backed capture")
    if sys.platform in ("linux","darwin"):
        from .core.db import require_encryption
        require_encryption(destination if sys.platform == "darwin" and destination is not None else root)


def eval_destination(path=None):
    """A vault protects specific stores. Legacy evaluation needs its own volume-protected workspace."""
    profile = paths.data_root()
    if not vault.enrolled(profile):
        if sys.platform in ("linux","darwin"):
            from .core.db import require_encryption
            require_encryption(Path(path) if path is not None else paths.eval_root())
        return None
    chosen = os.environ.get("NORTHSTAR_EVAL_HOME")
    if not chosen:
        raise ValueError("set NORTHSTAR_EVAL_HOME to a separate existing encrypted directory for legacy evaluation")
    supplied = Path(chosen).expanduser()
    if not supplied.is_absolute():
        raise ValueError("NORTHSTAR_EVAL_HOME must be an absolute private directory")
    base = supplied.resolve(strict=True)
    if (not base.is_dir() or base.is_relative_to(profile.resolve()) or profile.resolve().is_relative_to(base)
            or any((p/".git").exists() for p in (base,*base.parents))):
        raise ValueError("choose a separate private evaluation directory outside the vault and Git")
    if path is not None and not Path(path).expanduser().resolve().is_relative_to(base):
        raise ValueError("the evaluation output must remain inside NORTHSTAR_EVAL_HOME")
    if sys.platform == "linux":
        from .core.linux_storage import luks_device
        if not luks_device(base):
            raise ValueError("legacy evaluation files require a separately verified LUKS filesystem")
    elif sys.platform=="darwin":
        from .core.db import macos_protection_method
        macos_protection_method(base)
    else:
        from .core.db import windows_protection_method
        windows_protection_method(base)
    return base
