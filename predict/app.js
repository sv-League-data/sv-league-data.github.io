// 勝敗予想ページ。試合と集計は毎日の更新で作る静的JSON、予想の保存は Firebase(Firestore)。
import { firebaseConfig } from './config.js';

const FB = 'https://www.gstatic.com/firebasejs/13.5.1/';
const $ = (s) => document.querySelector(s);
const WD = '日月火水木金土';
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const ready = firebaseConfig.projectId && !firebaseConfig.projectId.startsWith('YOUR');

let games = [], ranking = null, me = null, picks = {}, league = 'men', sort = 'hit', fs = null, db = null;

const status = (msg) => { $('#pd-status').textContent = msg; $('#pd-status').hidden = !msg; };
const dayLabel = (d) => { const [y, m, dd] = d.split('-').map(Number); return `${m}月${dd}日(${WD[new Date(Date.UTC(y, m - 1, dd)).getUTCDay()]})`; };
const isOpen = (g) => !g.res && new Date(g.start) > new Date();
const team = (code, name) => `<a href="teams/${code}.html">${esc(name)}</a>`;

async function json(p) {
  try { const r = await fetch(p, { cache: 'no-cache' }); return r.ok ? r.json() : null; } catch { return null; }
}

function pct(v, side) {
  const n = v.h + v.a;
  return n ? Math.round((v[side] / n) * 100) : null;
}

function renderOpen() {
  const open = games.filter((g) => g.g === league && isOpen(g));
  const days = [...new Set(open.map((g) => g.date))].slice(0, 2); // 直近2試合日(週末1回分)まで
  const list = open.filter((g) => days.includes(g.date));
  if (!list.length) { $('#pd-open').innerHTML = '<p class="mute">いま予想できる試合はありません。</p>'; return; }
  let out = '', day = '';
  for (const g of list) {
    if (g.date !== day) { out += (day ? '</ul>' : '') + `<h3 class="day">${dayLabel(g.date)}</h3><ul class="games pd-games">`; day = g.date; }
    const p = picks[g.id], ph = pct(g.votes, 'h'), pa = pct(g.votes, 'a');
    const btn = (side, name) => `<button type="button" class="pd-pick" data-id="${g.id}" data-side="${side}" aria-pressed="${p === side}" ${ready && me ? '' : 'disabled'}>${esc(name)}</button>`;
    out += `<li class="game pd-game"><span class="t">${btn('h', g.hn)}</span><span class="sc tm">${esc(g.time || '時間未定')}</span><span class="t">${btn('a', g.an)}</span>`
      + (ph === null ? '' : `<div class="pd-vote" aria-label="みんなの予想 ホーム${ph}% アウェイ${pa}%"><i style="width:${ph}%"></i><span>${ph}%</span><span>${pa}%</span></div>`)
      + `<small>${team(g.h, g.hn)} 対 ${team(g.a, g.an)} ・ ${esc(g.venue)}</small></li>`;
  }
  $('#pd-open').innerHTML = out + '</ul>';
}

function renderPast() {
  const list = games.filter((g) => g.res && picks[g.id]).sort((a, b) => b.start.localeCompare(a.start)).slice(0, 20);
  if (!list.length) { $('#pd-past').innerHTML = '<p class="mute">採点済みの予想はまだありません。</p>'; return; }
  const hit = list.filter((g) => picks[g.id] === g.res).length;
  $('#pd-past').innerHTML = `<p class="note">直近${list.length}試合で${hit}試合的中（ランキングは開始前の予想だけを毎日集計します）。</p><ul class="games pd-games">`
    + list.map((g) => {
      const ok = picks[g.id] === g.res;
      return `<li class="game"><span class="t ${g.res === 'h' ? 'w' : ''}">${team(g.h, g.hn)}</span><span class="sc">${esc(g.hs)}<i>-</i>${esc(g.as_)}</span><span class="t ${g.res === 'a' ? 'w' : ''}">${team(g.a, g.an)}</span>`
        + `<small>${dayLabel(g.date)} ・ あなたの予想: ${esc(picks[g.id] === 'h' ? g.hn : g.an)} <b class="pd-${ok ? 'ok' : 'ng'}">${ok ? '的中' : 'はずれ'}</b></small></li>`;
    }).join('') + '</ul>';
}

function renderRank() {
  if (!ranking || !ranking.rows.length) return;
  const min = ranking.min_for_rate;
  let rows = ranking.rows.slice();
  if (sort === 'rate') {
    rows = rows.filter((r) => r.n >= min).sort((a, b) => b.hit / b.n - a.hit / a.n || b.hit - a.hit);
    $('#pd-rank-note').textContent = `的中率順は${min}試合以上予想した人が対象です。`;
  } else {
    $('#pd-rank-note').textContent = `参加${ranking.players}人。同じ的中数なら的中率の高い順。`;
  }
  const key = (r) => (sort === 'rate' ? r.hit / r.n : r.hit);
  rows.forEach((r, i) => { r.rk = i && key(r) === key(rows[i - 1]) ? rows[i - 1].rk : i + 1; });
  const isMe = (r) => me && r.uid === me.uid;
  const show = rows.filter((r, i) => i < 100 || isMe(r));
  const g = (x) => (x[0] ? `${x[1]}/${x[0]}` : '-');
  const html = show.map((r) => `<tr class="${isMe(r) ? 'pd-me' : ''}"><td class="rk">${r.rk}</td><td>${esc(r.name)}${isMe(r) ? ' <span class="tag">あなた</span>' : ''}</td>`
    + `<td class="n"><b>${r.hit}</b></td><td class="n">${r.n}</td><td class="n">${((r.hit / r.n) * 100).toFixed(1)}%</td><td class="n hide">${g(r.men)}</td><td class="n hide">${g(r.women)}</td></tr>`).join('');
  $('#pd-rank').innerHTML = html || '<tr><td colspan="7" class="mute">対象の人はまだいません。</td></tr>';
}

function renderAll() { renderOpen(); renderPast(); renderRank(); }

async function save(id, side) {
  const g = games.find((x) => x.id === id);
  if (!g || !isOpen(g)) { status('この試合の予想は締め切りました。'); return; }
  const prev = picks[id];
  picks[id] = side; renderOpen();
  try {
    await fs.setDoc(fs.doc(db, 'predictions', `${me.uid}_${id}`), { uid: me.uid, game: id, pick: side, at: fs.serverTimestamp() });
    status('');
  } catch (e) {
    picks[id] = prev; renderOpen();
    status('保存できませんでした。通信状態を確かめて、もう一度選んでください。');
  }
}

async function start() {
  const [g, r] = await Promise.all([json('predict/games.json'), json('predict/ranking.json')]);
  games = g ? g.games : [];
  ranking = r;
  renderAll();
  if (!ready) { status('予想の受付は準備中です。もうしばらくお待ちください。'); return; }

  const [{ initializeApp }, auth, store] = await Promise.all([
    import(FB + 'firebase-app.js'), import(FB + 'firebase-auth.js'), import(FB + 'firebase-firestore.js')]);
  const app = initializeApp(firebaseConfig);
  fs = store; db = store.getFirestore(app);
  const a = auth.getAuth(app);
  auth.onAuthStateChanged(a, async (u) => {
    if (!u) { auth.signInAnonymously(a).catch(() => status('ログインできませんでした。ページを読み込み直してください。')); return; }
    me = u;
    const [prof, mine] = await Promise.all([
      store.getDoc(store.doc(db, 'users', u.uid)),
      store.getDocs(store.query(store.collection(db, 'predictions'), store.where('uid', '==', u.uid)))]);
    picks = {};
    mine.forEach((d) => { picks[d.data().game] = d.data().pick; });
    const name = prof.exists() ? prof.data().name : '';
    $('#pd-nick').value = name;
    $('#pd-name').hidden = false;
    status(name ? '' : 'ランキングに載せるニックネームを決めてください（あとで変えられます）。');
    renderAll();
  });

  $('#pd-name').addEventListener('submit', async (e) => {
    e.preventDefault();
    const name = $('#pd-nick').value.trim().slice(0, 16);
    if (!name || !me) return;
    try {
      await store.setDoc(store.doc(db, 'users', me.uid), { name, at: store.serverTimestamp() });
      $('#pd-name-msg').textContent = '保存しました。ランキングには次の更新から反映されます。';
      status('');
    } catch { $('#pd-name-msg').textContent = '保存できませんでした。'; }
  });
}

document.addEventListener('click', (e) => {
  const b = e.target.closest('button');
  if (!b) return;
  if (b.dataset.g) { league = b.dataset.g; document.querySelectorAll('[data-g]').forEach((x) => x.setAttribute('aria-pressed', x === b)); renderOpen(); }
  else if (b.dataset.sort) { sort = b.dataset.sort; document.querySelectorAll('[data-sort]').forEach((x) => x.setAttribute('aria-pressed', x === b)); renderRank(); }
  else if (b.classList.contains('pd-pick') && me) save(b.dataset.id, b.dataset.side);
});

start();
