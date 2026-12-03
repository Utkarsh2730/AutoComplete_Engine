import bz2
import sys

from engine import Engine, file_path, heaviest_first, split_words

MIN_COUNT = 5
KEEP = 20
NAME_MIN_COUNT = 200
NAME_TIMES = 20
BILLION = 1000000000


def read_sentences(path):
    seen = set()
    with bz2.open(path, "rt", encoding="utf-8", errors="replace") as file:
        for line in file:
            parts = line.rstrip("\n").split("\t")
            if len(parts) == 3 and parts[2] not in seen:
                seen.add(parts[2])
                yield split_words(parts[2])


def count_words(path):
    counts = {}
    for words in read_sentences(path):
        for word in words:
            counts[word] = counts.get(word, 0) + 1
    return counts


def find_overused(counts, scores):
    total = sum(counts.values())
    overused = set()
    for word, count in counts.items():
        if word in scores and count > NAME_MIN_COUNT:
            rate = count * BILLION / total
            if rate > NAME_TIMES * scores[word]:
                overused.add(word)
    return overused


def count_pairs(path, scores, overused):
    pairs = {}
    for words in read_sentences(path):
        before = []
        for word in words:
            if word not in scores or word in overused:
                before = []
                continue
            for size in [1, 2]:
                if len(before) >= size:
                    key = " ".join(before[-size:])
                    if key not in pairs:
                        pairs[key] = {}
                    pairs[key][word] = pairs[key].get(word, 0) + 1
            before.append(word)
    return pairs


def write_pairs(pairs, path):
    rows = 0
    with open(path, "w", encoding="utf-8", newline="\n") as file:
        for key in sorted(pairs):
            for word in heaviest_first(pairs[key])[:KEEP]:
                count = pairs[key][word]
                if count >= MIN_COUNT:
                    file.write(key + "\t" + word + "\t" + str(count) + "\n")
                    rows += 1
    return rows


def main():
    if len(sys.argv) != 2:
        print("Use: python build_next_words.py eng_sentences.tsv.bz2")
        return
    scores = Engine(file_path("not_used.json")).lists["english"].big.scores
    overused = find_overused(count_words(sys.argv[1]), scores)
    print("Left out:", ", ".join(sorted(overused)))
    pairs = count_pairs(sys.argv[1], scores, overused)
    print("Rows written:", write_pairs(pairs, file_path("sentence_next.tsv")))


if __name__ == "__main__":
    main()
