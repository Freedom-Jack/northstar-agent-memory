"""Serve a private IPv4 endpoint without consulting the system resolver."""
from http.server import ThreadingHTTPServer
from socketserver import TCPServer


class LoopbackHTTPServer(ThreadingHTTPServer):
    def __init__(self, port, handler):
        super().__init__(("127.0.0.1", port), handler)

    def server_bind(self):
        # HTTPServer normally calls getfqdn() during bind. Our readers only
        # accept the numeric loopback Host and must start even with no DNS.
        TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address
