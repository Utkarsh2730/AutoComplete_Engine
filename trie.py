TOP = 5
MIN_TYPO_LETTERS = 3
LETTERS = "abcdefghijklmnopqrstuvwxyz"


class Node:
    def __init__(self):
        self.children = {}
        self.top = []
        self.count = 0
        self.is_word = False


class Trie:
    def __init__(self, words):
        self.root = Node()
        self.scores = dict(words)
        self.picks = {}
        for word in sorted(self.scores, key=self.rank):
            self._add(word)

    def rank(self, word):
        return (-self.picks.get(word, 0), -self.scores[word], word)

    def _add(self, word):
        node = self.root
        for letter in word:
            if letter not in node.children:
                node.children[letter] = Node()
            node = node.children[letter]
            node.count += 1
            if len(node.top) < TOP:
                node.top.append(word)
        node.is_word = True

    def add_word(self, word, score):
        if word in self.scores or word == "":
            return False
        self.scores[word] = score
        node = self.root
        for letter in word:
            if letter not in node.children:
                node.children[letter] = Node()
            node = node.children[letter]
            node.count += 1
            self._put_in_top(node, word)
        node.is_word = True
        return True

    def _put_in_top(self, node, word):
        if word not in node.top:
            node.top.append(word)
        node.top.sort(key=self.rank)
        del node.top[TOP:]

    def _walk(self, prefix):
        node = self.root
        steps = 0
        for letter in prefix:
            steps += 1
            if letter not in node.children:
                return None, steps
            node = node.children[letter]
        return node, steps

    def search(self, prefix):
        node, steps = self._walk(prefix)
        if node is None:
            return [], 0, steps
        return list(node.top), node.count, steps

    def all_words(self, prefix):
        node, _ = self._walk(prefix)
        if node is None:
            return []
        found = []
        waiting = [(node, prefix)]
        while waiting:
            node, text = waiting.pop()
            if node.is_word:
                found.append(text)
            for letter, child in node.children.items():
                waiting.append((child, text + letter))
        return sorted(found, key=self.rank)

    def pick(self, word, times=1):
        if word not in self.scores:
            return False
        self.picks[word] = self.picks.get(word, 0) + times
        node = self.root
        for letter in word:
            node = node.children[letter]
            self._put_in_top(node, word)
        return True

    def corrections(self, typed):
        top, matches, _ = self.search(typed)
        if len(typed) < MIN_TYPO_LETTERS or matches >= TOP:
            return []
        found = []
        for word in one_change(typed):
            if word in self.scores and word not in top:
                found.append(word)
        found.sort(key=self.rank)
        return found[:TOP]

    def full_scan(self, prefix):
        matches = []
        for word in self.scores:
            if word.startswith(prefix):
                matches.append(word)
        matches.sort(key=self.rank)
        return matches[:TOP], len(matches)


def one_change(text):
    versions = set()
    for i in range(len(text) + 1):
        before = text[:i]
        after = text[i:]
        for letter in LETTERS:
            versions.add(before + letter + after)
        if len(after) >= 1:
            versions.add(before + after[1:])
            for letter in LETTERS:
                versions.add(before + letter + after[1:])
        if len(after) >= 2:
            versions.add(before + after[1] + after[0] + after[2:])
    versions.discard(text)
    return versions


def is_letters(word):
    for letter in word:
        if letter not in LETTERS:
            return False
    return word != ""


def load_blocked(path):
    blocked = set()
    with open(path, encoding="utf-8-sig") as file:
        for line in file:
            word = line.strip().lower()
            if word != "":
                blocked.add(word)
    return blocked


def load_words(path, blocked_path=None, extra_path=None):
    blocked = set()
    if blocked_path:
        blocked = load_blocked(blocked_path)
    if extra_path:
        blocked = blocked.union(load_blocked(extra_path))
    scores = {}
    with open(path, encoding="utf-8-sig") as file:
        for line in file:
            parts = line.split("\t")
            if len(parts) != 2:
                continue
            word = parts[0].strip().lower()
            try:
                score = int(parts[1])
            except ValueError:
                continue
            if not is_letters(word) or word in blocked:
                continue
            if word not in scores or score > scores[word]:
                scores[word] = score
    return list(scores.items())
