"""Test launcher that denies non-loopback Python socket connections and DNS."""
from ipaddress import ip_address
from pathlib import Path
import runpy
import socket
import sys


def require_loopback(host):
    if host in (None, "", "localhost"):
        return
    try:
        if ip_address(host).is_loopback:
            return
    except ValueError:
        pass
    raise OSError("Offline test blocked a non-loopback connection")


connect = socket.socket.connect
connect_ex = socket.socket.connect_ex
getaddrinfo = socket.getaddrinfo


def local_connect(sock, address):
    require_loopback(address[0])
    return connect(sock, address)


def local_connect_ex(sock, address):
    require_loopback(address[0])
    return connect_ex(sock, address)


def local_getaddrinfo(host, *args, **kwargs):
    require_loopback(host)
    return getaddrinfo(host, *args, **kwargs)


if __name__ == "__main__":
    socket.socket.connect = local_connect
    socket.socket.connect_ex = local_connect_ex
    socket.getaddrinfo = local_getaddrinfo
    try:
        socket.create_connection(("192.0.2.1", 80))
    except OSError as exc:
        assert "Offline test blocked" in str(exc)
    else:
        raise AssertionError("The non-loopback connection guard was bypassed")
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    runpy.run_module("backend.api.main", run_name="__main__")

