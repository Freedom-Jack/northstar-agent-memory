"""Borrow SQLite handles within one synchronous reader operation.

Neither permissions nor results nor volume checks are cached. Every new
connection still goes through its normal protection checks. The HTTP
handler owns the scope and does its final access checks outside it.
"""
from contextlib import ExitStack, contextmanager
from contextvars import ContextVar
from functools import wraps
from pathlib import Path
from threading import get_ident


_request = ContextVar("reader_handles", default=None)


@contextmanager
def operation(root):
    with ExitStack() as stack:
        idle = {}
        token = _request.set((get_ident(), Path(root), stack, idle))
        try:
            yield
        finally:
            _request.reset(token)
            idle.clear()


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
            if scope is None or scope[:2] != (get_ident(), Path(root)):
                with open_db(root) as conn:
                    yield conn
                return
            _, base, stack, idle = scope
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
