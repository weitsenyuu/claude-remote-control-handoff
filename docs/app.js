// Copyright (C) 2026-2027 weitsenyuu
// SPDX-License-Identifier: AGPL-3.0-only OR LicenseRef-Commercial
'use strict';
let en = new URLSearchParams(location.search).get('lang') === 'en', idle = 95, tokens = 210, moved = false, sure = true;
const t = (zh, english) => (en ? english : zh);
const ask = () => t('把剩下兩個測試也補完', 'Finish the last two tests too');
/* Five real moves: tokens per request, average of the eight before and the eight after. */
const CUTS = [[206953, 75406], [229943, 104019], [276995, 118586], [263641, 113073], [255841, 71707]];
const big = (n) => n.toLocaleString('en-US');
const away = (m) => { const h = Math.floor(m / 60), r = m % 60; return h ? t(`${h} 小時${r ? ` ${r} 分` : ''}`, `${h} h${r ? ` ${r} min` : ''}`) : t(`${r} 分鐘`, `${r} min`); };

const site = {
  brand: 'Remote Handoff', mark: '<path d="M4 5h7v14H4zM11 12h10M17 8l4 4-4 4"/>', repo: 'https://github.com/weitsenyuu/claude-remote-control-handoff',
  lang: () => (en ? 'en' : 'zh-Hant'), setLang: (v) => { en = v === 'en'; }, title: () => 'Claude Remote Control Handoff',
  words: () => ({ lang: `<button id="lang" type="button" value="${en ? '' : 'en'}">${en ? '中文' : 'English'}</button>`, drag: t('拖曳換頁', 'Drag to change page'), copy: t('複製', 'Copy'), copied: t('已複製', 'Copied'), selected: t('已選取', 'Selected') }),
  uniforms: ['heat', 'cx', 'cy', 'rad'], aim: { open: { heat: 1, cx: 200, cy: 200, rad: 120, rate: 8 }, rule: { heat: .5, cx: 200, cy: 200, rad: 80, rate: 6 } },
  scene: `vec3 glow(float x){return mix(mix(vec3(.16,.012,.01),vec3(.93,.16,.06),smoothstep(.05,.45,x)),mix(vec3(1.,.5,.19),vec3(1.,.93,.78),smoothstep(.72,1.05,x)),smoothstep(.35,.8,x));}
  vec3 scene(vec2 p){
    vec2 q=(p-vec2(cx,cy))/rad; float r=length(q), edge=r-1.-(.5-fbm(q*2.3+9.))*.05, d=edge*rad; vec3 c=vec3(.031,.033,.04);
    float air=.72+.56*fbm(q*1.7+vec2(0.,time*.14));
    c+=vec3(.93,.15,.07)*.5*heat*fade(d,rad*.2)*air+vec3(.36,.03,.1)*.7*heat*fade(d,rad*.75)*air+vec3(1.,.52,.24)*.55*heat*fade(d,5.);
    c+=vec3(.1,.13,.19)*.22*(1.-heat)*fade(d,rad*.3);
    if(d<1.5){
      float z=sqrt(max(0.,1.-min(r*r,1.))); vec2 uv=q/(.5+.5*z);
      float a=fbm(uv*2.1+vec2(time*.02,4.)), b=fbm(uv*4.7+a*2.+vec2(1.,-time*.03)), vein=pow(1.-abs(2.*fbm(uv*3.1+a*1.3)-1.),7.);
      float temp=heat*(.1+.62*a+.3*z)+vein*heat*.42-(1.-heat)*.1+.04*sin(time*.8+a*9.)*heat;
      float light=clamp(dot(vec3(q,z),normalize(vec3(-.5,-.65,.6))),0.,1.);
      vec3 rock=vec3(.085,.092,.108)*(.35+1.5*light)*(.55+.9*b)+vec3(.2,.27,.38)*pow(1.-z,3.)*.35*(.4+light);
      vec3 body=mix(rock,glow(temp),smoothstep(.02,.3,temp)); body+=glow(.5)*vein*.5*smoothstep(.0,.12,heat)*(1.-heat);
      c=mix(c,body,smoothstep(1.5,-1.5,d));
    }
    return c;}`,
  cast: (id, s, box) => box.style.setProperty('--heat', s.heat.toFixed(3)),
  pages: [
    { id: 'open', tone: 'dark', name: () => t('開場', 'Opening'), html: () => `<canvas data-light="open"></canvas><div class="coal" id="coal"></div>
      <div class="since" aria-hidden="true"><span>${t('上次回覆後，你離開了', 'Since the last reply')}</span><b id="since"></b></div><div class="reply" id="reply"><span class="lit">${ask()}</span></div>
      <div class="copy"><h1>${t('離開再久，<br>回來直接講。', 'Away for hours? <br>Just keep talking.')}</h1><p>${t('下一句話會帶著重點，到新的 Claude Code 對話接著做。手機上就能打開。', 'Your next message takes the key points into a fresh Claude Code session. Open it right on your phone.')}</p></div>` },
    { id: 'real', name: () => t('實際紀錄', 'Real use'), html: () => `<div class="copy"><h2>${t('放冷了，一句話<br>常要重讀整串。', 'Once it is cold, one line often rereads it all.')}</h2><p>${t('我的電腦 30 天裡，有 38 次隔了一小時以上，才回到很長的對話。', 'In 30 days on my Mac, I came back to a long session 38 times after at least an hour away.')}</p></div>
      <div class="object"><div class="returns"><div class="dots" aria-hidden="true">${Array.from({ length: 38 }, (_, i) => `<i class="${[5, 11, 14, 20, 25, 27, 32, 36].includes(i) ? 'warm' : ''}"></i>`).join('')}</div>
      <div class="key"><div><b>30</b>${t('幾乎整串重讀', 'reread almost all of it')}</div><div><b>8</b>${t('重讀得比較少', 'reread less')}</div></div></div></div>` },
    { id: 'after', name: () => t('換過去之後', 'After a move'), html: () => `<div class="copy"><h2>${t('換過去，<br>每次少讀六成。', 'After the move, each request reads 60% less.')}</h2><p>${t('我自己工作時換的五次，每次請求平均讀多少 token。用下去還會再變長。', 'Five moves from my own work, in average tokens per request. The new session grows again as you go.')}</p></div>
      <div class="object"><div class="cuts">${CUTS.map(([a, b], i) => `<div class="cut" style="--i:${i}"><div><i style="--w:${a / CUTS[2][0]}"></i>${big(a)}</div><div class="new"><i style="--w:${b / CUTS[2][0]}"></i>${big(b)}</div></div>`).join('')}</div></div>` },
    { id: 'move', tone: 'ground', name: () => t('換過去', 'The move'), html: () => `<div class="copy"><h2>${t('先停住，再帶過去。', 'Held first, then moved.')}</h2><p>${t('舊對話還沒開始讀，你的話就先留住。重點由程式直接摘錄，不用再請模型寫摘要。', 'Your message is stopped before the old session reads it. A script quotes the key points, so no model writes a summary.')}</p>${carrySwitch()}</div>${carryHtml(ask())}` },
    { id: 'rule', tone: 'dark', name: () => t('什麼時候換', 'When it moves'), html: () => `<canvas data-light="rule"></canvas><div class="copy"><h2>${t('又久又長，才會換。', 'Only when it is old and long.')}</h2><p>${t('離開滿一小時，對話也到 15 萬 token，兩個都要。', 'An hour away and 150,000 tokens. It takes both.')}</p></div>
      <div class="object"><div class="coal" id="coal2"></div></div>
      <div class="pulls"><p class="verdict" id="verdict" aria-live="polite"></p>
      <label class="pull"><span>${t('離開多久', 'Time away')}<b id="idleOut"></b></span><input type="range" id="idle" min="0" max="180" step="5" value="${idle}"></label>
      <label class="pull"><span>${t('對話多長', 'Session size')}<b id="sizeOut"></b></span><input type="range" id="size" min="10" max="400" step="10" value="${tokens}"></label></div>` },
    { id: 'work', tone: 'ground', name: () => t('做到一半', 'Mid-work'), html: () => `<div class="copy"><h2>${t('做到一半，<br>也能自己換。', 'It can move mid-work too.')}</h2><p>${t('一直做沒停，對話到 17 萬 token，Claude 會收到提示。要不要換由它判斷。我的紀錄裡，41 次提示後來換了 16 次。', 'At 170,000 tokens with no break, Claude gets a notice and decides. In my log, 16 sessions moved after 41 notices.')}</p></div>
      <div class="object"><ol class="steps" id="work">${[t('把手上這一步做完', 'Finish the step in hand'), t('自己寫好交接', 'Write the handoff'), t('開新對話接著做', 'Carry on in a new session')].map((x, i) => `<li style="--i:${i}"${i === 2 ? ' class="last ok"' : ''}><i>${TICK}</i><b>${x}</b></li>`).join('')}</ol></div>` },
    { id: 'sure', tone: 'ground', name: () => t('收到才算', 'Receipt'), html: () => `<div class="copy"><h2>${t('看到你的話，<br>才算收到。', 'Received means it saw your words.')}</h2><p>${t('它會去新對話的紀錄裡找。找不到就停下來，訊息留在你的電腦，不會做兩次。', 'It looks for your message in the new session’s own record. If it is not there, it stops and keeps the message on your computer.')}</p>${sureSwitch()}</div>${checksHtml([t('新對話開好了', 'The new session is open'), t('手機連得到', 'Your phone can reach it')])}` },
    { id: 'start', tone: 'ground', name: () => t('安裝', 'Install'), html: () => `<div class="copy"><h2>${t('裝好，先試一次。', 'Install it. Try it once.')}</h2></div><div class="list">
      <div><b>${t('在終端機安裝', 'Install from a terminal')}</b>${code('claude plugin install remote-control-handoff --marketplace weitsenyuu/claude-remote-control-handoff')}</div>
      <div><b>${t('在 Claude Code 裡試一次，不用等', 'Try it in Claude Code, no waiting')}</b>${code('/remote-control-handoff:handoff try')}</div>
      <div><b>${t('喜歡再打開', 'Like it? Turn it on')}</b>${code('/remote-control-handoff:handoff on')}</div></div>
      <p class="note">${t('打開之前只會提醒，不會自己換。需要 macOS 或 Linux、Python 3.9 以上，還有能用 Remote Control 的 Claude 帳號。', 'Until you turn it on, it only tells you. Needs macOS or Linux, Python 3.9 or later, and a Claude account with Remote Control.')}</p>` },
    { id: 'end', name: () => t('限制', 'Limits'), html: () => `<div class="copy"><h2>${t('用之前，先知道。', 'Good to know first.')}</h2></div><div class="list">${[
      [t('省多少要看對話', 'Savings vary'), t('新對話要重新建立內容，新算的 token 會變多。還沒放冷就換，可能更花。', 'The new session builds its own context, so new tokens go up. While it is still warm, moving can cost more.')],
      [t('有些不會換', 'Some messages stay'), t('指令，或開頭打「留在這裡」的訊息。', 'Commands, and a message that starts with “stay here”.')],
      [t('權限照舊', 'Same permissions'), t('舊對話能直接改檔，新對話也可以。想重新問你，可以改設定。', 'If the old session could edit files, so can the new one. You can set it to ask again.')],
      [t('不是每次都成功', 'Not every try works'), t('我的紀錄裡，自動開新對話 8 次，成功 5 次。沒開成就留在原處。', 'In my log, 5 of 8 automatic tries opened. If not, your message stays where it was.')],
    ].map(([b, p]) => `<div><b>${b}</b><p>${p}</p></div>`).join('')}</div><div class="links"><a class="act" href="${site.repo}">${t('看 GitHub', 'View on GitHub')}</a><p class="note">${t('AGPL-3.0 或商業授權，與 Anthropic 無關', 'AGPL-3.0 or commercial license. Not affiliated with Anthropic')}</p></div>` },
  ],
  show() { spot(); showRule(); showCarry(moved); showSure(sure); showAway(reduce.matches ? 1 : 0); $$('input[type=range]').forEach(slide); },
  resize() { spot(); showRule(); },
  arrive(id) {
    if (reduce.matches) return;
    if (id === 'open') { spot(); showAway(0); later(() => glide(2600, (x) => showAway(x)), 1500); }
    if (id === 'move') { showCarry(false); later(() => showCarry(true), 1500); } else showCarry(false);
    if (id === 'sure') { showSure(true); later(() => { $('#checks').classList.add('fast'); }, 1500); } else $('#checks').classList.remove('fast');
  },
  drag(x) { if (x.id === 'idle') idle = +x.value; else tokens = +x.value; showRule(); },
  press(b, d) { if (d.carry) { hush(); showCarry(!!+d.carry); } if (d.sure) { $('#checks').classList.add('fast'); showSure(!!+d.sure); } },
};
/* The shader draws each ember where the layout left room for it. */
function spot() {
  for (const [id, el] of [['open', '#coal'], ['rule', '#coal2']]) { const r = $(el).getBoundingClientRect(), b = $('#p-' + id).getBoundingClientRect(), to = site.aim[id]; to.rad = r.width / 2 * .84; to.cx = r.left - b.left + r.width / 2; to.cy = r.top - b.top + r.height / 2; if (lit[id]) Object.assign(lit[id], { rad: to.rad, cx: to.cx, cy: to.cy }); }
}
const warmth = (m) => Math.exp(-((m / 62) ** 2) * 1.5);
function showAway(x) { const m = Math.round(x * 24) * 5; site.aim.open.heat = Math.max(.015, warmth(m)); $('#since').textContent = m ? away(m) : t('剛剛', 'just now'); $('#reply').classList.toggle('hidden', x < 1); }
function showRule() {
  const yes = idle >= 60 && tokens >= 150; site.aim.rule.heat = Math.max(.015, warmth(idle));
  $('#idleOut').textContent = away(idle); $('#sizeOut').textContent = t(`${tokens / 10} 萬 token`, `${tokens},000 tokens`);
  $('#verdict').classList.toggle('lit', yes); $('#verdict').textContent = yes ? t('換到新對話', 'Move to a new session') : idle >= 60 ? t('不長，留在原本的對話', 'Short enough. Stay here') : t('還是暖的，留在原本的對話', 'Still warm. Stay here');
}
/* Old session, new session, and what goes along. The message waits in the old one first. */
const carryHtml = (say) => `<div class="object"><div class="carry" id="carry">
    <div class="box from"><b>${t('舊對話', 'Old session')}</b><small id="fromNote"></small></div><div class="box to"><b>${t('新對話', 'New session')}</b><small id="toNote"></small></div>
    ${[t('最初的要求', 'First request'), t('最近的要求', 'Recent ones'), t('最後的回覆', 'Last reply')].map((x, i) => `<span class="bit" style="--i:${i}">${x}</span>`).join('')}<span class="bit mine lit" style="--i:3">${say}</span></div></div>`;
function showCarry(on) {
  moved = on; $('#carry').classList.toggle('moved', on); $$('[data-carry]').forEach((b) => b.setAttribute('aria-pressed', !!+b.dataset.carry === on));
  $('#fromNote').textContent = on ? t('沒有開始處理', 'Never started on it') : t('先停在這裡', 'Held here first'); $('#toNote').textContent = on ? t('從這裡接著做', 'Carries on here') : t('等著接手', 'Waiting');
}
const carrySwitch = () => `<div class="switch" role="group" aria-label="${t('步驟', 'Step')}"><button type="button" data-carry="0">${t('先停住', 'Held')}</button><button type="button" data-carry="1">${t('帶過去', 'Moved')}</button></div>`;

/* Three receipts. The last one decides. */
const checksHtml = (rows) => `<div class="object"><ol class="steps" id="checks">${rows.map((x, i) => `<li style="--i:${i}"><i>${TICK}</i><b>${x}</b></li>`).join('')}<li class="last" style="--i:${rows.length}"><i></i><b></b></li></ol></div>`;
function showSure(on) {
  sure = on; const x = $('#checks .last'); x.classList.toggle('ok', on); $('i', x).innerHTML = on ? TICK : '?';
  $('b', x).innerHTML = on ? t('看到你的那句話<small>這時才說「已收到」</small>', 'Your message is there<small>Only now it says received</small>') : t('還沒看到你的那句話<small>請你先看一下，不會重送</small>', 'Your message is not there yet<small>You check first. It never resends</small>');
  $$('[data-sure]').forEach((b) => b.setAttribute('aria-pressed', !!+b.dataset.sure === on));
}
const sureSwitch = () => `<div class="switch" role="group" aria-label="${t('結果', 'Result')}"><button type="button" data-sure="1">${t('看到了', 'Found')}</button><button type="button" data-sure="0">${t('不確定', 'Not sure')}</button></div>`;
open();
