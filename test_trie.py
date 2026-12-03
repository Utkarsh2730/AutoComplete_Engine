import contextlib
import http.client
import http.server
import io
import json
import os
import tempfile
import threading

import server as server_file
import storage
import api.index as online
from engine import Engine, add_missing, add_missing_keys, load_pairs, load_sentences, split_sentences
from server import clean, clean_sentence, make_server
from trie import TOP, Trie, load_words, one_change

FOLDER = os.path.dirname(os.path.abspath(__file__))
WORDS = os.path.join(FOLDER, "words.tsv")
BLOCKED = os.path.join(FOLDER, "blocked.txt")
PREFIXES = ["a", "h", "he", "th", "the", "hel", "pro", "zzzzqq"]

english = load_words(WORDS, BLOCKED)


def check_against_scan(trie):
    for prefix in PREFIXES:
        slow_top, slow_count = trie.full_scan(prefix)
        top, count, _ = trie.search(prefix)
        every = trie.all_words(prefix)
        assert top == slow_top, prefix
        assert count == slow_count == len(every), prefix
        assert every[:TOP] == slow_top, prefix


def write_file(folder, name, data):
    path = os.path.join(folder, name)
    with open(path, "wb") as file:
        file.write(data)
    return path


def test_search_and_picks():
    trie = Trie(english)
    assert len(trie.scores) == 99987
    check_against_scan(trie)
    top, count, steps = trie.search("hel")
    assert top == ["help", "held", "hell", "helped", "helping"]
    assert count == 102
    assert steps == 3
    for word in ["helping", "helping", "hello", "protein"]:
        assert trie.pick(word)
    check_against_scan(trie)
    assert trie.search("hel")[0][0] == "helping"


def test_odd_searches():
    trie = Trie(english)
    assert trie.search("zzzzqq")[:2] == ([], 0)
    assert trie.all_words("zzzzqq") == []
    assert trie.search("a" * 60)[:2] == ([], 0)
    assert trie.pick("notarealword") is False
    assert trie.pick("") is False
    for _ in range(200):
        assert trie.pick("helicopter")
    assert trie.search("hel")[0][0] == "helicopter"
    check_against_scan(trie)


def test_corrections():
    assert one_change("ab") >= {"a", "b", "ba", "abc", "xb", "xab"}
    assert "ab" not in one_change("ab")
    for size in [10000, 100000]:
        trie = Trie(english[:size])
        for typed in ["helo", "helllo", "hwllo", "hlelo"]:
            top = trie.search(typed)[0]
            fixes = trie.corrections(typed)
            assert "hello" in top + fixes, typed
            assert len(fixes) <= TOP
            assert fixes == sorted(fixes, key=trie.rank)
            for word in fixes:
                assert word in trie.scores and word not in top
    trie = Trie(english)
    assert trie.corrections("") == []
    assert trie.corrections("xq") == []
    assert trie.corrections("hel") == []
    assert trie.corrections("z" * 50) == []
    assert "shit" not in trie.corrections("shiit")
    small = Trie([("cat", 9), ("cats", 8), ("catty", 7), ("cot", 6), ("bat", 5)])
    assert small.corrections("cst") == ["cat", "cot"] and small.corrections("ct") == []
    assert small.corrections("cat") == ["cot", "bat"]
    small.add_word("catering", 1)
    assert small.corrections("cat") == ["cot", "bat"]
    small.add_word("cathode", 1)
    assert small.search("cat")[1] == 5 and small.corrections("cat") == []


def test_bad_lines_in_files():
    with tempfile.TemporaryDirectory() as folder:
        data = (b"\xef\xbb\xbfCat\t5\r\n\r\nno tab\r\ndog\tabc\r\n dog \t7\r\n"
                b"dog\t3\r\ndon't\t9\r\nbad\t8\r\ncat\t50\r\na\tb\t1\r\n")
        words = write_file(folder, "words.tsv", data)
        blocked = write_file(folder, "blocked.txt", b"\xef\xbb\xbf BAD \r\n\r\n")
        assert load_words(words, blocked) == [("cat", 50), ("dog", 7)]


def test_picks_after_restart():
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "picks.json")
        first = Engine(path)
        for _ in range(3):
            first.pick("english", "helping")
        first.pick("english", "notarealword")
        second = Engine(path)
        english = second.lists["english"]
        assert english.big.search("hel")[0][0] == "helping"
        assert english.small.search("hel")[0][0] == "helping"
        assert english.big.picks == {"helping": 3}
        check_against_scan(english.big)
        assert second.reset()
        assert not os.path.exists(path)
        assert english.big.search("hel")[0][0] == "help"
        assert second.reset()


def test_learning():
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "picks.json")
        engine = Engine(path)
        english = engine.lists["english"]
        assert engine.learn("english", "Hello zorblax!") == []
        assert "zorblax" not in english.big.scores
        assert engine.learn("english", "my zorblax, hello world") == ["zorblax"]
        before = english.big.search("hel")
        assert engine.learn("english", "helzorb helzorb") == ["helzorb"]
        after = english.big.search("hel")
        assert after[0][0] == "helzorb" and after[1] == before[1] + 1
        for trie in [english.big, english.small]:
            assert trie.search("zor")[0][0] == "zorblax"
            check_against_scan(trie)
            rebuilt = Trie(list(trie.scores.items()))
            assert rebuilt.search("zo")[1] == trie.search("zo")[1]
        assert english.pairs["hello"] == {"zorblax": 1, "world": 1}
        bad = ["q" * 31, "abc1", "don't", "shit", "caf\u00e9", "x-y", "<b>"]
        for word in bad:
            assert engine.learn("english", word + " " + word) == [], word
            assert word not in english.typed and word not in english.pairs
        assert not english.can_learn("q")
        assert english.can_learn("q" * 30) and english.can_learn("qz")
        engine.learn("english", "zebra 123 piano")
        assert "zebra" not in english.pairs
        assert engine.learn("english", "") == []
        assert split_sentences("I like tea. (Zebra!) runs") == [["i", "like", "tea"], ["zebra"], ["runs"]]
        assert split_sentences("Mr. Rao met Dr. Smith. Then left!") == [
            ["mr", "rao", "met", "dr", "smith"], ["then", "left"], []]
        assert split_sentences("the U.S. army e.g. this. ok") == [
            ["the", "u.s", "army", "e.g", "this"], ["ok"]]
        assert split_sentences("is it Mr.? yes") == [["is", "it", "mr"], ["yes"]]
        engine.learn("english", "walrus. piano banjo? \"violin!\" cello")
        assert english.pairs["piano"] == {"banjo": 1}
        for word in ["walrus", "banjo", "violin"]:
            assert word not in english.pairs
        english = Engine(path).lists["english"]
        assert english.to_save() == engine.lists["english"].to_save()
        assert english.big.search("zor") == engine.lists["english"].big.search("zor")
        check_against_scan(english.big)
        engine.reset()
        english = engine.lists["english"]
        assert "zorblax" not in english.big.scores
        assert english.to_save() == {"picks": {}, "typed": {}, "pairs": {}}
        assert english.big.search("hel") == before


def words_of(next_words):
    words = []
    for item in next_words:
        words.append(item["word"])
    return words


def test_next_words():
    with tempfile.TemporaryDirectory() as folder:
        engine = Engine(os.path.join(folder, "picks.json"))
        english = engine.lists["english"]
        assert words_of(english.next_words(["of"])) == [
            "the", "a", "his", "my", "this"]
        assert english.next_words(["zzzzqq"]) == []
        assert english.next_words([""]) == []
        engine.learn("english", "of mice")
        engine.learn("english", "of mice")
        engine.learn("english", "of men")
        engine.learn("english", "of the")
        engine.learn("english", "of qwxyz")
        assert words_of(english.next_words(["of"])) == [
            "mice", "men", "the", "a", "his"]
        assert english.next_words(["of"])[0]["learned"] is True
        assert english.next_words(["of"])[4]["learned"] is False
        data = (b"\xef\xbb\xbfA\tcat\t2\r\na\tcat\t9\r\na\tant\t9\r\n\r\n"
                b"a\tb\r\na\tdog\tx\r\na\tbad\t5\r\na\tx1\t5\r\n")
        path = write_file(folder, "pairs.tsv", data)
        assert load_pairs(path, {"bad"}) == {"a": {"cat": 9, "ant": 9}}


def test_lists_are_separate():
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "picks.json")
        engine = Engine(path)
        assert list(engine.lists) == ["english", "hinglish"]
        for word_list in engine.lists.values():
            check_against_scan(word_list.big)
        engine.pick("hinglish", "main")
        assert engine.lists["english"].big.picks == {}
        assert engine.learn("hinglish", "hello hello") == ["hello"]
        assert engine.learn("english", "hello hello") == []
        second = Engine(path)
        assert second.lists["hinglish"].big.picks == {"main": 1, "hello": 2}
        assert second.lists["english"].big.picks == {}


def test_predicted_words_join_english():
    old = [("cat", 100), ("dog", 80)]
    assert add_missing(old, [("cat", 3), ("cow", 2)]) == [
        ("cat", 100), ("dog", 80), ("cow", 2)]
    extra = load_words(os.path.join(FOLDER, "predicted_words.tsv"), BLOCKED)
    with tempfile.TemporaryDirectory() as folder:
        engine = Engine(os.path.join(folder, "picks.json"))
        trie = engine.lists["english"].big
        blocked = engine.lists["english"].blocked
        for word, _ in extra:
            assert word in trie.scores or word in blocked
        for word, score in english:
            if word not in blocked:
                assert trie.scores[word] == score
        assert "cumulonimbus" in trie.all_words("cumulo")


def test_previous_word_changes_order():
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "picks.json")
        engine = Engine(path)
        english = engine.lists["english"]
        for trie in [english.big, english.small]:
            usual = trie.search("s")[0]
            assert english.suggest(trie, [""], "s") == (usual, [])
            assert english.suggest(trie, ["zzzzqq"], "s") == (usual, [])
            top, fitting = english.suggest(trie, ["united"], "s")
            assert top[0] == "states" and fitting[0] == "states"
            assert top[:len(fitting)] == fitting and len(top) == 5
            assert len(set(top)) == len(top)
            assert trie.search("s")[0] == usual
            check_against_scan(trie)
        assert english.suggest(english.big, ["have"], "b")[0][0] == "been"
        engine.learn("english", "united schools")
        assert english.suggest(english.big, ["united"], "s")[0][:2] == ["schools", "states"]
        engine.learn("english", "united sqwxyz")
        assert "sqwxyz" not in english.suggest(english.big, ["united"], "s")[0]
        again = Engine(path).lists["english"]
        assert again.suggest(again.big, ["united"], "s")[0][:2] == ["schools", "states"]
        hinglish = engine.lists["hinglish"]
        engine.learn("hinglish", "bahut accha")
        assert hinglish.suggest(hinglish.big, ["bahut"], "a")[0][0] == "accha"
        english.starter_pairs = {"kettle": {"sings": 1, "boils": 2}}
        assert english.fitting_words(english.big, ["kettle"], "s") == []
        assert english.fitting_words(english.big, ["kettle"], "b") == ["boils"]
        assert words_of(english.next_words(["kettle"])) == ["boils", "sings"]


def test_two_words_before():
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "picks.json")
        engine = Engine(path)
        english = engine.lists["english"]
        usa = ["united", "states", "of"]
        assert english.suggest(english.big, usa, "a")[0][0] == "america"
        assert english.suggest(english.small, usa, "a")[0][0] == "america"
        assert words_of(english.next_words(usa))[0] == "america"
        cup = words_of(english.next_words(["a", "cup", "of"]))
        assert cup[:2] == ["coffee", "tea"]
        assert english.suggest(english.big, ["cup", "of"], "c")[0][0] == "coffee"
        assert english.suggest(english.big, ["cup", "of"], "t")[0][0] == "tea"
        for before in [["of"], ["cup", "of"]]:
            assert "america" not in english.suggest(english.big, before, "a")[0]
        assert words_of(english.next_words(["of"]))[0] == "the"
        assert english.next_words([]) == []
        check_against_scan(english.big)
        engine.learn("english", "purple kettle sings")
        again = Engine(path).lists["english"]
        assert again.to_save() == english.to_save()
        assert again.suggest(again.big, ["purple", "kettle"], "s")[0][0] == "sings"
        again.start_fresh()
        again.restore({"pairs": {"a b c": {"the": 1}, "of shit": {"the": 1},
                                 "": {"the": 1}, "of  the": {"the": 1}}})
        assert again.pairs == {}
        data = b"Two  words\tx\t5\r\nstates of\tAmerica\t9\r\nof bad\tx\t5\r\n"
        path = write_file(folder, "pairs.tsv", data)
        assert load_pairs(path, {"bad"}) == {"states of": {"america": 9}}
        old = {"of": {"the": 2}}
        add_missing_keys(old, {"of": {"mice": 9}, "in": {"a": 1}})
        assert old == {"of": {"the": 2}, "in": {"a": 1}}
        for word in ["know", "help", "thank", "look", "feel", "nice"]:
            assert len(english.next_words([word])) == 5, word
        english.starter_pairs["walrus"] = {"notinthelist": 9, "boils": 2}
        assert words_of(english.next_words(["walrus"])) == ["boils"]
        del english.starter_pairs["walrus"]
        for counts in english.starter_pairs.values():
            for word in counts:
                assert word not in english.blocked and word != "tom", word


def test_extra_blocked_words():
    with tempfile.TemporaryDirectory() as folder:
        engine = Engine(os.path.join(folder, "picks.json"))
        english = engine.lists["english"]
        blocked = english.blocked
        assert "bullshit" in blocked and "shit" in blocked
        assert "bsdk" in blocked and "chutiya" in blocked
        for word_list in engine.lists.values():
            for word in blocked:
                assert word not in word_list.big.scores, word
                assert word not in word_list.learn(word + " " + word), word
        assert english.big.search("fuck")[:2] == ([], 0)
        for typed in ["fuckk", "fuk", "bulshit", "bitchs", "shiit"]:
            for word in english.big.corrections(typed):
                assert word not in blocked, word
        for word in ["dickens", "scunthorpe", "yamashita", "assess", "cocktail",
                     "cumulative", "grape", "analysis", "montenegro", "hell"]:
            assert word in english.big.scores, word
        for word in ["blowjobz", "blowjobbb", "fuckk", "fuuck", "phuck", "chutiyaa",
                     "bsdkk", "shiiit", "asss", "fukk", "asssssss", "nigagers", "bokob",
                     "bkl", "bkkl", "fuckoff", "fuuckoff", "xxbitchxx", "cumslut", "gandmara"]:
            assert engine.learn("english", word + " " + word) == [], word
            assert engine.learn("hinglish", word + " " + word) == [], word
        for word in ["blowjob", "niggers", "boobs", "chutiya", "crappy", "harami"]:
            for version in one_change(word):
                allowed = version in english.big.scores
                assert allowed or not english.can_learn(version), version
        for word in ["zorblax", "grumbolt", "tanviksha", "predictify", "hackathoner"]:
            assert engine.learn("english", word + " " + word) == [word], word
        engine.reset()
        english.restore({"typed": {"blowjobz": 2}, "picks": {"blowjobz": 2}})
        assert english.to_save() == {"picks": {}, "typed": {}, "pairs": {}}
        english.restore({"picks": {"fuckin": 3}, "typed": {"fuckin": 3},
                         "pairs": {"fuckin": {"the": 2}, "of": {"fuckin": 2}}})
        assert english.to_save() == {"picks": {}, "typed": {}, "pairs": {}}


def test_hinglish():
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "picks.json")
        engine = Engine(path)
        hinglish = engine.lists["hinglish"]
        assert len(hinglish.words) >= 451
        found = hinglish.big.all_words("ac")
        assert "accha" in found and "acha" in found
        for word in found:
            assert (word, hinglish.big.scores[word]) in hinglish.words
        assert hinglish.next_words(["of"]) == []
        for word in ["ji", "sirf", "ya", "nhi", "bura", "mobile", "somvar"]:
            assert hinglish.big.search(word)[0].count(word) == 1, word
        assert words_of(hinglish.next_words(["kya"]))
        assert words_of(hinglish.next_words(["koi", "baat"]))[0] == "nahi"
        assert hinglish.suggest(hinglish.big, ["mera"], "n")[0][0] == "naam"
        for key, counts in hinglish.starter_pairs.items():
            for word in key.split() + list(counts):
                assert word in hinglish.big.scores, word
        path2 = write_file(folder, "s.txt", b"Aap kaise ho?\r\n\r\nek 2 teen\r\n")
        assert load_sentences(path2, set()) == {
            "aap": {"kaise": 1}, "kaise": {"ho": 1}, "aap kaise": {"ho": 1}}
        engine.learn("hinglish", "bahut accha")
        assert words_of(hinglish.next_words(["bahut"]))[0] == "accha"
        assert engine.lists["english"].next_words(["bahut"]) == []
        engine.pick("hinglish", "acha")
        assert hinglish.big.search("ac")[0][0] == "acha"
        second = Engine(path)
        assert second.lists["hinglish"].big.search("ac")[0][0] == "acha"
        assert second.lists["english"].big.picks == {}
        assert "achha" in hinglish.big.corrections("achhaa")


def test_damaged_files():
    bad_files = [b"", b"{not json", b"[1, 2]", b"null", b"5", b"\xff\xfe\x00",
                 b"[" * 100000, b'{"english": 7}', b'{"english": {"picks": [1]}}',
                 b'{"english": {"typed": 3, "pairs": {"a": 1, "b": {"c": "d"}}}}',
                 b'{"english": {"typed": {"shit": 9, "x1": 4}, "pairs": [2]}}',
                 b'{"english": {"picks": {"hello": "x", "help": -2, "held": true,'
                 b' "hell": 1e9, "zzzznope": 4}}}']
    with tempfile.TemporaryDirectory() as folder:
        engine = Engine(os.path.join(folder, "picks.json"))
        for data in bad_files:
            write_file(folder, "picks.json", data)
            with contextlib.redirect_stdout(io.StringIO()):
                engine.load_saved()
            assert engine.lists["english"].big.picks == {}, data[:30]
            assert engine.save()
            assert storage.load(engine.save_path)["english"]["picks"] == {}
            assert engine.lists["english"].pairs == {}
        counts = {"help": 1000000, "held": 1000001, "hell": 0, "helm": 1, "hello": True}
        assert storage.good_counts(counts) == {"help": 1000000, "held": 1000000, "helm": 1}


def test_startup_messages():
    def missing_file(path):
        raise FileNotFoundError(2, "missing", "words.tsv")

    def wrong_encoding(path):
        raise UnicodeDecodeError("utf-8", b"x", 0, 1, "bad")

    real_engine = server_file.Engine
    for broken, message in [(missing_file, "words.tsv"), (wrong_encoding, "UTF-8")]:
        server_file.Engine = broken
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            server_file.main()
        server_file.Engine = real_engine
        assert message in output.getvalue()


def test_failed_save():
    with tempfile.TemporaryDirectory() as folder:
        engine = Engine(os.path.join(folder, "missing", "picks.json"))
        with contextlib.redirect_stdout(io.StringIO()):
            assert engine.pick("english", "help") is False
            engine.learn("english", "hello")
        assert engine.saved is False
        engine.save_path = os.path.join(folder, "picks.json")
        assert engine.pick("english", "help") is True
        engine.learn("hinglish", "accha")
        assert engine.saved is True


def ask(port, address, headers={"X-Autocomplete": "yes"}):
    connection = http.client.HTTPConnection("127.0.0.1", port)
    connection.request("GET", address, headers=headers)
    reply = connection.getresponse()
    status, body = reply.status, reply.read()
    connection.close()
    if status == 200 and address not in ["/", "/style.css", "/script.js"]:
        return status, json.loads(body)
    assert b"Traceback" not in body
    return status, body


def check_server(port):
    status, data = ask(port, "/suggest?prefix=%20HEL%20&size=100000")
    assert status == 200
    assert data["suggestions"] == ["help", "held", "hell", "helped", "helping"]
    assert (data["matches"], data["steps"]) == (102, 3)
    assert data == ask(port, "/suggest?prefix=hel&size=banana")[1]
    assert ask(port, "/suggest?prefix=hel&size=10000")[1]["total"] == 10000
    assert len(ask(port, "/all?prefix=hel")[1]["words"]) == 102
    assert ask(port, "/suggest")[1]["suggestions"] == []
    assert ask(port, "/all?prefix=%20")[1]["words"] == []
    assert ask(port, "/suggest?prefix=" + "a" * 5000)[1]["steps"] <= 50
    assert ask(port, "/suggest?prefix=%F0%9F%98%80%00%FF%3Cb%3E")[0] == 200
    assert "hello" in ask(port, "/suggest?prefix=hwllo")[1]["corrections"]
    assert ask(port, "/suggest?prefix=hwllo")[1]["suggestions"] == []
    data = ask(port, "/suggest?prefix=&previous=of")[1]
    assert data["next"][0] == {"word": "the", "learned": False}
    data = ask(port, "/suggest?prefix=a&previous=states%20of")[1]
    assert data["suggestions"][0] == "america"
    data = ask(port, "/suggest?prefix=s&previous=United,")[1]
    assert data["suggestions"][0] == "states" and data["fitting"] == ["states"]
    assert data["picks"]["states"] == 0
    assert ask(port, "/suggest?prefix=h&previous=of")[1]["next"] == []
    assert ask(port, "/suggest?previous=made%20of.")[1]["next"] == []
    assert ask(port, "/suggest?prefix=a&previous=states%20of.")[1]["fitting"] == []
    assert ask(port, "/suggest?previous=%20.%20")[1]["next"] == []
    assert ask(port, "/suggest?prefix=hel&lang=predicted")[0] == 400
    data = ask(port, "/suggest?prefix=ac&lang=hinglish")[1]
    assert "accha" in data["suggestions"] and "acha" in data["suggestions"]
    assert ask(port, "/compare?prefix=ac&lang=hinglish")[1]["same"] is True
    assert ask(port, "/compare?prefix=hel")[1]["same"] is True
    assert ask(port, "/compare")[0] == 404
    assert ask(port, "/nothere")[0] == 404
    assert ask(port, "/../words.tsv")[0] == 404
    for route in ["/suggest", "/all", "/compare", "/pick"]:
        assert ask(port, route + "?prefix=hel&word=help&lang=klingon")[0] == 400
    assert b"<h1>" in ask(port, "/")[1]
    assert b"#box" in ask(port, "/style.css")[1]
    assert b"async function update" in ask(port, "/script.js")[1]
    for private in ["/picks.json", "/server.py", "/words.tsv", "/style.css/x"]:
        assert ask(port, private)[0] == 404
    assert ask(port, "/pick?word=notarealword")[1] == {"ok": True, "saved": True}
    assert ask(port, "/pick")[1] == {"ok": True, "saved": True}
    assert ask(port, "/pick?word=helping")[1] == {"ok": True, "saved": True}
    data = ask(port, "/suggest?prefix=hel&size=10000")[1]
    assert data["suggestions"][0] == "helping"
    assert data["picks"]["helping"] == 1
    threads = []
    for _ in range(20):
        threads.append(threading.Thread(target=ask, args=(port, "/pick?word=hello")))
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert ask(port, "/suggest?prefix=hello")[1]["picks"]["hello"] == 20
    ask(port, "/learn?text=grumbolt%20is%20here")
    data = ask(port, "/learn?text=grumbolt")[1]
    assert data == {"ok": True, "counted": True, "skipped": False, "newWords": ["grumbolt"], "saved": True}
    data = ask(port, "/suggest?prefix=gru")[1]
    assert data["picks"]["grumbolt"] == 0 and data["learned"] == ["grumbolt"]
    assert data["learning"] is True
    ask(port, "/pick?word=grumbolt")
    assert ask(port, "/suggest?prefix=gru")[1]["picks"]["grumbolt"] == 1
    for text in ["blowjob", "12345", "don't", "blowjobz", "...", ""]:
        data = ask(port, "/learn?text=" + text)[1]
        skipped = text not in ["...", ""]
        assert data == {"ok": True, "counted": False, "skipped": skipped, "newWords": [], "saved": True}, text
    for text in ["hello", "Zzyqx!", "hello%20-%20there"]:
        data = ask(port, "/learn?text=" + text)[1]
        assert data["counted"] is True and data["skipped"] is False, text
    data = ask(port, "/learn?text=blowjob%20hello")[1]
    assert data["counted"] is True and data["skipped"] is True
    assert ask(port, "/suggest?prefix=gru")[1]["suggestions"][0] == "grumbolt"
    assert ask(port, "/learn")[1] == {"ok": True, "counted": False, "skipped": False, "newWords": [], "saved": True}
    assert ask(port, "/suggest?prefix=" + "hello" * 11)[1]["steps"] <= 50
    assert clean("A" * 60, 50) == "a" * 50
    assert clean_sentence("x" * 495 + " hello") == "x" * 495 + " "
    assert clean_sentence("x" * 494 + " hello") == "x" * 494 + " hello"
    assert clean_sentence("x" * 500 + " hello") == "x" * 500
    assert clean_sentence("x" * 600) == ""
    assert ask(port, "/learn?text=" + "a%20" * 3000)[0] == 200
    data = ask(port, "/learn?text=" + "1" * 498 + "%20hello")[1]
    assert data["counted"] is False and data["skipped"] is True
    for route in ["/pick?word=help", "/learn?text=help", "/reset"]:
        assert ask(port, route, {})[0] == 403
    for route in ["/", "/suggest?prefix=hel"]:
        assert ask(port, route, {})[0] == 200
        assert ask(port, route, {"Host": "other.test"})[0] == 403
        assert ask(port, route, {"Host": "localhost:" + str(port)})[0] == 200
    assert ask(port, "/reset", {"Host": "other.test", "X-Autocomplete": "yes"})[0] == 403
    assert ask(port, "/suggest?prefix=gru")[1]["suggestions"][0] == "grumbolt"
    assert ask(port, "/reset")[1] == {"ok": True}
    assert ask(port, "/suggest?prefix=hel")[1]["suggestions"][0] == "help"


def test_server():
    with tempfile.TemporaryDirectory() as folder:
        engine = Engine(os.path.join(folder, "picks.json"))
        server = make_server(engine, 0)
        threading.Thread(target=server.serve_forever).start()
        try:
            check_server(server.server_port)
        finally:
            server.shutdown()
            server.server_close()


def check_online(port):
    assert ask(port, "/suggest?prefix=hel", {"Host": "demo.vercel.app"})[0] == 200
    data = ask(port, "/suggest?prefix=hel")[1]
    assert data["learning"] is False and data["matches"] == 102
    assert data == ask(port, "/api/index?route=suggest&prefix=hel")[1]
    assert data == ask(port, "/suggest?prefix=hel&route=suggest")[1]
    assert len(ask(port, "/api/index?route=all&prefix=hel")[1]["words"]) == 102
    assert ask(port, "/api/index?prefix=hel&route=compare")[1]["same"] is True
    assert "accha" in ask(port, "/suggest?prefix=ac&lang=hinglish")[1]["suggestions"]
    before = online.ENGINE.lists["english"].to_save()
    for route in ["pick?word=help", "learn?text=zorblax%20zorblax", "reset"]:
        assert ask(port, "/" + route)[0] == 403
        assert ask(port, "/api/index?route=" + route.replace("?", "&"))[0] == 403
    assert online.ENGINE.lists["english"].to_save() == before
    for path in ["/server.py", "/api/index", "/api/index?route=../server.py", "/api/index?route=nope"]:
        assert ask(port, path)[0] == 404, path
    assert ask(port, "/suggest?lang=klingon")[0] == 400


def test_online():
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), online.handler)
    threading.Thread(target=server.serve_forever).start()
    try:
        check_online(server.server_port)
    finally:
        server.shutdown()
        server.server_close()


def run_all():
    test_search_and_picks()
    test_odd_searches()
    test_corrections()
    test_bad_lines_in_files()
    test_picks_after_restart()
    test_learning()
    test_next_words()
    test_lists_are_separate()
    test_predicted_words_join_english()
    test_previous_word_changes_order()
    test_two_words_before()
    test_extra_blocked_words()
    test_hinglish()
    test_damaged_files()
    test_startup_messages()
    test_failed_save()
    test_server()
    test_online()
    print("All checks passed")


if __name__ == "__main__":
    run_all()
