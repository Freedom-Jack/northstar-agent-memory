"""Windows-only Shell Link persistence through the Unicode COM interfaces."""
import ctypes as ct
from contextlib import contextmanager
from uuid import UUID


def _guid(value):
    return (ct.c_byte * 16).from_buffer_copy(UUID(value).bytes_le)


# Windows SDK: shobjidl_core.h (IShellLinkW) and objidl.h (IPersistFile).
_CLSID_LINK = _guid("00021401-0000-0000-C000-000000000046")
_IID_LINK_W = _guid("000214F9-0000-0000-C000-000000000046")
_IID_FILE = _guid("0000010B-0000-0000-C000-000000000046")


def _method(slot, name, *args):
    # ctypes COM method descriptors check HRESULT and pass the interface as this.
    return ct.WINFUNCTYPE(ct.HRESULT, *args)(slot, name)


@contextmanager
def _interfaces():
    ole = ct.WinDLL("ole32")
    status = ole.CoInitializeEx(None, 2)  # COINIT_APARTMENTTHREADED
    # RPC_E_CHANGED_MODE means the caller already owns a different apartment.
    if status not in (0, 1, -2147417850):
        raise OSError("Windows COM initialization failed")
    link, persist = ct.c_void_p(), ct.c_void_p()
    release = ct.WINFUNCTYPE(ct.c_ulong)(2, "Release")
    try:
        result = ole.CoCreateInstance(ct.byref(_CLSID_LINK), None, 1, ct.byref(_IID_LINK_W), ct.byref(link))
        if result != 0:
            raise OSError("Windows could not create the Shell Link object")
        query = _method(0, "QueryInterface", ct.c_void_p, ct.POINTER(ct.c_void_p))
        query(link, ct.byref(_IID_FILE), ct.byref(persist))
        yield link, persist
    finally:
        if persist:
            release(persist)
        if link:
            release(link)
        if status in (0, 1):
            ole.CoUninitialize()


def shortcut(action, file, **fields):
    if action not in ("read", "write"):
        raise ValueError("unsupported shortcut operation")
    path = str(file.absolute())
    with _interfaces() as (link, persist):
        if action == "write":
            for key, slot, name in (
                ("target", 20, "SetPath"), ("arguments", 11, "SetArguments"),
                ("marker", 7, "SetDescription"), ("cwd", 9, "SetWorkingDirectory"),
            ):
                _method(slot, name, ct.c_wchar_p)(link, fields[key])
            _method(6, "Save", ct.c_wchar_p, ct.c_int)(persist, path, 1)
        else:
            _method(5, "Load", ct.c_wchar_p, ct.c_ulong)(persist, path, 0)

        def read(slot, name):
            buf = ct.create_unicode_buffer(32768)
            if name == "GetPath":
                # No target resolution, user prompts or network searches.
                get = _method(slot, name, ct.c_wchar_p, ct.c_int, ct.c_void_p, ct.c_ulong)
                get(link, buf, len(buf), None, 4)  # SLGP_RAWPATH
            else:
                _method(slot, name, ct.c_wchar_p, ct.c_int)(link, buf, len(buf))
            return buf.value

        return {"target": read(3, "GetPath"), "arguments": read(10, "GetArguments"),
                "marker": read(6, "GetDescription"), "cwd": read(8, "GetWorkingDirectory")}
