"""Session-wide guard that keeps tests off every non-loopback network.

Blocked attempts are recorded, so a test fails even when the code under test
swallows the connection error.
"""
import ipaddress
import os
import socket
import threading

_lock = threading.Lock()
_attempts: list[str] = []
_installed = False


class EgressBlocked(ConnectionRefusedError):
    """Raised in place of a non-loopback connection."""


def _host(value) -> str:
    if isinstance(value, (bytes, bytearray)):
        value = bytes(value).decode("ascii", "replace")
    return str(value if value is not None else "").strip().strip("[]").lower().rstrip(".")


def is_local(host) -> bool:
    name = _host(host)
    if name in ("", "localhost") or name.endswith(".localhost"):
        return True
    try:
        address = ipaddress.ip_address(name.split("%")[0])
    except ValueError:
        return False
    mapped = getattr(address, "ipv4_mapped", None)
    return (mapped or address).is_loopback


def _record(kind: str, host) -> None:
    with _lock:
        _attempts.append(f"{kind} {_host(host)[:120]}")


def drain() -> list[str]:
    with _lock:
        found = list(_attempts)
        _attempts.clear()
    return found


def _check(sock, address) -> None:
    if getattr(sock, "family", None) not in (socket.AF_INET, socket.AF_INET6):
        return
    if isinstance(address, tuple) and address and not is_local(address[0]):
        _record("connect", address[0])
        raise EgressBlocked(f"Test egress blocked: {_host(address[0])}")


def install() -> None:
    global _installed
    if _installed:
        return
    _installed = True
    # A loopback proxy would otherwise carry external traffic past the guard.
    for name in list(os.environ):
        if name.upper() in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"):
            os.environ.pop(name)
    os.environ["NO_PROXY"] = os.environ["no_proxy"] = "*"

    connect, connect_ex, sendto = socket.socket.connect, socket.socket.connect_ex, socket.socket.sendto
    getaddrinfo, gethostbyname = socket.getaddrinfo, socket.gethostbyname

    def guarded_connect(self, address):
        _check(self, address)
        return connect(self, address)

    def guarded_connect_ex(self, address):
        _check(self, address)
        return connect_ex(self, address)

    def guarded_sendto(self, data, *args):
        _check(self, args[-1])
        return sendto(self, data, *args)

    def guarded_getaddrinfo(host, *args, **kwargs):
        if not is_local(host) and _host(host) not in ("0.0.0.0", "::"):
            _record("resolve", host)
            raise socket.gaierror(socket.EAI_NONAME, f"Test egress blocked: {_host(host)}")
        return getaddrinfo(host, *args, **kwargs)

    def guarded_gethostbyname(host):
        if not is_local(host):
            _record("resolve", host)
            raise socket.gaierror(socket.EAI_NONAME, f"Test egress blocked: {_host(host)}")
        return gethostbyname(host)

    socket.socket.connect = guarded_connect
    socket.socket.connect_ex = guarded_connect_ex
    socket.socket.sendto = guarded_sendto
    socket.getaddrinfo = guarded_getaddrinfo
    socket.gethostbyname = guarded_gethostbyname

    if os.name == "nt":  # The proactor loop connects without socket.connect.
        from asyncio import windows_events

        iocp_connect = windows_events.IocpProactor.connect

        def guarded_iocp_connect(self, conn, address):
            _check(conn, address)
            return iocp_connect(self, conn, address)

        windows_events.IocpProactor.connect = guarded_iocp_connect
