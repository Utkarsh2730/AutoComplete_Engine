import os
import threading

import storage
from trie import TOP, Trie, is_letters, load_blocked, load_words, one_change

FOLDER = os.path.dirname(os.path.abspath(__file__))
SMALL_SIZE = 10000
TIMES_TO_LEARN = 2
MIN_PAIR_WEIGHT = 2
LEARNED_SCORE = 0
MIN_LETTERS = 2
MAX_LETTERS = 30
MIN_NEAR_LETTERS = 4
MIN_PART_LETTERS = 5
SHORT_PARTS = ["fuck"]
EDGES = ".,!?;:()\"'“”‘’"
SENTENCE_ENDS = (".", "!", "?")
SHORT_FORMS = ["mr", "mrs", "ms", "dr", "prof", "st", "vs"]


def file_path(name):
    return os.path.join(FOLDER, name)


def by_popularity(item):
    word, score = item
    return (-score, word)


def split_words(text):
    words = []
    for part in text.lower().split():
        words.append(part.strip(EDGES))
    return words


def split_sentences(text):
    sentences = [[]]
    for part in text.split():
        words = split_words(part)
        sentences[-1] += words
        short_form = words[0] in SHORT_FORMS or "." in words[0]
        ending = part.rstrip(")\"'”’")
        if ending.endswith(SENTENCE_ENDS) and not (short_form and ending.endswith(".")):
            sentences.append([])
    return sentences


def squeeze(word):
    result = ""
    for letter in word:
        if not result.endswith(letter):
            result += letter
    return result


def has_text(word):
    for letter in word:
        if letter.isalnum():
            return True
    return False


def add_missing(words, extra):
    scores = dict(words)
    for word, score in extra:
        if word not in scores:
            scores[word] = score
    return list(scores.items())


def all_allowed(words, blocked):
    for word in words:
        if not is_letters(word) or word in blocked:
            return False
    return True


def add_missing_keys(pairs, extra):
    for key in extra:
        if key not in pairs:
            pairs[key] = extra[key]


def load_pairs(path, blocked):
    pairs = {}
    with open(path, encoding="utf-8-sig") as file:
        for line in file:
            parts = line.split("\t")
            if len(parts) != 3:
                continue
            word = parts[0].strip().lower()
            next_word = parts[1].strip().lower()
            try:
                weight = int(parts[2])
            except ValueError:
                continue
            if not all_allowed(word.split(" ") + [next_word], blocked):
                continue
            if word not in pairs:
                pairs[word] = {}
            if weight > pairs[word].get(next_word, 0):
                pairs[word][next_word] = weight
    return pairs


def count_next(pairs, before, word):
    for size in [1, 2]:
        if len(before) >= size:
            key = " ".join(before[-size:])
            if key not in pairs:
                pairs[key] = {}
            pairs[key][word] = pairs[key].get(word, 0) + 1


def load_sentences(path, blocked):
    pairs = {}
    with open(path, encoding="utf-8-sig") as file:
        for line in file:
            before = []
            for word in split_words(line):
                if not is_letters(word) or word in blocked:
                    before = []
                    continue
                count_next(pairs, before, word)
                before.append(word)
    return pairs


def heaviest_first(weights):
    words = []
    for word, weight in sorted(weights.items(), key=by_popularity):
        words.append(word)
    return words


class WordList:

    def __init__(self, words, blocked, starter_pairs, has_small=False):
        self.words = sorted(words, key=by_popularity)
        self.blocked = blocked
        self.blocked_shapes = set()
        for word in blocked:
            self.blocked_shapes.add(squeeze(word))
        self.blocked_parts = list(SHORT_PARTS)
        for word in blocked:
            if len(word) >= MIN_PART_LETTERS:
                self.blocked_parts.append(word)
        self.first_scores = dict(words)
        self.starter_pairs = starter_pairs
        self.has_small = has_small
        self.start_fresh()

    def start_fresh(self):
        self.big = Trie(self.words)
        self.small = None
        if self.has_small:
            self.small = Trie(self.words[:SMALL_SIZE])
        self.typed = {}
        self.pairs = {}

    def choose_trie(self, size):
        if size == str(SMALL_SIZE) and self.small is not None:
            return self.small
        return self.big

    def pick(self, word, times=1):
        found = self.big.pick(word, times)
        if self.small is not None:
            self.small.pick(word, times)
        return found

    def can_learn(self, word):
        if not is_letters(word):
            return False
        if len(word) < MIN_LETTERS or len(word) > MAX_LETTERS:
            return False
        if word in self.blocked or self.near_blocked(word):
            return False
        return True

    def near_blocked(self, word):
        shape = squeeze(word)
        if shape in self.blocked_shapes:
            return True
        for version in one_change(shape):
            if len(version) >= MIN_NEAR_LETTERS and version in self.blocked_shapes:
                return True
        for version in one_change(word):
            if len(version) >= MIN_NEAR_LETTERS and version in self.blocked:
                return True
        for part in self.blocked_parts:
            if part in word or part in shape:
                return True
        return False

    def is_learned(self, word):
        return word in self.big.scores and word not in self.first_scores

    def clicks(self, word):
        count = self.big.picks.get(word, 0)
        if self.is_learned(word):
            count -= TIMES_TO_LEARN
        return max(count, 0)

    def can_count(self, word):
        return word in self.big.scores or self.can_learn(word)

    def check_words(self, text):
        counted = False
        skipped = False
        for word in split_words(text):
            if self.can_count(word):
                counted = True
            elif has_text(word):
                skipped = True
        return counted, skipped

    def learn(self, text):
        new_words = []
        for words in split_sentences(text):
            new_words += self.learn_sentence(words)
        return new_words

    def learn_sentence(self, words):
        new_words = []
        before = []
        for word in words:
            if not self.can_count(word):
                before = []
                continue
            self.typed[word] = self.typed.get(word, 0) + 1
            if self.add_if_ready(word):
                self.pick(word, self.typed[word])
                new_words.append(word)
            count_next(self.pairs, before, word)
            before.append(word)
        return new_words

    def add_if_ready(self, word):
        if word in self.big.scores or self.typed[word] < TIMES_TO_LEARN:
            return False
        self.big.add_word(word, LEARNED_SCORE)
        if self.small is not None:
            self.small.add_word(word, LEARNED_SCORE)
        return True

    def add_likely(self, found, seen, weights, min_weight, learned):
        for word in heaviest_first(weights):
            if weights[word] < min_weight:
                continue
            if word in self.big.scores and word not in seen:
                found.append({"word": word, "learned": learned})
                seen.add(word)

    def likely_words(self, before, min_weight):
        found = []
        seen = set()
        for size in [2, 1]:
            if len(before) < size:
                continue
            key = " ".join(before[-size:])
            learned_pairs = self.pairs.get(key, {})
            starter_pairs = self.starter_pairs.get(key, {})
            needed = 1
            if size == 1:
                needed = min_weight
            self.add_likely(found, seen, learned_pairs, 1, True)
            self.add_likely(found, seen, starter_pairs, needed, False)
        return found

    def next_words(self, before):
        return self.likely_words(before, 1)[:TOP]

    def fitting_words(self, trie, before, prefix):
        fitting = []
        for item in self.likely_words(before, MIN_PAIR_WEIGHT):
            word = item["word"]
            if word.startswith(prefix) and word in trie.scores:
                fitting.append(word)
        return fitting[:TOP]

    def suggest(self, trie, before, prefix):
        top = trie.search(prefix)[0]
        fitting = self.fitting_words(trie, before, prefix)
        result = []
        for word in fitting + top:
            if word not in result:
                result.append(word)
        return result[:TOP], fitting

    def to_save(self):
        return {"picks": self.big.picks, "typed": self.typed, "pairs": self.pairs}

    def restore(self, data):
        if not isinstance(data, dict):
            return
        self.typed = self.allowed_counts(data.get("typed"))
        for word in self.typed:
            self.add_if_ready(word)
        pairs = data.get("pairs")
        if isinstance(pairs, dict):
            for key, counts in pairs.items():
                counts = self.allowed_counts(counts)
                if self.good_key(key) and counts:
                    self.pairs[key] = counts
        picks = storage.good_counts(data.get("picks"))
        for word, count in picks.items():
            self.pick(word, count)

    def good_key(self, key):
        words = key.split(" ")
        for word in words:
            if not self.can_count(word):
                return False
        return len(words) <= 2

    def allowed_counts(self, data):
        allowed = {}
        for word, count in storage.good_counts(data).items():
            if self.can_count(word):
                allowed[word] = count
        return allowed


class Engine:

    def __init__(self, save_path):
        self.save_path = save_path
        self.saved = True
        self.lock = threading.Lock()
        blocked_path = file_path("blocked.txt")
        extra_path = file_path("blocked_extra.txt")
        blocked = load_blocked(blocked_path).union(load_blocked(extra_path))
        english = load_words(file_path("words.tsv"), blocked_path, extra_path)
        extra = load_words(file_path("predicted_words.tsv"), blocked_path, extra_path)
        english = add_missing(english, extra)
        next_pairs = load_pairs(file_path("sentence_next.tsv"), blocked)
        hinglish = load_words(file_path("hinglish.tsv"), blocked_path, extra_path)
        add_missing_keys(next_pairs, load_pairs(file_path("predicted_next.tsv"), blocked))
        hinglish_pairs = load_sentences(file_path("hinglish_sentences.txt"), blocked)
        self.lists = {
            "english": WordList(english, blocked, next_pairs, has_small=True),
            "hinglish": WordList(hinglish, blocked, hinglish_pairs),
        }
        self.load_saved()

    def load_saved(self):
        saved = storage.load(self.save_path)
        for lang, word_list in self.lists.items():
            word_list.restore(saved.get(lang))

    def save(self):
        data = {}
        for lang, word_list in self.lists.items():
            data[lang] = word_list.to_save()
        return storage.save(self.save_path, data)

    def pick(self, lang, word):
        if self.lists[lang].pick(word):
            return self.save()
        return True

    def learn(self, lang, text):
        new_words = self.lists[lang].learn(text)
        self.saved = self.save()
        return new_words

    def reset(self):
        if not storage.delete(self.save_path):
            return False
        for word_list in self.lists.values():
            word_list.start_fresh()
        return True
