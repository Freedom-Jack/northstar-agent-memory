"""Borrow SQLite handles within one synchronous reader operation.

Neither permissions nor results nor volume checks are cached. Every new
connection still goes through its normal protection checks. Hooks and
MCP only share the profile and revision reader, never attached stores.
"""
from contextlib import ExitStack, contextmanager
from contextvars import ContextVar
from functools import wraps
from pathlib import Path
from threading import get_ident


_request = ContextVar("reader_handles", default=None)


@contextmanager
def operation(root,*,controls_only=False):
    with ExitStack() as stack:
        idle = {}
        token = _request.set((get_ident(), Path(root), stack, idle, controls_only))
        try:
            yield
        finally:
            _request.reset(token)
            idle.clear()


def control_operation(fn):
    """One callback only. Each borrow still starts a new transaction."""
    @wraps(fn)
    def run(root,*args,**kwargs):
        with operation(root,controls_only=True):
            return fn(root,*args,**kwargs)
    return run


@contextmanager
def fresh():
    """Final delivery must open a new connection under current protection."""
    token=_request.set(None)
    try:
        yield
    finally:
        _request.reset(token)


def _identity(root, files):
    result = []
    for name in files:
        path = root / name
        stat = path.stat()
        result.append((path.resolve(strict=True), stat.st_dev, stat.st_ino))
    return result


def reuse(*files, commit=False):
    """Wrap an existing context manager. Never lend a busy connection twice."""
    def decorate(open_db):
        @wraps(open_db)
        @contextmanager
        def borrow(root):
            scope = _request.get()
            if (scope is None or scope[:2] != (get_ident(), Path(root))
                    or scope[4] and files not in {("profile.db",),("notebook.db",)}):
                with open_db(root) as conn:
                    yield conn
                return
            _, base, stack, idle, _ = scope
            if open_db in idle:
                conn, identity = idle.pop(open_db)
                if identity != _identity(base, files):
                    raise PermissionError("资料库已更换，请重新打开。")
            else:
                conn = stack.enter_context(open_db(root))
                identity = _identity(base, files)
            try:
                yield conn
                if conn.in_transaction:
                    if commit:
                        conn.commit()
                    else:
                        conn.rollback()
            except BaseException:
                conn.rollback()
                raise
            else:
                idle[open_db] = conn, identity
        return borrow
    return decorate
