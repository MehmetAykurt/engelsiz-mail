# -*- coding: utf-8 -*-
"""SMTP, IMAP, wxPython ve NVDA bağımlılıkları için ortak sahte nesneler."""

from __future__ import annotations

import collections
import smtplib as stdlib_smtplib
import types
from dataclasses import dataclass, field
from typing import Any

from .module_loader import module


class ScriptedFailureMixin:
    """Yöntem bazında bir veya birden çok sonuç/hata sıraya koyar."""

    def __init__(self) -> None:
        self._scripted_results: dict[str, collections.deque[Any]] = {}

    def script(self, method_name: str, *results_or_errors: Any) -> None:
        queue = self._scripted_results.setdefault(method_name, collections.deque())
        queue.extend(results_or_errors)

    def _scripted(self, method_name: str, default: Any = None) -> Any:
        queue = self._scripted_results.get(method_name)
        if not queue:
            return default
        result = queue.popleft()
        if isinstance(result, BaseException):
            raise result
        return result


class FakeSMTPSession(ScriptedFailureMixin):
    """Ağ kullanmadan SMTP oturum sırasını ve gönderilen iletileri kaydeder."""

    def __init__(self, host: str = "", port: int = 0, **options: Any) -> None:
        super().__init__()
        self.host = host
        self.port = port
        self.options = dict(options)
        self.calls: list[tuple[str, tuple[Any, ...], dict[str, Any]]] = []
        self.logged_in_as: tuple[str, str] | None = None
        self.sent_messages: list[dict[str, Any]] = []
        self.closed = False
        self.quit_called = False
        self.tls_started = False

    def _record(self, name: str, *args: Any, **kwargs: Any) -> None:
        self.calls.append((name, args, kwargs))

    def ehlo(self):
        self._record("ehlo")
        return self._scripted("ehlo", (250, b"OK"))

    def starttls(self, **kwargs):
        self._record("starttls", **kwargs)
        self.tls_started = True
        return self._scripted("starttls", (220, b"Ready"))

    def login(self, username: str, password: str):
        self._record("login", username, password)
        result = self._scripted("login", (235, b"Authenticated"))
        self.logged_in_as = (username, password)
        return result

    def send_message(self, message, *, from_addr=None, to_addrs=None, **kwargs):
        self._record(
            "send_message",
            message,
            from_addr=from_addr,
            to_addrs=list(to_addrs or []),
            **kwargs,
        )
        result = self._scripted("send_message", {})
        self.sent_messages.append(
            {
                "message": message,
                "from_addr": from_addr,
                "to_addrs": list(to_addrs or []),
            }
        )
        return result

    def quit(self):
        self._record("quit")
        result = self._scripted("quit", (221, b"Bye"))
        self.quit_called = True
        self.closed = True
        return result

    def close(self):
        self._record("close")
        self.closed = True
        return self._scripted("close", None)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()
        return False


class FakeSMTPFactory:
    """``SMTP_SSL`` ve ``SMTP`` kurucularını denetlenebilir oturumlara dönüştürür."""

    def __init__(self) -> None:
        self.ssl_sessions: list[FakeSMTPSession] = []
        self.starttls_sessions: list[FakeSMTPSession] = []
        self.ssl_constructor_results: collections.deque[Any] = collections.deque()
        self.starttls_constructor_results: collections.deque[Any] = collections.deque()

    @staticmethod
    def _construct(queue, sessions, host, port, options):
        if queue:
            configured = queue.popleft()
            if isinstance(configured, BaseException):
                raise configured
            session = configured
        else:
            session = FakeSMTPSession(host, port, **options)
        sessions.append(session)
        return session

    def SMTP_SSL(self, host="", port=0, **options):
        return self._construct(
            self.ssl_constructor_results,
            self.ssl_sessions,
            host,
            port,
            options,
        )

    def SMTP(self, host="", port=0, **options):
        return self._construct(
            self.starttls_constructor_results,
            self.starttls_sessions,
            host,
            port,
            options,
        )

    def as_module(self) -> types.ModuleType:
        return module(
            "mail.vendor.smtplib",
            SMTP_SSL=self.SMTP_SSL,
            SMTP=self.SMTP,
            SMTPException=stdlib_smtplib.SMTPException,
            SMTPAuthenticationError=stdlib_smtplib.SMTPAuthenticationError,
            SMTPRecipientsRefused=stdlib_smtplib.SMTPRecipientsRefused,
            SMTPSenderRefused=stdlib_smtplib.SMTPSenderRefused,
            SMTPDataError=stdlib_smtplib.SMTPDataError,
            SMTPNotSupportedError=stdlib_smtplib.SMTPNotSupportedError,
            SMTPServerDisconnected=stdlib_smtplib.SMTPServerDisconnected,
        )


class FakeIdleContext:
    def __init__(self, responses=None) -> None:
        self.responses = list(responses or [])
        self.burst_interval = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def __iter__(self):
        return iter(self.responses)

    def burst(self, interval=0.1):
        self.burst_interval = interval
        return iter(self.responses)


class FakeIMAP(ScriptedFailureMixin):
    """IMAP komutlarını kaydeden ve yanıtları yöntem bazında betikleyen istemci."""

    def __init__(self, host: str = "", port: int = 993, **options: Any) -> None:
        super().__init__()
        self.host = host
        self.port = port
        self.options = dict(options)
        self.calls: list[tuple[str, tuple[Any, ...]]] = []
        self.uid_responses: dict[str, Any] = {}
        self.selected_mailbox: str | None = None
        self.logged_in_as: tuple[str, str] | None = None
        self.shutdown_called = False
        self.logout_called = False
        self.idle_responses: list[Any] = []

    def _call(self, name: str, *args: Any) -> None:
        self.calls.append((name, args))

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.logout()
        return False

    def login(self, username: str, password: str):
        self._call("login", username, password)
        result = self._scripted("login", ("OK", [b"Authenticated"]))
        self.logged_in_as = (username, password)
        return result

    def select(self, mailbox="INBOX", readonly=False):
        self._call("select", mailbox, readonly)
        result = self._scripted("select", ("OK", [b"0"]))
        self.selected_mailbox = mailbox
        return result

    def uid(self, command: str, *args: Any):
        normalized = str(command or "").upper()
        self._call("uid", normalized, *args)
        if normalized in self.uid_responses:
            result = self.uid_responses[normalized]
            if isinstance(result, BaseException):
                raise result
            if callable(result):
                return result(*args)
            return result
        return self._scripted(f"uid:{normalized}", ("OK", []))

    def status(self, mailbox, names):
        self._call("status", mailbox, names)
        return self._scripted("status", ("OK", [b"INBOX (MESSAGES 0 UNSEEN 0)"]))

    def list(self, *args):
        self._call("list", *args)
        return self._scripted("list", ("OK", []))

    def noop(self):
        self._call("noop")
        return self._scripted("noop", ("OK", [b""]))

    def response(self, code):
        self._call("response", code)
        return self._scripted(f"response:{code}", (None, [None]))

    def idle(self, *args, **kwargs):
        self._call("idle", *args)
        scripted = self._scripted("idle", None)
        return scripted if scripted is not None else FakeIdleContext(self.idle_responses)

    def shutdown(self):
        self._call("shutdown")
        self.shutdown_called = True
        return self._scripted("shutdown", None)

    def logout(self):
        self._call("logout")
        self.logout_called = True
        return self._scripted("logout", ("BYE", [b"Logout completed"]))


@dataclass
class FakeTimer:
    delay_ms: int
    callback: Any
    args: tuple[Any, ...]
    kwargs: dict[str, Any] = field(default_factory=dict)
    stopped: bool = False
    fired: bool = False

    def Stop(self):
        self.stopped = True

    def fire(self):
        if self.stopped:
            return None
        self.fired = True
        return self.callback(*self.args, **self.kwargs)


class FakeControl:
    def __init__(self, value: Any = "") -> None:
        self.value = value
        self.focused = False
        self.destroyed = False
        self.accessible_name = ""

    def SetFocus(self):
        self.focused = True

    def IsBeingDeleted(self):
        return self.destroyed

    def GetValue(self):
        return self.value

    def SetValue(self, value):
        self.value = value

    def SetName(self, name):
        self.accessible_name = str(name)


class wxAssertionError(Exception):
    """wxWidgets C++ assertion hatasını birebir taklit eder."""
    pass


class FakeListCtrl(FakeControl):
    """wx.ListCtrl'ün C++ katı kurallarını ve sınırlarını birebir uygulayan test denetimi."""

    def __init__(self, *args, **kwargs) -> None:
        super().__init__()
        self.style: int = int(kwargs.get("style", 0) or 0)
        self._is_virtual: bool = bool(self.style & 0x200)
        self._virtual_count: int = 0
        self.refreshed_items: list[int] = []
        self.refreshed_ranges: list[tuple[int, int]] = []
        self.set_item_count_calls: list[int] = []
        self.columns: list[str] = []
        self.items: list[list[str]] = []
        self.focused_item: int = -1
        self.selected_items: set[int] = set()
        self.enabled: bool = True

    def _assert_not_virtual(self, method_name: str) -> None:
        if self._is_virtual:
            raise wxAssertionError(
                f'C++ assertion "!IsVirtual()" failed at wxListCtrl::{method_name}(): can\'t be used with virtual controls'
            )

    def OnGetItemText(self, item: int, column: int) -> str:
        return ""

    def SetItemCount(self, count: int) -> None:
        if not self._is_virtual:
            raise wxAssertionError('C++ assertion "IsVirtual()" failed at wxListCtrl::SetItemCount()')
        count = max(0, int(count))
        self._virtual_count = count
        self.set_item_count_calls.append(count)
        if count == 0:
            self.focused_item = -1
            self.selected_items.clear()
        else:
            if self.focused_item >= count:
                self.focused_item = count - 1
            self.selected_items = {i for i in self.selected_items if i < count}

    def RefreshItem(self, idx: int) -> None:
        count = self.GetItemCount()
        if not (0 <= idx < count):
            raise wxAssertionError(
                f'C++ assertion "item >= 0 && item < GetItemCount()" failed at wxListCtrl::RefreshItem(): invalid index {idx}'
            )
        self.refreshed_items.append(int(idx))

    def RefreshItems(self, item_from: int, item_to: int) -> None:
        count = self.GetItemCount()
        if item_from < 0 or item_to >= count or item_from > item_to:
            raise wxAssertionError(
                f'C++ assertion failed at wxListCtrl::RefreshItems({item_from}, {item_to}) with count={count}'
            )
        self.refreshed_ranges.append((int(item_from), int(item_to)))

    def IsEnabled(self) -> bool:
        return self.enabled

    def Enable(self, enable: bool = True) -> None:
        self.enabled = bool(enable)

    def InsertColumn(self, col: int, heading: Any, *args: Any, **kwargs: Any) -> None:
        while len(self.columns) <= col:
            self.columns.append("")
        self.columns[col] = str(heading)

    def SetColumn(self, col: int, info: Any) -> bool:
        return True

    def SetColumnWidth(self, col: int, width: int) -> None:
        pass

    def GetColumnCount(self) -> int:
        return len(self.columns)

    def GetItemCount(self) -> int:
        return self._virtual_count if self._is_virtual else len(self.items)

    def GetSelectedItemCount(self) -> int:
        return len(self.selected_items)

    def SelectAll(self, on: bool = True) -> None:
        if on:
            self.selected_items = set(range(self.GetItemCount()))
        else:
            self.selected_items.clear()

    def InsertItem(self, idx: int, text: Any) -> int:
        self._assert_not_virtual("InsertItem")
        if idx < 0 or idx > len(self.items):
            raise wxAssertionError(
                f'C++ assertion "id >= 0 && id <= GetItemCount()" failed at wxListCtrl::InsertItem(): invalid item index {idx} (count={len(self.items)})'
            )
        cols = [""] * max(len(self.columns), 1)
        cols[0] = str(text)
        self.items.insert(idx, cols)
        return idx

    def SetItem(self, idx: int, col: int, text: Any) -> bool:
        self._assert_not_virtual("SetItem")
        if not (0 <= idx < len(self.items)):
            raise wxAssertionError(
                f'C++ assertion "id >= 0 && id < GetItemCount()" failed at wxListCtrl::SetItem(): invalid item index {idx} (count={len(self.items)})'
            )
        if len(self.columns) > 0 and not (0 <= col < len(self.columns)):
            raise wxAssertionError(
                f'C++ assertion "col >= 0 && col < GetColumnCount()" failed at wxListCtrl::SetItem(): invalid column index {col} (columns={len(self.columns)})'
            )
        while len(self.items[idx]) <= col:
            self.items[idx].append("")
        self.items[idx][col] = str(text)
        return True

    def GetItemText(self, idx: int, col: int = 0) -> str:
        count = self.GetItemCount()
        if not (0 <= idx < count):
            raise wxAssertionError(
                f'C++ assertion "id >= 0 && id < GetItemCount()" failed at wxListCtrl::GetItemText(): invalid item index {idx} (count={count})'
            )
        if self._is_virtual:
            return str(self.OnGetItemText(idx, col) or "")
        if col < len(self.items[idx]):
            return self.items[idx][col]
        return ""

    def DeleteAllItems(self) -> None:
        if self._is_virtual:
            self._virtual_count = 0
        else:
            self.items.clear()
        self.focused_item = -1
        self.selected_items.clear()

    def DeleteItem(self, idx: int) -> None:
        self._assert_not_virtual("DeleteItem")
        if not (0 <= idx < len(self.items)):
            raise wxAssertionError(
                f'C++ assertion "id >= 0 && id < GetItemCount()" failed at wxListCtrl::DeleteItem(): invalid item index {idx}'
            )
        self.items.pop(idx)

    def GetFocusedItem(self) -> int:
        return self.focused_item

    def Focus(self, idx: int) -> None:
        if 0 <= idx < self.GetItemCount():
            self.focused_item = idx

    def Select(self, idx: int, on: int = 1) -> None:
        if 0 <= idx < self.GetItemCount():
            if on:
                self.selected_items.add(idx)
            else:
                self.selected_items.discard(idx)


class FakeWx(types.ModuleType):
    """CallAfter/CallLater, odak ve temel sabitler için hafif wxPython taklidi."""

    def __init__(self, *, immediate_call_after: bool = True) -> None:
        super().__init__("wx")
        self.immediate_call_after = immediate_call_after
        self.call_after_queue: list[tuple[Any, tuple[Any, ...], dict[str, Any]]] = []
        self.timers: list[FakeTimer] = []
        self.messages: list[tuple[Any, ...]] = []
        self.bell_count = 0

        self.ID_ANY = -1
        self.LC_REPORT = 0x20
        self.LC_VIRTUAL = 0x200
        self.LC_SINGLE_SEL = 0x2000
        self.ID_OK = 5100
        self.ID_CANCEL = 5101
        self.YES = 2
        self.NO = 8
        self.OK = 4
        self.ICON_ERROR = 16
        self.ICON_WARNING = 32
        self.ICON_INFORMATION = 64
        self.FONTSTYLE_NORMAL = 0
        self.FONTSTYLE_ITALIC = 1
        self.FONTWEIGHT_NORMAL = 0
        self.FONTWEIGHT_BOLD = 1
        self.ListItem = object
        self.Window = FakeControl
        self.ListCtrl = FakeListCtrl
        self.wxAssertionError = wxAssertionError

    def CallAfter(self, callback, *args, **kwargs):
        self.call_after_queue.append((callback, args, kwargs))
        if self.immediate_call_after:
            return callback(*args, **kwargs)
        return None

    def run_call_after_queue(self):
        queued = list(self.call_after_queue)
        self.call_after_queue.clear()
        results = []
        for callback, args, kwargs in queued:
            results.append(callback(*args, **kwargs))
        return results

    def CallLater(self, delay_ms, callback, *args, **kwargs):
        timer = FakeTimer(int(delay_ms), callback, args, kwargs)
        self.timers.append(timer)
        return timer

    def MessageBox(self, *args, **kwargs):
        self.messages.append((*args, kwargs))
        return self.ID_OK

    def Bell(self):
        self.bell_count += 1


@dataclass
class FakeNVDASink:
    spoken_messages: list[str] = field(default_factory=list)

    def message(self, text):
        self.spoken_messages.append(str(text))


def nvda_module_stubs(config_path: str = "", *, wx_module: FakeWx | None = None):
    """Yaygın NVDA modüllerini tek sözlükte sağlar."""
    import tempfile
    wx_module = wx_module or FakeWx()
    sink = FakeNVDASink()
    effective_config_path = str(config_path) if config_path else tempfile.gettempdir()

    class GlobalPlugin:
        def __init__(self, *args, **kwargs):
            super().__init__()

        def terminate(self):
            return None

    wx_core = module("wx._core", wxAssertionError=wxAssertionError)

    speech_mod = module(
        "speech",
        speak=getattr(sink, "speak", lambda *a, **k: None),
        cancelSpeech=lambda *a, **k: None,
    )
    speech_mod.__path__ = []

    if not hasattr(wx_module, "Dialog"):
        wx_module.Dialog = object
    if not hasattr(wx_module, "html2"):
        wx_module.html2 = module("wx.html2")

    stubs = {
        "wx": wx_module,
        "wx._core": wx_core,
        "wx.html2": wx_module.html2,
        "globalVars": module(
            "globalVars",
            appArgs=types.SimpleNamespace(configPath=effective_config_path),
        ),
        "globalPluginHandler": module(
            "globalPluginHandler",
            GlobalPlugin=GlobalPlugin,
        ),
        "ui": module("ui", message=sink.message),
        "gui": module("gui", mainFrame=FakeControl(), messageBox=lambda *a, **k: 0),
        "api": module("api", getFocusObject=lambda: None),
        "logHandler": module(
            "logHandler",
            log=type(
                "Log",
                (),
                {
                    "error": lambda *a, **k: None,
                    "warning": lambda *a, **k: None,
                    "info": lambda *a, **k: None,
                    "debug": lambda *a, **k: None,
                },
            )(),
        ),
        "speech": speech_mod,
        "speech.commands": module("speech.commands", CallbackCommand=lambda cb: cb),
        "tones": module("tones", beep=lambda *a, **k: None),
    }
    return stubs, sink, wx_module
