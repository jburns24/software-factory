"""Visitors of an application in the test cluster. The tests judge a release by what they saw."""

import http.client
import ssl
import threading
import time
from collections import Counter


class Visitors:
    """Two visitors of one path: one always new, one who comes back with the same cookie."""

    def __init__(self, port: int, host: str, path: str):
        self.port, self.host, self.path = port, host, path
        self.new, self.returning, self.cookie = [], [], None
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._visit, daemon=True)

    def request(self, headers: dict | None = None):
        context = ssl._create_unverified_context()  # The test cluster has a self-signed certificate.
        connection = http.client.HTTPSConnection("127.0.0.1", self.port, timeout=5, context=context)
        try:
            connection.request("GET", self.path, headers={"Host": self.host, **(headers or {})})
            response = connection.getresponse()
            response.read()
            return response
        finally:
            connection.close()

    def _ask(self, headers=None):
        try:
            response = self.request(headers)
            return time.monotonic(), response.status, response.getheader("X-Version"), response
        except OSError as error:
            return time.monotonic(), str(error), None, None

    def _visit(self):
        while not self._stop.wait(0.1):
            self.new.append(self._ask())
            self.returning.append(self._ask({"Cookie": self.cookie} if self.cookie else None))
            # Come back as a visitor of the new version, as soon as one is handed out.
            response = self.returning[-1][3]
            if response and (cookie := response.getheader("Set-Cookie")):
                self.cookie = cookie.split(";")[0] if response.getheader("X-Version") == "v2" else None

    def __enter__(self):
        self._thread.start()
        return self

    def __exit__(self, *_):
        self._stop.set()
        self._thread.join()

    @property
    def all(self):
        return sorted(self.new + self.returning, key=lambda visit: visit[0])

    @property
    def errors(self):
        return [visit for visit in self.all if visit[1] != 200]

    def summary(self) -> str:
        """What visitors got, in blocks of five seconds."""
        blocks = {}
        for at, status, version, _ in self.all:
            blocks.setdefault(int(at - self.all[0][0]) // 5 * 5, Counter())[status, version] += 1
        return "\n".join(f"{second:4} s {dict(counts)}" for second, counts in blocks.items())

    def versions(self, last_seconds: float | None = None):
        since = time.monotonic() - last_seconds if last_seconds else 0
        return {visit[2] for visit in self.all if visit[0] >= since}
