import json
import os
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from engine import Engine, file_path, split_sentences

HOST = "127.0.0.1"
PORT = 8000
MAX_PREFIX = 50
MAX_SENTENCE = 500

CHANGES = ["/pick", "/learn", "/reset"]

PAGES = {
    "/": ("public/index.html", "text/html; charset=utf-8"),
    "/style.css": ("public/style.css", "text/css; charset=utf-8"),
    "/script.js": ("public/script.js", "text/javascript; charset=utf-8"),
}


def timed(function, prefix):
    start = time.perf_counter()
    result = function(prefix)
    seconds = time.perf_counter() - start
    return result, seconds * 1000


def clean(text, limit):
    return text.strip().lower()[:limit]


def clean_sentence(text):
    text = text.strip().lower()
    cut = text[:MAX_SENTENCE]
    if len(text) > MAX_SENTENCE and not text[MAX_SENTENCE].isspace():
        while cut != "" and not cut[-1].isspace():
            cut = cut[:-1]
    return cut


class Server(ThreadingHTTPServer):
    allow_reuse_address = os.name != "nt"
    request_queue_size = 50


class Handler(BaseHTTPRequestHandler):
    learning = True

    def get_engine(self):
        return self.server.engine

    def do_GET(self):
        try:
            self.answer()
        except ConnectionError:
            pass
        except Exception:
            self.send_error(500)

    def answer(self):
        if not self.own_address():
            self.send_error(403)
            return
        try:
            url = urlparse(self.path)
            self.query = parse_qs(url.query)
        except ValueError:
            self.send_error(400)
            return
        if url.path in PAGES:
            self.send_page(url.path)
            return
        allowed = self.learning and self.headers.get("X-Autocomplete") == "yes"
        if url.path in CHANGES and not allowed:
            self.send_error(403)
            return
        lang = self.get("lang", "english")
        if lang not in self.get_engine().lists:
            self.send_error(400, "Unknown list")
            return
        with self.get_engine().lock:
            data = self.find_answer(url.path, lang)
        if data is None:
            self.send_error(404)
        else:
            self.reply(json.dumps(data).encode(), "application/json")

    def own_address(self):
        port = str(self.server.server_port)
        our_addresses = [HOST + ":" + port, "localhost:" + port]
        return self.headers.get("Host") in our_addresses

    def get(self, name, default=""):
        return self.query.get(name, [default])[0]

    def find_answer(self, path, lang):
        engine = self.get_engine()
        word_list = engine.lists[lang]
        trie = word_list.choose_trie(self.get("size"))
        prefix = clean(self.get("prefix"), MAX_PREFIX)

        if path == "/suggest":
            return self.suggest(word_list, trie, prefix)
        if path == "/all":
            words = []
            if prefix != "":
                words = trie.all_words(prefix)
            return {"words": words}
        if path == "/compare" and prefix != "":
            return self.compare(trie, prefix)
        if path == "/pick":
            saved = engine.pick(lang, clean(self.get("word"), MAX_PREFIX))
            return {"ok": True, "saved": saved}
        if path == "/learn":
            text = clean_sentence(self.get("text"))
            counted, skipped = word_list.check_words(text)
            new_words = engine.learn(lang, text)
            return {"ok": True, "counted": counted, "skipped": skipped,
                    "newWords": new_words, "saved": engine.saved}
        if path == "/reset":
            return {"ok": engine.reset()}
        return None

    def suggest(self, word_list, trie, prefix):
        top = []
        fitting = []
        matches = 0
        steps = 0
        previous = clean(self.get("previous"), MAX_SENTENCE)
        before = split_sentences(previous)[-1]
        if prefix != "":
            usual, matches, steps = trie.search(prefix)
            top, fitting = word_list.suggest(trie, before, prefix)
        corrections = trie.corrections(prefix)
        next_words = []
        if prefix == "" and before != []:
            next_words = word_list.next_words(before)
        picks = {}
        learned = []
        for word in top:
            picks[word] = word_list.clicks(word)
            if word_list.is_learned(word):
                learned.append(word)
        return {"suggestions": top, "matches": matches, "steps": steps,
                "total": len(trie.scores), "picks": picks,
                "corrections": corrections, "next": next_words,
                "fitting": fitting, "learned": learned,
                "learning": self.learning}

    def compare(self, trie, prefix):
        trie_result, trie_ms = timed(trie.search, prefix)
        scan_result, scan_ms = timed(trie.full_scan, prefix)
        trie_top, matches, steps = trie_result
        scan_top, scan_matches = scan_result
        return {"trieMs": trie_ms, "scanMs": scan_ms, "steps": steps,
                "total": len(trie.scores), "same": trie_top == scan_top}

    def send_page(self, path):
        name, content_type = PAGES[path]
        with open(file_path(name), "rb") as file:
            self.reply(file.read(), content_type)

    def reply(self, body, content_type):
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def make_server(engine, port):
    server = Server((HOST, port), Handler)
    server.engine = engine
    return server


def main():
    print("Loading words...")
    try:
        engine = Engine(file_path("picks.json"))
    except OSError as error:
        print("Could not open a data file:", error.filename)
        return
    except UnicodeDecodeError:
        print("A data file is not saved as UTF-8 text, so the words could not be loaded.")
        return
    try:
        server = make_server(engine, PORT)
    except OSError:
        print("Port 8000 is busy. Is the server already running in another window?")
        return
    print("Ready. Open http://127.0.0.1:8000")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("Stopped.")
    server.server_close()


if __name__ == "__main__":
    main()
