"""Let the cluster's nodes use a proxy that listens only on this machine's loopback address.

Usage: proxy_forward.py <address to listen on> <port>. The proxy is taken from HTTPS_PROXY.
"""

import os
import socket
import socketserver
import sys
import threading
from urllib.parse import urlsplit

PROXY = urlsplit(os.environ["HTTPS_PROXY"])


def copy(source: socket.socket, target: socket.socket) -> None:
    try:
        while data := source.recv(65536):
            target.sendall(data)
        target.shutdown(socket.SHUT_WR)
    except OSError:
        pass  # Either side may hang up at any time.


class Forward(socketserver.BaseRequestHandler):
    def handle(self):
        with socket.create_connection((PROXY.hostname, PROXY.port)) as proxy:
            back = threading.Thread(target=copy, args=(proxy, self.request))
            back.start()
            copy(self.request, proxy)
            back.join()


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


Server((sys.argv[1], int(sys.argv[2])), Forward).serve_forever()
