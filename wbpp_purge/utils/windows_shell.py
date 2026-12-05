import ctypes
import os
import uuid
from ctypes import wintypes
from pathlib import Path


class _GUID(ctypes.Structure):
    _fields_ = [
        ("data1", ctypes.c_uint32),
        ("data2", ctypes.c_uint16),
        ("data3", ctypes.c_uint16),
        ("data4", ctypes.c_ubyte * 8),
    ]

    @classmethod
    def parse(cls, value):
        return cls.from_buffer_copy(uuid.UUID(value).bytes_le)


class _InvokeCommandInfo(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("fMask", wintypes.DWORD),
        ("hwnd", wintypes.HWND),
        ("lpVerb", ctypes.c_void_p),
        ("lpParameters", wintypes.LPCSTR),
        ("lpDirectory", wintypes.LPCSTR),
        ("nShow", ctypes.c_int),
        ("dwHotKey", wintypes.DWORD),
        ("hIcon", wintypes.HANDLE),
    ]


def _check_hresult(result, operation):
    if result < 0:
        raise OSError(f"{operation} failed with HRESULT 0x{result & 0xFFFFFFFF:08X}")


def _com_method(interface, index, return_type, argument_types):
    vtable = ctypes.cast(
        interface, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))
    ).contents
    prototype = ctypes.WINFUNCTYPE(
        return_type, ctypes.c_void_p, *argument_types
    )
    return prototype(vtable[index])


def show_context_menu(path, hwnd, x, y, *, display=True):
    if os.name != "nt":
        raise OSError("The native Shell context menu is only available on Windows.")

    target = Path(path).resolve(strict=True)
    if not target.is_file() and not target.is_dir():
        raise OSError(f"Not a file or directory: {target}")

    shell32 = ctypes.WinDLL("shell32", use_last_error=True)
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    ole32 = ctypes.WinDLL("ole32", use_last_error=True)
    hresult = ctypes.c_long

    ole32.CoInitializeEx.argtypes = [ctypes.c_void_p, wintypes.DWORD]
    ole32.CoInitializeEx.restype = hresult
    ole32.CoUninitialize.argtypes = []
    ole32.CoUninitialize.restype = None
    ole32.CoTaskMemFree.argtypes = [ctypes.c_void_p]
    ole32.CoTaskMemFree.restype = None

    shell32.SHParseDisplayName.argtypes = [
        wintypes.LPCWSTR,
        ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_void_p),
        wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),
    ]
    shell32.SHParseDisplayName.restype = hresult
    shell32.SHBindToParent.argtypes = [
        ctypes.c_void_p,
        ctypes.POINTER(_GUID),
        ctypes.POINTER(ctypes.c_void_p),
        ctypes.POINTER(ctypes.c_void_p),
    ]
    shell32.SHBindToParent.restype = hresult

    user32.CreatePopupMenu.argtypes = []
    user32.CreatePopupMenu.restype = ctypes.c_void_p
    user32.TrackPopupMenuEx.argtypes = [
        ctypes.c_void_p,
        wintypes.UINT,
        ctypes.c_int,
        ctypes.c_int,
        wintypes.HWND,
        ctypes.c_void_p,
    ]
    user32.TrackPopupMenuEx.restype = wintypes.UINT
    user32.DestroyMenu.argtypes = [ctypes.c_void_p]
    user32.DestroyMenu.restype = wintypes.BOOL
    user32.GetMenuItemCount.argtypes = [ctypes.c_void_p]
    user32.GetMenuItemCount.restype = ctypes.c_int

    initialized = False
    absolute_pidl = ctypes.c_void_p()
    shell_folder = ctypes.c_void_p()
    child_pidl = ctypes.c_void_p()
    context_menu = ctypes.c_void_p()
    popup = ctypes.c_void_p()

    try:
        init_result = ole32.CoInitializeEx(None, 2)
        if init_result in (0, 1):
            initialized = True
        elif init_result != ctypes.c_long(0x80010106).value:
            _check_hresult(init_result, "CoInitializeEx")

        result = shell32.SHParseDisplayName(
            str(target), None, ctypes.byref(absolute_pidl), 0, None
        )
        _check_hresult(result, "SHParseDisplayName")

        shell_folder_iid = _GUID.parse("000214E6-0000-0000-C000-000000000046")
        result = shell32.SHBindToParent(
            absolute_pidl,
            ctypes.byref(shell_folder_iid),
            ctypes.byref(shell_folder),
            ctypes.byref(child_pidl),
        )
        _check_hresult(result, "SHBindToParent")

        context_menu_iid = _GUID.parse("000214E4-0000-0000-C000-000000000046")
        children = (ctypes.c_void_p * 1)(child_pidl.value)
        get_ui_object = _com_method(
            shell_folder,
            10,
            hresult,
            [
                wintypes.HWND,
                wintypes.UINT,
                ctypes.POINTER(ctypes.c_void_p),
                ctypes.POINTER(_GUID),
                ctypes.POINTER(wintypes.UINT),
                ctypes.POINTER(ctypes.c_void_p),
            ],
        )
        result = get_ui_object(
            shell_folder,
            hwnd,
            1,
            children,
            ctypes.byref(context_menu_iid),
            None,
            ctypes.byref(context_menu),
        )
        _check_hresult(result, "IShellFolder.GetUIObjectOf")

        popup = user32.CreatePopupMenu()
        if not popup:
            raise ctypes.WinError(ctypes.get_last_error())

        query_menu = _com_method(
            context_menu,
            3,
            hresult,
            [
                ctypes.c_void_p,
                wintypes.UINT,
                wintypes.UINT,
                wintypes.UINT,
                wintypes.UINT,
            ],
        )
        command_first = 1
        command_last = 0x7FFF
        result = query_menu(
            context_menu, popup, 0, command_first, command_last, 0
        )
        _check_hresult(result, "IContextMenu.QueryContextMenu")

        item_count = user32.GetMenuItemCount(popup)
        if not display:
            return item_count

        command = user32.TrackPopupMenuEx(
            popup, 0x0100 | 0x0002, x, y, hwnd, None
        )
        if command:
            info = _InvokeCommandInfo(
                ctypes.sizeof(_InvokeCommandInfo),
                0,
                hwnd,
                ctypes.c_void_p(command - command_first),
                None,
                None,
                1,
                0,
                None,
            )
            invoke_command = _com_method(
                context_menu,
                4,
                hresult,
                [ctypes.POINTER(_InvokeCommandInfo)],
            )
            _check_hresult(
                invoke_command(context_menu, ctypes.byref(info)),
                "IContextMenu.InvokeCommand",
            )
    finally:
        for interface in (context_menu, shell_folder):
            if interface:
                release = _com_method(
                    interface,
                    2,
                    wintypes.ULONG,
                    [],
                )
                release(interface)
        if popup:
            user32.DestroyMenu(popup)
        if absolute_pidl:
            ole32.CoTaskMemFree(absolute_pidl)
        if initialized:
            ole32.CoUninitialize()
