// お問い合わせフォーム。送信内容は Firebase(Firestore) の contacts コレクションに保存する。
// 書き込みだけ許可し、読めるのは Firebase コンソールにログインした運営者だけ(firestore.rules)。
import { firebaseConfig } from '../predict/config.js';

const $ = (s) => document.querySelector(s);
const form = $('#ct-form'), msg = $('#ct-msg'), send = $('#ct-send');
const LAST = 'ct-last-sent';

let fs = null, db = null, me = null;

async function signIn() {
  if (me) return me;
  // Firebase JS SDK は勝敗予想と同じ predict/firebase.js を使う
  fs = await import('../predict/firebase.js');
  const app = fs.initializeApp(firebaseConfig);
  db = fs.getFirestore(app);
  const auth = fs.getAuth(app);
  me = await new Promise((resolve, reject) => {
    const stop = fs.onAuthStateChanged(auth, (u) => {
      if (u) { stop(); resolve(u); return; }
      fs.signInAnonymously(auth).catch(reject);
    });
  });
  return me;
}

form.addEventListener('submit', async (e) => {
  e.preventDefault();
  msg.textContent = '';
  const body = $('#ct-body').value.trim();
  if (!body) { msg.textContent = '内容を入力してください。'; $('#ct-body').focus(); return; }
  if ($('#ct-url').value) return; // ボット対策(人には見えない欄)
  const last = Number(localStorage.getItem(LAST) || 0);
  if (Date.now() - last < 60_000) { msg.textContent = '続けて送信する場合は、1分ほど時間をおいてください。'; return; }

  send.disabled = true;
  send.textContent = '送信中…';
  try {
    const u = await signIn();
    await fs.setDoc(fs.doc(fs.collection(db, 'contacts')), {
      uid: u.uid,
      kind: $('#ct-kind').value,
      name: $('#ct-name').value.trim().slice(0, 40),
      reply: $('#ct-reply').value.trim().slice(0, 200),
      body: body.slice(0, 2000),
      page: document.referrer.slice(0, 300),
      at: fs.serverTimestamp(),
    });
    localStorage.setItem(LAST, String(Date.now()));
    form.hidden = true;
    const st = $('#ct-status');
    st.textContent = 'お問い合わせを受け付けました。ありがとうございます。';
    st.hidden = false;
    st.scrollIntoView({ block: 'center' });
  } catch (err) {
    console.error(err);
    msg.textContent = '送信できませんでした。時間をおいてもう一度お試しください。';
  } finally {
    send.disabled = false;
    send.textContent = '送信する';
  }
});
