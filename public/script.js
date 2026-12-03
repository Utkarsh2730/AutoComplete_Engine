const NOTES = {
  english: 'English words with their popularity, plus words from PredictEd.',
  hinglish: 'Our own Hinglish list with estimated scores.'
};
const EDGES = '.,!?;:()"\'“”‘’';
const LOCAL = ['127.0.0.1', 'localhost'].includes(location.hostname);
const SAVE_FAILED = 'Could not save to the disk. This will be lost when the server stops.';
const WAIT_LIMIT = 15000;
const MOVE_KEYS = ['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown', 'Home', 'End'];
let firstSuggestion = '';
let latest = 0;
let lastAsked = '';
let sending = false;
let waiting = false;
let tabWaiting = 0;
let enterWaiting = false;
let shownFor = 0;
let canLearn = true;

function byId(id) {
  return document.getElementById(id);
}

function findWord() {
  const text = byId('box').value;
  const caret = byId('box').selectionStart;
  let partStart = caret;
  let end = caret;
  while (partStart > 0 && text[partStart - 1].trim() !== '') partStart = partStart - 1;
  while (end < text.length && text[end].trim() !== '') end = end + 1;
  let start = partStart;
  while (start < end && EDGES.includes(text[start])) start = start + 1;
  while (end > start && EDGES.includes(text[end - 1])) end = end - 1;
  return { partStart: partStart, start: start, end: end };
}

function currentWord() {
  const place = findWord();
  return byId('box').value.slice(place.start, place.end).toLowerCase();
}

function previousWords() {
  const words = byId('box').value.slice(0, findWord().partStart).split(/\s/);
  const complete = [];
  for (const word of words) {
    if (word !== '') complete.push(word);
  }
  return complete.slice(-2).join(' ');
}

async function ask(path, extra) {
  const query = new URLSearchParams({
    prefix: currentWord(),
    previous: previousWords(),
    lang: byId('lang').value,
    size: byId('size').value
  });
  for (const name in extra) query.set(name, extra[name]);
  const reply = await fetch(path + '?' + query, {
    headers: { 'X-Autocomplete': 'yes' },
    signal: AbortSignal.timeout(WAIT_LIMIT)
  });
  if (!reply.ok) throw new Error('The server said ' + reply.status);
  return reply.json();
}

function showStatus(text, isError) {
  byId('status').textContent = text;
  byId('status').className = '';
  if (isError) byId('status').className = 'error';
}

function showError() {
  let advice = 'Check your internet connection and try again.';
  if (LOCAL) advice = 'Check that server.py is still running.';
  showStatus('No answer from the server. ' + advice, true);
}

function make(tag, text) {
  const element = document.createElement(tag);
  element.textContent = text;
  return element;
}

function clearOldResults() {
  byId('result').hidden = true;
  byId('result').replaceChildren();
  byId('all').hidden = true;
  byId('all').replaceChildren();
}

function clearSuggestions() {
  lastAsked = '';
  firstSuggestion = '';
  byId('list').replaceChildren(make('p', 'No suggestions, because the server is not answering.'));
  showFixes([]);
  showNext([]);
  byId('matches').textContent = '0';
  byId('skipped').textContent = '0';
  byId('steps').textContent = '0';
  byId('path').textContent = '';
}

function placeInText() {
  return previousWords() + '|' + currentWord();
}

function caretMoved() {
  if (placeInText() !== lastAsked) update();
}

function showSearching(mine) {
  if (mine === latest) showStatus('Searching...', false);
}

async function update() {
  latest = latest + 1;
  const mine = latest;
  lastAsked = placeInText();
  waiting = true;
  enterWaiting = false;
  clearOldResults();
  const slow = setTimeout(() => showSearching(mine), 200);
  try {
    const data = await ask('/suggest');
    if (mine !== latest) return;
    showStatus('', false);
    canLearn = data.learning;
    byId('reset').hidden = !canLearn;
    byId('enterNote').hidden = !canLearn;
    waiting = false;
    shownFor = mine;
    showSuggestions(data);
    showFixes(data.corrections);
    showNext(data.next);
    showSaved(data);
    if (tabWaiting === mine) finishTab();
  } catch (error) {
    if (mine === latest) {
      waiting = false;
      clearSuggestions();
      showError();
    }
  } finally {
    clearTimeout(slow);
  }
}

function showSuggestions(data) {
  const typed = currentWord();
  firstSuggestion = '';
  if (data.suggestions.length > 0) firstSuggestion = data.suggestions[0];
  const list = byId('list');
  list.replaceChildren();
  for (const word of data.suggestions) {
    const button = make('button', '');
    button.append(make('b', word.slice(0, typed.length)), word.slice(typed.length));
    if (data.fitting.includes(word)) {
      button.append(make('small', '(fits the words before)'));
    }
    if (data.learned.includes(word)) button.append(make('small', '(learned)'));
    const times = data.picks[word];
    if (times > 0) button.append(make('small', '(picked ' + times + 'x)'));
    button.onclick = () => pick(word);
    list.append(button);
  }
  if (data.suggestions.length === 0) list.append(make('p', emptyMessage(data)));
}

function emptyMessage(data) {
  if (currentWord() !== '') return 'No words start with these letters.';
  if (previousWords() === '') return 'Suggestions will appear here. Try typing hel.';
  if (data.next.length === 0) return 'No next word known yet. Keep typing.';
  return 'Choose a next word below, or keep typing.';
}

function canUse(word) {
  const typed = currentWord();
  return shownFor === latest || (typed !== '' && word.startsWith(typed));
}

function useWord(word) {
  if (canUse(word)) finishWord(word);
  else byId('box').focus();
}

function acceptFirst() {
  const typed = currentWord();
  if (typed === '' || !firstSuggestion.startsWith(typed)) return false;
  finishWord(firstSuggestion);
  return true;
}

function finishTab() {
  const saveAfter = enterWaiting;
  acceptFirst();
  if (saveAfter) learn();
}

function pressEnter() {
  if (waiting && tabWaiting === latest) enterWaiting = true;
  else learn();
}

async function pick(word) {
  if (!canUse(word)) {
    byId('box').focus();
    return;
  }
  const shown = finishWord(word);
  if (!canLearn) return;
  try {
    const data = await ask('/pick', { word: word });
    await shown;
    if (!data.saved) showStatus(SAVE_FAILED, true);
  } catch (error) {
    showError();
  }
}

function finishWord(word) {
  const text = byId('box').value;
  const place = findWord();
  const before = text.slice(0, place.start) + word;
  let after = text.slice(place.end);
  if (after === '') after = ' ';
  byId('box').value = before + after;
  const spaceAt = (before + after).indexOf(' ', before.length);
  let caret = (before + after).length;
  if (spaceAt !== -1) caret = spaceAt + 1;
  byId('box').focus();
  byId('box').setSelectionRange(caret, caret);
  return update();
}

function showFixes(words) {
  byId('fixArea').hidden = words.length === 0;
  byId('fixes').replaceChildren();
  for (const word of words) {
    const button = make('button', word);
    button.onclick = () => useWord(word);
    byId('fixes').append(button);
  }
}

function startNote() {
  if (byId('lang').value === 'hinglish') return 'From our own sample sentences, a basic starting set.';
  return 'Counted from Tatoeba sentences and PredictEd pairs, a basic starting set. Some look odd.';
}

function showNext(items) {
  byId('nextArea').hidden = items.length === 0;
  byId('next').replaceChildren();
  let fromStart = false;
  for (const item of items) {
    let label = item.word;
    if (item.learned) label = label + ' (learned)';
    const button = make('button', label);
    button.onclick = () => useWord(item.word);
    byId('next').append(button);
    if (!item.learned) fromStart = true;
  }
  let note = 'Learned from sentences you entered.';
  if (fromStart) note = startNote();
  byId('nextNote').textContent = note;
}

function showSaved(data) {
  const typed = currentWord();
  let skipped = 0;
  if (typed !== '') skipped = data.total - data.matches;
  byId('matches').textContent = data.matches.toLocaleString('en-US');
  byId('skipped').textContent = skipped.toLocaleString('en-US');
  byId('steps').textContent = data.steps;
  showPath(typed, data);
}

function showPath(typed, data) {
  byId('path').textContent = '';
  if (typed === '') return;
  let found = data.steps;
  let ending = '';
  if (data.matches === 0) {
    found = data.steps - 1;
    ending = ' (next letter not found)';
  }
  let path = 'Path: start';
  for (let i = 0; i < found; i = i + 1) path = path + ' → ' + typed[i];
  byId('path').textContent = path + ending;
}

byId('compare').onclick = async () => {
  if (currentWord() === '') {
    if (byId('status').className !== 'error') showStatus('Type some letters first.', false);
    return;
  }
  const mine = latest;
  try {
    const data = await ask('/compare');
    if (mine !== latest) return;
    let same = 'NO';
    if (data.same) same = 'yes';
    const times = Math.round(data.scanMs / Math.max(data.trieMs, 0.0001));
    byId('result').replaceChildren(
      make('p', 'Trie was about ' + times.toLocaleString('en-US') + 'x faster'),
      make('p', 'Trie: ' + data.trieMs.toFixed(4) + ' ms (' + data.steps + ' steps)'),
      make('p', 'Check every word: ' + data.scanMs.toFixed(2) + ' ms (' +
                data.total.toLocaleString('en-US') + ' words)'),
      make('p', 'Same suggestions: ' + same)
    );
    byId('result').hidden = false;
  } catch (error) {
    if (mine === latest) showError();
  }
};

byId('showAll').onclick = async () => {
  if (currentWord() === '') {
    if (byId('status').className !== 'error') showStatus('Type some letters first.', false);
    return;
  }
  const mine = latest;
  try {
    const data = await ask('/all');
    if (mine !== latest) return;
    byId('all').replaceChildren();
    for (const word of data.words) byId('all').append(make('div', word));
    if (data.words.length === 0) byId('all').append(make('div', 'No matches.'));
    byId('all').hidden = false;
  } catch (error) {
    if (mine === latest) showError();
  }
};

byId('reset').onclick = async () => {
  if (!confirm('Forget all picks, learned words and pairs in every list?')) return;
  try {
    const data = await ask('/reset');
    await update();
    if (data.ok) showStatus('Everything learned has been cleared.', false);
    else showStatus('Could not clear the saved file.', true);
  } catch (error) {
    showError();
  }
};

async function learn() {
  const text = byId('box').value;
  if (text.trim() === '' || sending) return;
  if (!canLearn) {
    showStatus('Learning is off in the online version.', false);
    return;
  }
  sending = true;
  try {
    const data = await ask('/learn', { text: text });
    if (byId('box').value === text) byId('box').value = '';
    await update();
    if (!data.saved) showStatus(SAVE_FAILED, true);
    else if (data.newWords.length > 0) showStatus('New word learned: ' + data.newWords.join(', '), false);
    else if (!data.counted) showStatus('Nothing was saved. Those words cannot be learned.', false);
    else if (data.skipped) showStatus('Saved, but some words were skipped because they cannot be learned.', false);
    else showStatus('Sentence saved. A new word is added after two uses.', false);
  } catch (error) {
    showError();
  } finally {
    sending = false;
  }
}

byId('box').addEventListener('keydown', event => {
  if (event.isComposing) return;
  if (event.key === 'Enter' && !event.repeat) pressEnter();
  if (event.key === 'Tab' && !event.shiftKey) {
    if (waiting && currentWord() !== '') {
      event.preventDefault();
      tabWaiting = latest;
    } else if (acceptFirst()) {
      event.preventDefault();
    }
  }
});

function changeList() {
  byId('size').disabled = byId('lang').value !== 'english';
  byId('note').textContent = NOTES[byId('lang').value];
  update();
}

byId('box').addEventListener('input', update);
byId('box').addEventListener('click', caretMoved);
byId('box').addEventListener('keyup', event => {
  if (MOVE_KEYS.includes(event.key)) caretMoved();
});
byId('size').addEventListener('change', update);
byId('lang').addEventListener('change', changeList);
changeList();
byId('box').focus();
