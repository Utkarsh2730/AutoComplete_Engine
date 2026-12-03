import os
import sys
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from engine import Engine
from server import Handler

ENGINE = Engine("")


class handler(Handler):
    learning = False

    def get_engine(self):
        return ENGINE

    def own_address(self):
        return True

    def answer(self):
        url = urlparse(self.path)
        route = parse_qs(url.query).get("route")
        if route:
            self.path = "/" + route[0] + "?" + url.query
        super().answer()
