# Autocomplete Engine

An offline autocomplete demo. Type a few letters and it finds every word that begins with them, shows the most popular first, and reports how much work was saved compared with checking every word. It uses a trie (a tree of letters) written by hand in Python.

**Live demo:** https://autocomplete-engine-tawny.vercel.app (learning is off online; run it locally for every feature)

## How to run

You need Python 3. Nothing else has to be installed.

1. Open a terminal in this folder.
2. Run `python server.py` (on Mac: `python3 server.py`).
3. Open http://127.0.0.1:8000 in a browser and type `hel`.

Stop the server with Ctrl+C.

## How to test

Run `python test_trie.py` (on Mac: `python3 test_trie.py`). It takes about 12 seconds and prints "All checks passed". Your saved picks are not touched.

## How to deploy on Vercel

1. In Vercel, choose **Add New → Project** and import this repository.
2. Keep the Framework Preset as **Other**, leave the build settings empty, and deploy.

Nothing else is needed: `vercel.json` sends the searches to `api/index.py`, and `.python-version` sets Python 3.14.

The online version has search, typo help, next words and Compare. Learning, picks and Reset are off there, because visitors would share one history and saved files are not kept. Run it locally to use them.

## How it meets the problem statement

| Requirement | How |
|---|---|
| Load a large list with popularity | 99,885 English words and 1,181 Hinglish words, each with a score |
| Find words beginning with the typed letters | The trie follows one branch per letter; "Show all matches" lists every match |
| Rank suggestions | Times picked, then popularity, then A to Z |
| Show the work saved | Matches, words never looked at and steps; "Compare speed" times it against checking every word |

For `hel`, the search takes 3 steps and finds 102 matches.

## Extra features

- Remembers picks after a restart
- "Did you mean" for one typing mistake
- Next-word suggestions from the last two words
- Learns a new word after it is entered twice
- Tab accepts the first suggestion
- English and Hinglish
- Blocked words are never suggested or learned

## Files

| File | Job |
|---|---|
| `trie.py` | The search engine |
| `engine.py` | Languages, learning and next words |
| `storage.py` | Reads and writes `picks.json` |
| `server.py` | The web server |
| `public/index.html`, `public/style.css`, `public/script.js` | The page |
| `api/index.py`, `vercel.json` | The online version |
| `test_trie.py` | The tests |
| `build_next_words.py` | Made `sentence_next.tsv` once; not needed to run the app |
| `.tsv` and `.txt` files | Word data, next-word data and block lists |

## Limits

- Hinglish is a small sample, and its scores are estimates.
- Next words use only the last two words, and some look odd.
- Typo help covers one mistake.
- Words with an apostrophe, hyphen, accent or number are not learned.
- Everyone using the same computer shares one history.
- The block list is not complete, and a harmless new word close to a blocked word is not learned.
- Tested on a Mac only.
- The speed numbers online depend on the host.

## Data credits

- `words.tsv`: derived from [wordfreq](https://github.com/rspeer/wordfreq) by Robyn Speer, CC BY-SA 4.0.
- `predicted_words.tsv`, `predicted_next.tsv`: from [PredictEd](https://github.com/oormicreations/PredictEd) by Oormi Creations, MIT (see `PREDICTED_LICENSE.txt`). Only the data is used; its code is not.
- `sentence_next.tsv`: counted from English sentences by [Tatoeba](https://tatoeba.org) contributors, [CC BY 2.0 FR](https://creativecommons.org/licenses/by/2.0/fr/). Changed: only word counts are kept, and rare pairs, blocked words and overused names are left out.
- `hinglish.tsv`, `hinglish_sentences.txt`: written for this project.
