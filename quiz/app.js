/* SVリーグ選手クイズ（quiz.html）。問題は quiz.json（tools/quiz_build.py が players.html から毎日作る）。
   リーグと難易度で絞って10問を選ぶ（同じ選手・同じ種類が続かないように種類ごとに順番に取る）。 */
{
const PAGE='https://svdataleague.com/quiz.html';
const $=id=>document.getElementById(id);
const esc=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const MN={mix:'男女ミックス',men:'男子',women:'女子'},DN={1:'初級',2:'中級',3:'上級'},CN={men:'男子',women:'女子'};
let sg='mix',sd=1;
const LV=[[10,'SVマスター','全問正解。選手名鑑が頭に入っているレベルです。'],[8,'コアファン','かなりの通。毎週試合を追っている人の知識です。'],[5,'観戦なれ','基本はばっちり。気になる選手を名鑑でチェックすると、もっと楽しめます。'],[0,'これから伸びる','まだまだ伸びしろあり。試合を1つ観ると、次はぐっと解けるはずです。']];
let Q=[],st=null;
const shuf=a=>{a=a.slice();for(let i=a.length-1;i>0;i--){const j=Math.floor(Math.random()*(i+1));[a[i],a[j]]=[a[j],a[i]]}return a};
function pick(g,dv){
  const pool=shuf(Q.map((q,i)=>i).filter(i=>Q[i].d===dv&&(g==='mix'||Q[i].c===g)));
  const byT={};for(const i of pool)(byT[Q[i].t]??=[]).push(i);
  const ts=shuf(Object.keys(byT)),ids=[],us=new Set();
  let k=0;while(ids.length<10&&ts.some(t=>byT[t].length)){const t=ts[k++%ts.length],a=byT[t];
    while(a.length){const i=a.shift();if(!us.has(Q[i].u)){us.add(Q[i].u);ids.push(i);break}}}
  if(g==='mix'){/* keep both leagues */}
  return {m:g,d:dv,ids:shuf(ids),ord:ids.map(()=>shuf([0,1,2,3])),i:0,picks:[]};
}
function score(){return st.picks.filter(p=>p===0).length}
function renderQ(){
  const q=Q[st.ids[st.i]],ord=st.ord[st.i],n=st.ids.length,ans=st.picks[st.i];
  $('pn').textContent=`${st.i+1} / ${n}`;$('pb').style.width=((st.i+1)/n*100)+'%';$('ps').textContent='正解 '+score();
  $('qc').textContent=CN[q.c]+'・'+DN[st.d]+'　第'+(st.i+1)+'問';$('qt').textContent=q.q;
  $('qo').innerHTML=ord.map(k=>`<button class="opt" data-k="${k}"><span class="mk"></span><span>${esc(q.a[k])}</span></button>`).join('');
  const done=ans!==undefined;
  for(const b of $('qo').children){if(done){b.disabled=true;const k=+b.dataset.k;if(k===0)b.classList.add('ok');else if(k===ans)b.classList.add('ng')}}
  $('fb').hidden=!done;$('nx').hidden=!done;
  if(done){
    $('fb').innerHTML=`<b>${ans===0?'正解！':'残念…　正解は「'+esc(q.a[0])+'」'}</b><p>${esc(q.x)}${q.u?` <a href="${esc(q.u)}">${q.u.startsWith('teams')?'チームページ':'選手ページ'}を見る</a>`:''}</p>`;
    $('next').textContent=st.i+1<n?'次の問題へ':'結果を見る';
  }
}
function renderR(){
  const s=score(),n=st.ids.length,lv=LV.find(l=>s>=l[0]),up=st.d<3&&s>=8?`次は${DN[st.d+1]}に挑戦してみてください。`:'';
  $('rm').textContent='SVリーグ選手クイズ（'+MN[st.m]+'・'+DN[st.d]+'）';
  $('rs').innerHTML=`${s}<span> / ${n}</span>`;$('rl').textContent='SV知識レベル：'+lv[1];$('rd').textContent=lv[2]+up;
  const txt=`SVリーグ選手クイズ（${MN[st.m]}・${DN[st.d]}）で${n}問中${s}問正解！\nSV知識レベルは「${lv[1]}」でした。\n#SVリーグ #バレーボール #SVリーグ選手クイズ`;
  $('share').href='https://x.com/intent/post?text='+encodeURIComponent(txt)+'&url='+encodeURIComponent(PAGE);
  $('copy').onclick=async()=>{try{await navigator.clipboard.writeText(txt+'\n'+PAGE);$('cm').textContent='コピーしました'}catch(e){$('cm').textContent='コピーできませんでした。手動で選んでコピーしてください：'+txt}};
  $('rv').innerHTML=st.ids.map((id,i)=>{const q=Q[id],ok=st.picks[i]===0;return `<li class="${ok?'o':'x'}"><span class="mk">${ok?'○':'×'}</span><div><p>${esc(q.q)}</p><small>正解：${esc(q.a[0])}${ok?'':'（あなたの答え：'+esc(q.a[st.picks[i]])+'）'}</small></div></li>`}).join('');
}
function view(){
  if(!st||st.i===undefined){$('start').hidden=false;$('game').hidden=true;$('play').hidden=true;$('result').hidden=true;return}
  const fin=st.i>=st.ids.length;
  $('start').hidden=true;$('game').hidden=false;$('play').hidden=fin;$('result').hidden=!fin;
  fin?renderR():renderQ();
}
const press=(box,b)=>{for(const x of box.children)x.setAttribute('aria-pressed',x===b)};
$('gsel').addEventListener('click',e=>{const b=e.target.closest('button');if(!b)return;sg=b.dataset.v;press($('gsel'),b)});
$('dsel').addEventListener('click',e=>{const b=e.target.closest('button');if(!b)return;sd=+b.dataset.v;press($('dsel'),b)});
$('go').addEventListener('click',()=>{if(!Q.length)return;st=pick(sg,sd);view();scrollTo({top:0})});
$('qo').addEventListener('click',e=>{const b=e.target.closest('.opt');if(!b||b.disabled)return;st.picks[st.i]=+b.dataset.k;renderQ()});
$('next').addEventListener('click',()=>{st.i++;view();scrollTo({top:0})});
$('again').addEventListener('click',()=>{st=null;$('cm').textContent='';view();scrollTo({top:0})});
function start(){st=null;fetch('quiz.json').then(r=>r.json()).then(j=>{Q=j;view()}).catch(()=>{$('go').insertAdjacentHTML('afterend','<p class="note" style="color:#fff">問題を読み込めませんでした。ページを再読み込みしてください。</p>')})}
start();
}
