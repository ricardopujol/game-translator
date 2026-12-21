'use strict';
const $ = i => document.getElementById(i);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
const cls = n => n >= 90 ? 'ok' : n >= 70 ? 'mid' : 'bad';
const btn = (id, text, c = '', off = false) => `<button class="btn ${c}" id="${id}"${off ? ' disabled' : ''}>${text}</button>`;
const part = html => `<div class="part">${html}</div>`;

// One call to Python. Every answer is {ok: value} or {error: text, limit: bool}.
async function call(name, ...args) {
  const r = await pywebview.api[name](...args);
  if (r && r.error !== undefined) throw Object.assign(new Error(r.error), { limit: r.limit });
  return r?.ok;
}

let S = {};          // the frozen moment: frame, blocks, selection, word
let words = [];      // saved words of this game
let story = [];      // saved story of this game
let draft = '';      // unsent story text, kept between freezes
let check = null;    // the correction on screen
let settings = {}, mics = null;
let audio, find = '', slow = false;   // shortcut: "Lento" resets when the app restarts, save it in settings if he wants it kept

const fresh = () => ({ tab: 'word', state: 'read', blocks: [], sel: null, w: null, turn: (S.turn || 0) + 1, rec: '', note: '' });

// ---- freeze ----
async function freeze() {            // Python calls this after F8
  S = fresh();
  const turn = S.turn;
  check = null; find = '';
  $('words').innerHTML = '';
  const f = await call('frame');
  S.frame = f; settings = f.settings; $('hintkey').textContent = settings.key; words = f.words; story = f.story;
  if (f.black) S.state = 'black';
  if (!mics) call('mics').then(m => { mics = m; if (S.tab === 'sets') draw(); }).catch(() => {});
  $('shot').src = f.img;
  await $('shot').decode().catch(() => {});
  draw();
  await call('show');
  if (f.black) return;
  try {
    const blocks = await call('read');
    if (S.turn !== turn) return;
    S.blocks = blocks; S.state = blocks.length ? 'pick' : 'empty';
  } catch (e) { if (S.turn !== turn) return; S.state = 'empty'; S.note = e.message; }
  place(); draw();
}
function leave() { audio?.pause(); S.turn = (S.turn || 0) + 1; }   // Python calls this before it hides the window

function place() {
  const { w, h } = S.frame;
  $('words').innerHTML = S.blocks.map((b, n) => b.map((t, i) =>
    `<button class="w" data-b="${n}" data-i="${i}" aria-label="${esc(t.text)}" style="left:${(t.x - 3) / w * 100}%;top:${(t.y - 2) / h * 100}%;width:${(t.w + 6) / w * 100}%;height:${(t.h + 4) / h * 100}%"></button>`).join('')).join('');
}
function mark() {
  for (const b of $('words').children) {
    const s = S.sel;
    b.classList.toggle('on', !!s && +b.dataset.b === s.b && +b.dataset.i >= s.from && +b.dataset.i <= s.to);
  }
}

// ---- select: a click takes a word, a drag takes a phrase ----
let drag = null;
$('words').addEventListener('pointerdown', e => {
  const t = e.target.closest('.w'); if (!t) return;
  drag = { b: +t.dataset.b, at: +t.dataset.i };
  S.sel = { b: drag.b, from: drag.at, to: drag.at }; mark();
});
$('words').addEventListener('pointermove', e => {
  if (!drag) return;
  const t = document.elementsFromPoint(e.clientX, e.clientY).find(x => x.classList.contains('w'));
  if (!t || +t.dataset.b !== drag.b) return;
  const i = +t.dataset.i;
  S.sel = { b: drag.b, from: Math.min(i, drag.at), to: Math.max(i, drag.at) }; mark();
});
addEventListener('pointerup', () => { if (!drag) return; drag = null; pick(S.sel.from !== S.sel.to); });
$('words').addEventListener('keydown', e => {
  if (e.key !== 'Enter' && e.key !== ' ') return;
  const t = e.target.closest('.w'); if (!t) return;
  e.preventDefault();
  S.sel = { b: +t.dataset.b, from: +t.dataset.i, to: +t.dataset.i }; pick(false);
});

async function pick(exact) {
  const { b, from, to } = S.sel, block = S.blocks[b];
  const text = block.slice(from, to + 1).map(t => t.text).join(' ');
  audio?.pause(); mark(); side(block[from]);
  S.tab = 'word';
  const w = S.w = { phrase: text, busy: true, asked: [], exact };
  draw();
  Object.assign(w, await call('look', b, from, to));          // dictionary and sentence, at once
  if (S.w !== w) return;
  draw(); $('body').scrollTop = 0;
  try {
    const a = await call('explain', w.sentence, w.phrase, exact);
    if (S.w !== w) return;
    Object.assign(w, a);
    if (!exact) widen(a.read || a.phrase);
  } catch (e) { w.error = e.message; w.limit = e.limit; }
  w.busy = false;
  if (S.w === w) draw();
}
function widen(phrase) {              // mark the full expression on the picture
  const { b, from } = S.sel, block = S.blocks[b], norm = s => s.toLowerCase().replace(/[’]/g, "'").replace(/[«»".,;:!?…]/g, '').trim();
  const want = norm(phrase), n = want.split(/\s+/).length;
  for (let i = Math.max(0, from - n + 1); i <= from; i++)
    if (norm(block.slice(i, i + n).map(t => t.text).join(' ')) === want) { S.sel = { b, from: i, to: i + n - 1 }; mark(); return; }
}
function side(word) {                 // the panel moves to the left if it would cover the word
  const scale = innerWidth / S.frame.w, left = (word.x + word.w) * scale > innerWidth - 430;
  $('panel').classList.toggle('left', left); $('hint').classList.toggle('right', left);
}

// ---- draw ----
const TABS = [['word', 'Palabra'], ['list', 'Guardadas'], ['story', 'Historia'], ['sets', 'Ajustes']];
const saved = w => words.some(x => x.phrase === w.phrase);
const errorLine = (e, limit) => `<div class="warn">${limit ? 'Llegaste al límite de Claude. Esta es solo la respuesta del diccionario. Todavía puedes escuchar y decir la frase.' : `Claude no respondió: ${esc(e)}`}</div>`;

function speakPart(w) {
  const r = w.score, rec = S.rec === 'say';
  return `<div class="row">${btn('hear', 'Escuchar')}${btn('hearall', 'Escuchar la frase')}${btn('slow', 'Lento', slow ? 'on' : '')}${btn('say', rec ? 'Parar' : r ? 'Decirlo otra vez' : 'Decirlo', 'go', !settings.mic || S.rec === 'wait')}</div>` +
    (rec ? '<div class="dim">Te escucho. Di la frase.</div>' : S.rec === 'wait' ? '<div class="dim">Reviso tu pronunciación…</div>' :
      S.note ? `<div class="warn">${esc(S.note)}</div>` :
      !settings.mic ? '<div class="dim">El micrófono está apagado en Ajustes.</div>' :
      r ? `<div class="num">${r.score}<small> / 100</small></div><div class="ws" lang="fr">${r.words.map(x => `<span class="${cls(x.score)}">${esc(x.text)}<small>${x.score}</small></span>`).join('')}</div><div class="why">${esc(r.tip)}</div>` : '');
}
function askPart(w) {
  if (w.error) return '<div class="dim">Las preguntas necesitan a Claude.</div>';
  return w.asked.map(a => `<div class="why"><b>${esc(a.q)}</b><br>${a.a ? esc(a.a) : '<span class="dim">Claude escribe…</span>'}</div>`).join('') +
    `<div class="row">${btn('ex', 'Otro ejemplo')}${btn('formal', '¿Es formal?')}</div><form id="askf"><input type="text" id="askt" aria-label="Pregunta sobre esta frase" placeholder="Pregunta sobre esta frase" autocomplete="off"><button class="btn">Preguntar</button></form>`;
}
const nudge = () => { const f = S.frame; return f.remind && f.new_lines >= f.remind ? `<div class="nudge"><b>Tienes ${f.new_lines} líneas nuevas.</b> ¿Qué pasó? Cuéntalo en francés.<div class="row">${btn('tell', 'Contar la historia')}</div></div>` : ''; };

function wordTab() {
  const w = S.w;
  if (!w) return ({
    read: '<p>Leo el texto del juego…</p>',
    pick: '<p>Selecciona una palabra del juego. Para una frase, arrastra el mouse.</p>',
    empty: `<p>No encontré texto. Vuelve al juego y presiona ${esc(settings.key)} otra vez.</p>${S.note ? `<p class="dim">${esc(S.note)}</p>` : ''}`,
    black: '<p class="warn">La imagen está negra. Pon el juego en modo ventana sin bordes.</p>',
  })[S.state] + nudge();
  return `<div><h3 lang="fr">${esc(w.phrase)}</h3><div class="dim">${esc(w.dict)}</div></div>` +
    (w.busy ? '<div class="dim">Claude lee la frase…</div>' : w.error ? errorLine(w.error, w.limit) : `<div><div class="here">${esc(w.here)}</div><div class="why">${esc(w.why)}</div>${w.root ? `<div class="dim root">Raíz: ${esc(w.root)}</div>` : ''}</div>`) +
    (w.sentence ? `<div class="part" style="gap:2px"><div class="why" lang="fr">${esc(w.sentence)}</div><div class="dim">${esc(w.sentence_es)}</div></div>` : '') +
    part(speakPart(w)) + (w.busy ? '' : part(askPart(w)) + part(`<div class="row">${btn('save', saved(w) ? 'Guardada' : 'Guardar', saved(w) ? 'on' : '')}</div>`)) + (w.busy ? '' : nudge());
}
const rows = () => words.filter(w => (w.phrase + w.es).toLowerCase().includes(find.toLowerCase())).map(w =>
  `<div class="it"><button data-open="${w.id}"><b lang="fr">${esc(w.phrase)}</b><span class="dim">${esc(w.es || w.dict)}</span></button><span class="sc ${w.score == null ? 'dim' : cls(w.score)}">${w.score ?? 'Sin decir'}</span><button class="x" data-del="${w.id}" aria-label="Quitar ${esc(w.phrase)}">Quitar</button></div>`).join('') ||
  `<p class="dim">${words.length ? 'Ninguna palabra coincide.' : 'No hay palabras guardadas. Selecciona una palabra y después «Guardar».'}</p>`;
const listTab = () => `<div><h4>Palabras guardadas: ${words.length}</h4><div class="dim">${esc(S.frame.title)}. Primero, las de menor puntaje.</div></div><input type="search" id="find" aria-label="Buscar una palabra" placeholder="Buscar una palabra" value="${esc(find)}"><div id="rows">${rows()}</div><div class="dim">${S.frame.anki ? 'Las palabras nuevas van a Anki automáticamente.' : 'Anki no está abierto. Las palabras esperan en esta aplicación.'}</div>`;

function storyTab() {
  const known = part(`<h4>Lo que Claude sabe</h4>${story.map(t => `<div class="note"><span class="dim">${esc(t.day)}</span><button class="x" data-forget="${t.id}">Quitar</button><div class="why" lang="fr">${esc(t.text)}</div></div>`).join('') || '<div class="dim">Todavía nada. Cuenta algo en francés.</div>'}`);
  if (S.rec === 'correct') return '<p>Claude corrige tu texto…</p>' + known;
  if (check) {
    const bits = check.pieces.map(p => typeof p === 'string' ? esc(p) : `${p.wrong ? `<s>${esc(p.wrong)}</s> ` : ''}${p.right ? `<b>${esc(p.right)}</b>` : ''}`).join(' ');
    return `<h4>${check.count ? `${check.count} ${check.count === 1 ? 'corrección' : 'correcciones'}` : '¡Sin errores!'}</h4><div class="big" lang="fr">${bits}</div>` +
      check.reasons.map(r => part(`<div class="why"><b lang="fr">${esc(r.right)}</b>: ${esc(r.why)}</div>`)).join('') +
      `<div class="row">${btn('keep', 'Guardar en la historia', 'go')}${btn('back', 'Seguir escribiendo')}</div>` + known;
  }
  const rec = S.rec === 'talk', wait = S.rec === 'wait';
  return `<div><h4>¿Qué pasó en el juego?</h4><div class="dim">Cuéntalo en francés, con tus palabras.</div></div>${S.note ? `<div class="warn">${esc(S.note)}</div>` : ''}<textarea id="text" lang="fr" spellcheck="false" aria-label="Tu historia en francés">${esc(draft)}</textarea><div class="row">${btn('talk', rec ? 'Parar' : 'Hablar', rec ? 'on' : '', !settings.mic || wait)}${btn('fix', 'Corregir', 'go', rec || wait)}</div><div class="dim">${rec ? 'Te escucho. Presiona «Parar» cuando termines.' : wait ? 'Escribo lo que dijiste…' : 'Si hablas, revisa el texto antes de corregir.'}</div>` + known;
}
const setsTab = () => `<label for="key">Tecla para congelar y volver al juego</label><select id="key">${['F6', 'F7', 'F8', 'F9', 'F10', 'F11', 'F12', 'Pausa'].map(k => `<option${k === settings.key ? ' selected' : ''}>${k}</option>`).join('')}</select><label for="voice">Voz francesa</label><select id="voice">${['Denise', 'Henri'].map(k => `<option${k === settings.voice ? ' selected' : ''}>${k}</option>`).join('')}</select><label for="remind">Líneas nuevas antes del aviso de historia</label><input type="number" id="remind" min="0" max="99" value="${S.frame.remind}"><div class="dim">Solo para ${esc(S.frame.title)}. Con 0 no hay aviso.</div><label class="ck" for="mute"><input type="checkbox" id="mute"${settings.mute ? ' checked' : ''}>Silenciar el juego con ${esc(settings.key)}</label><label class="ck" for="pause"><input type="checkbox" id="pause"${settings.pause ? ' checked' : ''}>Pausar el juego con ${esc(settings.key)}</label><div class="dim">Pausar detiene todo el programa del juego. No lo uses en juegos en línea.</div><label class="ck" for="mic"><input type="checkbox" id="mic"${settings.mic ? ' checked' : ''}>Usar el micrófono</label><label for="device">Micrófono</label><select id="device"${settings.mic ? '' : ' disabled'}><option value="">${esc(mics ? `El de Windows: ${mics.default}` : 'El de Windows')}</option>${(mics ? mics.names : settings.device ? [settings.device] : []).map(k => `<option${k === settings.device ? ' selected' : ''}>${esc(k)}</option>`).join('')}</select><div class="dim">El sonido del micrófono no sale de tu computador.</div>${S.note ? `<div class="warn">${esc(S.note)}</div>` : ''}`;

function draw() {
  const id = document.activeElement?.id, top = $('body').scrollTop, ask = $('askt')?.value;
  $('tabs').innerHTML = TABS.map(([k, t]) => `<button id="t-${k}" data-tab="${k}" aria-pressed="${S.tab === k}">${t}</button>`).join('');
  $('body').innerHTML = { word: wordTab, list: listTab, story: storyTab, sets: setsTab }[S.tab]();
  if (ask && $('askt')) $('askt').value = ask;
  $('body').scrollTop = top;
  if (id) $(id)?.focus({ preventScroll: true });
}

// ---- actions ----
let esFr = '';
async function toFrench() {          // the Spanish field at the top, for writing the story
  const text = $('est').value.trim(), out = $('esout');
  if (!text) return;
  out.innerHTML = '<span class="dim">Claude traduce…</span>';
  try {
    const r = await call('to_french', text);
    esFr = r.fr;
    out.innerHTML = `<b>${esc(r.fr)}</b>${btn('hearfr', 'Escuchar')}${r.note ? `<span class="dim" lang="es">${esc(r.note)}</span>` : ''}`;
  } catch (x) { out.innerHTML = `<div class="warn" lang="es">${x.limit ? 'Llegaste al límite de Claude.' : `Claude no respondió: ${esc(x.message)}`}</div>`; }
}
async function play(text) {
  audio?.pause();
  try { const src = await call('voice', text); audio = new Audio(src); audio.playbackRate = slow ? 0.7 : 1; await audio.play(); }
  catch (e) { if (e.name !== 'AbortError') { S.note = `No pude leer la frase: ${e.message}`; draw(); } }
}
async function ask(q) {
  const w = S.w, item = { q, a: '' };
  w.asked = [item]; draw();
  try { item.a = await call('ask', q, w.phrase, w.sentence); } catch (e) { item.a = e.limit ? 'Llegaste al límite de Claude.' : e.message; }
  if (S.w === w) draw();
}
async function say() {
  if (S.rec === 'say') return call('stop');
  const w = S.w, turn = S.turn;
  audio?.pause(); S.rec = 'say'; S.note = ''; draw();
  try {
    await call('record', 'say');
    if (S.turn !== turn) return;
    S.rec = 'wait'; draw();
    w.score = await call('score', w.phrase);
    words = await call('words');
  } catch (e) { S.note = e.message; }
  if (S.turn === turn) { S.rec = ''; draw(); }
}
async function talk() {
  if (S.rec === 'talk') return call('stop');
  const turn = S.turn;
  audio?.pause(); S.rec = 'talk'; S.note = ''; draw();
  try {
    await call('record', 'talk');
    if (S.turn === turn) { S.rec = 'wait'; draw(); }
    const heard = await call('dictate');
    draft = `${draft} ${heard}`.trim();
  } catch (e) { S.note = e.message; }
  if (S.turn === turn) { S.rec = ''; draw(); }
}
async function fix() {
  if (!draft.trim()) return;
  const turn = S.turn;
  S.rec = 'correct'; S.note = ''; draw();
  let found = null;
  try { found = await call('correct', draft); }
  catch (e) { S.note = e.limit ? 'Llegaste al límite de Claude. Tu texto sigue aquí.' : e.message; }
  if (S.turn !== turn) return;
  check = found; S.rec = ''; draw();
}
async function save() {
  const w = S.w, old = words.find(x => x.phrase === w.phrase);
  words = old ? await call('remove_word', old.id) : await call('save', {
    phrase: w.phrase, es: w.here || '', why: w.why || '', dict: w.dict || '', sentence: w.sentence, sentence_es: w.sentence_es || '', score: w.score?.score ?? null });
  draw();
}
function open(id) {
  const x = words.find(w => w.id === id);
  S.sel = null; mark();
  S.w = { ...x, here: x.es, score: null, asked: [], error: x.es ? undefined : 'sin respuesta guardada' };
  S.tab = 'word'; S.note = ''; draw(); $('body').scrollTop = 0;
}

document.addEventListener('click', async e => {
  const b = e.target.closest('button'); if (!b || b.classList.contains('w')) return;
  const d = b.dataset, id = b.id;
  if (d.tab) { S.tab = d.tab; S.note = ''; if (d.tab === 'list') S.frame.anki = await call('anki'); draw(); $('body').scrollTop = 0; }
  else if (d.open) open(+d.open);
  else if (d.del) { words = await call('remove_word', +d.del); draw(); }
  else if (d.forget) { story = await call('forget', +d.forget); draw(); }
  else if (id === 'hearfr') play(esFr);
  else if (id === 'hear') play(S.w.phrase);
  else if (id === 'hearall') play(S.w.sentence);
  else if (id === 'slow') { slow = !slow; if (audio) audio.playbackRate = slow ? 0.7 : 1; draw(); }
  else if (id === 'say') say();
  else if (id === 'ex') ask('Dame otro ejemplo con esta expresión.');
  else if (id === 'formal') ask('¿Es formal o informal? ¿Cuándo se usa?');
  else if (id === 'save') save();
  else if (id === 'tell') { S.tab = 'story'; draw(); $('text')?.focus(); }
  else if (id === 'talk') talk();
  else if (id === 'fix') fix();
  else if (id === 'back') { check = null; draw(); $('text').focus(); }
  else if (id === 'keep') {
    const r = await call('keep_story', check.corrected, check.original);
    story = r.story; S.frame.new_lines = r.new_lines; check = null; draft = ''; draw();
  }
});
document.addEventListener('submit', e => { e.preventDefault(); if (e.target.id === 'esf') return toFrench(); const q = $('askt').value.trim(); $('askt').value = ''; if (q) ask(q); });
document.addEventListener('input', e => {
  if (e.target.id === 'text') draft = e.target.value;
  if (e.target.id === 'find') { find = e.target.value; $('rows').innerHTML = rows(); }
});
document.addEventListener('change', async e => {
  const t = e.target;
  if (t.id === 'remind') S.frame.remind = await call('set_remind', Math.max(0, Math.min(99, Math.round(+t.value) || 0)));
  else if (['key', 'voice', 'mic', 'device', 'mute', 'pause'].includes(t.id)) {
    S.note = '';
    try { settings = await call('set', t.id, t.type === 'checkbox' ? t.checked : t.value); } catch (x) { S.note = x.message; }
  } else return;
  draw();
});
