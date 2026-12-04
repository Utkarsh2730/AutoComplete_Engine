# Autocomplete Engine

**Type three letters, and it finds the right words among 99,885 in 3 steps, without checking the rest.**

A fast autocomplete engine for English and Hinglish. It uses a trie (a tree of letters) written by hand in Python, ranks words by popularity, and shows exactly how much work it saved compared with checking every word.

**Live demo:** https://autocomplete-engine-tawny.vercel.app
(Learning is off online. Run it locally to see every feature.)

## Try it in 60 seconds

| Type this | What you see |
|---|---|
| `hel` | help, held, hell, helped, helping: 102 matches in 3 steps, 99,783 words never looked at |
| `hel`, then **Compare speed** | The same suggestions as checking every word, hundreds of times faster |
| `hwllo` | Did you mean: hello |
| `a cup of c` | coffee comes first |
| Hinglish, then `kya ` | Next words: hai, hua, kar |

## The problem

Suggestions have to appear on every key press. The simple way checks every word in the list each time, so it slows down as the list grows.

## The idea

Words that start the same way share one path in a tree of letters:

```
start
 ├─ h ─ e ─ l ─┬─ p   (help)
 │             └─ d   (held)
 └─ c ─ a ─ t         (cat)
```

Typing `hel` follows three branches and stops. Every point in the tree already stores its 5 best words, so the answer is ready there. The work depends on the letters typed, not on the size of the list.

## Results

Time to find the suggestions for `hel` (median of 51 searches on a Mac):

| Words | Trie | Checking every word |
|---|---|---|
| 10,000 | 0.0002 ms | 0.106 ms |
| 99,885 | 0.0002 ms | 1.059 ms |

With about 10 times more words, checking every word took about 10 times longer. The trie time stayed flat. The cost is memory: about 81 MB for the large trie.

## How it meets the problem statement

| Requirement | How |
|---|---|
| Load a large list with popularity | 99,885 English words and 1,211 Hinglish words, each with a score |
| Find words beginning with the typed letters | The trie follows one branch per letter; **Show all matches** lists every match |
| Rank the suggestions | Times picked, then popularity, then A to Z |
| Show how it avoids checking every word | Matches, words never looked at and steps on screen; **Compare speed** times both ways |

## Extra features

- **Learns:** a chosen word moves up, and a new word is added after it is entered twice
- **Fixes typos:** "Did you mean" for one typing mistake
- **Uses context:** the last two words decide the next word, such as coffee after "a cup of"
- **Hinglish:** a separate word list and next words
- **Blocks rude words:** never suggested or learned, including close spellings
- **Remembers picks** after a restart
- **Works offline:** only Python's standard library

## Run it

You need Python 3. Nothing else has to be installed.

```bash
python3 server.py
```

Then open http://127.0.0.1:8000 and type `hel`. On Windows, use `python` instead of `python3`. Stop the server with Ctrl+C.

## Test it

```bash
python3 test_trie.py
```

It takes about 12 seconds and prints "All checks passed". The tests compare the trie with checking every word, before and after picks and learning, and also cover typos, saving, next words, blocked words, Hinglish and the server. They never touch your saved picks.

Beyond these tests, the app was checked with random inputs, thousands of random server requests and many requests at once, with no crashes or wrong search results. The code was also broken on purpose in 48 ways, and the tests caught all 48.

## Tech stack

| Part | What it uses |
|---|---|
| Web page | HTML, CSS and JavaScript, with no outside libraries |
| Server | Python `http.server`, JSON replies |
| Search engine | Trie written by hand in Python |
| Data | TSV word lists, JSON for saved picks |
| Hosting | Vercel for the online version, GitHub for the code |

## Project files

| File | Job |
|---|---|
| `trie.py` | The search engine |
| `engine.py` | Languages, learning and next words |
| `storage.py` | Reads and writes `picks.json` |
| `server.py` | The local web server |
| `public/` | The page: `index.html`, `style.css`, `script.js` |
| `api/index.py`, `vercel.json` | The online version |
| `test_trie.py` | The tests |
| `build_next_words.py` | Made `sentence_next.tsv` once; not needed to run the app |
| `.tsv` and `.txt` files | Word lists, next-word data and block lists |

## Deploy your own copy

1. In Vercel, choose **Add New → Project** and import this repository.
2. Keep the Framework Preset as **Other**, leave the build settings empty, and deploy.

`vercel.json` sends searches to `api/index.py`, and `.python-version` sets Python 3.14. Online, picks, learning and Reset are off, because visitors would share one history and saved files are not kept.

## Limits and next steps

**Limits**
- Hinglish is a small sample, and its scores are estimates.
- Typo help covers one mistake.
- Next words use only the last two words, and some look odd.
- Words with an apostrophe, hyphen, accent or number are not learned.
- Everyone using the same computer shares one history.
- No block list is complete.
- Tested on a Mac, with Python 3.9 and 3.14.

**Next**
- A compressed trie to use less memory
- More Hinglish data
- Separate history for each user

## Data credits

- `words.tsv`: derived from [wordfreq](https://github.com/rspeer/wordfreq) by Robyn Speer, CC BY-SA 4.0.
- `predicted_words.tsv`, `predicted_next.tsv`: from [PredictEd](https://github.com/oormicreations/PredictEd) by Oormi Creations, MIT (see `PREDICTED_LICENSE.txt`). Only the data is used; its code is not.
- `sentence_next.tsv`: counted from English sentences by [Tatoeba](https://tatoeba.org) contributors, [CC BY 2.0 FR](https://creativecommons.org/licenses/by/2.0/fr/). Changed: only word counts are kept, and rare pairs, blocked words and overused names are left out.
- `hinglish.tsv`, `hinglish_sentences.txt`: written for this project.

## Author

Utkarsh Sonthalia
