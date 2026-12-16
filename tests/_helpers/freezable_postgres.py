"""A door to the real test PostgreSQL that can be held shut.

A frozen database is not one that refuses: the connection is open, the query leaves,
and nothing comes back. No mock has that shape, so this is a small TCP relay between
the application and the real server, and ``freeze`` stops it relaying.
"""

from __future__ import annotations

import select
import socket
import threading
from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy.engine import URL


class FreezablePostgres:
    def __init__(self, url: URL) -> None:
        self._server = (url.host or "localhost", url.port or 5432)
        self._open = threading.Event()
        self._open.set()
        self._closed = False
        self._listener = socket.create_server(("127.0.0.1", 0))
        self.url = url.set(host="127.0.0.1", port=self._listener.getsockname()[1])
        threading.Thread(target=self._accept, daemon=True).start()

    @contextmanager
    def frozen(self, at_most: float) -> Iterator[None]:
        """Nothing passes inside the block, or for ``at_most`` seconds.

        The limit is for the code that does wait for the database on the event loop:
        with it, such a test fails on its assertion and does not hang for ever.
        """
        thaw = threading.Timer(at_most, self._open.set)
        thaw.daemon = True
        self._open.clear()
        thaw.start()
        try:
            yield
        finally:
            thaw.cancel()
            self._open.set()

    def close(self) -> None:
        self._closed = True
        self._open.set()
        self._listener.close()

    def _accept(self) -> None:
        while not self._closed:
            try:
                client, _ = self._listener.accept()
            except OSError:
                return
            threading.Thread(target=self._relay, args=(client,), daemon=True).start()

    def _relay(self, client: socket.socket) -> None:
        with client, socket.create_connection(self._server) as server:
            other = {client: server, server: client}
            while not self._closed:
                ready, _, _ = select.select([client, server], [], [], 0.2)
                for side in ready:
                    self._open.wait()
                    try:
                        data = side.recv(65536)
                        if not data:
                            return
                        other[side].sendall(data)
                    except OSError:
                        return
