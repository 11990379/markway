import base64, gzip, hashlib, hmac, html, json, os, re, secrets, struct, sys, threading, time, zlib
import urllib.request, urllib.error
import xml.etree.ElementTree as ET
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from http.cookies import SimpleCookie
from urllib.parse import urlparse, parse_qs, parse_qsl, urlencode, quote

LOGIN_PAGE = """<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><link rel="manifest" href="/manifest.webmanifest"><link rel="icon" href="/icon.svg?v=teal2" type="image/svg+xml"><link rel="icon" href="/icon-192.png?v=teal2" type="image/png" sizes="192x192"><link rel="apple-touch-icon" href="/icon-maskable-192.png?v=teal2"><title>书途同归 Markway</title>
<script>try{var _t=localStorage.bm_theme;if(_t==='graphite'){_t='mist';try{localStorage.bm_theme='mist'}catch(e){}}if(_t==='auto'){if(matchMedia('(prefers-color-scheme: dark)').matches)document.documentElement.dataset.theme='dark'}else if(['dark','sepia','mist','forest','clay'].includes(_t))document.documentElement.dataset.theme=_t;
var _f=localStorage.bm_font;if(['small','large'].includes(_f))document.documentElement.dataset.font=_f}catch(e){}</script>
<style>
:root{color-scheme:light;--bg:#f4f6fb;--card:#fff;--text:#1f2937;--muted:#7b8699;--border:#e3e8f0;--accent:#2563eb}
[data-theme=dark]{color-scheme:dark;--bg:#141a24;--card:#1e2735;--text:#e6ecf5;--muted:#9aa8bc;--border:#2e3a4e;--accent:#4f8ff7}
[data-theme=sepia]{color-scheme:light;--bg:#f3ead9;--card:#fdf8ec;--text:#3d3225;--muted:#8a7a63;--border:#e2d5bd;--accent:#a16207}
[data-theme=mist]{color-scheme:light;--bg:#e8eef4;--card:#f7fafc;--text:#243447;--muted:#6b7d90;--border:#cfdce8;--accent:#4a7ca5}
[data-theme=forest]{color-scheme:dark;--bg:#14201a;--card:#1d2d24;--text:#e3efe6;--muted:#9db8a8;--border:#2e4638;--accent:#5cb88a}
[data-theme=clay]{color-scheme:light;--bg:#f4ebe4;--card:#fdf8f3;--text:#40302a;--muted:#8a7163;--border:#e4d2c4;--accent:#b45f3f}
body{font-family:system-ui,-apple-system,'PingFang SC','Microsoft YaHei',sans-serif;background:var(--bg);color:var(--text);display:flex;align-items:center;justify-content:center;min-height:100vh;margin:0}
.card{background:var(--card);padding:36px 32px;border-radius:16px;box-shadow:0 8px 30px rgba(0,0,0,.12);width:min(340px,88vw);text-align:center}
h1{font-size:22px;margin:0 0 6px}p{color:var(--muted);font-size:13px;margin:0 0 22px}
input{width:100%;box-sizing:border-box;padding:12px;border:1px solid var(--border);border-radius:10px;font-size:16px;background:var(--card);color:var(--text)}
button{width:100%;margin-top:14px;padding:12px;border:0;border-radius:10px;background:var(--accent);color:#fff;font-size:16px;cursor:pointer}
#err{color:#dc2626;font-size:13px;min-height:18px;margin-top:10px}
.trust{display:flex;align-items:center;gap:8px;justify-content:center;margin-top:14px;font-size:13px;color:var(--muted);cursor:pointer}
.trust input{width:auto;margin:0}</style></head><body>
<div class="card"><h1 id="apptitle" title="书途同归 Markway"><img src="/icon.svg?v=teal2" alt="" style="width:1.15em;height:1.15em;vertical-align:-.22em;border-radius:24%"> 书途同归 Markway</h1><p>输入密码进入书签管理<br><span style="font-size:12px">场景密码可只读查看关联文件夹</span></p>
<input id="pw" name="bm-login-password" type="password" placeholder="密码" autocomplete="current-password" autofocus>
<label class="trust"><input id="trust" type="checkbox">信任此设备，30 天内免登录</label>
<p style="margin:8px 0 0;font-size:12px">不勾选则 30 分钟无操作后需重新登录，关浏览器即失效</p>
<button onclick="login()">登录</button><div id="err"></div></div>
__ICP_BEIAN_FOOTER__
<script>
async function login(){const r=await fetch('/api/login',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({password:document.getElementById('pw').value,trust:document.getElementById('trust').checked})});
if(r.ok){const d=await r.json().catch(()=>({}));location.href=d.redirect||location.pathname}
else document.getElementById('err').textContent='密码不对，再试试';}
document.getElementById('pw').addEventListener('keydown',e=>{if(e.key==='Enter')login()});
if('serviceWorker' in navigator)navigator.serviceWorker.register('/sw.js').catch(()=>{});
</script></body></html>"""

QUICK_ADD_PAGE = """<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>收藏到 书途同归 Markway</title>
<style>body{font-family:system-ui,sans-serif;margin:18px;color:#1c2432}label{display:block;font-size:13px;color:#68758a;margin:12px 0 4px}
input{width:100%;box-sizing:border-box;padding:10px;border:1px solid #d5dce8;border-radius:10px;font-size:15px}
button{margin-top:16px;width:100%;padding:12px;border:0;border-radius:10px;background:#2563eb;color:#fff;font-size:16px;cursor:pointer}
.csel{position:relative}.csel-btn{margin-top:0;width:100%;display:flex;justify-content:space-between;align-items:center;gap:8px;padding:10px;border:1px solid #d5dce8;border-radius:10px;background:#fff;color:#1c2432;font-size:15px;cursor:pointer;text-align:left}
.csel-label{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.csel-caret{color:#9aa6ba;font-size:11px;flex:none}
.csel-menu{position:absolute;top:calc(100% + 6px);left:0;right:0;max-height:240px;overflow-y:auto;background:#fff;border:1px solid #d5dce8;border-radius:12px;box-shadow:0 12px 36px rgba(0,0,0,.18);padding:6px;z-index:10;display:none}
.csel.open .csel-menu{display:block}.csel-opt{padding:8px 10px;border-radius:8px;cursor:pointer;font-size:14px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.csel-opt:hover{background:#e8edf6}.csel-opt.on{background:#e3ecfd;color:#2563eb;font-weight:600}
@media(prefers-color-scheme:dark){body{background:#141a24;color:#e6ecf5}label{color:#9aa8bc}
input,.csel-btn,.csel-menu{background:#1e2735;color:#e6ecf5;border-color:#2b3850}
.csel-opt:hover{background:#26334a}.csel-opt.on{background:#24365a;color:#5b9bff}}
#msg{margin-top:10px;font-size:13px;color:#68758a}</style></head><body>
<h3 style="margin:0"><img src="/icon.svg?v=teal2" alt="" style="width:1.15em;height:1.15em;vertical-align:-.22em;border-radius:24%"> 收藏书签</h3>
<label>标题</label><input id="t" name="bm-quick-title" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')"><label>网址</label><input id="u" name="bm-quick-url" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')">
<label>文件夹</label><div class="csel" id="fwrap"><button type="button" class="csel-btn" id="fbtn"><span class="csel-label" id="flabel">加载中…</span><span class="csel-caret">▾</span></button><div class="csel-menu" id="fmenu"></div></div>
<button onclick="save()">保存</button><div id="msg"></div>
<script>
const q=new URLSearchParams(location.search);let hash='';let folderId='root';let folderOpts=[];
function renderFolderMenu(){fmenu.innerHTML=folderOpts.map((o,i)=>'<div class="csel-opt'+(o.id===folderId?' on':'')+'" data-i="'+i+'">'+o.label.replace(/</g,'&lt;')+(o.id===folderId?' <span style="float:right">✓</span>':'')+'</div>').join('');
fmenu.querySelectorAll('.csel-opt').forEach(el=>el.onclick=()=>{folderId=folderOpts[+el.dataset.i].id;
flabel.textContent=folderOpts[+el.dataset.i].label.trim();fwrap.classList.remove('open');renderFolderMenu()})}
fbtn.onclick=e=>{e.stopPropagation();fwrap.classList.toggle('open')};
document.addEventListener('click',e=>{if(!e.target.closest('.csel'))fwrap.classList.remove('open')});
t.value=q.get('title')||'';u.value=q.get('url')||'';
(async()=>{const [r,rm]=await Promise.all([fetch('/api/data'),fetch('/api/meta').catch(()=>null)]);
const d=await r.json();hash=d.hash;
const meta=rm&&rm.ok?await rm.json().catch(()=>({})):{};
folderOpts=[{id:'root',label:'未分组（根目录）'}];
(function walk(ns,dep){for(const n of ns)if(n.type==='folder'){
folderOpts.push({id:n.id,label:'　'.repeat(dep)+n.title.replace(/^📥 /,'')});walk(n.children,dep+1)}})(d.tree,0);
const inbox=folderOpts.find(o=>o.label.includes('先收着'));
if(inbox)folderId=inbox.id;
flabel.textContent=(folderOpts.find(o=>o.id===folderId)||folderOpts[0]).label.trim();renderFolderMenu();
const SPECIAL=['回收站','失效待恢复','重复副本','神秘星球','确认失效','大概率失效'];
const all=[];(function w(ns,path){for(const n of ns){if(n.type==='bookmark'){if(!path.some(x=>SPECIAL.includes(x)))all.push({url:n.url,title:n.title,path:path.join(' / ')||'未分组'})}else w(n.children,[...path,n.title])}})(d.tree,[]);
const dup=all.find(b=>b.url===u.value);
if(dup){msg.style.color='#92400e';msg.style.fontWeight='600';msg.textContent='⚠️ 已在「'+String(dup.path||'未分组').split(' / ').pop()+'」，不用再存'}
else{try{const dom=new URL(u.value).hostname.replace(/^www\./,'');
const same=all.filter(b=>{try{return new URL(b.url).hostname.replace(/^www\./,'')===dom}catch(e){return false}});
if(same.length&&!((meta.same_site_ignore||{})[dom])){
msg.style.color='#92400e';msg.style.fontWeight='600';
msg.textContent=same.length===1
?'⚠️ 本站已收藏 1 条：「'+(same[0].title||same[0].url)+'」（在「'+same[0].path+'」），确认还要再收藏吗？'
:'⚠️ 本站已收藏 '+same.length+' 条（多在「'+same[0].path+'」），确认还要再收藏吗？';
const btn=document.createElement('button');btn.type='button';btn.textContent='忽略本站';
btn.style.cssText='width:auto;margin:0 0 0 8px;padding:1px 10px;border:1px solid currentColor;border-radius:99px;background:none;color:inherit;font-size:12px;cursor:pointer';
btn.onclick=async()=>{btn.disabled=true;
try{const rr=await fetch('/api/same-site-ignore',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({domain:dom})});
if(!rr.ok)throw new Error('ignore failed');
msg.style.color='';msg.style.fontWeight='';msg.textContent='已忽略本站，以后添加这个站不再提醒'}
catch(e){btn.disabled=false;msg.textContent+='（忽略失败，请重试）'}};
msg.appendChild(btn)}}catch(e){}}
})();
async function save(){const r=await fetch('/api/mutate',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({action:'add_bookmark',hash,title:t.value,url:u.value,folder_id:folderId})});
if(r.ok){msg.textContent='✅ 已保存';setTimeout(()=>window.close(),700)}
else{const d=await r.json().catch(()=>({}));msg.textContent=d.error||'保存失败，请刷新重试'}}
</script></body></html>"""

APP_PAGE = r"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><link rel="manifest" href="/manifest.webmanifest"><link rel="icon" href="/icon.svg?v=teal2" type="image/svg+xml"><link rel="icon" href="/icon-192.png?v=teal2" type="image/png" sizes="192x192"><link rel="apple-touch-icon" href="/icon-maskable-192.png?v=teal2"><title>书途同归 Markway</title>
<script>try{var _t=localStorage.bm_theme;if(_t==='graphite'){_t='mist';try{localStorage.bm_theme='mist'}catch(e){}}if(_t==='auto'){if(matchMedia('(prefers-color-scheme: dark)').matches)document.documentElement.dataset.theme='dark'}else if(['dark','sepia','mist','forest','clay'].includes(_t))document.documentElement.dataset.theme=_t;
var _f=localStorage.bm_font;if(['small','large'].includes(_f))document.documentElement.dataset.font=_f}catch(e){}</script>
<style>
:root{color-scheme:light;--bg:#f3f5fa;--side:#eceff6;--card:#fff;--input:#fff;--text:#1c2432;--muted:#68758a;--faint:#9aa6ba;--border:#e0e6f0;
--accent:#2563eb;--folder:#4a7dd4;--accent-soft:#e3ecfd;--hover:#e8edf6;--shadow:0 1px 3px rgba(20,30,55,.06),0 4px 14px rgba(20,30,55,.04);
--bar:#1c2432;--bar-text:#f4f7fc;--danger:#dc2626}
[data-theme=dark]{color-scheme:dark;--bg:#141a24;--side:#171f2c;--card:#1e2735;--input:#232f42;--text:#e6ecf5;--muted:#9aa8bc;--faint:#6b7c94;--border:#2b3850;
--accent:#5b9bff;--folder:#7aa7f0;--accent-soft:#24365a;--hover:#26334a;--shadow:0 1px 3px rgba(0,0,0,.35),0 4px 14px rgba(0,0,0,.25);
--bar:#2a3750;--bar-text:#eef3fb;--danger:#f87171}
[data-theme=sepia]{color-scheme:light;--bg:#f3ead9;--side:#eadfc8;--card:#fdf8ec;--input:#fffdf6;--text:#3d3225;--muted:#7d6c55;--faint:#a89478;--border:#e0d2b6;
--accent:#9a6a12;--folder:#a97c2f;--accent-soft:#f0e2c4;--hover:#eee1c8;--shadow:0 1px 3px rgba(90,70,30,.08),0 4px 14px rgba(90,70,30,.05);
--bar:#3d3225;--bar-text:#fdf6e3;--danger:#b91c1c}
[data-theme=mist]{color-scheme:light;--bg:#e8eef4;--side:#dde7f0;--card:#f7fafc;--input:#fff;--text:#243447;--muted:#5f7387;--faint:#8fa3b5;--border:#cfdce8;
--accent:#4a7ca5;--folder:#5b8ab5;--accent-soft:#d7e6f2;--hover:#e2ecf4;--shadow:0 1px 3px rgba(36,52,71,.07),0 4px 14px rgba(36,52,71,.05);
--bar:#243447;--bar-text:#eef4fa;--danger:#c2413a}
[data-theme=forest]{color-scheme:dark;--bg:#14201a;--side:#17261e;--card:#1d2d24;--input:#24382c;--text:#e3efe6;--muted:#9db8a8;--faint:#6f8f7d;--border:#2e4638;
--accent:#5cb88a;--folder:#7cc79f;--accent-soft:#274434;--hover:#263b2f;--shadow:0 1px 3px rgba(0,0,0,.35),0 4px 14px rgba(0,0,0,.25);
--bar:#0f1a13;--bar-text:#e6f2ea;--danger:#f87171}
[data-theme=clay]{color-scheme:light;--bg:#f4ebe4;--side:#ecddd0;--card:#fdf8f3;--input:#fffdfa;--text:#40302a;--muted:#7d6455;--faint:#a98d7c;--border:#e4d2c4;
--accent:#b45f3f;--folder:#c07a56;--accent-soft:#f3ded0;--hover:#f0e2d6;--shadow:0 1px 3px rgba(80,50,35,.08),0 4px 14px rgba(80,50,35,.05);
--bar:#40302a;--bar-text:#fbf1e8;--danger:#b91c1c}
/* 状态色系（全站统一）：正常绿 / 异常橙 / 失效红 / 被拦截紫 / 重复黄 */
:root{--st-ok:#16a34a;--st-ok-bg:#dcfce7;--st-ok-fg:#166534;
--st-bad:#ea580c;--st-bad-bg:#ffedd5;--st-bad-fg:#9a3412;
--st-dead:#dc2626;--st-dead-bg:#fee2e2;--st-dead-fg:#991b1b;
--st-blocked:#7c3aed;--st-blocked-bg:#ede9fe;--st-blocked-fg:#5b21b6;
--st-dup:#ca8a04;--st-dup-bg:#fef9c3;--st-dup-fg:#854d0e;
--st-likely:#ea580c;--st-likely-bg:#ffedd5;--st-likely-fg:#9a3412;
--st-unreach:#d97706;--st-unreach-bg:#fef3c7;--st-unreach-fg:#92400e}
[data-theme=dark],[data-theme=forest]{--st-ok:#4ade80;--st-ok-bg:#14532d;--st-ok-fg:#bbf7d0;
--st-bad:#fb923c;--st-bad-bg:#431407;--st-bad-fg:#fed7aa;
--st-dead:#f87171;--st-dead-bg:#450a0a;--st-dead-fg:#fecaca;
--st-blocked:#a78bfa;--st-blocked-bg:#2e1065;--st-blocked-fg:#ddd6fe;
--st-dup:#facc15;--st-dup-bg:#422006;--st-dup-fg:#fde68a;
--st-likely:#fb923c;--st-likely-bg:#431407;--st-likely-fg:#fed7aa;
--st-unreach:#fbbf24;--st-unreach-bg:#451a03;--st-unreach-fg:#fde68a}
html{font-size:15px;scrollbar-gutter:stable}html[data-font=small]{font-size:13.5px}html[data-font=large]{font-size:17px}
body{font-size:1rem}
*{box-sizing:border-box}html{background:var(--bg)}body{font-family:system-ui,-apple-system,'PingFang SC','Microsoft YaHei',sans-serif;margin:0;background:var(--bg);color:var(--text)}
header{background:var(--card);border-bottom:1px solid var(--border);padding:10px 16px;display:grid;grid-template-columns:1fr minmax(300px,740px) 1fr;gap:12px;align-items:center;position:sticky;top:0;z-index:20}
header h1{justify-self:start}.headright{justify-self:end;display:flex;gap:8px;align-items:center}
.brand{--brand-indent:26px;justify-self:start;display:flex;flex-direction:column;align-items:flex-start;text-align:left;gap:1px;min-width:0}
.brand .brandicon{display:inline-block;width:var(--brand-indent);flex:none}
#clock{font-size:11px;line-height:1.25;color:var(--muted);white-space:nowrap;font-variant-numeric:tabular-nums;text-align:left;padding-left:var(--brand-indent)}
@media(max-width:820px){header{display:flex;flex-wrap:wrap}.searchwrap{order:3;flex:1 1 100%;max-width:none}.headright{margin-left:auto}}
header h1{font-size:1.13rem;margin:0;white-space:nowrap;cursor:pointer}
header input[type=search]{flex:1;min-width:130px;padding:9px 12px;border:1px solid var(--border);border-radius:10px;font-size:1rem;background:var(--input);color:var(--text)}
select,button{white-space:nowrap;flex:none;padding:8px 11px;border:1px solid var(--border);border-radius:10px;background:var(--card);color:var(--text);font-size:.93rem;cursor:pointer;min-height:38px}
button:hover{background:var(--hover)}button.primary{background:var(--accent);color:#fff;border-color:var(--accent)}
button.primary:hover{filter:brightness(1.08)}button.danger{background:var(--danger);color:#fff;border-color:var(--danger)}
.iconbtn{padding:8px 10px;display:inline-flex;align-items:center;justify-content:center}
#themebtn{width:38px;height:38px;border-radius:99px;color:var(--muted)}
#themebtn:hover{color:var(--accent);background:var(--accent-soft)}
#themebtn svg{width:18px;height:18px}
.stats{display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin-left:auto}
.chip{white-space:nowrap;flex:none;background:var(--card);border:1px solid var(--border);border-radius:99px;padding:6px 14px;font-size:.87rem;cursor:pointer;box-shadow:var(--shadow)}
.chip b{font-size:15px}.chip.on{background:var(--accent-soft);border-color:var(--accent);color:var(--accent);font-weight:600}
.layout{display:flex;align-items:stretch;background:var(--bg)}
.railpop{display:none;position:fixed;left:12px;bottom:64px;z-index:46;background:var(--card);color:var(--text);
border:1px solid var(--border);border-radius:12px;box-shadow:0 12px 32px rgba(0,0,0,.25);padding:8px;min-width:132px}
.railpop.show{display:block}.railpop-t{font-size:12px;color:var(--faint);font-weight:700;margin:2px 6px 6px}
.railpop button{display:block;width:100%;text-align:left;border:0;background:transparent;padding:8px 10px;border-radius:8px;
font-size:14px;color:var(--text);cursor:pointer;min-height:36px}
.railpop button:hover{background:var(--hover)}.railpop button.on{background:var(--accent-soft);color:var(--accent);font-weight:700}
aside.viewpanel{background:#f1ebff}
[data-theme=dark] aside.viewpanel{background:#241d3d}
[data-theme=sepia] aside.viewpanel{background:#e7ddf2}
[data-theme=forest] aside.viewpanel{background:#332b45}
aside.viewpanel .folder.smart{border-color:#c9b8f5;color:#4b2fb3;background:rgba(255,255,255,.45)}
[data-theme=dark] aside.viewpanel .folder.smart,[data-theme=forest] aside.viewpanel .folder.smart{color:#d9ccff;background:rgba(255,255,255,.05);border-color:#5b4a8a}
[data-theme=sepia] aside.viewpanel .folder.smart{color:#4b2fb3}
aside.viewpanel .folder.smart.active{background:#7c5cff;color:#fff;border-color:#7c5cff}
aside.viewpanel .sidehead{color:#6d4fc2}
[data-theme=dark] aside.viewpanel .sidehead,[data-theme=forest] aside.viewpanel .sidehead{color:#b79cff}
aside.nopanel{display:none}
#menubtn{display:none}
aside{width:260px;flex:none;padding:0;position:sticky;top:57px;height:calc(100vh - 57px);display:flex;flex-direction:column;background:var(--side);border-right:1px solid var(--border);color:var(--text)}
#sideScroll{flex:1;overflow-y:auto;overflow-x:hidden;padding:12px 8px 8px;min-height:0}
#sideScroll .folder,#sideScroll .sidehead{max-width:100%;min-width:0}
#sideScroll .fname{min-width:0;overflow:hidden}
#sideScroll .ftitle{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.sidestats{flex:none;padding:8px 10px 4px;color:var(--faint)}
.statgrid{display:grid;grid-template-columns:repeat(4,1fr);gap:6px}
.statcard{background:var(--card);border:1px solid var(--border);border-radius:10px;padding:6px 2px 5px;text-align:center;box-shadow:0 1px 2px rgba(0,0,0,.04)}
.statcard b{display:block;font-size:16px;line-height:1.15;color:var(--text);font-variant-numeric:tabular-nums}
.statcard span{font-size:10px;color:var(--muted)}
.statcard.clickable{cursor:pointer}.statcard.clickable:hover{border-color:var(--accent);transform:translateY(-1px)}
.statcard.bad b{color:var(--st-bad-fg)}.statcard.dead b{color:var(--st-dead-fg)}
.statwide{margin-top:6px;background:var(--card);border:1px dashed var(--border);border-radius:10px;padding:5px 8px;font-size:11px;text-align:center;color:var(--muted)}
.statwide b{color:var(--text)}
.statwide.clickable{cursor:pointer;border-style:solid;border-color:var(--st-dup);background:var(--st-dup-bg);color:var(--st-dup-fg);font-weight:600;display:flex;align-items:center;justify-content:center;gap:6px;transition:border-color .12s,transform .12s,box-shadow .12s}
.statwide.clickable:hover{border-color:var(--accent);transform:translateY(-1px);box-shadow:0 2px 8px rgba(0,0,0,.08)}
.statwide.clickable:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.statwide .go{margin-left:auto;font-weight:700;white-space:nowrap}
.statcard.clickable span::after{content:' ›';color:var(--accent);font-weight:700}
.sidefoot{flex:none;display:flex;gap:6px;padding:9px 10px;border-top:1px solid var(--border);background:var(--side);position:relative;z-index:2}
.sidefoot button{cursor:pointer}
.sidefoot button{flex:1;height:46px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:2px;padding:4px 2px;font-size:16px;line-height:1.15;min-height:46px;border-radius:10px}
.sidefoot button small{font-size:10px;color:var(--muted)}
.sidefoot button.on{background:var(--accent-soft);color:var(--accent);font-weight:700}
.folder.sidenav{font-weight:500}
.folder.sidenav,.sidehead.folderhead,.folder.real.d0{height:30px;min-height:30px;font-size:.9rem;font-weight:500;line-height:1.5}
.folder.sidenav .fic{color:var(--folder)}
.side-special{margin:12px 2px 4px;padding:4px 2px;border:1.5px dashed var(--faint);border-radius:12px;background:rgba(120,130,150,.14);box-shadow:inset 0 1px 6px rgba(0,0,0,.08)}
.side-special .folder{color:var(--muted)}
.side-special-t{display:flex;align-items:center;gap:7px;padding:5px 9px 3px;color:var(--faint);font-size:11px;font-weight:700;letter-spacing:.14em}
.side-special-t::after{content:'';flex:1;border-top:1px dashed var(--faint);opacity:.55}
.folder.sidenav .cnt{margin-left:auto}
.folder.sidenav.smartnav{color:#6d4fc2}
[data-theme=dark] .folder.sidenav.smartnav,[data-theme=forest] .folder.sidenav.smartnav{color:#b79cff}
#collapseBtn{flex:0 0 44px}
#edgeHover{position:fixed;left:0;top:57px;bottom:0;width:14px;z-index:39;display:none}
aside.preview{display:flex!important;position:fixed;left:0;top:57px;height:calc(100vh - 57px);z-index:43;box-shadow:10px 0 32px rgba(0,0,0,.22)}
#expandBtn{display:flex;position:fixed;left:10px;bottom:9px;z-index:40;width:46px;height:46px;border-radius:99px;box-shadow:0 8px 24px rgba(0,0,0,.22);align-items:center;justify-content:center;background:var(--card);border:1px solid var(--border);color:var(--text);font-size:16px;cursor:pointer;opacity:.38;transition:opacity .2s ease,border-color .2s ease,color .2s ease}
aside:hover~#expandBtn,#edgeHover:hover+#expandBtn,#expandBtn:hover,#expandBtn:focus-visible{opacity:1;border-color:var(--accent);color:var(--accent)}
#bottomnav{display:none}
.softframe{width:100%;height:calc(100dvh - 158px);border:0;display:block;background:transparent}
@media(max-width:700px){.softframe{height:calc(100dvh - 196px)}body.view-software .searchwrap{display:none!important}body.view-software .softframe{height:calc(100dvh - 86px)}}
#sideScrim{display:none}
.drawerhead{display:none}
.folder{height:30px;min-height:30px;padding:0 8px 0 4px;margin:0 2px;border-radius:6px;cursor:pointer;font-size:.9rem;line-height:1.5;border:1px solid transparent;display:flex;align-items:center;gap:3px;position:relative}
.folder .ftitle{min-width:0;overflow:hidden;text-overflow:ellipsis;line-height:1.5;padding:2px 0;margin:-2px 0}
.folder .fname{flex:1;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;display:flex;align-items:center;gap:5px;line-height:1.5}
.folder .fic{flex:none;width:18px;height:18px;display:inline-flex;align-items:center;justify-content:center;font-size:14px;line-height:1;text-align:center}
.folder:hover{background:var(--hover)}.folder.active{background:color-mix(in srgb,var(--accent) 20%,var(--card));font-weight:650;color:var(--accent)}
body.dragging-bookmarks .folder[data-fid]{outline:1px dashed color-mix(in srgb,var(--accent) 45%,transparent);outline-offset:-1px}
.folder.dragover{border-color:var(--accent);background:color-mix(in srgb,var(--accent) 32%,var(--card));box-shadow:inset 0 0 0 2px var(--accent),0 2px 10px color-mix(in srgb,var(--accent) 45%,transparent);color:var(--accent);font-weight:750;transform:translateX(3px);z-index:3}
.folder.dragover .cnt{opacity:0!important}
.folder.dragover::after{content:'松手移入';position:absolute;right:6px;top:50%;transform:translateY(-50%);background:var(--accent);color:#fff;font-size:11px;font-weight:750;line-height:1;padding:4px 8px;border-radius:99px;pointer-events:none;white-space:nowrap}
.folder.dragover .ops,.folder.dragover .fgrip{opacity:0!important;visibility:hidden!important;pointer-events:none!important}
body.dragging-bookmarks .folder[data-fid]{transition:background .12s,box-shadow .12s,transform .12s}
body.dragging-bookmarks .folder *{pointer-events:none!important}
.folder .fgrip{flex:none;cursor:grab;color:var(--faint);opacity:0;visibility:hidden;pointer-events:none;font-size:13px;line-height:1;padding:5px 1px 5px 4px;user-select:none;-webkit-user-select:none;transition:opacity .12s}
.folder:hover .fgrip,.folder:focus-within .fgrip{opacity:.95;visibility:visible;pointer-events:auto;color:var(--accent)}
.folder .fgrip:active{cursor:grabbing}
.folder.fdragging{opacity:.45}
.folder.fdrop-before{box-shadow:0 -3px 0 var(--accent)}
.folder.fdrop-after{box-shadow:0 3px 0 var(--accent)}
body.readonly .folder .fgrip{display:none}
.item .acts{pointer-events:none}.item:hover .acts,.item:focus-within .acts{pointer-events:auto}
.item .starbtn:not(.on){pointer-events:none}.item:hover .starbtn,.item:focus-within .starbtn{pointer-events:auto}
.mode-cards .item input[type=checkbox]{opacity:.45;width:18px;height:18px}
.mode-cards .item:hover input[type=checkbox],.mode-cards .item.sel input[type=checkbox]{opacity:1}
.item[draggable=true]{cursor:grab;user-select:none;-webkit-user-select:none}.item[draggable=true]:active{cursor:grabbing}
.item[draggable=true] a{cursor:pointer}
.dragbadge{position:fixed;left:-400px;top:0;max-width:210px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;background:color-mix(in srgb,var(--accent) 86%,transparent);color:#fff;font-size:12.5px;font-weight:700;line-height:1.35;padding:5px 11px;border-radius:99px;box-shadow:0 4px 14px rgba(0,0,0,.25);z-index:999;pointer-events:none;opacity:.88}
.folder .cnt{color:var(--faint);font-size:11.5px;font-weight:400;flex:none;margin-left:auto;padding-left:8px;font-variant-numeric:tabular-nums;text-align:right}
.folder:hover .cnt{opacity:0}
/* 操作图标固定占位不抖动；悬停 600ms 后才淡入，选中文件夹直接显示 */
.folder .ops{position:absolute;right:4px;top:50%;transform:translateY(-50%);display:inline-flex;justify-content:flex-end;opacity:0;visibility:hidden;pointer-events:none;transition:opacity .18s ease 0s,visibility 0s .18s;background:var(--hover);border-radius:7px;padding:2px 3px;z-index:2}
.folder.active .ops{background:color-mix(in srgb,var(--accent) 20%,var(--card))}
.folder:hover .ops{opacity:1;visibility:visible;pointer-events:auto;transition:opacity .18s ease .6s,visibility 0s .6s}
.ops span{margin-left:7px;color:var(--muted);padding:2px}
/* 层级：顶层加粗大图标，子级缩进+引导线+颜色稍淡 */
.folder.real.d0{font-weight:650;color:var(--text)}
.folder.real.d0 .fic{color:var(--folder)}
.folder.real.sub{font-weight:400;color:var(--muted);font-size:.88rem}
.folder.real.sub .fic{opacity:.65}
.folder.real.d2{color:var(--faint)}
.folder.real.sub.active{color:var(--accent);font-weight:600}
.folder.real.d0.active{color:var(--accent)}
.folder.real.sub{color:var(--muted);font-weight:400}
.folder.real.sub .fic{opacity:.85}
.folder .guide{position:absolute;top:-1px;bottom:-1px;width:18px;pointer-events:none;z-index:0}
.folder .guide::before{content:'';position:absolute;left:50%;top:0;bottom:0;border-left:1px solid var(--faint);opacity:.5}
.folder .guide.last::before{bottom:50%}
.folder .guide.own::after{content:'';position:absolute;left:50%;top:50%;width:12px;border-top:1px solid var(--faint);opacity:.5}
.folder .arrow,.folder .fname,.folder .cnt{position:relative;z-index:1}
.newfolder{flex:none;margin-left:auto;height:22px;min-height:22px;padding:0 9px;border:1px solid var(--border);border-radius:99px;background:transparent;color:var(--muted);font-size:12px;line-height:1;cursor:pointer;white-space:nowrap}
.newfolder:hover{background:var(--hover);color:var(--accent);border-color:var(--accent)}
.foldbtn{margin-left:4px;padding:0 7px}
.sidehead.folderhead .foldbtn:first-of-type{margin-left:auto}
.sidehead.folderhead .synctag{display:none}
.sidehead.folderhead .fname{flex:none;white-space:nowrap}
.sidehead.folderhead .ftitle{white-space:nowrap}
.sidehead.folderhead button{flex:none}
.sidehead.folderhead .newfolder:not(.foldbtn){margin-left:4px}
.sidehead.folderhead{height:30px;min-height:30px;padding:0 8px 0 4px;margin:0 2px;border-radius:6px;font-size:.9rem;font-weight:500;color:var(--text);letter-spacing:0;border-top:0;display:flex;align-items:center;gap:3px}
.sidehead.folderhead .synctag{font-size:11px;color:var(--faint);font-weight:400;margin-left:2px}
.sidehead.folderhead .fname{display:flex;align-items:center;gap:5px}
.sidehead.folderhead .fic{flex:none;width:18px;height:18px;display:inline-flex;align-items:center;justify-content:center;color:var(--folder)}
.sidehead{font-size:12px;color:var(--muted);font-weight:700;letter-spacing:.06em;padding:10px 10px 5px;display:flex;align-items:center;border-top:1px solid var(--border);margin-top:6px}
.sidehead .synctag{margin-left:auto;font-size:11px;letter-spacing:0}
.folder .arrow,.sidehead.folderhead .arrow{flex:none;width:14px;text-align:center;color:var(--faint);font-size:10px;cursor:pointer}
.folder .arrow:hover{color:var(--accent)}
main{flex:1;padding:14px 16px 90px;min-width:0;background:var(--bg);color:var(--text)}
.toolbar{display:flex;flex-direction:row;flex-wrap:nowrap;overflow-x:auto;scrollbar-width:none;gap:16px;margin-bottom:10px;font-size:13px;color:var(--muted);padding:2px 1px}
.toolbar::-webkit-scrollbar{display:none}
.toolbar .trow{flex:none;width:auto;display:flex;align-items:center;gap:8px}
.toolbar .tright{margin-left:auto}
.sortwrap{display:inline-flex;align-items:stretch;border:1px solid var(--border);border-radius:10px;background:var(--card);flex:none}
.sortwrap:has(.csel.open){border-color:var(--accent)}
.sortwrap .csel{display:flex}
.toolbar .sortwrap .csel-btn{border:0;border-radius:10px 0 0 10px;background:transparent}
.toolbar .sortwrap .csel-btn:hover{background:var(--hover)}
#sortDirBtn{min-height:34px;padding:4px 10px;border:0;border-left:1px solid var(--border);border-radius:0 10px 10px 0;background:transparent}
#sortDirBtn:hover{background:var(--hover)}
.toolbar select{min-height:34px}
main{overflow-x:clip}
html,body{overflow-x:clip}
.trow{display:flex;gap:8px;align-items:center;flex-wrap:wrap;width:100%}
.tlabel{font-size:.85rem;color:var(--faint);font-weight:650;white-space:nowrap;min-width:30px}
#pagehead:empty{display:none}#pagehead{display:flex;align-items:center;gap:12px;margin:2px 0 10px;flex-wrap:wrap}
#pagehead h2{margin:0;font-size:22px;line-height:1.25}
#pagehead .phcnt{color:var(--muted);font-size:13px}
#pagehead .phsub{width:100%;color:var(--muted);font-size:12.5px}
#pagehead .phsub.warnnote{background:var(--st-likely-bg);color:var(--st-likely-fg);border:1px solid var(--st-likely);border-radius:12px;padding:10px 13px;font-size:13.5px;line-height:1.65;margin-top:6px}
#pagehead .backhome{flex:none;height:32px;min-height:32px;padding:0 13px;border:1px solid var(--border);border-radius:99px;background:var(--card);color:var(--text);cursor:pointer;font-size:13px}
#pagehead .backhome:hover{border-color:var(--accent);color:var(--accent)}
#list{display:flex;flex-direction:column;gap:8px}
#list.cards{display:block;columns:260px;column-gap:12px}
.item{background:var(--card);border:1px solid var(--border);border-radius:14px;padding:11px 13px;display:flex;gap:10px;align-items:center;box-shadow:var(--shadow);position:relative}
#list.cards .item{flex-direction:column;align-items:flex-start;padding:12px 14px;break-inside:avoid;margin-bottom:12px}
.item.sel{border-color:var(--accent);background:var(--accent-soft);box-shadow:0 0 0 1.5px var(--accent),var(--shadow)}
.seltag{position:absolute;top:8px;right:42px;z-index:3;background:var(--accent);color:#fff;font-size:11px;font-weight:700;border-radius:99px;padding:2px 8px;pointer-events:none}
.mode-title .seltag{right:30px;top:6px}
.item.dragging{opacity:.45}.item.drop-before{box-shadow:0 -3px 0 var(--accent)}.item.drop-after{box-shadow:0 3px 0 var(--accent)}
.item input[type=checkbox]{width:18px;height:18px;flex:none;cursor:pointer;opacity:0;transition:opacity .12s}
.item:hover input[type=checkbox],.item.sel input[type=checkbox],.item input[type=checkbox]:focus-visible{opacity:1}
@media(hover:none){.item input[type=checkbox]{opacity:.55}}
.starbtn{flex:none;border:0;background:transparent;cursor:pointer;padding:2px 1px;font-size:17px;line-height:1;color:var(--faint);min-height:0;opacity:0;transition:opacity .15s}
.starbtn.on,.item:hover .starbtn,.item:focus-within .starbtn{opacity:1}
.starbtn:hover{color:#f59e0b;transform:scale(1.15)}
.starbtn.on{color:#f59e0b}
#list.cards .item input[type=checkbox]{position:absolute;top:13px;left:40px;z-index:2}
#list.cards .starbtn{position:absolute;top:9px;left:11px;z-index:2;font-size:19px}
#list.cards .item:has(.starbtn) .fav,#list.cards .item:has(.starbtn) .favletter{margin-top:24px}
.grip{display:none!important}
.fav{width:26px;height:26px;flex:none;border-radius:7px;object-fit:contain;background:var(--hover)}
.favwrap{position:relative;flex:none;display:inline-flex;line-height:0;width:26px;height:26px;align-self:flex-start}
.favcol{display:inline-flex;flex-direction:column;align-items:center;gap:3px;flex:none;align-self:flex-start}
.opencnt{background:var(--accent-soft);color:var(--accent);font-size:10.5px;font-weight:700;line-height:1.4;padding:0 6px;border-radius:99px;min-width:22px;text-align:center;box-sizing:border-box;font-variant-numeric:tabular-nums}
.favwrap img.fav{position:absolute;inset:0;width:100%;height:100%;margin:0!important;background:transparent;opacity:0;transition:opacity .15s ease}
.favwrap img.fav.loaded{opacity:1;background:var(--hover)}
.favwrap .favletter{width:100%;height:100%;margin:0!important}
#list.cards .favwrap{width:34px;height:34px}
.mode-cards .favwrap{width:28px;height:28px}
.mode-compact .favwrap{width:18px;height:18px}
.mode-title .favwrap,.iconwall .favwrap,.dashrow .favwrap,.rankrow .favwrap{width:20px;height:20px;align-self:center}
.mode-title .item:has(.starbtn) .favwrap{margin-left:13px}
@media(min-width:701px){.mode-cards .favwrap{width:32px;height:32px;margin-top:1px}}
@media(max-width:700px){.mode-cards .favwrap{margin-top:2px}}
.favletter{width:26px;height:26px;flex:none;border-radius:7px;background:var(--accent-soft);color:var(--accent);
display:flex;align-items:center;justify-content:center;font-weight:700;font-size:14px;text-transform:uppercase}
#list.cards .fav,#list.cards .favletter{width:34px;height:34px;font-size:17px}
.item .info{flex:1;min-width:0;width:100%}
.item a{color:color-mix(in srgb,var(--accent) 52%,var(--text));text-decoration:none;font-weight:600;word-break:break-all;line-height:1.35}
.item a:hover{color:var(--accent);text-decoration:underline;text-underline-offset:3px}
.item .meta{color:var(--muted);font-size:.8rem;margin-top:3px;display:flex;gap:8px;flex-wrap:wrap;align-items:center}
.item .domain{font-weight:600}
.badge{font-size:11px;padding:2px 7px;border-radius:99px;white-space:nowrap}
.b-dead{background:var(--st-dead-bg);color:var(--st-dead-fg)}
.b-likely_dead{background:var(--st-likely-bg);color:var(--st-likely-fg)}
.b-unreachable{background:var(--st-unreach-bg);color:var(--st-unreach-fg)}
.b-blocked{background:var(--st-blocked-bg);color:var(--st-blocked-fg)}
.b-ok{background:var(--st-ok-bg);color:var(--st-ok-fg)}
.b-dup{background:var(--st-dup-bg);color:var(--st-dup-fg)}
.acts{display:flex;gap:4px;flex:none;opacity:0;transition:opacity .12s}
.item:hover .acts,.item:focus-within .acts{opacity:1}
@media(hover:none){.acts{opacity:1}}
.acts button{padding:6px 8px;font-size:13px;min-height:34px}
.grouphead{font-size:13px;color:var(--muted);margin:14px 2px 2px;font-weight:600;word-break:break-all}
.dupwrap{display:flex;flex-direction:column;gap:14px}
.dupgroup{border:1px solid var(--border);border-radius:16px;padding:12px 14px;background:var(--card);box-shadow:var(--shadow)}
.dupgroup.alt{background:var(--hover)}
.duphead{display:flex;align-items:center;gap:9px;margin-bottom:10px;min-width:0}
.duphead .t{flex:1;min-width:0;font-weight:700;font-size:14.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.duphead .n{color:var(--muted);font-size:12.5px;white-space:nowrap}
.duphead button{flex:none}
.duprow{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(250px,100%),1fr));gap:14px 10px;align-items:stretch}
.dupcell{position:relative;min-width:0;display:flex;flex-direction:column}
.dupcell .item{flex:1;height:auto;min-width:0}
.dupnote{display:flex;flex-direction:column;gap:6px;line-height:1.7}
.dupnote p{margin:0}
.dupnote .dupactions{display:flex;justify-content:flex-end;margin:0}
.dupnote .dupactions button{background:var(--accent-soft,#e6f4f1);color:var(--accent,#0f766e);border:1px solid var(--accent,#0f766e);font-weight:650}
.duptop{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap}
.dupfoot{min-height:34px;margin-top:6px;display:flex;align-items:center;box-sizing:border-box;max-width:100%}
.dupreason{font-size:12px;color:var(--muted);padding:6px 10px;border:1px solid var(--border);border-radius:10px;background:var(--hover);overflow-wrap:anywhere}
.dupfoot button{min-height:30px;padding:3px 12px;font-size:12px}
@media(max-width:640px){.duptop{flex-direction:column;align-items:stretch}.duphead{flex-wrap:wrap}.duphead .t{flex-basis:calc(100% - 40px)}.dupnote .dupactions{justify-content:stretch}.dupnote .dupactions button{width:100%}}
.dupcell.keep .item{border-color:var(--st-ok);box-shadow:0 0 0 1.5px var(--st-ok),var(--shadow)}
.dupcell.extra .item{border-style:dashed;opacity:.78}
.duptag{position:absolute;top:-9px;right:10px;z-index:3;font-size:11px;font-weight:700;
padding:2px 9px;border-radius:99px;color:#fff}
.duptag.keep{background:var(--st-ok);color:#fff}.duptag.extra{background:var(--st-dup);color:#422006}
#batchbar{display:none;position:fixed;left:50%;transform:translateX(-50%);bottom:18px;z-index:30;
background:var(--bar);color:var(--bar-text);border-radius:16px;padding:8px 10px;gap:6px;align-items:center;flex-wrap:nowrap;
box-shadow:0 10px 34px rgba(0,0,0,.28);max-width:96vw;justify-content:center;font-size:13px;overflow-x:auto;scrollbar-width:none}
#batchbar button{height:36px;min-height:36px;padding:0 10px;border-radius:10px;font-size:13px;white-space:nowrap;flex:none;line-height:1;display:inline-flex;align-items:center;gap:6px;background:transparent;color:var(--bar-text);border:1px solid color-mix(in srgb,var(--bar-text) 35%,transparent)}
#batchbar button:hover{background:color-mix(in srgb,var(--bar-text) 14%,transparent)}
#batchbar button.primary{background:var(--accent);color:#fff;border-color:var(--accent)}
#batchbar button.primary:hover{filter:brightness(1.1)}
#batchbar button.danger{background:transparent;color:#fca5a5;border-color:rgba(252,165,165,.45)}
#batchbar button.danger:hover{background:rgba(220,38,38,.18);color:#fecaca}
[data-theme=sepia] #batchbar button.danger{color:#fca5a5}
#batchinfo{font-weight:650;padding:0 4px;white-space:nowrap}
.movewrap{position:relative;display:inline-flex}
#moveBtn{max-width:200px}
#moveLabel{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.movecaret{font-size:11px;opacity:.75;flex:none}
#moveMenu{display:none;position:fixed;left:0;bottom:auto;z-index:80;min-width:210px;max-width:280px;max-height:min(46vh,340px);overflow:auto;background:var(--card);color:var(--text);border:1px solid var(--border);border-radius:12px;box-shadow:0 14px 36px rgba(0,0,0,.28);padding:6px}
#moveMenu.show{display:block}
#moveMenu .mvitem{display:flex;align-items:center;gap:7px;padding:8px 10px;border-radius:8px;font-size:13.5px;cursor:pointer;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
#moveMenu .mvitem:hover{background:var(--hover)}
#moveMenu .mvitem.on{background:var(--accent-soft);color:var(--accent);font-weight:650}
#moveMenu .mvitem .fsvg{width:15px;height:15px;flex:none;color:var(--folder)}
.empty{color:var(--faint);text-align:center;padding:48px 0}
#banner:empty{display:none}
#banner .checkline{flex-basis:100%;display:flex;gap:8px;align-items:center;flex-wrap:wrap;font-size:12.5px;color:var(--muted)}
#banner .checkline button{min-height:26px;padding:2px 10px;font-size:12px}
#checkbtn.checking{background:var(--accent);color:#fff;border-color:var(--accent);font-weight:750;animation:checkpulse 1.2s ease-in-out infinite}
@keyframes checkpulse{0%,100%{opacity:1}50%{opacity:.72}}
#checkhint.checking{color:var(--accent);font-weight:700}
#checkbar{height:10px!important}
#checkbarFill{background:repeating-linear-gradient(45deg,var(--accent) 0 12px,color-mix(in srgb,var(--accent) 72%,#fff) 12px 24px)!important}
.checknote-head{display:flex;align-items:center;gap:8px}
.checknote-head button{margin-left:auto;min-height:26px;padding:2px 10px;font-size:12px}#banner{margin:12px 16px 0;background:var(--accent-soft);border:1px solid var(--accent);
border-radius:12px;padding:10px 14px;font-size:14px;display:flex;gap:10px;align-items:center;flex-wrap:wrap}
.b-recovered{background:var(--st-ok-bg);color:var(--st-ok-fg)}
.toast button{margin-left:10px;padding:3px 10px;min-height:28px}
.hist{cursor:pointer}.hist:hover{border-color:var(--accent)}
.sidehead{font-size:12px;color:var(--muted);font-weight:700;margin:6px 0 2px;letter-spacing:.06em}
#dash:empty{display:none}#dash{margin-bottom:14px}
.tcstrip{display:flex;gap:10px;align-items:center;flex-wrap:wrap;background:var(--accent-soft);border:1px solid var(--accent);border-radius:12px;padding:10px 14px;margin-bottom:12px;font-size:14px}
.tcstrip button{margin-left:auto}
.dashgrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(340px,100%),1fr));column-gap:12px;row-gap:0;grid-auto-rows:8px;align-items:start;grid-auto-flow:dense}
.dashcard.size-lg{grid-column:span 2}
@media(max-width:760px){.dashgrid{grid-template-columns:1fr}.dashcard.size-lg{grid-column:auto}}
.hmsize{display:inline-flex;flex:none;border:1px solid var(--border);border-radius:99px;overflow:hidden}
.hmsize button{min-height:26px;padding:2px 10px;border:0;border-radius:0;background:transparent;color:var(--muted);font-size:12.5px;cursor:pointer}
.hmsize button.on{background:var(--accent-soft);color:var(--accent);font-weight:650}
/* 神秘星球：与真实文件夹明显区分 */
.planet-nav{margin:10px 2px 4px;border:1.5px dashed #a78bfa!important;background:linear-gradient(135deg,rgba(124,58,237,.14),rgba(219,39,119,.08))!important;border-radius:12px}
.planet-nav .ftitle{font-weight:750;color:#7c3aed}[data-theme=dark] .planet-nav .ftitle,[data-theme=forest] .planet-nav .ftitle{color:#c4b5fd}
.planet-tag{flex:none;font-size:10px;color:#7c3aed;border:1px solid #c4b5fd;border-radius:99px;padding:0 6px;line-height:17px}
.planet-hero{grid-column:1/-1;border-radius:14px;padding:14px 16px;color:#fff;background:radial-gradient(2px 2px at 18% 30%,#fff 50%,transparent 51%),radial-gradient(1.5px 1.5px at 72% 22%,#fff 50%,transparent 51%),radial-gradient(2px 2px at 86% 62%,#fde68a 50%,transparent 51%),radial-gradient(1.5px 1.5px at 42% 74%,#fff 50%,transparent 51%),linear-gradient(135deg,#312e81,#6d28d9 58%,#be185d);box-shadow:0 10px 26px rgba(109,40,217,.32)}
.planet-hero h3{margin:0;font-size:1.15rem;letter-spacing:.03em}.planet-hero p{margin:4px 0 0;opacity:.88;font-size:.85rem}
.planet-hero .ph-acts{display:flex;gap:8px;flex-wrap:wrap;margin-top:11px}
.planet-hero button{padding:4px 10px;border:1px solid transparent;border-radius:9px;background:transparent;color:#c9cdf5;font-size:13px;min-height:30px}
.planet-hero button:hover{background:rgba(139,92,246,.16);border-color:rgba(165,180,255,.28);color:#fff}
.seghead.planet-folder{position:relative;cursor:default;margin-bottom:2px}
.planet-folder .pf-name{font-size:17px;font-weight:750;letter-spacing:.01em;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;min-width:0}
.planet-folder .cnt{color:var(--faint);font-size:12px;font-weight:400;white-space:nowrap}
.planet-folder .pf-sp{flex:1}
.pf-acts{display:flex;align-items:center;gap:2px;flex:none;transition:opacity .12s}
.pf-ghost{white-space:nowrap;padding:4px 10px;border:1px solid transparent;border-radius:9px;background:transparent;color:var(--muted);font-size:13px;min-height:30px;cursor:pointer}
.pf-ghost:hover{background:var(--hover);color:var(--text);border-color:var(--border)}
.pf-dots{padding:4px 9px;font-size:16px;line-height:1}
.pf-menu{display:none;position:absolute;right:0;top:calc(100% + 4px);z-index:30;min-width:168px;background:var(--card);border:1px solid var(--border);border-radius:12px;box-shadow:0 12px 32px rgba(0,0,0,.28);padding:6px}
.pf-menu.show{display:block}
.pf-menu button{display:flex;width:100%;align-items:center;gap:8px;padding:8px 10px;border:0;border-radius:8px;background:transparent;color:var(--text);font-size:13.5px;cursor:pointer;text-align:left;min-height:34px}
.pf-menu button:hover{background:var(--hover)}
.pf-menu .pf-danger{color:var(--danger,#dc2626)}
.pf-menu hr{border:0;border-top:1px solid var(--border);margin:5px 4px}
@media(hover:hover){.planet-folder .pf-acts{opacity:0;pointer-events:none}.planet-folder:hover .pf-acts,.planet-folder:focus-within .pf-acts{opacity:1;pointer-events:auto}}
@media(hover:none){.planet-folder .pf-acts{opacity:.9}}
@media(max-width:760px){.planet-folder .pf-name{font-size:16px}}
.trash-head{opacity:.75;cursor:pointer}.trash-head:hover{opacity:1}
/* 神秘星球整站皮肤：仅在星球内（html[data-planet]），离开/锁定即摘除，原主题变量不被改写 */
html[data-planet]{color-scheme:dark;--bg:#171d47;--side:rgba(27,33,78,.62);--card:#262e63;--input:rgba(20,25,64,.88);
--text:#eef0ff;--muted:#bcc3f2;--faint:#959ed2;--border:rgba(165,180,255,.30);--accent:#a78bfa;--folder:#c4b5fd;
--accent-soft:rgba(139,92,246,.30);--hover:rgba(139,92,246,.16);--shadow:0 1px 3px rgba(2,4,20,.35),0 4px 14px rgba(2,4,20,.25);
--bar:#1d2257;--bar-text:#eef0ff;--danger:#fb7185;
--st-ok:#4ade80;--st-ok-bg:#14532d;--st-ok-fg:#bbf7d0;--st-bad:#fb923c;--st-bad-bg:#431407;--st-bad-fg:#fed7aa;
--st-dead:#f87171;--st-dead-bg:#450a0a;--st-dead-fg:#fecaca;--st-blocked:#c4b5fd;--st-blocked-bg:#2e1065;--st-blocked-fg:#ede9fe;
--st-dup:#facc15;--st-dup-bg:#422006;--st-dup-fg:#fde68a;--st-likely:#fb923c;--st-likely-bg:#431407;--st-likely-fg:#fed7aa;
--st-unreach:#fbbf24;--st-unreach-bg:#451a03;--st-unreach-fg:#fde68a}
html[data-planet] body{background:radial-gradient(1100px 680px at 88% -12%,rgba(124,58,237,.38),transparent 62%),radial-gradient(880px 600px at -12% 112%,rgba(37,99,235,.30),transparent 62%),radial-gradient(560px 380px at 55% 118%,rgba(219,39,119,.14),transparent 65%),linear-gradient(160deg,#131a44,#1d2560 55%,#251b52);background-attachment:fixed;transition:background .4s ease,color .4s ease}
html[data-planet] body::before{content:"";position:fixed;inset:0;z-index:0;pointer-events:none;opacity:1;
background-image:radial-gradient(1.5px 1.5px at 12% 22%,#fff 50%,transparent 51%),radial-gradient(1.5px 1.5px at 68% 12%,#e0e7ff 50%,transparent 51%),radial-gradient(1px 1px at 84% 38%,#fff 50%,transparent 51%),radial-gradient(1px 1px at 34% 58%,#c7d2fe 50%,transparent 51%),radial-gradient(1.5px 1.5px at 52% 82%,#fde68a 50%,transparent 51%),radial-gradient(1px 1px at 92% 74%,#fff 50%,transparent 51%),radial-gradient(1px 1px at 6% 86%,#e0e7ff 50%,transparent 51%),radial-gradient(1px 1px at 44% 30%,#fff 50%,transparent 51%);
background-size:210px 210px,330px 330px,270px 270px,390px 390px,480px 480px,310px 310px,360px 360px,180px 180px}
@keyframes starDrift{from{background-position:0 0,0 0,0 0,0 0,0 0,0 0,0 0,0 0}to{background-position:-210px 105px,165px -330px,-270px 135px,195px 390px,-480px -240px,310px 155px,-180px -360px,90px 180px}}
html[data-planet] .layout{position:relative;z-index:1;background:transparent}
html[data-planet] header{background:rgba(22,28,72,.88);border-bottom-color:rgba(151,164,255,.20);transition:background .4s ease}
html[data-planet] aside{background:var(--side);transition:background .4s ease}
html[data-planet] main{background:transparent}
html[data-planet] .item{transition:background .35s ease,border-color .2s,box-shadow .2s}
html[data-planet] .item:hover{border-color:rgba(167,139,250,.55)}
html[data-planet] .item.sel{border-color:var(--accent);background:rgba(76,29,149,.42)}
html[data-planet] .planet-hero{background:linear-gradient(135deg,rgba(76,29,149,.52),rgba(30,27,75,.34) 62%,rgba(30,58,138,.30));border:1px solid rgba(167,139,250,.38);box-shadow:0 12px 34px rgba(2,4,20,.42),inset 0 1px 0 rgba(255,255,255,.10);backdrop-filter:blur(8px);-webkit-backdrop-filter:blur(8px)}
html[data-planet] .planet-nav{border-color:rgba(167,139,250,.65)!important;background:linear-gradient(135deg,rgba(124,58,237,.30),rgba(37,99,235,.16))!important}
html[data-planet] .planet-nav .ftitle{color:#ddd6fe}
html[data-planet] .planet-tag{color:#c4b5fd;border-color:rgba(196,181,253,.55)}
html[data-planet] .pf-ghost{color:#c9cdf5}html[data-planet] .pf-ghost:hover{color:#fff}
html[data-planet] .trash-head{color:var(--muted)}
html[data-planet] dialog{background:rgba(28,34,84,.95);border:1px solid rgba(151,164,255,.26);backdrop-filter:blur(12px);-webkit-backdrop-filter:blur(12px)}
html[data-planet] dialog::backdrop{background:rgba(3,5,18,.66)}
html[data-planet] dialog>h3,html[data-planet] dialog>.row{background:rgba(28,34,84,.97)}
html[data-planet] #ctxmenu,html[data-planet] .railpop,html[data-planet] #moveMenu{background:rgba(30,36,88,.96);backdrop-filter:blur(10px);-webkit-backdrop-filter:blur(10px)}
html[data-planet] #bottomnav{background:rgba(20,26,68,.88);backdrop-filter:blur(12px);-webkit-backdrop-filter:blur(12px);border-top-color:rgba(151,164,255,.22)}
html[data-planet] .starbtn.on{color:#fbbf24;text-shadow:0 0 9px rgba(251,191,36,.75)}
html[data-planet] ::selection{background:rgba(139,92,246,.55);color:#fff}
html[data-hidden] #planetFx *,html[data-hidden] .hero-scene *,html[data-hidden] .planet-dust{animation-play-state:paused!important}
#planetFx .fx-nebula,#planetFx .fx-aurora{will-change:transform,opacity}
#planetFx{position:fixed!important;inset:0!important;width:100vw;height:100dvh;z-index:0;pointer-events:none;overflow:clip;contain:strict}
#planetFx .meteor{position:absolute;width:170px;height:2px;border-radius:99px;background:linear-gradient(90deg,transparent,rgba(199,210,254,.55) 55%,#fff);filter:drop-shadow(0 0 6px rgba(196,181,253,.9));animation:meteorFly 1.2s ease-out forwards}
#planetFx .meteor::after{content:"";position:absolute;right:-2px;top:50%;width:5px;height:5px;border-radius:50%;background:#fff;transform:translateY(-50%);box-shadow:0 0 10px 3px rgba(196,181,253,.85)}
@keyframes meteorFly{0%{transform:translate3d(0,0,0) rotate(-24deg);opacity:0}12%{opacity:1}100%{transform:translate3d(-400px,230px,0) rotate(-24deg);opacity:0}}
.planet-dust{position:fixed;width:5px;height:5px;border-radius:50%;background:radial-gradient(circle,#fff,rgba(167,139,250,.85) 55%,transparent 72%);pointer-events:none;z-index:65;animation:dustFade .75s ease-out forwards}
@keyframes dustFade{0%{opacity:.95;transform:translate(-50%,-50%) scale(1)}100%{opacity:0;transform:translate(-50%,-170%) scale(.25)}}
@media(prefers-reduced-motion:reduce){#planetFx,.planet-dust{display:none!important}}
#planetFx .fx-nebula{position:absolute;inset:-20%;background:radial-gradient(620px 420px at 22% 30%,rgba(167,139,250,.30),transparent 65%),radial-gradient(700px 460px at 78% 68%,rgba(59,130,246,.26),transparent 65%),radial-gradient(480px 340px at 58% 18%,rgba(236,72,153,.16),transparent 65%);filter:blur(28px);animation:nebulaDrift 46s ease-in-out infinite alternate}
@keyframes nebulaDrift{from{transform:translate3d(-2.5%,-1.5%,0) scale(1)}to{transform:translate3d(2.5%,2%,0) scale(1.08)}}
#planetFx .fx-aurora{position:absolute;inset:-10% -20% auto -20%;height:62%;background:linear-gradient(100deg,transparent 8%,rgba(52,211,153,.20) 30%,rgba(96,165,250,.24) 50%,rgba(167,139,250,.22) 70%,transparent 92%);filter:blur(30px);transform:skewY(-7deg);animation:auroraWave 17s ease-in-out infinite alternate}
@keyframes auroraWave{from{transform:skewY(-7deg) translateX(-3%) scaleY(.92);opacity:.75}to{transform:skewY(-4deg) translateX(3%) scaleY(1.1);opacity:1}}
#planetFx .fx-constellation{position:absolute;inset:0;width:100%;height:100%;display:block;opacity:.5;animation:constTwinkle 5.5s ease-in-out infinite alternate}
@keyframes constTwinkle{from{opacity:.32}to{opacity:.55}}
.planet-rocket{position:fixed;left:10%;bottom:4%;z-index:64;pointer-events:none;font-size:48px;filter:drop-shadow(0 0 14px rgba(251,191,36,.75))}
.planet-rocket::after{content:"";position:absolute;left:50%;top:88%;width:14px;height:0;transform:translateX(-50%);background:linear-gradient(180deg,rgba(251,191,36,.95),rgba(249,115,22,.65) 45%,transparent);border-radius:50%;filter:blur(4px);transition:height .25s ease}
.planet-rocket.ignite::after{height:110px}
.planet-rocket.fly{animation:rocketPath 4.4s cubic-bezier(.35,.55,.35,1) forwards}
@keyframes rocketPath{0%{transform:translate3d(0,0,0) rotate(8deg)}10%{transform:translate3d(4vw,-26vh,0) rotate(18deg)}20%{transform:translate3d(16vw,-62vh,0) rotate(42deg)}30%{transform:translate3d(38vw,-80vh,0) rotate(84deg)}42%{transform:translate3d(64vw,-78vh,0) rotate(112deg)}54%{transform:translate3d(78vw,-52vh,0) rotate(158deg)}66%{transform:translate3d(70vw,-20vh,0) rotate(196deg)}78%{transform:translate3d(42vw,-8vh,0) rotate(252deg)}88%{transform:translate3d(18vw,-30vh,0) rotate(318deg)}100%{transform:translate3d(82vw,-92vh,0) rotate(38deg) scale(.55);opacity:0}}
.rocket-count{position:fixed;inset:0;z-index:66;display:flex;align-items:center;justify-content:center;pointer-events:none;font-size:110px;font-weight:800;color:#fff;text-shadow:0 0 34px rgba(167,139,250,.95),0 0 8px #fff;animation:countPop .62s ease-out forwards}
@keyframes countPop{0%{opacity:0;transform:scale(1.7)}28%{opacity:1;transform:scale(1)}100%{opacity:0;transform:scale(.82)}}
.rocket-smoke{position:fixed;left:8%;bottom:1%;z-index:63;pointer-events:none;width:90px;height:44px;border-radius:50%;background:radial-gradient(ellipse,rgba(226,232,255,.85),rgba(148,163,255,.35) 55%,transparent 72%);filter:blur(7px);animation:smokeSpread 1.7s ease-out forwards}
@keyframes smokeSpread{0%{opacity:.95;transform:scale(.5)}100%{opacity:0;transform:scale(3.4) translateY(14px)}}
body.rocket-shake{animation:rocketShake .55s linear}
@keyframes rocketShake{0%,100%{transform:translate(0,0)}20%{transform:translate(1.5px,-1px)}40%{transform:translate(-1.5px,1px)}60%{transform:translate(1px,1.5px)}80%{transform:translate(-1px,-1.5px)}}
.rocket-arrive{position:fixed;right:26px;top:22px;z-index:66;pointer-events:none;color:#fff;font-weight:700;text-shadow:0 0 16px rgba(196,181,253,.95);animation:arriveFade 1.6s ease-out forwards}
@keyframes arriveFade{0%{opacity:0;transform:translateY(8px) scale(.9)}22%{opacity:1;transform:none}100%{opacity:0;transform:translateY(-10px)}}
@media(prefers-reduced-motion:reduce){.planet-rocket,.rocket-count,.rocket-smoke,.rocket-arrive{display:none!important}}
/* 星球 hero 小动画场景（纯 CSS/SVG，随机切换） */
.planet-hero{position:relative;overflow:hidden}
.planet-hero{min-height:158px}.planet-hero .ph-text{position:relative;z-index:2;padding-right:372px}
.hero-scene{position:absolute;right:10px;top:50%;transform:translateY(-50%);width:350px;height:150px;pointer-events:none;z-index:1}
.hero-scene svg{width:100%;height:100%;overflow:visible}
@media(max-width:700px){.planet-hero{min-height:118px}.planet-hero .ph-text{padding-right:158px}.hero-scene{width:150px;height:104px;right:2px;opacity:.95}}
@keyframes hsBob{0%,100%{transform:translateY(0)}50%{transform:translateY(-5px)}}
@keyframes hsLegA{0%,100%{transform:rotate(16deg)}50%{transform:rotate(-16deg)}}
@keyframes hsLegB{0%,100%{transform:rotate(-16deg)}50%{transform:rotate(16deg)}}
@keyframes hsRise{0%,100%{transform:translateY(7px)}50%{transform:translateY(-4px)}}
@keyframes hsOrbit{from{transform:rotate(0)}to{transform:rotate(360deg)}}
@keyframes hsTwinkle{0%,100%{opacity:.25}50%{opacity:1}}
@keyframes hsSway{0%,100%{transform:rotate(-3deg)}50%{transform:rotate(3deg)}}
.hs-astro{animation:hsBob 1.6s ease-in-out infinite}
.hs-leg-a{transform-origin:70px 62px;animation:hsLegA 1.6s ease-in-out infinite}
.hs-leg-b{transform-origin:82px 62px;animation:hsLegB 1.6s ease-in-out infinite}
.hs-earth{animation:hsRise 7s ease-in-out infinite}
.hs-orbit{transform-origin:75px 48px;animation:hsOrbit 9s linear infinite}
.hs-orbit-fast{transform-origin:75px 48px;animation:hsOrbit 6s linear infinite}
.hs-tw{animation:hsTwinkle 2.6s ease-in-out infinite}
.hs-sway{transform-origin:75px 48px;animation:hsSway 6s ease-in-out infinite}
@media(prefers-reduced-motion:reduce){.hero-scene *{animation:none!important}}
.hmpreview{position:relative;display:grid;grid-template-columns:repeat(3,1fr);column-gap:3px;row-gap:0;grid-auto-flow:dense;grid-auto-rows:2.4px;align-items:stretch;background:var(--hover);border:1px dashed var(--border);border-radius:12px;padding:10px;margin:8px 0 6px;min-height:44px;transition:border-color .15s ease}
.hmpreview.drag-active{border-color:var(--accent);border-style:solid}
.hmempty-note{font-size:12px;color:var(--muted);margin:0 2px 12px;line-height:1.6}
.hmtile{background:var(--card);border:1.5px solid var(--border);border-radius:9px;padding:6px 8px;height:100%;box-sizing:border-box;display:flex;align-items:center;justify-content:center;font-size:12.5px;line-height:1.35;text-align:center;cursor:grab;user-select:none;-webkit-user-select:none;-webkit-touch-callout:none;touch-action:pan-y;white-space:pre-line;word-break:keep-all;overflow-wrap:anywhere;position:relative;transition:transform .18s cubic-bezier(.2,.8,.25,1),box-shadow .18s ease,border-color .15s ease,opacity .15s ease}
.hmtile:hover{border-color:var(--accent)}
.hmtile:active{cursor:grabbing}
.hmtile.lg{grid-column:span 2;border-color:var(--accent);background:var(--accent-soft);font-weight:650}
.hmtile.pressing{transform:scale(1.02);border-color:var(--accent);box-shadow:0 8px 24px rgba(0,0,0,.18);z-index:3}
.hmtile.settle{animation:hmSettle .22s cubic-bezier(.22,1,.36,1)}
@keyframes hmSettle{0%{transform:scale(1.03)}100%{transform:scale(1)}}
@media(prefers-reduced-motion:reduce){.hmtile.settle{animation:none}}
.hmtile.drag-source{opacity:.38;border-style:dashed;outline:2px dashed var(--accent);outline-offset:-3px;transform:scale(.98);box-shadow:none}
.hmtile.dragging{opacity:.45;outline:2px solid var(--accent);outline-offset:-2px}
.hm-drag-ghost{position:fixed;left:0;top:0;z-index:9999;pointer-events:none;margin:0;opacity:.96;background:var(--accent-soft);border:2px solid var(--accent);font-weight:700;overflow:hidden;border-color:var(--accent);box-shadow:0 14px 32px rgba(0,0,0,.26),0 4px 12px rgba(0,0,0,.16);will-change:transform;transition:none}
.hmnum{position:absolute;left:5px;top:4px;font-size:10px;line-height:1.5;font-weight:750;color:var(--muted);background:color-mix(in srgb,var(--hover) 75%,transparent);border:1px solid var(--border);border-radius:99px;padding:0 5px;pointer-events:none}
.hmtile.lg .hmnum{color:var(--accent);border-color:var(--accent)}
.hm-drag-ghost .hmnum{color:#fff;background:var(--accent);border-color:var(--accent);z-index:2}
.hmtile.landed{animation:hmLanded .65s ease-out}
@keyframes hmLanded{0%{box-shadow:0 0 0 3px color-mix(in srgb,var(--accent) 65%,transparent);background:var(--accent-soft)}100%{box-shadow:0 0 0 0 transparent}}
.hmtile.nohover:hover{border-color:var(--border)}
.hmtile.lg.nohover:hover{border-color:var(--accent)}
.hm-insert-line{position:absolute;width:4px;border-radius:99px;background:var(--accent);box-shadow:0 0 0 2px color-mix(in srgb,var(--accent) 25%,transparent),0 2px 10px color-mix(in srgb,var(--accent) 55%,transparent);pointer-events:none;z-index:5;transition:left .08s ease-out,top .08s ease-out,height .08s ease-out,opacity .12s ease}
.hmhidezone{display:block;margin:0 2px 12px;padding:11px;border:2px dashed var(--border);border-radius:12px;text-align:center;font-size:13px;color:var(--muted);background:var(--hover);opacity:.62;transition:opacity .15s ease,border-color .15s ease,background .15s ease,transform .15s ease}
.hmhidezone.show{opacity:1;border-color:var(--accent)}
.hmhidezone.over{border-color:#e11d48;color:#e11d48;background:rgba(225,29,72,.1);font-weight:700;transform:scale(1.012)}
@media(prefers-reduced-motion:reduce){.hmtile,.hmhidezone{transition:none}}
.ftree{max-height:238px;overflow-y:auto;overscroll-behavior:contain;border:1px solid var(--border);border-radius:10px;padding:4px;background:var(--card);margin-top:2px}
.ftrow{display:flex;align-items:center;gap:6px;padding:6px 8px;border-radius:7px;cursor:pointer;font-size:14px;min-height:36px;color:var(--text)}
.ftrow:hover{background:var(--hover)}
.ftrow.on{background:var(--accent-soft);color:var(--accent);font-weight:650}
.ftrow .fsvg{width:16px;height:16px;flex:none;color:var(--folder)}
.ftrow .ftname{flex:1;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.ftguide{flex:none;width:13px;align-self:stretch;border-left:1px solid var(--border);margin-left:5px}
@media(max-width:700px){.ftree{max-height:210px}.ftrow{min-height:44px;font-size:15px}}
/* 文件夹选择：一级可折叠，默认只展开选中分支，列表不拉长（Sze 2026-12-22） */
.fttoggle{flex:none;width:32px;align-self:stretch;margin:-6px 0 -6px -8px;border:0;background:none;cursor:pointer;color:var(--muted);font-size:13px;padding:0;border-radius:7px;line-height:1}
.fttoggle:hover{background:var(--hover);color:var(--accent)}
.fttogsp{flex:none;width:24px}
.ftdot{flex:none;width:7px;height:7px;border-radius:99px;background:var(--accent);display:none}
@media(max-width:700px){.fttoggle{width:36px}.fttogsp{width:28px}}
dialog.detaildlg .dquick{display:block}
dialog.detaildlg .dquick .addstar{margin-top:10px}
dialog.hmdlg .hmhead{display:flex;align-items:center;gap:10px;position:sticky;top:-24px;z-index:7;background:color-mix(in srgb,var(--card) 90%,var(--bg));backdrop-filter:blur(10px);-webkit-backdrop-filter:blur(10px);margin:-8px 0 8px;padding:14px 0 10px;border-bottom:1px solid var(--border)}
dialog.hmdlg .hmhead #dlgTitle{flex:1;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
dialog.hmdlg .hmhead .row{margin:0;flex:none;display:flex;gap:8px;justify-content:flex-end}
#dlgTitle{cursor:move;user-select:none}
/* 首页模块弹窗：桌面横屏分栏（左列表右预览各自滚动），手机竖屏上下分区；一屏内完整显示 */
body.hm-open{overflow:hidden}
dialog.hmdlg:not([open]){display:none}
dialog.hmdlg{width:min(1120px,94vw);max-width:94vw;height:min(90dvh,920px,calc(100dvh - 96px));max-height:calc(100dvh - 96px);padding:16px 20px;overflow:hidden;display:flex;flex-direction:column;box-sizing:border-box}
dialog.hmdlg .hmhead{position:static;flex:none;margin:0 0 8px;padding:0 0 10px}
dialog.hmdlg #dlgBody{flex:1;min-height:0;display:flex;flex-direction:column;overflow:hidden}
.hm-schemes{flex:none;display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin:0 0 8px}
.hm-schemes .hm-scheme-label{font-size:13px;color:var(--muted)}
.hm-note-inline{font-size:12.5px;color:var(--muted)}
.hm-listhead{display:flex;gap:8px;align-items:center;margin:2px 0 8px}
.hm-listtitle{font-size:13px;font-weight:650;color:var(--muted)}
.hm-help{flex:none;font-size:13px;line-height:1.75;color:var(--muted);border:1px solid var(--border);border-radius:10px;background:var(--hover);padding:10px 14px;margin:0 0 8px;max-height:34dvh;overflow-y:auto;overscroll-behavior:contain}
.hm-help b{color:var(--accent)}
#hmHelpBtn{margin-left:0}
.hm-layout{flex:1;min-height:0;display:grid;grid-template-columns:minmax(360px,440px) minmax(0,1fr);gap:16px}
.hm-left,.hm-right{min-height:0;overflow-y:auto;overscroll-behavior:contain;scrollbar-width:thin;padding-right:4px}
.hm-right{display:flex;flex-direction:column}
.hm-right .hmpreview{flex:none;margin-top:0}
.hm-right .hmhidezone{position:sticky;bottom:0;flex:none;margin-bottom:4px}
@media(max-width:760px){dialog.hmdlg{width:calc(100vw - 16px);max-width:calc(100vw - 16px);height:min(92dvh,calc(100dvh - 72px));max-height:calc(100dvh - 72px);padding:12px 14px}
.hm-layout{grid-template-columns:1fr;grid-template-rows:minmax(0,36%) minmax(0,1fr);gap:10px}
.hm-right{order:-1}.hmpreview{grid-auto-rows:1.1px}.hm-right .hmhidezone{position:static}}

.dashcard{background:var(--card);border:1px solid var(--border);border-radius:14px;padding:14px;box-shadow:var(--shadow);min-width:0;overflow:hidden;height:100%;box-sizing:border-box}
.dashcard.empty{padding:11px 14px;align-self:start;height:auto}.dashcard.empty h4{margin-bottom:2px}
.dashcard h4{margin:0 0 8px;font-size:14px}.dashcard div{font-size:13px;margin:5px 0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.dashcard a{color:var(--text);text-decoration:none}.dashcard a:hover{color:var(--accent)}
.dashhead{display:flex;align-items:center;margin-bottom:12px}
#rocketBtn{position:fixed;right:18px;bottom:162px;z-index:41;width:46px;height:46px;border-radius:99px;font-size:20px;line-height:1;padding:0;box-shadow:0 8px 24px rgba(0,0,0,.30);background:rgba(42,48,102,.72);border:1px solid rgba(167,139,250,.55);cursor:pointer;opacity:.55;transition:opacity .2s ease,transform .2s ease}
#rocketBtn:hover,#rocketBtn:focus-visible{opacity:1;transform:translateY(-2px)}
#rocketBtn:disabled{opacity:.35;cursor:default;transform:none}
@media(max-width:700px){#rocketBtn{right:12px;bottom:214px}}
@media(prefers-reduced-motion:reduce){#rocketBtn{display:none!important}}
#checkFloat{position:fixed;right:18px;bottom:114px;z-index:42;display:none;max-width:min(320px,calc(100vw - 24px))}
#checkFloat .cf-pill{display:flex;align-items:center;gap:7px;border-radius:99px;padding:9px 14px;box-shadow:0 8px 24px rgba(0,0,0,.25);background:var(--card);border:1px solid var(--accent);color:var(--text);cursor:pointer;font-size:13.5px;font-weight:600;white-space:nowrap}
#checkFloat .cf-x{border:0;background:transparent;color:var(--muted);cursor:pointer;font-size:14px;padding:2px 2px 2px 6px;min-height:0}
#checkFloat .cf-panel{display:none;margin-bottom:8px;background:var(--card);border:1px solid var(--border);border-radius:14px;box-shadow:0 12px 32px rgba(0,0,0,.28);padding:12px 14px;font-size:13px;line-height:1.7}
#checkFloat.open .cf-panel{display:block}
#checkFloat .cf-bar{height:6px;border-radius:99px;background:var(--hover);overflow:hidden;margin:6px 0}
#checkFloat .cf-bar i{display:block;height:100%;background:var(--accent);border-radius:99px;transition:width .4s ease}
@media(max-width:700px){#checkFloat{right:12px;bottom:166px}}
#homeModBtn{position:fixed;right:18px;bottom:18px;z-index:41;white-space:nowrap;width:auto;border-radius:99px;padding:9px 15px;box-shadow:0 8px 24px rgba(0,0,0,.22);background:var(--card);border:1px solid var(--border);color:var(--text);cursor:pointer;font-size:13.5px}
#homeModBtn:hover{border-color:var(--accent);color:var(--accent)}
@media(max-width:700px){#homeModBtn{bottom:70px;right:12px}}
.dashhead .bigsearch{margin-bottom:0}
.dashcard h4{display:flex;align-items:center;gap:6px;flex-wrap:wrap;row-gap:2px}
.dashcard h4 .more{margin-left:auto;font-size:12px;color:var(--accent);cursor:pointer;font-weight:500;white-space:nowrap;flex:none}
.dashcard h4 .more+.more{margin-left:0}
.ranktoggle{display:inline-flex;margin-left:auto;border:1px solid var(--border);border-radius:99px;overflow:hidden;flex:none}
.ranktoggle button{border:0;background:transparent;color:var(--muted);padding:2px 10px;font-size:12px;min-height:0;cursor:pointer}
.ranktoggle button.on{background:var(--accent-soft);color:var(--accent);font-weight:700}
/* 合并卡切换（最近打开/添加、从未打开/随机）：等宽分段控件，凹槽轨道+凸起选中块，不铺满整行 */
.modtabs{display:grid;grid-template-columns:1fr 1fr;gap:2px;width:252px;max-width:100%;flex:1 1 auto;min-width:0;padding:3px;box-sizing:border-box;background:var(--hover);border:1px solid var(--border);border-radius:11px}
.modtabs button{border:0;background:transparent;color:var(--muted);padding:4px 4px;font-size:12.5px;font-weight:600;line-height:1.45;min-height:0;cursor:pointer;white-space:nowrap;text-align:center;border-radius:8px;transition:background .15s,color .15s,box-shadow .15s}
.modtabs button:hover{color:var(--text)}
.modtabs button.on{background:var(--card);color:var(--accent);font-weight:700;box-shadow:0 1px 4px rgba(0,0,0,.16)}
/* 合并卡定高：默认显示10条，切换两边卡高一致，页面不跳。标题行/列表区/底部说明行全部预留固定高度，
   没说明的那边由占位行补齐；单排10行、双排或大卡5行，高度随之定档；手机恒单排 */
.dashcard.merged h4{min-height:36px;flex-wrap:nowrap}
.dashcard.merged.mobfold h4{min-height:32px}
.dashcard.merged .modlist{margin:0}
.dashcard.merged .dashrow{margin:0;height:32px;box-sizing:border-box}
.dashcard.merged:not(.expanded) .modlist{height:365px;overflow:hidden;align-content:start}
.dashcard.merged.cols-2:not(.expanded) .modlist,.dashcard.merged.size-lg:not(.cols-1):not(.expanded) .modlist{height:180px}
@media(max-width:760px){.dashcard.merged:not(.expanded) .modlist{height:365px!important}}
.dashcard.merged>.cnt{margin:6px 0 0;min-height:22px;line-height:1.65;padding-bottom:3px;box-sizing:border-box;overflow:visible}
.dashcard.merged{padding-bottom:16px}
.dashcard.merged{position:relative}
.dashcard.merged .merged-actions{position:absolute;right:14px;bottom:16px;min-height:22px;display:flex;gap:12px;align-items:center;margin:0}
.dashcard.merged .merged-actions .more{font-size:12px;color:var(--accent);cursor:pointer;font-weight:500;white-space:nowrap}
.hotselwrap{margin-left:auto;flex:none}
.dashcard h4 .hotselwrap+.more,.dashcard h4 .ranktoggle+.more{margin-left:8px}
.hotsel{padding:2px 6px;font-size:12px;min-height:0;height:24px;border-radius:99px;color:var(--muted);background:var(--card)}
.hotselwrap .csel-btn{min-height:24px;padding:2px 8px;font-size:12px;border-radius:99px;color:var(--muted);background:var(--card)}
.freqmore{display:block;width:100%;margin-top:8px;min-height:32px;padding:5px 10px;border:0;border-radius:9px;background:transparent;color:var(--accent);font-size:12.5px;font-weight:600;cursor:pointer}
.freqmore:hover{background:var(--accent-soft)}
.iconwall a .tiletitle{flex:1 1 auto;min-width:0;text-align:left}
.iconwall a{justify-content:flex-start;text-align:left}
.srcicon{flex:none;color:#0891b2!important;text-decoration:none;font-size:.98em;line-height:1;padding:0 2px;border-radius:5px;vertical-align:baseline;font-weight:700}
[data-theme=dark] .srcicon,[data-theme=forest] .srcicon{color:#22d3ee}
[data-theme=dark] .notesum,[data-theme=forest] .notesum{color:#fb923c}
.srcfold summary{font-size:.88em;color:var(--muted);opacity:.85}
.srcfold[open] summary{color:#0891b2;opacity:1}
.srcfold{border:1px dashed color-mix(in srgb,var(--border) 80%,transparent);border-radius:9px;padding:6px 10px;background:color-mix(in srgb,var(--surface) 60%,transparent)}
.srcicon:hover{color:#0e7490;background:color-mix(in srgb,#0891b2 14%,transparent)}
.notesum{font-size:.84rem;color:#c2410c;text-decoration:none;border-bottom:none;font-style:italic;font-weight:650;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;margin-top:1px;line-height:1.35}
/* 书签详情（同软件页逻辑）：同一只读内容，手机整页推入、桌面居中面板，点「编辑」再改 */
#bmDetailPage{display:flex;position:fixed;inset:0;z-index:90;align-items:center;justify-content:center;padding:24px;box-sizing:border-box;background:rgba(15,23,42,.45);opacity:0;visibility:hidden;transition:opacity .2s ease,visibility .2s}
#bmDetailPage.open{opacity:1;visibility:visible}
#bmDetailBody{width:min(640px,100%);max-height:calc(100dvh - 48px);overflow-y:auto;overflow-x:hidden;background:var(--bg);border:1px solid var(--border);border-radius:16px;box-shadow:0 24px 64px rgba(0,0,0,.28);padding:0 22px 22px;box-sizing:border-box}
body.bmdetail-noscroll{overflow:hidden}
#bmDetailPage .bdpbar{position:sticky;top:0;z-index:5;display:flex;align-items:center;justify-content:space-between;padding:10px 0 8px;background:var(--bg)}
#bmDetailPage .bdpback{border:none;background:none;color:var(--accent);font-size:16px;font-weight:600;padding:6px 8px 6px 0;min-height:40px;cursor:pointer}
#bmDetailPage .bdpbaracts{display:flex;gap:8px;flex:none}
#bmDetailPage .bdpedit,#bmDetailPage #d_archive button{border:1px solid var(--border);background:var(--card);color:var(--text);border-radius:50%;width:40px;height:40px;min-height:40px;padding:0;font-size:17px;line-height:1;cursor:pointer;display:inline-flex;align-items:center;justify-content:center;flex:none}
#bmDetailPage #d_archive{display:inline-flex}
#bmDetailPage .bdphead{display:flex;gap:12px;align-items:center;margin-top:2px}
#bmDetailPage .bdpfav .favwrap{width:44px;height:44px}
#bmDetailPage .bdpfav .favletter{border-radius:13px;font-size:22px}
#bmDetailPage .bdpfav img.fav{border-radius:13px}
#bmDetailPage .bdpheadmain{min-width:0;flex:1}
#bmDetailPage .bdptitlerow{display:flex;align-items:center;gap:6px;min-width:0}
#bmDetailPage h3{margin:0;font-size:1.15rem;line-height:1.22;overflow-wrap:anywhere;min-width:0;flex:1}
#bmDetailPage .bdpstar{border:none;background:none;font-size:19px;line-height:1;padding:0 2px;flex:none;color:var(--faint)}
#bmDetailPage .bdpstar.on{color:#f59e0b}
#bmDetailPage .bdpsummary{margin-top:2px;color:var(--muted);font-size:13.5px;line-height:1.4;overflow-wrap:anywhere}
#bmDetailPage .bdpfacts{display:grid;grid-template-columns:repeat(3,1fr);gap:10px 4px;margin-top:14px;text-align:center}
#bmDetailPage .bdpfact{min-width:0}
#bmDetailPage .bdpfact .k{color:var(--faint);font-size:11px;margin-bottom:2px;white-space:nowrap}
#bmDetailPage .bdpfact .v{font-size:13px;font-weight:700;line-height:1.3;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;padding:0 2px}
#bmDetailPage .bdpsec{margin-top:12px;border-top:1px solid var(--border);padding-top:8px}
#bmDetailPage .bdpsec>h4{margin:0 0 6px;font-size:12.5px;font-weight:700;color:var(--muted);letter-spacing:.04em}
#bmDetailPage .bdpnote{color:color-mix(in srgb,var(--text) 86%,var(--muted));font-size:14px;line-height:1.65;white-space:pre-wrap;overflow-wrap:anywhere}
#bmDetailPage .bdplink{display:flex;align-items:center;gap:10px;padding:10px 2px;min-height:44px;color:var(--text);text-decoration:none;font-size:14px;border-bottom:1px solid var(--border);box-sizing:border-box}
#bmDetailPage .bdplink:last-child{border-bottom:none}
#bmDetailPage .bdplink .lb{flex:none;font-weight:600}
#bmDetailPage .bdplink .sub{flex:1;min-width:0;color:var(--faint);font-size:12.5px;overflow-wrap:anywhere}
#bmDetailPage .bdplink .act{flex:none;color:var(--accent);font-size:13.5px;font-weight:600}
#bmDetailPage .bdprow{display:flex;gap:10px;padding:7px 2px;font-size:13.5px;line-height:1.55;border-bottom:1px solid color-mix(in srgb,var(--border) 55%,transparent)}
#bmDetailPage .bdprow:last-child{border-bottom:none}
#bmDetailPage .bdprow .k{flex:none;width:64px;color:var(--faint);font-size:12.5px;padding-top:1px}
#bmDetailPage .bdprow .v{flex:1;min-width:0;overflow-wrap:anywhere}
@media(max-width:760px){
.notesum{white-space:normal;overflow:visible;text-overflow:clip;overflow-wrap:anywhere}
#bmDetailPage{display:block;padding:0;background:var(--bg);overflow-y:auto;overflow-x:hidden;opacity:1;transform:translateX(102%);transition:transform .26s ease,visibility .26s}
#bmDetailPage.open{transform:translateX(0)}
#bmDetailBody{width:auto;max-width:640px;max-height:none;overflow:visible;margin:0 auto;border:none;border-radius:0;box-shadow:none;padding:0 16px calc(28px + env(safe-area-inset-bottom))}
}
.notemark{flex:none;font-size:.85em;cursor:pointer}
.altmark{position:absolute;right:-5px;bottom:-5px;z-index:2;display:inline-flex;width:13px;height:13px;padding:1.5px;box-sizing:border-box;color:var(--muted);background:var(--card);border-radius:50%;box-shadow:0 0 0 1px var(--border)}.altmark svg{width:100%;height:100%;display:block}
.altlabel{display:flex!important;align-items:center;gap:6px}.altlabel .altadd{flex:none;width:24px;height:24px;min-height:24px;font-size:15px;margin-left:2px}.altadd:disabled{opacity:.35;cursor:default}
.altedit{display:flex;flex-direction:column;gap:6px;margin:2px 0 4px}
.altrow{display:flex;gap:6px;align-items:center}.altrow input{flex:1;min-width:0}
.altrow button{flex:none;min-height:34px;padding:2px 10px}
.altrow .altnet{flex:none;min-height:26px;padding:2px 9px;border-radius:999px;font-size:12px;line-height:1.4;border:1px solid var(--border);background:var(--surface);color:var(--muted);cursor:pointer}
.altrow .altnet[data-net=lan]{color:#15803d;border-color:color-mix(in srgb,#22c55e 55%,var(--border));background:color-mix(in srgb,#22c55e 12%,var(--surface))}
.altrow .altnet[data-net=wan]{color:#9333ea;border-color:color-mix(in srgb,#a855f7 55%,var(--border));background:color-mix(in srgb,#a855f7 12%,var(--surface))}
.altrow .altnet.local{cursor:default;color:var(--muted)}
.ac-status .netback{margin-left:8px;min-height:26px;padding:2px 10px;border-radius:999px;font-size:12.5px}
.althelp{font-size:12.5px;color:var(--muted);line-height:1.6}
.altadd{width:36px;height:36px;min-height:36px;padding:0;font-size:18px;line-height:1;border-radius:50%}
#batchAltMenu{display:none;position:fixed;left:0;z-index:80;min-width:220px;max-width:320px;max-height:min(46vh,340px);overflow:auto;background:var(--card);color:var(--text);border:1px solid var(--border);border-radius:12px;box-shadow:0 14px 36px rgba(0,0,0,.28);padding:6px}
#batchAltMenu.show{display:block}
#batchAltMenu .mvitem{display:flex;align-items:center;gap:7px;padding:8px 10px;border-radius:8px;font-size:13.5px;cursor:pointer;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
#batchAltMenu .mvitem:hover{background:var(--hover)}
@media(max-width:700px){.altmark{width:12px;height:12px;right:-4px;bottom:-4px}}
.altcompact{border-top:1px solid color-mix(in srgb,var(--border) 55%,transparent);margin-top:0;padding:9px 0 2px;display:flex;flex-direction:column;gap:7px}
.altcompact .ac-head{font-weight:650;font-size:15px}
.altcompact .ac-item{display:flex;align-items:center;gap:7px;min-width:0;font-size:14px}
.altcompact .ac-item>span:first-child{font-weight:600;white-space:nowrap}
.altcompact .ac-adv{font-size:14px;color:var(--muted)}
.altcompact .ac-adv summary{cursor:pointer;padding:2px 0}
.altcompact .ac-adv .ac-item{margin-top:6px}
.altcompact .altprobe-inputwrap{margin-left:auto;display:flex;gap:6px;flex:none}
.altcompact .altprobe-inputwrap input{width:220px;max-width:220px;box-sizing:border-box;font-family:ui-monospace,Menlo,Consolas,monospace}
@media(max-width:640px){.altcompact .altprobe-inputwrap{flex:1}.altcompact .altprobe-inputwrap input{flex:1;width:auto;max-width:none;min-width:0}}
.altcompact .netseg{flex:none}
.altcompact .netseg button{min-height:36px;padding:7px 12px;font-size:14px}
.altcompact .ac-status{font-size:12.5px;color:var(--muted);line-height:1.6}
.altcompact .probe-rows{display:flex;flex-direction:column;gap:6px;margin-top:6px}
.altcompact .probe-row{display:flex;gap:6px;align-items:center}
.altcompact .probe-row .plabel{width:76px;flex:none}
.altcompact .probe-row .purl{flex:1;min-width:0;width:220px;max-width:320px;font-family:ui-monospace,Menlo,Consolas,monospace}
.altcompact .probe-row button{flex:none;min-height:36px;font-size:14px;padding:2px 10px}
@media(max-width:640px){.altcompact .netseg{margin-left:0}.altcompact .probe-row .purl{max-width:none}}
.mode-compact .info{display:flex;align-items:center;gap:9px;min-width:0}
.mode-compact .info a{flex:0 1 auto;min-width:0}
.mode-compact .compactnote{flex:1 1 auto;min-width:0;margin-top:0;cursor:pointer}
.mode-title .notemark{margin-left:auto}
.mode-title .item:has(.notemark){padding-right:36px}
.mode-cards .item a{min-height:0!important}
.mode-cards .info{display:flex;flex-direction:column;gap:1px}
.rankrow{position:relative;display:flex;align-items:center;gap:8px;padding:5px 6px;font-size:13.5px;min-width:0;border-radius:7px;overflow:hidden}
.rankrow .rankbar{position:absolute;left:0;top:0;bottom:0;background:var(--accent-soft);opacity:.55;z-index:0}
.rankrow>*{position:relative;z-index:1}
.rankno{flex:none;width:20px;text-align:center;font-weight:800;font-size:13px;color:var(--faint);font-variant-numeric:tabular-nums}
.rankno.r1{color:#d97706}.rankno.r2{color:#94a3b8}.rankno.r3{color:#b45309}
.rankrow .fav,.rankrow .favletter{width:20px;height:20px;font-size:11px;border-radius:5px}
.rankrow a{flex:1;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.rankcnt{flex:none;color:var(--muted);font-size:12.5px;font-weight:700;font-variant-numeric:tabular-nums}
.dashrow{display:flex;align-items:center;gap:8px;padding:5px 0;font-size:13.5px;min-width:0}
.dashrow .fav,.dashrow .favletter{width:20px;height:20px;font-size:11px;border-radius:5px}
.dashrow a{flex:1;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.dashrow .dom{color:var(--faint);font-size:12px;white-space:nowrap;flex:0 1 auto;max-width:26%;overflow:hidden;text-overflow:ellipsis}
.domchips{display:flex;flex-wrap:wrap;gap:7px;min-width:0}
.domchips span{border:1px dashed var(--border);border-radius:99px;padding:5px 11px;font-size:13px;cursor:pointer;color:var(--muted);max-width:100%;box-sizing:border-box;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.domchips span:hover{border-color:var(--accent);color:var(--accent)}
.dashcard .cnt{color:var(--faint);font-size:12px}
.iconwall{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(265px,100%),1fr));gap:10px}
.iconwall a{display:flex;align-items:center;gap:7px;padding:9px 9px;min-height:46px;border-radius:9px;background:var(--hover);
font-size:.94rem;color:var(--text);text-decoration:none;transition:background .15s,transform .15s,box-shadow .15s}
.iconwall a:hover{background:var(--accent-soft);transform:translateY(-1px);box-shadow:var(--shadow)}
.iconwall a span{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;min-width:0}
.iconwall .fav,.iconwall .favletter{width:20px;height:20px;border-radius:5px;font-size:11px;background:transparent}
.iconwall .freqcnt{margin-left:1px;flex:none;font-size:11px;color:var(--faint);font-weight:400;white-space:nowrap}
.bigsearch{width:100%;padding:15px 18px;font-size:17px;border:1px solid var(--border);border-radius:14px;
background:var(--input);color:var(--text);margin-bottom:14px;box-shadow:var(--shadow)}
.seghead{display:flex;align-items:center;gap:9px;margin:20px 0 10px;cursor:pointer;font-weight:700;font-size:15px;-webkit-tap-highlight-color:transparent;touch-action:manipulation;user-select:none;-webkit-user-select:none}
.seghead:active{background:var(--accent-soft);border-radius:10px}
.segbar{width:5px;height:20px;border-radius:3px;background:var(--accent)}
.seghead .cnt{color:var(--faint);font-size:12px;font-weight:400}
.seglist{display:flex;flex-direction:column}
.mode-cards{display:grid!important;grid-template-columns:repeat(auto-fill,minmax(min(250px,100%),1fr));gap:12px;align-items:stretch}
.mode-cards .item{flex-direction:column;align-items:flex-start;padding:12px 14px;margin:0;gap:5px;height:100%}
.mode-cards .grip{position:absolute;top:34px;right:10px;z-index:2}
.item .meta{flex-direction:column;align-items:flex-start;gap:2px}
.metaline{display:flex;gap:8px;flex-wrap:wrap;align-items:center;min-width:0}
.metaline .mpath{word-break:break-all}
.mode-cards .item input[type=checkbox]{position:absolute;top:13px;left:40px;z-index:2}
.mode-cards .starbtn{position:absolute;top:9px;left:11px;z-index:2;font-size:19px}
.mode-cards .item:has(.starbtn) .fav,.mode-cards .item:has(.starbtn) .favletter{margin-top:24px}
.mode-cards .acts{position:absolute;top:8px;right:8px;z-index:2}
.acts button{width:26px;height:26px;min-height:26px;padding:0;border-radius:7px;font-size:15px;color:var(--muted);background:transparent;border-color:transparent}
.acts button:hover{background:var(--hover);color:var(--text)}
.item{transition:box-shadow .15s,border-color .15s}.item:hover{box-shadow:0 2px 6px rgba(20,30,55,.08),0 8px 20px rgba(20,30,55,.06)}
.mode-cards .fav,.mode-cards .favletter{width:28px;height:28px;font-size:15px}
.mode-cards .item a{display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;line-height:1.35;min-height:2.7em}
.mode-list{gap:8px}.mode-list .acts{opacity:1}
/* 左侧收紧：星标/多选悬浮在固定窄槽里，悬停只淡入不挤布局 */
.mode-list .item,.mode-compact .item{padding-left:46px;gap:8px}
.mode-list .starbtn,.mode-compact .starbtn{position:absolute;left:7px;top:50%;transform:translateY(-50%);z-index:2;width:18px;text-align:center}
.mode-list .starbtn:hover,.mode-compact .starbtn:hover{transform:translateY(-50%) scale(1.15)}
.mode-list .item input[type=checkbox],.mode-compact .item input[type=checkbox]{position:absolute;left:27px;top:50%;transform:translateY(-50%);z-index:2;width:16px;height:16px;margin:0}
.mode-list .grip{position:absolute;right:38px;top:50%;transform:translateY(-50%);z-index:2}
.mode-cards .item{padding:10px 12px}
.mode-cards .starbtn{top:7px;left:9px}
.mode-cards .item input[type=checkbox]{top:10px;left:35px;width:16px;height:16px}
.mode-cards .item:has(.starbtn) .fav,.mode-cards .item:has(.starbtn) .favletter{margin-top:19px}
.mode-compact{gap:4px}.mode-compact .item{padding:6px 10px;border-radius:9px;min-height:0}
.mode-compact .fav,.mode-compact .favletter{width:18px;height:18px;font-size:11px;border-radius:5px}
.mode-compact .item a{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;display:block;font-weight:500}
.mode-compact .acts button{padding:3px 6px;min-height:28px}
.mode-title{display:grid!important;grid-template-columns:repeat(auto-fill,minmax(min(265px,100%),1fr));gap:10px}
.mode-title .item{padding:11px 13px;border:1px solid var(--border);box-shadow:none;background:var(--card);border-radius:9px;min-height:46px;gap:9px;cursor:pointer;transition:background .15s,transform .15s,box-shadow .15s}
.mode-title .item:hover{background:var(--accent-soft);transform:translateY(-1px);box-shadow:var(--shadow)}
.mode-title .item.sel{border-color:var(--accent);background:var(--accent-soft)}
.mode-title .fav,.mode-title .favletter{width:20px;height:20px;font-size:11px;border-radius:5px;background:transparent}
.mode-title .item a{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;display:block;font-weight:500;font-size:.94rem;line-height:1.4}
.mode-title .starbtn{position:absolute;top:1px;left:3px;z-index:2;font-size:13px;padding:1px}
.mode-title .item:has(.starbtn) .fav,.mode-title .item:has(.starbtn) .favletter{margin-left:13px}
.mode-title input[type=checkbox]{position:absolute;top:7px;right:7px;z-index:2;width:16px;height:16px;background:var(--card)}
/* 极简：借鉴 Pinbox 极简模式——无卡片边框/底色，纯小图标+标题多列密排，一屏看最多 */
.mode-minimal{display:grid!important;grid-template-columns:repeat(auto-fill,minmax(min(175px,100%),1fr));column-gap:14px;row-gap:1px}
.mode-minimal .item{padding:5px 8px;border:0;background:transparent;box-shadow:none;border-radius:7px;min-height:0;gap:7px;cursor:pointer}
.mode-minimal .item:hover{background:var(--hover);box-shadow:none}
.mode-minimal .item.sel{background:var(--accent-soft);box-shadow:inset 0 0 0 1.5px var(--accent)}
.mode-minimal .favwrap{width:16px;height:16px;align-self:center}
.mode-minimal .fav,.mode-minimal .favletter{width:16px;height:16px;font-size:10px;border-radius:4px;background:transparent}
.mode-minimal .item a{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;display:block;font-weight:500;font-size:.9rem;line-height:1.45}
.mode-minimal .starbtn{font-size:12px;padding:0}
.mode-minimal input[type=checkbox]{position:absolute;top:50%;right:4px;transform:translateY(-50%);z-index:2;width:15px;height:15px;background:var(--card)}
.mode-minimal .seltag{right:24px;top:3px}
.mode-minimal .notemark{margin-left:auto;font-size:11px}
.mode-minimal .item:has(.notemark){padding-right:26px}
.mode-minimal .meta{display:none}
.mode-minimal .acts{position:absolute;right:2px;top:50%;transform:translateY(-50%);opacity:0;background:var(--hover);border-radius:7px}
.mode-minimal .item:hover .acts,.mode-minimal .item:focus-within .acts{opacity:1}
@media(max-width:700px){.mode-minimal{grid-template-columns:repeat(auto-fill,minmax(min(150px,100%),1fr))}}
.statusdot{width:9px;height:9px;border-radius:99px;flex:none}
.statuswrap{display:inline-flex;align-items:center;justify-content:center;width:24px;height:24px;margin:-7px -5px;flex:none;cursor:help;border-radius:99px}
.statuswrap:hover{background:var(--accent-soft)}
#statustip{position:fixed;z-index:9999;max-width:min(320px,86vw);padding:6px 10px;border-radius:8px;background:rgba(20,24,32,.94);color:#fff;font-size:12.5px;line-height:1.45;pointer-events:none;opacity:0;transition:opacity .08s;box-shadow:0 4px 16px rgba(0,0,0,.25)}
#statustip.show{opacity:1}
.sd-dead{background:var(--st-dead)}.sd-likely_dead{background:var(--st-likely)}.sd-unreachable{background:var(--st-unreach)}.sd-blocked{background:var(--st-blocked)}.sd-ok{background:var(--st-ok)}.sd-dup{background:var(--st-dup)}
.modebtns{display:inline-flex;border:1px solid var(--border);border-radius:10px;overflow:hidden}
.modebtns button{border:0;border-radius:0;min-height:36px;padding:7px 10px;background:var(--card)}
.modebtns button.on{background:var(--accent-soft);color:var(--accent);font-weight:700}
.modeicon{width:18px;height:18px;display:block}
dialog{border:0;border-radius:16px;padding:24px;width:min(430px,92vw);max-height:min(88dvh,calc(100dvh - 96px));overflow-y:auto;overscroll-behavior:contain;background:var(--card);color:var(--text)}
/* 弹窗按视口比例限高：长列表内部滚动，标题吸顶、按钮吸底始终可见（Sze 反馈长弹窗删除还要滚鼠标） */
dialog>h3{position:sticky;top:-24px;z-index:6;background:var(--card);padding:10px 0 10px;margin-bottom:2px}
dialog>.row{position:sticky;bottom:-24px;z-index:6;background:var(--card);padding:12px 0 4px;border-top:1px solid var(--border)}
dialog.detaildlg>h3{top:-16px}
dialog.detaildlg>.row{bottom:-14px}
dialog.adddlg>.row{bottom:-12px}
dialog::backdrop{background:rgba(10,16,28,.45)}
/* 弹窗/横幅悬浮：不参与文档流，不撑高页面（Sze 反馈有弹窗/横幅页面被拉长、设置要下拉） */
html{scrollbar-gutter:stable}
html:has(dialog[open]){overflow:hidden}
dialog{position:fixed;inset:0;margin:auto;height:fit-content}
#banner{position:fixed;left:16px;right:16px;top:calc(var(--headerH,57px) + 8px);z-index:38;margin:0;
max-height:min(38dvh,320px);overflow-y:auto;overscroll-behavior:contain;box-shadow:0 14px 38px rgba(10,16,28,.24);
background:color-mix(in srgb,var(--accent-soft) 88%,var(--card));backdrop-filter:blur(8px);-webkit-backdrop-filter:blur(8px)}
#banner .brow{flex-basis:100%;display:flex;gap:8px;align-items:center;flex-wrap:nowrap;min-width:0}
#banner .btext{flex:1;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
#banner button{flex:none;white-space:nowrap}
#banner .checkline{flex-wrap:nowrap}
@media(max-width:700px){#banner{left:12px;right:12px}}
/* 桌面横幅吸顶占位：滑回顶部时推开标题不遮挡，滚动时仍停在顶栏下 */
@media(min-width:701px){#banner{position:sticky;top:calc(var(--headerH,57px) + 8px);margin:8px 16px 0}}
dialog label{display:block;font-size:13px;color:var(--muted);margin:12px 0 4px}
dialog input,dialog select{width:100%;padding:10px;border:1px solid var(--border);border-radius:10px;font-size:15px;background:var(--input);color:var(--text)}
dialog .row{display:flex;gap:10px;justify-content:flex-end;margin-top:20px}
dialog.detaildlg{padding:16px 20px 14px;width:min(460px,94vw)}
dialog.detaildlg h3{font-size:16px;margin-bottom:8px!important}
dialog.detaildlg label{margin:7px 0 3px;font-size:12px}
dialog.detaildlg input,dialog.detaildlg select,dialog.detaildlg textarea{padding:7px 9px;font-size:14px;border-radius:8px}
dialog.detaildlg textarea{width:100%;border:1px solid var(--border);background:var(--input);color:var(--text);font-family:inherit;line-height:1.45;resize:vertical;min-height:38px}
/* 标题框默认一行，长标题自动长高最多三行内滚，不占地方（Sze 2026-12-22） */
dialog textarea.titlegrow{resize:none;overflow-y:hidden;line-height:1.45;box-sizing:border-box}
dialog textarea.titlegrow::placeholder{font-size:12.5px;color:var(--faint)}
dialog.detaildlg .row{margin-top:12px}
dialog.detaildlg .dinfo{font-size:12.5px;line-height:1.5;color:var(--muted);background:var(--hover);border-radius:9px;padding:5px 10px}
dialog.detaildlg .dinfo .dwarn{color:#b45309}
dialog.detaildlg .dgrid{display:grid;grid-template-columns:1fr 1fr;gap:0 12px}
dialog.detaildlg .srcfold{margin:8px 0 0;padding:5px 10px}
dialog.detaildlg .addstar{margin:8px 0 0;padding:6px 12px;min-height:36px}
dialog.detaildlg #d_archive{flex:none;margin-left:auto}
dialog.detaildlg #d_archive button{width:28px;height:24px;min-height:24px;padding:0;font-size:13px;line-height:1;white-space:nowrap}
dialog.detaildlg .drow{display:flex;gap:8px;align-items:center;padding:1.5px 0}
dialog.detaildlg .drow .dk{flex:none;width:36px;color:var(--faint);font-size:12px}
dialog.detaildlg .drow .dv{flex:1;min-width:0;color:var(--text);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
dialog.detaildlg .drow .dv.dstatus{display:flex;align-items:center;gap:8px;overflow:visible}
dialog.detaildlg .dstatustxt{flex:1;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
dialog.detaildlg #d_archive_body pre{white-space:pre-wrap;max-height:260px;overflow:auto;font-size:13px;line-height:1.7;background:var(--card);padding:10px;border-radius:9px;margin:6px 0}
dialog.detaildlg .drow+.drow{border-top:1px solid color-mix(in srgb,var(--border) 55%,transparent)}
dialog.detaildlg .dmore{margin:10px 0 0;border:1px dashed color-mix(in srgb,var(--border) 80%,transparent);border-radius:9px;padding:6px 10px}
dialog.detaildlg .dmore summary{cursor:pointer;font-size:12.5px;color:var(--muted)}
dialog.detaildlg .dmore[open] summary{color:var(--accent)}
dialog.detaildlg .dquick{display:block}
dialog.detaildlg .dquick .addstar{width:100%;margin:14px 0 2px;min-height:38px}
dialog.detaildlg .dmore{padding:8px 12px 10px}
dialog.detaildlg .dmore[open] summary{margin-bottom:2px}
dialog.detaildlg .diconlabel{display:flex;align-items:center;gap:7px}
dialog.detaildlg .diconlabel img{width:20px;height:20px;flex:none;border-radius:5px;object-fit:contain;background:var(--hover)}
dialog.detaildlg .diconrow{display:flex;gap:8px;align-items:stretch}
dialog.detaildlg .diconrow input{flex:1;min-width:0;height:38px}
dialog.detaildlg .diconrow button{flex:none;height:38px;min-height:38px;padding:0 14px}
dialog.detaildlg .diconhelp{font-size:12.5px;color:var(--muted);margin-top:6px;line-height:1.55}
#ctxmenu{display:none;position:fixed;z-index:50;background:var(--card);border:1px solid var(--border);border-radius:12px;
box-shadow:0 12px 36px rgba(0,0,0,.22);padding:6px;min-width:168px;max-height:calc(100vh - 16px);overflow-y:auto;scrollbar-width:thin}
#ctxmenu div{padding:9px 12px;border-radius:8px;cursor:pointer;font-size:14px}
#ctxmenu div:hover{background:var(--hover)}#ctxmenu .danger{color:var(--danger)}
#toasts{position:fixed;bottom:20px;right:20px;z-index:130;display:flex;flex-direction:column;gap:8px}
#bmDetailPage .bdpedit.copied{color:#15803d;border-color:#22c55e;background:color-mix(in srgb,#22c55e 14%,var(--card))}
.toast{background:var(--bar);color:var(--bar-text);padding:11px 16px;border-radius:11px;font-size:14px;
box-shadow:0 8px 26px rgba(0,0,0,.25);animation:tin .18s ease-out;max-width:86vw}
.toast.err{background:var(--danger);color:#fff}
@keyframes tin{from{opacity:0;transform:translateY(8px)}to{opacity:1}}
kbd{background:var(--hover);border:1px solid var(--border);border-radius:5px;padding:0 5px;font-size:11px}
.sidehead.acc{cursor:pointer;user-select:none;display:flex;align-items:center;gap:4px;padding:4px 2px;border-radius:6px}
.sidehead.acc:hover{background:var(--hover)}
.sidehead .arrow{font-size:10px;color:var(--faint)}
.smartgrid{display:grid;grid-template-columns:1fr 1fr;gap:5px;padding:2px 6px}
.smartgrid .folder.smart{margin:0;padding:7px 6px;font-size:.82rem;text-align:center;white-space:normal;line-height:1.35}
.smartgrid .cnt{font-size:11px}
.cnt{font-size:11px}
.sidehead .synctag{font-size:10px;color:var(--faint);font-weight:400;margin-left:4px}
.folder.smart{border:1px dashed var(--border);background:transparent;margin:2px 6px;border-radius:8px;color:var(--muted)}
.folder.smart.active{background:var(--accent-soft);color:var(--text);border-color:var(--accent)}
.folder.real{font-weight:500}
.folder.inbox{background:transparent;border-color:transparent}
.folder .fname{position:relative}.folder .fdot{position:absolute;left:13px;top:1px;z-index:2;width:7px;height:7px;border-radius:50%;box-shadow:0 0 0 1.5px var(--side)}
:root{--r:12px;--r-sm:8px}
.folder .fic{width:17px;height:17px;font-size:13px;color:var(--folder);opacity:.92}
.folder.real.sub .fic{opacity:.7}
.folder.active .fic,.folder:hover .fic{opacity:1}
.fsvg{width:17px;height:17px;display:block;flex:none}
.mpath{display:inline-flex;align-items:center;gap:4px;min-width:0}
.mpath .fsvg{width:13px;height:13px;color:var(--folder)}
.seghead .fsvg{width:18px;height:18px;color:var(--folder)}
#ctxmenu div{display:flex;align-items:center;gap:8px}
#ctxmenu .fsvg{width:16px;height:16px;color:var(--folder)}
.emojipick span{display:inline-flex;align-items:center;justify-content:center;min-width:38px;min-height:38px}
.emojipick .fsvg{width:24px;height:24px;color:var(--folder)}
#menubtn .fsvg{width:19px;height:19px;color:var(--folder)}
#bottomnav .fsvg{width:20px;height:20px}
#pagehead h2 .fsvg{display:inline-block;vertical-align:-3px;width:22px;height:22px;color:var(--folder);margin-right:4px}
.item,.dashcard,.dupgroup{border-radius:var(--r)}
select,button,header input[type=search]{border-radius:9px}
.chip{box-shadow:none;padding:5px 12px}
.dashcard{padding:13px 14px}.dashcard h4{font-size:.93rem;font-weight:650}
.item a{font-weight:550}.seghead{font-size:.97rem}
.toolbar select{min-height:34px;padding:5px 9px;font-size:.87rem}
.sidefoot button{border-radius:9px}
.fchips{display:inline-flex;gap:4px;flex-wrap:wrap}
.fchips button{min-height:30px;padding:4px 12px;border-radius:99px;font-size:.85rem;color:var(--muted);display:inline-flex;align-items:center;gap:6px}
.fchips button::before{content:'';width:7px;height:7px;border-radius:99px;background:var(--faint);flex:none}
.fchips button[data-v=all]::before{background:var(--accent)}
.fchips button[data-v=level]::before{background:#d97706}
.fchips button[data-v=ok]::before{background:var(--st-ok)}
.fchips button[data-v=bad]::before{background:var(--st-bad)}
.fchips button[data-v=dead]::before{background:var(--st-dead)}
.fchips button[data-v=blocked]::before{background:var(--st-blocked)}
.fchips button[data-v=dup]::before{background:var(--st-dup)}
.fchips button.on{background:var(--accent-soft);border-color:var(--accent);color:var(--accent);font-weight:650}
.sortchips{display:inline-flex;gap:4px;flex-wrap:wrap;align-items:center}
.sortchips .sl{font-size:.85rem;color:var(--muted);white-space:nowrap}
.sortchips button{min-height:30px;padding:4px 11px;border-radius:99px;font-size:.85rem;color:var(--muted)}
.sortchips button.on{background:var(--accent-soft);border-color:var(--accent);color:var(--accent);font-weight:650}
.sortchips button .arr{font-size:11px;margin-left:2px}
.fchips button[data-v=ok].on{background:var(--st-ok-bg);border-color:var(--st-ok);color:var(--st-ok-fg)}
.fchips button[data-v=bad].on{background:var(--st-bad-bg);border-color:var(--st-bad);color:var(--st-bad-fg)}
.fchips button[data-v=dead].on{background:var(--st-dead-bg);border-color:var(--st-dead);color:var(--st-dead-fg)}
.fchips button[data-v=blocked].on{background:var(--st-blocked-bg);border-color:var(--st-blocked);color:var(--st-blocked-fg)}
.fchips button[data-v=dup].on{background:var(--st-dup-bg);border-color:var(--st-dup);color:var(--st-dup-fg)}
.toolbar select{appearance:none;-webkit-appearance:none;padding-right:28px;background-image:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='10' height='6'%3E%3Cpath d='M1 1l4 4 4-4' stroke='%23888' fill='none' stroke-width='1.5'/%3E%3C/svg%3E");background-repeat:no-repeat;background-position:right 10px center}
.overview{font-size:.85rem;color:var(--muted);white-space:nowrap}.overview b{color:var(--text);font-variant-numeric:tabular-nums}
.overview a{cursor:pointer;color:var(--muted);text-decoration:none}
.overview .ov-bad,.overview .ov-bad b{color:var(--st-bad-fg)}
.overview .ov-dead,.overview .ov-dead b{color:var(--st-dead-fg)}
.overview .ov-dup,.overview .ov-dup b{color:var(--st-dup-fg)}
.overview .ov-ok,.overview .ov-ok b{color:var(--st-ok-fg)}
.overview a:hover{text-decoration:underline}
.stickyrow{display:flex;gap:6px;padding:6px 2px;border-bottom:1px dashed var(--border);font-size:.92rem;align-items:flex-start}
.stickyops{flex:none;display:inline-flex;gap:7px}.stickyops a{cursor:pointer;opacity:.55;font-size:13px}.stickyops a:hover{opacity:1}
.calgrid{display:grid;grid-template-columns:repeat(7,1fr);gap:2px;text-align:center}
.calhead{font-size:11px;color:var(--faint);padding:2px 0}
.calcell{display:flex;flex-direction:column;padding:3px 0;border-radius:7px;font-size:13px}
.calcell small{font-size:10px;color:var(--faint)}
.calcell.today{background:var(--accent-soft);color:var(--accent)}
.dashcard.wide{grid-column:1/-1}
.dashcard.expanded{height:auto}
.dashcard.expanded .modlist{max-height:372px;overflow-y:auto;scrollbar-width:thin;padding-right:4px}
.dashcard.expanded .iconwall{max-height:372px;overflow-y:auto;scrollbar-width:thin;padding-right:4px}
.dashcard.expanded .domchips{max-height:372px;overflow-y:auto;scrollbar-width:thin}
.dashcard.expanded .rankrow{max-width:720px}
.dashcard.expanded[data-mod=stickies],.dashcard.expanded[data-mod=weather_today],.dashcard.expanded[data-mod=weather_forecast],.dashcard.expanded[data-mod=calendar]{max-height:460px;overflow-y:auto;scrollbar-width:thin}
.dashcard[data-mod=weather_today],.dashcard[data-mod=weather_forecast]{height:auto;align-self:start}
.dashcard[data-mod=weather_forecast] .wxday{padding:4px 2px}
.dashcard[data-mod=weather_today] .wx-hero{margin-bottom:2px}
.dashcard[data-mod=weather_today] .wx-src,.dashcard[data-mod=weather_forecast] .wx-src{margin-top:4px}
.wxwarn{background:#fef3c7;color:#92400e;border-radius:8px;padding:6px 9px;font-size:12.5px!important;white-space:normal!important;line-height:1.5;margin-bottom:8px}
.wxwarn a{color:inherit;text-decoration:none}.wxwarn a:hover{text-decoration:underline}
.wxresult{display:flex;justify-content:space-between;gap:10px;width:100%;text-align:left;margin-top:6px;padding:10px 12px;border-radius:10px}
.wxresult small{color:var(--muted)}
.csel{position:relative;display:inline-block;vertical-align:middle}
dialog .csel,.viewcard .csel,td .csel{display:block;width:100%}
.csel>select{display:none!important}
.csel-btn{width:100%;display:flex;align-items:center;gap:8px;justify-content:space-between;text-align:left;background:var(--input);padding:10px;font-size:15px}
.toolbar .csel-btn{background:var(--card);min-height:34px;padding:5px 9px;font-size:.87rem}
td .csel-btn{padding:6px 8px;font-size:13.5px;min-height:34px}
.csel-label{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.csel-caret{flex:none;color:var(--faint);font-size:11px;transition:transform .15s}
.csel.open .csel-caret{transform:rotate(180deg)}
.csel.open .csel-btn{border-color:var(--accent)}
.csel-btn:disabled{opacity:.5;cursor:not-allowed}
.csel-menu{position:absolute;top:calc(100% + 6px);left:0;min-width:100%;width:max-content;max-width:min(360px,86vw);max-height:264px;overflow-y:auto;background:var(--card);border:1px solid var(--border);border-radius:12px;box-shadow:0 12px 36px rgba(0,0,0,.22);padding:6px;z-index:200;display:none;scrollbar-width:thin}
.csel.up .csel-menu{top:auto;bottom:calc(100% + 6px)}
.hotselwrap .csel-menu{left:auto;right:0}
.dashcard{overflow:visible}
.csel.open .csel-menu{display:block}
.csel-opt{padding:8px 10px;border-radius:8px;cursor:pointer;font-size:14px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;color:var(--text)}
.csel-opt:hover,.csel-opt.hl{background:var(--hover)}
.csel-opt.on{background:var(--accent-soft);color:var(--accent);font-weight:600}
dialog textarea{width:100%;padding:10px;border:1px solid var(--border);border-radius:10px;font-size:15px;background:var(--input);color:var(--text);font-family:inherit;resize:vertical;box-sizing:border-box}
input[type=checkbox]{accent-color:var(--accent)}
input[type=date]{color-scheme:inherit}
input[type=file]::file-selector-button{border:1px solid var(--border);border-radius:8px;background:var(--accent-soft);color:var(--accent);padding:6px 12px;margin-right:10px;cursor:pointer;font-family:inherit;font-weight:600}
#cfm{width:min(400px,92vw)}#cfmBody{font-size:14.5px;line-height:1.7;color:var(--text);white-space:pre-line;margin-top:10px}
#cfmBody .cfm-sub{font-size:12.5px;color:var(--muted);margin-top:6px;line-height:1.6}
[data-theme=dark] .wxwarn,[data-theme=forest] .wxwarn{background:#451a03;color:#fcd34d}
.wxhour{display:flex;gap:6px;overflow-x:auto;padding:4px 0 8px;scrollbar-width:thin}
.wxhour span{flex:none;text-align:center;background:var(--hover);border-radius:9px;padding:6px 8px;font-size:12px;line-height:1.5;min-width:52px}
.wxhour b{display:block;font-size:13px}
.dashcard[data-mod=calendar]{background:radial-gradient(120% 90% at 50% 0%,rgba(185,28,28,.06),transparent 55%),linear-gradient(160deg,#fffaf0,#fdf3dc 55%,#faecd2);border-color:#e3cf9f;box-shadow:inset 0 0 0 1px rgba(255,255,255,.6),inset 0 3px 0 -1px rgba(180,83,9,.35),var(--shadow)}
.dashcard[data-mod=calendar] h4{color:#991b1b;letter-spacing:.02em}
.hl-date{font-size:1.02rem;font-weight:650;color:#57534e}
.hl-lunar{font-size:1.3rem;font-weight:800;margin:2px 0;color:#991b1b;letter-spacing:.06em}
.dashcard[data-mod=calendar] .hl-meta{color:#78716c}.dashcard[data-mod=calendar] .hl-meta b{color:#44403c}
.dashcard[data-mod=calendar] .calcell.today{background:#fee2e2;color:#991b1b}
.dashcard[data-mod=calendar] .calcell.sel{outline-color:#b45309;background:rgba(245,158,11,.14)}
[data-theme=sepia] .dashcard[data-mod=calendar]{background:radial-gradient(120% 90% at 50% 0%,rgba(185,28,28,.08),transparent 55%),linear-gradient(160deg,#fdf6e0,#f7ead0 55%,#f1dfba);border-color:#d6bd85}
[data-theme=dark] .dashcard[data-mod=calendar],[data-theme=forest] .dashcard[data-mod=calendar]{background:radial-gradient(120% 90% at 50% 0%,rgba(248,113,113,.10),transparent 55%),linear-gradient(160deg,#2b2118,#241a14 55%,#1f1611);border-color:#6b4f2a;box-shadow:inset 0 3px 0 -1px rgba(217,119,6,.45),var(--shadow)}
[data-theme=dark] .dashcard[data-mod=calendar] h4,[data-theme=forest] .dashcard[data-mod=calendar] h4{color:#fca5a5}
[data-theme=dark] .hl-date,[data-theme=forest] .hl-date{color:#d6c7b2}
[data-theme=dark] .hl-lunar,[data-theme=forest] .hl-lunar{color:#f87171}
[data-theme=dark] .dashcard[data-mod=calendar] .hl-meta,[data-theme=forest] .dashcard[data-mod=calendar] .hl-meta{color:#b8a88f}
[data-theme=dark] .dashcard[data-mod=calendar] .hl-meta b,[data-theme=forest] .dashcard[data-mod=calendar] .hl-meta b{color:#e7dcc8}
[data-theme=dark] .dashcard[data-mod=calendar] .calcell.today,[data-theme=forest] .dashcard[data-mod=calendar] .calcell.today{background:#450a0a;color:#fca5a5}
.hl-yi,.hl-ji{display:flex;gap:7px;align-items:flex-start;white-space:normal!important;line-height:1.55;margin:6px 0}
.hl-tag{flex:none;font-weight:800;border-radius:6px;padding:0 7px;font-size:12px;line-height:20px}
.hl-yi .hl-tag{background:#dcfce7;color:#15803d}.hl-ji .hl-tag{background:#fee2e2;color:#b91c1c}
/* 天气（借鉴苹果天气：大细温度/逐时横滑/温度胶囊条） */
.wx-top{display:flex;align-items:center;gap:16px;white-space:normal}
.wx-temp{font-size:3.1rem;font-weight:200;line-height:1;letter-spacing:-.02em;font-variant-numeric:tabular-nums}
.wx-cond{min-width:0;flex:1}
.wx-cond b{font-size:1.02rem;font-weight:650}
.wx-range{color:var(--muted);font-size:.88rem;margin-top:2px}
.wx-detail{color:var(--muted);font-size:.83rem;margin-top:5px;line-height:1.55}
.wx-loc{display:flex;justify-content:space-between;gap:8px;color:var(--muted);font-size:.8rem;margin-bottom:2px;white-space:normal}
.wx-loc a{cursor:pointer;color:var(--accent);text-decoration:none}
.wx-src{color:var(--faint);font-size:11px;margin-top:8px;white-space:normal}
.dashcard .wx-temp{font-size:3.1rem;margin:0;white-space:nowrap;overflow:visible}
.dashcard .wx-top,.dashcard .wx-cond,.dashcard .wx-loc,.dashcard .wx-src{white-space:normal;overflow:visible;text-overflow:clip}
.dashcard .wx-cond div{white-space:normal;overflow:visible;text-overflow:clip;margin:2px 0}
.dashcard .hl-chong,.dashcard .hl-detail,.dashcard .hl-core,.dashcard .hl-src{white-space:normal;overflow:visible;text-overflow:clip}
.dashcard .stickycard div{white-space:normal;overflow:visible;text-overflow:clip}
.dashcard .wxhour .wh{margin:0;white-space:normal;overflow:visible}
.dashcard .wxday{white-space:nowrap;overflow:visible}
.wxhour{display:flex;gap:2px;overflow-x:auto;padding:10px 2px 8px;scrollbar-width:none;cursor:grab;scroll-snap-type:x proximity;-webkit-overflow-scrolling:touch}
.wxhour::-webkit-scrollbar{display:none}
.wxhour.dragging{cursor:grabbing;scroll-snap-type:none}
.wxhour .wh{flex:0 0 54px;scroll-snap-align:start;text-align:center;padding:7px 0 6px;border-radius:12px;font-size:11.5px;color:var(--muted);line-height:1.45;user-select:none}
.wxhour .wh:hover{background:var(--hover)}
.wxhour .wh .ic{font-size:17px;line-height:1.5}
.wxhour .wh b{display:block;font-size:14px;color:var(--text);font-weight:650}
.wxhour .wh .pp{color:#38bdf8;font-size:11px}
.wxday{display:flex;align-items:center;gap:9px;padding:6px 2px;border-top:1px solid var(--border);font-size:.9rem;white-space:nowrap}
.wxday .wd{flex:0 0 52px;font-weight:600}
.wxday .wi{flex:0 0 26px;text-align:center}
.wxday .wp{flex:0 0 44px;color:#38bdf8;font-size:11.5px}
.wxday .wl,.wxday .wh2{flex:0 0 34px;text-align:right;color:var(--muted);font-variant-numeric:tabular-nums}
.wxday .wh2{color:var(--text);font-weight:650}
.wxbar{flex:1;height:6px;border-radius:99px;background:var(--hover);position:relative;min-width:40px}
.wxbar i{position:absolute;top:0;bottom:0;border-radius:99px;background:linear-gradient(90deg,#22d3ee,#a3e635,#facc15,#fb923c)}
/* 老黄历精简层级 */
.hl-core{text-align:center;white-space:normal}
.hl-yiji{display:grid;grid-template-columns:1fr;gap:6px;margin:10px 0 4px} /* 宜/忌各自整行流式排布，数量悬殊不拉长不留大片空白 */
.hl-yiji .hl-yi,.hl-yiji .hl-ji{margin:0;padding:8px 10px;border-radius:10px;background:rgba(22,163,74,.07)}
.hl-yiji .hl-ji{background:rgba(220,38,38,.06)}
.hl-tag{border-radius:99px!important;width:22px;height:22px;line-height:22px!important;text-align:center;padding:0!important}
.hl-chong{text-align:center;color:var(--muted);font-size:.86rem;margin-top:7px;white-space:normal}
.hl-chong b{color:var(--text)}
.hl-detail{margin-top:10px;padding-top:9px;border-top:1px dashed var(--border);color:var(--muted);font-size:.85rem;line-height:1.75;white-space:normal}
.hl-src{color:var(--faint);font-size:11px;margin-top:8px;text-align:center}
/* 天气/黄历二版：渐变hero+chips / 大日期+药丸宜忌 */
.wx-hero{border-radius:16px;padding:9px 13px 9px;color:#fff;background:linear-gradient(135deg,#3b82c4,#5aa7d6 55%,#8fc3e4);box-shadow:0 6px 18px rgba(59,130,196,.28);margin-bottom:4px}
[data-theme=dark] .wx-hero,[data-theme=forest] .wx-hero{background:linear-gradient(135deg,#1e3a5f,#2c5f8a 60%,#3d7cae)}
.wx-hero .wx-loc{color:rgba(255,255,255,.88);margin-bottom:4px;flex-wrap:nowrap}
.wx-hero .wx-loc>span:first-child{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.wx-hero .wx-loc>span:last-child{flex:none;white-space:nowrap}
.wx-hero .wx-loc a{color:#fff;text-decoration:underline;text-underline-offset:2px}
.wx-hero .wx-temp{font-size:2.75rem;color:#fff;text-shadow:0 2px 10px rgba(0,0,0,.15)}
.wx-hero .wx-cond b{font-size:1.15rem;color:#fff}
.wx-hero .wx-range{color:rgba(255,255,255,.9)}
.wx-chips{display:flex;flex-wrap:wrap;gap:5px;margin-top:8px}
.wx-chip{background:rgba(255,255,255,.22);backdrop-filter:blur(4px);border-radius:99px;padding:2px 8px;font-size:.75rem;color:#fff;white-space:nowrap}
.wxhour{background:var(--hover);border-radius:14px;padding:8px 6px;margin-top:8px}
.wxhour .wh{flex:0 0 calc((100% - 10px)/6)}
.wxhour .wh:hover{background:var(--card)}
.wxbar i{min-width:14px}
.hl-core{display:flex;gap:14px;align-items:center;text-align:left;padding:4px 2px 2px}
.hl-big{flex:none;text-align:center;background:linear-gradient(160deg,#b91c1c,#dc2626);color:#fff;border-radius:14px;padding:9px 11px 7px;max-width:104px;box-shadow:0 6px 16px rgba(185,28,28,.3)}
.hl-daynum{font-size:2.2rem;font-weight:750;line-height:1;font-variant-numeric:tabular-nums}
.hl-bigsub{font-size:.7rem;opacity:.92;margin-top:4px;line-height:1.45}
.hl-right{min-width:0;flex:1}
.hl-lunar{font-size:1.18rem;font-weight:750;color:#b91c1c}
[data-theme=dark] .hl-lunar,[data-theme=forest] .hl-lunar{color:#fca5a5}
.hl-zodiac{font-size:.78rem;font-weight:500;color:var(--muted)}
.hl-meta{color:var(--muted);font-size:.85rem;line-height:1.65;margin-top:3px}
.hl-pills{display:flex;flex-wrap:wrap;gap:5px}
.hl-pills i{font-style:normal;background:var(--card);border:1px solid var(--border);border-radius:99px;padding:1px 9px;font-size:.85rem;line-height:1.6}
.hl-yiji .hl-yi,.hl-yiji .hl-ji{align-items:center;border-radius:12px}
.hl-chong{text-align:left;background:var(--hover);border-radius:10px;padding:7px 11px}
.dashcard .hl-bigsub,.dashcard .hl-meta,.dashcard .hl-lunar{white-space:normal;overflow:visible;text-overflow:clip}
@media(max-width:520px){.hl-core{gap:10px}.hl-daynum{font-size:2rem}.wx-hero .wx-temp{font-size:3rem}}
/* 天气/黄历紧凑：默认高度自适应不内滚，展开随内容增高 */
.dashcard[data-mod=weather_today],.dashcard[data-mod=weather_forecast],.dashcard[data-mod=calendar]{height:auto;align-self:start;padding:10px 12px;overflow:visible}
.dashcard[data-mod=weather_today] h4,.dashcard[data-mod=weather_forecast] h4,.dashcard[data-mod=calendar] h4{margin-bottom:5px}
.dashcard.expanded[data-mod=weather_forecast],.dashcard.expanded[data-mod=calendar]{max-height:460px;overflow-y:auto;scrollbar-width:thin}
.wx-hero{padding:7px 11px;border-radius:13px}
.wx-hero .wx-temp{font-size:2.25rem}
.wx-hero .wx-cond b{font-size:1rem}
.wx-chips{margin-top:5px;gap:4px}.wx-chip{padding:1px 7px;font-size:.72rem}
.wxhour{padding:5px 4px;margin-top:6px}.wxhour .wh{padding:4px 0 3px}
.wxday{padding:3px 2px;font-size:.86rem}
.wx-src{margin-top:4px}
.hl-core{gap:10px;padding:2px 0 0}
.hl-big{padding:6px 9px 5px;border-radius:11px}
.hl-daynum{font-size:1.8rem}
.hl-lunar{font-size:1.05rem}
.hl-meta{font-size:.8rem;line-height:1.5}
.hl-yiji{gap:6px;margin:6px 0 2px}
.hl-yiji .hl-yi,.hl-yiji .hl-ji{padding:5px 8px}
.hl-chong{padding:5px 9px;margin-top:5px;font-size:.82rem}
.hl-detail{margin-top:6px;padding-top:6px;line-height:1.6}
.hl-src{margin-top:5px}
.dashcard .hl-bigsub{white-space:nowrap;font-size:.68rem}
.hl-chong .seg{white-space:nowrap}
/* 黄历展开：卡高加一行多冗余（桌面468/手机488，底部来源行完整露出），整个正文只留一个滚动区（宜忌/详情不再各自滚动） */
.dashcard.expanded[data-mod=calendar]{max-height:468px;overflow:hidden;padding-top:8px;padding-bottom:8px}
.dashcard.expanded[data-mod=calendar] h4{margin-bottom:3px}
@media(max-width:760px){.dashcard.expanded[data-mod=calendar]{max-height:488px}}
.dashcard.expanded[data-mod=calendar] .hl-wrap{flex:1;min-height:0;display:block;overflow-y:auto;overscroll-behavior:contain;scrollbar-width:thin;touch-action:pan-y;padding-right:2px}
.dashcard.expanded[data-mod=calendar] .hl-yiji{grid-template-rows:max-content max-content;align-content:start;overflow:visible}
.dashcard.expanded[data-mod=calendar] .hl-detail{max-height:none;overflow:visible}
.dashcard.expanded[data-mod=calendar] .hl-core{gap:9px;padding:0}
.dashcard.expanded[data-mod=calendar] .hl-big{padding:5px 8px 4px}
.dashcard.expanded[data-mod=calendar] .hl-daynum{font-size:1.6rem}
.dashcard.expanded[data-mod=calendar] .hl-meta{line-height:1.42}
/* 星球模式：黄历/天气融入星空（普通模式不变） */
html[data-planet] .dashcard[data-mod=calendar]{background:radial-gradient(120% 90% at 50% 0%,rgba(248,113,113,.12),transparent 55%),linear-gradient(160deg,rgba(49,46,105,.66),rgba(38,42,96,.58) 55%,rgba(52,36,92,.60));border-color:rgba(167,139,250,.38);box-shadow:inset 0 3px 0 -1px rgba(248,113,113,.35),var(--shadow)}
html[data-planet] .dashcard[data-mod=calendar] h4{color:#fca5a5}
html[data-planet] .hl-date{color:#c7d2fe}
html[data-planet] .hl-lunar{color:#fca5a5}
html[data-planet] .dashcard[data-mod=calendar] .hl-meta{color:#a5b4fc}
html[data-planet] .dashcard[data-mod=calendar] .hl-meta b{color:#e0e7ff}
html[data-planet] .hl-big{background:linear-gradient(160deg,#7f1d1d,#991b1b);box-shadow:0 6px 16px rgba(127,29,29,.45)}
html[data-planet] .hl-yiji .hl-yi{background:rgba(34,197,94,.13)}
html[data-planet] .hl-yiji .hl-ji{background:rgba(239,68,68,.13)}
html[data-planet] .hl-yi .hl-tag{background:rgba(34,197,94,.28);color:#86efac}
html[data-planet] .hl-ji .hl-tag{background:rgba(239,68,68,.28);color:#fca5a5}
html[data-planet] .hl-pills i{background:rgba(30,36,88,.55);border-color:rgba(151,164,255,.28);color:#e0e7ff}
html[data-planet] .hl-chong{background:rgba(30,36,88,.45)}
html[data-planet] .dashcard[data-mod=calendar] .calcell.today{background:rgba(153,27,27,.55);color:#fecaca}
html[data-planet] .wx-hero{background:linear-gradient(135deg,#1e3a5f,#274b7a 55%,#35507e);box-shadow:0 6px 18px rgba(15,23,64,.5)}
html[data-planet] .wxwarn{background:rgba(69,26,3,.72);color:#fcd34d}
.dashcard.expanded[data-mod=calendar] .hl-yiji{margin:4px 0 0;gap:4px}
.dashcard.expanded[data-mod=calendar] .hl-yiji .hl-yi,.dashcard.expanded[data-mod=calendar] .hl-yiji .hl-ji{padding:3px 7px}
.dashcard.expanded[data-mod=calendar] .hl-pills{gap:4px}
.dashcard.expanded[data-mod=calendar] .hl-pills i{padding:0 7px;font-size:.8rem;line-height:1.5}
.dashcard.expanded[data-mod=calendar] .hl-chong{margin-top:3px;padding:3px 8px;line-height:1.42}
.dashcard.expanded[data-mod=calendar] .hl-detail{margin-top:4px;padding-top:4px;line-height:1.45;font-size:.82rem}
.dashcard.expanded[data-mod=calendar] .hl-src{margin-top:3px}
/* 天气大卡横向充实：hero 拉开、chips 均布、逐时条填满；老黄历小卡紧凑、展开占大卡 */
.dashcard.size-lg[data-mod=weather_today] .wx-hero{padding:10px 16px}
.dashcard.size-lg[data-mod=weather_today] .wx-top{gap:22px}
.dashcard.size-lg[data-mod=weather_today] .wx-temp{font-size:2.9rem}
.dashcard.size-lg[data-mod=weather_today] .wx-chips{justify-content:space-between;gap:6px}
.dashcard.size-lg[data-mod=weather_today] .wx-chip{flex:1;text-align:center;padding:3px 6px}
.dashcard.size-lg[data-mod=weather_today] .wxhour .wh{flex:1 0 54px}
.dashcard.size-sm[data-mod=calendar]{padding:9px 11px}
.dashcard.size-sm[data-mod=calendar] .hl-daynum{font-size:1.55rem}
.dashcard.size-sm[data-mod=calendar] .hl-lunar{font-size:.98rem}
.dashcard.size-sm[data-mod=calendar] .hl-meta{font-size:.76rem}
.dashcard.size-sm[data-mod=calendar] .hl-pills i{padding:0 7px;font-size:.8rem}
/* 展开不改变列宽：黄历留在原档位列宽内 */
/* 成熟卡片范式：天气左 hero 主数 + 右指标格 + 下逐时条；黄历小卡左日期右宜忌，展开双列详情 */
.wx-metrics{display:none}
.dashcard.size-lg[data-mod=weather_today] .wx-chips{display:none}
.dashcard.size-lg[data-mod=weather_today] .wx-metrics{display:grid;grid-template-columns:repeat(3,1fr);gap:6px;flex:1;min-width:280px}
.wx-metric{background:rgba(255,255,255,.18);border-radius:10px;padding:5px 9px;color:#fff}
.wx-metric small{display:block;font-size:.68rem;opacity:.85}
.wx-metric b{font-size:.92rem;font-weight:650;white-space:nowrap}
.dashcard.size-lg[data-mod=weather_today] .wx-cond{flex:none;min-width:150px}
.hl-wrap{display:block}
.dashcard.size-sm[data-mod=calendar]:not(.expanded) .hl-wrap{display:grid;grid-template-columns:1.15fr 1fr;gap:6px 12px;align-items:start}
.dashcard.size-sm[data-mod=calendar]:not(.expanded) .hl-yiji{grid-template-columns:1fr;margin:0}
.dashcard.size-sm[data-mod=calendar]:not(.expanded) .hl-chong,.dashcard.size-sm[data-mod=calendar]:not(.expanded) .hl-src{grid-column:1/-1}
.dashcard.expanded.size-lg[data-mod=calendar] .hl-detail{display:grid;grid-template-columns:1fr 1fr;gap:2px 18px}
.dashcard.expanded.size-sm[data-mod=calendar] .hl-detail{display:block}
@media(max-width:760px){.dashcard.size-lg[data-mod=weather_today] .wx-metrics{grid-template-columns:repeat(2,1fr);min-width:0}
.dashcard.size-sm[data-mod=calendar]:not(.expanded) .hl-wrap{grid-template-columns:1fr}
.dashcard.expanded[data-mod=calendar] .hl-detail{grid-template-columns:1fr}}

/* 月历事项 + 天气建议 + 排行等宽 */
.dashcard[data-mod=monthcal]{height:auto;align-self:start;padding:10px 12px}
.calcell{position:relative}
.calcell .evdot{position:absolute;top:2px;right:4px;width:6px;height:6px;border-radius:50%;background:#dc2626}
.calcell.hasev b{display:inline-flex;align-items:center;justify-content:center;min-width:24px;height:24px;border:1.8px solid #dc2626;border-radius:50%;margin:0 auto;padding:0 2px}
.calcell.hasev.doneev b{border-color:var(--faint);color:var(--faint)}
.cal-evlist{margin-top:8px;border-top:1px dashed var(--border);padding-top:7px}
.cal-ev{display:flex;gap:7px;align-items:flex-start;padding:5px 2px;font-size:.9rem}
.cal-ev .t{flex:1;min-width:0;white-space:normal;word-break:break-word}
.cal-ev.done .t{color:var(--faint);text-decoration:line-through}
.cal-ev button{flex:none;min-height:26px;padding:1px 8px;font-size:.8rem}
.cal-add{width:100%;margin-top:7px;border-style:dashed}
.wx-advice{display:grid;grid-template-columns:1fr 1fr;gap:7px;margin-top:8px}
.wx-advice>div{background:var(--hover);border-radius:11px;padding:7px 10px;font-size:.86rem;line-height:1.55;white-space:normal}
.wx-advice b{display:block;font-size:.78rem;color:var(--muted);margin-bottom:1px}
.wx-precip{margin-top:8px;background:var(--hover);border-radius:11px;padding:7px 10px}
.wx-precip .ph{display:flex;justify-content:space-between;font-size:.82rem;color:var(--muted);margin-bottom:5px}
.wx-precip .bars{display:flex;align-items:flex-end;gap:3px;height:38px}
.wx-precip .bar{flex:1;min-width:0;display:flex;flex-direction:column;align-items:center;justify-content:flex-end;height:100%}
.wx-precip .bar i{display:block;width:100%;max-width:22px;background:linear-gradient(180deg,#38bdf8,#2563eb);border-radius:3px 3px 0 0;min-height:2px}
.wx-precip .bar small{font-size:9.5px;color:var(--faint);margin-top:2px}
@media(max-width:520px){.wx-advice{grid-template-columns:1fr}}
.rankrow{width:100%;box-sizing:border-box}
.rankrow .rankbar{pointer-events:none}
.rankcnt{width:52px;text-align:right}
.dashcard.expanded .rankrow{max-width:none}

/* 小卡适配：天气/黄历不溢出不截断、换行自然 */
.dashcard.size-sm[data-mod=calendar]:not(.expanded) .hl-wrap{display:block}
.dashcard.size-sm[data-mod=calendar] .hl-core{display:flex;gap:11px;align-items:center}
.dashcard.size-sm[data-mod=calendar] .hl-big{flex:none;max-width:92px}
.dashcard.size-sm[data-mod=calendar] .hl-right{flex:1;min-width:0}
.dashcard.size-sm[data-mod=calendar] .hl-lunar{white-space:normal;line-height:1.35}
.dashcard.size-sm[data-mod=calendar] .hl-meta{white-space:normal;line-height:1.55;word-break:break-word}
.dashcard.size-sm[data-mod=calendar]:not(.expanded) .hl-yiji{display:grid;grid-template-columns:1fr;gap:6px;margin-top:8px}
.dashcard.size-sm[data-mod=calendar] .hl-yi,.dashcard.size-sm[data-mod=calendar] .hl-ji{display:flex;gap:6px;align-items:flex-start;min-width:0}
.dashcard.size-sm[data-mod=calendar] .hl-pills{min-width:0}
.dashcard.size-sm[data-mod=calendar] .hl-chong{white-space:normal;line-height:1.55}
.dashcard.size-sm[data-mod=weather_today] .wx-hero{padding:9px 11px}
.dashcard.size-sm[data-mod=weather_today] .wx-loc{flex-wrap:wrap}
.dashcard.size-sm[data-mod=weather_today] .wx-hero .wx-loc>span:first-child{white-space:normal;overflow:visible;text-overflow:clip}
.dashcard.size-sm[data-mod=weather_today] .wx-top{gap:11px;flex-wrap:wrap}
.dashcard.size-sm[data-mod=weather_today] .wx-temp{font-size:2.1rem;flex:none}
.dashcard.size-sm[data-mod=weather_today] .wx-cond{flex:1;min-width:130px}
.dashcard.size-sm[data-mod=weather_today] .wx-cond b{white-space:normal}
.dashcard.size-sm[data-mod=weather_today] .wx-range{white-space:normal;line-height:1.5}
.dashcard.size-sm[data-mod=weather_today] .wx-chips{flex-wrap:wrap}
.dashcard.size-sm[data-mod=weather_today] .wx-chip{white-space:normal;max-width:100%;box-sizing:border-box}
.dashcard.size-sm[data-mod=weather_today] .wxhour{overflow-x:auto}
.dashcard[data-mod=weather_today],.dashcard[data-mod=calendar]{min-width:0;overflow:hidden}
/* 便签（借鉴 Keep：彩色卡片/置顶/悬停操作） */
.stickynew{display:flex;gap:6px;margin-bottom:9px}
.stickynew input{flex:1;padding:9px 12px;border:1px solid var(--border);border-radius:12px;background:var(--input);color:var(--text);box-shadow:var(--shadow);min-width:0}
.stickycard{--sc:var(--accent);position:relative;border:1px solid var(--border);border-left:3.5px solid var(--sc);
background:color-mix(in srgb,var(--sc) 9%,var(--card));border-radius:10px;padding:7px 10px;margin-bottom:6px;white-space:normal;display:flex;align-items:flex-start;gap:8px;height:auto;min-height:0}
.stickycard .st-t{font-weight:650;line-height:1.4;word-break:break-word;margin:0}
.stickycard.pinned{padding-left:27px}
.stickycard .st-b{white-space:pre-wrap;word-break:break-word;line-height:1.55;font-size:.93rem;margin-top:2px}
.stickycard .st-main{flex:1;min-width:0}
.stickycard .st-time{flex:none;margin-left:auto;margin-top:3px;color:var(--faint);font-size:10px;font-weight:400;white-space:nowrap;opacity:.62}

.stickycard .stickyops{position:absolute;right:8px;top:5px;background:color-mix(in srgb,var(--card) 88%,transparent);border-radius:8px;padding:1px 5px}
.stickycard .stickyops{opacity:0;transition:opacity .15s}
.stickycard:hover .stickyops{opacity:1}
@media(hover:none){.stickycard .stickyops{opacity:.75}.stickycard .st-time{margin-right:122px}}
.stickycard .pinmark{position:absolute;left:7px;top:7px;font-size:11px;line-height:1}
/* 首页模块悬浮按钮淡化 */
#homeModBtn{opacity:.38;transition:opacity .2s ease,transform .2s ease}
#homeModBtn:hover,#homeModBtn:focus-visible{opacity:1}

/* 全模块大小档位定版：每档单独适配内容，不拉伸不留大空白 */
.dashcard{height:auto;align-self:start}
.dashcard.size-sm[data-mod=frequent] .iconwall,.dashcard[data-mod=frequent] .iconwall{grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}
.dashcard[data-mod=frequent] .iconwall a{padding:8px 8px;min-height:42px;min-width:0}
.freqph{min-height:42px;border-radius:9px;visibility:hidden}
.freqempty{position:relative}.freqempty .cnt{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;text-align:center;padding:16px}
@media(min-width:761px){.dashcard.size-lg[data-mod=frequent] .iconwall{grid-template-columns:repeat(3,minmax(0,1fr))}}
.dashcard.size-lg .modlist{display:grid;grid-template-columns:1fr 1fr;column-gap:20px}
.dashcard.size-lg[data-mod=ranking] .modlist{grid-template-columns:1fr 1fr}
.dashcard.size-lg[data-mod=todo] .dashrow{display:inline-flex;width:calc(50% - 12px);box-sizing:border-box;vertical-align:top;margin-right:8px}
.dashcard.size-lg[data-mod=stickies]{display:grid;grid-template-columns:1fr 1fr;gap:8px;align-content:start}
.dashcard.size-lg[data-mod=stickies] h4,.dashcard.size-lg[data-mod=stickies] .stickynew{grid-column:1/-1}
.dashcard.size-lg[data-mod=stickies] .stickycard{margin-bottom:0}
.dashcard.size-lg[data-mod=monthcal]{display:grid;grid-template-columns:1.15fr 1fr;gap:4px 18px;align-content:start}
.dashcard.size-lg[data-mod=monthcal] h4,.dashcard.size-lg[data-mod=monthcal]>div:first-of-type{grid-column:1/-1}
.dashcard.size-lg[data-mod=monthcal] .cal-evlist{margin-top:0;border-top:0;border-left:1px dashed var(--border);padding:0 0 0 14px}
.dashcard.size-lg[data-mod=calendar]:not(.expanded) .hl-wrap{display:grid;grid-template-columns:1.1fr 1fr;gap:6px 16px;align-items:start}
.dashcard.size-lg[data-mod=calendar]:not(.expanded) .hl-yiji{grid-template-columns:1fr;margin:0}
.dashcard.size-lg[data-mod=calendar]:not(.expanded) .hl-chong,.dashcard.size-lg[data-mod=calendar]:not(.expanded) .hl-src{grid-column:1/-1}
.dashcard.size-lg[data-mod=weather_forecast] #weatherForecastBody{display:grid;grid-template-columns:1fr 1fr;column-gap:22px}
.dashcard.size-lg[data-mod=weather_forecast] .wx-loc,.dashcard.size-lg[data-mod=weather_forecast] .wx-detail,.dashcard.size-lg[data-mod=weather_forecast] .wx-src{grid-column:1/-1}
.dashcard.expanded .wxwarn{max-height:110px;overflow-y:auto;scrollbar-width:thin}
@media(max-width:760px){
.dashcard.size-lg .modlist{grid-template-columns:1fr}
.dashcard.size-lg[data-mod=todo] .dashrow{display:flex;width:auto;margin-right:0}
.dashcard.size-lg[data-mod=stickies],.dashcard.size-lg[data-mod=monthcal]{display:block}
.dashcard.size-lg[data-mod=monthcal] .cal-evlist{border-left:0;border-top:1px dashed var(--border);padding:7px 0 0;margin-top:8px}
.dashcard.size-lg[data-mod=calendar]:not(.expanded) .hl-wrap{display:block}
.dashcard.size-lg[data-mod=weather_forecast] #weatherForecastBody{display:block}
}

.dashcard.expanded[data-mod=weather_today]{max-height:640px;overflow-y:auto;scrollbar-width:thin}
.dashcard[data-mod=weather_today]:not(.expanded) .wx-metrics{display:none!important}
.dashcard[data-mod=weather_today]:not(.expanded) .wx-chips{display:flex!important}
.dashcard.expanded[data-mod=weather_today] .wx-chips{display:none!important}
/* 内容自适应高度：同行不等高拉伸，避免大空白；空模块由 JS 隐藏 */
.dashgrid{align-items:start}
.dashcard{height:auto;align-self:start;display:flex;flex-direction:column}
.dashcard[data-mod=weather_today],.dashcard[data-mod=weather_forecast],.dashcard[data-mod=calendar],.dashcard[data-mod=monthcal]{height:auto;align-self:start}
.dashcard h4{flex:none}
.dashcard .modlist{min-height:0}
.dashcard>.cnt{padding-top:6px}
/* 便签展开留在原档位列宽内：小卡一列、大卡两列，限高内滚，不占整行 */
.dashcard.expanded[data-mod=stickies]{max-height:460px;overflow-y:auto;scrollbar-width:thin}
.dashcard.expanded.size-lg[data-mod=stickies]{display:grid;grid-template-columns:1fr 1fr;gap:8px;align-content:start}
.dashcard.expanded.size-lg[data-mod=stickies] h4,.dashcard.expanded.size-lg[data-mod=stickies] .stickynew{grid-column:1/-1}
.dashcard.expanded.size-lg[data-mod=stickies] .stickycard{margin-bottom:0}
@media(max-width:760px){.dashcard.expanded.size-lg[data-mod=stickies]{display:block}}
/* 展开限高内滚时子项不得被 flex 压缩（便签曾被压成空白横条） */
.dashcard>*{flex:none}
.dashcard.expanded[data-mod=stickies]{display:block}
.dashcard.expanded.size-lg[data-mod=stickies]{display:grid}
@media(max-width:760px){.dashcard.expanded.size-lg[data-mod=stickies]{display:block}}
.dashcard[data-mod=stickies] .stickycard:last-child{margin-bottom:0}
/* 月历高度自适应完整显示：网格+选中日+圈这天+提醒全部露出，不限高、不内滚、不截断 */
.dashcard[data-mod=monthcal] .cal-evlist{max-height:none;overflow:visible}
.dashcard.expanded[data-mod=monthcal]{max-height:none;overflow:visible}
.dashcard[data-mod=monthcal] .calcell{padding:2px 0;line-height:1.25}
.dashcard[data-mod=monthcal] .cal-ev{padding:4px 2px}
.dashcard[data-mod=monthcal] .cal-add{margin-top:6px}
/* 即将到期置顶：标题下、网格上方紧凑常显，不沉底不进滚动区 */
.cal-up-top{border:1px dashed color-mix(in srgb,var(--accent) 45%,transparent);background:color-mix(in srgb,var(--accent) 6%,transparent);border-radius:11px;padding:7px 10px;margin:0 0 8px}
.cal-up-top .cd-head{font-weight:700;font-size:.9rem;margin-bottom:2px}
.cal-up-top .cal-ev{padding:3px 0;align-items:center}
.cal-up-top .cal-ev .t{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.dashcard.size-lg[data-mod=monthcal] .cal-up-top{grid-column:1/-1}
.dashcard[data-mod=monthcal]{position:relative}
.cal-due-overlay{position:absolute;left:8px;right:8px;bottom:8px;z-index:5;max-height:46%;overflow-y:auto;scrollbar-width:thin;
background:color-mix(in srgb,var(--card) 86%,transparent);backdrop-filter:blur(6px);-webkit-backdrop-filter:blur(6px);
border:1px solid var(--accent);border-radius:12px;box-shadow:0 -8px 24px rgba(0,0,0,.18);padding:8px 11px}
.cal-due-overlay .cd-head{display:flex;align-items:center;gap:8px;font-weight:700;font-size:.92rem;margin-bottom:4px}
.cal-due-overlay .cd-close{margin-left:auto;flex:none;width:26px;height:26px;min-height:26px;padding:0;border-radius:50%;line-height:1}
.cal-due-overlay .cal-ev{white-space:normal}
/* 月历提醒置顶：卡片顶部常显，不折叠、不关闭、不进滚动区 */
.cal-due-top{border:1px solid color-mix(in srgb,var(--accent) 50%,transparent);background:color-mix(in srgb,var(--accent) 9%,transparent);border-radius:11px;padding:8px 10px;margin:0 0 9px}
/* 月历底色淡一档：半透明浅底，各主题都不压文字（选中/今天靠描边区分） */
.dashcard[data-mod=monthcal] .calcell.sel{background:color-mix(in srgb,var(--accent) 10%,transparent);outline:1.5px solid color-mix(in srgb,var(--accent) 65%,transparent)}
.dashcard[data-mod=monthcal] .calcell.today{background:color-mix(in srgb,var(--accent) 8%,transparent);color:var(--accent)}
.dashcard[data-mod=monthcal] .calcell.today.sel{background:color-mix(in srgb,var(--accent) 12%,transparent)}
.cal-due-top .cd-head{font-weight:700;font-size:.92rem;margin-bottom:3px}
.cal-due-top .cal-ev{white-space:normal;padding:3px 0}
.dashcard.size-lg[data-mod=monthcal] .cal-due-top,.dashcard.size-lg[data-mod=monthcal] .cal-nav{grid-column:1/-1}
/* 月历提醒限高去重：顶部合并区默认 3 条，展开区内滚动封顶；行紧凑单行 */
.dashcard[data-mod=monthcal] .cal-ev{align-items:center;padding:3px 0}
.dashcard[data-mod=monthcal] .cal-ev .t{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.cal-rem-list.open{max-height:168px;overflow-y:auto;scrollbar-width:thin;padding-right:2px}
.dashcard[data-mod=monthcal] .cal-due-top{background:color-mix(in srgb,var(--accent) 3%,transparent);border-color:color-mix(in srgb,var(--accent) 28%,transparent)}
.cal-due-top .cd-head{display:flex;align-items:center;gap:6px}
.cal-wrap{position:relative}
.dashcard[data-mod=monthcal] .cal-due-top{position:absolute;left:0;right:0;bottom:0;top:40px;z-index:5;margin:0;overflow-y:auto;overscroll-behavior:contain;scrollbar-width:thin;
background:color-mix(in srgb,var(--card) 62%,transparent);backdrop-filter:blur(1px);-webkit-backdrop-filter:blur(1px)}
.cal-rem-pill{position:absolute;top:0;right:0;z-index:5;min-height:26px;padding:2px 10px;border-radius:99px;font-size:.82rem;
color:var(--text);background:color-mix(in srgb,var(--card) 88%,transparent);border:1px solid color-mix(in srgb,var(--accent) 45%,transparent);cursor:pointer;box-shadow:var(--shadow)}
.cal-rem-toggle{margin-left:auto;flex:none;min-height:24px;padding:1px 9px;font-size:.8rem;color:var(--muted);background:transparent;border:1px solid var(--border);border-radius:8px;cursor:pointer}
.cal-rem-toggle:hover{color:var(--text)}
.cal-more{width:100%;margin-top:4px;min-height:26px;padding:2px 8px;font-size:.82rem;color:var(--muted);background:transparent;border:1px dashed var(--border);border-radius:8px;cursor:pointer}
.cal-more:hover{color:var(--text)}
.fixed-note{font-size:11px;color:var(--faint);font-weight:400;white-space:nowrap;padding:0 4px}
.checklist,.cdlist{max-height:308px;overflow-y:auto;scrollbar-width:thin}
.checkrow,.cdrow{display:flex;align-items:center;gap:8px;padding:6px 4px;border-bottom:1px dashed var(--border);min-width:0}
.checkrow:last-child,.cdrow:last-child{border-bottom:0}
.checkrow input{width:auto;flex:none;accent-color:var(--accent)}
.checkrow .t,.cdrow .t{flex:1;min-width:0;word-break:break-word}
.checkrow.done .t{color:var(--faint);text-decoration:line-through}
.rowdel{flex:none;border:0;background:transparent;color:var(--faint);cursor:pointer;padding:2px 6px;min-height:0}
.rowdel:hover{color:var(--danger)}
.cddays{flex:none;font-weight:750;color:var(--accent);white-space:nowrap}
.cddays.past{color:var(--faint);font-weight:400}
.cdadd{display:flex;gap:6px;margin-bottom:8px;flex-wrap:wrap}
.cdadd input{flex:1;min-width:110px;padding:8px 10px;border:1px solid var(--border);border-radius:10px;background:var(--input);color:var(--text)}
.cdadd input[type=date]{flex:none}
.hotrow{display:flex;gap:8px;align-items:center;padding:5px 6px 5px 4px;min-width:0;box-sizing:border-box;line-height:1.45;min-height:30px;flex:none}
.dashcard .modlist>*{flex:none}
.hotrow a{line-height:1.45}
.dashcard[data-mod=hotlist] .modlist{padding-right:4px;scrollbar-width:thin}
.hotrow .no{flex:none;width:20px;text-align:center;font-weight:750;color:var(--faint)}
.hotrow:nth-child(-n+3) .no{color:var(--danger)}
.hotrow a{flex:1;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.hotrow .hot{flex:none;margin-left:auto;padding-left:6px;font-size:11px;color:var(--faint);white-space:nowrap}
.helpq{display:inline-flex;align-items:center;justify-content:center;width:16px;height:16px;border-radius:50%;
border:1px solid var(--border);color:var(--faint);font-size:11px;font-weight:400;cursor:pointer;vertical-align:2px;margin-left:5px;flex:none}
.helpq:hover{color:var(--accent);border-color:var(--accent)}
.helpbody{font-size:13.5px;line-height:1.85;color:var(--text)}
dialog.helppop{position:fixed;inset:0;margin:auto;width:fit-content;max-width:calc(100vw - 40px);height:fit-content;max-height:calc(100dvh - 40px);border:0;padding:0;background:transparent;overflow:visible}
dialog.helppop::backdrop{background:rgba(15,23,42,.45)}
.helppopcard{background:var(--card);color:var(--text);border:1px solid var(--border);border-radius:14px;max-width:min(440px,100%);max-height:80dvh;overflow:auto;padding:18px 20px;box-shadow:0 18px 48px rgba(0,0,0,.28)}
.helppopcard h4{margin:0 0 8px;font-size:15px}
.helppopcard .row{display:flex;justify-content:flex-end;margin-top:14px}
.helpbody b{color:var(--accent)}
.guide details{border-bottom:1px dashed var(--border);padding:8px 2px}
.guide details:last-child{border-bottom:0}
.guide summary{cursor:pointer;font-weight:650}
.guide .gbody{font-size:13px;color:var(--muted);line-height:1.85;padding:6px 2px 2px}
.hmtile .fixed-note{font-size:10px;padding:0}
#addBmBtn{position:fixed;right:18px;bottom:66px;z-index:41;white-space:nowrap;width:auto;border-radius:99px;padding:9px 15px;box-shadow:0 8px 24px rgba(0,0,0,.22);background:var(--card);border:1px solid var(--border);color:var(--text);cursor:pointer;font-size:13.5px;opacity:.38;transition:opacity .2s ease,border-color .2s ease,color .2s ease}
#addBmBtn:hover,#addBmBtn:focus-visible{opacity:1;border-color:var(--accent);color:var(--accent)}
/* 首页模块条目统一：同一种浅灰瓷砖底(var(--hover)随主题变)+同悬停，历史遗留的白底行全部对齐最常打开瓷砖 */
.dashcard .modlist{display:flex;flex-direction:column;gap:5px}
.dashcard.size-lg .modlist{display:grid;grid-template-columns:1fr 1fr;column-gap:8px;row-gap:5px}
@media(max-width:760px){.dashcard.size-lg .modlist{grid-template-columns:1fr}}
.dashrow,.hotrow,.checkrow,.cdrow,.rankrow{background:var(--hover);border-radius:9px;padding:5px 8px;border-bottom:0;transition:background .15s}
.dashcard .wxday{background:var(--hover);border-radius:9px;padding:4px 8px;border-top:0;transition:background .15s}
.dashrow:hover,.hotrow:hover,.checkrow:hover,.cdrow:hover,.rankrow:hover,.dashcard .wxday:hover{background:var(--accent-soft)}
.dashcard>.dashrow{margin-bottom:5px}
.checklist,.cdlist{display:flex;flex-direction:column;gap:5px}
#weatherForecastBody{display:flex;flex-direction:column;gap:5px}
.dashcard.size-lg[data-mod=weather_forecast] #weatherForecastBody{display:grid;grid-template-columns:1fr 1fr;column-gap:8px;row-gap:5px}
@media(max-width:760px){.dashcard.size-lg[data-mod=weather_forecast] #weatherForecastBody{display:flex}}
.domchips span{background:var(--hover);border:0;transition:background .15s,color .15s}
.domchips span:hover{background:var(--accent-soft)}
.iconwall a .tiledom{flex:0 2 auto;min-width:0;margin-left:auto;max-width:34%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:var(--faint);font-size:11px;font-weight:400}
.iconwall a .tiletitle{flex:1 1 4.5em;min-width:4em}
/* 瓷砖列数只由卡片大小决定：小卡2列/大卡3列(桌面)，最常打开与自定义卡(论坛入口)同尺寸同列数 */
.dashcard .iconwall{grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}
.dashcard .iconwall a{padding:8px;min-height:42px;min-width:0}
@media(min-width:761px){.dashcard.size-lg .iconwall{grid-template-columns:repeat(3,minmax(0,1fr))}}
/* 单排/双排选择：双排小卡2列/大卡3列(桌面)，单排恒1列；列表行同理，手机列表恒单排防挤。
   cols 规则权重须压过 size-lg[data-mod=frequent] 等大卡列数规则，否则设了单排仍多列 */
.dashcard.cols-1 .iconwall{grid-template-columns:1fr!important}
.dashcard.cols-2 .iconwall{grid-template-columns:repeat(2,minmax(0,1fr))}
@media(min-width:761px){.dashcard.size-lg.cols-2 .iconwall{grid-template-columns:repeat(3,minmax(0,1fr))}}
.dashcard.cols-2 .modlist{display:grid;grid-template-columns:1fr 1fr;column-gap:8px;row-gap:5px}
.dashcard.cols-1 .modlist{display:flex;flex-direction:column}
@media(max-width:760px){.dashcard.cols-2 .modlist{grid-template-columns:1fr}}
/* 手机最常打开单列：双列标题只剩一字，单列标题/域名/次数都看全（桌面不动） */
@media(max-width:700px){.dashcard[data-mod=frequent] .iconwall,.dashcard[data-mod=frequent].cols-2 .iconwall{grid-template-columns:repeat(2,minmax(0,1fr))!important;align-items:stretch}
.dashcard[data-mod=frequent] .iconwall a{flex-wrap:nowrap;overflow:hidden;box-sizing:border-box;height:100%}
.dashcard[data-mod=frequent] .iconwall a .tiletitle{flex:1 1 auto;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.dashcard[data-mod=frequent] .iconwall a .tiledom{display:none}
.dashcard[data-mod=frequent] .iconwall a .freqcnt{flex:none;margin-left:auto}
.dashcard[data-mod=frequent] h4{flex-wrap:nowrap;white-space:nowrap}
.dashcard[data-mod=frequent] .ranktoggle{margin-left:auto}
.dashcard[data-mod=frequent] .ranktoggle button{padding:2px 7px;font-size:11.5px}}
.hmcolstag{display:block;font-size:10.5px;color:var(--faint);font-weight:400;margin-top:2px}
.hmtile{flex-direction:column}
.dashcard[data-mod=todo] .dashrow{display:flex;width:auto;margin-right:0}
@media(max-width:700px){#addBmBtn{bottom:118px;right:12px}}
/* 场景密码只读登录：隐藏一切编辑/管理入口 */
body.readonly #settingsBtn,body.readonly .newfolder,body.readonly .folder .ops,body.readonly .side-special,
body.readonly .folder[data-fid="root"],body.readonly #addBmBtn,body.readonly .headright .primary,
body.readonly #stats,body.readonly .starbtn,body.readonly .item input[type=checkbox],body.readonly .acts,
body.readonly .grip,body.readonly #batchbar,body.readonly #draghint,body.readonly .synctag,
body.readonly .dashcard[data-mod=stickies],body.readonly .dashcard[data-mod=todo],body.readonly .dashcard[data-mod=checklist],body.readonly .dashcard[data-mod=countdown],body.readonly .dashcard[data-mod=hotlist],body.readonly .dashcard[data-mod^="custom:"],
body.readonly #bottomnav button[data-panel=settings],body.readonly #bottomnav button[data-panel=software],body.readonly .toolbar>label{display:none!important}
.scenebadge{font-size:11px;color:var(--accent);border:1px solid var(--accent);border-radius:99px;padding:1px 8px;margin-left:8px;vertical-align:2px;white-space:nowrap}
.dashcard.size-lg[data-mod=weather_today] .wxwarn{white-space:normal;line-height:1.55}
@media(max-width:760px){.dashcard.size-lg[data-mod=ranking] .modlist{grid-template-columns:1fr}}
@media(max-width:760px){.dashcard.size-lg[data-mod=weather_today] .wx-metrics{display:none}.dashcard.size-lg[data-mod=weather_today] .wx-chips{display:flex}}
/* 首页模块弹窗拖动 */
.hm_row{transition:box-shadow .15s ease,border-color .15s ease,opacity .15s ease;cursor:grab}
.hm_row>button{flex:none}.hm-title{white-space:pre-line;line-height:1.35;min-width:0;overflow-wrap:anywhere}
.hm_row:hover{border-color:var(--accent)}
.hm_row.dragging{opacity:.5;box-shadow:0 8px 22px rgba(0,0,0,.18);border-color:var(--accent)}
.hm_row .hmgrip{cursor:grab;color:var(--faint);display:inline-flex;padding:6px 4px;margin:-6px 0}
.hm_row:active{cursor:grabbing}
/* 命令面板 */
#palette{position:fixed;inset:0;z-index:120;display:none;background:rgba(10,16,28,.45);backdrop-filter:blur(3px)}
#palette.open{display:block}
#paletteBox{width:min(640px,92vw);margin:11vh auto 0;background:var(--card);color:var(--text);border:1px solid var(--border);
border-radius:16px;box-shadow:0 24px 64px rgba(0,0,0,.32);overflow:hidden}
#paletteInput{width:100%;box-sizing:border-box;border:0;outline:0;background:transparent;color:var(--text);
font-size:17px;padding:16px 18px;border-bottom:1px solid var(--border)}
#paletteList{max-height:min(52vh,460px);overflow-y:auto;padding:6px;scrollbar-width:thin}
.pal-group{font-size:11px;color:var(--faint);font-weight:700;letter-spacing:.06em;padding:9px 10px 4px}
.pal-item{display:flex;align-items:center;gap:10px;padding:9px 10px;border-radius:10px;cursor:pointer;min-width:0}
.pal-item.on{background:var(--accent-soft)}
.pal-item .pt{flex:1;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;font-weight:550}
.pal-item .ps{color:var(--muted);font-size:12px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:42%}
.pal-item .pk{flex:none;color:var(--faint);font-size:11px;border:1px solid var(--border);border-radius:5px;padding:1px 5px}
.pal-empty{padding:26px;text-align:center;color:var(--muted)}
#paletteFoot{display:flex;gap:14px;padding:9px 16px;border-top:1px solid var(--border);color:var(--faint);font-size:11.5px;flex-wrap:wrap}
/* 搜索框下引擎小按钮 */
#engines{display:flex;position:absolute;top:calc(100% + 5px);left:0;gap:5px;z-index:30;opacity:0;transform:translateY(-3px);pointer-events:none;transition:opacity .18s ease,transform .18s ease}
#engines.show{opacity:1;transform:none;pointer-events:auto}
#engines button{min-height:27px;padding:3px 11px;border-radius:99px;font-size:12.5px;color:var(--muted);background:var(--card);box-shadow:var(--shadow)}
#engines button.on{background:var(--accent-soft);border-color:var(--accent);color:var(--accent);font-weight:650}
#inclDeadWrap{display:inline-flex;align-items:center;gap:4px;font-size:12.5px;color:var(--muted);cursor:pointer;padding:3px 10px;border:1px solid var(--border);border-radius:99px;background:var(--card);box-shadow:var(--shadow);min-height:27px;box-sizing:border-box}
#inclDeadWrap input{accent-color:var(--accent);margin:0}
#searchHist{top:calc(100% + 40px)!important}
[data-theme=dark] .hl-yi .hl-tag,[data-theme=forest] .hl-yi .hl-tag{background:#14532d;color:#86efac}
[data-theme=dark] .hl-ji .hl-tag,[data-theme=forest] .hl-ji .hl-tag{background:#450a0a;color:#fca5a5}
.hl-meta{white-space:normal!important;line-height:1.65;color:var(--muted);font-size:12.5px!important}
.hl-meta b{color:var(--text);font-weight:600}
.calcell{cursor:pointer}.calcell.sel{background:var(--accent-soft);outline:1.5px solid var(--accent)}
.calcell .off{color:#16a34a;font-weight:700}.calcell .work{color:#d97706;font-weight:700}

.viewnote{font-size:12px;color:var(--muted);border:1px dashed var(--border);border-radius:8px;padding:8px 12px;margin-bottom:10px;overflow-wrap:anywhere}
.searchwrap{width:100%;min-width:0;position:relative;display:flex;justify-self:center}
.searchwrap input{flex:1}
#searchHist{display:none;position:absolute;top:calc(100% + 4px);left:0;right:0;background:var(--card);
border:1px solid var(--border);border-radius:10px;box-shadow:0 12px 32px rgba(0,0,0,.18);z-index:40;padding:6px}
#searchHist div{padding:8px 10px;border-radius:8px;cursor:pointer;font-size:14px;display:flex;justify-content:space-between}
#searchHist div:hover{background:var(--hover)}
#searchHist .sh-del{opacity:0;color:var(--muted);padding:0 4px;border-radius:6px}
#searchHist div:hover .sh-del{opacity:1}
@media(hover:none){#searchHist .sh-del{opacity:.55}}
.viewcard{background:var(--card);border:1px solid var(--border);border-radius:14px;padding:16px;margin-bottom:12px;box-shadow:var(--shadow)}
.viewcard h4{margin:0 0 10px}
.viewcard label{display:block;font-size:13px;color:var(--muted);margin:12px 0 4px}
.viewcard input,.viewcard select{width:100%;max-width:320px;box-sizing:border-box;padding:10px;border:1px solid var(--border);border-radius:10px;background:var(--input);color:var(--text);font-size:15px}
.setlayout{display:block;max-width:1240px;margin:0 auto;padding-right:176px;box-sizing:border-box}
.setwrap{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px;min-width:0;align-items:stretch}
.setnav{position:fixed;right:22px;top:50%;transform:translateY(-50%);z-index:40;width:150px;box-sizing:border-box;display:flex;flex-direction:column;gap:2px;padding:10px 0 10px 22px;background:transparent;border:0;box-shadow:none}
.setnav::before{content:'';position:absolute;left:7px;top:14px;bottom:14px;width:2px;border-radius:99px;background:linear-gradient(180deg,transparent,var(--border) 18%,var(--border) 82%,transparent)}
.setnav button{text-align:left;background:none;border:0;border-radius:9px;padding:7px 10px;font-size:13px;color:var(--muted);cursor:pointer;white-space:nowrap;position:relative;transition:background .15s,color .15s}
.setnav button::before{content:'';position:absolute;left:-19px;top:50%;width:7px;height:7px;border-radius:50%;background:var(--bg);border:2px solid var(--border);transform:translateY(-50%);transition:all .18s}
.setnav button:hover{color:var(--text);background:linear-gradient(90deg,color-mix(in srgb,var(--hover) 65%,transparent),transparent)}
.setnav button:hover::before{border-color:var(--accent)}
.setnav button.on{color:var(--accent);background:linear-gradient(90deg,color-mix(in srgb,var(--accent-soft) 85%,transparent),transparent);font-weight:650}
.setnav button.on::before{background:var(--accent);border-color:var(--accent);box-shadow:0 0 0 4px color-mix(in srgb,var(--accent) 18%,transparent),0 0 14px color-mix(in srgb,var(--accent) 75%,transparent)}
.addprev{display:flex;align-items:center;gap:10px;padding:10px 12px;border:1px solid var(--border);border-radius:12px;background:color-mix(in srgb,var(--accent-soft) 45%,transparent);margin-bottom:4px}
.addprev img{width:28px;height:28px;border-radius:8px;flex:none;background:var(--card)}
.addprev .dom{font-weight:650}
.addprev .cnt{font-size:12px}
.addstar{display:flex;align-items:center;gap:8px;margin:10px 0 2px;padding:8px 12px;border:1px solid var(--border);border-radius:10px;background:transparent;color:var(--muted);cursor:pointer;font-size:14px;min-height:42px;width:100%;max-width:100%;overflow:hidden;text-align:left}
.addstar .st{flex:none;font-size:19px;line-height:1;color:var(--faint)}
.addstar .addstar-txt{flex:none;white-space:nowrap}
.addstar.on{border-color:#f59e0b;color:var(--text);background:color-mix(in srgb,#f59e0b 10%,transparent)}
.addstar.on .st{color:#f59e0b}
.addstar .cnt{flex:1 1 auto;min-width:0;margin-left:auto;font-size:12px;line-height:1.35;color:var(--faint);text-align:right;white-space:normal;word-break:break-all}
#f_hint:not(:empty){display:inline-block;margin-top:8px;padding:4px 10px;border-radius:99px;background:var(--hover);font-size:12.5px}
#f_hint.warn{background:#fef3c7;color:#92400e;font-weight:600;border-radius:10px;line-height:1.6}
[data-theme=dark] #f_hint.warn{background:#3a2f14;color:#fcd34d}
#f_hint .ignore-site{margin-left:8px;padding:1px 10px;border:1px solid currentColor;border-radius:99px;background:none;color:inherit;font-size:12px;cursor:pointer;vertical-align:1px}
#f_hint:has(.titlechoice){display:block;background:none;padding:0;border-radius:0}
.titlechoice{display:block;margin-top:8px;padding:10px 12px;border:1px solid var(--border);border-radius:12px;background:var(--hover)}
.titlechoice .tctext{display:block;margin-bottom:8px;word-break:break-word}
.titlechoice .tcbtns{display:flex;gap:8px}
.titlechoice button{min-height:32px;padding:5px 14px;font-size:12.5px;border-radius:8px;cursor:pointer}
.titlechoice .tcprimary{background:var(--accent);color:#fff;border:1px solid var(--accent);font-weight:650}
.titlechoice .tcsecondary{background:transparent;color:var(--muted);border:1px solid var(--border)}
html.modal-open,body.modal-open{overflow:hidden!important;overscroll-behavior:none!important}body.modal-open{position:fixed!important;left:0;right:0;width:100%}
.submodal{position:fixed;inset:0;z-index:60;overscroll-behavior:none;touch-action:none;background:rgba(15,23,42,.42);display:flex;align-items:center;justify-content:center;padding:18px;box-sizing:border-box}
.submodal-box{background:var(--bg);border:1px solid var(--border);border-radius:18px;box-shadow:0 24px 64px rgba(0,0,0,.28);width:min(880px,96vw);max-height:88dvh;display:flex;flex-direction:column;overflow:hidden}
.submodal-head{display:flex;align-items:center;gap:10px;padding:14px 18px 10px}
.submodal-head h3{margin:0;font-size:1.05rem;flex:1}
.submodal-body{overflow-y:auto;overscroll-behavior:contain;touch-action:pan-y;scrollbar-gutter:stable;-webkit-overflow-scrolling:touch;flex:1 1 auto;padding:4px 18px 18px;min-height:0}
.submodal-body .acts button{white-space:nowrap}
.submodal-body.activity-body{display:flex;flex-direction:column;overflow:hidden}
.activity-tools{flex:none;display:flex;gap:8px;flex-wrap:wrap}
.activity-list{flex:1 1 auto;min-height:0;overflow-y:auto;overscroll-behavior:contain;touch-action:pan-y;scrollbar-gutter:stable;-webkit-overflow-scrolling:touch;padding-right:2px}
.submodal-body .item .info{min-width:0}
@media(max-width:640px){.submodal{padding:8px}.submodal-box{max-height:92dvh}.submodal-body{padding:4px 12px 14px}}
.setgroup{scroll-margin-top:84px}
.setwrap .viewcard{padding:16px 18px;margin:0;min-width:0;width:100%;height:100%;box-sizing:border-box}
.setwrap .setwide{grid-column:1/-1}
.setwrap .setgroup{grid-column:1/-1}
.setwrap .viewcard input{max-width:none}
.setwrap .setwide input[type=text],.setwrap .setwide input:not([type]){max-width:560px}
.setwrap .viewcard label{margin:10px 0 4px}
.setwrap .viewcard p{margin:6px 0}
.setgroup{margin:16px 2px 8px;border-bottom:2px solid var(--border);padding-bottom:7px}
.setgroup:first-child{margin-top:0}
.setgroup h3{margin:0;font-size:1.02rem;display:flex;align-items:center;gap:8px}
.setgroup p{margin:3px 0 0;font-size:12.5px;color:var(--muted)}
.setrow{display:flex;align-items:center;gap:12px;flex-wrap:wrap;padding:7px 0;border-top:1px solid color-mix(in srgb,var(--border) 55%,transparent)}
.setrow:first-of-type{border-top:0;padding-top:2px}
.setrow button{margin-left:auto}
.setgroup h3{font-size:16px;font-weight:700;line-height:1.4}
.setwrap .viewcard h4{font-size:15px;font-weight:650;line-height:1.45;border-bottom:1px solid var(--border);padding-bottom:7px}
.setrow{font-size:14px;line-height:1.55}
.setrow>span:first-child,.setrow>label{font-size:14px;font-weight:600;color:var(--text)}
.setrow .cnt{font-size:12.5px;font-weight:400;color:var(--muted);line-height:1.55}
.setwrap .viewcard label{font-size:14px;font-weight:600}
.setwrap .viewcard p{font-size:12.5px!important;line-height:1.6}
.setwrap .viewcard summary{font-size:14px;font-weight:600}
.setwrap #scene_list,.setwrap #smtp_summary{font-size:14px!important;line-height:1.6}
.setwrap .viewcard input,.setwrap .viewcard select,.setwrap .viewcard button{font-size:14px}
.setbtns{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:8px;margin-top:10px}
.setbtns button{margin:0!important;width:100%}
.setwrap .guide{columns:2;column-gap:28px}
.setwrap .guide details{break-inside:avoid}
.scenefolders{max-height:148px;overflow-y:auto;border:1px solid var(--border);border-radius:10px;padding:4px;scrollbar-width:thin;background:var(--input)}
.scenefolders label{display:flex!important;align-items:center;gap:8px;margin:0!important;padding:3px 8px;border-radius:8px;cursor:pointer;color:var(--text)!important;font-size:13px!important;line-height:1.5}
.scenefolders label:hover{background:var(--hover)}
.scenefolders input{width:auto!important;max-width:none!important;flex:none;accent-color:var(--accent)}
.cscheck{display:flex!important;align-items:center;gap:8px;margin:10px 0 0!important;color:var(--text)!important;font-size:14px!important;font-weight:600;cursor:pointer;white-space:nowrap}
.cscheck input[type=checkbox]{width:18px!important;height:18px;max-width:none!important;flex:none;margin:0;padding:0;accent-color:var(--accent);cursor:pointer}
.csrow{display:flex;gap:12px;flex-wrap:wrap;align-items:center;margin-top:12px}
.csrow>span{font-weight:600;line-height:32px}
.csrow label{display:flex!important;align-items:center;gap:8px;margin:0!important;font-size:14px;font-weight:600}
.csrow select,.csrow input[type=time],.csrow button{height:32px;min-height:32px;box-sizing:border-box;margin:0;padding-top:0;padding-bottom:0;vertical-align:middle}
.csrow select,.csrow input[type=time]{width:124px;max-width:124px;flex:none}
.csrow select,.csrow input[type=time]{display:block;margin-top:4px;width:150px;max-width:150px}
.csrow button{flex:none}
.schedulebox{display:inline-flex;align-items:stretch;height:32px;border:1px solid var(--border);border-radius:10px;overflow:hidden;background:var(--surface);box-sizing:border-box}
.schedulebox label{display:flex!important;margin:0!important}
.schedulebox select,.schedulebox input[type=time]{border:0!important;border-radius:0!important;background:transparent!important;height:30px!important;min-height:30px!important;margin:0!important;box-shadow:none!important;font-size:14px;font-family:inherit}
.schedulebox select{width:76px!important;max-width:76px!important;padding-left:10px}
.schedulebox input[type=time]{width:128px!important;max-width:128px!important;border-left:1px solid var(--border)!important;padding-left:12px}
.scopegrid{display:grid;grid-template-columns:110px minmax(0,1.55fr) minmax(0,1fr);gap:10px 18px;margin-top:10px;font-size:14px;background:var(--accent-soft);border:1px solid var(--border);border-radius:10px;padding:10px 12px;align-items:center}
.scopegrid>span{font-weight:600;white-space:nowrap}
.scopegrid label{display:grid;grid-template-columns:auto minmax(0,1fr);gap:7px;align-items:center;margin:0;line-height:1.5;cursor:pointer}
.scopegrid input{width:auto;margin:0}
.scopegrid small{display:block;color:var(--muted);font-size:12.5px;line-height:1.55;margin-top:2px}
@media(max-width:760px){.scopegrid{grid-template-columns:1fr}.scopegrid>span{padding-top:0}}
.setrow,.setrow>span:first-child,.setrow>label,.setrow select,.setrow button{font-size:14px}
.setrow>span:first-child,.setrow>label{font-weight:600;color:var(--text)}
.switch{display:inline-flex!important;align-items:center;gap:8px;margin:0!important;cursor:pointer;white-space:nowrap}
.switch input{position:absolute;opacity:0;width:0!important;height:0!important;max-width:none!important;margin:0;padding:0}
.switch .track{width:32px;height:18px;flex:none;border-radius:99px;background:var(--border);position:relative;transition:background .15s}
.switch .track::after{content:'';position:absolute;top:2px;left:2px;width:14px;height:14px;border-radius:50%;background:#fff;box-shadow:0 1px 4px rgba(0,0,0,.25);transition:left .15s}
.switch input:checked+.track{background:#7a8aa0}
.switch input:checked+.track::after{left:16px}
.switch input:focus-visible+.track{outline:2px solid var(--accent);outline-offset:2px}
.setrow button:disabled{opacity:.55;cursor:not-allowed}
@media(max-width:640px){.csrow{gap:10px}.csrow label{flex:1 1 120px}.csrow select,.csrow input[type=time]{width:100%;max-width:none}.csrow button{flex:1 1 100%}}
.scenerow{display:flex;gap:8px;align-items:center;flex-wrap:wrap;border:1px solid var(--border);border-radius:10px;padding:6px 10px;margin-bottom:6px;background:var(--input)}
.scenerow .danger{margin-left:auto;flex:none}
@media(max-width:1100px){.setlayout{display:flex;flex-direction:column;padding-right:0;min-width:0;max-width:100%}.setlayout>*{min-width:0;max-width:100%}.setwrap{width:100%}.setnav{position:sticky;order:-1;width:auto;flex-direction:row;overflow-x:auto;top:8px;right:auto;transform:none;z-index:30;margin-bottom:12px;padding:6px;background:color-mix(in srgb,var(--card) 72%,transparent);-webkit-backdrop-filter:blur(10px);backdrop-filter:blur(10px);border:1px solid color-mix(in srgb,var(--border) 70%,transparent);border-radius:14px}.setnav::before{display:none}.setnav button{padding:5px 11px}.setnav button::before{display:none}}
@media(max-width:820px){.setwrap{grid-template-columns:minmax(0,1fr)}.setwrap .guide{columns:1}}
.swatches{display:flex;gap:8px;flex-wrap:wrap;margin:8px 0}
.swatches span{width:30px;height:30px;border-radius:50%;cursor:pointer;border:3px solid transparent;display:inline-block}
.swatches span.on{border-color:var(--text)}
.emojipick{display:flex;gap:6px;flex-wrap:wrap;margin:8px 0}
.emojipick span{font-size:22px;cursor:pointer;padding:4px 6px;border-radius:8px;border:2px solid transparent}
.emojipick span.on{border-color:var(--accent);background:var(--accent-soft)}
table.imptable{width:100%;border-collapse:collapse;font-size:14px}
table.imptable td,table.imptable th{padding:8px 6px;border-bottom:1px solid var(--border);text-align:left;vertical-align:top}
table.imptable select{padding:6px;border:1px solid var(--border);border-radius:8px;background:var(--input);color:var(--text)}
.histwrap{width:100%;max-width:1100px;margin:0 auto;min-width:0}
.histcard{cursor:pointer;position:relative;padding:20px 22px}
.histcard h4{font-size:17px}
.histcard .cntchip{font-size:13.5px;padding:4px 12px;margin-right:8px}
.histcard .cnt{font-size:13.5px}
.histchev{position:absolute;right:44px;top:50%;transform:translateY(-50%);font-size:22px;color:var(--muted)}
.histdel{position:absolute;top:10px;right:10px;border:0;background:transparent;color:var(--muted);cursor:pointer;font-size:14px;padding:4px 8px;border-radius:8px;opacity:0;transition:opacity .15s}
.histcard:hover .histdel,.histdel:focus{opacity:1}
.histdel:hover{color:var(--danger,#e5484d);background:var(--hover)}
@media(hover:none){.histdel{opacity:.55}}
.histcard:hover{border-color:var(--accent);transform:translateY(-1px);box-shadow:var(--shadow)}
.histcard .histchev{position:absolute;right:44px;top:50%;transform:translateY(-50%);color:var(--faint);font-size:20px;transition:all .15s}
.histcard:hover .histchev{color:var(--accent);right:40px}
.checknote-head{cursor:pointer}
.cntchip{display:inline-block;padding:2px 9px;border-radius:99px;font-size:12px;margin:2px 4px 2px 0;background:var(--hover)}
.cntchip.ok,.cntchip.rec{background:var(--st-ok-bg);color:var(--st-ok-fg)}
.cntchip.blocked{background:var(--st-blocked-bg);color:var(--st-blocked-fg)}
.cntchip.unreachable{background:var(--st-unreach-bg);color:var(--st-unreach-fg)}
.cntchip.likely{background:var(--st-likely-bg);color:var(--st-likely-fg)}
.cntchip.dead{background:var(--st-dead-bg);color:var(--st-dead-fg)}
.cntchip.bad{background:var(--st-bad-bg);color:var(--st-bad-fg)}
.cntchip.dup{background:var(--st-dup-bg);color:var(--st-dup-fg)}
.cntchip.deleted{background:var(--hover);color:var(--muted)}
.chgitem.deleted{opacity:.65}.chgitem.deleted .t,.chgitem.deleted .dom{text-decoration:line-through}
dialog.wide{width:min(680px,94vw)}
.stalechips{display:flex;gap:6px;flex-wrap:wrap;margin:10px 0}
.stalechips button{border-radius:99px;padding:5px 12px;font-size:13px}
.stalechips button.on{background:var(--accent);color:#fff;border-color:var(--accent);font-weight:700}
.stalelist{max-height:52vh;overflow-y:auto;overflow-x:hidden;padding-right:2px}
.staleitem{display:flex;gap:9px;align-items:flex-start;background:var(--bg);border:1px solid var(--border);border-radius:10px;padding:9px 10px;margin:6px 0;min-width:0}
.staleitem input{width:18px;height:18px;flex:none;margin-top:2px;accent-color:var(--accent)}
.staleitem .main{flex:1;min-width:0}
.staleitem .t{font-size:14px;line-height:1.45;word-break:break-word}
.staleitem .t a{color:var(--text);text-decoration:none}
.staleitem .t a:hover{color:var(--accent);text-decoration:underline}
.staleitem .m{font-size:12px;color:var(--muted);line-height:1.65;margin-top:2px;overflow-wrap:anywhere}
.stalebar{position:sticky;bottom:-24px;display:flex;gap:7px;align-items:center;flex-wrap:wrap;background:var(--card);border-top:1px solid var(--border);padding:10px 0 2px;margin-top:10px;z-index:2}
.stalebar .sp{flex:1}
@media(max-width:700px){.stalelist{max-height:48vh}.stalebar{bottom:-16px}.stalebar button{padding:7px 9px;font-size:13px}}
.chgwrap{max-height:58vh;overflow-y:auto;overflow-x:hidden;padding-right:2px}
.chggroup{font-weight:700;margin:14px 0 6px;font-size:14px}
.chgitem{display:flex;align-items:center;gap:8px;background:var(--bg);border:1px solid var(--border);
border-radius:10px;padding:8px 10px;margin:6px 0;min-width:0}
.chgitem .t{flex:1;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;font-size:14px}
.chgitem .t a{color:var(--text);text-decoration:none}
.chgitem .t a:hover{color:var(--accent);text-decoration:underline}
.chgitem .dom{color:var(--muted);font-size:12px;white-space:nowrap}
.chgitem button{padding:4px 8px;min-height:28px;font-size:12px;flex:none}
.stbadge{flex:none;font-size:11px;padding:2px 8px;border-radius:99px;background:var(--hover);white-space:nowrap}
@media(max-width:700px){
#bottomnav{position:fixed;left:0;right:0;bottom:0;height:58px;display:flex;flex-direction:row;
justify-content:space-around;padding:4px 6px calc(4px + env(safe-area-inset-bottom));z-index:45;
background:var(--card);border-top:1px solid var(--border);box-shadow:0 -4px 18px rgba(0,0,0,.18)}
#bottomnav button{flex:1;height:48px;border:0;background:transparent;cursor:pointer;color:var(--muted);
font-size:17px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:1px}
#bottomnav button small{font-size:9.5px;line-height:1}
#bottomnav button.on{color:var(--accent);font-weight:700}
#bottomnav button.onv{color:#7c5cff;font-weight:700}
#collapseBtn{display:none}#expandBtn{display:none!important}.railpop{left:auto;right:8px;bottom:66px}
aside{display:flex;width:min(76vw,292px);position:fixed;left:0;top:0;bottom:58px;z-index:44;
height:auto;box-shadow:8px 0 28px rgba(0,0,0,.22);transform:translateX(-105%);visibility:hidden;
transition:transform .22s ease,visibility 0s .22s}
aside.show{transform:none;visibility:visible;transition:transform .22s ease}
aside.nopanel{display:none}
#sideScrim{display:block;position:fixed;inset:0;bottom:58px;z-index:43;background:rgba(10,14,22,.38);
opacity:0;pointer-events:none;transition:opacity .22s ease}
aside.show~#sideScrim{opacity:1;pointer-events:auto}
.drawerhead{display:flex;align-items:center;justify-content:space-between;flex:none;
padding:10px 8px 2px 16px;font-weight:700;font-size:15px}
.drawerhead button{width:40px;height:40px;border:0;border-radius:10px;background:var(--hover);
color:var(--text);font-size:17px;cursor:pointer}
#sideScroll{padding-top:4px}
.folder,.folder.sidenav,.sidehead.folderhead,.folder.real.d0{height:42px;min-height:42px;font-size:.95rem}
.folder .cnt{font-size:12px}
.sidestats{padding:6px 8px 2px}
.statgrid{gap:4px}
.statcard{padding:4px 1px 3px;border-radius:8px}
.statcard b{font-size:14px}
.statcard span{font-size:9px}
.statwide{margin-top:4px;padding:4px 6px}
.sidefoot{gap:6px;padding:6px 8px}
.sidefoot button{height:40px;min-height:40px;font-size:14px}
#settingsBtn{display:none}
.layout{flex-direction:row}main{width:100%;padding:12px 12px 110px}
#batchbar{bottom:70px;left:76px;right:8px;max-width:none;transform:none;justify-content:flex-start}#batchinfo{display:none}
.grip,.folder .fgrip{display:none}.item{padding:13px}.acts button{min-height:40px;min-width:40px;padding:8px 10px}
header h1{font-size:15px}.brand{--brand-indent:23px}.stats{padding:10px 12px 0}
/* 手机做减法：查找/添加优先，顶栏紧凑，次要入口藏起 */
header{padding:8px 12px;gap:8px}
header .stats,header .modebtns{display:none!important}
.headright{margin-left:auto}
.headright .primary{min-height:40px;padding:8px 14px}
.searchwrap{flex:1 1 100%}
header input[type=search]{min-height:44px;font-size:16px}
input,select,textarea{font-size:16px}
#banner{margin:10px 12px 0;padding:8px 12px;font-size:13px}
.dashgrid{display:flex;flex-direction:column;gap:12px;align-items:stretch}
.dashcard{height:auto;width:100%;box-sizing:border-box;align-self:stretch}
.freqph{display:none}
#banner{flex-wrap:nowrap;font-size:12.5px}
#banner .checkline{flex:none}
.mode-cards .item a{min-height:0}
.item{padding:10px 12px}
.dashcard.mobfold>*:not(h4){display:none!important}
.dashcard.mobfold{padding:12px 14px}
.dashcard.mobfold h4{margin:0;min-height:32px;cursor:pointer}
.dashcard.mobfold h4 .more,.dashcard.mobfold h4 .ranktoggle,.dashcard.mobfold h4 .hotselwrap{display:none!important}
.dashcard.mobfold h4::after{content:'展开 ▸';margin-left:auto;font-size:12px;color:var(--accent);font-weight:500;flex:none}
#addBmBtn,#homeModBtn{opacity:.95}
#draghint{display:none!important}
.toolbar .trow{flex-wrap:nowrap;overflow-x:auto;scrollbar-width:none;padding-bottom:2px}
.toolbar .trow::-webkit-scrollbar{display:none}
.toolbar .trow>span[style*="visibility:hidden"]{display:none}
.fchips,.sortchips{flex-wrap:nowrap}
.fchips button,.sortchips button{min-height:36px;flex:none}
.starbtn{opacity:.55;min-width:36px;min-height:36px;padding:6px}
.item input[type=checkbox]{width:20px;height:20px;flex:none}
.folder{height:42px;min-height:42px}
dialog{width:calc(100vw - 24px);max-width:calc(100vw - 24px);max-height:88dvh;overflow-y:auto}
.hm_move{display:inline-flex!important;min-width:36px;min-height:36px;align-items:center;justify-content:center;padding:4px}
.hm_row{flex-wrap:wrap;row-gap:8px}.hm_row>label{flex:1 1 132px!important;min-width:124px}.hm-title{overflow-wrap:normal;word-break:keep-all}.hm_row>.hmsize:first-of-type{margin-left:auto}
#ctxmenu div{min-height:42px}
/* 手机文件夹列表简化：标题/数量/返回清楚，筛选排序一行，批量不常驻，卡片紧凑行 */
#banner .checkline{display:none}
#banner:has(>.checkline:only-child){display:none}
#pagehead{gap:8px;margin:0 0 8px}
#pagehead h2{font-size:18px}
#pagehead .phsub:not(.warnnote){display:none}
#pagehead .backhome{height:30px;min-height:30px;padding:0 11px}
.toolbar{flex-direction:row;flex-wrap:nowrap;overflow-x:auto;scrollbar-width:none;gap:14px;margin-bottom:8px;padding-bottom:2px}
.toolbar::-webkit-scrollbar{display:none}
.toolbar .trow{flex:none;width:auto;overflow:visible}
.toolbar .tlabel{display:none}
.fchips button,.sortchips button{min-height:32px;padding:4px 11px;font-size:12.5px}
body:not(:has(.item.sel)) .toolbar .trow:first-child>label{display:none}
.toolbar{justify-content:flex-start}
#list:not(:has(.item.sel)) .item input[type=checkbox]{visibility:hidden}
/* 手机端去掉批量选择（2026-12-17 定）：无勾选框/全选/批量栏，单条走⋯菜单；桌面不变 */
.item input[type=checkbox]{display:none!important}
#batchbar{display:none!important}
.toolbar .trow:first-child>label{display:none!important}
.seltag{display:none!important}
.item .starbtn:not(.on){display:none}
.mode-cards{grid-template-columns:minmax(0,1fr);gap:8px}
#list>.seghead{margin-top:12px;margin-bottom:0}
#list>.seghead:first-child{margin-top:0}
.seglist{min-width:0;max-width:100%}.mode-cards .item{min-width:0;max-width:100%}
.mode-cards .item{flex-direction:row;align-items:flex-start;padding:10px 12px;height:auto;gap:10px}
.mode-cards .item:has(.starbtn) .fav,.mode-cards .item:has(.starbtn) .favletter{margin-top:0}

.mode-cards .acts{position:static;flex:none;margin-left:auto}
.mode-cards .item a{-webkit-line-clamp:1}
.item .info{flex:1;min-width:0}
.item .meta .metaline:last-child{display:none}
.mode-list .item,.mode-compact .item{padding-left:12px;gap:6px}
.mode-list .starbtn,.mode-compact .starbtn{position:static;transform:none;width:auto;flex:none}
.mode-list .starbtn:hover,.mode-compact .starbtn:hover{transform:scale(1.15)}
.mode-list .item input[type=checkbox],.mode-compact .item input[type=checkbox]{position:static;transform:none;flex:none;margin:0}
main{padding-bottom:calc(84px + env(safe-area-inset-bottom))}}
.hm_move{display:none}
/* 展开不跳：展开时卡高锁定为展开前高度（JS 内联 height），多出的内容在卡内滚动，
   其他卡片位置/DOM 不动；未锁定时仍按原 max-height 限高 */
.dashcard.expanded{display:flex;flex-direction:column}
.dashcard.expanded>*{flex-shrink:0}
.dashcard.expanded .modlist,.dashcard.expanded .iconwall,.dashcard.expanded .domchips{flex:1 1 auto;min-height:0;overflow-y:auto;align-content:start}
.dashcard.expanded #hotBody{flex:1 1 auto;min-height:0;display:flex;flex-direction:column}
.dashcard.expanded[data-mod=weather_today] #weatherTodayBody{flex:1 1 auto;min-height:0;overflow-y:auto;scrollbar-width:thin}
.dashcard.expanded[data-mod=calendar],.dashcard.expanded[data-mod=stickies]{overflow-y:auto;scrollbar-width:thin}
/* 紧凑/列表行首只保留一套控件：星标+选择框在流内排布，不与图标标题重叠 */
.mode-list .item,.mode-compact .item{padding-left:12px;gap:6px}
.mode-list .starbtn,.mode-compact .starbtn{position:static;transform:none;width:auto;flex:none}
.mode-list .starbtn:hover,.mode-compact .starbtn:hover{transform:scale(1.15)}
.mode-list .item input[type=checkbox],.mode-compact .item input[type=checkbox]{position:static;transform:none;flex:none;margin:0}
.mode-cards{align-items:stretch}
.mode-cards .item:has(.starbtn) .fav,.mode-cards .item:has(.starbtn) .favletter{margin-top:27px}
.mode-cards .item{height:100%;box-sizing:border-box}
/* 卡片横向版：左图标列固定宽，右标题/备注/域名路径；星标/选择/⋯悬浮角落不占行。
   长标题最多2行省略（悬停title看全名），不撑高、不挤备注域名；右上角由⋯占位不再空。 */
@media(min-width:701px){
.mode-cards .item{flex-direction:row;align-items:stretch;gap:10px;padding:10px 12px;height:100%}
.mode-cards .fav,.mode-cards .favletter{width:32px;height:32px;flex:none;margin-top:1px!important;font-size:16px}
.mode-cards .info{flex:1;min-width:0;width:auto;padding-right:26px;display:flex;flex-direction:column}
.mode-cards .item a{display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;min-height:2.7em!important;line-height:1.35;word-break:break-word}
.mode-cards .starbtn{position:absolute;top:-10px;left:-8px;z-index:4;font-size:25px;padding:2px;line-height:1;background:transparent;transform:rotate(-12deg);filter:drop-shadow(0 2px 3px rgba(0,0,0,.35))}
.mode-cards .starbtn.on{color:#f59e0b}
.mode-cards .starbtn:hover{transform:rotate(-12deg) scale(1.12)}
.mode-cards .item input[type=checkbox]{position:absolute;top:auto;bottom:4px;left:4px;z-index:3;width:15px;height:15px;margin:0}
.mode-cards .acts{position:absolute;top:6px;right:6px;z-index:3}
.mode-cards .grip{position:absolute;top:auto;bottom:4px;right:8px;z-index:2;padding:0}
.mode-cards .seltag{top:auto;bottom:6px;right:30px}
/* 备注/无备注对齐：备注锚定在域名行正上方（同排备注行位置一致），无备注不预留空行；
   域名+文件夹合并一行收紧卡高，减少无备注卡标题与域名间空白。同排仍等高（grid stretch）。 */
.mode-cards .notesum{max-width:100%;margin-top:auto;padding-top:3px}
.mode-cards .meta{margin-top:2px;padding-top:0;display:flex;flex-direction:row;align-items:center;gap:7px;flex-wrap:nowrap;overflow:hidden;min-width:0}
.mode-cards .info:not(:has(.notesum)) .meta{margin-top:auto;padding-top:3px}
.mode-cards .metaline{display:contents}
.mode-cards .meta .domain{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;min-width:3.2em;flex:1 1 0}
.mode-cards .metaline .mpath{white-space:nowrap;flex:0 0 auto;max-width:min(58%,9em);min-width:0;overflow:hidden;display:inline-flex;align-items:center;gap:2px}
.mode-cards .mpath .fsvg{flex:none}
.mode-cards .mpathtext{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;min-width:0}
.mode-cards .metaline>span:not(.domain):not(.mpath){flex:none;white-space:nowrap}
.mode-cards .meta .badge{flex:none}
.mode-cards .meta .srcicon{flex:none}
}
/* 手机小改：底部只留首页/书签，设置右上角齿轮，首页模块收进设置，左下悬浮文件夹+添加 */
#mobGear{display:none}
#mobFloat{display:none}
.mobtabs{display:none}
.mobonly{display:none!important}
@media(max-width:700px){
.mobonly{display:flex!important}
#mobGear{display:flex;align-items:center;justify-content:center;width:42px;height:42px;min-height:42px;border:1px solid var(--border);border-radius:12px;background:var(--card);color:var(--text);font-size:19px;cursor:pointer;flex:none}
.headright{display:none!important}
#homeModBtn,#addBmBtn{display:none!important}
#mobFloat{display:flex;flex-direction:column;gap:8px;position:fixed;left:12px;bottom:calc(70px + env(safe-area-inset-bottom));z-index:42;opacity:0;transform:translateX(-72px);pointer-events:none;transition:opacity .25s ease,transform .25s ease}
#mobFloat.show{opacity:1;transform:none;pointer-events:auto}
#mobFloat button{width:48px;height:48px;min-height:48px;border-radius:50%;padding:0;display:flex;align-items:center;justify-content:center;box-shadow:0 4px 14px rgba(0,0,0,.14);background:var(--card);border:1px solid var(--border);color:var(--text);cursor:pointer;font-size:20px;line-height:1;opacity:.95;transition:opacity .15s ease}
#mobFloat button:active{opacity:1}
#mobFloat button.primary{font-size:26px}
#mobFloat button.primary{background:color-mix(in srgb,var(--accent) 62%,transparent);border-color:color-mix(in srgb,var(--accent) 55%,transparent);color:#fff;font-weight:700}
#mobFloat button.primary:active{background:var(--accent);border-color:var(--accent)}
/* 底部留白：滚到底最后一行不被左下悬浮钮挡住 */
main{padding-bottom:calc(140px + env(safe-area-inset-bottom))}
body.view-software #mobFloat{display:none!important}
body.view-software main{padding-bottom:calc(58px + env(safe-area-inset-bottom))}
.dashcard.merged>.cnt{padding-left:54px;box-sizing:border-box}
.dashgrid{padding-bottom:64px}
body.readonly #mobGear,body.readonly #mobFloat{display:none!important}
/* 添加弹窗紧凑：星标只小图标（右上角），保存行吸底，键盘起来可见 */
dialog.adddlg{padding:12px 16px 12px;max-height:92dvh}
dialog.adddlg>h3{padding:4px 0 6px;font-size:17px}
dialog.adddlg label{margin:6px 0 2px;font-size:12px}
dialog.adddlg input,dialog.adddlg select{padding:7px 10px;min-height:40px}
dialog.adddlg .ftree{max-height:148px}
dialog.adddlg .ftrow{min-height:36px;font-size:14px;padding-top:4px;padding-bottom:4px}
dialog.adddlg .recentchips button,dialog.adddlg .chips button{min-height:32px;padding:4px 12px}
dialog.adddlg .addprev{padding:6px 10px}
dialog.adddlg .addstar{position:absolute;top:12px;right:14px;width:42px;height:42px;min-height:42px;margin:0;padding:0;border-radius:99px;justify-content:center}
dialog.adddlg .addstar .addstar-txt,dialog.adddlg .addstar .cnt{display:none}
dialog.adddlg .addstar .st{font-size:22px}
dialog.adddlg{scroll-padding-bottom:96px;max-height:92dvh}
dialog.adddlg details{margin:2px 0 8px!important;position:relative;z-index:1}
dialog.adddlg details>summary{display:block;min-height:40px;padding:10px 6px;box-sizing:border-box;touch-action:manipulation;-webkit-tap-highlight-color:transparent}
dialog.adddlg .row{position:sticky;bottom:-12px;background:var(--card);margin:12px -16px -12px;padding:10px 16px calc(12px + env(safe-area-inset-bottom));z-index:10;border-top:1px solid var(--border);box-shadow:0 -6px 16px rgba(0,0,0,.08)}
dialog.adddlg .row button{pointer-events:auto}
/* 手机再紧凑：省预览小字/文件夹标签，标题提示进占位符 */
dialog.adddlg .addprev-sub,dialog.adddlg .addprev br,dialog.adddlg .f-folder-label{display:none}
dialog.adddlg #f_hint:empty{display:none}
/* 手机文件夹横滑标签：替换标题行，不新增高度，筛选行不动 */
#pagehead.has-mobtabs{flex-wrap:nowrap}
#pagehead.has-mobtabs .backhome,#pagehead.has-mobtabs h2,#pagehead.has-mobtabs .phcnt{display:none}
.mobtabs{display:flex;gap:6px;overflow-x:auto;scrollbar-width:none;width:100%;padding:1px;scroll-behavior:smooth}
.mobtabs::-webkit-scrollbar{display:none}
.mobtabs button{flex:none;height:32px;min-height:32px;padding:0 12px;border-radius:99px;border:1px solid var(--border);background:var(--card);color:var(--text);font-size:13.5px;cursor:pointer;display:inline-flex;align-items:center;gap:5px}
.mobtabs button .tcnt{font-size:11px;color:var(--muted)}
.mobtabs button.on{background:var(--accent);border-color:var(--accent);color:#fff;font-weight:700}
.mobtabs button.on .tcnt{color:rgba(255,255,255,.85)}
.mode-cards .fav,.mode-cards .favletter{margin-top:2px!important}
/* 手机搜索：引擎排进文档流不再压标题行；无结果外部搜索按钮与引擎排重复，隐藏 */
.searchwrap{flex-wrap:wrap}
#engines{position:static;display:none;margin-top:6px;opacity:1;transform:none;pointer-events:auto}
#engines.show{display:flex}
.empty .extsearch{display:none}
}

/* 顶部每日学习：每日一言+学习条目，每天5条轮替，可关/一言/一言+单词。
   学习区是淡色圆角底的「临时客人」，与常驻标题/日期区分；桌面搜索收窄让学习区加宽，搜索仍居中。 */
@media(min-width:821px){header{grid-template-columns:1fr minmax(320px,32vw) 1fr}}
@media(min-width:701px){
.brand{display:grid;grid-template-columns:auto minmax(0,1fr);column-gap:16px;align-items:center;width:100%}
.brand h1{grid-column:1;grid-row:1}
.brandsub{display:contents}
#clock{grid-column:1;grid-row:2}
#dailyLearn{grid-column:2;grid-row:1/3;align-self:center;width:fit-content;max-width:min(370px,100%)}
}
#dailyLearn{display:block;font-size:12px;line-height:1.45;color:var(--muted);min-width:0}
.dl-pill{position:relative;background:color-mix(in srgb,var(--accent) 7%,var(--card));border:1px solid color-mix(in srgb,var(--accent) 20%,transparent);border-radius:10px;padding:4px 30px 5px}
.dl-line{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.dl-quote{color:var(--faint);font-size:12px;line-height:1.45;text-align:left}
.dl-learn{cursor:pointer;font-size:12.5px;line-height:1.45;color:var(--muted);text-align:left}
.dl-learn:hover{color:var(--accent)}
.dl-en{color:var(--text);font-weight:600}
.dl-ph{color:var(--faint);font-size:11px}
.dl-x{position:absolute;right:4px;bottom:2px;width:20px;height:18px;min-height:18px;padding:0;border:0;background:transparent;color:var(--faint);font-size:11px;line-height:1;cursor:pointer;border-radius:99px}
.dl-x:hover{color:var(--danger);background:color-mix(in srgb,var(--danger) 10%,transparent)}
.dl-next{position:absolute;right:4px;top:2px;width:20px;height:18px;min-height:18px;padding:0;border:0;background:transparent;color:var(--faint);font-size:13px;line-height:1;cursor:pointer;border-radius:99px}
.dl-next:hover{color:var(--accent);background:color-mix(in srgb,var(--accent) 12%,transparent)}
body.readonly #dailyLearn{display:none!important}
@media(max-width:700px){
/* 手机学习区整行在标题下方：不再挤右上角小框，两行完整可读，↻/×保留 */
.brand{flex:1;display:grid;grid-template-columns:minmax(0,1fr);align-items:center;position:relative;width:auto;min-width:0}
/* 手机隐藏标题+日期块省屏：只留学习区整行+搜索框；设置齿轮在 headright 独立保留 */
.brand h1,#clock{display:none!important}
.brandsub{display:contents}
#dailyLearn{grid-column:1;grid-row:1;width:100%}
.dl-pill{padding:5px 30px 6px;border-radius:9px}
.dl-line{white-space:normal;overflow:visible;text-overflow:clip}
.dl-quote,.dl-learn{text-align:center;font-size:12px;line-height:1.5}
.dl-x{right:2px}.dl-next{right:2px}
}
/* 星标卡片左上角角标：约2/3在卡内、1/3露出卡外，像盖戳；不盖网站图标。
   已星标常显金色，未星标桌面悬停淡入，手机未星标隐藏走菜单 */
.titlerow{display:flex;align-items:flex-start;gap:4px;min-width:0}
.titlerow>a{flex:1;min-width:0}
.mode-cards .item .titlerow .starbtn{position:absolute;top:-9px;left:-7px;z-index:5;width:26px;height:26px;min-width:26px;min-height:26px;padding:0;margin:0;font-size:22px;line-height:26px;text-align:center;transform:rotate(-12deg);filter:drop-shadow(0 2px 3px rgba(0,0,0,.35))}
.mode-cards .item .titlerow .starbtn:hover{transform:rotate(-12deg) scale(1.12)}
/* 星标卡片极浅黄色底+淡金边，深色/星球主题靠 color-mix 跟随卡片底色不刺眼；选中态优先 */
.item:not(.sel):has(.starbtn.on){background:color-mix(in srgb,var(--card) 90%,#f59e0b 10%);border-color:color-mix(in srgb,var(--border) 55%,#f59e0b 45%)}
.mode-cards .item:has(.starbtn) .fav,.mode-cards .item:has(.starbtn) .favletter{margin-top:0}
.mode-title .item:has(.starbtn) .favwrap{margin-left:0}
.mode-title .item:has(.starbtn) .fav,.mode-title .item:has(.starbtn) .favletter{margin-left:0}
.mode-compact .item{padding-left:34px}
.mode-compact .item input[type=checkbox]{position:absolute;left:9px;top:50%;transform:translateY(-50%)}
@media(max-width:700px){.mode-cards .item .titlerow .starbtn{top:-10px;left:-8px;width:28px;height:28px;min-width:28px;min-height:28px;padding:0;margin:0;font-size:24px;line-height:28px}
.mode-list .item,.mode-compact .item{padding-left:12px}}

/* ===== 2026-12-20 外部测试整批 ===== */
.req{color:#dc2626;font-weight:700;margin-left:2px}
.modebtns button{display:inline-flex;align-items:center;gap:5px}
.modebtns .modelabel{display:none;font-size:12.5px}
.modebtns button.on .modelabel{display:inline}
.sd-unknown{background:transparent;border:2px solid var(--muted);box-sizing:border-box}
.hm_row.drop-before{box-shadow:0 -4px 0 var(--accent)}
.hm_row.drop-after{box-shadow:0 4px 0 var(--accent)}
.hm-unsaved{color:#b45309;font-size:12.5px;font-weight:650;white-space:nowrap}
@keyframes hmFlash{0%{outline:2px solid var(--accent)}100%{outline:2px solid transparent}}
.hmtile.flash{animation:hmFlash 1.2s ease}
/* 列表新版：标题左，状态点+域名/文件夹/日期右列，备注第二行 */
.mode-list .item{display:grid;grid-template-columns:28px minmax(200px,560px) minmax(160px,230px) minmax(110px,180px) 88px 30px;align-items:center;column-gap:14px;padding:9px 12px 9px 40px}
.mode-list .item .info{min-width:0}
.mode-list .item .titlerow a{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.mode-list .notesum{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;margin-top:2px}
.mode-list .lcol{display:flex;align-items:center;gap:6px;min-width:0;color:var(--muted);font-size:.82rem;white-space:nowrap;overflow:hidden}
.mode-list .lcol .domain{overflow:hidden;text-overflow:ellipsis}
.mode-list .lcol-folder .mpathtext{overflow:hidden;text-overflow:ellipsis}
.mode-list .lcol-date{justify-content:flex-end;font-variant-numeric:tabular-nums}
.mode-list .item input[type=checkbox]{position:absolute;left:11px;top:50%;transform:translateY(-50%);z-index:3;width:16px;height:16px;margin:0}
.mode-list .favcol{align-self:center}
.mode-list .item .titlerow .starbtn{position:absolute;top:-8px;left:-7px;z-index:5;width:22px;height:22px;min-width:22px;min-height:22px;padding:0;margin:0;font-size:18px;line-height:22px;text-align:center;transform:rotate(-12deg);filter:drop-shadow(0 2px 3px rgba(0,0,0,.3))}
.mode-list .item .titlerow .starbtn:hover{transform:rotate(-12deg) scale(1.12)}
.mode-list .acts{opacity:1;justify-self:end}
@media(max-width:1100px){.mode-list .item{grid-template-columns:28px minmax(160px,1fr) minmax(140px,200px) minmax(90px,140px) 30px}.mode-list .lcol-date{display:none}}
@media(max-width:760px){.mode-list .item{grid-template-columns:28px minmax(0,1fr) minmax(76px,118px) 30px;padding-left:12px;column-gap:9px}.mode-list .lcol-folder{display:none}.mode-list .item input[type=checkbox]{display:none}}
/* 手机星标盖戳往左上角外挪：星标右边缘不进网站图标范围，不盖图标（桌面不变） */
@media(max-width:700px){
.mode-cards .item .titlerow .starbtn{top:-13px;left:-10px;width:26px;height:26px;min-width:26px;min-height:26px;font-size:22px;line-height:26px}
.mode-cards .item:has(.starbtn.on)>.favletter,.mode-cards .item:has(.starbtn.on)>.favwrap,.mode-cards .item:has(.starbtn.on)>.favcol{margin-left:8px}
.mode-list .item .titlerow .starbtn{top:-11px;left:-11px;width:20px;height:20px;min-width:20px;min-height:20px;font-size:17px;line-height:20px}
.mode-title .starbtn{top:-8px;left:-8px;width:20px;height:20px;min-width:20px;min-height:20px;padding:0;font-size:15px;line-height:20px}
}

#apptitle{display:flex;align-items:center;gap:6px}
#apptitle .brandicon{width:auto}
#apptitle .brandicon img,#apptitle .brandicon svg{width:32px;height:32px;display:block;border-radius:24%}
.wm{display:inline-flex;flex-direction:column;line-height:1}
.wm-en{font-size:15.5px;font-weight:700;letter-spacing:.015em;color:var(--text);white-space:nowrap}
.wm-en{position:relative}.wm-ver{position:absolute;left:calc(100% + 3px);top:0;font-size:9px;font-weight:600;color:var(--faint);letter-spacing:0}
#apptitle{padding-right:28px}
.wm-line{height:1.5px;background:var(--accent);opacity:.75;margin:2.5px 0 3px;border-radius:2px}
.wm-zh{display:flex;justify-content:space-between;font-size:10.5px;font-weight:600;color:var(--muted)}
[data-theme=dark] .wm-zh,[data-theme=forest] .wm-zh{color:#c3cede}
#clock{padding-left:0}
@media(min-width:701px){header{padding-top:8px;padding-bottom:8px}}
</style></head><body>
<header>
<div class="brand"><h1 id="apptitle" aria-label="回到首页"><span class="brandicon"><svg viewBox="0 0 512 512" aria-hidden="true"><rect x="2" y="2" width="508" height="508" rx="104" fill="#00b08c"/><polygon points="256,150 40,84 40,372 256,442" fill="#ffffff"/><polygon points="256,150 472,84 472,372 256,442" fill="#dff7ec"/><polygon points="256,120 293,221 400.6,225 315.9,291.5 345.3,395 256,335 166.7,395 196.1,291.5 111.4,225 219,221" fill="#006b52"/><polygon id="netStar" points="256,156 284.2,233.2 366.3,236.2 301.7,286.8 324.2,365.8 256,320 187.8,365.8 210.3,286.8 145.7,236.2 227.8,233.2" fill="#ffc400"/></svg></span><span class="wm"><span class="wm-en">Markway<span class="wm-ver">__MARKWAY_VERSION__</span></span><span class="wm-line"></span><span class="wm-zh"><span>书</span><span>途</span><span>同</span><span>归</span></span></span></h1><div class="brandsub"><span id="clock" aria-label="当前时间"></span><div id="dailyLearn"></div></div></div>
<button id="menubtn" class="iconbtn" title="文件夹"><svg class="fsvg" viewBox="0 0 24 24" fill="currentColor" fill-opacity=".13" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20 20a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.9a2 2 0 0 1-1.69-.9L9.6 3.9A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2Z"/></svg></button>
<span class="searchwrap"><input type="search" id="q" name="bm-search-q" readonly onfocus="this.removeAttribute('readonly')" placeholder="搜索书签 · Ctrl+K" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" title="回车打开搜索结果第一条；布尔：工具 not 失效、邮箱 or 邮件；前缀：/g Google、/b 百度、/gh GitHub；domain:/status:/folder: 组合" autocomplete="off"><div id="engines">
<button data-eng="bm" class="on" title="在书签里搜">🔖 书签</button><button data-eng="/g" title="Google 搜">Google</button><button data-eng="/b" title="百度搜">百度</button><button data-eng="/gh" title="GitHub 搜">GitHub</button><span id="inclTrashSlot"></span></div><div id="searchHist"></div></span>
<div class="headright"><div class="stats" id="stats"></div>
<span class="modebtns" id="modebtns" title="显示方式：卡片 / 列表 / 紧凑 / 极简 / 导航（全局可用，按页面记住）">
<button data-mode="cards" title="卡片显示" aria-label="卡片显示"><svg class="modeicon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="5" width="13" height="14" rx="2"/><path d="M8 5V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v11a2 2 0 0 1-2 2h-1"/></svg><span class="modelabel">卡片</span></button><button data-mode="list" title="列表显示" aria-label="列表显示"><svg class="modeicon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9 6h11M9 12h11M9 18h11"/><circle cx="4.5" cy="6" r="1" fill="currentColor" stroke="none"/><circle cx="4.5" cy="12" r="1" fill="currentColor" stroke="none"/><circle cx="4.5" cy="18" r="1" fill="currentColor" stroke="none"/></svg><span class="modelabel">列表</span></button>
<button data-mode="compact" title="紧凑显示" aria-label="紧凑显示"><svg class="modeicon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 5h16M4 9.5h16M4 14h16M4 18.5h16"/></svg><span class="modelabel">紧凑</span></button><button data-mode="minimal" title="极简显示（多列密排）" aria-label="极简显示"><svg class="modeicon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="5" cy="5" r="1.4" fill="currentColor" stroke="none"/><circle cx="12" cy="5" r="1.4" fill="currentColor" stroke="none"/><circle cx="19" cy="5" r="1.4" fill="currentColor" stroke="none"/><circle cx="5" cy="12" r="1.4" fill="currentColor" stroke="none"/><circle cx="12" cy="12" r="1.4" fill="currentColor" stroke="none"/><circle cx="19" cy="12" r="1.4" fill="currentColor" stroke="none"/><circle cx="5" cy="19" r="1.4" fill="currentColor" stroke="none"/><circle cx="12" cy="19" r="1.4" fill="currentColor" stroke="none"/><circle cx="19" cy="19" r="1.4" fill="currentColor" stroke="none"/></svg><span class="modelabel">极简</span></button><button data-mode="title" title="导航瓷砖显示" aria-label="导航瓷砖显示"><svg class="modeicon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="m15.5 8.5-2 5-5 2 2-5z"/></svg><span class="modelabel">导航</span></button></span>
<button id="mobGear" onclick="pick('settings')" title="设置" aria-label="设置">⚙️</button><button onclick="pick('software')" title="软件收藏" style="display:inline-flex;align-items:center;gap:6px"><svg class="fsvg" viewBox="0 0 24 24" fill="currentColor" fill-opacity=".13" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3.5" y="3.5" width="7" height="7" rx="1.8"/><rect x="13.5" y="3.5" width="7" height="7" rx="1.8"/><rect x="3.5" y="13.5" width="7" height="7" rx="1.8"/><rect x="13.5" y="13.5" width="7" height="7" rx="1.8"/></svg>软件</button><button class="primary" onclick="openAdd()">+ 书签</button></div>
</header>
<div id="palette"><div id="paletteBox"><input id="paletteInput" name="bm-palette-q" placeholder="搜书签、文件夹、功能…（拼音首字母也行）" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')">
<div id="paletteList"></div><div id="paletteFoot"><span>↑↓ 选择</span><span>Enter 打开</span><span>Esc 关闭</span><span>Ctrl+K 唤出</span></div></div></div>
<div id="banner"></div>
<div class="layout"><aside id="side"><div class="drawerhead"><span>文件夹</span><button onclick="$('side').classList.remove('show')" aria-label="关闭文件夹">✕</button></div><div id="sideScroll"></div>
<div class="sidestats" id="sideStats"></div>
<div class="sidefoot">
<button id="fontBtn" onclick="railPop('fontPop',event)" title="字号"><span style="font-weight:700">A</span><small>字号</small></button>
<button id="themeBtn" onclick="railPop('themePop',event)" title="主题颜色">🎨<small>主题</small></button>
<button id="settingsBtn" onclick="pick('settings')" title="设置">⚙️<small>设置</small></button>
<button id="collapseBtn" onclick="togglePanel()" title="折叠侧边栏">⮜<small>折叠</small></button>
</div>
<div class="railpop" id="fontPop"><div class="railpop-t">字号</div>
<button data-font="small" onclick="setFont('small')">小</button>
<button data-font="medium" onclick="setFont('medium')">中</button>
<button data-font="large" onclick="setFont('large')">大</button></div>
<div class="railpop" id="themePop"><div class="railpop-t">主题颜色</div>
<button data-theme-opt="auto" onclick="setTheme('auto')">🌓 跟随系统</button>
<button data-theme-opt="light" onclick="setTheme('light')">☀️ 浅色</button>
<button data-theme-opt="dark" onclick="setTheme('dark')">🌙 深色</button>
<button data-theme-opt="sepia" onclick="setTheme('sepia')">📜 纸质米色</button>
<button data-theme-opt="mist" onclick="setTheme('mist')">🌫 雾蓝</button>
<button data-theme-opt="forest" onclick="setTheme('forest')">🌲 墨绿</button>
<button data-theme-opt="clay" onclick="setTheme('clay')">🏺 暖陶</button></div>
</aside>
<div id="sideScrim" onclick="$('side').classList.remove('show')"></div>
<div id="edgeHover"></div><button id="expandBtn" onclick="togglePanel()" title="折叠侧边栏">⮜</button>
<nav id="bottomnav">
<button data-panel="bookmarks" onclick="railGo('bookmarks')"><svg class="fsvg" viewBox="0 0 24 24" fill="currentColor" fill-opacity=".13" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M6 3h12a1 1 0 0 1 1 1v17l-7-4.5L5 21V4a1 1 0 0 1 1-1Z"/></svg><small>书签</small></button>
<button data-panel="home" onclick="railGo('home')"><svg class="fsvg" viewBox="0 0 24 24" fill="currentColor" fill-opacity=".13" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m3 10.5 9-7.5 9 7.5"/><path d="M5 9.5V20a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V9.5"/><path d="M9.5 21v-6h5v6"/></svg><small>首页</small></button>
<button data-panel="software" onclick="pick('software')"><svg class="fsvg" viewBox="0 0 24 24" fill="currentColor" fill-opacity=".13" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3.5" y="3.5" width="7" height="7" rx="1.8"/><rect x="13.5" y="3.5" width="7" height="7" rx="1.8"/><rect x="3.5" y="13.5" width="7" height="7" rx="1.8"/><rect x="13.5" y="13.5" width="7" height="7" rx="1.8"/></svg><small>软件</small></button>
<button data-panel="settings" onclick="pick('settings')"><svg class="fsvg" viewBox="0 0 24 24" fill="currentColor" fill-opacity=".13" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12.22 2h-.44a2 2 0 0 0-2 2v.18a2 2 0 0 1-1 1.73l-.43.25a2 2 0 0 1-2 0l-.15-.08a2 2 0 0 0-2.73.73l-.22.38a2 2 0 0 0 .73 2.73l.15.1a2 2 0 0 1 1 1.72v.51a2 2 0 0 1-1 1.74l-.15.09a2 2 0 0 0-.73 2.73l.22.38a2 2 0 0 0 2.73.73l.15-.08a2 2 0 0 1 2 0l.43.25a2 2 0 0 1 1 1.73V20a2 2 0 0 0 2 2h.44a2 2 0 0 0 2-2v-.18a2 2 0 0 1 1-1.73l.43-.25a2 2 0 0 1 2 0l.15.08a2 2 0 0 0 2.73-.73l.22-.39a2 2 0 0 0-.73-2.73l-.15-.08a2 2 0 0 1-1-1.74v-.5a2 2 0 0 1 1-1.74l.15-.09a2 2 0 0 0 .73-2.73l-.22-.38a2 2 0 0 0-2.73-.73l-.15.08a2 2 0 0 1-2 0l-.43-.25a2 2 0 0 1-1-1.73V4a2 2 0 0 0-2-2z"/><circle cx="12" cy="12" r="3"/></svg><small>设置</small></button>
</nav><div id="mobFloat"><button onclick="railGo('folders')" title="选文件夹" aria-label="选文件夹">📁</button></div><main>
<div id="pagehead"></div>
<div class="toolbar" id="toolbar"><div class="trow"><label style="cursor:pointer;white-space:nowrap"><input type="checkbox" id="selall"> 全选</label>
<span id="listinfo" style="display:none"></span>
<input type="hidden" id="statusFilter" value="all"><span class="fchips" id="fchips">
<button data-v="all" onclick="chipFilter('all')">全部</button><button data-v="level" id="levelChip" style="display:none" onclick="toggleLevelOnly()" title="只看直接放在本层、还没进子文件夹的书签，方便逐个分组；再点一次回到全部（含子文件夹）">本层未分组</button><button data-v="ok" onclick="chipFilter('ok')">正常</button>
<button data-v="bad" onclick="chipFilter('bad')">异常</button><button data-v="dead" onclick="chipFilter('dead')">失效</button>
<button data-v="blocked" onclick="chipFilter('blocked')">被拦截</button><button data-v="dup" onclick="chipFilter('dup')">重复</button><button data-v="noted" onclick="chipFilter('noted')">💬 有备注</button></span></div>
<div class="trow tright"><input type="hidden" id="sortSel" value="default">
<span class="sortwrap"><select id="sortPick" title="排序方式" onchange="pickSort(this.value)">
<option value="default">手动排序</option><option value="title">按名称</option>
<option value="created">按添加时间</option><option value="open_count">按打开次数</option><option value="recent_open">按最近打开</option></select>
<button id="sortDirBtn" title="切换升序/降序" onclick="pickSort($('sortSel').value)">↓</button></span>
<select id="groupSel" title="分组维度"><option value="folder">按文件夹分组</option>
<option value="time">按添加时间分组</option><option value="domain">按域名分组</option>
<option value="none">不分组</option></select>
<span id="draghint" style="display:none"></span></div></div>
<div id="dash"></div><div id="list"></div><footer id="beianFoot" style="display:none;text-align:center;padding:18px 12px 28px;font-size:12.5px;color:var(--muted)"></footer></main></div>
<div id="batchbar"><span id="batchinfo"></span>
<button class="primary" id="batchBack" onclick="batchMoveBackOrig()" style="display:none" title="移回原文件夹，状态恢复正常">🏠 移回原分组</button>
<span class="movewrap" id="moveWrap"><button type="button" id="moveBtn" onclick="toggleMoveMenu(event)" title="移动到其他文件夹（点选后确认）"><span id="moveLabel">📁 移动到…</span><span class="movecaret">▾</span></button><span id="moveMenu"></span></span><select id="moveTarget" style="display:none"></select>
<button id="batchOk" onclick="batchMarkNormal()" title="把选中的异常书签标记为正常（只改状态，不移动位置），后续检查不再判失效">✅ 标记正常</button>
<button id="batchToDead" onclick="batchMoveToDead()" style="display:none" title="把选中的失效/大概率失效书签移入失效待恢复（不删除）">🗂 移入失效</button>
<button id="batchDetail" onclick="batchDetailEdit()" style="display:none" title="查看状态/备注/出处/存档，点编辑再改">ℹ️ 详情</button>
<span class="movewrap" id="batchAltWrap" style="display:none"><button type="button" id="batchAltBtn" onclick="toggleBatchAltMenu(event)" title="打开备用地址">备用地址 ▾</button><span id="batchAltMenu"></span></span>
<button id="batchCheck" onclick="checkSelected()">🩺 检测选中</button>
<button id="batchToPrivate" onclick="batchMoveToPrivate()" style="display:none"></button>
<button id="batchFromPrivate" onclick="batchMoveFromPrivate()" style="display:none"></button>
<button id="batchOpenBtn" onclick="batchOpen()">↗ 批量打开</button>
<button class="danger" id="batchDelBtn" onclick="batchDelete()">批量删除</button>
<button onclick="clearSel()">取消选择</button></div>
<div id="checkFloat"><div class="cf-panel" id="cfPanel"></div>
<button type="button" class="cf-pill" id="cfPill" onclick="cfPillClick()"><span id="cfText">🩺 检测中</span><span class="cf-x" title="关闭" onclick="event.stopPropagation();closeCheckFloat()">✕</span></button></div>
<button id="addBmBtn" onclick="openAdd()" title="添加书签（Alt+N）" style="display:none">＋ 添加书签</button>
<button id="rocketBtn" onclick="launchRocket(this)" title="🚀 发射（没事点一点）" style="display:none">🚀</button>
<div id="bmDetailPage" role="dialog" aria-modal="true" aria-label="书签详情" onclick="if(event.target===this)closeBmDetail()"><div id="bmDetailBody"></div></div>
<div id="ctxmenu"></div><div id="toasts"></div>
<dialog id="dlg"><h3 id="dlgTitle" style="margin:0"></h3><div id="dlgBody"></div>
<div class="row"><button id="dlgCancel" onclick="closeDlg()">取消</button>
<button class="primary" id="dlgOk">保存</button></div></dialog>
<dialog id="cfm"><h3 id="cfmTitle" style="margin:0">确认</h3><div id="cfmBody"></div>
<div class="row"><button id="cfmCancel" onclick="cfmDone(false)">取消</button>
<button id="cfmAlt" style="display:none" onclick="cfmDone('alt')">只开前 6 条</button>
<button class="primary" id="cfmOk" onclick="cfmDone(true)">确定</button></div></dialog>
<script>
let privateUnlocked=false,privateItems=[],privateTrash=[],privateFolders=[],privateTimer=null,titleClicks=0;
let tree=[],hash='',statuses={},meta={},curFolder='all',selected=new Set(),lastSelIdx=null,dragId=null,dragIds=[],randomIds=null,reviewSkip=new Set();
let levelOnly=false; // 本层未分组：只看当前文件夹直属书签（不含子文件夹），默认关=全部含子
let sceneMode=null;
const MODES=['cards','list','compact','minimal','title'];
function displayMode(){let by={};try{by=JSON.parse(localStorage.bm_display_by||'{}')}catch(e){}
const m=by[curFolder]||localStorage.bm_display||localStorage.bm_density||localStorage.bm_view||'cards';
return MODES.includes(m)?m:'cards'}
function setDisplay(m){let by={};try{by=JSON.parse(localStorage.bm_display_by||'{}')}catch(e){}
by[curFolder]=m;localStorage.bm_display_by=JSON.stringify(by);localStorage.bm_display=m;render()}
function syncModeBtns(){const m=displayMode();document.querySelectorAll('#modebtns button').forEach(b=>b.classList.toggle('on',b.dataset.mode===m))}
let collapsed=new Set(JSON.parse(localStorage.bm_collapsed||'["失效待恢复","回收站"]'));
const $=id=>document.getElementById(id), dlg=$('dlg');
const BADGE={dead:['失效','b-dead'],likely_dead:['大概率失效','b-likely_dead'],
unreachable:['连不上','b-unreachable'],blocked:['被拦截','b-blocked']};
function esc(s){return (s||'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))}
/* 手动标记正常后清掉本地推断/内容已变标注，圆点悬停立即显示最新状态 */
function clearStatusNotes(url){if(meta.status_inferred)delete meta.status_inferred[url];
if(meta.status_changed)delete meta.status_changed[url]}
// ===== 文件夹图标：统一 SVG（展开/闭合两态，颜色随主题；自定义 emoji/颜色保留）=====
const FOLDER_PATH_CLOSED='M20 20a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.9a2 2 0 0 1-1.69-.9L9.6 3.9A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2Z';
const FOLDER_PATH_OPEN='m6 14 1.5-2.9A2 2 0 0 1 9.24 10H20a2 2 0 0 1 1.94 2.5l-1.54 6a2 2 0 0 1-1.95 1.5H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h3.9a2 2 0 0 1 1.69.9l.81 1.2a2 2 0 0 0 1.67.9H20a2 2 0 0 1 2 2v2';
function folderSvg(open,color){return `<svg class="fsvg" viewBox="0 0 24 24" fill="currentColor" fill-opacity=".13" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"${color?` style="color:${color}"`:''}><path d="${open?FOLDER_PATH_OPEN:FOLDER_PATH_CLOSED}"/></svg>`}
function inboxSvg(){return `<svg class="fsvg" viewBox="0 0 24 24" fill="currentColor" fill-opacity=".13" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M22 12h-6l-2 3h-4l-2-3H2"/><path d="M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z"/></svg>`}
function trashSvg(){return `<svg class="fsvg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 6h18"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6"/><path d="M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/><path d="M10 11v6M14 11v6"/></svg>`}
function homeSvg(color){return `<svg class="fsvg" viewBox="0 0 24 24" fill="currentColor" fill-opacity=".13" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"${color?` style="color:${color}"`:''}><path d="m3 10.5 9-7.5 9 7.5"/><path d="M5 9.5V20a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V9.5"/><path d="M9.5 21v-6h5v6"/></svg>`}
function allSvg(){return `<svg class="fsvg" viewBox="0 0 24 24" fill="currentColor" fill-opacity=".13" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m12 3 9 5-9 5-9-5z"/><path d="m3 13 9 5 9-5"/></svg>`}
function pinSvg(){return `<svg class="fsvg" viewBox="0 0 24 24" fill="currentColor" fill-opacity=".13" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9 3h6l1 7 3 3H5l3-3z"/><path d="M12 13v8"/></svg>`}

function toast(msg,err,opts){const box=$('toasts');
[...box.children].forEach(x=>{if(x.dataset.msg===msg){clearTimeout(x._timer);x.remove()}});
while(box.children.length>=3)box.firstChild.remove();
const t=document.createElement('div');t.className='toast'+(err?' err':'');t.dataset.msg=msg;
t.textContent=msg;
if(!err&&(!opts||opts.undo!==false)&&/已|顺序/.test(msg)){const b=document.createElement('button');b.textContent='撤销';
b.onclick=async()=>{t.remove();if(await mutate('undo',{}))toast('已撤销')};t.appendChild(b)}
box.appendChild(t);t._timer=setTimeout(()=>t.remove(),6000)}
function domainOf(url){try{return new URL(url).hostname}catch(e){return ''}}
const FAVCOLORS=[['#dbeafe','#2563eb'],['#dcfce7','#16a34a'],['#fef3c7','#d97706'],['#fce7f3','#db2777'],['#ede9fe','#7c3aed'],['#ccfbf1','#0d9488'],['#fee2e2','#dc2626'],['#e0e7ff','#4f46e5']];
function favLetter(d,title){const letter=esc((d||title||'?').replace(/^www\./,'').charAt(0)||'?');
let h=0;for(const c of (d||title||'?'))h=(h*31+c.charCodeAt(0))>>>0;
const [bg,fg]=FAVCOLORS[h%FAVCOLORS.length];
return `<span class="favletter" style="background:${bg};color:${fg}">${letter}</span>`}
function favFallback(el){if(!el.isConnected)return;const step=+(el.dataset.step||0),origin=el.dataset.origin||'',d=el.dataset.domain||'';
/* 不再前端直连 Google/DuckDuckGo 图标服务：无图标时它们返回 404 状态带灰地球图体，
   浏览器 img 会当加载成功，卡片就停在灰地球不降级字母。服务端 /api/favicon 已按状态码
   正确判定过这两家，前端不再重试，失败即彩色字母占位 */
{FAV_FAIL[origin]=Date.now();const _w=el.closest('.favwrap'),_m=_w?_w.querySelector('.altmark'):null;(_w||el).outerHTML='<span class="favwrap">'+favLetter(d,'')+(_m?_m.outerHTML:'')+'</span>'}} /* 服务端已多级兜底并失败缓存7天，前端不再直连重试，直接字母占位 */
const FAV_FAIL={};function favLoaded(el){if(el.naturalWidth>0){delete el.dataset.since;el.classList.add('loaded')}else favFallback(el)}
/* 兜底链某一步挂住不返回（境外图标服务常见）时超时跳步，字母占位垫底保证永不空白 */
setInterval(()=>{if(document.hidden)return;const now=Date.now();document.querySelectorAll('img.fav[data-since]').forEach(el=>{if(now-(+el.dataset.since)>2500)favFallback(el)})},1000);
function faviconHtml(b,altObj){const d=domainOf(b.url);let origin='';const _am=altMarkHtml(altObj);
const ci=((meta.notes||{})[b.url]||{}).custom_icon; /* 自定义图标优先于自动抓取 */
if(ci)return `<span class="favwrap">${favLetter(d,b.title)}<img class="fav loaded" src="${esc(ci)}" alt="" loading="lazy" onerror="this.remove()">${_am}</span>`;
try{origin=new URL(b.url).origin}catch(e){}
if(!origin||!/^https?:/.test(b.url))return `<span class="favwrap">${favLetter(d,b.title)}${_am}</span>`;
if(FAV_FAIL[origin]&&Date.now()-FAV_FAIL[origin]<604800000)return `<span class="favwrap">${favLetter(d,b.title)}${_am}</span>`; /* 失败7天内直接字母占位，周检测复查后再试 */
return `<span class="favwrap">${favLetter(d,b.title)}<img class="fav" src="/api/favicon?v=2&u=${encodeURIComponent(origin)}" alt="" loading="lazy"
data-origin="${esc(origin)}" data-domain="${esc(d)}" data-since="${Date.now()}" onload="favLoaded(this)" onerror="favFallback(this)">${_am}</span>`}
function tickClock(){const el=$('clock');if(!el)return;const d=new Date(),p=n=>String(n).padStart(2,'0');
el.textContent=`${d.getMonth()+1}月${d.getDate()}日 周${'日一二三四五六'[d.getDay()]} ${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`}
tickClock();setInterval(()=>{if(!document.hidden)tickClock()},1000);
document.addEventListener('visibilitychange',()=>{if(document.hidden)document.documentElement.dataset.hidden='1';else{delete document.documentElement.dataset.hidden;tickClock();try{prefPush()}catch(e){}}});
function syncSearchPlaceholder(){const q=$('q');if(q)q.placeholder=window.innerWidth<=700?'搜索书签':'搜索书签 · Ctrl+K'}
syncSearchPlaceholder();window.addEventListener('resize',syncSearchPlaceholder);
/* 插件新建标签页落地：搜索框直接聚焦，打字即搜；清掉参数保持地址干净 */
if(new URLSearchParams(location.search).has('newtab')){history.replaceState(null,'',location.pathname);const q=$('q');if(q&&window.innerWidth>700)q.focus()}
/* 顶部每日学习：每天一组5条（2日常+1出国/提示+2 AI词），打开/刷新轮替；一言同轮 */
const DL_QUOTES=["书签存了不看，等于没存", "能搜到的，就不用记", "先完成，再完美", "工具顺手，干活不累", "备份不嫌多，丢了才后悔", "慢就是稳，稳就是快", "今天的麻烦，明天的经验", "不懂就问，不丢人", "好记性不如烂笔头", "把复杂留给机器，把简单留给自己", "重启能解决一半问题", "另一半，靠清缓存", "代码能跑就别乱动", "改之前先备份，改之后先测试", "报错不可怕，没报错才可怕", "自动化重复的事，手动做重要的事", "少装一个软件，少一个烦恼", "密码别共用，麻烦一次省一生", "文件命名清楚，半年后感谢自己", "桌面干净，脑子也干净", "先想清楚要什么，再动手", "小步快跑，别一步登天", "能用就行，别过度设计", "数据无价，硬盘有价", "同步不是备份，记住这句", "免费的最贵，省心最值", "新工具先试用，别急着迁移", "收藏夹是第二大脑", "整理一次，省心一年", "标题写清楚，搜索不抓瞎", "分类别太细，找得到最重要", "常用的放前面，冷门的靠搜索", "删之前想三秒", "不确定的先收着", "失效链接别急删，万一恢复呢", "重复的东西只留一份", "备注写一句，胜过记半年", "星标给真正好用的", "待看不是仓库，看完就清", "每周清一次先收着", "工作再忙，也要按时吃饭", "困了就睡，硬撑没效率", "走路想问题，比坐着强", "眼睛累了，看看远处", "水喝够，脑子转得快", "运动半小时，胜过刷手机", "早睡一次，精神一天", "少熬夜，多活几年", "身体是革命的本钱", "心情不好时，先别做决定", "生气时数十秒再说话", "别拿别人的错误惩罚自己", "能用钱解决的，别耗情绪", "拒绝也是一种能力", "不懂的领域，先听后说", "经验是踩坑踩出来的", "失败一次，学费交一次", "运气是留给有准备的人", "机会来了，先接住再说", "别等完美时机，先开始", "做完比做好更重要", "坚持比天赋更靠谱", "每天进步一点点", "复盘五分钟，少走弯路", "把大目标拆成小步", "专注一件事，胜过忙十件", "手机放远点，效率高一点", "通知关掉一半，清净一半", "信息太多，先筛后看", "热榜看看就好，别上头", "别人的生活，参考就行", "比较是偷走快乐的贼", "知足常乐，量力而行", "钱要花在刀刃上", "便宜没好货，好货不便宜", "买之前想想用几次", "闲置的东西，及时处理", "出门带伞，有备无患", "重要文件，多存一份", "账号安全，开双重验证", "陌生链接，别乱点", "验证码谁要都不给", "天上不会掉馅饼", "占小便宜吃大亏", "话说三分，留点余地", "听人把话说完", "答应的事，记下来", "守时是对人最基本的尊重", "帮忙是情分，不是本分", "感恩的话，及时说"];
const DL_DAILY=[["Let me check.", "我确认一下"], ["That sounds good.", "听起来不错"], ["I'll get back to you.", "我稍后回复你"], ["Could you say that again?", "你能再说一遍吗？"], ["I'm on my way.", "我在路上了"], ["Give me a minute.", "给我一分钟"], ["No worries.", "没关系，别担心"], ["It depends.", "看情况"], ["Sounds like a plan.", "就这么定"], ["Let's get started.", "我们开始吧"], ["Take your time.", "慢慢来，不着急"], ["I see what you mean.", "我明白你的意思"], ["That makes sense.", "有道理"], ["I'm not sure yet.", "我还不确定"], ["Let me think about it.", "让我想想"], ["Can you help me?", "你能帮我吗？"], ["I need some help.", "我需要帮忙"], ["Just a moment, please.", "请稍等"], ["Here you go.", "给你"], ["Thanks for your help.", "谢谢你的帮忙"], ["You're welcome.", "不客气"], ["Sorry about that.", "抱歉"], ["My bad.", "我的错"], ["Never mind.", "算了，没事"], ["Forget it.", "别提了，算了"], ["How's it going?", "最近怎么样？"], ["Pretty good.", "挺好的"], ["Same here.", "我也是"], ["Long time no see.", "好久不见"], ["Nice to meet you.", "很高兴认识你"], ["See you later.", "回头见"], ["Have a good day.", "祝你今天愉快"], ["Good luck!", "祝你好运"], ["Well done!", "干得好"], ["Keep it up.", "继续加油"], ["Don't give up.", "别放弃"], ["Take care.", "保重"], ["Stay safe.", "注意安全"], ["Be careful.", "小心点"], ["Watch out!", "小心！"], ["Hurry up.", "快点"], ["Slow down.", "慢一点"], ["Wait for me.", "等等我"], ["Come on.", "来吧，快点"], ["Let's go.", "走吧"], ["I'm ready.", "我准备好了"], ["Are you ready?", "你准备好了吗？"], ["I'm almost done.", "我快弄完了"], ["I'm busy right now.", "我现在忙"], ["Call me later.", "晚点给我打电话"], ["Text me when you arrive.", "到了给我发消息"], ["I got it.", "我懂了／收到了"], ["I don't get it.", "我没懂"], ["What do you mean?", "你什么意思？"], ["What happened?", "发生什么了？"], ["What's wrong?", "怎么了？"], ["Are you okay?", "你没事吧？"], ["I'm fine.", "我没事"], ["I feel tired.", "我累了"], ["I need a break.", "我需要休息一下"], ["Let's take a break.", "休息一下吧"], ["I'm hungry.", "我饿了"], ["I'm thirsty.", "我渴了"], ["Let's eat.", "吃饭吧"], ["What would you like?", "你想要什么？"], ["Anything is fine.", "什么都行"], ["Up to you.", "你决定"], ["I don't mind.", "我无所谓"], ["I'd love to.", "我很乐意"], ["Maybe later.", "也许晚点吧"], ["Not today.", "今天不行"], ["Another time.", "改天吧"], ["Let me know.", "告诉我一声"], ["Keep me posted.", "有消息告诉我"], ["I'll let you know.", "我会告诉你的"], ["Sounds great.", "太好了"], ["Perfect.", "完美"], ["Exactly.", "没错，就是这样"], ["Probably.", "大概吧"], ["Maybe.", "也许"], ["Of course.", "当然"], ["Sure thing.", "没问题"], ["Why not?", "为什么不呢？"], ["What's the point?", "有什么意义？"], ["It doesn't matter.", "没关系，不重要"], ["No problem.", "没问题"], ["All right.", "好吧，行"], ["One more time.", "再来一次"], ["Say it slowly, please.", "请说慢一点"], ["I understand now.", "我现在明白了"]];
const DL_TRAVEL=[["Where is the exit?", "出口在哪？"], ["No entry.", "禁止进入"], ["Exit only.", "只出不进"], ["Keep out.", "请勿入内"], ["Mind your step.", "小心台阶"], ["Watch your head.", "小心碰头"], ["No smoking.", "禁止吸烟"], ["Please queue here.", "请在此排队"], ["Tickets, please.", "请出示票"], ["Boarding now.", "现在登机"], ["Final call.", "最后登机通知"], ["Baggage claim.", "行李提取处"], ["Check-in counter.", "值机柜台"], ["Security check.", "安检"], ["Passport control.", "护照检查"], ["Customs.", "海关"], ["Duty free.", "免税店"], ["How much is it?", "多少钱？"], ["Can I pay by card?", "能刷卡吗？"], ["Cash only.", "只收现金"], ["Receipt, please.", "请给我小票"], ["A table for two, please.", "请给两人桌"], ["The bill, please.", "请结账"], ["Where is the restroom?", "洗手间在哪？"], ["Is it far from here?", "离这远吗？"], ["Turn left.", "左转"], ["Turn right.", "右转"], ["Go straight.", "直走"], ["It's over there.", "在那边"], ["Can you show me on the map?", "能在地图上指给我吗？"], ["I have a reservation.", "我有预订"], ["I'd like to check in.", "我想办理入住"], ["What time is checkout?", "几点退房？"], ["Breakfast included?", "含早餐吗？"], ["I lost my way.", "我迷路了"], ["I need a doctor.", "我需要医生"], ["Call an ambulance.", "叫救护车"], ["Emergency exit.", "紧急出口"], ["Fire extinguisher.", "灭火器"], ["Do not touch.", "请勿触摸"], ["Wet floor.", "地面湿滑"], ["Out of order.", "故障停用"], ["Opening hours.", "营业时间"], ["Closed on Mondays.", "周一休息"], ["Free admission.", "免费入场"]];
const DL_AI=[["Muse", "/mjuːz/", "缪斯，灵感女神；也是沉思"], ["agent", "/ˈeɪdʒənt/", "智能体，能自己干活的 AI"], ["prompt", "/prɒmpt/", "提示词，你给 AI 的指令"], ["token", "/ˈtoʊkən/", "词元，AI 计量文字的单位"], ["model", "/ˈmɒdəl/", "模型，AI 的大脑版本"], ["context", "/ˈkɒntekst/", "上下文，AI 能记住的对话量"], ["hallucination", "/həˌluːsɪˈneɪʃən/", "幻觉，AI 一本正经编造"], ["reasoning", "/ˈriːzənɪŋ/", "推理，AI 一步步想"], ["multimodal", "/ˌmʌltiˈmoʊdəl/", "多模态，能看图听声读文"], ["embedding", "/ɪmˈbedɪŋ/", "向量嵌入，把文字变成数字坐标"], ["fine-tuning", "/faɪn ˈtjuːnɪŋ/", "微调，拿专有数据再训练"], ["training", "/ˈtreɪnɪŋ/", "训练，教 AI 学东西"], ["inference", "/ˈɪnfərəns/", "推理运行，AI 回答一次的过程"], ["parameter", "/pəˈræmɪtə/", "参数，模型大小的计量"], ["benchmark", "/ˈbentʃmɑːrk/", "基准测试，给 AI 考试打分"], ["open source", "/ˈoʊpən sɔːrs/", "开源，代码公开谁都能用"], ["API", "/ˌeɪ piː ˈaɪ/", "接口，程序之间传话的通道"], ["SDK", "/ˌes diː ˈkeɪ/", "开发工具包，官方给的零件箱"], ["framework", "/ˈfreɪmwɜːrk/", "框架，搭应用的脚手架"], ["deploy", "/dɪˈplɔɪ/", "部署，把程序放到服务器上运行"], ["server", "/ˈsɜːrvər/", "服务器，一直开着的电脑"], ["cloud", "/klaʊd/", "云，别人机房里的电脑"], ["database", "/ˈdeɪtəbeɪs/", "数据库，存数据的仓库"], ["cache", "/kæʃ/", "缓存，临时存一份提速"], ["bug", "/bʌɡ/", "程序错误，小毛病"], ["debug", "/diːˈbʌɡ/", "调试，找错改错"], ["update", "/ʌpˈdeɪt/", "更新"], ["upgrade", "/ʌpˈɡreɪd/", "升级到更好版本"], ["version", "/ˈvɜːrʒən/", "版本"], ["release", "/rɪˈliːs/", "发布新版"], ["feature", "/ˈfiːtʃər/", "功能"], ["plugin", "/ˈplʌɡɪn/", "插件，给软件加功能的小件"], ["extension", "/ɪkˈstɛnʃən/", "扩展，浏览器里的小插件"], ["browser", "/ˈbraʊzər/", "浏览器"], ["download", "/ˈdaʊnloʊd/", "下载"], ["upload", "/ˈʌploʊd/", "上传"], ["sync", "/sɪŋk/", "同步，两边保持一致"], ["backup", "/ˈbækʌp/", "备份，留一份副本"], ["restore", "/rɪˈstɔːr/", "恢复，还原"], ["account", "/əˈkaʊnt/", "账号"], ["password", "/ˈpæswɜːrd/", "密码"], ["login", "/ˈlɒɡɪn/", "登录"], ["logout", "/ˈlɒɡaʊt/", "退出登录"], ["settings", "/ˈsɛtɪŋz/", "设置"], ["default", "/dɪˈfɔːlt/", "默认，不改就是它"], ["option", "/ˈɒpʃən/", "选项"], ["Git vs GitHub", "/ɡɪt/ vs /ˈɡɪthʌb/", "Git 是本地版本工具，GitHub 是放代码的网站"], ["AI vs ML", "/eɪ aɪ/ vs /ɛm ɛl/", "AI 是大概念，ML 机器学习是其中一种方法"], ["token vs word", "/ˈtoʊkən/", "token 不等于单词，常是词的一部分"], ["prompt vs query", "/prɒmpt/ vs /ˈkwɪəri/", "prompt 是给 AI 的指令，query 是搜索提问"], ["cache vs cookie", "/kæʃ/ vs /ˈkʊki/", "cache 存文件提速，cookie 存登录状态"], ["upload vs download", "/ˈʌploʊd/ vs /ˈdaʊnloʊd/", "upload 往上送，download 往下拉"], ["backup vs sync", "/ˈbækʌp/ vs /sɪŋk/", "备份留副本，同步两边一致（删也同步）"], ["open source vs free", "/ˈoʊpən sɔːrs/", "开源是代码公开，免费只是不要钱"], ["model vs app", "/ˈmɒdəl/ vs /æp/", "模型是大脑，app 是装大脑的外壳"], ["training vs inference", "/ˈtreɪnɪŋ/ vs /ˈɪnfərəns/", "训练是学习，推理是答题"], ["fine-tune vs prompt", "/faɪn tjuːn/", "微调改模型本身，提示词只改这次问法"], ["agent vs chatbot", "/ˈeɪdʒənt/ vs /ˈtʃætbɒt/", "chatbot 只聊天，agent 能动手干活"], ["Claude", "/klɔːd/", "Anthropic 的 AI，读作克劳德"], ["Gemini", "/ˈdʒɛmɪnaɪ/", "Google 的 AI，双子座之意"], ["ChatGPT", "/tʃæt dʒiː piː tiː/", "OpenAI 的聊天 AI"], ["DeepSeek", "/diːp siːk/", "深度求索，国产大模型"], ["Qwen", "/kwɛn/", "通义千问，阿里大模型"], ["Llama", "/ˈlɑːmə/", "Meta 开源模型，原意羊驼"], ["GPT", "/dʒiː piː tiː/", "生成式预训练变换器，模型家族名"], ["transformer", "/trænsˈfɔːrmər/", "变换器，现代大模型的骨架"], ["neural network", "/ˈnjʊərəl ˈnɛtwɜːrk/", "神经网络，模仿大脑的算法"], ["dataset", "/ˈdeɪtəsɛt/", "数据集，训练用的资料包"], ["label", "/ˈleɪbəl/", "标签，给数据做记号"], ["accuracy", "/ˈækjərəsi/", "准确率"], ["latency", "/ˈleɪtənsi/", "延迟，等待的时间"], ["throughput", "/ˈθruːpʊt/", "吞吐量，单位时间处理多少"], ["GPU", "/dʒiː piː juː/", "显卡芯片，AI 计算主力"], ["CPU", "/siː piː juː/", "中央处理器，电脑的大脑"], ["RAM", "/ræm/", "内存，临时记东西的地方"], ["storage", "/ˈstɔːrɪdʒ/", "存储，硬盘空间"], ["bandwidth", "/ˈbændwɪdθ/", "带宽，网速的粗细"], ["latency vs bandwidth", "/ˈleɪtənsi/", "延迟是等多久，带宽是一次能送多少"], ["frontend", "/ˈfrʌntɛnd/", "前端，用户看得见的界面"], ["backend", "/ˈbækɛnd/", "后端，服务器里干活的部分"], ["full stack", "/fʊl stæk/", "全栈，前后端都做"], ["openAI vs Anthropic", "/ˈoʊpən eɪ aɪ/", "两家 AI 公司，ChatGPT 与 Claude 的东家"], ["streaming", "/ˈstriːmɪŋ/", "流式输出，边生成边显示"], ["temperature", "/ˈtɛmprətʃər/", "温度参数，越高回答越发散"], ["system prompt", "/ˈsɪstəm prɒmpt/", "系统提示词，预先定好的规矩"], ["RAG", "/ræɡ/", "检索增强，先查资料再回答"], ["vector", "/ˈvɛktər/", "向量，一串数字坐标"], ["semantic search", "/sɪˈmæntɪk sɜːrtʃ/", "语义搜索，按意思找不按字面"], ["voice clone", "/vɔɪs kloʊn/", "声音克隆，模仿人声"], ["text to image", "/tɛkst tuː ˈɪmɪdʒ/", "文生图，打字出图片"]];
function dlDayNum(){const d=new Date();return Math.floor(Date.UTC(d.getFullYear(),d.getMonth(),d.getDate())/86400000)}
function dlToday(){const d=new Date(),p=n=>String(n).padStart(2,'0');return d.getFullYear()+'-'+p(d.getMonth()+1)+'-'+p(d.getDate())}
let dlIdx=(()=>{try{const t=dlToday();let r=JSON.parse(localStorage.bm_daily_rot||'{}');
if(r.d!==t)r={d:t,n:0};else r.n=(r.n||0)+1;localStorage.bm_daily_rot=JSON.stringify(r);return r.n%5}catch(e){return 0}})();
function dlGroup(){const day=dlDayNum(),pick=(a,start,n)=>Array.from({length:n},(_,i)=>a[((start+i)%a.length+a.length)%a.length]);
const learn=[...pick(DL_DAILY,day*2,2),...pick(DL_TRAVEL,day,1),...pick(DL_AI,day*2,2)]
.map(x=>x.length===3?{en:x[0],ph:x[1],zh:x[2]}:{en:x[0],ph:'',zh:x[1]});
return{quotes:pick(DL_QUOTES,day*5,5),learn}}
const DL_GROUP=dlGroup();let dlCurrent=null;
function dailyMode(){try{const m=localStorage.bm_daily_mode;return['off','quote','both'].includes(m)?m:'both'}catch(e){return'both'}}
function renderDaily(){const el=$('dailyLearn');if(!el)return;const mode=dailyMode();
let hidden=false;try{hidden=localStorage.bm_daily_hidden===dlToday()}catch(e){}
if(mode==='off'||hidden){el.style.display='none';el.innerHTML='';dlCurrent=null;return}
el.style.display='';const quote=DL_GROUP.quotes[dlIdx];dlCurrent=DL_GROUP.learn[dlIdx];
el.innerHTML=`<div class="dl-pill"><div class="dl-line dl-quote" title="${esc(quote)}">${esc(quote)}</div>`+
(mode==='both'?`<div class="dl-line dl-learn" id="dlLearn" title="${esc(dlCurrent.en+(dlCurrent.ph?' '+dlCurrent.ph:'')+' · '+dlCurrent.zh)}（点一下朗读）" onclick="speakDaily()">🔊 <span class="dl-en">${esc(dlCurrent.en)}</span>${dlCurrent.ph?` <span class="dl-ph">${esc(dlCurrent.ph)}</span>`:''} · ${esc(dlCurrent.zh)}</div>`:'')+
`<button class="dl-next" title="换一句" aria-label="换一句" onclick="nextDaily(event)">↻</button><button class="dl-x" title="今天不再显示" aria-label="今天不再显示" onclick="hideDailyToday(event)">✕</button></div>`}
function speakDaily(){if(!dlCurrent||!window.speechSynthesis)return;
speechSynthesis.cancel();const u=new SpeechSynthesisUtterance(dlCurrent.en);
u.lang='en-US';u.rate=.92;speechSynthesis.speak(u)}
function nextDaily(e){if(e)e.stopPropagation();dlIdx=(dlIdx+1)%5;
try{let r=JSON.parse(localStorage.bm_daily_rot||'{}');if(r.d!==dlToday())r={d:dlToday(),n:dlIdx};else r.n=(r.n||0)+1;localStorage.bm_daily_rot=JSON.stringify(r)}catch(err){}
renderDaily()}
function hideDailyToday(e){if(e)e.stopPropagation();try{localStorage.bm_daily_hidden=dlToday()}catch(err){}renderDaily()}
function setDailyMode(v){try{localStorage.bm_daily_mode=v;localStorage.removeItem('bm_daily_hidden')}catch(e){}renderDaily()}
renderDaily();

const PREF_KEYS=['bm_theme','bm_font','bm_display','bm_display_by','bm_sort','bm_sort_dir','bm_group','bm_home_modules','bm_home_sizes','bm_home_cols','bm_home_expanded','bm_home_modules_desk','bm_home_modules_mob','bm_home_sizes_desk','bm_home_sizes_mob','bm_home_cols_desk','bm_home_cols_mob','bm_home_expanded_desk','bm_home_expanded_mob','bm_home_tabs_desk','bm_home_tabs_mob','bm_hot_source','bm_rank_range','bm_weather_loc','bm_daily_mode','bm_show_rating','bm_alt_auto','bm_alt_cache_min','bm_alt_probe_url','bm_alt_probe_urls','bm_icp_beian','bm_search_include_trash','bm_recent_folders','bm_folder_collapsed','bm_cal_rem_collapsed','bm_check_banner_dismissed'];
/* 首页模块桌面/手机各存一份：视口<=700 手机份、>700 桌面份，都存服务器 prefs；
   旧共用键首次访问时复制为本端初始值，之后互不影响 */
function hk(b){const k=b+(window.innerWidth<=700?'_mob':'_desk');try{if(localStorage[k]===undefined&&localStorage[b]!==undefined)localStorage[k]=localStorage[b]}catch(e){}return k}
let _prefSnap=null,_prefTimer=null;
function prefSnapshot(){const o={};for(const k of PREF_KEYS){const v=localStorage[k];if(v!==undefined)o[k]=v}return o}
function prefPush(){if(sceneMode||document.hidden)return;const cur=prefSnapshot();const diff={};
for(const k of PREF_KEYS)if(cur[k]!==undefined&&(!_prefSnap||_prefSnap[k]!==cur[k]))diff[k]=cur[k];
if(!Object.keys(diff).length)return;_prefSnap=cur;
fetch('/api/prefs',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({prefs:diff})}).catch(()=>{})}
function prefInit(serverPrefs){if(sceneMode)return;
if(serverPrefs&&Object.keys(serverPrefs).length){for(const k of PREF_KEYS)if(typeof serverPrefs[k]==='string')localStorage[k]=serverPrefs[k];
try{applyTheme();const f=localStorage.bm_font;if(['small','large'].includes(f))document.documentElement.dataset.font=f;else delete document.documentElement.dataset.font;
const ss=$('sortSel');if(ss&&localStorage.bm_sort)ss.value=localStorage.bm_sort;const gs=$('groupSel');if(gs&&localStorage.bm_group)gs.value=localStorage.bm_group;markRailPops()}catch(e){}
_prefSnap=prefSnapshot();
if(typeof serverPrefs.bm_check_banner_dismissed!=='string'&&localStorage.bm_check_banner_dismissed){delete _prefSnap.bm_check_banner_dismissed;prefPush()}}
else{_prefSnap={};prefPush()}
if(!_prefTimer)_prefTimer=setInterval(prefPush,3000)}
async function load(){const [r,rm]=await Promise.all([fetch('/api/data'),fetch('/api/meta').catch(()=>null)]);
if(r.status===401){location.reload();return}
const d=await r.json();tree=d.tree;hash=d.hash;statuses=d.statuses||{};window._trashCount=(privateUnlocked&&typeof d.trash_count==='number')?d.trash_count:0;
sceneMode=d.scene||null;document.body.classList.toggle('readonly',!!sceneMode);
if(sceneMode){const t=$('apptitle');if(t&&!t.querySelector('.scenebadge'))t.insertAdjacentHTML('beforeend',`<span class="scenebadge">👀 只读 · ${esc(sceneMode.name||'')} / ${esc(sceneMode.folder_title||'')}</span>`)}
try{meta=rm?await rm.json():{}}catch(e){meta={}}
try{prefInit(meta.prefs)}catch(e){}try{renderBeian()}catch(e){}try{netInit()}catch(e){}
const dg=dupUrls().size;
if(!sceneMode&&(meta.dup_known===undefined||dg<meta.dup_known)){meta.dup_known=dg;
fetch('/api/dup-ack',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({count:dg})})}
// 刷新恢复的视图若已不存在/只读模式不允许，回首页
const _specialViews=['all','root','software','settings','history','activity','backups','import','starred','frequent','never_opened','recent_add','recent_open','random','source_follow'];
if(curFolder!=='private'&&!_specialViews.includes(curFolder)&&!curFolder.startsWith('domain:')&&!findFolder(curFolder)){homeMode=true;curFolder='all'}
if(sceneMode&&['software','settings','history','activity','backups','import','private'].includes(curFolder)){homeMode=true;curFolder='all'}
render()}
function folders(){const out=[{id:'root',title:'未分组（根目录）',depth:0,path:[]}];
(function walk(nodes,depth,path){for(const n of nodes)if(n.type==='folder'){
out.push({id:n.id,title:n.title,depth:depth+1,path:[...path,n.title]});walk(n.children,depth+1,[...path,n.title])}})(tree,0,[]);return out}
const SPECIAL_FOLDERS=['回收站','失效待恢复','重复副本','神秘星球','确认失效','大概率失效'];
function normalFolders(){return folders().filter(f=>f.id!=='root'&&!f.path.some(t=>SPECIAL_FOLDERS.includes(t)))}
function noTrashFolders(){return folders().filter(f=>!f.path.includes('回收站'))}
function countBookmarks(nodes){let n=0;for(const x of nodes){if(x.type==='bookmark')n++;else n+=countBookmarks(x.children)}return n}
function allBookmarks(){const out=[];(function walk(nodes,path,fid){for(const n of nodes){
if(n.type==='bookmark')out.push({...n,path:path.join(' / '),folderId:fid});
else walk(n.children,[...path,n.title],n.id)}})(tree,[],'root');return out}
function liveUrlSet(){return new Set(allBookmarks().map(b=>b.url))}
/* 检测提醒统一判定：pending 里已不在书签库（已删除进回收站/彻底删）的条目算「已删除」，
   不再计入新失效/已恢复待处理数；展示时删除线+已删除徽标。全站只用这一套。 */
function pendSplit(){const pend=meta.pending_changes;if(!pend)return{nd:[],rc:[],del:[]};
const live=liveUrlSet();
const nd=(pend.new_dead||[]).filter(u=>live.has(u));
const rc=(pend.recovered||[]).filter(u=>live.has(u));
const del=[...new Set([...(pend.new_dead||[]),...(pend.recovered||[]),...(pend.deleted||[])].filter(u=>!live.has(u)))];
return{nd,rc,del}}
function pendActiveN(){const x=pendSplit();return x.nd.length+x.rc.length}
function normUrl(u){try{const x=new URL(u);let host=x.hostname.replace(/^www\./,'');
let path=x.pathname.replace(/\/+$/,'')||'/';
const keep=[...x.searchParams].filter(([k])=>!/^(utm_|spm|from|ref|share)/i.test(k)).sort();
return host+path+(keep.length?'?'+new URLSearchParams(keep):'')}catch(e){return u}}
function isBadPath(b){return b.path.startsWith('失效待恢复')||b.path.startsWith('重复副本')||b.path.startsWith('回收站')}
function isNormalBookmark(b){return !(b.path||'').split(' / ').some(t=>SPECIAL_FOLDERS.includes(t))}
function dupUrls(){const c={};for(const b of allBookmarks()){if(isBadPath(b))continue;const k=normUrl(b.url);c[k]=(c[k]||0)+1}
return new Set(Object.keys(c).filter(u=>c[u]>1))}
function renderStats(){const allAll=allBookmarks(),dups=dupUrls();
const dupN=allAll.filter(b=>b.path.startsWith('重复副本')).length;
const all=allAll.filter(b=>!b.path.startsWith('重复副本'));
const ok=all.filter(b=>statuses[b.url]==='ok').length;
const bad=all.filter(b=>!isBadPath(b)&&BADGE[statuses[b.url]]).length; /* 已移入失效待恢复的不再算待处理异常 */
const dupCount=all.filter(b=>!isBadPath(b)&&dups.has(normUrl(b.url))).length;
const sf=$('statusFilter').value;
const chip=(v,label,n)=>`<span class="chip ${sf===v?'on':''}" onclick="setFilter('${v}')">${label} <b>${n}</b></span>`;
const pendN=pendActiveN();
const cats=tree.filter(n=>n.type==='folder'&&n.title!=='重复副本').length;
const dead=all.filter(b=>!isBadPath(b)&&statuses[b.url]==='dead').length;
const deadZone=all.filter(b=>b.path.startsWith('失效待恢复')).length;
const normalN=all.length-deadZone;
$('sideStats').innerHTML=`<div class="statgrid" title="共 ${all.length} 条（不含重复副本 ${dupN} 条）">
<div class="statcard"><b>${all.length}</b><span>书签</span></div>
<div class="statcard"><b>${cats}</b><span>分类</span></div>
<div class="statcard bad clickable" onclick="setFilter('bad')" title="点击查看异常"><b>${bad}</b><span>异常</span></div>
<div class="statcard dead clickable" onclick="setFilter('dead')" title="点击查看失效"><b>${dead}</b><span>死链</span></div></div>
${dupCount?`<div class="statwide clickable" role="button" tabindex="0" onclick="setFilter('dup')" onkeydown="if(event.key==='Enter'||event.key===' '){event.preventDefault();setFilter('dup')}" title="点击去处理重复"><span>🔁 待处理重复 <b>${dupCount}</b></span><span class="go">去处理 ›</span></div>`:''}
${privateUnlocked&&curFolder==='private'?`<div class="statwide">🗑 回收站 <b>${privateTrash.length}</b> 条</div>`:''}`;
$('stats').innerHTML=`<span class="chip ${curFolder==='history'?'on':''}" onclick="pick('history')" title="定期链接检查记录">🩺 检查${pendN?` <span class="badge b-likely_dead">${pendN} 待处理</span>`:''}</span>`}
function chipFilter(v){lastSelIdx=null;selected.clear();$('statusFilter').value=v;
if(v==='dup'){homeMode=false;curFolder='all'}render()}
function syncSelAll(items){const el=$('selall');if(!el)return;
const n=items.filter(b=>selected.has(b.id)).length;
el.checked=items.length>0&&n===items.length;
el.indeterminate=n>0&&n<items.length;
el.title=items.length?`全选当前筛选结果（${items.length} 条）`:'当前没有可选项'}
function levelInfo(){const f=findFolder(curFolder);if(!f)return null;
const hasSub=f.children.some(c=>c.type==='folder');if(!hasSub)return null;
return{f,direct:f.children.filter(c=>c.type==='bookmark').length}}
function toggleLevelOnly(){if(!levelInfo())return;levelOnly=!levelOnly;selected.clear();lastSelIdx=null;render()}
function syncChips(){const v=$('statusFilter').value;document.querySelectorAll('#fchips button').forEach(b=>b.classList.toggle('on',b.dataset.v===v));
const lc=$('levelChip'),li=levelInfo();
if(lc){lc.style.display=li?'':'none';if(li){lc.textContent='本层未分组 '+li.direct;lc.classList.toggle('on',levelOnly)}}}
function setFilter(v){$('statusFilter').value=v;homeMode=false;curFolder='all';levelOnly=false;render()}
function filterByStatus(st){if(dlg.open){dlg._snap=undefined;dlg.close()}setFilter(st)}
function sideOpen(){try{return {smart:true,folders:true,domains:false,more:false,
...JSON.parse(localStorage.bm_side_open||'{}')}}catch(e){
return {smart:true,folders:true,domains:false,more:false}}}
function toggleSide(k){const o=sideOpen();o[k]=!o[k];
localStorage.bm_side_open=JSON.stringify(o);renderSide()}
let panel='folders'; // 侧边栏内容：folders=真实文件夹树 / views=智能视图+按域名
let homeMode=window.innerWidth>700; // true=仪表盘首页；手机默认进书签列表，桌面默认首页；点文件夹/视图后切到对应列表，面板保持
let panelCollapsed=localStorage.bm_panel_collapsed==='1'; // 手动折叠，记住状态，默认展开
function setPanel(p){panel=p;localStorage.bm_panel=p}
function togglePanel(){if(window.innerWidth<=700){$('side').classList.toggle('show');return}
panelCollapsed=!panelCollapsed;
/* 预览状态下点折叠：preview 的 display:flex!important 会压住 nopanel 的隐藏，
   必须清掉 preview，否则侧边栏一直显示、看起来点折叠没反应；
   再抑制 700ms 内悬停左边缘/展开钮立刻把预览弹回来 */
$('side').classList.remove('preview');window._previewSuppress=Date.now()+700;
localStorage.bm_panel_collapsed=panelCollapsed?'1':'0';renderSide()}
function clearSearchState(){$('q').value='';_qPrev='';clearTimeout(_qTimer);$('statusFilter').value='all';selected.clear();lastSelIdx=null;
const sh=$('searchHist');if(sh)sh.style.display='none';
const en=$('engines');if(en)en.classList.remove('show');
if(document.activeElement===$('q'))$('q').blur();hideMoveMenu()}
function goHome(){homeMode=true;curFolder='all';levelOnly=false;setPanel('folders');
clearSearchState();
$('side').classList.remove('show');window.scrollTo(0,0);render()}
function showViews(){goHome()}
function showFolders(){setPanel('folders');panelCollapsed=false;
localStorage.bm_panel_collapsed='0';
if(window.innerWidth<=700)$('side').classList.add('show');renderSide()}
function goBookmarks(){ // 底部「书签」直进列表：已在某文件夹/全部就留当前，否则进全部；不开抽屉
$('side').classList.remove('show');
if(!homeMode&&(curFolder==='all'||curFolder==='root'||findFolder(curFolder))){window.scrollTo(0,0);render();return}
pick('all')}
function railGo(p){ // 移动端底部导航
if(p==='home')goHome();
else if(p==='bookmarks')goBookmarks();
else if(p==='settings')pick('settings');
else if(p==='folders'){if(window.innerWidth<=700&&$('side').classList.contains('show'))$('side').classList.remove('show');else showFolders()}
else if(p==='views')showViews()}
function renderSide(){const dupNode=tree.find(n=>n.type==='folder'&&n.title==='重复副本');const total=countBookmarks(tree)-(dupNode?countBookmarks(dupNode.children):0);
const rootCount=tree.filter(n=>n.type==='bookmark').length;
const pendN=pendActiveN();
const open=sideOpen();
const inboxNode=tree.find(n=>n.type==='folder'&&n.title==='📥 先收着');
const inboxN=inboxNode?countBookmarks(inboxNode.children):0;
const smart=(id,label)=>`<div class="folder smart ${curFolder===id?'active':''}" onclick="pick('${id}')">✦ ${label}</div>`;
const head=(k,title,tag)=>`<div class="sidehead acc" onclick="toggleSide('${k}')" title="点击展开/收起">
<span class="arrow">${open[k]?'▾':'▸'}</span>${title}<span class="synctag">${tag}</span></div>`;
const hs=folderStyle('__home__'),fs2=folderStyle('__folders__');
let h=`<div class="folder sidenav ${homeMode?'active':''}" onclick="goHome()" oncontextmenu="return navCtx(event,'__home__')" title="智能视图聚合页（右键可改名/颜色/图标）"><span class="arrow"></span><span class="fname"><span class="fic">${hs.icon?esc(hs.icon):homeSvg(hs.color)}</span><span class="ftitle">${esc(hs.title||'首页')}</span></span></div>`;
h+=`<div class="folder sidenav ${!homeMode&&curFolder==='all'?'active':''}" onclick="pick('all')" title="全部书签（不含重复副本）"><span class="arrow"></span><span class="fname"><span class="fic">${allSvg()}</span><span class="ftitle">全部书签</span></span><span class="cnt">${total}</span></div>`;
h+=`<div class="sidehead folderhead" oncontextmenu="return navCtx(event,'__folders__')" title="真实文件夹（右键可改颜色）"><span class="arrow"></span><span class="fname"><span class="fic">${folderSvg(true,fs2.color)}</span><span class="ftitle">文件夹</span></span><span class="synctag">同步书签栏</span>${(()=>{let c={};try{c=JSON.parse(localStorage.bm_folder_collapsed||'{}')}catch(e){}
const anyCol=Object.values(c).some(Boolean);
return `<button class="newfolder foldbtn" onclick="event.stopPropagation();expandAllFolders(${anyCol?'false':'true'})" title="${anyCol?'展开全部文件夹':'收起全部子文件夹（只留一级）'}">${anyCol?'展开':'收起'}</button>`})()}<button class="newfolder" onclick="openAddFolder()" title="新建文件夹">＋ 新建</button></div>`;
if(rootCount>0||(!homeMode&&curFolder==='root'))h+=`<div class="folder real d0 ${!homeMode&&curFolder==='root'?'active':''}" data-fid="root" data-fname="未分组（根目录）" title="直接放在书签栏根目录、没进文件夹的书签" onclick="pick('root')"><span class="arrow"></span><span class="fname"><span class="fic" style="color:var(--muted)">${pinSvg()}</span> 未分组（根目录）</span><span class="cnt">${rootCount}</span><span class="ops"></span></div>`;
const collapsed=(()=>{try{return JSON.parse(localStorage.bm_folder_collapsed||'{}')}catch(e){return{}}})();
const walk=(nodes,depth,ancLast=[],parentId='')=>{const sibs=nodes.filter(n=>n.type==='folder');sibs.forEach((n,idx)=>{
const isLast=idx===sibs.length-1;
const st=folderStyle(n.id),isInbox=n.title==='📥 先收着',isTrash=n.title==='回收站';const dispTitle=isInbox?'先收着':n.title;
const stateColor={'失效待恢复':'var(--st-dead)','重复副本':'var(--st-dup)','回收站':'var(--faint)','待看':'var(--st-unreach)'}[n.title];
const hasSub=n.children.some(c=>c.type==='folder'),isCol=!!collapsed[n.id];
const dispIcon=st.icon?esc(st.icon):isInbox?inboxSvg():isTrash?trashSvg():folderSvg((hasSub&&!isCol)||(!homeMode&&curFolder===n.id),st.color);
const dotColor=stateColor||(st.icon?st.color:'');
let guides='';for(let i=0;i<depth;i++){const own=i===depth-1;const last=own?isLast:ancLast[i];
if(own||!last)guides+=`<span class="guide ${own?'own':''} ${last?'last':''}" style="left:${21+i*18}px"></span>`}
const isSpecial=depth===0&&['失效待恢复','重复副本','回收站'].includes(n.title);
h+=`<div class="folder real d${Math.min(depth,2)} ${depth?'sub':''} ${isInbox?'inbox':''} ${!homeMode&&curFolder===n.id?'active':''}" data-fid="${n.id}" data-parent="${esc(parentId)}" data-fname="${esc(dispTitle)}" ${window.innerWidth>700&&!sceneMode&&!isSpecial?'draggable="true"':''} style="--d:${depth};padding-left:${4+depth*18}px" onclick="pick('${n.id}')" oncontextmenu="return folderCtx(event,'${n.id}')" title="${n.title==='重复副本'?'重复的多余副本，原分类已保留一份，不计入总数，点击查看处理':n.title==='失效待恢复'?'失效书签单独存放，点击查看处理，不直接删除':esc(n.title)+'（真实文件夹，同步书签栏；拖动：放行中间移入该文件夹，放上下边缘排到它前后（可跨级），右键可上移/下移、新建子文件夹/颜色/图标）'}">${guides}
<span class="arrow" ${hasSub?`onclick="event.stopPropagation();toggleFolder('${n.id}')" title="${isCol?'展开子文件夹':'折叠子文件夹'}"`:''}>${hasSub?(isCol?'▸':'▾'):''}</span><span class="fname">${dotColor?`<span class="fdot" style="background:${dotColor}"></span>`:''}<span class="fic"${isTrash&&!st.icon?' style="color:var(--muted)"':''}>${dispIcon}</span><span class="ftitle">${esc(dispTitle)}</span></span>${!sceneMode&&!isSpecial?'<span class="fgrip" title="拖动：放目标行中间=移入，放上下边缘=排到它前后">⠿</span>':''}<span class="cnt">${countBookmarks(n.children)}</span><span class="ops"><span title="删除文件夹（改名/颜色请右键）" onclick="event.stopPropagation();delFolder('${n.id}')">🗑</span></span></div>`;
if(!isCol)walk(n.children,depth+1,[...ancLast,isLast],n.id)})};
const SPECIAL=['失效待恢复','重复副本','回收站'];
walk(tree.filter(n=>!SPECIAL.includes(n.title)),0);
if(privateUnlocked)h+=`<div class="folder d0 planet-nav ${curFolder==='private'?'active':''}" onclick="enterPrivate()" title="神秘星球（解锁期内可随时回来，不同步浏览器）"><span class="arrow"></span><span class="fname"><span class="fic">🪐</span><span class="ftitle">神秘星球</span></span><span class="planet-tag">不同步</span><span class="cnt">${privateItems.length}</span><span class="ops"></span></div>`;
const _specials=tree.filter(n=>['失效待恢复','重复副本'].includes(n.title)&&(countBookmarks(n.children)>0||curFolder===n.id));
if(_specials.length){h+='<div class="side-special"><div class="side-special-t">❄ 冷宫区</div>';walk(_specials,0);h+='</div>'}
$('sideScroll').innerHTML=h;
if(!$('sideScroll').dataset.dropBound){$('sideScroll').dataset.dropBound='1';
const dropFolder=e=>e.target.closest?e.target.closest('.folder'):null;
let expandTimer=null,expandFid=null;
const cancelExpand=()=>{if(expandTimer)clearTimeout(expandTimer);expandTimer=null;expandFid=null};window._cancelExpand=cancelExpand;
$('sideScroll').addEventListener('dragenter',e=>{if(dragIds.length)e.preventDefault()});
$('sideScroll').addEventListener('dragover',e=>{if(!dragIds.length)return;e.preventDefault();
const el=dropFolder(e);
document.querySelectorAll('.folder.dragover').forEach(x=>{if(x!==el)x.classList.remove('dragover')});
if(el&&el.dataset.fid){e.dataTransfer.dropEffect='move';el.classList.add('dragover');
const fid=el.dataset.fid;
if(expandFid!==fid){cancelExpand();expandFid=fid;
const node=findFolder(fid);
let col={};try{col=JSON.parse(localStorage.bm_folder_collapsed||'{}')}catch(_){}
if(node&&col[fid]&&node.children.some(c=>c.type==='folder')){
expandTimer=setTimeout(()=>{expandTimer=null;
if(!dragIds.length||expandFid!==fid)return;
let c={};try{c=JSON.parse(localStorage.bm_folder_collapsed||'{}')}catch(_){}
if(!c[fid])return;c[fid]=false;localStorage.bm_folder_collapsed=JSON.stringify(c);
renderSide(); // 展开后不自动收起，避免拖走时布局跳动打扰
const el2=document.querySelector(`.folder[data-fid="${fid}"]`);
if(el2)el2.classList.add('dragover')},600)}}}
else{e.dataTransfer.dropEffect='none';cancelExpand()}});
$('sideScroll').addEventListener('dragleave',e=>{const el=dropFolder(e);
if(el&&!el.contains(e.relatedTarget)){el.classList.remove('dragover');if(expandFid===el.dataset.fid)cancelExpand()}
if(!$('sideScroll').contains(e.relatedTarget))cancelExpand()});
$('sideScroll').addEventListener('drop',async e=>{if(!dragIds.length)return;e.preventDefault();
const el=dropFolder(e);
document.querySelectorAll('.folder.dragover').forEach(x=>x.classList.remove('dragover'));
const ids=[...dragIds];clearDragState();
if(!el||!el.dataset.fid){toast('这是网页视图，不能放书签；请拖到左侧真实文件夹',true);return}
const fid=el.dataset.fid,fname=el.dataset.fname||'该文件夹';
const byId=new Map(allBookmarks().map(b=>[String(b.id),b]));
const moveIds=ids.filter(id=>{const b=byId.get(String(id));return b&&String(b.folderId)!==String(fid)});
if(!moveIds.length){toast(`已在「${fname}」里，未移动`,false,{undo:false});return}
if(await mutate('move_bookmarks',{ids:moveIds,folder_id:fid})){
moveIds.forEach(id=>selected.delete(id));render();
toast(`已移动 ${moveIds.length} 条到「${fname}」`)}})
/* 文件夹拖动：与书签拖入文件夹分开，靠 folderDragId 区分。
   目标行中间=移入该文件夹（dragover 强高亮「松手移入」），上下边缘=排到它前/后
   （横线指示；目标在其他父级时即跨级换父级+定位）。自身/子孙目标拒绝，防循环。 */
let folderDragId=null,folderDragParent=null,folderDragName='';
const clearFolderDrag=()=>{folderDragId=null;folderDragParent=null;folderDragName='';
document.querySelectorAll('.folder.fdragging,.folder.fdrop-before,.folder.fdrop-after,.folder.dragover')
.forEach(x=>x.classList.remove('fdragging','fdrop-before','fdrop-after','dragover'))};
window._clearFolderDrag=clearFolderDrag;
const folderIsDesc=(srcId,targetId)=>{const src=findFolder(srcId);if(!src)return true;
let bad=false;(function w(nodes){for(const n of nodes){if(n.type!=='folder')continue;
if(String(n.id)===String(targetId))bad=true;w(n.children)}})(src.children);return bad};
const folderDropMode=(e,el)=>{const r=el.getBoundingClientRect();
const ratio=r.height?(e.clientY-r.top)/r.height:.5;
return ratio<.28?'before':ratio>.72?'after':'into'};
const folderDropOk=(el,mode)=>!!el&&el.dataset.fid!==folderDragId
&&!folderIsDesc(folderDragId,el.dataset.fid)
&&!(mode==='into'&&String(el.dataset.fid)===String(folderDragParent));
$('sideScroll').addEventListener('dragstart',e=>{
const el=e.target.closest?e.target.closest('.folder[draggable=true][data-fid]'):null;
if(!el||sceneMode||dragIds.length)return;
if(e.target.closest('.ops,button')){e.preventDefault();return}
folderDragId=el.dataset.fid;folderDragParent=el.dataset.parent||'';
folderDragName=el.dataset.fname||'文件夹';
el.classList.add('fdragging');e.dataTransfer.effectAllowed='move';
try{e.dataTransfer.setData('text/plain','folder:'+folderDragId)}catch(_){}});
$('sideScroll').addEventListener('dragover',e=>{
if(!folderDragId)return;
const el=e.target.closest?e.target.closest('.folder[draggable=true][data-fid]'):null;
document.querySelectorAll('.folder.fdrop-before,.folder.fdrop-after,.folder.dragover')
.forEach(x=>{if(x!==el)x.classList.remove('fdrop-before','fdrop-after','dragover')});
const mode=el?folderDropMode(e,el):null;
if(!folderDropOk(el,mode)){e.dataTransfer.dropEffect='none';
if(el)el.classList.remove('fdrop-before','fdrop-after','dragover');return}
e.preventDefault();e.dataTransfer.dropEffect='move';
el.classList.toggle('dragover',mode==='into');
el.classList.toggle('fdrop-before',mode==='before');
el.classList.toggle('fdrop-after',mode==='after')});
$('sideScroll').addEventListener('dragleave',e=>{
const el=e.target.closest?e.target.closest('.folder[data-fid]'):null;
if(el&&!el.contains(e.relatedTarget))el.classList.remove('fdrop-before','fdrop-after','dragover')});
$('sideScroll').addEventListener('drop',async e=>{
if(!folderDragId)return;
const el=e.target.closest?e.target.closest('.folder[draggable=true][data-fid]'):null;
const mode=el?folderDropMode(e,el):null;
if(!folderDropOk(el,mode)){clearFolderDrag();return}
e.preventDefault();
const src=folderDragId,parent=folderDragParent,srcName=folderDragName;
const targetId=el.dataset.fid,targetName=el.dataset.fname||'文件夹';
const targetParent=el.dataset.parent||'';
clearFolderDrag();
if(mode!=='into'&&String(targetParent)===String(parent)){
/* 同级边缘=原排序逻辑，保留书签节点槽位 */
const sib=normalFolderSiblings(src);
if(!sib)return;
const ids=sib.ids.filter(id=>id!==src);
ids.splice(ids.indexOf(targetId)+(mode==='after'?1:0),0,src);
if(ids.join()===sib.ids.join())return;
if(await mutate('reorder_folders',{parent_id:parent||'root',ids}))
toast('文件夹顺序已保存（同步书签栏）');return}
if(mode==='into'){ /* 目标折叠时展开，免得移入后看不见以为丢了 */
let c={};try{c=JSON.parse(localStorage.bm_folder_collapsed||'{}')}catch(_){}
if(c[targetId]){c[targetId]=false;localStorage.bm_folder_collapsed=JSON.stringify(c)}}
if(await mutate('move_folder',{id:src,target_id:targetId,mode}))
toast(mode==='into'?`已把「${srcName}」移入「${targetName}」`
:`已把「${srcName}」移到「${targetName}」${mode==='before'?'前':'后'}`)});
$('sideScroll').addEventListener('dragend',clearFolderDrag)}
const sideEl=$('side');
sideEl.classList.remove('viewpanel');
sideEl.classList.toggle('nopanel',panelCollapsed);
const eb=$('expandBtn');if(eb){eb.textContent='⮞';eb.title='展开侧边栏';eb.style.display=(panelCollapsed||window.innerWidth<=700)?'flex':'none'}
const sb=$('settingsBtn');if(sb)sb.classList.toggle('on',curFolder==='settings');
document.querySelectorAll('#bottomnav button[data-panel]').forEach(b=>{
const p=b.dataset.panel;
const on=p==='home'?homeMode:p==='bookmarks'?(!homeMode&&(curFolder==='all'||curFolder==='root'||!!findFolder(curFolder))):p==='settings'?curFolder==='settings':p==='software'?curFolder==='software':(panel===p&&!homeMode);
b.className=on?(p==='views'?'onv':'on'):''});
const _prevMove=$('moveTarget').value;
$('moveTarget').innerHTML=pickableFolders().map(f=>`<option value="${f.id}">${'　'.repeat(f.depth)}${esc(f.title)}</option>`).join('');
if([...$('moveTarget').options].some(o=>o.value===_prevMove))$('moveTarget').value=_prevMove;
renderMoveMenu();
const _hb=document.querySelector('#bottomnav button[data-panel=home] small');if(_hb)_hb.textContent=folderStyle('__home__').title||'首页';
const _eh=$('edgeHover');if(_eh)_eh.style.display=(panelCollapsed&&window.innerWidth>700)?'block':'none'}
function toggleFolder(id){let c={};try{c=JSON.parse(localStorage.bm_folder_collapsed||'{}')}catch(e){}
c[id]=!c[id];localStorage.bm_folder_collapsed=JSON.stringify(c);renderSide()}
function expandAllFolders(collapse){const c={};
if(collapse){(function walk(nodes){for(const n of nodes){if(n.type!=='folder')continue;
if(n.children.some(x=>x.type==='folder'))c[n.id]=true;walk(n.children)}})(tree)}
localStorage.bm_folder_collapsed=JSON.stringify(c);renderSide()}
let _subModal=null;
function subEl(){return _subModal||$('list')}
function _lockModal(ov){const block=e=>{if(!e.target.closest('.submodal-body'))e.preventDefault()};ov.addEventListener('wheel',block,{passive:false});ov.addEventListener('touchmove',block,{passive:false});if(window._modalScrollY===undefined)window._modalScrollY=window.scrollY;document.body.style.top=(-window._modalScrollY)+'px';document.documentElement.classList.add('modal-open');document.body.classList.add('modal-open')}
function openSubModal(kind,title){closeSubModal();const ov=document.createElement('div');ov.className='submodal';ov.id='subModalOv';
ov.innerHTML=`<div class="submodal-box" role="dialog" aria-modal="true"><div class="submodal-head"><h3>${title}</h3><button onclick="closeSubModal()" title="关闭，回到设置">✕ 关闭</button></div><div class="submodal-body" id="subModalBody"></div></div>`;
ov.addEventListener('mousedown',e=>{if(e.target===ov)closeSubModal()});document.body.appendChild(ov);_lockModal(ov);
_subModal=$('subModalBody');
({backups:renderBackups,activity:renderActivity,import:renderImport,history:renderHistory}[kind]||(()=>{}))()}
function closeSubModal(){const ov=$('subModalOv');if(ov)ov.remove();_subModal=null;document.body.classList.remove('modal-open');document.documentElement.classList.remove('modal-open');document.body.style.top='';if(window._modalScrollY!==undefined){window.scrollTo(0,window._modalScrollY);window._modalScrollY=undefined}}
document.addEventListener('keydown',e=>{if(e.key==='Escape')closeSubModal()});
function pick(id){if(sceneMode&&['software','settings','history','activity','backups','import','private'].includes(id)){toast('只读登录，不能使用此功能',true);return}
if(curFolder==='settings'&&['backups','activity','import','history'].includes(id)){openSubModal(id,{backups:'💾 备份与恢复',activity:'📜 使用记录',import:'📥 导入书签',history:'🩺 检查记录'}[id]);return}homeMode=false;curFolder=id;levelOnly=false;lastSelIdx=null;clearSearchState();
if(isSmartView())setPanel('views');
else if(findFolder(id)||id==='root')setPanel('folders');
$('side').classList.remove('show');window.scrollTo(0,0);render()}
function folderStyle(id){return (meta.folder_styles||{})[id]||{}}
const SMART_VIEWS=['all','starred','frequent','never_opened','recent_add','recent_open','random','activity','history','source_follow'];
function isSmartView(){return SMART_VIEWS.includes(curFolder)||curFolder.startsWith('domain:')}
function openInfo(b){const o=(meta.opened||{})[b.url];const _ra=meta.open_reset_at||0;
const _f=typeof o==='number'?{count:1,last:o,events:[o]}:(o?{count:o.count||0,last:o.last||0,events:o.events||[]}:{count:0,last:0,events:[]});
if(_ra&&_f.last<=_ra)return{count:0,last:0,events:[]};
if(_ra)_f.events=_f.events.filter(t=>t>_ra);return _f}
function createdOf(b){return (meta.created||{})[b.url]||(meta.added||{})[b.url]||0}
function addedOf(b){return (meta.added||{})[b.url]||0} // 真实新收藏时间（导入种子时间不算）
function hoverTip(b){const t=createdOf(b),n=noteOf(b),L=[b.title||b.url];if(t)L.push('添加于 '+new Date(t*1000).toLocaleString('zh-CN',{hour12:false}));L.push('文件夹：'+(b.path||'未分组'));const d=domainOf(b.url);if(d)L.push('域名：'+d);if(n.note)L.push('备注：'+n.note);return esc(L.join('\n'))}

// ===== 搜索：布尔 not/or + 前缀路由 =====
const STATUS_WORDS={'失效':'dead','大概率失效':'likely_dead','连不上':'unreachable','被拦截':'blocked','正常':'ok','异常':'bad'};
function matchToken(b,t){
if(t.startsWith('domain:'))return domainOf(b.url).includes(t.slice(7));
if(t.startsWith('status:')){const v=t.slice(7);const st=statuses[b.url];
return STATUS_WORDS[v]==='bad'?!!BADGE[st]:st===(STATUS_WORDS[v]||v)}
if(t.startsWith('folder:'))return b.path.toLowerCase().includes(t.slice(7));
if(STATUS_WORDS[t]){const st=statuses[b.url];return STATUS_WORDS[t]==='bad'?!!BADGE[st]:st===STATUS_WORDS[t]}
return (b.title+' '+b.url+' '+b.path+' '+(noteOf(b).note||'')+' '+((meta.archive_texts||{})[b.url]||'')).toLowerCase().includes(t)||pinyinInitials(b.title).includes(t)}
function matchQuery(b,q){ // or 分组，组内 AND，not/- 排除下一词
return q.split(/\s+or\s+|\|\|/i).some(group=>{const toks=group.trim().split(/\s+/).filter(Boolean);
let neg=false;for(const raw of toks){const t=raw.toLowerCase();
if(t==='and')continue;
if(t==='not'||t==='-'){neg=true;continue}
const isNeg=neg||t.startsWith('-');neg=false;
const term=t.startsWith('-')?t.slice(1):t;if(!term)continue;
const hit=matchToken(b,term);if(isNeg?hit:!hit)return false}
return true})}
const ROUTES={'/g':q=>'https://www.google.com/search?q='+encodeURIComponent(q),
'/b':q=>'https://www.baidu.com/s?wd='+encodeURIComponent(q),
'/gh':q=>'https://github.com/search?q='+encodeURIComponent(q)};
function routeOf(raw){const m=(raw||'').trim().match(/^(\/gh|\/g|\/b)(?:\s+(.*))?$/i);
return m?{prefix:m[1].toLowerCase(),query:(m[2]||'').trim()}:null}
function searchEnter(raw){const q=(raw||'').trim();if(!q)return;
saveSearchHist(q);const sh=$('searchHist');if(sh)sh.style.display='none';
const r=routeOf(q);
if(r){const home={'/g':'https://www.google.com','/b':'https://www.baidu.com','/gh':'https://github.com'}[r.prefix];
window.open(r.query?ROUTES[r.prefix](r.query):home,'_blank','noopener');return}
$('q').value=q;const first=visible()[0];
if(first){const _fa=altUrlsOf(noteOf(first));if(_fa.length)openSmart(first.url,_fa,()=>markOpened(first.url),altNetOf(noteOf(first)));else{markOpened(first.url);window.open(first.url,'_blank','noopener')}}
else toast('没有匹配的书签',true)}
function visible(){let items=allBookmarks();
if(curFolder==='recent_add'){items=items.filter(b=>addedOf(b)).sort((a,b)=>addedOf(b)-addedOf(a))}
else if(curFolder==='recent_open'){items=items.filter(b=>openInfo(b).last).sort((a,b)=>openInfo(b).last-openInfo(a).last)}
else if(curFolder==='starred'){items=items.filter(b=>noteOf(b).starred)}
else if(curFolder==='source_follow'){items=items.filter(b=>{const n=noteOf(b);return n.source_url&&n.source_follow&&(!n.source_last||Date.now()/1000-n.source_last>30*86400)})}
else if(curFolder==='frequent'){items=items.filter(b=>openInfo(b).count).sort((a,b)=>openInfo(b).count-openInfo(a).count||openInfo(b).last-openInfo(a).last)}
else if(curFolder==='never_opened'){items=items.filter(b=>!openInfo(b).count&&!b.path.startsWith('回收站')&&!b.path.startsWith('失效待恢复')&&!b.path.startsWith('重复副本'))}
else if(curFolder.startsWith('domain:')){const d=curFolder.slice(7);items=items.filter(b=>domainOf(b.url).replace(/^www\./,'')===d)}
else if(curFolder==='random'){items=items.filter(b=>(randomIds||[]).includes(b.id))}
else if(curFolder==='history'){items=[]}
else if(curFolder!=='all'){const f=findFolder(curFolder);
if(f&&levelOnly&&f.children.some(c=>c.type==='folder')){items=items.filter(b=>String(b.folderId)===String(f.id))}
else if(f){const ids=new Set([String(f.id)]);(function collect(n){for(const c of n.children)if(c.type==='folder'){ids.add(String(c.id));collect(c)}})(f);
items=items.filter(b=>ids.has(String(b.folderId)))}
else items=items.filter(b=>String(b.folderId)===String(curFolder))}
const q=$('q').value.trim().toLowerCase();
if(q&&!routeOf(q)){items=items.filter(b=>matchQuery(b,q));
if(privateUnlocked&&localStorage.bm_search_include_trash==='1'&&$('statusFilter').value==='all'){
const trashHits=privateTrash.map(b=>({...b,id:'trash:'+b.id,trashId:b.id,path:'回收站',folderId:'__trash__'}))
.filter(b=>matchQuery(b,q));items=items.concat(trashHits)}
else items=items.filter(b=>!b.path.startsWith('回收站'))}
const sf=$('statusFilter').value;
if(sf==='bad')items=items.filter(b=>BADGE[statuses[b.url]]);
else if(sf==='dup'){const d=dupUrls();items=items.filter(b=>!isBadPath(b)&&d.has(normUrl(b.url)))}
else if(sf==='noted')items=items.filter(b=>(noteOf(b).note||'').trim());
else if(sf!=='all')items=items.filter(b=>(statuses[b.url]||'unknown')===sf);
const sort=$('sortSel').value,dir=sortDir()==='asc'?1:-1;
const cmp={
title:(a,b)=>a.title.localeCompare(b.title,'zh'),
domain:(a,b)=>domainOf(a.url).localeCompare(domainOf(b.url))||a.title.localeCompare(b.title,'zh'),
created:(a,b)=>(createdOf(a)||0)-(createdOf(b)||0),
recent_open:(a,b)=>openInfo(a).last-openInfo(b).last,
open_count:(a,b)=>openInfo(a).count-openInfo(b).count||openInfo(a).last-openInfo(b).last}[sort];
if(cmp)items=[...items].sort((a,b)=>dir*cmp(a,b));
return items}
function sortDir(){return localStorage.bm_sort_dir==='asc'?'asc':'desc'}
function syncSortChips(){const cur=$('sortSel').value;
const pick=$('sortPick');if(pick&&pick.value!==cur)pick.value=cur;
const db=$('sortDirBtn');if(db){db.textContent=sortDir()==='asc'?'↑':'↓';
db.style.display=cur==='default'?'none':''}
syncCustomSelects()}
function pickSort(v){const cur=$('sortSel').value;
if(v===cur&&v!=='default'){localStorage.bm_sort_dir=sortDir()==='asc'?'desc':'asc'}
else{$('sortSel').value=v;localStorage.bm_sort=v;
localStorage.bm_sort_dir=['title','domain'].includes(v)?'asc':'desc'}
syncSortChips();render()}
function canDrag(){const m=displayMode();
return (m==='cards'||m==='list')&&(curFolder==='root'||!!findFolder(curFolder))
&&!$('q').value.trim()&&$('statusFilter').value==='all'&&$('sortSel').value==='default'}
function canDragMove(){return !sceneMode&&window.innerWidth>700&&curFolder!=='private'}
function itemHtml(b,idx,forceMode){const st=statuses[b.url],bd=BADGE[st],d=domainOf(b.url),m=forceMode||displayMode(),n=noteOf(b);
const manualOk=st==='ok'&&!!(meta.status_override||{})[b.url];
const inferred=st==='ok'&&!manualOk&&!!(meta.status_inferred||{})[b.url];const changed=st==='likely_dead'&&!manualOk&&(meta.status_changed||{})[b.url];const bd2=changed?[changed.level==='risk'?'⚠️ 风险·内容已变慎点':'内容可能已变','b-likely_dead']:bd;
if(b.trashId)return `<div class="item">${faviconHtml(b)}<div class="info">
<a href="${esc(b.url)}" target="_blank" rel="noopener" title="${esc(b.title)}">${esc(b.title)||esc(b.url)}</a>
<div class="meta"><span class="domain">${esc(d)}</span><span>回收站</span></div></div>
<div class="acts" style="opacity:1"><button onclick="restoreTrash('${b.trashId}')">↩ 恢复</button>
<button onclick="delTrash('${b.trashId}')">🗑</button></div></div>`;
const _alts=altUrlsOf(n);
const titleLink=`<a href="${esc(b.url)}" target="_blank" rel="noopener" onclick="${_alts.length?`return openSmartBm(event,'${b.id}')`:`markOpened('${esc(b.url)}')`}" title="${hoverTip(b)}">${esc(b.title)||esc(b.url)}</a>`;
const starBtn=`<button type="button" class="starbtn ${n.starred?'on':''}" title="${n.starred?'取消星标':'星标收藏'}" onclick="event.stopPropagation();toggleStar('${b.id}')">${n.starred?'★':'☆'}</button>`;
const cb=`<input type="checkbox" title="选择（Shift 连选）" ${selected.has(b.id)?'checked':''} onclick="toggleSel(event,'${b.id}',${idx})">`;
const acts=`<div class="acts"><button title="更多操作" onclick="ctxMenu(event,'${b.id}')">⋯</button></div>`;
const seltag=selected.has(b.id)?'<span class="seltag">✓ 已选</span>':'';
const grip=canDragMove()?'<span class="grip" title="拖到左侧文件夹移动（多选后拖任意一条=整批移动）；同文件夹内拖动可排序">⠿</span>':'';
const open=`<div class="item ${selected.has(b.id)?'sel':''}" data-id="${b.id}" data-idx="${idx}"
${canDragMove()?'draggable="true"':''} onclick="cardClick(event,'${b.id}',${idx})" oncontextmenu="return ctxMenu(event,'${b.id}')">`;
const noteMark=n.note?`<span class="notemark" title="备注：${esc(n.note)}" onclick="event.stopPropagation();openDetail('${b.id}')">💬</span>`:'';
if(m==='title'||m==='minimal')return `${open}${seltag}${cb}${faviconHtml(b,n)}<div class="info"><div class="titlerow">${titleLink}${starBtn}</div></div>${noteMark}</div>`;
if(m==='compact')return `${open}${seltag}${cb}${faviconHtml(b,n)}
<div class="info"><div class="titlerow">${titleLink}${starBtn}</div>${n.note?`<span class="notesum compactnote" title="备注：${esc(n.note)}" onclick="event.stopPropagation();openDetail('${b.id}')">💬 ${esc(n.note)}</span>`:''}</div>
${d?`<span class="domain" style="color:var(--muted);font-size:.8rem;white-space:nowrap">${esc(d)}</span>`:''}
${bd||st==='ok'?(changed&&changed.level==='risk'?`<span class="statuswrap" data-tip="⚠️ 风险·内容已变慎点（域名可能已易主，不要轻易打开）" role="img" aria-label="风险·内容已变慎点" style="font-size:13px;line-height:1">⚠️</span>`:`<span class="statuswrap" data-tip="${esc(bd2?bd2[0]:manualOk?'正常（手动标记）':inferred?'正常（同域名推断：同站有正常条，本条被限流/拦截）':'正常')}" role="img" aria-label="链接状态"><span class="statusdot sd-${st}"></span></span>`):''}
<div class="acts"><button title="更多" onclick="ctxMenu(event,'${b.id}')">⋯</button></div></div>`;
const rating=(showRating()&&n.rating)?` <span style="color:#f59e0b" title="评分 ${n.rating}/5">${'★'.repeat(n.rating)}</span>`:'';
const note=n.note?`<div class="notesum" title="${esc(n.note)}">💬 ${esc(n.note)}</div>`:'';
const badgesHtml=b.path.startsWith('失效待恢复')&&st==='ok'?'<span class="badge b-recovered">已恢复</span>':b.path.startsWith('失效待恢复')&&st==='blocked'?'<span class="badge b-blocked">被拦截·待确认</span>':bd2?`<span class="badge ${bd2[1]}"${changed?` title="页面标题已变成「${esc(changed.page_title||'')}」${changed.level==='risk'?'，域名可能已易主，不要轻易打开':'，可能改版或易主，只弱提示'}；只提示不自动挪，确认没事可标记正常"`:''}>${bd2[0]}</span>`:inferred?'<span class="badge b-recovered" title="同站有正常条，本条被限流/拦截，推断正常">正常·同域名推断</span>':'';
const statusText=b.path.startsWith('失效待恢复')&&st==='ok'?(manualOk?'已恢复（手动标记正常）':inferred?'已恢复（同域名推断）':'已恢复'):b.path.startsWith('失效待恢复')&&st==='blocked'?'被拦截·待确认':bd2?(changed?(changed.level==='risk'?'⚠️ 风险·内容已变慎点（页面标题已变成「'+(changed.page_title||'')+'」，域名可能已易主，不要轻易打开，只提示）':'内容可能已变（页面标题已变成「'+(changed.page_title||'')+'」，可能改版或易主，弱提示）'):bd2[0]):st==='ok'?(manualOk?'正常（手动标记）':inferred?'正常（同域名推断：同站有正常条，本条被限流/拦截）':'正常'):'';
const cardDot=m==='cards'&&statusText?(changed&&changed.level==='risk'?`<span class="statuswrap" data-tip="${esc(statusText)}" role="img" aria-label="风险·内容已变慎点" style="font-size:13px;line-height:1">⚠️</span>`:`<span class="statuswrap" data-tip="${esc(statusText)}" role="img" aria-label="链接状态"><span class="statusdot sd-${st}"></span></span>`):'';
const openCnt=$('sortSel').value==='open_count'&&openInfo(b).count?`<span class="opencnt" title="打开次数：${openInfo(b).count} 次（仅统计管理网页内点击）">${openInfo(b).count}</span>`:'';
const favHtml=openCnt?`<span class="favcol">${faviconHtml(b,n)}${openCnt}</span>`:faviconHtml(b,n);
const metaHtml=`<div class="meta"><span class="metaline">${d?`<span class="domain" title="${esc(d)}">${esc(d.replace(/^www\./,''))}</span>`:''}${m==='cards'?sourceIconHtml(b):''}
${m==='cards'?'':badgesHtml}
</span>
<span class="metaline"><span class="mpath" title="${esc(b.path||'未分组')}">${b.path?folderSvg(false)+`<span class="mpathtext">${esc(m==='cards'?b.path.replace(/^📥 /,'').split(' / ').pop():b.path.replace(/^📥 /,''))}</span>`:pinSvg()+'<span class="mpathtext">未分组</span>'}</span>
${m!=='cards'&&createdOf(b)?`<span title="收藏时间">🕐 ${new Date(createdOf(b)*1000).toLocaleDateString('zh-CN')}</span>`:''}
${(meta.reminders||{})[b.url]?`<span title="待看提醒">⏰ ${new Date(meta.reminders[b.url].at*1000).toLocaleDateString('zh-CN')}</span>`:''}${cardDot}</span></div>`;
if(m==='list'){const _dot=changed&&changed.level==='risk'?`<span class="statuswrap" data-tip="⚠️ 风险·内容已变慎点（域名可能已易主，不要轻易打开）" role="img" aria-label="风险·内容已变慎点" style="font-size:13px;line-height:1">⚠️</span>`:`<span class="statuswrap" data-tip="${esc(statusText||'未检测')}" role="img" aria-label="链接状态"><span class="statusdot ${st?'sd-'+st:'sd-unknown'}"></span></span>`;
const _cnt=openInfo(b).count?`<span class="opencnt" title="打开次数：${openInfo(b).count} 次（仅统计管理网页内点击）">${openInfo(b).count}</span>`:'';
const _date=createdOf(b)?new Date(createdOf(b)*1000).toLocaleDateString('zh-CN'):'';
return `${open}${seltag}${cb}${grip}<span class="favcol">${faviconHtml(b,n)}${_cnt}</span>
<div class="info"><div class="titlerow">${titleLink}${starBtn}${sourceIconHtml(b)}${rating}</div>${note}</div>
<span class="lcol lcol-domain">${_dot}${d?`<span class="domain" title="${esc(d)}">${esc(d.replace(/^www\./,''))}</span>`:''}${badgesHtml}</span>
<span class="lcol lcol-folder"><span class="mpath" title="${esc(b.path||'未分组')}">${b.path?folderSvg(false)+`<span class="mpathtext">${esc(b.path.replace(/^📥 /,''))}</span>`:pinSvg()+'<span class="mpathtext">未分组</span>'}</span></span>
<span class="lcol lcol-date" title="收藏时间">${_date}</span>${acts}</div>`}
return `${open}${seltag}${cb}${grip}${favHtml}
<div class="info"><div class="titlerow">${titleLink}${starBtn}${m==='list'?sourceIconHtml(b):''}${rating}</div>${note}${metaHtml}</div>${acts}</div>`}
// 状态圆点自定义即时提示：命中区24px，悬停立刻显示，不用正中停留等原生title
let _stTip=null;
function hideStatusTip(){if(_stTip)_stTip.classList.remove('show')}
document.addEventListener('mouseover',e=>{const w=e.target.closest&&e.target.closest('.statuswrap');if(!w)return;
if(!_stTip){_stTip=document.createElement('div');_stTip.id='statustip';document.body.appendChild(_stTip)}
_stTip.textContent=w.dataset.tip||'';_stTip.classList.add('show');
const r=w.getBoundingClientRect(),tw=_stTip.offsetWidth,th=_stTip.offsetHeight;
let x=r.left+r.width/2-tw/2;x=Math.max(8,Math.min(x,innerWidth-tw-8));
let y=r.top-th-8;if(y<8)y=r.bottom+8;
_stTip.style.left=x+'px';_stTip.style.top=y+'px'});
document.addEventListener('mouseout',e=>{const w=e.target.closest&&e.target.closest('.statuswrap');if(w&&!w.contains(e.relatedTarget))hideStatusTip()});
document.addEventListener('scroll',hideStatusTip,true);
document.addEventListener('click',hideStatusTip,true);
const HOME_MODULES=[
{id:'frequent',title:'📈 最常打开',view:'frequent'},
{id:'starred',title:'⭐ 星标收藏',view:'starred'},
{id:'recent',title:'最近打开\n最近添加',view:null,group:'recent'},
{id:'discover',title:'从未打开\n随机翻旧账',view:null,group:'discover'},
{id:'todo',title:'📌 待处理',view:null},
{id:'domains',title:'🌐 按域名',view:null},
{id:'stickies',title:'📝 便签',view:null},
{id:'weather_today',title:'🌤 今日天气',view:null},
{id:'weather_forecast',title:'📆 近日预报',view:null},
{id:'calendar',title:'📅 今日黄历',view:null},
{id:'monthcal',title:'🗓 月历',view:null},
{id:'checklist',title:'✅ 待办',view:null},
{id:'countdown',title:'⏳ 倒计时',view:null},
{id:'hotlist',title:'🔥 热榜',view:null}];
/* 同类列表卡在首页模块里就是一个组合选项：一张卡、顶部切换看哪一页。
   设置标签分两行写全名，避免横向超行；卡片切换按钮仍用完整名称。 */
const HOME_GROUPS=[{id:'recent',label:'最近打开\n最近添加',members:['recent_open','recent_add'],defaultTab:'recent_add'},
{id:'discover',label:'从未打开\n随机翻旧账',members:['never_opened','random'],defaultTab:'never_opened'}];
const HOME_MEMBER_TITLES={recent_open:'🕐 最近打开',recent_add:'🆕 最近添加',never_opened:'💤 从未打开',random:'🎲 随机翻旧账'};
function homeTabs(){try{const v=JSON.parse(localStorage[hk('bm_home_tabs')]||'{}');return v&&typeof v==='object'?v:{}}catch(e){return{}}}
/* 合并卡整张共用一个展开/收起状态：两边各记各的会串（这边收起、切过去那边还展开着，高度也跳） */
function homeGroupOf(id){return HOME_GROUPS.find(g=>g.id===id||g.members.includes(id))}
function setGroupExpanded(g,on){const set=expandedMods();g.members.forEach(id=>on?set.add(id):set.delete(id));
localStorage[hk('bm_home_expanded')]=JSON.stringify([...set])}
function setHomeTab(gid,mid){const v=homeTabs();const prev=v[gid];v[gid]=mid;localStorage[hk('bm_home_tabs')]=JSON.stringify(v);
try{const g=HOME_GROUPS.find(x=>x.id===gid);const from=(prev&&g&&g.members.includes(prev))?prev:(g?g.members[0]:null);
if(g&&from&&from!==mid){setGroupExpanded(g,isExpanded(from));
window._expPin=window._expPin||{};if(isExpanded(mid)&&window._expPin[from])window._expPin[mid]=window._expPin[from];
else if(!isExpanded(mid))delete window._expPin[mid]}}catch(e){}
try{const s=mobOpen();s.add(mid);localStorage.bm_mob_open=JSON.stringify([...s])}catch(e){}
renderDashKeep([mid])}
function modTabsHtml(g,active){return `<span class="modtabs" role="tablist" aria-label="切换显示">${g.members.map(id=>
`<button type="button" role="tab" aria-selected="${id===active}" class="${id===active?'on':''}" onclick="setHomeTab('${g.id}','${id}')">${HOME_MEMBER_TITLES[id]||id}</button>`).join('')}</span>`}
function customCards(){return Array.isArray(meta.custom_cards)?meta.custom_cards:[]}
function allHomeModules(){return [...HOME_MODULES,...customCards().map(c=>({id:'custom:'+c.id,title:'🧩 '+c.name,view:null,custom:c}))]}
function migrateHomeGroupPrefs(oldIds){try{
const tabs=homeTabs();let tabsChanged=false;
const sizes=homeSizes(),cols=homeCols();let sizesChanged=false,colsChanged=false;
HOME_GROUPS.forEach(g=>{const ordered=oldIds.filter(id=>g.members.includes(id));if(!ordered.length)return;
const effective=ordered[0];
if(!(g.id in sizes)){sizes[g.id]=effective==='random'?'sm':modSize(effective);sizesChanged=true} /* 旧随机单卡固定小卡，残留大卡值不算实际效果 */
if(!(g.id in cols)){cols[g.id]=modCols(effective);colsChanged=true}
if(!g.members.includes(tabs[g.id])){tabs[g.id]=ordered.length===1?ordered[0]:effective;tabsChanged=true}});
if(tabsChanged)localStorage[hk('bm_home_tabs')]=JSON.stringify(tabs);
if(sizesChanged)localStorage[hk('bm_home_sizes')]=JSON.stringify(sizes);
if(colsChanged)localStorage[hk('bm_home_cols')]=JSON.stringify(cols)}catch(e){}}
function homeModules(){try{const v=JSON.parse(localStorage[hk('bm_home_modules')]||'null');
if(Array.isArray(v)){let ids=[];const seenGroups=new Set();
for(const id of v){if(id==='ranking'){if(!ids.includes('frequent')&&!v.includes('frequent'))ids.push('frequent')}
else if(id==='weather')ids.push('weather_today','weather_forecast');
else{const g=homeGroupOf(id);
if(g){if(!seenGroups.has(g.id)){seenGroups.add(g.id);ids.push(g.id)}}
else if(HOME_MODULES.some(m=>m.id===id)||(typeof id==='string'&&id.startsWith('custom:')))ids.push(id)}}
ids=[...new Set(ids)];
if(!localStorage.bm_home_v2){localStorage.bm_home_v2='1';if(!ids.includes('stickies'))ids.push('stickies')}
if(!localStorage.bm_monthcal1){localStorage.bm_monthcal1='1';const ci=ids.indexOf('calendar');if(ci>=0&&!ids.includes('monthcal'))ids.splice(ci+1,0,'monthcal')}
migrateHomeGroupPrefs(v);
if(JSON.stringify(ids)!==JSON.stringify(v))localStorage[hk('bm_home_modules')]=JSON.stringify(ids);
return ids}}catch(e){}
try{const tabs=homeTabs();if(!HOME_GROUPS[0].members.includes(tabs.recent)){tabs.recent='recent_add';localStorage[hk('bm_home_tabs')]=JSON.stringify(tabs)}}catch(e){}
return ['frequent','recent','todo','starred','stickies']}
const HOME_SIZE_DEFAULT={weather_today:'lg'}; /* 最常打开默认小卡，可在首页模块里改大卡 */
// 按小组件调研定档：大小只在能多一层信息时才可选；内容固定/拉宽无增益的模块固定小卡
// 待处理(几行)/按域名(chips换行)/近日预报(7天单列) 拉宽只是拉伸，故固定；合并卡默认10条，可选大小
const HOME_SIZE_FIXED={todo:'sm',domains:'sm',weather_forecast:'sm'};
function homeSizes(){try{if(!localStorage.bm_freq_small1){localStorage.bm_freq_small1='1';
const vf=JSON.parse(localStorage[hk('bm_home_sizes')]||'{}');if(vf&&typeof vf==='object'&&vf.frequent==='lg'){delete vf.frequent;localStorage[hk('bm_home_sizes')]=JSON.stringify(vf)}}
if(!localStorage.bm_hl_small1){localStorage.bm_hl_small1='1';
const v0=JSON.parse(localStorage[hk('bm_home_sizes')]||'{}');if(v0&&typeof v0==='object'&&'calendar' in v0){delete v0.calendar;localStorage[hk('bm_home_sizes')]=JSON.stringify(v0)}}
const v=JSON.parse(localStorage[hk('bm_home_sizes')]||'{}');return v&&typeof v==='object'?v:{}}catch(e){return{}}}
function modSize(id){if(HOME_SIZE_FIXED[id])return HOME_SIZE_FIXED[id];const v=homeSizes()[id];return v==='lg'||v==='sm'?v:(HOME_SIZE_DEFAULT[id]||'sm')}
/* 书签列表型模块可单排/双排（⚙首页模块里选，持久化）；默认保持现状：最常打开双排、其余单排。
   天气/黄历/月历/便签/热榜/待办清单/倒计时等非书签列表不加此选项 */
const HOME_COLS_MODS=new Set(['frequent','recent','discover','starred','todo']);
function isColsMod(id){return HOME_COLS_MODS.has(id)||String(id).startsWith('custom:')}
function homeCols(){try{const v=JSON.parse(localStorage[hk('bm_home_cols')]||'{}');return v&&typeof v==='object'?v:{}}catch(e){return{}}}
function modCols(id){const v=homeCols()[id];return v===1||v===2?v:(id==='frequent'?2:1)}
function openHomeCustomize(){const cur=homeModules();
const ALLMOD=allHomeModules();
/* 布局方案：电脑/手机两份草稿，切换保留未保存改动，保存各写各的键 */
let scheme=window.innerWidth<=700?'mob':'desk';
const _loadScheme=suf=>{const g=(b,d)=>{try{const v=JSON.parse(localStorage[b+'_'+suf]||localStorage[b]||'null');return v??d}catch(e){return d}};
return{ids:g('bm_home_modules',cur),sizes:g('bm_home_sizes',{}),cols:g('bm_home_cols',{})}};
const drafts={desk:_loadScheme('desk'),mob:_loadScheme('mob')};
/* 只保存真正改过的方案：另一端草稿可能是本页打开后对方新改的旧快照，无改动不回写免覆盖 */
const _norm=d=>({ids:d.ids,sizes:Object.fromEntries(ALLMOD.map(m=>[m.id,d.sizes[m.id]==='lg'?'lg':'sm'])),cols:Object.fromEntries(ALLMOD.filter(m=>isColsMod(m.id)).map(m=>[m.id,(d.cols[m.id]===1||d.cols[m.id]===2)?d.cols[m.id]:(m.id==='frequent'?2:1)]))});
const _initial={desk:JSON.stringify(_norm(drafts.desk)),mob:JSON.stringify(_norm(drafts.mob))};
const _sz=id=>drafts[scheme].sizes[id]==='lg'?'lg':'sm';
const _cl=id=>{const v=drafts[scheme].cols[id];return v===1||v===2?v:(id==='frequent'?2:1)};
const curSet=new Set(drafts[scheme].ids);
const ordered=[...drafts[scheme].ids.map(id=>ALLMOD.find(m=>m.id===id)).filter(Boolean),...ALLMOD.filter(m=>!curSet.has(m.id))];
showDlg('🏠 自定义首页模块',`<div class="hm-schemes"><span class="hm-scheme-label">布局方案：</span><button type="button" class="hm-scheme" data-scheme="desk">💻 电脑</button><button type="button" class="hm-scheme" data-scheme="mob">📱 手机</button><button type="button" id="hmCopy">复制到另一端</button><span class="hm-unsaved" id="hmUnsaved" hidden>● 未保存</span><span class="hm-note-inline">手机与电脑各存一份，互不影响；手机一列显示，次要模块默认折叠，点标题展开。</span></div>
<div class="hm-layout"><div class="hm-left"><div class="hm-listhead"><span class="hm-listtitle">模块列表</span><span class="helpq" id="hmHelpBtn" title="点击查看说明" role="button" tabindex="0" aria-expanded="false">?</span></div>
<div class="hm-help" id="hmHelp" hidden>勾选显示、拖动瓷砖排序；预览和首页是同一套排版（按编号填缝），摆成什么样首页就是什么样。双击瓷砖切换大小，列表里可选单排/双排；拖到预览下方隐藏区松开即隐藏。<br><b>小卡</b>占 1 列、<b>大卡</b>占 2 列，每种大小单独排内容，不是拉伸。<br><b>固定小卡</b>：内容固定、拉宽没增益，所以不能改大小。<br>待办/倒计时/热榜默认关，勾选才显示；数据存在服务器，换设备一致。<br><b>自定义卡片</b>：自己起名，选文件夹或单条书签拼一张卡，默认显示 6 条，展开在卡内滚动。<br><b>单排/双排</b>：书签列表型模块（最常打开/最近打开与添加/从未打开与随机/星标/待处理/自定义卡）可选条目排几列，预览瓷砖有标注，保存生效，桌面/手机各存一份。<br><b>单排/双排默认</b>：最常打开双排、其余单排。<br><b>隐藏</b>：把瓷砖拖到预览下方隐藏区松开即隐藏，不删数据，左侧开关可重新打开。<br><b>一键全开</b>：超过 6 条会三选——取消、只开前 6 条、全部打开。<br><b>合并卡</b>：「最近打开 / 最近添加」「从未打开 / 随机翻旧账」各是一个组合选项，勾选后首页显示一张卡，顶部切换看哪一页（记住上次看的）；取消勾选则整张卡不显示。</div>
<p style="margin:2px 0 10px"><button type="button" onclick="closeDlg().then(()=>editCustomCard())">＋ 新建自定义卡片（名称+选书签/文件夹）</button></p>
<div id="hmList">${ordered.map(m=>`<div class="hm_row" draggable="true" data-id="${m.id}" style="display:flex;gap:9px;align-items:center;font-size:15px;margin:6px 0;padding:5px 8px;border:1px solid var(--border);border-radius:9px;background:var(--card)">
<span class="hmgrip" title="拖动排序">${ICO_GRIP}</span>
<label style="flex:1;display:flex;gap:9px;align-items:center;cursor:pointer;min-width:0"><input type="checkbox" class="hm_mod" value="${m.id}" ${curSet.has(m.id)?'checked':''} style="width:auto"> <span class="hm-title">${m.title}</span></label><button type="button" class="hm_move" data-dir="-1" title="上移">↑</button><button type="button" class="hm_move" data-dir="1" title="下移">↓</button>${HOME_SIZE_FIXED[m.id]?`<span class="hmsize" data-size="sm"><span class="fixed-note" title="内容固定，拉宽无增益">固定小卡</span></span>`:`<span class="hmsize" data-size="${_sz(m.id)}"><button type="button" data-v="sm" class="${_sz(m.id)==='sm'?'on':''}">小</button><button type="button" data-v="lg" class="${_sz(m.id)==='lg'?'on':''}">大</button></span>`}${isColsMod(m.id)?`<span class="hmcols hmsize" data-cols="${_cl(m.id)}" title="条目排几列"><button type="button" data-v="1" class="${_cl(m.id)===1?'on':''}">单排</button><button type="button" data-v="2" class="${_cl(m.id)===2?'on':''}">双排</button></span>`:''}</div>`).join('')}</div></div><div class="hm-right" id="hmRight"><div class="hmpreview" id="hmPreview"></div><div class="hmempty-note" id="hmEmptyNote"></div><div class="hmhidezone" id="hmHideZone">🙈 拖到这里松开，隐藏此模块（不删数据，左侧开关可重新打开）</div></div></div>`,
async()=>{captureDraft();
for(const suf of['desk','mob']){if(JSON.stringify(_norm(drafts[suf]))===_initial[suf])continue;
localStorage['bm_home_modules_'+suf]=JSON.stringify(drafts[suf].ids);
localStorage['bm_home_sizes_'+suf]=JSON.stringify(drafts[suf].sizes);
localStorage['bm_home_cols_'+suf]=JSON.stringify(drafts[suf].cols)}
render();toast('首页模块已保存');return true});
document.querySelectorAll('.hmsize:not(.hmcols) button').forEach(b=>b.onclick=e=>{e.preventDefault();e.stopPropagation();const w=b.parentNode;w.dataset.size=b.dataset.v;w.querySelectorAll('button').forEach(x=>x.classList.toggle('on',x===b))});
document.querySelectorAll('.hmcols button').forEach(b=>b.onclick=e=>{e.preventDefault();e.stopPropagation();const w=b.parentNode;w.dataset.cols=b.dataset.v;w.querySelectorAll('button').forEach(x=>x.classList.toggle('on',x===b));renderPreview()});
$('dlgOk').textContent='保存';
const _hmHeights={},_hmRendered=new Set();document.querySelectorAll('.dashcard[data-mod]').forEach(c=>{const h=c.getBoundingClientRect().height;_hmHeights[c.dataset.mod]=h;_hmRendered.add(c.dataset.mod);const g=homeGroupOf(c.dataset.mod);if(g){_hmHeights[g.id]=h;_hmRendered.add(g.id)}});const _hmCur=new Set(cur);
const _hmEst={frequent:380,weather_forecast:300,weather_today:260,calendar:300,monthcal:340,stickies:160,todo:200,starred:300,domains:180,recent:430,discover:430,hotlist:300,countdown:160};
let _hmInit=false;const _hmDirtyCheck=()=>{try{captureDraft();return['desk','mob'].some(suf=>JSON.stringify(_norm(drafts[suf]))!==_initial[suf])}catch(e){return false}};
const _hmMarkDirty=()=>{const el=$('hmUnsaved');if(el&&_hmInit)el.hidden=!_hmDirtyCheck()};
const renderPreview=()=>{const pv=$('hmPreview');if(!pv)return;
try{if(_hmD.active||_hmD.pid!==null)_hmCleanup();else _hmRemoveGhosts()}catch(_){}
/* 与实际首页同算法模拟：实际列数 + dense packing + 按卡片真实高度(无实测用估值)缩放行跨度 */
const dg=document.querySelector('.dashgrid');
let cols=scheme==='mob'?1:3;
pv.style.width=scheme==='mob'?'100%':'';pv.style.maxWidth=scheme==='mob'?'260px':'';pv.style.margin=scheme==='mob'?'0 auto':'';
/* 手机预览紧凑瓷砖：不套桌面大卡高度，一屏多看几个模块 */
pv.style.gridAutoRows=scheme==='mob'?'68px':'';pv.style.rowGap=scheme==='mob'?'6px':'';pv.style.minWidth=scheme==='desk'&&window.innerWidth<=700?'520px':'';
if(scheme==='desk'&&window.innerWidth>700){if(dg){const t=getComputedStyle(dg).gridTemplateColumns.split(' ').filter(Boolean).length;if(t>0)cols=t}
else{const dw=($('dash')||document.querySelector('main')||{}).clientWidth||0;
/* 首页列数公式与 .dashgrid 的 auto-fill minmax(340px,1fr)+gap12 一致，不在首页打开弹窗也不猜 3 列 */
if(dw>0)cols=Math.max(1,Math.floor((dw+12)/352))}}
pv.style.gridTemplateColumns=`repeat(${cols},1fr)`;
const _checked=[...document.querySelectorAll('.hm_row')].filter(r=>r.querySelector('.hm_mod').checked);
/* 空判定按数据算，不只看首页有没有渲染出卡：不在首页打开弹窗时 dash 为空会全判空；
   星标看真实星标条数，按域名看同域名>=2 的域名数（与首页卡同口径） */
const _alive=allBookmarks().filter(b=>!b.path.startsWith('回收站')&&!b.path.startsWith('失效待恢复')&&!b.path.startsWith('重复副本'));
const _domCnt={};_alive.forEach(b=>{const d=domainOf(b.url).replace(/^www\./,'');if(d)_domCnt[d]=(_domCnt[d]||0)+1});
const _dataEmpty=id=>id==='starred'?!_alive.some(b=>noteOf(b).starred)
:id==='domains'?!Object.values(_domCnt).some(n=>n>=2):null;
/* 组合选项本身就是一张卡：预览只出一块瓷砖，空判定看组合卡是否已渲染 */
const _isEmpty=r=>{const de=_dataEmpty(r.dataset.id);if(de!==null)return de;
return !!dg&&_hmCur.has(r.dataset.id)&&!_hmRendered.has(r.dataset.id)};
const _emptyRows=_checked.filter(_isEmpty);
const _emptyWhy=id=>id==='starred'?'暂无星标书签，星标后自动出现':id==='domains'?'暂无同域名 2 条以上的站点，收藏多了自动出现':'暂无内容，有内容后自动出现';
const _note=$('hmEmptyNote');if(_note)_note.textContent=_emptyRows.length?'空模块（首页自动隐藏）：'+_emptyRows.map(r=>(((allHomeModules().find(x=>x.id===r.dataset.id)||{}).title||r.dataset.id).replace(/\n/g,' / '))+'（'+_emptyWhy(r.dataset.id)+'）').join('；'):'';
const _shown=_checked.filter(r=>!_isEmpty(r)).map(r=>{
const m=allHomeModules().find(x=>x.id===r.dataset.id)||{id:r.dataset.id,title:r.dataset.id};
const sz=r.querySelector('.hmsize').dataset.size;
let h=_hmHeights[m.id]||_hmEst[m.id]||280;
const _colsEl=r.querySelector('.hmcols');
if(!_hmHeights[m.id]&&homeGroupOf(m.id)&&(sz==='lg'||(_colsEl&&+_colsEl.dataset.cols===2)))h=260;
const _row=document.querySelector(`.hm_row[data-id="${m.id}"]`);const _c=_row&&_row.querySelector('.hmcols');
/* 预览里改了大小/单双排时实测高度已不对应，按列表重排的经验比例估新高度（保存回首页后以真实高度为准） */
if(_hmHeights[m.id]){let dir=0;
if(sz!==modSize(m.id))dir=sz==='lg'?1:-1;
else if(_c&&+_c.dataset.cols!==modCols(m.id))dir=+_c.dataset.cols===2?1:-1;
if(dir)h=Math.min(640,Math.max(90,dir>0?h*0.62+40:(h-40)/0.62))}
return{m,sz,h,colsLabel:_c?(_c.dataset.cols==='2'?'双排':'单排'):'',colSpan:(sz==='lg'&&cols>1)?2:1,
/* 行跨度与首页 layoutDashGrid 完全同一公式：ceil((真实高度+12)/8)；预览只是把 8px 行高
   缩成 2px、12px 间距缩成 3px（同比例），列数/列跨度/dense 填缝都与首页一致，
   CSS 网格排布只看跨度不看像素，所以预览落位=首页落位，所见即所得 */
rowSpan:scheme==='mob'?1:Math.max(1,Math.ceil((h+12)/8))}});
pv.innerHTML=_shown.map((it,idx)=>`<div class="hmtile ${it.colSpan>1?'lg':''}" style="grid-column:span ${it.colSpan};grid-row:span ${it.rowSpan}" data-id="${it.m.id}" data-h="${it.h}" data-rowspan="${it.rowSpan}" data-span="${it.colSpan}" title="${HOME_SIZE_FIXED[it.m.id]?'拖动排序 · 固定小卡':'拖动排序 · 双击切换大小'}"><span class="hmnum">${idx+1}</span>${it.m.title}${it.colsLabel?`<small class="hmcolstag">${it.colsLabel}</small>`:''}</div>`).join('')||'<div class="cnt" style="grid-column:1/-1;text-align:center">暂无显示模块</div>';
pv.querySelectorAll('.hmtile').forEach(t=>{
t.ondblclick=()=>{if(Date.now()<_hmD.suppressUntil||_hmD.active)return;
if(HOME_SIZE_FIXED[t.dataset.id])return;const row=document.querySelector(`.hm_row[data-id="${t.dataset.id}"]`);
row.querySelector(`.hmsize button[data-v="${row.querySelector('.hmsize').dataset.size==='lg'?'sm':'lg'}"]`).click();renderPreview()};
_hmBindTile(t,pv)});_hmMarkDirty()};
/* 预览拖动（指针事件）：整块可拖、拖影跟随指针、其他瓷砖 FLIP 让位、松手落位；
   鼠标移动 5px 启动，触摸长按 200ms 启动（先滑动判定为滚动弹窗，不误触）。
   关键：move/up/cancel 监听挂 window 而非瓷砖——拖动中瓷砖在 DOM 里被 insertBefore
   移动会丢失 pointer capture，事件挂瓷砖上会收不到后续 move/up，拖影卡死残留；
   任意时刻最多一个拖影，结束/取消/Esc/失焦/弹窗关闭全部清理 */
const _hmD={tile:null,ghost:null,pid:null,sx:0,sy:0,ox:0,oy:0,lx:0,ly:0,active:false,timer:0,overHide:false,suppressUntil:0,origNext:null,raf:0,bound:false,scrollVel:0,scrollFrac:0,coffx:0,coffy:0};
const _hmRemoveGhosts=()=>document.querySelectorAll('.hm-drag-ghost').forEach(g=>g.remove());
const _hideZoneOff=()=>{const hz=$('hmHideZone');if(hz){hz.classList.remove('show','over');
hz.textContent='🙈 拖到这里松开，隐藏此模块（不删数据，左侧开关可重新打开）'}};
const _hmTileName=t=>{const c=t.cloneNode(true);
c.querySelectorAll('.hmnum,.hmcolstag').forEach(x=>x.remove());return c.textContent.trim().replace(/\s*\n\s*/g,' / ')};
const _hmRenumber=pv=>{const tiles=[...pv.querySelectorAll('.hmtile:not(.hm-drag-ghost)')];
tiles.forEach((t,i)=>{const n=t.querySelector('.hmnum');if(n)n.textContent=i+1});
if(_hmD.ghost&&_hmD.tile){const gn=_hmD.ghost.querySelector('.hmnum');
if(gn)gn.textContent=tiles.indexOf(_hmD.tile)+1}};
/* 布局坐标（offset，不受 FLIP transform 影响），避免动画中测量抖动/误判插入位 */
const _hmRect=(pv,t)=>{const pr=pv.getBoundingClientRect();
const left=pr.left+t.offsetLeft,top=pr.top+t.offsetTop;
return{left,top,width:t.offsetWidth,height:t.offsetHeight,right:left+t.offsetWidth,bottom:top+t.offsetHeight}};
const _hmShowLine=()=>{const pv=$('hmPreview'),tile=_hmD.tile;if(!pv||!tile||tile.parentNode!==pv)return;
let line=pv.querySelector('.hm-insert-line');
if(!line){line=document.createElement('div');line.className='hm-insert-line';pv.appendChild(line)}
line.style.left=(tile.offsetLeft-6)+'px';line.style.top=tile.offsetTop+'px';
line.style.height=tile.offsetHeight+'px';line.style.opacity=_hmD.overHide?'.2':'1'};
const _hmFlip=(pv,mutate)=>{const tiles=[...pv.querySelectorAll('.hmtile:not(.hm-drag-ghost)')];
tiles.forEach(t=>{t.style.transition='none';t.style.transform=''});
void pv.offsetHeight;
const before=new Map(tiles.map(t=>[t,_hmRect(pv,t)]));mutate();
tiles.forEach(t=>{if(t===_hmD.tile)return;const b=before.get(t),a=_hmRect(pv,t);
const dx=b.left-a.left,dy=b.top-a.top;if(!dx&&!dy){t.style.transition='';return}
t.style.transform=`translate(${dx}px,${dy}px)`;
const tok=(t._hmFlipTok=(t._hmFlipTok||0)+1);
requestAnimationFrame(()=>{if(t._hmFlipTok!==tok)return;
t.style.transition='transform .2s cubic-bezier(.22,1,.36,1)';t.style.transform='';
setTimeout(()=>{if(t._hmFlipTok!==tok)return;t.style.transition='';t.style.transform=''},240)})})};
const _hmInsertAt=(pv,x,y,force)=>{const tile=_hmD.tile;if(!tile||tile.parentNode!==pv)return;
const all=[...pv.querySelectorAll('.hmtile:not(.hm-drag-ghost)')];
const cur=all.indexOf(tile),others=all.filter(t=>t!==tile);if(!others.length)return;
/* 最近插入点判定：每个可插入位（某瓷砖左缘=插它前面、末尾瓷砖右缘=插最后）
   按指针到该缘的距离打分，纵坐标钳进瓷砖高度内——压在高瓷砖中段时只看横向
   相对位置，过中心线即换到它后面，中间位能停准，不再停滞后跳过 */
/* 每位有两种表示：下个瓷砖左缘、或上个瓷砖右缘，取更近者——
   dense 下两者视觉位置不同，只看左缘会让「插到高瓷砖后面」够不着 */
const slots=Array.from({length:others.length+1},(_,i)=>({i,score:Infinity}));
let minTop=Infinity,maxBot=-Infinity;
others.forEach((t,i)=>{const r=_hmRect(pv,t);minTop=Math.min(minTop,r.top);maxBot=Math.max(maxBot,r.bottom);
const cy=(r.top+r.bottom)/2;
slots[i].score=Math.min(slots[i].score,Math.hypot(x-r.left,(y-cy)*0.72));
slots[i+1].score=Math.min(slots[i+1].score,Math.hypot(x-r.right,(y-cy)*0.72))});
let best=slots[0];for(const sl of slots)if(sl.score<best.score)best=sl;
/* 快甩直达：指针已越过全部瓷砖上/下界，直接首/末位，不依赖逐步移动事件累积 */
if(y>maxBot+24)best=slots[slots.length-1];else if(y<minTop-24)best=slots[0];
/* 稳定迟滞只管相邻位防抖（>6px）；跨位跳跃立即跟上，快拖不停短 */
const curSlot=slots.find(sl=>sl.i===cur);
if(best.i!==cur&&Math.abs(best.i-cur)===1&&curSlot&&!force&&best.score>curSlot.score-6){_hmShowLine();return}
if(best.i===cur){_hmShowLine();return}
const ref=best.i<others.length?others[best.i]:null;
_hmFlip(pv,()=>pv.insertBefore(tile,ref));_hmRenumber(pv);
requestAnimationFrame(_hmShowLine)};
const _hmEff=()=>([_hmD.lx+_hmD.coffx,_hmD.ly+_hmD.coffy]);
const _hmMoveGhost=()=>{const g=_hmD.ghost;if(!g)return;
const gw=g.offsetWidth,gh=g.offsetHeight;
const gx=Math.max(4,Math.min(window.innerWidth-gw-4,_hmD.lx-_hmD.ox));
const gy=Math.max(4,Math.min(window.innerHeight-gh-4,_hmD.ly-_hmD.oy));
g.style.transform=`translate(${gx}px,${gy}px) scale(1.02) rotate(-1deg)`};
const _hmAutoScroll=()=>{if(!_hmD.active)return;
const _sc=$('hmRight')||dlg;const r=_sc.getBoundingClientRect(),edge=84;
const vTop=Math.max(r.top,0),vBot=Math.min(r.bottom,window.innerHeight);let target=0;
if(_hmD.ly<vTop+edge)target=-Math.min(12,2.5+((vTop+edge-_hmD.ly)/edge)**2*10);
else if(_hmD.ly>vBot-edge)target=Math.min(12,2.5+((_hmD.ly-(vBot-edge))/edge)**2*10);
/* 速度平滑逼近目标（渐加速/渐减速），分数像素累积，避免一格一格跳 */
_hmD.scrollVel+=(target-_hmD.scrollVel)*0.18;
if(Math.abs(_hmD.scrollVel)<0.05&&!target)_hmD.scrollVel=0;
_hmD.scrollFrac+=_hmD.scrollVel;
const dy=Math.trunc(_hmD.scrollFrac);_hmD.scrollFrac-=dy;
if(dy){const before=_sc.scrollTop;_sc.scrollTop+=dy;
const pv=$('hmPreview');
if(pv&&!_hmD.overHide&&_sc.scrollTop!==before){const[ex,ey]=_hmEff();_hmInsertAt(pv,ex,ey,true)}}
_hmD.raf=requestAnimationFrame(_hmAutoScroll)};
const _hmActivate=(t,x,y)=>{if(_hmD.active||_hmD.tile!==t)return;
_hmRemoveGhosts();_hmD.active=true;
_hmD.origNext=t.nextSibling;
const r=t.getBoundingClientRect();_hmD.ox=x-r.left;_hmD.oy=y-r.top;_hmD.lx=x;_hmD.ly=y;_hmD.coffx=r.width/2-_hmD.ox;_hmD.coffy=r.height/2-_hmD.oy;
const g=t.cloneNode(true);g.classList.remove('pressing','drag-source');g.classList.add('hm-drag-ghost');
g.removeAttribute('title');g.style.width=r.width+'px';g.style.height=Math.min(r.height,104)+'px';_hmD.oy=Math.min(_hmD.oy,92);
g.style.transform='';g.style.transition='none';
dlg.appendChild(g);_hmD.ghost=g;_hmMoveGhost();
t.classList.remove('pressing');t.classList.add('drag-source');t.style.touchAction='none';
const pv=$('hmPreview');if(pv)pv.classList.add('drag-active');
const hz=$('hmHideZone');if(hz){hz.classList.add('show');
hz.textContent='🙈 松开隐藏「'+_hmTileName(t)+'」（不删数据，左侧开关可重新打开）'}
if(navigator.vibrate)try{navigator.vibrate(10)}catch(_){}
_hmShowLine();
cancelAnimationFrame(_hmD.raf);_hmD.raf=requestAnimationFrame(_hmAutoScroll)};
const _hmUnbind=()=>{if(!_hmD.bound)return;_hmD.bound=false;
window.removeEventListener('pointermove',_hmWinMove);
window.removeEventListener('pointerup',_hmWinUp);
window.removeEventListener('pointercancel',_hmWinCancel);
window.removeEventListener('blur',_hmWinBlur);
window.removeEventListener('touchmove',_hmWinTouchMove,{passive:false});
document.removeEventListener('keydown',_hmWinKey,true)};
const _hmCleanup=()=>{clearTimeout(_hmD.timer);cancelAnimationFrame(_hmD.raf);_hmUnbind();
_hmRemoveGhosts();
document.querySelectorAll('.hm-insert-line').forEach(l=>l.remove());
const pv=$('hmPreview');
if(pv){pv.classList.remove('drag-active');
pv.querySelectorAll('.hmtile').forEach(t=>{t.classList.remove('pressing','drag-source');
t.style.transform='';t.style.transition='';t.style.touchAction='';t._hmFlipTok=(t._hmFlipTok||0)+1});
_hmRenumber(pv)}
_hideZoneOff();
_hmD.tile=null;_hmD.ghost=null;_hmD.pid=null;_hmD.active=false;_hmD.overHide=false;_hmD.origNext=null;_hmD.scrollVel=0;_hmD.scrollFrac=0};
const _hmFinish=(cancelled)=>{const t=_hmD.tile;if(!t||!_hmD.active){_hmCleanup();return}
const pv=$('hmPreview');
if(cancelled&&pv&&t.parentNode===pv){const ref=(_hmD.origNext&&_hmD.origNext.parentNode===pv)?_hmD.origNext:null;
_hmFlip(pv,()=>pv.insertBefore(t,ref))}
const hide=_hmD.overHide&&!cancelled,id=t.dataset.id,name=_hmTileName(t);
_hmD.suppressUntil=Date.now()+200;_hmCleanup();
/* 松手落位：瓷砖轻缩回原尺寸（settle），不硬切 */
if(!hide&&t.parentNode){t.classList.remove('settle','landed');t.classList.add('nohover');void t.offsetWidth;
t.classList.add('settle','landed');
setTimeout(()=>{t.classList.remove('settle','landed','nohover')},700)}
if(hide){const row=document.querySelector(`.hm_row[data-id="${id}"]`);
if(row)row.querySelector('.hm_mod').checked=false;
renderPreview();_syncRowsFromTiles();
toast('已隐藏「'+name+'」，保存后生效；左侧开关可重新打开')}
else _syncRowsFromTiles()};
const _hmResetPress=()=>{clearTimeout(_hmD.timer);
if(_hmD.tile)_hmD.tile.classList.remove('pressing');
_hmCleanup()};
const _hmWinMove=e=>{const t=_hmD.tile;if(!t||_hmD.pid!==e.pointerId)return;
const _ce=e.getCoalescedEvents?e.getCoalescedEvents():null;const _lp=_ce&&_ce.length?_ce[_ce.length-1]:e;
_hmD.lx=_lp.clientX;_hmD.ly=_lp.clientY;
if(_hmD.active&&e.pointerType==='mouse'&&e.buttons===0){_hmFinish(false);return}
const dist=Math.hypot(e.clientX-_hmD.sx,e.clientY-_hmD.sy);
if(!_hmD.active){
if(e.pointerType==='mouse'){if(dist>4)_hmActivate(t,e.clientX,e.clientY);else return}
else{if(dist>10)_hmResetPress();return}}
e.preventDefault();_hmMoveGhost();
const hz=$('hmHideZone');let over=false;
if(hz){const r=hz.getBoundingClientRect();
over=e.clientX>=r.left&&e.clientX<=r.right&&e.clientY>=r.top&&e.clientY<=r.bottom;
hz.classList.toggle('over',over)}
_hmD.overHide=over;
const pv=$('hmPreview');if(!pv)return;
if(!over){const[ex,ey]=_hmEff();_hmInsertAt(pv,ex,ey)}else _hmShowLine()};
const _hmWinUp=e=>{if(!_hmD.tile||_hmD.pid!==e.pointerId)return;
if(_hmD.active){_hmD.lx=e.clientX;_hmD.ly=e.clientY;const pv=$('hmPreview');
if(pv&&!_hmD.overHide){const[ex,ey]=_hmEff();_hmInsertAt(pv,ex,ey,true)}_hmFinish(false)}else _hmResetPress()};
const _hmWinCancel=e=>{if(!_hmD.tile||_hmD.pid!==e.pointerId)return;
if(_hmD.active)_hmFinish(true);else _hmResetPress()};
const _hmWinBlur=()=>{if(_hmD.active)_hmFinish(true);else if(_hmD.pid!==null)_hmResetPress()};
const _hmWinTouchMove=e=>{if(_hmD.active)e.preventDefault()};
const _hmWinKey=e=>{if(e.key==='Escape'&&_hmD.active){e.preventDefault();e.stopPropagation();_hmFinish(true)}};
const _hmBindWindow=()=>{if(_hmD.bound)return;_hmD.bound=true;
window.addEventListener('pointermove',_hmWinMove);
window.addEventListener('pointerup',_hmWinUp);
window.addEventListener('pointercancel',_hmWinCancel);
window.addEventListener('blur',_hmWinBlur);
window.addEventListener('touchmove',_hmWinTouchMove,{passive:false});
document.addEventListener('keydown',_hmWinKey,true)};
const _hmBindTile=(t,pv)=>{
t.addEventListener('dragstart',e=>e.preventDefault());
t.addEventListener('contextmenu',e=>{if(_hmD.tile===t||_hmD.pid!==null)e.preventDefault()});
t.addEventListener('pointerdown',e=>{
if(e.pointerType==='mouse'&&e.button!==0)return;
/* 上一次拖动若异常残留，先全量清理再开始，保证最多一个拖影 */
if(_hmD.pid!==null||_hmD.active||document.querySelector('.hm-drag-ghost'))_hmCleanup();
_hmRemoveGhosts();
_hmD.tile=t;_hmD.pid=e.pointerId;_hmD.sx=e.clientX;_hmD.sy=e.clientY;
_hmD.lx=e.clientX;_hmD.ly=e.clientY;_hmD.active=false;_hmD.overHide=false;
t.classList.add('pressing');_hmBindWindow();
if(e.pointerType!=='mouse'){_hmD.timer=setTimeout(()=>{if(_hmD.tile===t&&_hmD.pid===e.pointerId)
_hmActivate(t,_hmD.lx,_hmD.ly)},220)}})};
const _syncRowsFromTiles=()=>{const pv=$('hmPreview'),list=$('hmList');if(!pv||!list)return;
const _tileIds=new Set([...pv.querySelectorAll('.hmtile')].map(x=>x.dataset.id));
[...pv.querySelectorAll('.hmtile')].forEach(x=>{const row=list.querySelector(`.hm_row[data-id="${x.dataset.id}"]`);if(row)list.appendChild(row)});
[...list.querySelectorAll('.hm_row')].filter(r=>r.querySelector('.hm_mod').checked&&!_tileIds.has(r.dataset.id)).forEach(r=>list.appendChild(r));
[...list.querySelectorAll('.hm_row')].filter(r=>!r.querySelector('.hm_mod').checked).forEach(r=>list.appendChild(r))};
const _layoutTiles=()=>{const pv=$('hmPreview');if(!pv)return;
const cols=window.innerWidth<=760?1:3;
pv.querySelectorAll('.hmtile').forEach(t=>{t.style.gridColumn='span '+Math.min(+t.dataset.span||1,cols);
t.style.gridRow='span '+(+t.dataset.rowspan||3)})};
/* 标题与取消/保存同一行右对齐，标题行吸顶，滚动始终可见（只此弹窗） */
dlg.classList.add('hmdlg');document.body.classList.add('hm-open');dlg.addEventListener('close',()=>document.body.classList.remove('hm-open'),{once:true});
const _head=document.createElement('div');_head.className='hmhead';
dlg.insertBefore(_head,dlg.firstChild);
_head.appendChild($('dlgTitle'));
const _row=dlg.querySelector('.row');if(_row)_head.appendChild(_row);
renderPreview();
document.querySelectorAll('.hm_mod').forEach(c=>c.onchange=()=>{renderPreview();
if(c.checked){const t=document.querySelector(`.hmtile[data-id="${c.value}"]`);
if(t){t.scrollIntoView({block:'nearest',behavior:'smooth'});t.classList.remove('flash');void t.offsetWidth;t.classList.add('flash')}}});
document.querySelectorAll('.hm_move').forEach(b=>b.onclick=e=>{e.preventDefault();e.stopPropagation();
const row=b.closest('.hm_row'),dir=+b.dataset.dir,sib=dir<0?row.previousElementSibling:row.nextElementSibling;
if(!sib)return;row.parentNode.insertBefore(row,dir<0?sib:sib.nextSibling);renderPreview()});
document.querySelectorAll('.hmsize:not(.hmcols) button').forEach(b=>b.addEventListener('click',()=>setTimeout(renderPreview,0)));
(function(){const title=$('dlgTitle');let sx,sy,ox,oy,drag=false;
title.onpointerdown=e=>{const r=dlg.getBoundingClientRect();drag=true;sx=e.clientX;sy=e.clientY;ox=r.left;oy=r.top;
dlg.style.position='fixed';dlg.style.margin='0';dlg.style.left=ox+'px';dlg.style.top=oy+'px';title.setPointerCapture(e.pointerId)};
title.onpointermove=e=>{if(!drag)return;dlg.style.left=Math.max(0,ox+e.clientX-sx)+'px';dlg.style.top=Math.max(8,oy+e.clientY-sy)+'px'};
title.onpointerup=()=>drag=false})();
function captureDraft(){const rows=[...document.querySelectorAll('.hm_row')];
drafts[scheme].ids=rows.filter(r=>r.querySelector('.hm_mod').checked).map(r=>r.dataset.id);
drafts[scheme].order=rows.map(r=>r.dataset.id);
rows.forEach(r=>{drafts[scheme].sizes[r.dataset.id]=r.querySelector('.hmsize').dataset.size;
const c=r.querySelector('.hmcols');if(c)drafts[scheme].cols[r.dataset.id]=+c.dataset.cols})}
function applyDraft(){const list=$('hmList');const d=drafts[scheme];const set=new Set(d.ids);
const order=d.order||[...d.ids,...ALLMOD.filter(m=>!set.has(m.id)).map(m=>m.id)];
order.forEach(id=>{const r=list.querySelector(`.hm_row[data-id="${id}"]`);if(r)list.appendChild(r)});
document.querySelectorAll('.hm_row').forEach(r=>{r.querySelector('.hm_mod').checked=set.has(r.dataset.id);
const sz=r.querySelector('.hmsize:not(.hmcols)');if(sz&&!HOME_SIZE_FIXED[r.dataset.id]){sz.dataset.size=_sz(r.dataset.id);
sz.querySelectorAll('button').forEach(x=>x.classList.toggle('on',x.dataset.v===sz.dataset.size))}
const c=r.querySelector('.hmcols');if(c){c.dataset.cols=_cl(r.dataset.id);
c.querySelectorAll('button').forEach(x=>x.classList.toggle('on',+x.dataset.v===+c.dataset.cols))}});
document.querySelectorAll('.hm-scheme').forEach(b=>{const on=b.dataset.scheme===scheme;
b.style.background=on?'var(--accent)':'';b.style.color=on?'#fff':'';b.style.fontWeight=on?'700':''});
renderPreview()}
document.querySelectorAll('.hm-scheme').forEach(b=>b.onclick=()=>{if(b.dataset.scheme===scheme)return;
captureDraft();scheme=b.dataset.scheme;applyDraft()});
(function(){const hb=$('hmHelpBtn'),hp=$('hmHelp');if(!hb||!hp)return;
const toggle=()=>{hp.hidden=!hp.hidden;hb.setAttribute('aria-expanded',String(!hp.hidden))};
hb.onclick=e=>{e.stopPropagation();toggle()};
hb.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();toggle()}};
if(window._hmHelpKey)document.removeEventListener('keydown',window._hmHelpKey,true);
window._hmHelpKey=e=>{const p=$('hmHelp');if(e.key==='Escape'&&p&&!p.hidden){e.preventDefault();e.stopPropagation();
p.hidden=true;const b=$('hmHelpBtn');if(b){b.setAttribute('aria-expanded','false');b.focus()}}};
document.addEventListener('keydown',window._hmHelpKey,true)})();
$('hmCopy').onclick=async()=>{captureDraft();const other=scheme==='desk'?'mob':'desk';
const _from=scheme==='desk'?'电脑':'手机',_to=other==='desk'?'电脑':'手机';
if(!await confirmDlg(`把${_from}方案复制到${_to}，覆盖${_to}现在的布局？`,'复制并覆盖','复制布局',true,null,
`复制后切到${_to}方案，点保存才生效；取消不改任何东西。`))return;
drafts[other]=JSON.parse(JSON.stringify(drafts[scheme]));scheme=other;applyDraft();
toast(`已复制到${_to}方案，可继续改，点保存生效`)};
applyDraft();_hmInit=true;_hmMarkDirty();
let dragRow=null;document.querySelectorAll('.hm_row').forEach(row=>{
row.addEventListener('dragstart',e=>{if(e.target.closest('.hmsize')){e.preventDefault();return}dragRow=row;requestAnimationFrame(()=>row.classList.add('dragging'));
e.dataTransfer.effectAllowed='move';try{e.dataTransfer.setData('text/plain',row.dataset.id)}catch(_){}});
row.addEventListener('dragend',()=>{row.classList.remove('dragging');dragRow=null;
document.querySelectorAll('.hm_row.drop-before,.hm_row.drop-after').forEach(x=>x.classList.remove('drop-before','drop-after'));renderPreview()});
row.addEventListener('dragleave',()=>row.classList.remove('drop-before','drop-after'));
row.addEventListener('dragover',e=>{if(!dragRow||dragRow===row)return;e.preventDefault();e.dataTransfer.dropEffect='move';
const r=row.getBoundingClientRect(),before=e.clientY<r.top+r.height/2;
document.querySelectorAll('.hm_row.drop-before,.hm_row.drop-after').forEach(x=>{if(x!==row)x.classList.remove('drop-before','drop-after')});
row.classList.toggle('drop-before',before);row.classList.toggle('drop-after',!before);
row.parentNode.insertBefore(dragRow,before?row:row.nextSibling)})})}
async function homeData(kind,action,extra){const r=await fetch('/api/home-data',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({kind,action,...(extra||{})})});
const d=await r.json().catch(()=>({}));if(r.ok){meta[kind]=d[kind];const mod={todos:'checklist',countdowns:'countdown'}[kind];if(document.querySelector('.dashgrid'))renderDashKeep(mod?[mod]:[...document.querySelectorAll('.dashcard')].map(c=>c.dataset.mod).filter(m=>m.startsWith('custom:')));else render();return d}toast(d.error||'保存失败',true);return null}
function addTodo(){const v=$('todoNew').value.trim();if(v)homeData('todos','add',{text:v})}
function addCountdown(){const t=$('cdTitle').value.trim(),d=$('cdDate').value;
if(!t||!d){toast('填名称和日期',true);return}homeData('countdowns','add',{title:t,date:d})}
function hotSource(){const v=localStorage.bm_hot_source;return ['weibo','zhihu','baidu','toutiao','ithome'].includes(v)?v:'baidu'}
function setHotSource(v){localStorage.bm_hot_source=v;window._hot=null;if(document.querySelector('.dashgrid'))renderDashKeep(['hotlist']);else render()}
let _hotInflight=null;
function loadHot(force){if(_hotInflight&&!force)return _hotInflight;
_hotInflight=_loadHot(force).finally(()=>{_hotInflight=null});return _hotInflight}
async function _loadHot(force){const el=$('hotBody');if(!el)return;const src=hotSource();
let cached=null;try{cached=JSON.parse(localStorage['bm_hot_cache_'+src]||'null')}catch(e){}
if(!cached&&window._hot&&window._hot.src===src)cached=window._hot.d;
const cachedAt=cached&&(cached.fetched_at||cached.updated);
if(cached&&cached.items&&cached.items.length){fillHot(cached,src);
if(!force&&cachedAt&&Date.now()/1000-cachedAt<600)return}
try{const d=await (await fetch('/api/hotlist?source='+src,force?{cache:'no-cache'}:undefined)).json();window._hot={src,d};
try{localStorage['bm_hot_cache_'+src]=JSON.stringify(d)}catch(e){}
fillHot(d,src)}catch(e){if(cached&&cached.items&&cached.items.length)return;
const cur=$('hotBody');if(cur)cur.innerHTML='<div class="cnt">热榜加载失败 <a onclick="loadHot(true)">重试</a></div>'}}
function fillHot(d,src){const cur=$('hotBody');if(!cur||hotSource()!==src)return;
if(!d.items||!d.items.length){cur.innerHTML=`<div class="cnt">${esc(d.error||'热榜暂时抓不到')} <a onclick="window._hot=null;loadHot(true)">重试</a></div>`;return}
const exp=isExpanded('hotlist');const items=exp?d.items:d.items.slice(0,8);
cur.innerHTML=`<div class="modlist">${items.map((x,i)=>`<div class="hotrow"><span class="no">${i+1}</span><a href="${esc(x.url)}" target="_blank" rel="noopener" title="${esc(x.title)}">${esc(x.title)}</a>${x.hot?`<span class="hot">${esc(String(x.hot))}</span>`:''}</div>`).join('')}</div>
<div class="cnt" style="margin-top:6px">${esc(d.source||'')}${d.fetched_at?' · 更新于 '+new Date(d.fetched_at*1000).toLocaleTimeString('zh-CN',{hour:'2-digit',minute:'2-digit',hour12:false}):''}</div>`;
queueDashLayout()}
document.addEventListener('visibilitychange',()=>{if(document.visibilityState!=='visible')return;if(!$('hotBody'))return;const at=window._hot&&window._hot.d&&(window._hot.d.fetched_at||window._hot.d.updated);if(!at||Date.now()/1000-at>600)loadHot()});
function customCardItems(c,alive){const byUrl=new Map(alive.map(b=>[b.url,b]));const out=[],seen=new Set();
for(const u of c.urls||[]){const b=byUrl.get(u);if(b&&!seen.has(u)){seen.add(u);out.push(b)}}
const fids=new Set(c.folder_ids||[]);
if(fids.size){const walk=(nodes,fid)=>{for(const n of nodes){
if(n.type==='bookmark'){if(fids.has(fid)&&!seen.has(n.url)){seen.add(n.url);const b=byUrl.get(n.url);if(b)out.push(b)}}
else walk(n.children||[],fids.has(fid)?fid:n.id)}};walk(tree,'root')}
if(c.sort==='freq')out.sort((a,b)=>openInfo(b).count-openInfo(a).count||openInfo(b).last-openInfo(a).last);
else if(c.sort==='recent')out.sort((a,b)=>openInfo(b).last-openInfo(a).last||openInfo(b).count-openInfo(a).count);
return out}
function editCustomCard(id){const c=id?customCards().find(x=>x.id===id):null;
const selF=new Set(c?c.folder_ids||[]:[]),selU=new Set(c?c.urls||[]:[]);
const bms=allBookmarks().filter(b=>!b.path.startsWith('回收站'));
showDlg(c?'编辑自定义卡片':'新建自定义卡片',`<label>卡片名称${helpBtn('自定义卡片','选<b>文件夹</b>=整夹（含子文件夹）书签都进卡片，文件夹里增删会自动跟随；选<b>书签</b>=只放勾选的几条。<br>默认显示 6 条，「展开全部」在卡内滚动。数据存服务器。')}</label><input id="cc_name" name="bm-cc-name" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')" placeholder="如：工作常用 / 摸鱼专区" value="${esc(c?c.name:'')}">
<label>排序方式</label><select id="cc_sort">${[['orig','原顺序（默认）'],['freq','点击频次（打开次数多在前）'],['recent','最近打开（最近打开在前）']].map(([v,t])=>`<option value="${v}" ${(c&&c.sort||'orig')===v?'selected':''}>${t}</option>`).join('')}</select>
<label>选文件夹（整夹书签都进卡片，含子文件夹）</label><div class="scenefolders">${normalFolders().map(f=>`<label style="padding-left:${8+Math.max(0,f.depth-1)*18}px"><input type="checkbox" class="cc_folder" value="${f.id}" ${selF.has(f.id)?'checked':''}><span>${esc(f.title.replace(/^📥 /,''))}</span></label>`).join('')}</div>
<label>选书签（可搜索勾选）</label><input id="cc_search" name="bm-cc-search" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')" placeholder="搜索书签标题/域名过滤">
<div class="scenefolders" id="cc_bms" style="margin-top:6px">${bms.map(b=>`<label class="cc_bm" data-s="${esc((b.title+' '+domainOf(b.url)).toLowerCase())}"><input type="checkbox" class="cc_url" value="${esc(b.url)}" ${selU.has(b.url)?'checked':''}><span>${esc(b.title)||esc(b.url)} <small class="cnt">${esc(domainOf(b.url))}</small></span></label>`).join('')}</div>
${c?`<p><button type="button" class="danger" onclick="delCustomCard('${c.id}')">删除这张卡片</button></p>`:''}`,
async()=>{const name=$('cc_name').value.trim();if(!name){toast('请填卡片名称',true);return false}
const folder_ids=[...document.querySelectorAll('.cc_folder:checked')].map(x=>x.value);
const urls=[...document.querySelectorAll('.cc_url:checked')].map(x=>x.value);
if(!folder_ids.length&&!urls.length){toast('请至少选一个文件夹或书签',true);return false}
const d=await homeData('custom_cards',c?'update':'add',{id:c?c.id:null,name,folder_ids,urls,sort:$('cc_sort').value});
if(d&&!c){const nc=(d.custom_cards||[])[(d.custom_cards||[]).length-1];
if(nc){const ids=homeModules();if(!ids.includes('custom:'+nc.id)){ids.push('custom:'+nc.id);localStorage[hk('bm_home_modules')]=JSON.stringify(ids)}}render()}
return !!d});
$('cc_search').addEventListener('input',e=>{const q=e.target.value.trim().toLowerCase();
document.querySelectorAll('.cc_bm').forEach(el=>el.style.display=!q||el.dataset.s.includes(q)||el.querySelector('input').checked?'':'none')})}
async function delCustomCard(id){if(!await confirmDlg('删除这张自定义卡片？书签本身不受影响。','删除','删除卡片',true))return;
await homeData('custom_cards','delete',{id});closeDlg()}
async function openMany(items,label,confirmOver){if(!items.length)return;
/* >6 条三选：取消 / 只开前 6 条 / 全部打开（N 条）；文件夹/模块全开与批量打开共用此入口，口径一致 */
if(items.length>(confirmOver||6)){const choice=await confirmDlg(`「${label}」共 ${items.length} 条，一次打开 ${items.length} 个标签页，浏览器可能拦截弹窗。可以只开前 6 条，或全部打开。`,`全部打开（${items.length} 条）`,'一键全开',false,'只开前 6 条');
if(!choice)return;if(choice==='alt')items=items.slice(0,6)}
let blocked=0;
for(const b of items){const w=window.open(b.url,'_blank');if(w){try{w.opener=null}catch(e){}markOpened(b.url)}else blocked++}
toast(blocked?`已打开 ${items.length-blocked} 个，${blocked} 个被浏览器拦截：请在地址栏弹窗提示里允许本站弹窗，再点一次`
:`已打开 ${items.length} 个标签页`,!!blocked)}
async function openCustomCard(id){const c=customCards().find(x=>x.id===id);if(!c)return;
const alive=allBookmarks().filter(b=>!b.path.startsWith('回收站')&&!b.path.startsWith('失效待恢复')&&!b.path.startsWith('重复副本'));
await openMany(customCardItems(c,alive),c.name,6)}
function helpBtn(title,html){return `<span class="helpq" title="点击查看说明" onclick="event.stopPropagation();showHelp('${title}',this.dataset.h)" data-h="${esc(html)}">?</span>`}
function helpBtnPop(title,html){return `<span class="helpq" title="点击查看说明" role="button" tabindex="0" aria-label="${title}说明" onclick="event.stopPropagation();showHelpPop('${title}',this.dataset.h)" data-h="${esc(html)}">?</span>`}
function showHelpPop(title,html){document.querySelectorAll('.helppop').forEach(e=>{try{e.close()}catch(_){}e.remove()});
const d=document.createElement('dialog');d.className='helppop';
d.innerHTML=`<div class="helppopcard"><h4>💡 ${esc(title)}</h4><div class="helpbody">${html}</div><div class="row"><button type="button" class="primary">知道了</button></div></div>`;
d.onclick=e=>{if(e.target===d||e.target.closest('button'))d.close()};
d.addEventListener('close',()=>d.remove());
document.body.appendChild(d);d.showModal()}
function showHelp(title,html){showDlg('💡 '+title,`<div class="helpbody">${html}</div>`,async()=>true);
$('dlgOk').textContent='知道了';$('dlgCancel').style.display='none'}
function rankRange(){const v=localStorage.bm_rank_range;
return v==='30d'||v==='all'?v:'7d'} /* 旧值 week 迁移为近7天滚动窗口，非自然周 */
function renderDashKeep(except){const old={};document.querySelectorAll('.dashcard').forEach(c=>{if(!except.includes(c.dataset.mod))old[c.dataset.mod]=c});
const y=window.scrollY;renderDash();try{enhanceSelects();syncCustomSelects()}catch(e){}
document.querySelectorAll('.dashcard').forEach(c=>{const o=old[c.dataset.mod];if(o&&o!==c)c.replaceWith(o)});
layoutDashGrid();window.scrollTo(0,y);queueDashLayout();
requestAnimationFrame(()=>{if(Math.abs(window.scrollY-y)>1)window.scrollTo(0,y)})}
function setRankRange(v){localStorage.bm_rank_range=v;renderDashKeep(['frequent'])}
function rankingRows(alive,limit){const range=rankRange();
const since=Date.now()/1000-(range==='30d'?30:7)*86400;
const byUrl=new Map();
for(const b of alive){if(byUrl.has(b.url))continue;const o=openInfo(b);
const n=range==='all'?o.count:(o.events||[]).filter(t=>t>=since).length;
if(n>0)byUrl.set(b.url,{b,n,last:o.last})}
const rows=[...byUrl.values()].sort((x,y)=>y.n-x.n||y.last-x.last);return limit?rows.slice(0,limit):rows}
function refreshStickiesCard(){const cardEl=document.querySelector('.dashcard[data-mod=stickies]');
if(!cardEl){renderDash();queueDashLayout();return}
const y=window.scrollY,exp=isExpanded('stickies'),total=(meta.stickies||[]).length;
const h4=cardEl.querySelector('h4');
if(h4){const more=h4.querySelector('.more');
const label=exp?'收起':(total>3?'展开全部（'+total+'）':'');
if(more){more.textContent=label;more.style.display=label?'':'none'}
else if(label)h4.insertAdjacentHTML('beforeend',`<span class="more" onclick="toggleExpand('stickies')">${label}</span>`)}
[...cardEl.children].forEach(el=>{if(el!==h4)el.remove()});
cardEl.insertAdjacentHTML('beforeend',stickiesHtml(exp?0:3));
queueDashLayout();requestAnimationFrame(()=>window.scrollTo(0,y))}
async function stickyAct(action,id,text,color){const r=await fetch('/api/stickies',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({action,id,text,color})});
const d=await r.json().catch(()=>({}));if(r.ok){meta.stickies=d.stickies;refreshStickiesCard()}else toast('便签保存失败',true)}
function addSticky(){const v=$('stickyNew').value.trim();if(v)stickyAct('add',null,v)}
function editSticky(id){const it=(meta.stickies||[]).find(x=>x.id===id);if(!it)return;
showDlg('编辑便签',`<label>内容</label><textarea id="st_text" name="bm-sticky-text" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')" rows="4">${esc(it.text)}</textarea>`,
async()=>{await stickyAct('update',id,$('st_text').value);return true})}
async function delSticky(id){if(await confirmDlg('删除这条便签？','删除','删除便签',true))stickyAct('delete',id)}
function copySticky(id){const it=(meta.stickies||[]).find(x=>x.id===id);if(it)navigator.clipboard.writeText(it.text).then(()=>toast('已复制'))}
const STICKY_COLORS={yellow:'#eab308',green:'#22c55e',blue:'#3b82f6',pink:'#ec4899',purple:'#a855f7',orange:'#f97316'};
function cycleStickyColor(id){const it=(meta.stickies||[]).find(x=>x.id===id);if(!it)return;
const keys=['',...Object.keys(STICKY_COLORS)];const next=keys[(keys.indexOf(it.color||'')+1)%keys.length];
stickyAct('color',id,null,next)}
function stickyTime(t){if(!t)return'';const d=new Date(t*1000),now=new Date();
const same=d.toDateString()===now.toDateString();
return same?d.toLocaleTimeString('zh-CN',{hour:'2-digit',minute:'2-digit',hour12:false})
:(d.getMonth()+1)+'/'+d.getDate()+' '+d.toLocaleTimeString('zh-CN',{hour:'2-digit',minute:'2-digit',hour12:false})}
function stickiesHtml(limit){const all=[...(meta.stickies||[])].sort((a,b)=>(b.pinned-a.pinned)||(b.updated-a.updated));const items=limit?all.slice(0,limit):all;
return `<div class="stickynew"><input id="stickyNew" name="bm-sticky-new" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')" placeholder="记一条…回车保存（事件看板 / 跨端传文本）" onkeydown="if(event.key==='Enter')addSticky()"><button class="primary" onclick="addSticky()" style="min-height:38px">＋</button></div>`+
(items.map(it=>{const lines=String(it.text||'').split('\n');const head=lines[0],rest=lines.slice(1).join('\n');
return `<div class="stickycard${it.pinned?' pinned':''}" style="--sc:${STICKY_COLORS[it.color]||'var(--accent)'}">
${it.pinned?'<span class="pinmark" title="已置顶">📌</span>':''}
<div class="st-main"><div class="st-t">${esc(head)}</div>
${rest?`<div class="st-b">${esc(rest)}</div>`:''}</div>
<span class="st-time">${stickyTime(it.updated||it.created)}</span>
<span class="stickyops"><a onclick="stickyAct('pin','${it.id}')" title="${it.pinned?'取消置顶':'置顶'}">📌</a><a onclick="cycleStickyColor('${it.id}')" title="换颜色">🎨</a><a onclick="copySticky('${it.id}')" title="复制">📋</a><a onclick="editSticky('${it.id}')" title="编辑">✏️</a><a onclick="delSticky('${it.id}')" title="删除">🗑</a></span></div>`}).join('')
||'<div class="cnt">暂无便签，记一条当事件看板/跨端传文本</div>')}
const WMO={0:'☀️ 晴',1:'🌤 晴间多云',2:'⛅ 多云',3:'☁️ 阴',45:'🌫 雾',48:'🌫 雾凇',51:'🌦 毛毛雨',53:'🌦 毛毛雨',55:'🌦 毛毛雨',56:'🌦 冻毛毛雨',57:'🌦 冻毛毛雨',61:'🌧 小雨',63:'🌧 中雨',65:'🌧 大雨',66:'🌧 冻雨',67:'🌧 冻雨',71:'🌨 小雪',73:'🌨 中雪',75:'🌨 大雪',77:'🌨 雪粒',80:'🌦 阵雨',81:'🌧 阵雨',82:'⛈ 暴雨',85:'🌨 阵雪',86:'🌨 阵雪',95:'⛈ 雷阵雨',96:'⛈ 雷阵雨伴冰雹',99:'⛈ 雷阵雨伴冰雹'};
function windDir(d){if(d==null)return'';return['北风','东北风','东风','东南风','南风','西南风','西风','西北风'][Math.round(d/45)%8]}
function aqiText(a){if(a==null)return'';return a<=50?'优':a<=100?'良':a<=150?'轻度污染':a<=200?'中度污染':a<=300?'重度污染':'严重污染'}
function groupWarnings(ws,loc){const groups=new Map();
for(const w of ws||[]){const label=(w.title||'').replace(/^.*?发布/,'')||w.title;
let area=((w.title||'').match(/^(.*?)气象台发布/)||[])[1]||'';
area=area.replace(/^.*?(省|自治区)/,'');
const cityCore=((loc&&loc.city)||'').replace(/市$/,'');
if(cityCore&&area.startsWith(cityCore+'市'))area=area.slice(cityCore.length+1);
if(!groups.has(label))groups.set(label,{label,areas:[],url:w.url,time:w.time});
const g=groups.get(label);if(area&&!g.areas.includes(area))g.areas.push(area)}
return [...groups.values()]}
function warnHtml(d,loc,expanded){const gs=groupWarnings(d.warnings,loc);if(!gs.length)return'';
if(!expanded)return `<div class="wxwarn">⚠️ ${gs.map(g=>`<a href="${esc(g.url)}" target="_blank" rel="noopener">${esc(g.label)}${g.areas.length>1?' ×'+g.areas.length:''}</a>${g.areas.length?'（'+esc(g.areas.slice(0,3).join('、'))+(g.areas.length>3?'等':'')+'）':''}`).join('；')}</div>`;
return gs.map(g=>`<div class="wxwarn">⚠️ <a href="${esc(g.url)}" target="_blank" rel="noopener">${esc(g.label)}${g.areas.length>1?' ×'+g.areas.length:''}</a>${g.areas.length?'<br>'+esc(g.areas.join('、')):''}<br><span class="cnt">${esc(g.time||'')} · 中央气象台</span></div>`).join('')}
function wxDragScroll(el){if(!el||el._drag)return;el._drag=true;let down=false,sx=0,sl=0,moved=false;
el.addEventListener('pointerdown',e=>{down=true;moved=false;sx=e.clientX;sl=el.scrollLeft;el.classList.add('dragging')});
el.addEventListener('pointermove',e=>{if(!down)return;const dx=e.clientX-sx;
if(Math.abs(dx)>3)moved=true;el.scrollLeft=sl-dx});
const up=()=>{down=false;el.classList.remove('dragging')};
el.addEventListener('pointerup',up);el.addEventListener('pointerleave',up)}
function weatherTargets(){return [$('weatherTodayBody'),$('weatherForecastBody')].filter(Boolean)}
let _wxInflight=null;
function loadWeather(force){if(_wxInflight&&!force)return _wxInflight;
_wxInflight=_loadWeather(force).finally(()=>{_wxInflight=null});return _wxInflight}
async function _loadWeather(force){const targets=weatherTargets();if(!targets.length)return;
let loc=null;try{loc=JSON.parse(localStorage.bm_weather_loc||'null')}catch(e){}
if(!loc){targets.forEach(el=>el.innerHTML='<div class="cnt">正在获取所在城市…</div>');autoWeatherLoc();return}
const cacheKey='bm_weather_cache_'+[loc.lat,loc.lon,loc.city||loc.name||'',loc.district||''].join('|');
let cached=null;try{cached=JSON.parse(localStorage[cacheKey]||'null')}catch(e){}
if(cached&&cached.current){renderWeather(cached,loc);
if(!force&&cached.fetched_at&&Date.now()/1000-cached.fetched_at<1800)return}
try{const q=new URLSearchParams({lat:loc.lat,lon:loc.lon,city:loc.city||loc.name||'',admin:loc.admin||'',district:loc.district||''});
const r=await fetch('/api/weather?'+q,force?{cache:'no-cache'}:undefined);const d=await r.json();
if(d.error||!d.current)throw new Error(d.error||'no data');
try{localStorage[cacheKey]=JSON.stringify(d)}catch(e){}
renderWeather(d,loc)}catch(e){if(cached&&cached.current)return;
weatherTargets().forEach(el=>el.innerHTML='<div class="cnt">天气加载失败，稍后刷新</div><button onclick="loadWeather(true)">重试</button>');queueDashLayout()}}
function renderWeather(d,loc){const expanded=isExpanded('weather_today'),wxLg=modSize('weather_today')==='lg';
try{
const c=d.current,dy=d.daily,hr=d.hourly;
let hours='';
if(expanded&&hr&&hr.time){const _n=new Date();const nowH=_n.getFullYear()+'-'+String(_n.getMonth()+1).padStart(2,'0')+'-'+String(_n.getDate()).padStart(2,'0')+'T'+String(_n.getHours()).padStart(2,'0');
let i=hr.time.findIndex(t=>t.slice(0,13)>=nowH);if(i<0)i=0;
hours='<div class="wxhour" id="wxHour">'+hr.time.slice(i,i+24).map((t,k)=>`<div class="wh"><div>${k===0?'现在':t.slice(11,16)}</div><div class="ic">${(WMO[hr.weather_code[i+k]]||'').split(' ')[0]}</div><b>${Math.round(hr.temperature_2m[i+k])}°</b>${hr.precipitation_probability&&hr.precipitation_probability[i+k]!=null?`<div class="pp">💧${hr.precipitation_probability[i+k]}%</div>`:''}</div>`).join('')+'</div>'}
let days='',todayLine='';
if(dy&&dy.time){todayLine=`最高 ${Math.round(dy.temperature_2m_max[0])}° · 最低 ${Math.round(dy.temperature_2m_min[0])}°${dy.precipitation_probability_max&&dy.precipitation_probability_max[0]!=null?' · 降水概率 '+dy.precipitation_probability_max[0]+'%':''}`;
if(true){const wkMin=Math.min(...dy.temperature_2m_min),wkMax=Math.max(...dy.temperature_2m_max),span=Math.max(wkMax-wkMin,1);
days=dy.time.slice(0,7).map((t,i)=>{const lo=dy.temperature_2m_min[i],hi=dy.temperature_2m_max[i];
const left=((lo-wkMin)/span*100).toFixed(1),width=Math.max((hi-lo)/span*100,4).toFixed(1);
const wd=i===0?'今天':'周'+'日一二三四五六'[new Date(t+'T12:00').getDay()];
return `<div class="wxday"><span class="wd">${wd}</span><span class="wi" title="${WMO[dy.weather_code[i]]||''}">${(WMO[dy.weather_code[i]]||'').split(' ')[0]}</span><span class="wp">${dy.precipitation_probability_max&&dy.precipitation_probability_max[i]!=null?'💧'+dy.precipitation_probability_max[i]+'%':''}</span><span class="wl">${Math.round(lo)}°</span><span class="wxbar"><i style="left:${left}%;width:${width}%"></i></span><span class="wh2">${Math.round(hi)}°</span></div>`}).join('')}}
else if(d.cma_daily&&d.cma_daily[0]){const x=d.cma_daily[0];todayLine=`最高 ${esc(x.high??'')}° · 最低 ${esc(x.low??'')}°`;
days=d.cma_daily.slice(0,7).map(x=>`<div class="wxday"><span class="wd">${esc((x.date||'').slice(5))}</span><span style="flex:1">${esc(x.dayText||'')} / ${esc(x.nightText||'')}</span><span class="wl">${esc(x.low??'')}°</span><span class="wh2">${esc(x.high??'')}°</span></div>`).join('')}

let precipHtml='',adviceHtml='';
if(expanded&&hr&&hr.time){const _n2=new Date();const nowH2=_n2.getFullYear()+'-'+String(_n2.getMonth()+1).padStart(2,'0')+'-'+String(_n2.getDate()).padStart(2,'0')+'T'+String(_n2.getHours()).padStart(2,'0');
let i2=hr.time.findIndex(t=>t.slice(0,13)>=nowH2);if(i2<0)i2=0;
const slice12=hr.time.slice(i2,i2+12);
const probs=slice12.map((t,k)=>hr.precipitation_probability?hr.precipitation_probability[i2+k]:null);
const mms=slice12.map((t,k)=>hr.precipitation?hr.precipitation[i2+k]:null);
const maxProb=Math.max(...probs.filter(v=>v!=null),0);
const peakK=probs.indexOf(maxProb);
const totalMm=mms.filter(v=>v!=null).reduce((a,b)=>a+b,0);
precipHtml=`<div class="wx-precip"><div class="ph"><span>🌧 未来 12 小时降水趋势</span><span>最高概率 ${maxProb}%${peakK>=0&&maxProb>0?' · '+slice12[peakK].slice(11,16)+' 最明显':''}${totalMm>0?' · 预计约 '+totalMm.toFixed(1)+'mm':''}</span></div>
<div class="bars">${slice12.map((t,k)=>`<div class="bar" title="${t.slice(11,16)} 降水概率 ${probs[k]??'—'}%${mms[k]!=null?' · '+mms[k]+'mm':''}"><i style="height:${Math.max((probs[k]||0)/100*26,2)}px"></i><small>${k%3===0?t.slice(11,13)+'时':''}</small></div>`).join('')}</div></div>`;
const feel=c.apparent_temperature!=null?c.apparent_temperature:c.temperature_2m;
const hi=dy&&dy.temperature_2m_max?dy.temperature_2m_max[0]:feel,lo=dy&&dy.temperature_2m_min?dy.temperature_2m_min[0]:feel;
const windMax=Math.max(c.wind_speed_10m||0,...slice12.map((t,k)=>hr.wind_speed_10m?hr.wind_speed_10m[i2+k]||0:0));
const uv=dy&&dy.uv_index_max?dy.uv_index_max[0]:null;
const aqiV=d.aqi&&d.aqi.us_aqi!=null?d.aqi.us_aqi:null;
const cloth=feel==null?'按体感增减衣物':feel<0?'羽绒服+保暖内衣，帽子手套别落下':feel<6?'厚外套/棉服，内搭毛衣':feel<12?'外套+长袖，早晚加一层':feel<18?'薄外套或长袖，温差大带一件备用':feel<24?'长袖/薄衫舒适':feel<29?'短袖透气，注意补水':'短袖+防晒，避开正午暴晒';
const clothExtra=[maxProb>=40?'带伞，鞋选防滑防水的':'',windMax>=28?'风大，防风外套更稳妥':'',uv!=null&&uv>=6?'紫外线强，涂防晒/戴帽':'',lo!=null&&hi!=null&&hi-lo>=10?'昼夜温差 '+(Math.round(hi-lo))+'°，洋葱式穿法':''].filter(Boolean).join('；');
const snow=[71,73,75,77,85,86].includes(c.weather_code)||slice12.some((t,k)=>[71,73,75,77,85,86].includes(hr.weather_code[i2+k]));
const travel=snow?'有降雪，路面易滑，开车慢行留车距，能公共交通优先':maxProb>=70?'降水概率高，出行预留时间，低洼路段慢行':maxProb>=40?'可能下雨，带伞，出门前再看一眼逐时':windMax>=35?'大风，骑行注意横风，高空坠物路段绕行':aqiV!=null&&aqiV>150?'空气较差，户外久留戴口罩，运动改室内':aqiV!=null&&aqiV>100?'空气一般，敏感人群减少户外久留':'天气对出行影响不大，正常安排';
const warnN=groupWarnings(d.warnings,loc).length;
adviceHtml=`<div class="wx-advice"><div><b>👕 穿衣建议</b>${cloth}${clothExtra?'；'+clothExtra:''}</div>
<div><b>🚗 出行建议</b>${travel}${warnN?'；另有 '+warnN+' 条气象预警，见上方':''}</div></div>`}
const aqi=d.aqi&&d.aqi.us_aqi!=null?`AQI ${Math.round(d.aqi.us_aqi)} ${aqiText(d.aqi.us_aqi)}${expanded&&d.aqi.pm2_5!=null?' · PM2.5 '+Math.round(d.aqi.pm2_5):''}`:'';
const detail=[c.apparent_temperature!=null?'体感 '+Math.round(c.apparent_temperature)+'°':'',
c.relative_humidity_2m!=null?'湿度 '+Math.round(c.relative_humidity_2m)+'%':'',
c.wind_speed_10m!=null?windDir(c.wind_direction_10m)+' '+Math.round(c.wind_speed_10m)+'km/h':'',aqi].filter(Boolean).join(' · ');
const srcNote=loc.src==='ip'?' · <span style="color:#b45309">IP定位，可能有偏差</span>':loc.src==='geo'?' · 📍浏览器定位':'';
const chips=detail.split(' · ').filter(Boolean).map(x=>`<span class="wx-chip">${x}</span>`).join('');
const metrics=[['体感',c.apparent_temperature!=null?Math.round(c.apparent_temperature)+'°':''],
['湿度',c.relative_humidity_2m!=null?Math.round(c.relative_humidity_2m)+'%':''],
['风',c.wind_speed_10m!=null?windDir(c.wind_direction_10m)+' '+Math.round(c.wind_speed_10m)+'km/h':''],
['空气',aqi],['日出日落',dy&&dy.sunrise?dy.sunrise[0].slice(11,16)+' / '+dy.sunset[0].slice(11,16):''],
['紫外线',dy&&dy.uv_index_max?Math.round(dy.uv_index_max[0])+'':'']].filter(x=>x[1])
.map(x=>`<div class="wx-metric"><small>${x[0]}</small><b>${x[1]}</b></div>`).join('');
const locLine=`<div class="wx-loc"><span>📍 ${esc(loc.name||'')}${loc.admin?' · '+esc(loc.admin):''}${srcNote}</span>
<span><a onclick="setWeatherCity(true)">换城市</a> · <a onclick="setWeatherCity()">${loc.src==='ip'?'定位更准':'定位'}</a></span></div>`;
const srcLine=`<div class="wx-src">数据来源：${esc(d.source||'Open-Meteo 多模式预报 · 中央气象台预警')}</div>`;
const todayEl=$('weatherTodayBody'),forecastEl=$('weatherForecastBody');
if(todayEl)todayEl.innerHTML=warnHtml(d,loc,expanded)
+`<div class="wx-hero">${locLine}
<div class="wx-top"><div class="wx-temp">${c.temperature_2m!=null?Math.round(c.temperature_2m)+'°':''}</div>
<div class="wx-cond"><b>${WMO[c.weather_code]||esc((d.cma_now||{}).weather||'')}</b>
${todayLine?`<div class="wx-range">${todayLine}</div>`:''}</div>
${metrics?`<div class="wx-metrics">${metrics}</div>`:''}</div>
${chips?`<div class="wx-chips">${chips}</div>`:''}</div>`
+hours+precipHtml+adviceHtml
+(expanded&&dy&&dy.sunrise?`<div class="wx-detail" style="margin-top:8px">🌅 ${dy.sunrise[0].slice(11,16)} 日出 · 🌇 ${dy.sunset[0].slice(11,16)} 日落${dy.uv_index_max?' · 紫外线 '+Math.round(dy.uv_index_max[0]):''}</div>`:'')
+srcLine;
if(forecastEl)forecastEl.innerHTML=locLine+(days||'<div class="cnt">暂无预报数据</div>')
+(dy&&dy.sunrise?`<div class="wx-detail" style="margin-top:8px">🌅 ${dy.sunrise[0].slice(11,16)} 日出 · 🌇 ${dy.sunset[0].slice(11,16)} 日落${dy.uv_index_max?' · 紫外线 '+Math.round(dy.uv_index_max[0]):''}</div>`:'')
+srcLine;
wxDragScroll($('wxHour'));queueDashLayout();
}catch(e){}}
function saveWeatherLoc(name,lat,lon,admin,src,city,district){localStorage.bm_weather_loc=JSON.stringify({name,lat,lon,admin:admin||'',src:src||'manual',city:city||name,district:district||''});loadWeather()}
function parseAddr(address,displayName,name){address=address||{};
const parts=(displayName||'').split(',').map(x=>x.trim()).filter(x=>x&&x!=='中国');
const admin=address.state||parts.find(x=>/(省|自治区)$/.test(x))||'';
let district=address.city_district||address.district||address.county||'';
let city=address.city||address.town||'';
const cityPart=parts.find(x=>/市$/.test(x)&&x!==name);
if(city&&/(区|县)$/.test(city)){if(!district)district=city;city=cityPart||''}
if(!city)city=cityPart||name||'';
if(!district&&name&&/(区|县)$/.test(name)&&name!==city)district=name;
if(district===city)district='';
return{city,district,admin}}
async function reverseGeo(lat,lon){
try{const r=await fetch(`https://nominatim.openstreetmap.org/reverse?lat=${lat}&lon=${lon}&format=jsonv2&addressdetails=1&accept-language=zh-CN&zoom=14`);
const d=await r.json();const a=parseAddr(d.address,d.display_name,d.name);
if(a.city||a.district)return a}catch(e){}
try{const r=await fetch(`https://api.bigdatacloud.net/data/reverse-geocode-client?latitude=${lat}&longitude=${lon}&localityLanguage=zh`);
const d=await r.json();let district='';
const adm=((d.localityInfo||{}).administrative||[]).slice().sort((a,b)=>(b.order||0)-(a.order||0));
for(const x of adm){if(x.name&&/(区|县)$/.test(x.name)&&x.name!==d.city){district=x.name;break}}
return{city:d.city||d.locality||'',district,admin:d.principalSubdivision||''}}catch(e){}
return{city:'',district:'',admin:''}}
async function geoWeatherLoc(src){navigator.geolocation.getCurrentPosition(async p=>{
const{latitude:lat,longitude:lon}=p.coords;const a=await reverseGeo(lat,lon);
const name=a.district?(a.city?a.city+'·'+a.district:a.district):(a.city||'当前位置');
saveWeatherLoc(name,lat,lon,a.admin,src||'geo',a.city,a.district)},
()=>ipWeatherLoc(),{timeout:8000,maximumAge:300000,enableHighAccuracy:true})}
async function ipWeatherLoc(){try{const r=await fetch('/api/ip-loc');const d=await r.json();
if(d.name){saveWeatherLoc(d.name,d.lat,d.lon,d.admin,'ip',d.name,'');return}}catch(e){}
weatherTargets().forEach(el=>el.innerHTML='<div class="cnt">没能自动定位到城市</div><button onclick="setWeatherCity()">📍 定位</button> <button onclick="setWeatherCity(true)">手动设城市</button>')}
function autoWeatherLoc(){
const geo=()=>{if(!navigator.geolocation)return ipWeatherLoc();geoWeatherLoc('geo')};
if(navigator.permissions&&navigator.permissions.query)
navigator.permissions.query({name:'geolocation'}).then(st=>{st.state==='denied'?ipWeatherLoc():geo()}).catch(geo);
else geo()}
async function searchWeatherCity(){const q=($('wx_q')||{}).value?.trim();const box=$('wx_results');if(!box)return;
if(!q){box.innerHTML='<div class="cnt">输入城市或区县名，如：郑州、金水区、深圳南山</div>';return}
box.innerHTML='<div class="cnt">搜索中…</div>';window._wxResults=[];
try{const r=await fetch('https://nominatim.openstreetmap.org/search?format=jsonv2&addressdetails=1&limit=8&accept-language=zh-CN&countrycodes=cn&q='+encodeURIComponent(q));
const list=await r.json();
window._wxResults=(list||[]).map(x=>{const a=parseAddr(x.address,x.display_name,x.name);
return{name:a.district?(a.city?a.city+'·'+a.district:a.district):(x.name||a.city),lat:+x.lat,lon:+x.lon,
admin:a.admin,city:a.city,district:a.district,
label:(x.display_name||'').replace(/, 中国$/,'')}})}catch(e){}
if(!window._wxResults.length){try{const r=await fetch('https://geocoding-api.open-meteo.com/v1/search?count=8&language=zh&countryCode=CN&name='+encodeURIComponent(q));
const d=await r.json();window._wxResults=(d.results||[]).map(x=>({name:x.name,lat:x.latitude,lon:x.longitude,
admin:x.admin1||'',city:x.admin2||x.name,district:'',label:[x.name,x.admin2,x.admin1].filter(Boolean).join(' · ')}))}catch(e){}}
if(!window._wxResults.length){box.innerHTML='<div class="cnt">没找到，换个写法试试（带上城市名，如：郑州市金水区）</div>';return}
box.innerHTML=window._wxResults.map((x,i)=>`<button type="button" class="wxresult" onclick="pickWeatherResult(${i})"><span>📍 ${esc(x.name)}</span><small>${esc(x.label)}</small></button>`).join('')}
function pickWeatherResult(i){const x=(window._wxResults||[])[i];if(!x)return;
dlg._snap=undefined;dlg.close();saveWeatherLoc(x.name,x.lat,x.lon,x.admin,'manual',x.city,x.district);toast('天气城市已设为 '+x.name)}
function setWeatherCity(manual){
if(manual){let loc=null;try{loc=JSON.parse(localStorage.bm_weather_loc||'null')}catch(e){}
showDlg('换城市',`<label>搜索城市 / 区县</label>
<input id="wx_q" name="bm-weather-city" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')" placeholder="如：郑州、金水区、深圳南山" value="${esc((loc&&(loc.district||loc.city||loc.name))||'')}">
<div id="wx_results" style="margin-top:8px"><div class="cnt">输入后自动搜索，点候选即可，精确到区县并记住</div></div>`,
async()=>{await searchWeatherCity();return false});
$('dlgOk').textContent='搜索';
let timer=null;$('wx_q').addEventListener('input',()=>{clearTimeout(timer);timer=setTimeout(searchWeatherCity,450)});
if($('wx_q').value)searchWeatherCity();return}
if(!navigator.geolocation){toast('这个浏览器不支持定位，手动选城市吧',true);setWeatherCity(true);return}
geoWeatherLoc('geo')}
function ensureLunar(){if(window.Solar)return true;
if(!window._lunarLoading){window._lunarLoading=true;const sc=document.createElement('script');
sc.src='/lunar.js';sc.onload=()=>{if(document.querySelector('.dashgrid'))renderDashKeep(['calendar','monthcal']);else render()};sc.onerror=()=>{window._lunarLoading=false};document.head.appendChild(sc)}
return false}
function calSelDate(){const now=new Date();
if(window._calSel){const[y,m,d]=window._calSel.split('-').map(Number);return new Date(y,m-1,d)}
return new Date(now.getFullYear(),now.getMonth(),now.getDate())}
function pickCalDay(y,m,d){window._calSel=`${y}-${m}-${d}`;window._calSelOpen=false;render()}
function calMonth(off){window._calOff=(window._calOff||0)+off;render()}
function calToday(){window._calOff=0;window._calSel=null;window._calSelOpen=false;render()}
function toggleCalRem(){const c=localStorage.bm_cal_rem_collapsed==='1';localStorage.bm_cal_rem_collapsed=c?'0':'1';if(document.querySelector('.dashgrid'))renderDashKeep(['monthcal']);else render()}
function toggleCalSel(){window._calSelOpen=!window._calSelOpen;if(document.querySelector('.dashgrid'))renderDashKeep(['monthcal']);else render()}
function calEvents(){return Array.isArray(meta.cal_events)?meta.cal_events:[]}
function calDateStr(y,m,d){return y+'-'+String(m).padStart(2,'0')+'-'+String(d).padStart(2,'0')}
function calTodayStr(){const n=new Date();return calDateStr(n.getFullYear(),n.getMonth()+1,n.getDate())}
function calDueEvents(){const today=calTodayStr();const t=new Date(today+'T12:00');
return calEvents().filter(ev=>{if(ev.done||!ev.date)return false;
const diff=Math.round((new Date(ev.date+'T12:00')-t)/86400000);
return diff<=(ev.remind_days||0)}).sort((a,b)=>a.date<b.date?-1:1)}
async function calEventAct(action,id,extra){const r=await fetch('/api/cal-events',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({action,id,...(extra||{})})});
const d=await r.json().catch(()=>({}));if(r.ok){meta.cal_events=d.cal_events;
/* 新增/改期后清掉横幅关闭记录，到期就立刻弹，不被之前关掉的那批压住 */
if(action==='add'||action==='update')try{localStorage.removeItem('bm_cal_dismissed2');localStorage.removeItem('bm_cal_snooze')}catch(e){}
render();return true}toast(d.error||'保存失败',true);return false}
async function calDoneAll(ids){for(const id of ids){if(!await calEventAct('done',id))return}toast('重要事项已全部完成')}
function openCalEvent(dateStr,id){const ev=id?calEvents().find(x=>x.id===id):null;
const date=ev?ev.date:(dateStr||calTodayStr());
showDlg(ev?'编辑重要事项':'圈日期 · 加重要事项',`<label>日期</label><input id="ce_date" type="date" value="${esc(date)}">
<label>事项</label><input id="ce_title" name="bm-event-title" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')" placeholder="如：交房租、生日、续费到期" value="${esc(ev?ev.title:'')}">
<label>备注（可空）</label><input id="ce_note" name="bm-event-note" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')" value="${esc(ev?ev.note||'':'')}">
<label>提前提醒</label><select id="ce_remind">${[[0,'当天提醒'],[1,'提前 1 天'],[3,'提前 3 天'],[7,'提前 7 天']].map(([v,t])=>`<option value="${v}"${ev&&ev.remind_days===v?' selected':''}>${t}</option>`).join('')}</select>`,
async()=>{const ok=await calEventAct(ev?'update':'add',ev?ev.id:null,{date:$('ce_date').value,title:$('ce_title').value,note:$('ce_note').value,remind_days:+$('ce_remind').value});
if(ok)toast(ev?'事项已保存':'已圈上，首页到期会提醒');return ok})}
async function delCalEvent(id){if(await confirmDlg('删除这个重要事项？','删除','删除事项',true))calEventAct('delete',id)}
function huangliHtml(){/* 黄历始终完整显示，无收起/展开 */if(!ensureLunar())return '<div class="cnt">今日黄历加载中…</div>';
const now=new Date(),sel=new Date(now.getFullYear(),now.getMonth(),now.getDate());
const solar=Solar.fromYmd(sel.getFullYear(),sel.getMonth()+1,sel.getDate()),l=solar.getLunar();
const prev=l.getPrevJieQi(),next=l.getNextJieQi();
const daysTo=Math.round((new Date(next.getSolar().getYear(),next.getSolar().getMonth()-1,next.getSolar().getDay())-sel)/86400000);
const hol=HolidayUtil.getHoliday(sel.getFullYear(),sel.getMonth()+1,sel.getDate());
const fests=[...solar.getFestivals(),...l.getFestivals()].map(String);
let detail=`<div class="hl-core"><div class="hl-big"><div class="hl-daynum">${sel.getDate()}</div>
<div class="hl-bigsub">${sel.getFullYear()}年${sel.getMonth()+1}月<br>星期${'日一二三四五六'[sel.getDay()]} · 今天</div></div>
<div class="hl-right"><div class="hl-lunar">农历${l.getMonthInChinese()}月${l.getDayInChinese()} <span class="hl-zodiac">${solar.getXingZuo()}座</span></div>
<div class="hl-meta">${l.getYearInGanZhi()}年（属${l.getYearShengXiao()}）· ${l.getMonthInGanZhi()}月 · ${l.getDayInGanZhi()}日<br>
节气 ${prev.getName()} → <b>${next.getName()}</b>（${next.getSolar().getMonth()}/${next.getSolar().getDay()}，还有${daysTo}天）${l.getJieQi()?' · <b>今日'+l.getJieQi()+'</b>':''}
${fests.length?'<br>🎉 '+fests.join(' · '):''}${hol?`<br>${hol.isWork()?'💼 调休上班':'🏖 法定假日'}：${hol.getName()}`:''}</div></div></div>
<div class="hl-yiji">
<div class="hl-yi"><span class="hl-tag">宜</span><span class="hl-pills">${l.getDayYi().map(x=>`<i>${x}</i>`).join('')||'—'}</span></div>
<div class="hl-ji"><span class="hl-tag">忌</span><span class="hl-pills">${l.getDayJi().map(x=>`<i>${x}</i>`).join('')||'—'}</span></div></div>
<div class="hl-chong"><span class="seg">冲煞 <b>冲${l.getDayChongShengXiao()}（${l.getDayChong()}）煞${l.getDaySha()}</b></span> · <span class="seg">建除 <b>${l.getZhiXing()}日</b></span> · <span class="seg">值神 <b>${l.getDayTianShen()}（${l.getDayTianShenType()}·${l.getDayTianShenLuck()}）</b></span></div>`;
detail+=`<div class="hl-detail">
<div>纳音：${l.getDayNaYin()}</div><div>方位：财神${l.getDayPositionCaiDesc()} · 喜神${l.getDayPositionXiDesc()} · 福神${l.getDayPositionFuDesc()}</div>
<div>吉神：${l.getDayJiShen().join(' ')||'—'}</div><div>胎神：${l.getDayPositionTai()}</div>
<div>凶煞：${l.getDayXiongSha().join(' ')||'—'}</div><div>彭祖百忌：${l.getPengZuGan()}；${l.getPengZuZhi()}</div></div>`;
return '<div class="hl-wrap">'+detail+'<div class="hl-src">数据来源：寿星天文历（lunar-javascript）· 民俗参考</div></div>'}
function monthHtml(){if(!ensureLunar())return '<div class="cnt">月历加载中…</div>';
const now=new Date(),sel=calSelDate(),off=window._calOff||0;
const base=new Date(now.getFullYear(),now.getMonth()+off,1),y=base.getFullYear(),mo=base.getMonth();
const evByDate={};calEvents().forEach(ev=>{(evByDate[ev.date]=evByDate[ev.date]||[]).push(ev)});
const first=(base.getDay()+6)%7,days=new Date(y,mo+1,0).getDate();
let cells='';for(let i=0;i<first;i++)cells+='<span></span>';
for(let d=1;d<=days;d++){const ls=Solar.fromYmd(y,mo+1,d),ll=ls.getLunar();
const h=HolidayUtil.getHoliday(y,mo+1,d);
const mark=h?(h.isWork()?'<span class="work">班</span>':'<span class="off">休</span>'):'';
const today=d===now.getDate()&&mo===now.getMonth()&&y===now.getFullYear();
const selected=d===sel.getDate()&&mo===sel.getMonth()&&y===sel.getFullYear();
const evs=evByDate[calDateStr(y,mo+1,d)]||[];
const hasOpen=evs.some(e=>!e.done);
cells+=`<span class="calcell${today?' today':''}${selected?' sel':''}${evs.length?' hasev':''}${evs.length&&!hasOpen?' doneev':''}" onclick="pickCalDay(${y},${mo+1},${d})" title="农历${ll.getMonthInChinese()}月${ll.getDayInChinese()}${ll.getJieQi()?' · '+ll.getJieQi():''}${evs.length?' · '+esc(evs.map(e=>e.title).join('、')):''}"><b>${d}${mark}</b><small>${ll.getJieQi()||ll.getDayInChinese()}</small>${hasOpen?'<span class="evdot"></span>':''}</span>`}
const selStr=calDateStr(sel.getFullYear(),sel.getMonth()+1,sel.getDate());
const selEvs=evByDate[selStr]||[];
const dueEvs=(typeof calDueEvents==='function')?calDueEvents():[];
const dueIds=new Set(dueEvs.map(e=>e.id));
/* 顶部提醒合并：到期在前、即将随后；默认全部展开（有提醒时提醒比月历重要），可手动收起并记住；7 天外的远期事项不进顶部 */
const _todayT=new Date(calTodayStr()+'T12:00');
const upcoming=calEvents().filter(e=>!e.done&&!dueIds.has(e.id)&&Math.round((new Date(e.date+'T12:00')-_todayT)/86400000)>=1&&Math.round((new Date(e.date+'T12:00')-_todayT)/86400000)<=7).sort((a,b)=>a.date<b.date?-1:1);
const remEvs=[...dueEvs.map(ev=>({ev,due:true})),...upcoming.map(ev=>({ev,due:false}))];
const remCollapsed=localStorage.bm_cal_rem_collapsed==='1';
const remIds=new Set(remEvs.map(x=>x.ev.id)); // 收起浮层时选中日也不重复列，卡高不变
const remShow=remCollapsed?[]:remEvs;
/* 选中日与顶部去重：同一事项只出现一处（优先顶部），选中日只列不在顶部的 */
const selRest=selEvs.filter(e=>!remIds.has(e.id));
const selInTop=selEvs.length-selRest.length;
const selOpen=!!window._calSelOpen;
const selShow=selOpen?selRest:selRest.slice(0,3);
const remRow=({ev,due})=>`<div class="cal-ev"><span>${due?'🔴':'🟠'}</span><span class="t" title="${esc(ev.title)}${ev.note?' · '+esc(ev.note):''}"><b>${esc(ev.title)}</b>${ev.note?' · '+esc(ev.note):''} <small class="cnt">${due?(ev.date===calTodayStr()?'今天到期':ev.date<calTodayStr()?'已过期 '+esc(ev.date):esc(ev.date)+' 到期'):esc(ev.date)+(ev.remind_days?' · 提前'+ev.remind_days+'天提醒':'')}</small></span><button onclick="calEventAct('done','${ev.id}')">完成</button><button onclick="openCalEvent(null,'${ev.id}')">编辑</button></div>`;
const evRow=ev=>`<div class="cal-ev${ev.done?' done':''}"><span>${ev.done?'✅':'🔴'}</span><span class="t" title="${esc(ev.title)}${ev.note?' · '+esc(ev.note):''}"><b>${esc(ev.title)}</b>${ev.note?' · '+esc(ev.note):''} <small class="cnt">${esc(ev.date)}${ev.remind_days?' · 提前'+ev.remind_days+'天提醒':' · 当天提醒'}</small></span>
<button onclick="calEventAct('done','${ev.id}')" title="${ev.done?'恢复':'标记完成'}">${ev.done?'恢复':'完成'}</button>
<button onclick="openCalEvent(null,'${ev.id}')">编辑</button>
<button onclick="delCalEvent('${ev.id}')">删除</button></div>`;
return `<div class="cal-wrap">${remEvs.length&&!remCollapsed?`<div class="cal-due-top" role="alert"><div class="cd-head">📌 事项提醒（${remEvs.length}）${dueEvs.length&&upcoming.length?`<small class="cnt"> 到期 ${dueEvs.length} · 即将 ${upcoming.length}</small>`:dueEvs.length?'':`<small class="cnt"> 即将到期</small>`}</div>
<div class="cal-rem-list">${remShow.map(remRow).join('')}</div></div>`:''}<div class="cal-nav" style="display:flex;align-items:center;gap:8px;margin:2px 0 6px"><button onclick="calMonth(-1)" style="min-height:28px;padding:2px 9px">‹</button>
<b style="flex:1;text-align:center">${y} 年 ${mo+1} 月</b>${remEvs.length?`<button class="cal-rem-toggle" style="margin-left:0" onclick="toggleCalRem()" title="${remCollapsed?'展开事项提醒':'收起事项提醒，查看月历'}">📌 事项提醒（${remEvs.length}）${remCollapsed?'展开 ▾':'收起 ▴'}</button>`:''}<button onclick="calToday()" style="min-height:28px;padding:2px 9px">今天</button><button onclick="calMonth(1)" style="min-height:28px;padding:2px 9px">›</button></div>
<div class="calgrid">${'一二三四五六日'.split('').map(x=>`<span class="calhead">${x}</span>`).join('')}${cells}</div></div>
<div class="cal-evlist"><div class="cnt">${selStr} ${selEvs.length?selEvs.length+' 个事项'+(selInTop?'（'+selInTop+' 个在上方提醒）':''):'暂无事项，点下面圈上'}</div>
${selShow.length?`<div class="cal-rem-list${selOpen?' open':''}">${selShow.map(evRow).join('')}</div>`:''}${selRest.length>3?`<button class="cal-more" onclick="toggleCalSel()">${selOpen?'收起 ▴':'还有 '+(selRest.length-3)+' 条 ▾'}</button>`:''}
<button class="cal-add" onclick="openCalEvent('${selStr}')">＋ 圈这一天 · 加重要事项</button></div>`}
function expandedMods(){try{if(!localStorage.bm_wx_compact1){localStorage.bm_wx_compact1='1';
const v0=JSON.parse(localStorage[hk('bm_home_expanded')]||'null');
if(Array.isArray(v0))localStorage[hk('bm_home_expanded')]=JSON.stringify(v0.filter(x=>x!=='weather'))}
if(!localStorage.bm_hl_compact1){localStorage.bm_hl_compact1='1';
const v1=JSON.parse(localStorage[hk('bm_home_expanded')]||'null');
if(Array.isArray(v1))localStorage[hk('bm_home_expanded')]=JSON.stringify(v1.filter(x=>x!=='calendar'))}
const v=JSON.parse(localStorage[hk('bm_home_expanded')]||'null');
if(Array.isArray(v))return new Set(v)}catch(e){}return new Set()}
function isExpanded(id){return expandedMods().has(id)}
function toggleExpand(id){const set=expandedMods();const opening=!set.has(id);
const cardEl=document.querySelector('.dashcard[data-mod="'+CSS.escape(id)+'"]');
const h=opening&&cardEl?cardEl.getBoundingClientRect().height:0;
const _g=homeGroupOf(id);const _ids=_g?_g.members:[id]; /* 合并卡两边同步展开/收起，不各记各的 */
_ids.forEach(x=>opening?set.add(x):set.delete(x));
localStorage[hk('bm_home_expanded')]=JSON.stringify([...set]);
window._expPin=window._expPin||{};
_ids.forEach(x=>{if(opening&&h)window._expPin[x]=h;else delete window._expPin[x]});
if(document.querySelector('.dashgrid'))renderDashKeep([id]);else render()}
function expandBtn(id,total,preview){if(total!=null&&total<=preview)return'';
return `<span class="more" onclick="toggleExpand('${id}')">${isExpanded(id)?'收起':'展开全部'+(total!=null?'（'+total+'）':'')}</span>`}
function saveHomeOrder(ids){localStorage[hk('bm_home_modules')]=JSON.stringify(ids)}
const ICO_GRIP='<svg width="10" height="14" viewBox="0 0 10 14" fill="currentColor"><circle cx="2.5" cy="2.5" r="1.3"/><circle cx="7.5" cy="2.5" r="1.3"/><circle cx="2.5" cy="7" r="1.3"/><circle cx="7.5" cy="7" r="1.3"/><circle cx="2.5" cy="11.5" r="1.3"/><circle cx="7.5" cy="11.5" r="1.3"/></svg>';
function modHead(m,more){return `${m.title}${more||''}`}
/* 手机做减法：次要模块默认折叠（点标题展开，记住选择），桌面配置不变 */
const MOB_FOLD=['weather_today','weather_forecast','monthcal','stickies','hotlist','checklist','countdown','domains','random'];
function mobOpen(){try{return new Set(JSON.parse(localStorage.bm_mob_open||'[]'))}catch(e){return new Set()}}
function isMobFold(id){return window.innerWidth<=700&&MOB_FOLD.includes(id)&&!mobOpen().has(id)}
function toggleMobFold(ev,id){if(ev.target.closest('button,select,a,input,.more,.helpq'))return;
const s=mobOpen();s.has(id)?s.delete(id):s.add(id);localStorage.bm_mob_open=JSON.stringify([...s]);renderDashKeep([id])}
function layoutDashGrid(){const g=document.querySelector('.dashgrid');if(!g||window.innerWidth<=700)return;
for(const c of g.children){const h=c.getBoundingClientRect().height;
c.style.gridRowEnd='span '+Math.max(1,Math.ceil((h+12)/8))}}
let _dashLayoutT=null;function queueDashLayout(){clearTimeout(_dashLayoutT);
_dashLayoutT=setTimeout(()=>requestAnimationFrame(layoutDashGrid),30)}
window.addEventListener('resize',queueDashLayout);
function renderDash(){const el=$('dash');
if(isSmartView()&&panel==='views'&&!$('q').value.trim()&&curFolder!=='all'){el.innerHTML='';return}
if(curFolder!=='all'||!homeMode||$('statusFilter').value!=='all'){el.innerHTML='';return}
const searching=$('q').value.trim()&&!routeOf($('q').value);
const all=allBookmarks();
const alive=all.filter(b=>!b.path.startsWith('回收站')&&!b.path.startsWith('失效待恢复')&&!b.path.startsWith('重复副本'));
const row=b=>`<div class="dashrow">${faviconHtml(b,noteOf(b))}<a href="${esc(b.url)}" target="_blank" rel="noopener" onclick="${altUrlsOf(noteOf(b)).length?`return openSmartBm(event,'${b.id}')`:`markOpened('${esc(b.url)}')`}" title="${hoverTip(b)}">${esc(b.title)||esc(b.url)}</a><span class="dom">${esc(domainOf(b.url))}</span></div>`;
const card=(m,body,more)=>{const _pid=m._pinId||m.id;return `<div class="dashcard size-${modSize(_pid)}${isColsMod(_pid)?' cols-'+modCols(_pid):''}${m.merged?' merged':''}${body?'':' empty'}${(isExpanded(m.id)||m.id==='calendar')?' expanded':''}${isMobFold(m.id)?' mobfold':''}" data-mod="${m.id}"><h4 onclick="toggleMobFold(event,'${m.id}')">${modHead(m,m.merged?'':more)}</h4>${body||'<div class="cnt">暂无</div>'}${m.merged&&more?`<div class="merged-actions">${more}</div>`:''}</div>`};
const pendN=pendActiveN();
const todo=all.filter(b=>b.path.startsWith('📥 先收着')||b.path.startsWith('待整理')||b.folderId==='root').length;
const followStale=alive.filter(b=>{const n=noteOf(b);return n.source_url&&n.source_follow&&(!n.source_last||Date.now()/1000-n.source_last>30*86400)}).length;
const staleTodo=all.filter(b=>b.path.startsWith('待看')&&createdOf(b)&&Date.now()/1000-createdOf(b)>30*86400&&!openInfo(b).count).length;
/* 双排预览取偶数 6（三行满排）：固定 5 时星标总共 6 条也要折 1 条、末行还空一格。
   只比预览多 1 条时直接全显不折叠（为 1 条出「展开全部」不值得），展开按钮随之不出现 */
const listMod=(m,items,preview=m.merged?10:(modCols(m._pinId||m.id)===2?6:5))=>{if(!items.length)return'';
const pv=items.length<=preview+1?items.length:preview;
return card(m,`<div class="modlist">${(isExpanded(m.id)?items:items.slice(0,pv)).map(row).join('')}</div>${m.merged?'<div class="cnt" aria-hidden="true">&nbsp;</div>':''}`,expandBtn(m.id,items.length,pv))};
const builders={
frequent:m=>{const exp=isExpanded(m.id),range=rankRange();
const rows=rankingRows(alive),total=rows.length;
let items=exp?rows.slice(0,30):rows.slice(0,12);
if(!exp&&items.length<12){const seen=new Set(items.map(x=>x.b.url));
const fb=alive.filter(b=>(b.path.startsWith('常用网址')||b.folderId==='root')&&!seen.has(b.url))
.map(b=>({b,n:0}));items=items.concat(fb.slice(0,12-items.length))}
const toggle=`<span class="ranktoggle"><button class="${range==='7d'?'on':''}" onclick="setRankRange('7d')">近7天</button><button class="${range==='30d'?'on':''}" onclick="setRankRange('30d')">近30天</button><button class="${range==='all'?'on':''}" onclick="setRankRange('all')">全部</button></span>`;
if(!items.length)return card(m,`<div class="freqempty"><div class="iconwall">${'<span class="freqph"></span>'.repeat(12)}</div><div class="cnt">${range!=='all'?`近${range==='30d'?30:7}天暂无点击记录，切「全部」看累计最常打开`:'暂无点击记录，在管理网页点开书签后统计'}</div></div>`,toggle);
return `<div class="dashcard size-${modSize(m.id)} cols-${modCols(m.id)}${exp?' expanded':''}" data-mod="${m.id}"><h4>${m.title}${helpBtn('最常打开','按在<b>管理网页里打开</b>的次数排序（浏览器书签栏打开的统计不到）。<br><b>近7天/近30天</b>是滚动窗口：从现在往前数，不是自然周/自然月。<br>默认显示 12 条，展开最多 30 条。')}${toggle}</h4>
<div class="iconwall">${items.map(x=>`<a href="${esc(x.b.url)}" target="_blank" rel="noopener" onclick="${altUrlsOf(noteOf(x.b)).length?`return openSmartBm(event,'${x.b.id}')`:`markOpened('${esc(x.b.url)}')`}" title="${hoverTip(x.b)}${x.n?'\n'+(range==='all'?'累计':'近'+(range==='30d'?30:7)+'天')+'打开 '+x.n+' 次':''}">${faviconHtml(x.b,noteOf(x.b))}<span class="tiletitle">${esc(x.b.title)||esc(domainOf(x.b.url))}</span><small class="tiledom">${esc(domainOf(x.b.url).replace(/^www\./,''))}</small>${x.n?`<small class="freqcnt">${x.n}次</small>`:''}</a>`).join('')}${exp?'':'<span class="freqph"></span>'.repeat(Math.max(0,12-items.length))}</div>${total>12?`<button type="button" class="freqmore" onclick="toggleExpand('${m.id}')">${exp?'收起':'展开全部（最多 30 条）'}</button>`:''}</div>`},
/* 星标默认 5 行：单排 5 条、双排 10 条；手机双排实际一列，按 5 条算免拉太长 */
starred:m=>listMod(m,alive.filter(b=>noteOf(b).starred),(window.innerWidth>760&&modCols('starred')===2)?10:5),
recent_open:m=>listMod(m,[...alive].filter(b=>openInfo(b).last).sort((a,b)=>openInfo(b).last-openInfo(a).last)),
recent_add:m=>{const items=[...alive].filter(b=>addedOf(b)).sort((a,b)=>addedOf(b)-addedOf(a));const pv=m.merged?10:5;
if(!items.length)return'';
return card(m,(`<div class="modlist">${(isExpanded(m.id)?items:items.slice(0,pv)).map(row).join('')}</div>`)
+`<div class="cnt" style="margin-top:6px">${m.merged?'只算真实新收藏':'只算真实新收藏，统一导入的旧书签不算'}</div>`,expandBtn(m.id,items.length,pv))},
never_opened:m=>{const ns=alive.filter(b=>!openInfo(b).count);
if(!ns.length)return'';
if(!window._neverSample||!window._neverSample.length)window._neverSample=[...ns].sort(()=>Math.random()-0.5).map(b=>b.id);
const sample=window._neverSample.map(id=>ns.find(b=>b.id===id)).filter(Boolean);
const pv=m.merged?10:5;const items=isExpanded(m.id)?ns:sample.slice(0,pv);
return card(m,`<div class="modlist">${items.map(row).join('')}</div>`+(ns.length?`<div class="cnt" style="margin-top:6px">共 ${ns.length} 条${m.merged?'没打开过':('收藏后没打开过'+(isExpanded(m.id)?'':'，随机精选几条'))}</div>`:''),
(isExpanded(m.id)?'':`<span class="more" onclick="window._neverSample=null;renderDashKeep(['never_opened'])">🔀 换一批</span>`)+expandBtn(m.id,ns.length,pv))},
random:m=>{if(!window._homeRandom||!window._homeRandom.length)
window._homeRandom=[...alive].sort(()=>Math.random()-0.5).map(b=>b.id);
const allItems=window._homeRandom.map(id=>alive.find(b=>b.id===id)).filter(Boolean);
const items=allItems.slice(0,m.merged?10:5);
if(!items.length)return'';
return card(m,`<div class="modlist">${items.map(row).join('')}</div>${m.merged?'<div class="cnt" aria-hidden="true">&nbsp;</div>':''}`,
`<span class="more" onclick="window._homeRandom=null;renderDashKeep(['random'])">🔀 换一批</span>`)},
todo:m=>card(m,`<div class="modlist">${calDueEvents().length?`<div class="dashrow"><a href="javascript:void(0)" onclick="openCalEvent(calTodayStr())">📌 重要事项到期 ${calDueEvents().length} 条：${esc(calDueEvents().map(e=>e.title).join('、'))}</a></div>`:''}${pendN?`<div class="dashrow"><a href="javascript:void(0)" onclick="pick('history')">🩺 检查变化 ${pendN} 条待处理</a></div>`:''}<div class="dashrow"><a href="javascript:void(0)" onclick="openReview()">🧹 先收着/未分组待归类审阅（${todo} 条）</a></div>
${staleTodo?`<div class="dashrow"><a href="javascript:void(0)" onclick="pick('never_opened')">⏰ 待看里有 ${staleTodo} 条放了超 30 天没打开</a></div>`:''}
${followStale?`<div class="dashrow"><a href="javascript:void(0)" onclick="pick('source_follow')">↩ ${followStale} 条关注的原帖超 30 天没回看，瞄一眼有没有更新</a></div>`:''}
<div class="dashrow"><a href="javascript:void(0)" onclick="setFilter('bad')">⚠️ 查看异常链接</a></div></div>`),
stickies:m=>card(m,stickiesHtml(isExpanded(m.id)?0:3),expandBtn(m.id,(meta.stickies||[]).length,3)),
weather_today:m=>{setTimeout(loadWeather,0);return card(m,'<div id="weatherTodayBody"><div class="cnt">加载中…</div></div>',`<span class="more" onclick="toggleExpand('${m.id}')">${isExpanded(m.id)?'收起':'展开逐时'}</span>`)},
weather_forecast:m=>{setTimeout(loadWeather,0);return card(m,'<div id="weatherForecastBody"><div class="cnt">加载中…</div></div>')},
calendar:m=>card(m,huangliHtml()),
monthcal:m=>card(m,monthHtml()),
checklist:m=>{const items=[...(meta.todos||[])];const doneN=items.filter(x=>x.done).length;
return card(m,`<div class="stickynew"><input id="todoNew" name="bm-todo-new" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')" placeholder="记一条待办…回车保存" onkeydown="if(event.key==='Enter')addTodo()"><button class="primary" onclick="addTodo()" style="min-height:38px">＋</button></div>
<div class="checklist">${items.map(it=>`<div class="checkrow${it.done?' done':''}"><input type="checkbox" ${it.done?'checked':''} onchange="homeData('todos','toggle',{id:'${it.id}'})"><span class="t">${esc(it.text)}</span><button class="rowdel" title="删除" onclick="homeData('todos','delete',{id:'${it.id}'})">✕</button></div>`).join('')||'<div class="cnt">暂无待办</div>'}</div>
${doneN?`<div class="cnt" style="margin-top:6px">已完成 ${doneN} 条 <a onclick="homeData('todos','clear_done')">清除</a></div>`:''}`)},
countdown:m=>{const items=[...(meta.countdowns||[])];const today=new Date(calTodayStr()+'T12:00');
return card(m,`<div class="cdadd"><input id="cdTitle" name="bm-countdown-title" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')" placeholder="如：发工资 / 假期"><input type="date" id="cdDate"><button class="primary" onclick="addCountdown()">＋</button></div>
<div class="cdlist">${items.map(it=>{const diff=Math.round((new Date(it.date+'T12:00')-today)/86400000);
return `<div class="cdrow"><span class="t"><b>${esc(it.title)}</b><br><small class="cnt">${esc(it.date)}</small></span><span class="cddays${diff<0?' past':''}">${diff===0?'就是今天':diff>0?'还有 '+diff+' 天':'已过 '+(-diff)+' 天'}</span><button class="rowdel" title="删除" onclick="homeData('countdowns','delete',{id:'${it.id}'})">✕</button></div>`}).join('')||'<div class="cnt">暂无倒计时，加一个重要日子</div>'}</div>`)},
hotlist:m=>{setTimeout(loadHot,0);const src=hotSource();
const toggle=`<span class="hotselwrap"><select class="hotsel" aria-label="热榜来源" onchange="setHotSource(this.value)">${[['baidu','百度'],['weibo','微博'],['zhihu','知乎'],['toutiao','头条'],['ithome','IT之家']].map(([v,t])=>`<option value="${v}" ${src===v?'selected':''}>${t}</option>`).join('')}</select></span>`;
return card({...m,title:m.title+helpBtn('热榜','数据由<b>服务器</b>抓取，打开页面或切回标签页时更新，默认百度热搜，可切微博/知乎/头条/IT之家。<br>某个来源抓不到时会提示，换一个来源或稍后重试。')},'<div id="hotBody"><div class="cnt">热榜加载中…</div></div>',toggle+expandBtn(m.id,30,8))},
domains:m=>{const cnt={};alive.forEach(b=>{const d=domainOf(b.url).replace(/^www\./,'');if(d)cnt[d]=(cnt[d]||0)+1});
const allDoms=Object.entries(cnt).filter(([,n])=>n>=2).sort((a,b)=>b[1]-a[1]);
const doms=isExpanded(m.id)?allDoms:allDoms.slice(0,12);
if(!allDoms.length)return'';
return card(m,`<div class="domchips">${doms.map(([d,n])=>
`<span onclick="pick('domain:${esc(d)}')">🌐 ${esc(d)} ${n}</span>`).join('')||'<div class="cnt">暂无</div>'}</div>`,
expandBtn(m.id,allDoms.length,12))}};
let mods=homeModules().map(id=>allHomeModules().find(m=>m.id===id)).filter(Boolean);
const gridHtml=mods.map(m=>{const _g=m.group?HOME_GROUPS.find(g=>g.id===m.group):null;
if(_g){const _saved=homeTabs()[_g.id];
const _active=_g.members.includes(_saved)?_saved:_g.defaultTab;
const _expNow=isExpanded(_active);if(_g.members.some(id=>isExpanded(id)!==_expNow))setGroupExpanded(_g,_expNow); /* 旧的各记各的状态以当前看的这边为准拉齐 */
const _mm={id:_active,title:modTabsHtml(_g,_active),merged:true,_pinId:_g.id};
const _html=builders[_active]?builders[_active](_mm):'';
return _html||card(_mm,'<div class="modlist"><div class="cnt">暂无内容，切到另一边看看</div></div><div class="cnt" aria-hidden="true">&nbsp;</div>')}
if(m.custom){const items=customCardItems(m.custom,alive);
const exp=isExpanded(m.id);const show=exp?items:items.slice(0,6);
return `<div class="dashcard size-${modSize(m.id)} cols-${modCols(m.id)}${exp?' expanded':''}" data-mod="${m.id}"><h4>${modHead(m,(items.length>1?`<span class="more" title="在新标签页打开这张卡片的全部 ${items.length} 条链接" onclick="openCustomCard('${m.custom.id}')">↗ 全开 ${items.length}</span>`:'')+`<span class="more" onclick="editCustomCard('${m.custom.id}')">✎ 编辑</span>`+expandBtn(m.id,items.length,6))}</h4>
<div class="iconwall">${show.map(b=>`<a href="${esc(b.url)}" target="_blank" rel="noopener" onclick="${altUrlsOf(noteOf(b)).length?`return openSmartBm(event,'${b.id}')`:`markOpened('${esc(b.url)}')`}" title="${hoverTip(b)}">${faviconHtml(b,noteOf(b))}<span class="tiletitle">${esc(b.title)||esc(domainOf(b.url))}</span><small class="tiledom">${esc(domainOf(b.url).replace(/^www\./,''))}</small></a>`).join('')||'<div class="cnt">卡片里暂无书签，点编辑添加</div>'}</div></div>`}
return builders[m.id]?builders[m.id](m):''}).join('');
el.innerHTML=`${searching?'':`<div class="dashgrid">${gridHtml}</div>`}
${searching||gridHtml?'':'<div class="empty">首页模块都关掉了或暂无内容，点「首页模块」勾选要显示的模块</div>'}
<button id="homeModBtn" onclick="openHomeCustomize()" title="勾选首页显示哪些模块">⚙ 首页模块</button>`;
for(const [mid,hh] of Object.entries(window._expPin||{})){if(!isExpanded(mid))continue;
const c=el.querySelector('.dashcard[data-mod="'+CSS.escape(mid)+'"]');if(c)c.style.height=hh+'px'}
layoutDashGrid();queueDashLayout();setTimeout(layoutDashGrid,350);
}
const VIEW_TITLES={frequent:['📈 最常打开','按在管理网页打开次数排序'],starred:['⭐ 星标收藏','你星标过的书签'],
recent_open:['🕐 最近打开','最近在管理网页点开的'],recent_add:['🆕 最近添加','真实新收藏（导入的旧书签不算）'],
never_opened:['💤 从未打开','收藏后还没在管理网页打开过，首页随机精选'],random:['🎲 随机翻旧账','随机抽的旧书签'],
all:['📚 全部书签','所有真实文件夹的书签'],source_follow:['↩ 关注原帖','超 30 天没回原帖看更新的，点 ↩ 回帖子瞄一眼']};
function renderPageHead(items){syncChips();const el=$('pagehead');if(!el)return;
const q=$('q').value.trim();let title,sub='',titleIcon='';
if($('statusFilter').value==='dup'){title='🔁 重复链接';sub='同一网址存了多份，处理后多余副本移入重复副本'}
else if($('statusFilter').value==='noted'){title='💬 有备注';sub='写过备注的书签，备注过的更有印象'}
else if(q&&!routeOf(q)){title='🔍 搜索结果';sub='关键词：'+q+(privateUnlocked?(localStorage.bm_search_include_trash==='1'?' · 含失效待恢复+回收站':' · 含失效待恢复 · 不含回收站'):' · 含失效待恢复')}
else if(curFolder.startsWith('domain:')){title='🌐 '+curFolder.slice(7);sub='这个域名下的全部书签'}
else if(VIEW_TITLES[curFolder]){[title,sub]=VIEW_TITLES[curFolder];
if(isSmartView()&&curFolder!=='all')sub+=' · ✦ 网页视图，浏览器书签栏里没有这个分组'}
else if(curFolder==='root'){title='未分组（根目录）';titleIcon=pinSvg();sub='直接放在书签栏根目录的书签'}
else{const f=findFolder(curFolder);
if(f&&['失效待恢复','重复副本','确认失效','大概率失效'].includes(f.title))sub=f.title==='重复副本'?'🔁 这里是重复的多余副本：同一网址（忽略 www、末尾斜杠和 utm 等跟踪参数）存了多份时，原分类保留一份、多余的移到这里。原来有 3 份，这里就会有 2 条一样的。不计入总数，可放心删除；不要移回，移回会再次形成重复。删除后仍可恢复。':'⚠️ 先别急着删：这里是单独收起来的失效书签，原分类里已经没有了。确认失效=404/410 二次复核仍死且两处检测都负面；大概率失效=域名解析失败，或一处 404 另一处被拦截。被拦截/连不上不算失效、不会自动移进来。检测用服务器网络可能误判，能正常打开的请移回原分类。删除后仍可恢复。';
title=(f?f.title:curFolder).replace(/^📥 /,'');titleIcon=f&&f.title==='📥 先收着'?inboxSvg():f&&f.title==='回收站'?trashSvg():folderSvg(true,f?folderStyle(f.id).color:'');sub=levelOnly?'只看本层直属书签（不含子文件夹），方便逐个分组；再点「本层未分组」回到全部（含子文件夹）':'真实文件夹，同步到浏览器书签栏（含子文件夹）'}
const _specialCur=findFolder(curFolder)&&['失效待恢复','重复副本','回收站','确认失效','大概率失效'].includes(findFolder(curFolder).title);
const _showTabs=!q&&!['dup','noted'].includes($('statusFilter').value)&&(curFolder==='all'||curFolder==='root'||(findFolder(curFolder)&&!_specialCur));
let _tabs='';
if(_showTabs){const _tops=tree.filter(n=>n.type==='folder'&&!['失效待恢复','重复副本','回收站'].includes(n.title));
const _dupNode=tree.find(n=>n.type==='folder'&&n.title==='重复副本');
const _total=countBookmarks(tree)-(_dupNode?countBookmarks(_dupNode.children):0);
const _contains=(n,id)=>n.id===id||n.children.some(c=>c.type==='folder'&&_contains(c,id));
const _activeTop=_tops.find(n=>_contains(n,curFolder));
const _tab=(id,label,cnt,on)=>`<button class="${on?'on':''}" data-tab="${esc(id)}" onclick="pick('${esc(id)}')">${esc(label)}<span class="tcnt">${cnt}</span></button>`;
_tabs=`<div class="mobtabs" role="tablist" aria-label="文件夹快选">${_tab('all','全部',_total,curFolder==='all')}${tree.some(n=>n.type==='bookmark')?_tab('root','未分组',tree.filter(n=>n.type==='bookmark').length,curFolder==='root'):''}${_tops.map(n=>_tab(n.id,n.title.replace(/^📥 /,''),countBookmarks(n.children),_activeTop&&_activeTop.id===n.id)).join('')}</div>`}
el.classList.toggle('has-mobtabs',!!_tabs);
const _dispN=(findFolder(curFolder)&&findFolder(curFolder).title==='重复副本')?items.length:items.filter(b=>!String(b.path||'').startsWith('重复副本')).length;
el.innerHTML=_tabs+`<button class="backhome" onclick="goHome()">← ${esc(folderStyle('__home__').title||'首页')}</button><h2>${titleIcon}${esc(title)}</h2><span class="phcnt">共 ${_dispN} 条</span>${sub?`<div class="phsub${sub.startsWith('⚠️')?' warnnote':''}">${esc(sub)}${sub.startsWith('⚠️')?` <button class="primary" style="margin-left:8px" onclick="restoreRecoveredTop()">↩ 一键恢复已恢复项</button>`:''}${dupCopies().length&&(sub.startsWith('⚠️')||sub.startsWith('🔁'))?` <button style="margin-left:8px" onclick="deleteDupCopies()">🗑 删除重复副本（${dupCopies().length}）</button>`:''}</div>`:''}`;
const _mt=el.querySelector('.mobtabs .on');if(_mt)requestAnimationFrame(()=>{const c=_mt.parentElement;c.scrollLeft=Math.max(0,_mt.offsetLeft-(c.clientWidth-_mt.offsetWidth)/2)});
$('groupSel').style.display=curFolder==='all'?'':'none';
const _gw=$('groupSel').closest('.csel');if(_gw)_gw.style.display=curFolder==='all'?'':'none';syncCustomSelects();
$('draghint').style.display=(findFolder(curFolder)||curFolder==='root')?'':'none'}
function updateAddBtn(){const b=$('addBmBtn');if(!b)return;
b.style.display=(!sceneMode&&!['settings','history','activity','backups','import','private'].includes(curFolder))?'':'none'}
let _planetFxTimer=null,_planetDustAt=0;
function planetFxOff(){clearTimeout(_planetFxTimer);_planetFxTimer=null;
const fx=document.getElementById('planetFx');if(fx)fx.remove();
document.querySelectorAll('.planet-dust,.planet-rocket,.rocket-count,.rocket-smoke,.rocket-arrive').forEach(el=>el.remove())}
let _rocketBusy=false;
function launchRocket(btn){if(!document.documentElement.dataset.planet||_rocketBusy)return;_rocketBusy=true;
if(btn)btn.disabled=true;
const r=document.createElement('div');r.className='planet-rocket';r.textContent='🚀';document.body.appendChild(r);
let n=3;const tick=()=>{if(!document.documentElement.dataset.planet){cleanup();return}
if(n>0){const c=document.createElement('div');c.className='rocket-count';c.textContent=n;document.body.appendChild(c);setTimeout(()=>c.remove(),640);n--;setTimeout(tick,660);return}
r.classList.add('ignite');document.body.classList.add('rocket-shake');
for(let i=0;i<3;i++){const sm=document.createElement('div');sm.className='rocket-smoke';sm.style.left=(6+i*4)+'%';sm.style.animationDelay=(i*.14)+'s';document.body.appendChild(sm);setTimeout(()=>sm.remove(),2000)}
setTimeout(()=>document.body.classList.remove('rocket-shake'),600);
setTimeout(()=>{r.classList.add('fly');
const trail=setInterval(()=>{const b=r.getBoundingClientRect();const d=document.createElement('span');d.className='planet-dust';
d.style.left=(b.left+b.width/2)+'px';d.style.top=(b.top+b.height*.85)+'px';document.body.appendChild(d);setTimeout(()=>d.remove(),800)},70);
setTimeout(()=>{clearInterval(trail);const a=document.createElement('div');a.className='rocket-arrive';a.textContent='✨ 到达太空';document.body.appendChild(a);setTimeout(()=>a.remove(),1700);cleanup()},4450)},420)};
const cleanup=()=>{r.remove();document.body.classList.remove('rocket-shake');_rocketBusy=false;if(btn)btn.disabled=false};
tick()}
function planetFxOn(){if(document.getElementById('planetFx'))return;
if(matchMedia('(prefers-reduced-motion: reduce)').matches)return;
const fx=document.createElement('div');fx.id='planetFx';fx.setAttribute('aria-hidden','true');
document.body.appendChild(fx);
const _fxKind=['nebula','aurora','constellation'][Math.floor(Math.random()*3)];fx.dataset.fx=_fxKind;
if(_fxKind==='constellation'){const pts=[[14,16],[34,28],[52,18],[74,32],[96,22],[116,38],[138,26],[124,54],[98,48],[66,60],[38,54]];
fx.innerHTML='<svg class="fx-constellation" viewBox="0 0 160 90" preserveAspectRatio="xMidYMid slice" aria-hidden="true"><polyline points="'+pts.map(q=>q.join(',')).join(' ')+'" fill="none" stroke="rgba(196,181,253,.30)" stroke-width=".09"/>'+pts.map(q=>'<circle cx="'+q[0]+'" cy="'+q[1]+'" r=".20" fill="rgba(255,255,255,.85)"/>').join('')+'</svg>'}
else{const layer=document.createElement('div');layer.className='fx-'+_fxKind;fx.appendChild(layer)}
const shoot=()=>{if(!document.documentElement.dataset.planet)return;
if(document.hidden){_planetFxTimer=setTimeout(shoot,4000);return}
const m=document.createElement('div');m.className='meteor';
m.style.left=(35+Math.random()*60)+'%';m.style.top=(2+Math.random()*45)+'%';
fx.appendChild(m);setTimeout(()=>m.remove(),1400);
_planetFxTimer=setTimeout(shoot,3000+Math.random()*4500)};
_planetFxTimer=setTimeout(shoot,900+Math.random()*1600)}
document.addEventListener('mousemove',e=>{
if(document.hidden||!document.documentElement.dataset.planet)return;
if(matchMedia('(prefers-reduced-motion: reduce)').matches)return;
if(!matchMedia('(pointer:fine)').matches)return;
const now=Date.now();if(now-_planetDustAt<70)return;_planetDustAt=now;
if(document.querySelectorAll('.planet-dust').length>=14)return;
const d=document.createElement('span');d.className='planet-dust';
d.style.left=(e.clientX+(Math.random()*10-5))+'px';d.style.top=(e.clientY+(Math.random()*10-5))+'px';
document.body.appendChild(d);setTimeout(()=>d.remove(),800)});
function syncPlanetSkin(){const on=!!privateUnlocked; // 神秘模式全局：解锁期间任何页面保持星空，锁定即摘除
const rb=$('rocketBtn');if(rb)rb.style.display=on?'':'none';
if(on){document.documentElement.dataset.planet='1';planetFxOn()}
else{delete document.documentElement.dataset.planet;planetFxOff()}}
function fitSoftFrame(){const f=$('softFrame');if(!f||curFolder!=='software')return;const nav=matchMedia('(max-width:700px)').matches?58:0;const top=f.getBoundingClientRect().top+window.scrollY;f.style.height=Math.max(320,window.innerHeight-(top-window.scrollY)-nav)+'px'}
window.addEventListener('resize',()=>{try{fitSoftFrame()}catch(e){}});
function render(){try{syncPlanetSkin()}catch(e){}
try{updateAddBtn()}catch(e){}
try{ // 记住当前视图，浏览器刷新后恢复原位置（全新打开仍默认首页；神秘星球不恢复、搜索词不恢复）
if(curFolder==='private')sessionStorage.removeItem('bm_view');
else if(!$('q').value.trim())sessionStorage.bm_view=JSON.stringify({home:homeMode,folder:curFolder})}catch(e){}
for(const fn of [enhanceSelects,syncCustomSelects,syncModeBtns,renderStats,renderSide,renderBanner,renderDash]){try{fn()}catch(e){console.error(fn.name,e)}}
document.body.classList.toggle('view-software',curFolder==='software');
const isHome=homeMode&&curFolder==='all'&&(!$('q').value.trim()||!!routeOf($('q').value))&&$('statusFilter').value==='all';
$('toolbar').style.display=(isHome||['software','history','activity','settings','backups','import','private'].includes(curFolder))?'none':'';
if(isHome||['software','history','activity','settings','backups','import','private'].includes(curFolder))$('pagehead').innerHTML='';
if(isHome){$('list').innerHTML='';$('list').className='';updateBatch();return}
if(curFolder==='software'){$('dash').innerHTML='';if(!$('softFrame')){$('list').className='';$('list').innerHTML='<iframe id="softFrame" class="softframe" src="/software?embed=1" title="软件收藏"></iframe>'}fitSoftFrame();updateBatch();return}
if(curFolder==='history'){$('dash').innerHTML='';renderHistory();return}
if(curFolder==='private'){$('dash').innerHTML='';renderPrivate();updateBatch();return}
if(curFolder==='activity'){$('dash').innerHTML='';renderActivity();return}
if(curFolder==='backups'){$('dash').innerHTML='';renderBackups();return}
if(curFolder==='settings'){$('dash').innerHTML='';try{renderSettings()}catch(e){console.error('renderSettings',e);
$('list').innerHTML='<div class="viewcard"><h4>⚙️ 设置</h4><p>设置页渲染出错，请刷新重试；若反复出现，把这句发给 Muse：'+esc(String(e&&e.message||e))+'</p><button class="primary" onclick="location.reload()">刷新页面</button></div>'}return}
if(curFolder==='import'){$('dash').innerHTML='';renderImport();return}
const items=visible();renderPageHead(items);
const _q=$('q').value.trim();
if(_q&&!routeOf(_q)&&!items.length){$('toolbar').style.display='none';
$('list').className='';$('dash').innerHTML='';
$('list').innerHTML=`<div class="empty">书签里没搜到「${esc(_q)}」<div style="margin-top:12px;display:flex;gap:8px;justify-content:center;flex-wrap:wrap">
${extractUrls(_q).length===1&&extractUrls(_q)[0].length>=_q.length?`<button class="primary" onclick="openAdd('${esc(extractUrls(_q)[0])}')">＋ 添加这个链接</button>`:''}
<button class="extsearch" onclick="window.open(ROUTES['/g']('${esc(_q)}'),'_blank','noopener')">去 Google 搜</button>
<button class="extsearch" onclick="window.open(ROUTES['/b']('${esc(_q)}'),'_blank','noopener')">去百度搜</button></div></div>`;
updateBatch();return}
const mode=displayMode();
document.querySelectorAll('#modebtns button').forEach(b=>b.classList.toggle('on',b.dataset.mode===mode));
$('list').className='seglist mode-'+mode;
$('listinfo').textContent=`共 ${(findFolder(curFolder)&&findFolder(curFolder).title==='重复副本')?items.length:items.filter(b=>!String(b.path||'').startsWith('重复副本')).length} 条`;
if(curFolder==='all'&&$('statusFilter').value!=='dup'){
renderSegmented(items,mode);bindDrag();updateBatch();
syncSelAll(items);return}
if($('statusFilter').value==='dup'&&items.length){
$('list').className='seglist dupwrap';
const groups={};items.forEach(b=>{(groups[normUrl(b.url)]=groups[normUrl(b.url)]||[]).push(b)});
window._dupKeep=window._dupKeep||{};
const dupScore=b=>{const n=noteOf(b);let sc=0;
if((meta.manual_titles||{})[normUrl(b.url)]===b.title)sc+=1000;
if(n.note)sc+=500;if(altUrlsOf(n).length||n.source_url)sc+=300;
if(n.starred)sc+=100;sc+=(n.rating||0)*10;sc+=Math.min(openInfo(b).count||0,50);
if(b.path&&!b.path.startsWith('📥 先收着'))sc+=5;return sc};
const dupReason=b=>{const n=noteOf(b),r=[];
if((meta.manual_titles||{})[normUrl(b.url)]===b.title)r.push('改过标题');
if(n.note)r.push('有备注');if(n.starred)r.push('星标');if(n.rating)r.push('评分 '+n.rating);
if(openInfo(b).count)r.push('打开 '+openInfo(b).count+' 次');
return r.length?'推荐理由：'+r.join('、'):'推荐理由：已归类位置'};
const keepOf=g=>{const key=normUrl(g[0].url);
const picked=g.filter(b=>selected.has(b.id)||selected.has(String(b.id)));
if(picked.length===1)return picked[0];
const over=g.find(b=>String(b.id)===String(window._dupKeep[key]));if(over)return over;
return [...g].sort((a,b)=>dupScore(b)-dupScore(a))[0]};
let idx=0,h='';
const allExtra=Object.values(groups).flatMap(g=>{const k=keepOf(g);
return g.filter(b=>b!==k).map(b=>b.id)}).join(',');
h+=`<div class="viewnote dupnote">
<div class="duptop"><p>🔁 共 ${Object.keys(groups).length} 组重复，一组一块横向对照。</p><div class="dupactions"><button onclick="moveExtras('${allExtra}')">一键处理全部 ${Object.keys(groups).length} 组重复</button></div></div>
<p><b>重复怎么判断：</b>网址规范化后相同就算同一条——忽略 www、末尾斜杠、utm/spm/from/ref/share 等跟踪参数，其余参数不同仍算不同网址。</p>
<p><span style="color:var(--st-ok-fg);font-weight:700">绿色「建议保留」</span>优先保留改过标题/备注等编辑过的，其次星标、评分、打开记录；想改保留哪条，勾选那张卡片即可。</p>
<p><span style="color:var(--st-dup-fg);font-weight:700">黄色「多余」</span>处理后移入「重复副本」，不直接删除、不计入总数。</p>
<p>已在「重复副本/失效待恢复」里的已处理副本不参与检测，所以副本里有两条一样的也不会再报重复。</p>
</div>`;
Object.entries(groups).forEach(([url,g],gi)=>{
const keep=keepOf(g);
const ordered=[keep,...g.filter(b=>b!==keep)];
const extra=ordered.slice(1).map(b=>b.id).join(',');
h+=`<section class="dupgroup ${gi%2?'alt':''}">
<div class="duphead"><span>🔁</span><span class="t" title="${esc(url)}">${esc(url)}</span>
<span class="n">${g.length} 条重复</span>
<button onclick="moveExtras('${extra}')">只处理本组：多余移入重复副本</button></div>
<div class="duprow">${ordered.map(b=>`<div class="dupcell ${b===keep?'keep':'extra'}">
<span class="duptag ${b===keep?'keep':'extra'}">${b===keep?'✅ 建议保留':'多余'}</span>
${itemHtml(b,idx++,'list')}</div>`).join('')}</div><div class="dupfoot dupreason" style="grid-column:1/-1;text-align:left">${esc(dupReason(keep))}</div></section>`});
$('list').innerHTML=h;
}else{
const _deadView=items.length&&items.every(b=>b.path.startsWith('失效待恢复'));
const _srcItems=_deadView?items.filter(b=>noteOf(b).source_url):[];
const _restItems=_srcItems.length?items.filter(b=>!noteOf(b).source_url):items;
let _idx=0;
$('list').innerHTML=items.length?(_srcItems.length?`<div class="seghead" style="cursor:default"><span class="segbar"></span>↩ 有出处 · 可回原帖找回<span class="cnt">${_srcItems.length} 条，先处理有线索的</span></div>`
+_srcItems.map(b=>`<div>${itemHtml(b,_idx++)}<div style="margin:-4px 0 10px 8px"><button onclick="openSource('${b.id}')" style="min-height:30px">↩ 回出处看看（${esc(domainOf(noteOf(b).source_url))}）</button></div></div>`).join('')
+(_restItems.length?`<div class="seghead" style="cursor:default"><span class="segbar"></span>其他失效<span class="cnt">${_restItems.length} 条</span></div>`:''):'')
+_restItems.map(b=>itemHtml(b,_idx++)).join('')
:`<div class="empty">${$('statusFilter').value==='dup'
?'✅ 当前没有待处理重复，所以不显示一键处理按钮。<br>重复按规范化网址判断（忽略 www、末尾斜杠和跟踪参数）；「重复副本」里的是已处理多余副本，不参与检测、不计入总数，原分类已保留一份，可放心删除。'
:levelOnly&&findFolder(curFolder)?'本层没有未分组的书签，都已进子文件夹了；再点「本层未分组」看全部（含子文件夹）':findFolder(curFolder)?'这个文件夹（含子文件夹）是空的，收藏时可存进来，或把书签拖进来':'这里没有书签'}</div>`}
bindDrag();updateBatch();
syncSelAll(items)}
function clearDragState(){dragId=null;dragIds=[];document.body.classList.remove('dragging-bookmarks');if(window._clearFolderDrag)window._clearFolderDrag();
if(window._cancelExpand)window._cancelExpand();
document.querySelectorAll('.dragbadge').forEach(x=>x.remove());
document.querySelectorAll('.item.dragging,.item.drop-before,.item.drop-after,.folder.dragover').forEach(x=>x.classList.remove('dragging','drop-before','drop-after','dragover'))}
function bindDrag(){if(window._dragBound)return;window._dragBound=1;
/* 事件委托：重渲染换掉卡片节点也不会丢拖拽监听（旧版逐卡绑定，
   轮询/展开重渲染后新卡片可能没绑上，拖过去侧边栏不识别、拖影是整卡） */
document.addEventListener('dragstart',e=>{
const el=e.target.closest?e.target.closest('.item[draggable=true]'):null;if(!el)return;
if(e.target.closest('button,input,select,textarea,.acts,.notemark')){e.preventDefault();return}
const id=el.dataset.id;
const valid=new Set(allBookmarks().map(b=>String(b.id)));
dragIds=(selected.has(id)&&selected.size>1?[...selected]:[id]).filter(x=>valid.has(String(x)));
if(!dragIds.length){e.preventDefault();return}
dragId=id;document.body.classList.add('dragging-bookmarks');
const idSet=new Set(dragIds.map(String));
document.querySelectorAll('.item[draggable=true]').forEach(x=>x.classList.toggle('dragging',idSet.has(String(x.dataset.id))));
e.dataTransfer.effectAllowed='move';
try{e.dataTransfer.setData('text/plain',dragIds.join(','))}catch(_){}
const _b=allBookmarks().find(x=>String(x.id)===String(id));
document.querySelectorAll('.dragbadge').forEach(x=>x.remove());
const badge=document.createElement('div');badge.className='dragbadge';
badge.textContent=dragIds.length>1?`🔖 移动 ${dragIds.length} 条`:`🔖 ${(_b&&_b.title)||'书签'}`;
document.body.appendChild(badge);void badge.offsetHeight;
/* 拖影元素保留到 dragend 再删：立刻 remove 时部分浏览器快照不到，
   会退回整张卡片当拖影，挡住侧边栏目标看起来像不识别 */
try{e.dataTransfer.setDragImage(badge,16,badge.offsetHeight+12)}catch(_){}});
document.addEventListener('dragend',clearDragState);
window.addEventListener('blur',()=>{if(dragIds.length)clearDragState()});
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&dragIds.length)clearDragState()});
document.addEventListener('dragover',e=>{
const el=e.target.closest?e.target.closest('.item[draggable=true]'):null;if(!el)return;
if(dragIds.length!==1||!canDrag()||dragId===el.dataset.id)return;e.preventDefault();
e.dataTransfer.dropEffect='move';
const r=el.getBoundingClientRect(),after=e.clientY>r.top+r.height/2;
el.classList.toggle('drop-after',after);el.classList.toggle('drop-before',!after)});
document.addEventListener('dragleave',e=>{
const el=e.target.closest?e.target.closest('.item[draggable=true]'):null;
if(el&&!el.contains(e.relatedTarget))el.classList.remove('drop-before','drop-after')});
document.addEventListener('drop',async e=>{
const el=e.target.closest?e.target.closest('.item[draggable=true]'):null;if(!el)return;
if(dragIds.length!==1||!canDrag()||dragId===el.dataset.id)return;
e.preventDefault();
const after=el.classList.contains('drop-after'),src=dragId;clearDragState();
const direct=visible().filter(b=>String(b.folderId)===String(curFolder));
if(!direct.some(b=>String(b.id)===String(el.dataset.id))||!direct.some(b=>String(b.id)===String(src)))return;
const ids=direct.map(b=>b.id).filter(id=>id!==src);
ids.splice(ids.indexOf(el.dataset.id)+(after?1:0),0,src);
if(await mutate('reorder_bookmarks',{folder_id:curFolder,ids}))toast('顺序已保存')})}
function applySel(ev,id,idx,on){const items=visible();
const validIdx=items[idx]&&String(items[idx].id)===String(id)?idx:items.findIndex(b=>String(b.id)===String(id));
if(ev.shiftKey&&lastSelIdx!==null&&validIdx>=0&&lastSelIdx<items.length){
const [a,b]=[Math.min(lastSelIdx,validIdx),Math.max(lastSelIdx,validIdx)];
for(let i=a;i<=b;i++)on?selected.add(items[i].id):selected.delete(items[i].id)}
else on?selected.add(id):selected.delete(id);
lastSelIdx=validIdx>=0?validIdx:null;syncSelUI()}
function syncSelUI(){document.querySelectorAll('.item[data-id],.item[data-pid]').forEach(el=>{const id=el.dataset.id||el.dataset.pid;const on=selected.has(id)||selected.has(+id);
el.classList.toggle('sel',on);const cb=el.querySelector('input[type=checkbox]');if(cb)cb.checked=on;
let tag=el.querySelector('.seltag');if(on&&!tag){tag=document.createElement('span');tag.className='seltag';tag.textContent='✓ 已选';el.prepend(tag)}else if(!on&&tag)tag.remove()});
const vis=visible();const sa=$('selall');if(sa&&vis.length){const n=vis.filter(b=>selected.has(b.id)).length;sa.checked=n===vis.length;sa.indeterminate=n>0&&n<vis.length}
updateBatch()}
function toggleSel(ev,id,idx){ev.stopPropagation();const dup=$('statusFilter').value==='dup';if(window.innerWidth<=700&&!dup)return;applySel(ev,id,idx,ev.target.checked);if(dup)render()}
function cardClick(ev,id,idx){
const dup=$('statusFilter').value==='dup';
if(sceneMode||(window.innerWidth<=700&&!dup))return; // 手机端不进多选，单条走⋯菜单；重复页勾选改保留除外
if(ev.target.closest('a,button,input,select,label,.acts'))return;
applySel(ev,id,idx,!selected.has(id));if(dup)render()}
function clearSel(){selected.clear();lastSelIdx=null;syncSelUI()}
function batchDetailEdit(){if(selected.size!==1)return;const id=[...selected][0];
if(curFolder==='private')openPrivateEdit(id);else openDetail(id)}
function updateBatch(){if(window.innerWidth<=700&&selected.size&&$('statusFilter').value!=='dup'){selected.clear();lastSelIdx=null;document.querySelectorAll('.item.sel').forEach(el=>el.classList.remove('sel'));document.querySelectorAll('.seltag').forEach(el=>el.remove())}
$('batchbar').style.display=selected.size&&window.innerWidth>700?'flex':'none';
$('batchinfo').textContent=`已选 ${selected.size} 条`;
const bok=$('batchOk');if(bok){const nb=[...selected].filter(id=>{const b=allBookmarks().find(x=>String(x.id)===String(id));
return b&&!b.path.startsWith('失效待恢复')&&statuses[b.url]&&statuses[b.url]!=='ok'&&!(meta.status_override||{})[b.url]}).length;
bok.style.display=nb?'':'none';bok.textContent=`✅ 标记正常（${nb}）`}
const btd=$('batchToDead');if(btd){const nd=[...selected].filter(id=>{const b=allBookmarks().find(x=>String(x.id)===String(id));
return b&&!b.path.startsWith('失效待恢复')&&(statuses[b.url]==='dead'||statuses[b.url]==='likely_dead')}).length;
btd.style.display=nd?'':'none';btd.textContent=`🗂 移入失效（${nd}）`}
const bb=$('batchBack');if(bb){const visIds=new Set(visible().map(b=>String(b.id)));
const n=[...selected].filter(id=>{if(!visIds.has(String(id)))return false;
const b=allBookmarks().find(x=>String(x.id)===String(id));return b&&b.path.startsWith('失效待恢复')}).length;
bb.style.display=n?'':'none';bb.textContent=`🏠 移回原分组（${n}）`}
const inPriv=curFolder==='private';
const show=(id,on)=>{const el=$(id);if(el)el.style.display=on?'':'none'};
show('moveWrap',!inPriv);show('batchDelBtn',!inPriv);
show('batchOpenBtn',!inPriv);show('batchCheck',!inPriv);show('batchDetail',selected.size===1);
(()=>{const el=$('batchAltWrap');if(!el)return;let on=false;
if(selected.size===1){const id=[...selected][0];
if(inPriv){const pb=privateItems.find(x=>String(x.id)===String(id));on=!!(pb&&altUrlsOf(pb).length)}
else{const bb=allBookmarks().find(x=>String(x.id)===String(id));on=!!(bb&&altUrlsOf(noteOf(bb)).length)}}
el.style.display=on?'inline-flex':'none';if(!on)hideBatchAltMenu()})();
show('batchToPrivate',!inPriv&&privateUnlocked);show('batchFromPrivate',inPriv);
const _bp=$('batchToPrivate');if(_bp)_bp.textContent=(!inPriv&&privateUnlocked)?'🪐 移入神秘星球':'';
const _bf=$('batchFromPrivate');if(_bf)_bf.textContent=inPriv?'↩ 移出神秘星球':'';
if(inPriv){show('batchOk',false);show('batchBack',false);show('batchToDead',false)}}
async function mutate(action,payload,_retry){if(sceneMode){toast('只读登录，不能修改',true);return false}const r=await fetch('/api/mutate',{method:'POST',
headers:{'Content-Type':'application/json'},body:JSON.stringify({action,hash,...payload})});
const d=await r.json().catch(()=>({}));
/* 连续快速保存时，后台补标题写入会让 hash 变化：add_bookmark 自动刷新重试一次
   （服务端有完全重复拦截，重试不会存出两条），不让这一条保存丢失 */
if(r.status===409&&action==='add_bookmark'&&!_retry){await load();return mutate(action,payload,true)}
if(r.status===409){toast(d.error||'数据已更新，已为你刷新',true);await load();return false}
if(!r.ok){toast(d.error||'操作失败',true);return false}
hash=d.hash;await load();return true}
function pickableFolders(){return folders().filter(f=>f.id==='root'||!f.path.some(t=>SPECIAL_FOLDERS.includes(t)))}
function folderOptions(sel){return pickableFolders().map(f=>
`<option value="${f.id}" ${String(f.id)===String(sel)?'selected':''}>${'　'.repeat(f.depth)}${esc(f.title.replace(/^📥 /,''))}</option>`).join('')}
// ===== 自定义下拉：全站原生 select 只做隐藏数据源，界面统一主题 =====
function enhanceSelect(sel){if(sel._csel||sel.id==='moveTarget'||!sel.parentNode)return;
if(sel.classList.contains('folderpick')){ /* 文件夹树选择：一眼看全，点选高亮；隐藏 select 仍是数据源，保存逻辑不变 */
sel.style.display='none';
const tree=document.createElement('div');tree.className='ftree';tree.setAttribute('role','listbox');tree.setAttribute('aria-label','选择文件夹');
const _fl=pickableFolders();let _top=null;_fl.forEach(f=>{if(f.depth===1)_top=f.id;f._top=f.depth>=1?_top:null});
const _kids=new Set(_fl.filter(f=>f.depth>=2).map(f=>String(f._top)));
const _selTop=(_fl.find(f=>String(f.id)===String(sel.value))||{})._top;
const _collapsed=new Set([..._kids].filter(id=>String(id)!==String(_selTop)));
tree.innerHTML=_fl.map(f=>`<div class="ftrow" role="option" data-fid="${esc(f.id)}" data-depth="${f.depth}" data-top="${esc(f._top||'')}" title="${esc(f.path.join(' / ')||f.title)}">${f.depth===1?(_kids.has(f.id)?`<button type="button" class="fttoggle" aria-label="展开或收起子文件夹" aria-expanded="${!_collapsed.has(f.id)}">${_collapsed.has(f.id)?'▸':'▾'}</button>`:'<span class="fttogsp"></span>'):'<span class="ftguide"></span>'.repeat(Math.max(0,f.depth-1))}${f.title.startsWith('📥')?inboxSvg():folderSvg(false)}<span class="ftname">${esc(f.title.replace(/^📥 /,''))}</span><span class="ftdot" title="里面有选中项"></span><span class="ftck" style="display:none">✓</span></div>`).join('');
sel.after(tree);sel._csel=tree;
const applyFold=()=>{const _sr=[...tree.querySelectorAll('.ftrow')].find(r=>String(r.dataset.fid)===String(sel.value));
tree.querySelectorAll('.ftrow').forEach(r=>{const d=+r.dataset.depth;
r.style.display=(d>=2&&_collapsed.has(r.dataset.top))?'none':'';
const tg=r.querySelector('.fttoggle');if(tg){const c=_collapsed.has(r.dataset.fid);tg.textContent=c?'▸':'▾';tg.setAttribute('aria-expanded',String(!c))}
const dt=r.querySelector('.ftdot');if(dt)dt.style.display=(_collapsed.has(r.dataset.fid)&&_sr&&+_sr.dataset.depth>=2&&String(_sr.dataset.top)===String(r.dataset.fid))?'block':'none'})};
tree.querySelectorAll('.fttoggle').forEach(tg=>tg.onclick=e=>{e.stopPropagation();e.preventDefault();
/* 任何分支都能折叠，包括选中所在分支：选中不丢，父行圆点提示里面有选中（Sze 2026-12-22 真机点箭头没反应） */
const top=tg.closest('.ftrow').dataset.fid;
_collapsed.has(top)?_collapsed.delete(top):_collapsed.add(top);applyFold()});
applyFold();
const sync=(scroll)=>{const _sr=[...tree.querySelectorAll('.ftrow')].find(r=>String(r.dataset.fid)===String(sel.value));
if(scroll&&_sr&&+_sr.dataset.depth>=2&&_collapsed.has(_sr.dataset.top)){_collapsed.delete(_sr.dataset.top);applyFold()}
tree.querySelectorAll('.ftrow').forEach(r=>{const on=String(r.dataset.fid)===String(sel.value);
r.classList.toggle('on',on);r.querySelector('.ftck').style.display=on?'':'none';
/* 只在打开/点最近chips时把选中项滚到可见，且只动树自身 scrollTop；
   平时 sync（render/状态轮询等）绝不滚动，否则用户滚树会被反复拉回选中项，像循环；
   scrollIntoView 还会连带滚动弹窗/页面，故不用 */
if(on&&scroll){const tr=tree.getBoundingClientRect(),rr=r.getBoundingClientRect();
tree.scrollTop+=rr.top-tr.top-(tree.clientHeight-rr.height)/2}});
applyFold();
const wrap=sel.parentNode.querySelector('.recentfolders');
if(wrap)wrap.querySelectorAll('button').forEach(x=>x.classList.toggle('on',String(x.dataset.fid)===String(sel.value)))};
sel._cselSync=sync;
tree.querySelectorAll('.ftrow').forEach(r=>r.onclick=()=>{sel.value=r.dataset.fid;sync();
sel.dispatchEvent(new Event('input',{bubbles:true}));sel.dispatchEvent(new Event('change',{bubbles:true}))});
sel.addEventListener('change',()=>sync());sync(true);return}
const wrap=document.createElement('span');wrap.className='csel';
sel.parentNode.insertBefore(wrap,sel);wrap.appendChild(sel);sel._csel=wrap;
const btn=document.createElement('button');btn.type='button';btn.className='csel-btn';
btn.setAttribute('aria-haspopup','listbox');
btn.innerHTML=sel.id==='sortPick'?'<span class="csel-label"></span>':'<span class="csel-label"></span><span class="csel-caret">▾</span>';if(sel.id==='sortPick'){btn.title='排序方式（点开选择）';btn.style.cursor='pointer'}
const menu=document.createElement('div');menu.className='csel-menu';menu.setAttribute('role','listbox');
wrap.append(btn,menu);
const sync=()=>{const o=sel.options[sel.selectedIndex];
const label=o?o.textContent.trim():'请选择';const lb=btn.querySelector('.csel-label');
if(lb.textContent!==label)lb.textContent=label;
if(btn.disabled!==sel.disabled)btn.disabled=sel.disabled;
const disp=sel.style.display==='none'?'none':'';
if(wrap.style.display!==disp)wrap.style.display=disp};
sel._cselSync=sync;
const build=()=>{menu.innerHTML=[...sel.options].map((o,i)=>
`<div class="csel-opt${i===sel.selectedIndex?' on':''}" role="option" data-i="${i}">${esc(o.textContent.trim())}${i===sel.selectedIndex?' <span style="float:right">✓</span>':''}</div>`).join('')
||'<div class="csel-opt">暂无选项</div>';
menu.querySelectorAll('.csel-opt[data-i]').forEach(el=>el.onclick=e=>{e.stopPropagation();
sel.selectedIndex=+el.dataset.i;wrap.classList.remove('open');sync();
sel.dispatchEvent(new Event('input',{bubbles:true}));
sel.dispatchEvent(new Event('change',{bubbles:true}));btn.focus()})};
btn.onclick=e=>{e.stopPropagation();const was=wrap.classList.contains('open');
document.querySelectorAll('.csel.open').forEach(x=>x.classList.remove('open'));
if(!was){build();sync();wrap.classList.add('open');
const r=btn.getBoundingClientRect(),mh=menu.offsetHeight,mw=menu.offsetWidth;
const up=r.bottom+mh+12>innerHeight&&r.top>mh+12;
wrap.classList.toggle('up',up);
/* 菜单固定定位：工具栏 overflow-x:auto 会把绝对定位菜单裁掉（点了像没反应），fixed 逃出裁剪 */
menu.style.position='fixed';menu.style.zIndex='400';
menu.style.left=Math.max(8,Math.min(r.left,innerWidth-mw-8))+'px';
menu.style.minWidth=r.width+'px';
if(up){menu.style.top='auto';menu.style.bottom=(innerHeight-r.top+6)+'px'}
else{menu.style.bottom='auto';menu.style.top=(r.bottom+6)+'px'}
const on=menu.querySelector('.on');if(on)on.scrollIntoView({block:'nearest'})}};
btn.onkeydown=e=>{if(e.key==='Escape'){wrap.classList.remove('open')}
else if(e.key==='ArrowDown'||e.key==='ArrowUp'){e.preventDefault();
if(!wrap.classList.contains('open')){btn.click();return}
const opts=[...menu.querySelectorAll('.csel-opt[data-i]')];
let i=opts.findIndex(x=>x.classList.contains('hl'));
i=i<0?sel.selectedIndex:Math.min(opts.length-1,Math.max(0,i+(e.key==='ArrowDown'?1:-1)));
opts.forEach(x=>x.classList.remove('hl'));
if(opts[i]){opts[i].classList.add('hl');opts[i].scrollIntoView({block:'nearest'})}}
else if(e.key==='Enter'&&wrap.classList.contains('open')){
const hl=menu.querySelector('.hl');if(hl){e.preventDefault();hl.click()}}};
sel.addEventListener('change',sync);sync()}
function enhanceSelects(root){(root||document).querySelectorAll('select').forEach(enhanceSelect)}
function syncCustomSelects(){document.querySelectorAll('select').forEach(x=>{if(x._cselSync)x._cselSync()})}
document.addEventListener('click',e=>{if(!e.target.closest('.csel'))
document.querySelectorAll('.csel.open').forEach(x=>x.classList.remove('open'))});
document.addEventListener('scroll',e=>{if(e.target&&e.target.closest&&e.target.closest('.csel-menu'))return;
document.querySelectorAll('.csel.open').forEach(x=>x.classList.remove('open'))},true);
addEventListener('resize',()=>document.querySelectorAll('.csel.open').forEach(x=>x.classList.remove('open')));
// ===== 自定义确认框（替代原生 confirm）=====
let _cfmResolve=null;
let _cfmPromise=null;
function confirmDlg(msg,okText,title,danger,altText,sub,cancelText){if(_cfmPromise)return _cfmPromise;_cfmPromise=new Promise(res=>{
$('cfmTitle').textContent=title||'确认';
$('cfmBody').innerHTML=esc(msg)+(sub?`<div class="cfm-sub">${esc(sub)}</div>`:'');
const ok=$('cfmOk');ok.textContent=okText||'确定';ok.className=danger?'danger':'primary';
const alt=$('cfmAlt');alt.style.display=altText?'':'none';if(altText)alt.textContent=altText;$('cfmCancel').textContent=cancelText||'取消';
_cfmResolve=res;const _cf=$('cfm');_cf.style.position='';_cf.style.margin='';_cf.style.left='';_cf.style.top='';_cf.showModal();
(danger?$('cfmCancel'):ok).focus()});return _cfmPromise}
function cfmDone(v){const c=$('cfm');if(c.open)c.close();_cfmPromise=null;
if(_cfmResolve){_cfmResolve(v);_cfmResolve=null}}
function dlgSnapshot(){const parts=[...dlg.querySelectorAll('#dlgBody input,#dlgBody select,#dlgBody textarea')].map(el=>el.type==='checkbox'||el.type==='radio'?el.checked:el.value);dlg.querySelectorAll('#dlgBody .addstar').forEach(el=>parts.push('star:'+el.getAttribute('aria-pressed')));const _ds=$('d_stars');if(_ds)parts.push('rating:'+_ds.textContent);const _ip=$('d_icon_prev');if(_ip)parts.push('icon:'+(_ip.getAttribute('src')||''));return parts.join('\u0001')}
function dlgDirty(){if(dlg.open)bmGuardRestore();return dlg.open&&dlg._snap!==undefined&&dlgSnapshot()!==dlg._snap}
let _closeDlgPromise=null;
async function closeDlg(){if(_closeDlgPromise)return _closeDlgPromise;const _p=(async()=>{document.querySelectorAll('.hm-drag-ghost,.hm-insert-line').forEach(g=>g.remove());if(!dlg.open)return true;if(dlgDirty()&&!await confirmDlg('有未保存的改动，放弃并关闭吗？','放弃','未保存的改动',true,null,null,'继续编辑'))return false;if(dlg.open)dlg.close();return true})();_closeDlgPromise=_p;_p.finally(()=>{if(_closeDlgPromise===_p)_closeDlgPromise=null});return _p}
function bmGuardRestore(){dlg.querySelectorAll('[data-bm-exp]').forEach(el=>{if(!el._bmTouched&&el.value!==el.dataset.bmExp)el.value=el.dataset.bmExp})}
function bmExpect(el,v){if(el){el.value=v;el.dataset.bmExp=v}}
function bmGuardEl(el,rnd){if(['checkbox','radio','file','date','time','hidden','password'].includes(el.type))return;
el.dataset.bmExp=el.value;el._bmTouched=false;if(el.name)el.name=el.name+'-'+(rnd||Math.random().toString(36).slice(2,8));
const touch=()=>{if(!el._bmTouched&&el.value!==el.dataset.bmExp)el.value=el.dataset.bmExp;el._bmTouched=true};
['pointerdown','keydown','beforeinput','paste','compositionstart','drop'].forEach(ev=>el.addEventListener(ev,touch,true));
el.addEventListener('input',()=>{if(!el._bmTouched&&el.value!==el.dataset.bmExp)el.value=el.dataset.bmExp})}
function bmGuardSetup(){const rnd=Math.random().toString(36).slice(2,8);
dlg.querySelectorAll('#dlgBody input,#dlgBody textarea').forEach(el=>bmGuardEl(el,rnd));
[30,80,150,300,600,1000,1800,3000].forEach(t=>setTimeout(()=>{if(dlg.open)bmGuardRestore()},t))}
function showDlg(title,bodyHtml,onOk){document.querySelectorAll('.hm-drag-ghost,.hm-insert-line').forEach(g=>g.remove());dlg.classList.remove('wide');dlg.classList.remove('adddlg');dlg.classList.remove('detaildlg');dlg.classList.remove('hmdlg');
const _hh=dlg.querySelector('.hmhead');
if(_hh){dlg.insertBefore($('dlgTitle'),_hh);
const _r0=_hh.querySelector('.row');if(_r0)dlg.appendChild(_r0);_hh.remove()}
const _r=dlg.querySelector('.row');if(_r)dlg.appendChild(_r);
$('dlgTitle').textContent=title;$('dlgBody').innerHTML=bodyHtml;bmGuardSetup();
$('dlgOk').textContent='保存';$('dlgOk').className='primary';$('dlgCancel').textContent='取消';$('dlgCancel').style.display='';
$('dlgOk').onclick=async()=>{bmGuardRestore();if(await onOk())dlg.close()};
$('dlgCancel').onclick=()=>closeDlg();
dlg._snap=undefined;dlg.style.position='';dlg.style.margin='';dlg.style.left='';dlg.style.top='';dlg.showModal();enhanceSelects(dlg);syncCustomSelects();dlg._snap=dlgSnapshot();
const first=dlg.querySelector('input');if(first)first.focus()}
dlg.addEventListener('cancel',e=>{e.preventDefault();closeDlg()});
dlg.addEventListener('click',e=>{if(e.target!==dlg)return;const r=dlg.getBoundingClientRect();if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)closeDlg()});
$('cfm').addEventListener('cancel',e=>{e.preventDefault();cfmDone(false)});
$('cfm').addEventListener('keydown',e=>{if(e.key==='Escape'){e.preventDefault();e.stopPropagation();cfmDone(false)}});
$('cfm').addEventListener('click',e=>{const c=$('cfm');if(e.target!==c)return;const r=c.getBoundingClientRect();if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)cfmDone(false)});
dlg.addEventListener('keydown',e=>{if(e.key==='Escape'){e.preventDefault();e.stopPropagation();closeDlg();return}if(e.key==='Enter'&&!e.isComposing&&!/TEXTAREA|SELECT/.test(e.target.tagName)&&e.target.type!=='checkbox'){e.preventDefault();$('dlgOk').click()}})
function starToggleHtml(id,on){return `<button type="button" id="${id}" class="addstar ${on?'on':''}" aria-pressed="${!!on}" title="星标收藏：保存时自动抓取正文快照存档，链接失效后可看存档"><span class="st">${on?'★':'☆'}</span><span class="addstar-txt">星标收藏</span><span class="cnt">失效可看存档</span></button>`}
function bindStarToggle(id,on){let v=!!on;const el=$(id);if(el)el.onclick=()=>{v=!v;el.classList.toggle('on',v);el.setAttribute('aria-pressed',String(v));el.querySelector('.st').textContent=v?'★':'☆'};return()=>v}
function growTitle(el){if(!el)return;const fit=()=>{el.style.height='auto';const cs=getComputedStyle(el),lh=parseFloat(cs.lineHeight)||20,pad=(parseFloat(cs.paddingTop)||0)+(parseFloat(cs.paddingBottom)||0)+2,max=lh*3+pad;el.style.height=Math.min(el.scrollHeight,max)+'px';el.style.overflowY=el.scrollHeight>max?'auto':'hidden'};el.addEventListener('input',fit);el.addEventListener('keydown',e=>{if(e.key==='Enter'&&!e.isComposing){e.preventDefault();$('dlgOk').click()}});el._fitTitle=fit;fit()}
function openAdd(preset){if(sceneMode){toast('只读登录，不能添加',true);return}showDlg('＋ 新增书签',`<div class="addprev" id="f_prev" style="display:${preset?'flex':'none'}"><img id="f_fav" alt="" src="${preset?'/api/favicon?v=2&u='+encodeURIComponent(new URL(preset).origin):''}" onerror="this.style.visibility='hidden'"><span><span class="dom" id="f_dom">${preset?esc(domainOf(preset)):''}</span><br><span class="cnt addprev-sub">收藏到书签栏，同步到各浏览器</span></span></div><label>网址<span class="req" title="必填">*</span>（填完自动抓标题，可粘贴多条批量收藏）</label><input id="f_url" name="bm-add-url" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')" required aria-required="true" placeholder="https://…" value="${esc(preset||'')}">
<label>标题</label><textarea id="f_title" name="bm-add-title" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')" class="titlegrow" rows="1"></textarea><div id="f_hint" style="font-size:13px;color:var(--muted);margin-top:6px"></div>
<label class="f-folder-label">文件夹</label><select id="f_folder" class="folderpick">${folderOptions((findFolder(curFolder)||curFolder==='root')?curFolder:(folders().find(f=>f.title==='📥 先收着')?.id||'root'))}</select>
<button type="button" id="f_star" class="addstar" aria-pressed="false" title="星标收藏：保存时自动抓取正文快照存档，链接失效后可看存档"><span class="st">☆</span><span class="addstar-txt">星标收藏</span><span class="cnt">失效可看存档</span></button>
<details style="margin:8px 0"><summary style="cursor:pointer">备注 / 出处（可选）</summary>
<label>备注（仅管理网页可见，不同步到浏览器）</label><input id="f_note" name="bm-add-note" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')" placeholder="写一句备注…">
<label>出处链接（论坛原帖地址，链接失效/更新时回原帖找）</label><input id="f_source" name="bm-source-url" value="" placeholder="https://…（选填）" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')">
<label style="display:flex;gap:8px;align-items:center"><input type="checkbox" id="f_follow" style="width:auto"> 关注原帖更新（太久没回看会在待处理提醒）</label></details>`,
async()=>{const url=$('f_url').value.trim(),note=$('f_note').value.trim(),srcRaw=$('f_source').value.trim(),src=normSourceUrl(srcRaw),follow=$('f_follow').checked,starred=addStar;
const ok=await mutate('add_bookmark',{title:$('f_title').value,url,folder_id:$('f_folder').value,title_manual:!!$('f_title').dataset.manual});
if(ok){if(note||src||follow||starred){await saveNote(url,{note,source_url:src,source_follow:follow,...(starred?{starred:true}:{})});render();
toast(srcRaw&&!src?'书签已添加（出处没识别，已跳过）':(starred?'书签已添加并星标，正在抓正文存档':'书签已添加'))}else toast('书签已添加')}return ok});
dlg.classList.add('adddlg');growTitle($('f_title'));if($('f_title'))$('f_title').addEventListener('input',e=>{e.target.dataset.manual='1'});
if(matchMedia('(max-width:700px)').matches&&$('f_title'))$('f_title').placeholder='自动抓取，可后补';let addStar=false;const starBtn=$('f_star');
if(starBtn)starBtn.onclick=()=>{addStar=!addStar;starBtn.classList.toggle('on',addStar);
starBtn.setAttribute('aria-pressed',String(addStar));starBtn.querySelector('.st').textContent=addStar?'★':'☆'};
const _det=dlg.querySelector('details'),_sum=_det&&_det.querySelector('summary');
if(_sum)_sum.addEventListener('click',e=>{e.preventDefault();_det.open=!_det.open; // 手机上原生折叠常被吸底行/键盘遮挡，显式切换并滚到可见
if(_det.open)setTimeout(()=>_sum.scrollIntoView({block:'nearest',behavior:'smooth'}),50)});
$('f_url').addEventListener('input',()=>{const u=$('f_url').value.trim();const pv=$('f_prev');if(!pv)return;
if(/^https?:\/\//i.test(u)){pv.style.display='flex';$('f_dom').textContent=domainOf(u);
const fv=$('f_fav');fv.style.visibility='';try{fv.src='/api/favicon?v=2&u='+encodeURIComponent(new URL(u).origin)}catch(e){fv.style.visibility='hidden'}}else pv.style.display='none'});
/* 重复/同站判断只用本地已加载数据，同步即时给出，不等网络；
   抓标题是唯一慢操作，异步进行、不阻塞保存，保存后服务端还会再校验重复并异步补标题 */
const checkLocal=url=>{const hint=$('f_hint');let keepHint='';
const all=allBookmarks().filter(isNormalBookmark);
const dup=all.find(b=>normUrl(b.url)===normUrl(url));
if(dup){if(hint){hint.className='warn';hint.textContent='⚠️ 已在「'+String(dup.path||'未分组').split(' / ').pop()+'」，不用再存'}return{dup:true,keepHint}};
try{const dom=domainOf(url).replace(/^www\./,'');
const same=dom?all.filter(b=>domainOf(b.url).replace(/^www\./,'')===dom):[];
if(same.length){const cnt={};same.forEach(b=>cnt[b.path||'未分组']=(cnt[b.path||'未分组']||0)+1);
const best=Object.entries(cnt).sort((a,b)=>b[1]-a[1])[0][0];
const f=best==='未分组'?null:folders().find(x=>best.endsWith(x.title));if(f&&$('f_folder').value!==f.id){$('f_folder').value=f.id;syncCustomSelects()}
const ignored=!!((meta.same_site_ignore||{})[dom]);
if(!ignored&&hint){hint.className='warn';
keepHint=same.length===1
?'⚠️ 本站已收藏 1 条：「'+(same[0].title||same[0].url)+'」（在「'+(same[0].path||'未分组')+'」），确认还要再收藏吗？'
:'⚠️ 本站已收藏 '+same.length+' 条（多在「'+best+'」），确认还要再收藏吗？';
hint.textContent=keepHint;
const btn=document.createElement('button');btn.type='button';btn.className='ignore-site';btn.textContent='忽略本站';
btn.onclick=async()=>{btn.disabled=true;
try{const r=await fetch('/api/same-site-ignore',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({domain:dom})});
if(!r.ok)throw new Error('ignore failed');
meta.same_site_ignore=meta.same_site_ignore||{};meta.same_site_ignore[dom]=1;
keepHint='已忽略本站，以后添加这个站不再提醒';
hint.className='';hint.textContent=keepHint;toast('已忽略 '+dom)}
catch(e){btn.disabled=false;toast('忽略失败，请重试',true)}};
hint.appendChild(btn)}
else if(hint){hint.className='';hint.textContent=''}}
else if(hint){hint.className='';hint.textContent=''}}catch(e){}
return{dup:false,keepHint}};
const fetchTitleFor=async(url,keepHint)=>{const hint=$('f_hint');const mob=matchMedia('(max-width:700px)').matches;
const setTHint=(txt,ph)=>{if(keepHint||(hint&&hint.className==='warn'))return;if(mob){if($('f_title'))$('f_title').placeholder=ph;if(hint)hint.textContent=''}else if(hint)hint.textContent=txt};
if($('f_title')&&!$('f_title').value){setTHint('正在抓取标题…（可直接保存，保存后自动补）','正在抓取标题…');
try{const r=await fetch('/api/fetch-title',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({url})});
const d=await r.json();
/* 连续快速保存时旧请求回来不能串到下一个弹窗：网址对不上或标题已手填就丢弃 */
if(!$('f_url')||$('f_url').value.trim()!==url||!$('f_title')||$('f_title').value)return;
if(d.title){bmExpect($('f_title'),d.title);if($('f_title')._fitTitle)$('f_title')._fitTitle();setTHint('','自动抓取，没抓到保存后补')}
else setTHint('没抓到标题，保存后会自动再补，也可手动填','没抓到，保存后自动补，也可手动填')}catch(e){
if($('f_url')&&$('f_url').value.trim()===url)setTHint('抓取失败，保存后会自动再补，也可手动填','没抓到，保存后自动补，也可手动填')}}};
let _chkT=null;
$('f_url').addEventListener('input',()=>{clearTimeout(_chkT);
_chkT=setTimeout(()=>{const u=$('f_url')?.value.trim();
if(u&&/^https?:\/\/[^\s]+\.[^\s]+/i.test(u))checkLocal(u)},200)});
$('f_url').addEventListener('blur',()=>{const url=$('f_url').value.trim();if(!url)return;
const{keepHint}=checkLocal(url);fetchTitleFor(url,keepHint)});
/* 粘贴多条链接（名称：链接 逐行等）直接切批量预览，保留已选文件夹 */
const _toBatch=t=>{if(extractUrls(t).length>1){const fid=$('f_folder')?.value;dlg.close();openBatchAdd(t,fid);return true}return false};
$('f_url').addEventListener('paste',e=>{const t=(e.clipboardData||window.clipboardData)?.getData('text')||'';
if(_toBatch(t)){e.preventDefault();e.stopPropagation()}});
let _multiT=null;$('f_url').addEventListener('input',()=>{clearTimeout(_multiT);
_multiT=setTimeout(()=>{if(dlg.open&&$('f_url'))_toBatch($('f_url').value)},350)});
if(preset)$('f_url').dispatchEvent(new Event('blur'))}
function openEdit(id){openDetailEdit(id)}
function openMove(id){const b=allBookmarks().find(x=>x.id===id);if(!b)return;
showDlg('移动书签',`<label>移动到文件夹</label><select id="f_folder" class="folderpick">${folderOptions(b.folderId)}</select>`,
async()=>{const ok=await mutate('move_bookmarks',{ids:[id],folder_id:$('f_folder').value});
if(ok)toast('已移动');return ok})}
async function copyLink(id,btn){const b=allBookmarks().find(x=>x.id===id);if(!b)return;
try{await navigator.clipboard.writeText(b.url);toast('已复制链接',false,{undo:false});
if(btn){const old=btn.textContent;btn.textContent='✓';btn.classList.add('copied');
clearTimeout(btn._copyTimer);btn._copyTimer=setTimeout(()=>{btn.textContent=old;btn.classList.remove('copied')},1200)}}
catch(e){toast('复制失败，请手动复制',true);showDlg('复制链接',`<label>手动复制这个链接</label><input id="cp_url" name="bm-copy-url" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly value="${esc(b.url)}">`,
async()=>true);$('dlgOk').textContent='关闭';setTimeout(()=>{$('cp_url').select()},50)}}
async function delOne(id){const b=allBookmarks().find(x=>x.id===id);
if(await confirmDlg(`删除「${b?b.title:id}」？删除后仍可恢复。`,
'删除','删除书签',true)){selected.delete(id);
if(await mutate('delete_bookmarks',{ids:[id]}))toast('已删除 1 条')}}
async function batchMarkNormal(){const items=[...selected].map(id=>allBookmarks().find(x=>String(x.id)===String(id)))
.filter(b=>b&&!b.path.startsWith('失效待恢复')&&statuses[b.url]&&statuses[b.url]!=='ok'&&!(meta.status_override||{})[b.url]);
if(!items.length){toast('选中的没有异常状态，无需标记正常');return}
if(!await confirmDlg(`把选中的 ${items.length} 条标记为正常？\n\n${items.slice(0,10).map(b=>'· '+(b.title||b.url)).join('\n')}${items.length>10?'\n…等 '+items.length+' 条':''}\n\n只改状态标记，不移动文件夹。标记后后续检查不再判它们失效。`,'标记正常','批量标记正常'))return;
const r=await fetch('/api/status-override',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({urls:items.map(b=>b.url),on:true})});
if(r.ok){meta.status_override=meta.status_override||{};
items.forEach(b=>{meta.status_override[b.url]=1;statuses[b.url]='ok';clearStatusNotes(b.url)});
selected.clear();toast(`已标记正常 ${items.length} 条（未移动位置）`);render()}else toast('操作失败',true)}
async function moveToDead(ids){const items=allBookmarks().filter(b=>ids.map(String).includes(String(b.id))&&!b.path.startsWith('失效待恢复')&&(statuses[b.url]==='dead'||statuses[b.url]==='likely_dead'));
if(!items.length){toast('选中的没有失效/大概率失效书签');return}
if(!await confirmDlg(`把下面 ${items.length} 条移入「失效待恢复」？\n\n${items.slice(0,10).map(b=>'· '+(b.title||b.url)).join('\n')}${items.length>10?'\n…等 '+items.length+' 条':''}\n\n不删除，站点恢复后可移回原分组。`,'移入失效','移入失效待恢复'))return;
let ok=true;const dIds=items.filter(b=>statuses[b.url]==='dead').map(b=>b.id),lIds=items.filter(b=>statuses[b.url]!=='dead').map(b=>b.id);
if(dIds.length)ok=await mutate('move_to_path',{ids:dIds,path:['失效待恢复','确认失效']})&&ok;
if(lIds.length)ok=await mutate('move_to_path',{ids:lIds,path:['失效待恢复','大概率失效']})&&ok;
if(ok){items.forEach(b=>selected.delete(b.id));toast(`已移入失效待恢复 ${items.length} 条`);render()}}
function batchMoveToDead(){moveToDead([...selected])}
async function batchDelete(){if(await confirmDlg(`删除选中的 ${selected.size} 条书签？删除后仍可恢复。`,'删除','批量删除',true)){
const n=selected.size;if(await mutate('delete_bookmarks',{ids:[...selected]})){selected.clear();toast(`已删除 ${n} 条`);render()}}}
async function batchMove(){const n=selected.size;const f=folders().find(x=>x.id===$('moveTarget').value);
if(!await confirmDlg(`把选中的 ${n} 条移动到「${f?f.title.replace(/^📥 /,''):'所选文件夹'}」？`,'移动','批量移动'))return;
if(await mutate('move_bookmarks',{ids:[...selected],folder_id:$('moveTarget').value})){selected.clear();toast(`已移动 ${n} 条`);render()}}
function openAddFolder(parentId){if(sceneMode){toast('只读登录，不能修改',true);return}showDlg(parentId?'新建子文件夹':'新建文件夹',`<label>名称</label><input id="f_title" name="bm-folder-new-name" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')">
<label>上级文件夹</label><select id="f_folder" class="folderpick">${folderOptions(parentId||(curFolder==='all'?'root':curFolder))}</select>`,
async()=>{const ok=await mutate('add_folder',{title:$('f_title').value,parent_id:$('f_folder').value});
if(ok)toast('文件夹已创建');return ok})}
function findFolder(id){let found=null;(function walk(nodes){for(const n of nodes){
if(n.type==='folder'){if(String(n.id)===String(id))found=n;walk(n.children)}}})(tree);return found}
function openRename(id){const f=findFolder(id);if(!f)return;
showDlg('重命名文件夹',`<label>名称</label><input id="f_title" name="bm-folder-rename" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')" value="${esc(f.title)}">`,
async()=>{const ok=await mutate('rename_folder',{id,title:$('f_title').value});
if(ok)toast('已重命名');return ok})}
async function delFolder(id){const f=findFolder(id);if(!f)return;const cnt=countBookmarks(f.children);
if(!cnt){if(await confirmDlg(`删除空文件夹「${f.title}」？`,'删除文件夹','删除文件夹',true)){
if(curFolder===id)curFolder='all';
if(await mutate('delete_folder',{id}))toast('文件夹已删除')}return}
const code=String(Math.floor(1000+Math.random()*9000));
showDlg('⚠️ 删除非空文件夹',`<p style="line-height:1.8">文件夹「<b>${esc(f.title)}</b>」里有 <b style="color:var(--danger,#dc2626)">${cnt} 条书签</b>，删除会连带全部删掉（删除后可恢复）。</p>
<p style="line-height:1.8">确认码：<b style="font-size:22px;letter-spacing:4px">${code}</b></p>
<label>输入确认码<input id="delFolderCode" name="bm-del-folder-code" inputmode="numeric" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')" placeholder="输入上面 4 位数字" style="letter-spacing:4px;font-size:16px"></label>`,
async()=>{if($('delFolderCode').value.trim()!==code){toast('确认码不一致，未删除',true);return false}
if(curFolder===id)curFolder='all';
if(await mutate('delete_folder',{id}))toast(`文件夹已删除，${cnt} 条书签`);
return true});
$('dlgOk').textContent='确认删除';$('dlgOk').className='danger';
setTimeout(()=>$('delFolderCode')?.focus(),60)}
function placeCtx(ev){const m=$('ctxmenu');m.style.display='block';
const w=m.offsetWidth,h=m.offsetHeight,pad=8;let x=ev.clientX,y=ev.clientY;
if(x+w>innerWidth-pad)x=ev.clientX-w;
if(y+h>innerHeight-pad)y=ev.clientY-h;
m.style.left=Math.max(pad,Math.min(x,innerWidth-w-pad))+'px';
m.style.top=Math.max(pad,Math.min(y,innerHeight-h-pad))+'px'}
function ctxMenu(ev,id){ev.preventDefault();ev.stopPropagation();if(sceneMode){const b=allBookmarks().find(x=>x.id===id);if(!b)return false;const m=$('ctxmenu');m.innerHTML=`<div onclick="window.open('${esc(b.url)}','_blank');hideCtx()">↗ 打开链接</div><div onclick="copyLink('${id}');hideCtx()">🔗 复制链接</div>`;placeCtx(ev);return false}
const b=allBookmarks().find(x=>x.id===id);if(!b)return false;
const m=$('ctxmenu');
m.innerHTML=`<div onclick="window.open('${esc(b.url)}','_blank')">↗ 打开链接</div>
<div onclick="copyLink('${id}');hideCtx()">🔗 复制链接</div>
${altUrlsOf(noteOf(b)).map((u,i,a)=>`<div title="${esc(u)}" onclick="window.open('${esc(u)}','_blank','noopener');hideCtx()">打开备用地址${a.length>1?' '+(i+1):''} · ${esc(domainOf(u)||u)}</div>`).join('')}
${noteOf(b).source_url?`<div onclick="openSource('${id}');hideCtx()">📍 打开出处（原帖）</div>`:''}
<div onclick="openDetail('${id}');hideCtx()">ℹ️ 详情</div>
${privateUnlocked?`<div onclick="moveToPrivate('${id}');hideCtx()">🪐 移入神秘星球</div>`:''}
<div onclick="toggleStar('${id}');hideCtx()">${noteOf(b).starred?'☆ 取消星标':'⭐ 星标收藏'}</div>
<div onclick="openReminder('${id}');hideCtx()">⏰ 待看提醒</div>
<div onclick="openMove('${id}');hideCtx()">${folderSvg(false)}移动到…</div>
${(statuses[b.url]==='dead'||statuses[b.url]==='likely_dead')?`<div onclick="wayback('${esc(b.url)}');hideCtx()">🗄 查看存档</div>`:''}
${b.path.startsWith('失效待恢复')?`<div onclick="moveBackOrig(['${id}']);hideCtx()" title="移回原文件夹，状态恢复正常">🏠 移回原分组（恢复正常）</div>`
:((meta.status_override||{})[b.url]?`<div onclick="statusOverride('${id}',false);hideCtx()">↩ 已手动标记正常 · 点击取消</div>`
:(statuses[b.url]&&statuses[b.url]!=='ok'?`<div onclick="statusOverride('${id}',true);hideCtx()" title="只改状态，不移动位置">🟢 标记为正常（只改状态）</div>${(statuses[b.url]==='dead'||statuses[b.url]==='likely_dead')?`<div onclick="moveToDead(['${id}']);hideCtx()" title="移入失效待恢复，不删除">🗂 移入失效待恢复</div>`:''}`:''))}
<div class="danger" onclick="delOne('${id}');hideCtx()">🗑 删除</div>`;
placeCtx(ev);return false}
function hideCtx(){$('ctxmenu').style.display='none'}
document.addEventListener('click',hideCtx);
document.addEventListener('keydown',e=>{
if(e.key==='Escape'){if(_bmDetailId)closeBmDetail();hideCtx();document.querySelectorAll('.pf-menu.show').forEach(m=>m.classList.remove('show'));if($('palette').classList.contains('open'))closePalette();/* 弹窗 Esc 只走原生 cancel 一条路径，不在此重复 closeDlg */}
const typing=/INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName)||document.activeElement.isContentEditable;
if(e.key==='/'&&!typing){e.preventDefault();$('q').focus();$('q').select()}
if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'){e.preventDefault();
if($('palette').classList.contains('open')){closePalette();return}
if(dlg.open){closeDlg().then(ok=>{if(ok)openPalette()});return}openPalette()}
if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='a'&&!typing&&window.innerWidth>700){
e.preventDefault();visible().forEach(b=>selected.add(b.id));syncSelUI()}
if(e.altKey&&!e.ctrlKey&&!e.metaKey&&e.code==='KeyN'&&!dlg.open){e.preventDefault();
if($('palette').classList.contains('open'))closePalette();openAdd()}});
function extractUrls(text){const suf='com|cn|net|org|io|xyz|top|me|cc|tv|co|app|dev|site|online|info|biz|gov|edu|club|vip|store|tech|ai|so|la|fm|gg|sh|ac|uk|jp|kr|de|fr|do|wiki|blog|news|pro|name|mobi|asia|tel|int|mil|museum|travel|jobs|cat|post|geo|wang|ren|xin|pub|red|kim|life|world|today|live|video|games|group|zone|city|cool|fun|space|website|host|press|social|network|systems|solutions|company|center|agency|digital|media|design|studio|works|tools|cloud|email|link|click|download|stream|chat|date|loan|men|party|racing|review|science|trade|webcam|win|bid|date|faith|accountant|cricket|work|ninja|rocks|guru|expert|gifts|land|house|homes|properties|rentals|estate|builders|construction|contractors|plumbing|repair|cleaning|care|health|clinic|dental|doctor|hospital|school|college|university|academy|training|courses|education|family|kids|baby|toys|pets|dog|cat|fish|farm|garden|flowers|food|recipes|restaurant|cafe|bar|pub|beer|wine|coffee|pizza|kitchen|fitness|yoga|run|bike|car|cars|auto|motorcycles|boats|flights|hotels|vacations|tours|guide|reviews|support|help|faq|info|中国|公司|网络|在线|网址|商城|店铺|集团|科技|娱乐|游戏|时尚|食品|健康|教育|旅游|新闻|博客|论坛|社区|信息|服务|中心|平台|品牌|购物|酒店|餐厅|咖啡|啤酒|中文|公益|政务|军事|移动|联通|电信';
const tail='(?::\\d{1,5})?(?:[\\/?#][^\\s<>"\'，。；、）】》」]*)?';
const re=new RegExp('(?:https?:\\/\\/|www\\.)[^\\s<>"\'，。；、）】》」]+|(?<![\\w@.\\/-])(?:localhost|(?:[a-z0-9\\u3400-\\u9fff](?:[a-z0-9\\u3400-\\u9fff-]*[a-z0-9\\u3400-\\u9fff])?\\.)+(?:local|lan|home|internal)|(?:192\\.168\\.\\d{1,3}\\.\\d{1,3}|10\\.\\d{1,3}\\.\\d{1,3}\\.\\d{1,3})|172\\.(?:1[6-9]|2\\d|3[01])\\.\\d{1,3}\\.\\d{1,3})'+tail+'|(?<![\\w@.\\/-])(?:[a-z0-9\\u3400-\\u9fff](?:[a-z0-9\\u3400-\\u9fff-]*[a-z0-9\\u3400-\\u9fff])?\\.)+(?:'+suf+')(?![\\w-]|\\.[a-z]{2,})'+tail,'gi');
const raw=(text||'').match(re)||[];
return [...new Set(raw.map(u=>{u=u.replace(/[.,;:!?，。；：！？、)）\]}>]+$/,'');
if(/^https?:\/\//i.test(u))return u;
const host=u.split(/[\/?#]/)[0].replace(/:\d+$/,'').toLowerCase();
const local=host==='localhost'||/\.(local|lan|home|internal)$/.test(host)||/^(192\.168\.|10\.|172\.(1[6-9]|2\d|3[01])\.)/.test(host);
return (local?'http://':'https://')+u}).filter(u=>/^https?:\/\/[^\s]+/i.test(u)&&!/^https?:\/\/\d+\.\d+\.\d+$/.test(u)))]}
/* 多链接批量收藏：添加弹窗粘贴/空白处粘贴共用。先本地识别条数与名称预览，
   再向服务端解析短链+抓标题更新预览，确认后逐条存（重复跳过）。 */
function localBatchItems(text){const seen=new Set();return extractUrls(text).filter(u=>!seen.has(normUrl(u))&&seen.add(normUrl(u))).map(u=>{
const bare=u.replace(/^https?:\/\//i,'');let idx=text.indexOf(u);if(idx<0)idx=text.indexOf(bare);let label='';
if(idx>0){label=text.slice(0,idx).split('\n').pop().split(/[；;]/).pop().trim().replace(/^(?:[-*•·]\s*|\d+\s*[.、)）]\s*)/,'').replace(/[:：\s]+$/,'').trim();
if(label.length>60||/https?:\/\//i.test(label))label=''}
return{url:u,original_url:u,title:label||domainOf(u)||u,label}})}
function openBatchAdd(text,presetFolderId){if(sceneMode){toast('只读登录，不能添加',true);return}
let items=localBatchItems(text);if(!items.length)return;
const renderPreview=()=>{const box=$('batchPrev');if(!box)return;
const seen=new Set(allBookmarks().filter(isNormalBookmark).map(b=>normUrl(b.url)));let fresh=0;
box.innerHTML=items.map(it=>{const dup=seen.has(normUrl(it.url));if(!dup){seen.add(normUrl(it.url));fresh++}
return `<div style="display:flex;gap:8px;align-items:baseline;padding:5px 0;border-bottom:1px solid var(--border)">
<span style="flex:1;min-width:0"><b style="font-weight:600">${esc(it.title||domainOf(it.url)||it.url)}</b><br>
<span class="cnt" style="word-break:break-all">${esc(it.url)}</span></span>
${dup?'<span class="cnt" style="color:var(--warn,#d97706);white-space:nowrap">已收藏，跳过</span>':''}</div>`}).join('');
const head=$('batchHead');if(head)head.textContent=`识别到 ${items.length} 条${fresh<items.length?'，其中 '+(items.length-fresh)+' 条已收藏将跳过':''}`;
const ok=$('dlgOk');if(ok){ok.textContent=fresh?`确认收藏 ${fresh} 条`:'都已收藏过';ok.disabled=!fresh}};
showDlg('批量收藏 '+items.length+' 条',`<div id="batchHead" style="font-size:13px;color:var(--muted);margin-bottom:4px"></div>
<div id="batchPrev" style="max-height:240px;overflow:auto"></div>
<label>存入文件夹</label><select id="f_folder" class="folderpick">${folderOptions(presetFolderId||folders().find(f=>f.title==='📥 先收着')?.id||'root')}</select>
<details style="margin:8px 0"><summary style="cursor:pointer">共用备注 / 出处（可选，几条共用同一个原帖时填）</summary>
<label>共用备注（仅管理网页可见）</label><input id="f_note" name="bm-batch-note" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')" placeholder="写一句备注…">
<label>共用出处链接（论坛原帖地址）</label><input id="f_source" name="bm-source-url" value="" placeholder="https://…（选填）" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')">
<label style="display:flex;gap:8px;align-items:center"><input type="checkbox" id="f_follow" style="width:auto"> 关注原帖更新</label></details>`,
async()=>{const note=$('f_note').value.trim(),srcRaw=$('f_source').value.trim(),src=normSourceUrl(srcRaw),follow=$('f_follow').checked,folderId=$('f_folder').value;
const seen=new Set(allBookmarks().filter(isNormalBookmark).map(b=>normUrl(b.url)));
let ok=0,dupSkip=0;for(const it of items){if(seen.has(normUrl(it.url))){dupSkip++;continue}seen.add(normUrl(it.url));
const title=(it.title&&it.title!==domainOf(it.url))?it.title:'';
if(await mutate('add_bookmark',{title,url:it.url,folder_id:folderId,keep_title:!!title,title_manual:!!it.label})){ok++;
if(note||src||follow)await saveNote(it.url,{note,source_url:src,source_follow:follow})}}
if(note||src||follow)render();
toast('已收藏 '+ok+' 条'+(dupSkip?'，跳过重复 '+dupSkip+' 条':'')+(srcRaw&&!src?'（出处没识别，已跳过）':''));return true});
renderPreview();
fetch('/api/collect-preview',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text})})
.then(r=>r.ok?r.json():null).then(d=>{if(d&&d.items&&d.items.length&&$('batchPrev')){items=d.items;
$('dlgTitle').textContent='批量收藏 '+items.length+' 条';renderPreview()}}).catch(()=>{})}
let _qPrev='',_qGuard=false;
function handlePastedUrl(text){if(sceneMode||dlg.open||document.getElementById('subModalOv'))return false;
const urls=extractUrls((text||'').trim());
if(!urls.length)return false;
if(urls.length>1){_qGuard=true;$('q').value='';_qPrev='';openBatchAdd(text);_qGuard=false;return true}
const dup=allBookmarks().find(b=>normUrl(b.url)===normUrl(urls[0]));
_qGuard=true;
if(dup){$('q').value=domainOf(urls[0])||urls[0];_qPrev=$('q').value;
$('q').dispatchEvent(new Event('input',{bubbles:true}));
toast('⚠️ 已在「'+String(dup.path||'未分组').split(' / ').pop()+'」，不用再存')}
else{$('q').value='';_qPrev='';openAdd(urls[0])}
_qGuard=false;return true}
function sentenceUrl(v){ // 整句里含单个链接、且链接外还有明显文本（逐字打纯域名时值≈链接本身，不触发）
const urls=extractUrls((v||'').trim());if(urls.length!==1)return null;
const bare=urls[0].replace(/^https?:\/\//i,'');
const shown=v.includes(urls[0])?urls[0].length:bare.length; // 原文带协议头时按原文长度算
return (v.trim().length-shown>=6)?urls[0]:null}
let _qTimer=null,_qBurst=[]; // 记录最近插入量：IME 粘贴常分段 commitText，单次增量/长度差都靠不住
function qBurst(n){const now=Date.now();_qBurst=_qBurst.filter(x=>now-x.t<800);
if(n>0)_qBurst.push({t:now,n});return _qBurst.reduce((s,x)=>s+x.n,0)}
function qScheduleCheck(force){clearTimeout(_qTimer);const v0=$('q').value;
_qTimer=setTimeout(()=>{if(_qGuard||$('q').value!==v0)return; // 防抖期内值稳定才判
if($('q').dataset.composing==='1'){qScheduleCheck(force);return} // 还在组字，等 compositionend 后再查
if(force||qBurst(0)>=12){if(sentenceUrl(v0)||extractUrls(v0).length>1)handlePastedUrl(v0)}},force?60:350)}
$('q').addEventListener('paste',e=>{
const text=((e.clipboardData||window.clipboardData)?.getData('text')||'');
if(handlePastedUrl(text)){e.preventDefault();e.stopPropagation()}});
$('q').addEventListener('beforeinput',e=>{ // 手机键盘粘贴常不触发 paste，靠 inputType 识别
if(e.inputType==='insertFromPaste'&&e.data&&handlePastedUrl(e.data))e.preventDefault()});
$('q').addEventListener('compositionstart',()=>{$('q').dataset.composing='1'});
$('q').addEventListener('compositionend',e=>{delete $('q').dataset.composing;if(document.activeElement!==$('q'))return;
qBurst((e.data||'').length); // 输入法剪贴板粘贴走 composition 提交，提交后整句检查
if((e.data||'').length>=8)qScheduleCheck(true)}); // 只认整段提交，逐词组字打字不触发
$('q').addEventListener('input',e=>{
const v=$('q').value,delta=v.length-_qPrev.length;_qPrev=v;
if(_qGuard||document.activeElement!==$('q'))return;
qBurst(e.data?e.data.length:Math.max(delta,0));
if(e.inputType==='insertFromPaste'||delta>=8){if(handlePastedUrl(v))return}
qScheduleCheck(false)}); // 防抖兜底：分段插入/替换粘贴/组字误判都在值稳定后复查
document.addEventListener('paste',e=>{
const t=e.target;if(sceneMode||/INPUT|TEXTAREA|SELECT/.test(t.tagName)||t.isContentEditable||dlg.open||document.getElementById('subModalOv'))return;
const text=(e.clipboardData||window.clipboardData)?.getData('text')||'';
const urls=extractUrls(text);
if(!urls.length)return;e.preventDefault();
if(urls.length===1){openAdd(urls[0]);return}
openBatchAdd(text)});
async function logout(){await fetch('/api/logout',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});location.reload()}
$('q').addEventListener('input',()=>{if(document.activeElement!==$('q')&&!_qGuard)return;lastSelIdx=null;const v=$('q').value.trim();if(v&&!routeOf(v)){homeMode=false;curFolder='all'}render()});$('statusFilter').addEventListener('change',render);
(function(){let old=localStorage.bm_sort;
if(old==='created_desc'||old==='created_asc'){localStorage.bm_sort_dir=old==='created_asc'?'asc':'desc';old='created'}
if(['default','title','created','open_count','recent_open'].includes(old))$('sortSel').value=old;
syncSortChips()})();
$('groupSel').value=localStorage.bm_group||'folder';
$('groupSel').addEventListener('change',e=>{localStorage.bm_group=e.target.value;render()});
document.querySelectorAll('#modebtns button').forEach(b=>b.onclick=()=>setDisplay(b.dataset.mode));
function markRailPops(){
document.querySelectorAll('#fontPop button').forEach(b=>b.classList.toggle('on',b.dataset.font===(localStorage.bm_font||'medium')));
document.querySelectorAll('#themePop button').forEach(b=>b.classList.toggle('on',b.dataset.themeOpt===(localStorage.bm_theme||'light')))}
function applyTheme(){const t=localStorage.bm_theme||'light';
const eff=t==='auto'?(matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light'):t;
if(eff==='light')delete document.documentElement.dataset.theme;
else document.documentElement.dataset.theme=eff}
function setTheme(t){localStorage.bm_theme=t;applyTheme();markRailPops();hideRailPops()}
try{matchMedia('(prefers-color-scheme: dark)').addEventListener('change',()=>{
if(localStorage.bm_theme==='auto')applyTheme()})}catch(e){}
function setFont(f){localStorage.bm_font=f;
if(f==='medium')delete document.documentElement.dataset.font;else document.documentElement.dataset.font=f;
markRailPops();hideRailPops()}
function hideRailPops(){document.querySelectorAll('.railpop').forEach(x=>x.classList.remove('show'))}
function railPop(id,ev){ev.stopPropagation();const el=$(id),was=el.classList.contains('show');
hideRailPops();if(!was)el.classList.add('show');markRailPops()}
document.addEventListener('click',e=>{if(!e.target.closest('.railpop'))hideRailPops()});
markRailPops();
$('selall').addEventListener('change',e=>{if(window.innerWidth<=700)return;visible().forEach(b=>e.target.checked?selected.add(b.id):selected.delete(b.id));syncSelUI()});
document.addEventListener('click',e=>{if(!selected.size)return;
if(!e.target.closest('main'))return;
if(e.target.closest('.item,button,a,input,select,label,.toolbar,.dashcard,.seghead,dialog,#ctxmenu'))return;
clearSel()});
$('menubtn').onclick=()=>$('side').classList.toggle('show');
document.addEventListener('click',e=>{if(window.innerWidth<=700&&$('side').classList.contains('show')
&&!e.target.closest('#side,#bottomnav,#mobFloat'))$('side').classList.remove('show')});
/* 手机抽屉左滑关闭 */
(()=>{let sx=0,sy=0;const el=$('side');
el.addEventListener('touchstart',e=>{sx=e.touches[0].clientX;sy=e.touches[0].clientY},{passive:true});
el.addEventListener('touchend',e=>{if(window.innerWidth>700)return;
const dx=e.changedTouches[0].clientX-sx,dy=e.changedTouches[0].clientY-sy;
if(dx<-60&&Math.abs(dy)<80)el.classList.remove('show')},{passive:true})})();
/* 手机文件夹钮：滑动时滑入，停 2 秒滑出隐藏，不挡内容（Sze 2026-12-24） */
(()=>{let t=null,sy=null;const f=$('mobFloat');if(!f)return;
const hide=()=>{if($('side').classList.contains('show')){t=setTimeout(hide,2000);return}f.classList.remove('show')};
const show=()=>{if(!matchMedia('(max-width:700px)').matches||document.body.classList.contains('view-software')||document.body.classList.contains('readonly'))return;
f.style.visibility='';f.classList.add('show');clearTimeout(t);t=setTimeout(hide,2500)};
document.addEventListener('scroll',show,{passive:true,capture:true});
document.addEventListener('touchstart',e=>{sy=e.touches[0]?e.touches[0].clientY:null},{passive:true,capture:true});
document.addEventListener('touchmove',e=>{const y=e.touches[0]?e.touches[0].clientY:null;
if(sy===null||y===null||Math.abs(y-sy)>6)show()},{passive:true,capture:true});
window.addEventListener('wheel',show,{passive:true});
window.addEventListener('pageshow',()=>setTimeout(show,300));
new MutationObserver(()=>{if(!document.body.classList.contains('view-software'))show()})
.observe(document.body,{attributes:true,attributeFilter:['class']});
setTimeout(show,600)})();


// ===== 拼音首字母（GB2312 一级汉字分界表，浏览器内建表）=====
let _pyMap=null;
function pinyinInitials(text){if(!_pyMap){_pyMap={};
const bounds=[['a',0xB0A1],['b',0xB0C5],['c',0xB2C1],['d',0xB4EE],['e',0xB6EA],['f',0xB7A2],['g',0xB8C1],['h',0xB9FE],['j',0xBBF7],['k',0xBFA6],['l',0xC0AC],['m',0xC2E8],['n',0xC4C3],['o',0xC5B6],['p',0xC5BE],['q',0xC6DA],['r',0xC8BB],['s',0xC8F6],['t',0xCBFA],['w',0xCDDA],['x',0xCEF4],['y',0xD1B9],['z',0xD4D1]];
try{const dec=new TextDecoder('gb2312');
for(let code=0xB0A1;code<=0xD7F9;code++){const ch=dec.decode(new Uint8Array([code>>8,code&255]));
if(ch.length===1&&ch!=='�'){let init='';for(const [l,b] of bounds)if(code>=b)init=l;_pyMap[ch]=init}}}catch(e){}}
return [...(text||'')].map(ch=>_pyMap[ch]||ch.toLowerCase()).join('')}
// ===== 顶部提示条（仅未处理变化时显示，可关闭，不弹窗）=====
function tcPending(){return window._tcCount||0}
function dismissTc(){try{localStorage.bm_tc_dismissed_date=dlToday();localStorage.removeItem('bm_tc_dismissed')}catch(e){}renderBanner()}
function fetchTcCount(){if(window._tcCount!==undefined||window._tcFetching||sceneMode)return;window._tcFetching=true;
fetch('/api/title-clean/preview',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'}).then(r=>{if(!r.ok)throw new Error(r.status);return r.json()}).then(d=>{window._tcCount=d.count||0;window._tcFetching=false;renderBanner();const b=document.getElementById('tc_preview_btn');if(b){b.disabled=!window._tcCount;b.textContent=window._tcCount?'✂️ 标题精简预览（'+window._tcCount+' 条待确认）':'✂️ 标题精简预览（暂无待确认）'}}).catch(()=>{window._tcFetching=false;if(!window._tcRetry){window._tcRetry=true;setTimeout(fetchTcCount,3000)}})}
function fmtTime(t){return t?new Date(t*1000).toLocaleString('zh-CN',{month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit',hour12:false}):'未知'}
function syncHeaderH(){const h=document.querySelector('header');if(h&&h.offsetHeight>20)document.documentElement.style.setProperty('--headerH',h.offsetHeight+'px')}
addEventListener('resize',syncHeaderH);
function renderBanner(){syncHeaderH();fetchTcCount();const pend=meta.pending_changes;const el=$('banner');
const due=typeof dueReminders==='function'?dueReminders():[];
const dismissed=sessionStorage.bm_rem_dismissed&&Date.now()-+sessionStorage.bm_rem_dismissed<12*3600*1000;
const remHtml=(due.length&&!dismissed)?`<span class="btext">⏰ 待看提醒：<b>${due.length}</b> 条到期</span>
<button onclick="reminderAction('view')">查看</button>
<button onclick="reminderAction('snooze')">全部延后 3 天</button>
<button onclick="reminderAction('read')">全部标已读</button>
<button title="关闭（12 小时内不再提示）" onclick="reminderAction('dismiss')">✕</button>`:'';
const calDue=typeof calDueEvents==='function'?calDueEvents():[];
/* 关闭只关当时那批：记住关闭时的事项 id 集合（当天内有效）；新增/改期的事项不在集合里，横幅重新弹；
   旧版按日期一刀切「今天不再提示」，新增今日事项也被压住不弹，已废弃 */
let _calDisIds=[];try{const _cd=JSON.parse(localStorage.bm_cal_dismissed2||'null');
if(_cd&&_cd.d===calTodayStr()&&Array.isArray(_cd.ids))_calDisIds=_cd.ids}catch(e){}
/* 10 分钟后再提醒：只延后当时那批；新增事项不在集合里照样立刻弹；到期定时重弹，刷新后按时间判定 */
let _calSnz=null;try{_calSnz=JSON.parse(localStorage.bm_cal_snooze||'null')}catch(e){}
const _snzActive=_calSnz&&_calSnz.until>Date.now()&&Array.isArray(_calSnz.ids);
if(_snzActive){clearTimeout(window._calSnzTimer);window._calSnzTimer=setTimeout(()=>renderBanner(),Math.min(_calSnz.until-Date.now()+200,2147483647))}
const calNew=calDue.filter(ev=>!_calDisIds.includes(ev.id)&&!(_snzActive&&_calSnz.ids.includes(ev.id)));
const calHtml=calNew.length?`<span class="btext" title="${esc(calDue.map(ev=>ev.title+'（'+ev.date+'）').join('、'))}">📌 重要事项到期 <b>${calDue.length}</b> 条：${calDue.slice(0,3).map(ev=>`<b>${esc(ev.title)}</b>（${ev.date===calTodayStr()?'今天':ev.date<calTodayStr()?'已过期 '+esc(ev.date):esc(ev.date)+' 到期'}）`).join('、')}${calDue.length>3?' 等':''}</span>
${calDue.slice(0,2).map(ev=>`<button onclick="calEventAct('done','${ev.id}')">完成「${esc(ev.title)}」</button>`).join('')}
${calDue.length>2?`<button onclick="calDoneAll([${calDue.map(ev=>`'${ev.id}'`).join(',')}])">全部完成（${calDue.length}）</button>`:''}
<button title="10 分钟后再提醒" onclick="snoozeCalBanner()">10分钟后再提醒</button>
<button title="关闭后今天不再提醒（新增到期事项会再提示，明天未完成还会提醒）" onclick="dismissCalBanner()">✕</button>`:'';
const tcHtml=(!sceneMode&&tcPending()&&localStorage.bm_tc_dismissed_date!==dlToday())?`<span class="btext">✂️ 标题精简有 <b>${tcPending()}</b> 条待确认（存量长标题可批量改短，勾选确认后才改）</span><button class="primary" style="margin-left:auto" onclick="openTitleClean()">查看预览确认</button><button title="今天不再提示" onclick="dismissTc()">✕</button>`:'';
const dupG=dupUrls().size,dupKnown=meta.dup_known||0;
const dupHtml=dupG>dupKnown?`<span class="btext" title="可能是某台电脑的浏览器自带书签同步开着，请检查各浏览器自带书签同步是否关闭（只关「书签」一项）">🔁 发现 <b>${dupG-dupKnown}</b> 组新重复书签（共 ${dupG} 组），可能是某台电脑的浏览器自带书签同步开着。请检查各浏览器自带书签同步是否关闭（只关「书签」一项）。</span>
<button onclick="openDupView()">查看并处理重复</button>
<button title="关闭，下次再出现新重复才提示" onclick="dismissDup()">✕</button>`:'';
const checkHtml=(()=>{if(sceneMode)return'';
const lc=meta.last_check;if(!lc)return'';
try{if(localStorage.bm_check_banner_dismissed===String(lc.at))return''}catch(e){}
const all=allBookmarks().filter(b=>!b.path.startsWith('重复副本'));
const c={ok:0,dead:0,likely_dead:0,blocked:0,unreachable:0};
all.forEach(b=>{const st=statuses[b.url];if(st in c)c[st]++});
const unchecked=all.length-(c.ok+c.dead+c.likely_dead+c.blocked+c.unreachable);
return `<div class="checkline brow"><span class="btext">🩺 链接检测 · 上次 ${fmtTime(lc.at)}：正常 <b>${c.ok}</b> · 失效 <b>${c.dead+c.likely_dead}</b> · 被拦截 <b>${c.blocked}</b> · 连不上 <b>${c.unreachable}</b>${unchecked>0?` · 未检测 <b>${unchecked}</b>`:''}</span><button onclick="pick('history')">检查记录</button><button title="关闭，下次检测后再提示" onclick="dismissCheckBanner(${lc.at})">✕</button></div>`})();
const _ps=pendSplit();const nd=_ps.nd,rc=_ps.rc,del=_ps.del;
if(!nd.length&&!rc.length){
el.innerHTML=[tcHtml,calHtml,remHtml,dupHtml].filter(Boolean).map(x=>'<div class="brow">'+x+'</div>').join('')+checkHtml;return}
el.innerHTML=`<span class="btext">🩺 链接复查有新变化：${nd.length?`新失效 <b>${nd.length}</b> 条`:''}${nd.length&&rc.length?'，':''}${rc.length?`已恢复 <b>${rc.length}</b> 条`:''}${del.length?`${nd.length||rc.length?'，':''}<s>已删除 <b>${del.length}</b> 条</s>（已不在书签库，不用处理）`:''}</span>
${nd.length?'<button onclick="processPending(\'dead\')">新失效移入失效待恢复</button>':''}
${rc.length?'<button onclick="processPending(\'recovered\')">已恢复移回原分组</button>':''}
<button onclick="pick(\'history\')">查看检查记录</button>
<button style="margin-left:auto" title="关闭，下次复查有新变化再提示" onclick="dismissBanner()">✕</button>`+checkHtml+[tcHtml,calHtml,remHtml,dupHtml].filter(Boolean).map(x=>'<div class="brow">'+x+'</div>').join('')}
function dismissCheckBanner(at){try{localStorage.bm_check_banner_dismissed=String(at)}catch(e){}try{prefPush()}catch(e){}renderBanner()}
function dismissCalBanner(){try{localStorage.bm_cal_dismissed2=JSON.stringify({d:calTodayStr(),ids:calDueEvents().map(e=>e.id)})}catch(e){}renderBanner()}
function snoozeCalBanner(){try{localStorage.bm_cal_snooze=JSON.stringify({until:Date.now()+10*60*1000,ids:calDueEvents().map(e=>e.id)})}catch(e){}toast('好，10 分钟后再提醒');renderBanner()}
async function dismissBanner(){await fetch('/api/dismiss-changes',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});
delete meta.pending_changes;render()}
async function processPending(kind){const pend=meta.pending_changes;if(!pend)return;
const _ps2=pendSplit();const urls=kind==='dead'?_ps2.nd:_ps2.rc;
const items=allBookmarks().filter(b=>urls.includes(b.url));
const ids=items.map(b=>b.id);
const destOf=b=>{const o=(meta.dead_orig||{})[b.url];return o&&o.length?o:['📥 先收着']};
const listHtml=items.map(b=>`<div class="chgitem"><span class="cntchip ${statuses[b.url]==='dead'?'dead':statuses[b.url]==='likely_dead'?'likely':'ok'}" style="flex:none">${statuses[b.url]==='dead'?'失效':statuses[b.url]==='likely_dead'?'大概率失效':'已恢复'}</span><span class="t" title="${esc(b.url)}">${esc(b.title||b.url)}</span><span class="dom">${kind==='recovered'?'→ '+esc(destOf(b).join(' / ')):esc(domainOf(b.url))}</span></div>`).join('');
const _dupN=kind==='recovered'?items.filter(b=>allBookmarks().some(x=>!x.path.startsWith('失效待恢复')&&normUrl(x.url)===normUrl(b.url))).length:0;
const confirmed=await new Promise(res=>{showDlg(kind==='dead'?'确认移入失效待恢复':'确认移回原分组',
`<p style="font-size:14px;line-height:1.7">${kind==='dead'
?`下面 <b>${items.length}</b> 条将被移入「失效待恢复」（确认失效/大概率失效分开存放，不删除，站点恢复还能移回来）：`
:`下面 <b>${items.length}</b> 条已恢复，将移回各自原分组、状态恢复正常（原文件夹未知时进「📥 先收着」）：`}</p>${_dupN?`<p style="color:var(--st-dead-fg,#b91c1c)"><b>⚠️ 其中 ${_dupN} 条原分类已有同链接，恢复会形成重复，建议删除副本不要恢复。</b></p>`:''}<div class="chgwrap">${listHtml}</div>`,
async()=>{res(true);return true});
$('dlgOk').textContent=kind==='dead'?'确认移入':'确认移出';
$('dlgCancel').onclick=()=>{res(false);dlg.close()}});
if(!confirmed)return;
let ok=true;
if(kind==='dead'){const deadIds=ids.filter(id=>{const b=allBookmarks().find(x=>x.id===id);return statuses[b.url]==='dead'});
const likelyIds=ids.filter(id=>!deadIds.includes(id));
if(deadIds.length)ok=await mutate('move_to_path',{ids:deadIds,path:['失效待恢复','确认失效']})&&ok;
if(likelyIds.length)ok=await mutate('move_to_path',{ids:likelyIds,path:['失效待恢复','大概率失效']})&&ok}
else{const groups={};items.forEach(b=>{const k=destOf(b).join('\u0001');
(groups[k]=groups[k]||{path:destOf(b),ids:[]}).ids.push(b.id)});
for(const g of Object.values(groups))ok=await mutate('move_to_path',{ids:g.ids,path:g.path})&&ok}
if(ok){const left={...pend,new_dead:kind==='dead'?[]:_ps2.nd,recovered:kind==='recovered'?[]:_ps2.rc,deleted:_ps2.del};
if(!left.new_dead.length&&!left.recovered.length)await dismissBanner(); /* 只剩已删除不用处理，直接清掉不再弹 */
else{meta.pending_changes=left;render()}
if(kind==='recovered'){await fetch('/api/status-override',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({urls:items.map(b=>b.url),on:true})}).catch(()=>{})}
toast(kind==='recovered'?`已移回原分组 ${ids.length} 条，状态恢复正常`:`已处理 ${ids.length} 条`)}}
async function moveExtras(csv){const ids=csv.split(',').filter(Boolean);
if(!ids.length)return;
if(await mutate('move_to_path',{ids,path:['重复副本']})){ids.forEach(id=>selected.delete(id));render();toast(`已把 ${ids.length} 条多余副本移入重复副本`)}}
function batchMoveBackOrig(){const visIds=new Set(visible().map(b=>String(b.id)));
const ids=[...selected].map(String).filter(id=>visIds.has(id));
if(!ids.length){toast('当前列表里没有选中的失效书签',true);return}
moveBackOrig(ids,'selected')}
async function moveBackOrig(ids,scope){const idSet=new Set((ids||[]).map(String));
const items=allBookmarks().filter(b=>idSet.has(String(b.id))&&b.path.startsWith('失效待恢复'));
if(!items.length){toast('选中的不在失效待恢复里',true);return}
const destOf=b=>{const o=(meta.dead_orig||{})[b.url];return o&&o.length?o:['📥 先收着']};
const outside=allBookmarks().filter(b=>!b.path.startsWith('失效待恢复')&&!b.path.startsWith('回收站'));
const dupOf=b=>outside.find(x=>normUrl(x.url)===normUrl(b.url));
const dupItems=items.filter(b=>dupOf(b));
const cleanItems=items.filter(b=>!dupOf(b));
window._moveBackCleanIds=cleanItems.map(b=>String(b.id));
const listHtml=items.map(b=>{const dup=dupOf(b);
return `<div class="chgitem"><span class="cntchip ${dup?'likely':'ok'}" style="flex:none">${dup?'⚠️ 已有同链接':'移回'}</span><span class="t" title="${esc(b.url)}">${esc(b.title||b.url)}</span><span class="dom">→ ${esc(destOf(b).join(' / '))}${dup?' · 原分类已有「'+esc(dup.path||'未分组')+'」':''}</span></div>`}).join('');
const dupWarn=dupItems.length?`<p style="font-size:14px;line-height:1.7;color:var(--st-dead-fg,#b91c1c)"><b>⚠️ 其中 ${dupItems.length} 条原分类已有同链接，恢复会形成重复。</b>建议不要恢复这些副本，直接删除副本即可；原分类那份不受影响。</p>
${cleanItems.length?`<p><button type="button" onclick="dlg.close();moveBackOrig(window._moveBackCleanIds,'selected')">只移回不重复的 ${cleanItems.length} 条</button></p>`:''}`:'';
const scopeText=scope==='all'?'全部已恢复项':'已选中的';
const confirmed=await new Promise(res=>{showDlg('确认移回原分组',
`<p style="font-size:14px;line-height:1.7">下面 <b>${items.length}</b> 条（${scopeText}）将移回各自原分组（原文件夹未知时进「📥 先收着」）：</p>${dupWarn}<div class="chgwrap">${listHtml}</div>`,
async()=>{res(true);return true});
$('dlgOk').textContent=dupItems.length?'仍要全部移回':'确认移回';
$('dlgCancel').onclick=()=>{res(false);dlg.close()}});
if(!confirmed)return;
const groups={};items.forEach(b=>{const k=destOf(b).join('\u0001');
(groups[k]=groups[k]||{path:destOf(b),ids:[]}).ids.push(b.id)});
let ok=true;for(const g of Object.values(groups))ok=await mutate('move_to_path',{ids:g.ids,path:g.path})&&ok;
if(ok){await fetch('/api/status-override',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({urls:items.map(b=>b.url),on:true})}).catch(()=>{});
meta.status_override=meta.status_override||{};items.forEach(b=>{meta.status_override[b.url]=1;statuses[b.url]='ok';clearStatusNotes(b.url);selected.delete(b.id)});
toast(`已移回原分组 ${items.length} 条，状态恢复正常`);render()}}
function dupCopies(){return allBookmarks().filter(b=>b.path.startsWith('重复副本'))}
async function deleteDupCopies(){const items=dupCopies();
if(!items.length){toast('没有重复副本');return}
if(!await confirmDlg(`删除 ${items.length} 条重复副本？原分类已保留一份，删除后仍可恢复。`,'删除副本','清理重复副本',true))return;
if(await mutate('delete_bookmarks',{ids:items.map(b=>b.id)}))toast(`已删除重复副本 ${items.length} 条`)}
function restoreRecoveredTop(){const items=allBookmarks().filter(b=>
(b.path.startsWith('失效待恢复 / 确认失效')||b.path.startsWith('失效待恢复 / 大概率失效'))
&&statuses[b.url]==='ok');
const dupN=dupCopies().length;
if(!items.length){toast(dupN?`暂无已恢复项；另有 ${dupN} 条重复副本可直接删除`:'失效待恢复里暂无已恢复项');return}
if(dupN)toast(`重复副本 ${dupN} 条不参与一键恢复，可单独删除`);
moveBackOrig(items.map(b=>b.id),'all')}
async function restoreOne(id){if(await mutate('restore_bookmarks',{ids:[id]}))toast('已恢复到先收着')}
function markOpened(url){if(sceneMode)return;fetch('/api/opened',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({url})});
meta.opened=meta.opened||{};const o=meta.opened[url];
const nowS=Math.floor(Date.now()/1000);meta.opened[url]={count:(typeof o==='number'?1:(o?.count||0))+1,last:nowS,events:[...(o?.events||[]),nowS].slice(-300)}}
async function statusOverride(id,on){const b=allBookmarks().find(x=>x.id===id);if(!b)return;
const r=await fetch('/api/status-override',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({url:b.url,on})});
if(r.ok){meta.status_override=meta.status_override||{};
if(on){meta.status_override[b.url]=1;statuses[b.url]='ok';clearStatusNotes(b.url);toast('已标记正常');render()}
else{delete meta.status_override[b.url];toast('已取消手动标记，状态按最近检测结果显示');await load()}
}else toast('操作失败',true)}
async function wayback(url){toast('正在查询 Wayback 存档…');
try{const r=await fetch('/api/wayback?url='+encodeURIComponent(url));const d=await r.json();
if(d.available)window.open(d.url,'_blank');else toast(d.error||'Wayback 没有这个页面的存档',true)}
catch(e){toast('Wayback 查询失败',true)}}
function pickRandom(){setPanel('views');const all=allBookmarks();
randomIds=[...all].sort(()=>Math.random()-0.5).slice(0,12).map(b=>b.id);pick('random')}
// ===== 快速收藏 bookmarklet =====
function openBookmarklet(){const base=location.origin;
const code=`javascript:void(window.open('${base}/quick-add?url='+encodeURIComponent(location.href)+'&title='+encodeURIComponent(document.title),'bmquick','width=460,height=560'))`;
showDlg('⚡ 快速收藏',`<p style="font-size:14px;line-height:1.7">把下面这个按钮<b>拖到浏览器书签栏</b>，以后在任意网页点它，就能把当前页存进书签（自动带标题、可选文件夹、查重提示）。临时电脑也能用，不用装插件。</p>
<p style="text-align:center;margin:18px 0"><a href="${esc(code)}" style="background:var(--accent);color:#fff;padding:10px 22px;border-radius:10px;text-decoration:none;font-weight:600">🔖 收藏到 书途同归 Markway</a></p>
<p style="font-size:13px;color:var(--muted)">手机上：把管理网页添加到主屏幕，点图标即可像 App 一样打开查找和添加书签。</p>`,
async()=>true);$('dlgOk').textContent='知道了'}
// ===== 审阅模式 =====
function reviewGroups(){const items=allBookmarks().filter(b=>
(b.path.startsWith('📥 先收着')||b.path.startsWith('待整理')||b.folderId==='root')&&!reviewSkip.has(domainOf(b.url)||b.url));
const groups={};items.forEach(b=>{const d=domainOf(b.url)||'(无域名)';(groups[d]=groups[d]||[]).push(b)});
return Object.entries(groups).sort((a,b)=>b[1].length-a[1].length)}
function suggestFolder(domain){const same=allBookmarks().filter(b=>domainOf(b.url)===domain&&b.path
&&!b.path.startsWith('📥 先收着')&&!b.path.startsWith('待整理')&&!b.path.startsWith('失效待恢复')&&!b.path.startsWith('回收站'));
if(!same.length)return null;const cnt={};same.forEach(b=>cnt[b.path]=(cnt[b.path]||0)+1);
return Object.entries(cnt).sort((a,b)=>b[1]-a[1])[0][0]}
function openReview(){const groups=reviewGroups();
if(!groups.length){toast('先收着和未分组都处理完了 🎉');return}
const [domain,items]=groups[0];const sug=suggestFolder(domain);
showDlg(`🧹 审阅（还剩 ${groups.length} 组）`,
`<p style="font-size:14px"><b>${esc(domain)}</b> 共 ${items.length} 条：</p>
<div style="max-height:180px;overflow:auto;font-size:13px;color:var(--muted)">${items.slice(0,12).map(b=>'· '+esc(b.title)).join('<br>')}${items.length>12?'<br>…':''}</div>
<label>移动到文件夹${sug?`（建议：${esc(sug)}）`:''}</label>
<select id="rv_folder" class="folderpick">${folderOptions('root')}</select>`,
async()=>{const ok=await mutate('move_bookmarks',{ids:items.map(b=>b.id),folder_id:$('rv_folder').value});
if(ok){toast(`已移动 ${items.length} 条`);setTimeout(openReview,350)}return ok});
if(sug){const f=folders().find(x=>sug.endsWith(x.title));if(f){$('rv_folder').value=f.id;syncCustomSelects()}}
$('dlgOk').textContent='确认移动';
const skip=document.createElement('button');skip.textContent='跳过这组';
skip.onclick=()=>{reviewSkip.add(domain);dlg.close();openReview()};
dlg.querySelector('.row').prepend(skip)}
// ===== 检查记录 + 立即检查 =====
const SRCNAME={'vps':'VPS 国内','vps-manual':'VPS 手动','github':'GitHub 国外'};
let _histSeq=0;
async function renderHistory(){const seq=++_histSeq;subEl().className=_subModal?'submodal-body':'';if(!_subModal)$('listinfo').textContent='历次链接检查记录';
if(!window._hist)subEl().innerHTML='<div class="empty">加载中…</div>';
const d=await (await fetch('/api/check-history')).json();
if(seq!==_histSeq||(!_subModal&&curFolder!=='history'))return;
const h=d.history||[];
const _ps3=pendSplit();const _nd=_ps3.nd.length,_rc=_ps3.rc.length,_del=_ps3.del.length;
const pendBar=(_nd||_rc)?`<div class="viewnote" style="margin-bottom:10px;display:flex;gap:8px;align-items:center;flex-wrap:wrap"><span>🩺 待处理变化：${_nd?`新失效 <b>${_nd}</b> 条`:''}${_nd&&_rc?'，':''}${_rc?`已恢复 <b>${_rc}</b> 条`:''}${_del?`${_nd||_rc?'，':''}<s>已删除 <b>${_del}</b> 条</s>（不用处理）`:''}（只提示，确认清单后才移动）</span>${_nd?`<button class="primary" onclick="processPending('dead')">新失效移入失效待恢复</button>`:''}${_rc?`<button class="primary" onclick="processPending('recovered')">已恢复移回原分组</button>`:''}<button onclick="dismissBanner()">忽略本次</button></div>`:'';
const checkBtn=`<div class="histwrap">${pendBar}<div style="margin-bottom:10px"><button id="checkbtn" class="primary" onclick="checkNow()" title="只用 VPS 国内一个位置检测全部链接（礼貌限速，预计几分钟，开始后显示预计时长）；想更准用双端检测">🩺 单端检测（国内）</button>
<button id="dualbtn" onclick="checkDual()" title="手动一键双端：同时触发服务器检测 + GitHub 国外复查（需已在设置里配令牌；不配置则手动双端不生效，定期检测照常。）；礼貌限速，预计几分钟">🌐 双端检测</button>
<button id="localbtn" onclick="localRecheck()" title="只复测已标被拦截/连不上的异常链接，用你这台电脑的浏览器网络，能打开的自动标记正常；不查全部链接">💻 本机复测异常链接</button>
<button id="stalebtn" onclick="openStaleCleanup()" title="手动整理：收藏满 90 天且从未打开的才算久未打开；收藏时间未知的单独分组，不冒充老书签。不进自动任务，你想整理时点开看">🧹 久未打开整理</button>
<span id="checkhint" class="cnt" style="margin-left:8px"></span>
${h.length>1?`<button style="float:right" onclick="clearOldHistory(${h.length})" title="只保留最近一条检查记录，书签状态不受影响">🧹 清空旧记录</button>`:''}
<div class="viewnote" style="margin-top:8px;line-height:1.85">
<div class="checknote-head" onclick="toggleCheckNote()"><b>失效怎么判断（保守判定，宁可漏判不误删）</b><button type="button" id="checkNoteBtn" onclick="event.stopPropagation();toggleCheckNote()">${localStorage.bm_check_note_open==='0'?'展开说明':'收起说明'}</button></div>
<div id="checkNoteBody" style="display:${localStorage.bm_check_note_open==='0'?'none':'block'}">
✅ <b>正常</b>：任一检测位置能打开，就算活着（服务器单位置，或配了 GitHub 时双位置任一）。<br>
⛔ <b>被拦截</b>：403/401/429/5xx 等，站点活着但拦服务器 IP（如 Cloudflare 验证），<b>不算失效</b>。<br>
❓ <b>连不上</b>：超时/连接失败/内网地址，慢不等于死，<b>不算失效</b>，不会自动移入失效区。<br>
⚠️ <b>大概率失效</b>：域名 DNS 解析失败（域名多半没了），或 404 且复核仍负面（含一处 404、另一处被拦截/连不上），或返回 200 但页面正文是「404 Not Found」（软 404），或域名根/首页书签返回 200 但页面标题与书签标题完全对不上（内容已变：含博彩等高危词标「⚠️ 风险·内容已变慎点」不要轻易打开，仅零重合标「内容可能已变」弱提示；只提示不自动挪，确认没事可标记正常压制）。<br>
❌ <b>确认失效</b>：404/410 经 GET 二次复核仍死，且已有检测证据均为负面（404 或 DNS 失败）。<br>
定期检测是后端内置、默认周五晚 20:00 自动跑，可在设置→定期检测改开关、星期和时间，顺带复查没图标的站点；关掉则不自动检测。配了 GitHub 国外复查时结果双位置合并，国外站点不会只因国内连不上就被误判；没配就只有服务器单位置，判定依然保守。周汇报邮件周五晚发送（需已配邮箱且未关闭，与定期检测时间无关）。检测<b>只提示、从不自动移动或删除</b>；移入/移回都要你看清单二次确认。失效区里恢复判定只认「正常」，变成「被拦截」只记待确认、不算恢复。本机复测用你这台电脑的网络，更接近实际打开结果。<br>
🤝 <b>礼貌检测</b>：同域名并发 1、间隔 2-3 秒随机抖动，全局低并发，不打站、不触发限流，所以一轮要几分钟，手动检测显示预计时长。同域名已有正常条时，其余被拦截推断为正常并标注「同域名推断」（存量被拦截也会补算，不等下次检测）；404/大概率失效/失效不推断，删帖照样标出来。</div></div>
<div id="checkbar" style="display:none;height:6px;border-radius:99px;background:var(--hover);margin-top:8px;overflow:hidden"><i id="checkbarFill" style="display:block;height:100%;width:0;background:var(--accent);border-radius:99px;transition:width .4s ease"></i></div></div>`;
setTimeout(()=>{syncCheckBtn(d.progress);
if(d.progress&&d.progress.running){_cfWasRunning=true;syncCheckFloat(d.progress);
if(!_checkTimer)_checkTimer=setInterval(pollCheck,2000)}},0);
if(!h.length){window._hist=h;subEl().innerHTML=checkBtn+'<div class="empty">还没有检查记录，点上方「单端检测（国内）」或「双端检测」跑一次</div></div>';return}
subEl().innerHTML=checkBtn+h.map((r,i)=>{const c=r.counts||{};
const when=new Date(r.at*1000).toLocaleString('zh-CN',{hour12:false});
return `<div class="viewcard histcard" title="点击查看详情" onclick="showHistory(${i})"><span class="histchev">›</span>
<button class="histdel" title="删除这条记录（不影响书签状态）" onclick="event.stopPropagation();delHistory(${r.at})">🗑</button>
<h4 style="margin-bottom:4px;padding-right:36px">🩺 ${when} <span class="cnt">${esc(SRCNAME[r.source]||r.source)} · ${esc(r.scope||'全部链接')} · 共 ${r.total} 条</span></h4>
${r.interrupted?`<div><span class="cntchip likely">⚠️ 检测中断 · 已跑 ${r.done??'?'}/${r.total} 条 · 状态未更新，请重新检测</span></div>`:`<div><span class="cntchip ok">✅ 正常 ${c.ok||0}</span><span class="cntchip blocked">⛔ 被拦截 ${c.blocked||0}</span><span class="cntchip unreachable">❓ 连不上 ${c.unreachable||0}</span><span class="cntchip likely">⚠️ 大概率失效 ${c.likely_dead||0}</span><span class="cntchip dead">❌ 失效 ${c.dead||0}</span></div>`}
<div style="margin-top:4px">${(()=>{const _live=liveUrlSet();const _a=(r.new_dead||[]).filter(x=>_live.has(x.url)).length;const _d=(r.new_dead||[]).length-_a;return `${_a?`<span class="cntchip likely">新失效 ${_a}</span>`:''}${_d?`<span class="cntchip deleted"><s>已删除 ${_d}</s></span>`:''}`})()}${r.recovered?.length?`<span class="cntchip rec">已恢复 ${r.recovered.length}</span>`:''}${r.recovered_pending?.length?`<span class="cntchip blocked">待确认 ${r.recovered_pending.length}</span>`:''}${r.inferred?.length?`<span class="cntchip ok" title="同域名有正常条，被拦截推断正常">同域名推断 ${r.inferred.length}</span>`:''}<span class="cnt">状态变更 ${(r.changes||[]).length} 条 · 点击卡片看详情 ›</span></div>
${r.note?`<div style="font-size:12px;color:var(--muted);margin-top:6px">📌 ${esc(r.note)}</div>`:''}
</div>`}).join('')+'</div>';
window._hist=h}
async function delHistory(at){if(!await confirmDlg('删除这条检查记录？只是删记录，书签状态不受影响。','删除','删除记录',true))return;
const r=await fetch('/api/check-history/delete',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({at})});
if(r.ok){const d=await r.json().catch(()=>({}));if(d.left===0){delete meta.last_check;delete meta.pending_changes;renderBanner()}toast('记录已删除');renderHistory()}else toast('删除失败',true)}
async function clearOldHistory(n){if(!await confirmDlg(`清空旧记录？共 ${n} 条，只保留最近一条，删掉 ${n-1} 条。书签状态不受影响。`,'清空','清空旧记录',true))return;
const r=await fetch('/api/check-history/delete',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({action:'clear_old'})});
if(r.ok){toast('旧记录已清空，只保留最近一条');renderHistory()}else toast('清空失败',true)}
async function riskAct(url,act){const b=allBookmarks().find(x=>x.url===url);if(!b){toast('书签已不在列表',true);return}
if(act==='dead'){await moveToDead([b.id])}
else if(await confirmDlg(`删除「${b.title||b.url}」？\n域名可能已易主。${privateUnlocked?'删除后进回收站，仍可恢复。':''}`,'删除','删除风险书签',true)){if(await mutate('delete_bookmarks',{ids:[b.id]}))toast(privateUnlocked?'已删除（回收站可恢复）':'已删除 1 条')}
render()}

// ===== 久未打开整理（手动，不进自动任务）=====
let _staleFilter='stale',_staleSel=new Set();
function staleDate(t){return t?new Date(t*1000).toLocaleDateString('zh-CN'):'未知'}
function isForumPost(b){if(b.path==='论坛'||b.path.startsWith('论坛 /'))return true;
try{const u=new URL(b.url);return /(^|[\/_-])(thread|viewthread|forum|topic|bbs)([\/_.-]|$)/i.test(u.pathname+u.search)}catch(e){return false}}
function staleData(){const now=Date.now()/1000,keep=meta.stale_keep||{};
const normal=allBookmarks().filter(b=>!isBadPath(b)&&!b.path.startsWith('归档'));
const known=normal.filter(b=>createdOf(b)).length;
const rows=normal.filter(b=>!(keep[b.url]&&now-keep[b.url]<180*86400)&&!openInfo(b).count)
.map(b=>({...b,_created:createdOf(b),_open:openInfo(b),_forum:isForumPost(b)}));
const stale=rows.filter(b=>b._created&&now-b._created>=90*86400)
.sort((a,b)=>a._created-b._created||a.title.localeCompare(b.title,'zh'));
const unknown=rows.filter(b=>!b._created)
.sort((a,b)=>(b._forum-a._forum)||a.path.localeCompare(b.path,'zh')||a.title.localeCompare(b.title,'zh'));
return{normal,known,stale,unknown,forumUnknown:unknown.filter(b=>b._forum)}}
function staleRows(d){return _staleFilter==='unknown'?d.unknown:_staleFilter==='forum'?d.forumUnknown:d.stale}
function openStaleCleanup(){if(sceneMode){toast('只读登录，不能整理',true);return}
_staleFilter='stale';_staleSel=new Set();
showDlg('🧹 久未打开整理','<div id="staleBox"></div>',async()=>true);
dlg.classList.add('wide');$('dlgOk').textContent='关闭';$('dlgCancel').style.display='none';
staleRender()}
function staleSetFilter(f){_staleFilter=f;staleRender()}
function staleToggle(id,on){on?_staleSel.add(String(id)):_staleSel.delete(String(id));staleRender(true)}
function staleSelectAll(on){const d=staleData();staleRows(d).forEach(b=>on?_staleSel.add(String(b.id)):_staleSel.delete(String(b.id)));staleRender(true)}
function staleRender(keepScroll){const box=$('staleBox');if(!box)return;
const st=keepScroll?dlg.scrollTop:0,d=staleData(),rows=staleRows(d);
const valid=new Set([...d.stale,...d.unknown].map(b=>String(b.id)));
_staleSel=new Set([..._staleSel].filter(id=>valid.has(id)));
const pct=d.normal.length?Math.round(d.known/d.normal.length*1000)/10:0;
const chip=(f,label,n)=>`<button type="button" class="${_staleFilter===f?'on':''}" onclick="staleSetFilter('${f}')">${label} ${n}</button>`;
const row=b=>`<div class="staleitem"><input type="checkbox" ${_staleSel.has(String(b.id))?'checked':''} onchange="staleToggle('${b.id}',this.checked)" title="选择">
<div class="main"><div class="t"><a href="${esc(b.url)}" target="_blank" rel="noopener" onclick="markOpened('${esc(b.url)}')">${esc(b.title||b.url)}</a>
${b._forum?'<span class="cntchip blocked">论坛帖</span>':''}${noteOf(b).starred?'<span class="cntchip likely">⭐ 星标</span>':''}</div>
<div class="m">${esc(b.path||'未分组')} · ${esc(domainOf(b.url))}<br>收藏：${b._created?staleDate(b._created):'未知'} · 打开：从未打开（管理网页记录）</div></div></div>`;
box.innerHTML=`<div class="viewnote" style="line-height:1.8;margin:0">手动整理，不进自动任务。<b>久未打开</b>只算收藏满 90 天且从未打开，昨天收藏不会进来。收藏时间未知的单独分组，只说明没记录，不冒充老书签。<br>
收藏时间覆盖：<b>${d.known}/${d.normal.length}（${pct}%）</b>。老书签的同步文件不带收藏日期，所以大多未知；新收藏起会自动记录。打开记录只统计管理网页内点击。</div>
<div class="stalechips">${chip('stale','久未打开',d.stale.length)}${chip('unknown','时间未知·从未打开',d.unknown.length)}${chip('forum','论坛帖·时间未知',d.forumUnknown.length)}</div>
<div class="stalelist">${rows.map(row).join('')||`<div class="empty">${_staleFilter==='stale'?'没有收藏满 90 天且从未打开的书签。时间未知的在下一组，不会冒充久未打开。':'这一组是空的'}</div>`}</div>
<div class="stalebar"><b>已选 ${_staleSel.size} 条</b><button type="button" onclick="staleSelectAll(true)">全选当前组</button><button type="button" onclick="staleSelectAll(false)">清空</button><span class="sp"></span>
<button type="button" ${_staleSel.size?'':'disabled'} onclick="staleAct('keep')" title="保留原位，180 天内不再出现在这个清单">✅ 保留</button>
<button type="button" ${_staleSel.size?'':'disabled'} onclick="staleAct('archive')">🗄 归档</button>
<button type="button" class="danger" ${_staleSel.size?'':'disabled'} onclick="staleAct('trash')">🗑 ${privateUnlocked?'回收站':'删除'}</button></div>`;
dlg._snap=dlgSnapshot();if(keepScroll)dlg.scrollTop=st}
async function staleAct(act){const d=staleData(),items=[...d.stale,...d.unknown].filter(b=>_staleSel.has(String(b.id)));
if(!items.length){toast('先勾选要处理的书签');return}
const list=items.slice(0,10).map(b=>'· '+(b.title||b.url)).join('\n')+(items.length>10?'\n…等 '+items.length+' 条':'');
const conf={keep:[`保留下面 ${items.length} 条？\n\n${list}\n\n位置不变，180 天内不再出现在久未打开清单。`,'保留','批量保留',false],
archive:[`把下面 ${items.length} 条移入「归档」？\n\n${list}\n\n不删除，之后可在归档文件夹找回。`,'归档','批量归档',false],
trash:privateUnlocked?[`把下面 ${items.length} 条移入回收站？\n\n${list}\n\n删除后进回收站，仍可恢复。`,'移入回收站','批量移入回收站',true]:[`删除下面 ${items.length} 条？\n\n${list}`,'删除','批量删除',true]}[act];
if(!await confirmDlg(conf[0],conf[1],conf[2],conf[3]))return;
let ok=false;
if(act==='keep'){const r=await fetch('/api/stale-keep',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({urls:items.map(b=>b.url)})});
const dd=await r.json().catch(()=>({}));ok=r.ok;
if(ok){meta.stale_keep=meta.stale_keep||{};items.forEach(b=>meta.stale_keep[b.url]=dd.at||Math.floor(Date.now()/1000))}else toast(dd.error||'保留失败',true)}
else if(act==='archive')ok=await mutate('move_to_path',{ids:items.map(b=>b.id),path:['归档']});
else ok=await mutate('delete_bookmarks',{ids:items.map(b=>b.id)});
if(ok){items.forEach(b=>_staleSel.delete(String(b.id)));
toast(act==='keep'?`已保留 ${items.length} 条，180 天内不再提醒`:act==='archive'?`已归档 ${items.length} 条`:(privateUnlocked?`已移入回收站 ${items.length} 条（可恢复）`:`已删除 ${items.length} 条`));
staleRender(true)}}
function showHistory(i){const r=window._hist[i];if(!r)return;
const ST={ok:'正常',blocked:'被拦截',unreachable:'连不上',likely_dead:'大概率失效',dead:'失效',unknown:'未知'};
const STCLS={ok:'ok',blocked:'blocked',unreachable:'unreachable',likely_dead:'likely',dead:'dead'};
const c=r.counts||{};
const _live=liveUrlSet();const isDel=x=>!_live.has(x.url);
const item=(x,badge)=>{const del=isDel(x);return `<div class="chgitem${del?' deleted':''}">${del?'<span class="cntchip deleted" style="flex:none">已删除</span>':(badge||'')}
<span class="t"><a href="${esc(x.url)}" target="_blank" rel="noopener" title="${esc(x.url)}">${esc(x.title||x.url)}</a></span>
<span class="dom">${esc(domainOf(x.url))}</span>
<button title="复制链接" onclick="navigator.clipboard.writeText('${esc(x.url)}');toast('链接已复制')">🔗</button></div>`};
const chgBadge=x=>x.reason?`<span class="cntchip ${x.reason==='content_changed_risk'?'dead':'likely'}" style="flex:none" title="页面标题已变成「${esc(x.page_title||'')}」">${x.reason==='content_changed_risk'?'⚠️ 风险·内容已变慎点':'内容可能已变'}</span>`:`<span class="stbadge"><span class="cntchip ${STCLS[x.from]||''}" style="margin:0">${ST[x.from]||x.from}</span> → <span class="cntchip ${STCLS[x.to]||''}" style="margin:0">${ST[x.to]||x.to}</span></span>`;
const chipF=(cls,label,n,st)=>`<span class="cntchip ${cls}" style="cursor:pointer" title="点击筛选这类书签" onclick="filterByStatus('${st}')">${label} ${n}</span>`;
showDlg('检查记录详情',`<div>
<div>${chipF('ok','✅ 正常',c.ok||0,'ok')}${chipF('blocked','⛔ 被拦截',c.blocked||0,'blocked')}${chipF('unreachable','❓ 连不上',c.unreachable||0,'unreachable')}${chipF('likely','⚠️ 大概率失效',c.likely_dead||0,'likely_dead')}${chipF('dead','❌ 失效',c.dead||0,'dead')}</div>
<div class="cnt" style="margin-top:4px">点上方徽标可筛选对应书签列表</div>
${r.note?`<div style="font-size:12px;color:var(--muted);margin-top:8px">📌 ${esc(r.note)}</div>`:''}
<div class="chgwrap">
${(()=>{const risk=[...(r.new_dead||[]),...(r.changes||[])].filter((x,i,a)=>x.reason==='content_changed_risk'&&!isDel(x)&&a.findIndex(y=>y.url===x.url)===i);return risk.length?`<div class="chggroup">⚠️ 风险·内容已变慎点 ${risk.length} 条（域名可能已易主，不要轻易打开）</div>${risk.map(x=>item(x,chgBadge(x)+`<button onclick="riskAct('${esc(x.url)}','dead')">🗂 移失效</button><button onclick="riskAct('${esc(x.url)}','del')">🗑 删除</button>`)).join('')}`:''})()}
${r.recovered?.length?`<div class="chggroup">✅ 已恢复 ${r.recovered.length} 条</div>${r.recovered.map(x=>item(x,'<span class="cntchip rec" style="flex:none">已恢复</span>')).join('')}`:''}
${r.recovered_pending?.length?`<div class="chggroup">⛔ 待确认（被拦截，不算恢复）${r.recovered_pending.length} 条</div>${r.recovered_pending.map(x=>item(x,'<span class="cntchip blocked" style="flex:none">待确认</span>')).join('')}`:''}
${(()=>{const a=(r.new_dead||[]).filter(x=>!isDel(x)),d=(r.new_dead||[]).filter(x=>isDel(x));
return `${a.length?`<div class="chggroup">⚠️ 新失效 ${a.length} 条</div>${a.map(x=>item(x,x.reason?chgBadge(x):'<span class="cntchip likely" style="flex:none">新失效</span>')).join('')}`:''}${d.length?`<div class="chggroup">🗑 <s>已删除 ${d.length} 条</s>（已不在书签库，不用处理）</div>${d.map(x=>item(x)).join('')}`:''}`})()}
${r.inferred?.length?`<div class="chggroup">🟢 同域名推断正常 ${r.inferred.length} 条（同站有正常条，本条被限流/拦截）</div>${r.inferred.map(x=>item(x,'<span class="cntchip ok" style="flex:none">同域名推断</span>')).join('')}`:''}
<div class="chggroup">🔄 全部状态变更 ${(r.changes||[]).length} 条</div>
${(r.changes||[]).map(x=>item(x,chgBadge(x))).join('')||'<div class="empty">无变化</div>'}
</div></div>`,async()=>true);
dlg.classList.add('wide');$('dlgOk').textContent='关闭';$('dlgCancel').style.display='none'}
function toggleCheckNote(){const body=$('checkNoteBody'),btn=$('checkNoteBtn');if(!body)return;
const open=body.style.display==='none';
body.style.display=open?'block':'none';
localStorage.bm_check_note_open=open?'1':'0';
if(btn)btn.textContent=open?'收起说明':'展开说明'}
let _checkTimer=null;
function fmtEta(sec){if(!sec)return'';return sec<90?'约 '+Math.max(10,Math.round(sec/10)*10)+' 秒':'约 '+Math.max(1,Math.round(sec/60))+' 分钟'}
function etaLeft(p){if(!p||!p.eta_seconds)return 0;const el=p.started?Date.now()/1000-p.started:0;
return Math.max(0,Math.round(p.eta_seconds-el))}
function syncCheckBtn(p){const btn=$('checkbtn');if(!btn)return;
const hint=$('checkhint'),bar=$('checkbar'),fill=$('checkbarFill');
if(p&&p.running){btn.disabled=true;btn.classList.add('checking');
btn.textContent=`⏳ 检查进行中 ${p.done||0}/${p.total||'…'}${p.total?'（'+Math.round((p.done||0)/p.total*100)+'%）':''}`;
if(hint){hint.textContent='礼貌检测中（同域名间隔 2-3 秒、不打站）'+(etaLeft(p)?'，预计还需 '+fmtEta(etaLeft(p)):'')+'；别重复点，跑完记录自动出现在下方顶部';hint.classList.add('checking')}
if(bar){bar.style.display='block';if(fill)fill.style.width=(p.total?Math.round((p.done||0)/p.total*100):0)+'%'}
if(!_checkTimer)_checkTimer=setInterval(pollCheck,2000);return}
btn.classList.remove('checking');if(hint)hint.classList.remove('checking');
const cd=p&&p.last_finished?300-(Date.now()/1000-p.last_finished):0;
if(cd>0){btn.disabled=true;btn.textContent='🩺 单端检测（国内）';
if(hint)hint.textContent=`刚检查过，${Math.ceil(cd/60)} 分钟后可再查（防重复）`;
if(bar)bar.style.display='none';
if(!_checkTimer)_checkTimer=setInterval(pollCheck,5000);return}
btn.disabled=false;btn.textContent='🩺 单端检测（国内）';
if(hint)hint.textContent='';if(bar)bar.style.display='none'}
let _cfWasRunning=false,_cfDone=null,_cfSuppressRun=false,_cfDismissedFinish=0;
try{_cfDone=JSON.parse(sessionStorage.bm_cf_done||'null')}catch(e){}
if(_cfDone)setTimeout(()=>syncCheckFloat({}),800);
function syncCheckFloat(p){
const box=$('checkFloat');if(!box||sceneMode)return;
if(p&&p.running){_cfWasRunning=true;_cfDone=null;
if(_cfSuppressRun){box.style.display='none';return}
box.style.display='block';
$('cfText').textContent=`🩺 检测中 ${p.done||0}/${p.total||'…'}${etaLeft(p)?' · '+fmtEta(etaLeft(p)):''}`;
const pct=p.total?Math.round((p.done||0)/p.total*100):0;
$('cfPanel').innerHTML=`<b>🩺 链接检测进行中</b><br>范围：${esc(p.scope||'全部链接')}<br>进度：${p.done||0}/${p.total||'…'}（${pct}%）${etaLeft(p)?' · 预计还需 '+fmtEta(etaLeft(p)):''}<br><span style="color:var(--muted)">礼貌检测：同域名并发 1、间隔 2-3 秒，不打站，所以慢一点。</span>
<div class="cf-bar"><i style="width:${pct}%"></i></div>
<span style="color:var(--muted)">只提示、不自动移动或删除；可切到其他页面，检完这里会提示。</span>`;return}
if(_cfDone){if(_cfDismissedFinish===_cfDone.last_finished){box.style.display='none';return}
box.style.display='block';
$('cfText').textContent=`✅ 检测完成 · 异常 ${_cfDone.bad||0} 条`;
$('cfPanel').innerHTML=`<b>✅ 检测完成</b><br>范围：${esc(_cfDone.scope||'全部链接')} · 共 ${_cfDone.total||0} 条 · 异常 ${_cfDone.bad||0} 条<br>
<span style="color:var(--muted)">点胶囊查看检查记录并处理异常。</span>`;return}
box.style.display='none'}
function closeCheckFloat(){const box=$('checkFloat');if(box)box.style.display='none';
if(_cfDone){_cfDismissedFinish=_cfDone.last_finished;_cfDone=null;try{sessionStorage.removeItem('bm_cf_done')}catch(e){}}else _cfSuppressRun=true}
function cfPillClick(){if(_cfDone){closeCheckFloat();pick('history');return}
$('checkFloat').classList.toggle('open')}
let _statusUpdatedAt=null;
async function pollCheck(){if(dragIds.length)return;try{const p=await (await fetch('/api/check-progress')).json();
syncCheckBtn(p);
if(p.running){syncCheckFloat(p);
if(!_checkTimer)_checkTimer=setInterval(pollCheck,2000);return}
if(_cfWasRunning){_cfWasRunning=false;_cfSuppressRun=false;_cfDone=p;try{sessionStorage.bm_cf_done=JSON.stringify(p)}catch(e){}syncCheckFloat(p);
_statusUpdatedAt=p.status_updated_at||0;
await load();if(curFolder==='history')await renderHistory();
toast(p.interrupted?'⚠️ 检测被中断，已在检查记录里留了一条说明，请重新检测':`检测完成：异常 ${p.bad||0} 条`)}
else{syncCheckFloat(p);
/* 外部回传（双端国外）/存量补算/其他设备标记正常后，状态版本变化就刷新，
   否则页面开着时圆点颜色和悬停文案会停留在旧状态。弹窗开着时延后到下次轮询。 */
const su=p.status_updated_at||0;
if(_statusUpdatedAt===null)_statusUpdatedAt=su;
else if(su&&su!==_statusUpdatedAt&&!dlg.open){_statusUpdatedAt=su;const _sy=window.scrollY;await load();
if(curFolder==='history')await renderHistory();window.scrollTo(0,_sy)}}
if(_checkTimer){clearInterval(_checkTimer);_checkTimer=null}
}catch(e){}}
/* 轻量轮询 + 回到页面时立即核对，保证圆点悬停文案跟随最新状态 */
setInterval(()=>{if(!document.hidden)pollCheck()},30000);
document.addEventListener('visibilitychange',()=>{if(!document.hidden)pollCheck()});
window.addEventListener('focus',()=>pollCheck());
async function startCheck(payload){
try{const r=await fetch('/api/check-now',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify(payload||{scope:'all'})});
const d=await r.json().catch(()=>({}));
if(!r.ok){toast(d.error||'启动检测失败',true);return false}
if(d.cooldown){toast(`刚检查过，${Math.ceil(d.cooldown/60)} 分钟后再试`);syncCheckBtn(d);return false}
if(d.already)toast(`已有检测在跑（${d.scope||''} ${d.done||0}/${d.total||'…'}），等它跑完`);
else toast(`检测开始（${d.scope||'全部链接'}${d.eta_seconds?'，预计 '+fmtEta(d.eta_seconds):''}）`);
_cfSuppressRun=false;_cfDone=null;syncCheckFloat({running:true,...d});syncCheckBtn({running:true,...d});
if(!_checkTimer)_checkTimer=setInterval(pollCheck,2000);
return true}catch(e){toast('启动检测失败',true);return false}}
function checkFolder(id){startCheck({scope:'folder',folder_id:id})}
function checkSelected(){if(!selected.size)return;
startCheck({scope:'selected',ids:[...selected]})}
async function localRecheck(){const btn=$('localbtn');if(!btn||btn.disabled)return;
const urls=[...new Set(allBookmarks().filter(b=>['blocked','unreachable'].includes(statuses[b.url])
&&!(meta.status_override||{})[b.url]).map(b=>b.url))];
if(!urls.length){toast('没有被拦截/连不上的链接需要复测');return}
if(!await confirmDlg(`用本机浏览器探测 ${urls.length} 条被拦截/连不上的链接，能连通的标记正常。`,
'开始复测','💻 本机复测'))return;
btn.disabled=true;const hint=$('checkhint'),bar=$('checkbar'),fill=$('checkbarFill');
if(bar)bar.style.display='block';
let done=0,fixed=0;const queue=[...urls];
async function probe(u){const ctrl=new AbortController();const t=setTimeout(()=>ctrl.abort(),8000);
try{await fetch(u,{mode:'no-cors',credentials:'include',cache:'no-store',signal:ctrl.signal});return true}
catch(e){return false}finally{clearTimeout(t)}}
async function worker(){while(queue.length){const u=queue.shift();
if(await probe(u)){try{const r=await fetch('/api/status-override',{method:'POST',
headers:{'Content-Type':'application/json'},body:JSON.stringify({url:u,on:true})});
if(r.ok){fixed++;meta.status_override=meta.status_override||{};meta.status_override[u]=1;statuses[u]='ok';clearStatusNotes(u)}}catch(e){}}
done++;btn.textContent=`💻 本机复测中 ${done}/${urls.length}`;
if(fill)fill.style.width=Math.round(done/urls.length*100)+'%';
if(hint)hint.textContent=`已修正 ${fixed} 条误判`}}
await Promise.all([worker(),worker(),worker(),worker()]);
btn.disabled=false;btn.textContent='💻 本机复测异常链接';
if(bar)bar.style.display='none';
toast(`本机复测完成：${fixed} 条标记正常`);
await load()}
async function checkDual(){const hint=$('checkhint');
const vps=await startCheck({scope:'all'});
try{const d=await (await fetch('/api/check-github',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'})).json();
if(hint)hint.textContent=(vps?'VPS 国内检测进行中；':'')+(d.msg||'');
toast(d.ok?'🌐 双端检测已触发：VPS 国内 + GitHub 国外，礼貌限速约几分钟后回传合并':(d.msg||'GitHub 未触发'),!d.ok)}catch(e){toast('GitHub 触发请求失败',true)}}
async function checkNow(){const btn=$('checkbtn');if(btn&&btn.disabled)return;
await startCheck({scope:'all'})}
if('serviceWorker' in navigator)navigator.serviceWorker.register('/sw.js').catch(()=>{});


// ===== 备注/评分/详情（侧车 meta，仅管理网页可见，不进 XBEL）=====
function noteOf(b){return (meta.notes||{})[b.url]||{}}
function altUrlsOf(o){if(!o)return[];let v=[];if(Array.isArray(o.alt_urls))v=v.concat(o.alt_urls);if(o.alt_url)v.push(o.alt_url);
return [...new Set(v.map(x=>String(x||'').trim()).filter(Boolean))].slice(0,10)}
function altMarkHtml(o){return altUrlsOf(o).length?'<span class="altmark" title="有备用地址，点开自动选能用的" aria-label="有备用地址，点开自动选能用的"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="6" cy="5" r="2.4"/><circle cx="6" cy="19" r="2.4"/><circle cx="18" cy="7" r="2.4"/><path d="M6 7.4v9.2M18 9.4c0 4.6-5.4 4.1-9 5.2"/></svg></span>':''}
function altHost(u){try{return new URL(normalizeAltUrl(u)).hostname.toLowerCase().replace(/^\[|\]$/g,'').replace(/%.*$/,'')}catch(e){return''}}
function altIsIp(h){return /^\d+\.\d+\.\d+\.\d+$/.test(h)||h.includes(':')}
function altClass(u,hint){const h=altHost(u);if(!h)return'wan';
if(h==='localhost'||/\.localhost$/.test(h)||/^127\./.test(h)||h==='::1'||h==='0.0.0.0')return'local';
if(!altIsIp(h)&&(hint==='lan'||hint==='wan'))return hint; /* 域名手动标签覆盖自动判断：公网域名只在内网解析时标局域网 */
if(/^(192\.168\.|10\.|169\.254\.)/.test(h)||/^172\.(1[6-9]|2\d|3[01])\./.test(h))return'lan';
if(/^f[cd][0-9a-f]{2}:/.test(h)||/^fe[89ab][0-9a-f]:/.test(h))return'lan'; /* IPv6 fc00::/7 唯一本地、fe80::/10 链路本地 */
if(/\.(local|lan|home|internal|corp|intranet|localdomain)$/.test(h))return'lan';
if(!altIsIp(h)&&!h.includes('.'))return'lan'; /* 单主机名（如 nas、server01）只在局域网里解析 */
const m=h.match(/^100\.(\d+)\./);if(m&&+m[1]>=64&&+m[1]<=127)return'cgnat';
return'wan'}
function altRank(u,hint){const c=altClass(u,hint);return c==='wan'?2:c==='cgnat'?1:0}
function altNetOf(o){const out={};if(o&&o.alt_net&&typeof o.alt_net==='object')for(const[k,v]of Object.entries(o.alt_net))if(v==='lan'||v==='wan')out[k]=v;return out}
let _lnaDenied=false,_lnaState='';
async function _probeFetch(u,ms,priv){const c=new AbortController();const t=setTimeout(()=>c.abort(),ms);
const init={method:'GET',mode:'no-cors',cache:'no-store',credentials:'omit',signal:c.signal};
if(priv){init.targetAddressSpace='local'} /* Chrome LNA：局域网/本机目标统一声明 local，免混合内容拦截；首次须用户手势触发才弹窗 */
try{await fetch(u,init);return true}catch(e){return false}finally{clearTimeout(t)}}
function _probeImg(u,ms){return new Promise(res=>{const t0=performance.now();const img=new Image();let done=false;
const fin=v=>{if(done)return;done=true;clearTimeout(t);img.onload=img.onerror=null;res(v)};
const t=setTimeout(()=>fin(false),ms); /* 超时=没等到任何响应，按不通 */
img.onload=()=>fin(true);
img.onerror=()=>{const el=performance.now()-t0;
fin(el>=20)}; /* 浏览器直接拦截几乎瞬间(<20ms)；局域网设备应答再快也有网络往返，报错(404/证书/重置)说明设备在局域网里应答了 */
try{const x=new URL(u);img.src=x.origin+'/favicon.ico?_bm='+Date.now()}catch(e){fin(false)}})}
async function probeAlt(u,ms,gesture,hint){const priv=altRank(u,hint)<2;
if(!priv)return _probeFetch(u,ms,false);
/* 没授权时不借点击书签弹本地网络权限：prompt/denied 直接跳过局域网探测，靠设置里点检测授权 */
if(!gesture&&(_lnaState==='prompt'||_lnaState==='denied'))return false;
if(await _probeFetch(u,ms,true))return true;
/* https 私有地址证书多半对不上 IP，fetch 必失败；改探 http 同地址(本地网络声明免混合内容)，通了说明在局域网 */
try{const x=new URL(u);if(x.protocol==='https:'){x.protocol='http:';
if(await _probeFetch(x.href,ms,true))return true}}catch(e){}
/* 兜底：图片加载计时区分「浏览器拦截」与「设备应答后报错」 */
try{await lnaQuery();if(_lnaState==='denied')return false;
if(!gesture&&_lnaState==='prompt')return false}catch(e){}
return _probeImg(u,ms)}
function altAuto(){if(typeof sceneMode!=='undefined'&&sceneMode)return false;return true} /* 自动切换开关已删（与当前网络三段重复）：旧的关闭状态不再生效，避免删开关后被困在关 */
function setAltAuto(on){try{localStorage.bm_alt_auto=on?'1':'0'}catch(e){}try{prefPush()}catch(e){}toast(on?'备用地址自动切换已打开：点开时自动选能用的那个':'备用地址自动切换已关闭：自动判断时点开用主地址；手动切局域网/互联网仍按手动选，右键/长按也可手动选备用')}
const ALT_SUCCESS_CACHE_MS=15*60*1000,ALT_FAIL_CACHE_MS=90*1000; /* 固定：成功记15分钟，失败只记90秒就重试 */
const _altChoiceCache={};
function altCacheFresh(c){return !!(c&&Date.now()-c.at<(c.ttl||ALT_SUCCESS_CACHE_MS))}
function altLastChoice(main){if(_altChoiceCache[main])return _altChoiceCache[main];
try{const all=JSON.parse(localStorage.bm_alt_last_success||'{}');const c=all&&all[main];
if(c&&c.chosen&&c.at){_altChoiceCache[main]=c;return c}}catch(e){}return null}
function rememberAltChoice(main,chosen,ok){const c={chosen,at:Date.now(),ttl:ok?ALT_SUCCESS_CACHE_MS:ALT_FAIL_CACHE_MS};
_altChoiceCache[main]=c;
try{const all=JSON.parse(localStorage.bm_alt_last_success||'{}')||{};all[main]=c;
localStorage.bm_alt_last_success=JSON.stringify(all)}catch(e){}return c}

/* ===== 双网判断：手动最高优先 > 探通确认局域网 > 未知顺次试；探不通绝不判互联网 ===== */
let _netDetected=null,_netProbing=false,_netLastProbeAt=0,_netConflictHinted='';
function netMode(){try{const v=localStorage.bm_net_mode;return['lan','wan'].includes(v)?v:'auto'}catch(e){return'auto'}}
function setNetMode(v){_netConflictHinted='';try{localStorage.bm_net_mode=v}catch(e){} /* 按设备存，不进账号同步 */
netRenderStar();netRenderSettings();
toast(v==='lan'?'已手动切到局域网：点书签优先局域网地址':v==='wan'?'已手动切到互联网：点书签优先公网地址':'已回到自动判断：探通局域网才确认，探不通按未知顺次试')}
function netEffective(){const m=netMode();if(m!=='auto')return m;
if(_netDetected&&_netDetected.state==='lan'&&Date.now()-_netDetected.at<ALT_SUCCESS_CACHE_MS)return'lan';return'unknown'}
async function lnaQuery(){try{if(navigator.permissions&&navigator.permissions.query){
const p=await navigator.permissions.query({name:'local-network'});_lnaState=p.state;_lnaDenied=(p.state==='denied');
p.onchange=()=>{_lnaState=p.state;_lnaDenied=(p.state==='denied');netRenderStar();netRenderSettings();
if(p.state==='granted')netAutoProbe(true)}}}catch(e){_lnaState=''}return _lnaState}
function netStarInfo(){const eff=netEffective(),m=netMode();
if(eff==='lan')return{color:'#22c55e',label:'局域网'+(m==='lan'?'（手动）':_netDetected&&_netDetected.label?'（'+_netDetected.label+(_netDetected.weak?'，疑似':'')+'）':'')};
if(eff==='wan')return{color:'#a855f7',label:'互联网（手动）'};
return{color:'#ffc400',label:'未知'+(_netProbing?'，检测中':'')}}
function netRenderStar(){const info=netStarInfo();const star=document.getElementById('netStar');
if(star)star.setAttribute('fill',info.color);
const t=document.getElementById('apptitle');
if(t){const m=netMode();const tip='• 当前网络：'+info.label+'\n• 绿星=局域网，紫星=互联网，黄星=未知'+(m!=='auto'?'\n• 手动状态：本设备已手动切到'+(m==='lan'?'局域网':'互联网')+'，一直有效\n• 设置里可一键回自动':'');
t.title=tip+'\n• 双击星星切换当前网络（自动/局域网/互联网）';t.setAttribute('aria-label','回到首页，'+tip.replace(/\n• /g,'，').replace(/^• /,''))}}
function netStatusText(){const eff=netEffective(),m=netMode();
if(m==='lan')return'手动局域网：点书签优先局域网地址（本设备设置）';
if(m==='wan')return'手动互联网：点书签优先公网地址（本设备设置）';
if(eff==='lan')return'已确认在局域网'+(_netDetected&&_netDetected.label?'（'+_netDetected.label+(_netDetected.weak?'，疑似，点开仍顺次试纠正':'')+'）':'')+'：点书签优先局域网地址';
if(_lnaState==='denied')return'未知：本地网络权限被拒，去浏览器站点设置里重新允许后再点检测；不影响手动切换和点击顺次试地址';
if(!altProbeTargets().length)return'未知：高级里填家里/公司探测地址后点检测可自动确认；没填也能手动切换或点击顺次试地址';
if(_lnaState==='prompt')return'未知：点「检测当前网络」，浏览器弹窗时允许本地网络，之后自动判断';
return'未知：探不通不等于互联网，点书签会顺次试地址；装插件后可自动判断（二期），没装手动切换或点击试都行'}
function netRenderSettings(){const el=document.getElementById('net_status');if(el){el.innerHTML=esc(netStatusText())+(netMode()!=='auto'?'<button type="button" class="netback" onclick="setNetMode(\'auto\')">一键回自动</button>':'')}
document.querySelectorAll('#net_seg button').forEach(b=>b.classList.toggle('on',b.dataset.v===netMode()))}
async function netProbeTargets(gesture){const targets=altProbeTargets();if(!targets.length)return null;
for(const t of targets){const strong=await _probeFetch(t.url,1200,true);
let ok=strong,weak=false;
if(!ok){try{const x=new URL(t.url);if(x.protocol==='https:'){x.protocol='http:';ok=await _probeFetch(x.href,1200,true)}}catch(e){}}
if(!ok&&_lnaState!=='denied'){ok=await _probeImg(t.url,1200);weak=ok}
if(ok)return{state:'lan',label:t.label||'',url:t.url,weak,at:Date.now()}}
return null}
async function netDetect(gesture){if(_netProbing)return;
if(typeof sceneMode!=='undefined'&&sceneMode)return;
await lnaQuery();
if(_lnaState==='denied'){netRenderStar();netRenderSettings();
if(gesture)toast('本地网络权限已被拒绝：去浏览器地址栏左侧图标→站点设置里重新允许，再点检测',true);return}
if(!altProbeTargets().length){if(gesture)toast('先在高级里填家里/公司探测地址（如路由器 192.168.1.1）再检测',true);
netRenderStar();netRenderSettings();return}
_netProbing=true;_netLastProbeAt=Date.now();netRenderStar();netRenderSettings();
try{const hit=await netProbeTargets(gesture);
_netDetected=hit||{state:'unknown',at:Date.now()};
try{localStorage.bm_net_detected=JSON.stringify(_netDetected)}catch(e){}
await lnaQuery();
const m=netMode();
if(m==='wan'&&hit){const k='wan-lan';if(_netConflictHinted!==k){_netConflictHinted=k;
toast('检测到在局域网'+(hit.label?'（'+hit.label+'）':'')+'，但当前是手动互联网，没擅自改；想自动判断在设置里一键回自动')}}
else if(m==='lan'&&!hit&&gesture){const k='lan-unknown';if(_netConflictHinted!==k){_netConflictHinted=k;
toast('没探通局域网，仍保持手动局域网（探不通不等于互联网）')}}
else if(gesture&&m==='auto')toast(hit?'已确认在局域网'+(hit.label?'（'+hit.label+'）':''):'没探通局域网：按未知处理，不误判互联网，点书签顺次试地址')}
finally{_netProbing=false;netRenderStar();netRenderSettings()}}
function netAutoProbe(force){if(typeof sceneMode!=='undefined'&&sceneMode)return;
 /* 手动状态下也探（仅已授权时）：与手动矛盾只轻提示一次，不擅自改选择 */
lnaQuery().then(()=>{if(_lnaState!=='granted')return; /* 没授权不自动探，避免无手势失败/乱弹窗 */
const now=Date.now();const fresh=_netDetected&&now-_netDetected.at<(_netDetected.state==='lan'?ALT_SUCCESS_CACHE_MS:ALT_FAIL_CACHE_MS);
if(!force&&fresh)return;if(now-_netLastProbeAt<30000)return;netDetect(false)})}
function netInit(){try{const d=JSON.parse(localStorage.bm_net_detected||'null');
if(d&&d.at&&Date.now()-d.at<ALT_SUCCESS_CACHE_MS)_netDetected=d}catch(e){}
netRenderStar();netRenderSettings();netAutoProbe(false);
document.addEventListener('visibilitychange',()=>{if(!document.hidden)netAutoProbe(false)});
window.addEventListener('online',()=>netAutoProbe(true))}

function altProbeUrl(){try{return localStorage.bm_alt_probe_url||''}catch(e){return ''}}
function cleanIcpBeian(v){v=String(v||'').trim().replace(/\s+/g,'');if(!v)return'';if(v.length>40||!/^[\u4e00-\u9fa5A-Za-z0-9-]+$/.test(v))return null;return v}
function icpBeian(){try{return cleanIcpBeian(localStorage.bm_icp_beian)||''}catch(e){return ''}}
function beianLinkHtml(){const b=icpBeian();return b?`<a href="https://beian.miit.gov.cn/" target="_blank" rel="noopener noreferrer" style="color:var(--muted);text-decoration:none">${esc(b)}</a>`:''}
let _beianTimer=null;function beianClick(e){e.preventDefault();clearTimeout(_beianTimer);_beianTimer=setTimeout(()=>window.open('https://beian.miit.gov.cn/','_blank'),300);return false}
function renderBeian(){const f=$('beianFoot');if(f){f.innerHTML='';f.style.display='none'}
const a=$('aboutBeian');if(a){const h=beianLinkHtml();
a.innerHTML=h?h.replace('<a ','<a onclick="return beianClick(event)" ondblclick="clearTimeout(_beianTimer);toggleBeianEdit(true)" title="双击修改备案号" ')
:'<button type="button" onclick="toggleBeianEdit(true)" style="border:0;background:none;color:var(--faint);font-size:12px;cursor:pointer;padding:0">设置备案号</button>';
a.style.display=''}
const inp=$('set_icp_beian');if(inp&&document.activeElement!==inp)inp.value=icpBeian()}
function toggleBeianEdit(show){const ed=$('beianEditor');if(!ed)return;
ed.style.display=show?'':'none';const inp=$('set_icp_beian');
if(show&&inp){inp.value=icpBeian();inp.focus();inp.select()}}
function setIcpBeian(v){const n=cleanIcpBeian(v);const inp=$('set_icp_beian');
if(n===null){toast('备案号格式不对，没保存：只填备案号本身，如 京ICP备12345678号-1');if(inp)inp.value=icpBeian();return}
try{localStorage.bm_icp_beian=n}catch(e){}try{prefPush()}catch(e){}
if(inp)inp.value=n;renderBeian();toggleBeianEdit(false);toast(n?'备案号已保存：显示在关于区和登录页底部':'备案号已清空：页面不再显示')}
function normalizeAltProbeUrl(v){v=String(v||'').trim();if(!v)return'';
if(/\s/.test(v))return null;if(!/^[a-z][a-z0-9+.-]*:\/\//i.test(v))v='http://'+v;
try{const u=new URL(v);if(!['http:','https:'].includes(u.protocol)||!u.hostname)return null;
if(!/^[a-z0-9.:-]+$/i.test(u.hostname.replace(/^\[|\]$/g,''))||u.hostname.startsWith('.')||u.hostname.endsWith('.')||u.hostname.includes('..'))return null;
return u.href}catch(e){return null}}
function altProbeTargets(){try{const v=JSON.parse(localStorage.bm_alt_probe_urls||'null');
if(Array.isArray(v))return v.filter(t=>t&&t.url).slice(0,6)}catch(e){}
const legacy=altProbeUrl();return legacy?[{label:'家里',url:legacy}]:[]}
function probeRowsHtml(){const rows=altProbeTargets();
const list=rows.length?rows:[{label:'家里',url:''}];
return list.map(t=>`<div class="probe-row"><input class="plabel" name="bm-probe-label" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')" value="${esc(t.label||'')}" placeholder="家里/公司" maxlength="12"><input class="purl" name="bm-probe-url" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')" value="${esc(t.url||'')}" placeholder="如 192.168.1.1"><button type="button" title="删掉这个探测地址" onclick="this.parentElement.remove()">✕</button></div>`).join('')}
function addProbeRow(){const box=document.getElementById('probe_rows');if(!box)return;
const d=document.createElement('div');d.className='probe-row';
d.innerHTML='<input class="plabel" name="bm-probe-label" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute(\'readonly\')" placeholder="家里/公司" maxlength="12"><input class="purl" name="bm-probe-url" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute(\'readonly\')" placeholder="如 192.168.1.1"><button type="button" title="删掉这个探测地址" onclick="this.parentElement.remove()">✕</button>';
box.appendChild(d);d.querySelector('.plabel').focus()}
function saveProbeTargets(){const rows=[...document.querySelectorAll('#probe_rows .probe-row')];
const out=[];for(const r of rows){const label=r.querySelector('.plabel').value.trim().slice(0,12);
const raw=r.querySelector('.purl').value.trim();if(!raw)continue;
const n=normalizeAltProbeUrl(raw);
if(n===null){toast('探测地址格式不对，没保存：如 192.168.1.1、192.168.1.1:80、router.local',true);return}
out.push({label:label||'局域网',url:n})}
try{localStorage.bm_alt_probe_urls=JSON.stringify(out.slice(0,6));
localStorage.bm_alt_probe_url=out.length?out[0].url:''}catch(e){}
try{prefPush()}catch(e){}
const box=document.getElementById('probe_rows');if(box)box.innerHTML=probeRowsHtml();
netRenderSettings();toast(out.length?'探测地址已保存（'+out.map(t=>t.label).join('、')+'），点检测确认网络':'探测地址已清空')}
async function openSmart(main,alts,mark,hints){hints=hints||{};const rank=u=>altRank(u,hints[u]);
const sorted=[...alts].sort((a,b)=>rank(a)-rank(b));
let priv=sorted.filter(u=>rank(u)<2);const pub=sorted.filter(u=>rank(u)>=2);
const du0=_netDetected&&_netDetected.url;
if(du0&&priv.length>1){try{const dh=new URL(du0).hostname.split('.').slice(0,3).join('.');
priv=[...priv].sort((a,b)=>((new URL(b).hostname.split('.').slice(0,3).join('.')===dh)?1:0)-((new URL(a).hostname.split('.').slice(0,3).join('.')===dh)?1:0))}catch(e){}}
/* 手动最高优先：不吃上次成功缓存、不受自动切换开关影响，只在同侧地址里选；
   局域网备用探不通（本地网络权限/证书）也开局域网备用，绝不被主域名探通劫走 */
const mode=netMode();
if(mode==='lan'||mode==='wan'){
const side=mode==='lan'?[...priv,...(rank(main)<2?[main]:[])]
:[...(rank(main)>=2?[main]:[]),...pub];
const cands=[...new Set(side.length?side:[main])];
const w=window.open('about:blank','_blank');let chosen=null;const deadline=Date.now()+2000;
for(const u of cands){const left=deadline-Date.now();if(left<=60)break;
if(await probeAlt(u,Math.min(450,left),false,hints[u])){chosen=u;break}}
if(chosen)rememberAltChoice(main,chosen,true);else chosen=cands[0];
if(mark)mark();
if(w&&!w.closed){try{w.opener=null}catch(e){}w.location.href=chosen}else window.open(chosen,'_blank','noopener');
return}
if(!altAuto()||!alts.length){window.open(main,'_blank','noopener');if(mark)mark();return}
const eff=netEffective();const last=altLastChoice(main);
const lastOk=last&&[main,...sorted].includes(last.chosen)?last.chosen:null;
/* 手动/确认状态与上次成功矛盾时不吃缓存；未知才靠上次成功排序 */
const lastFits=lastOk&&(eff==='unknown'||(eff==='lan'&&rank(lastOk)<2)||(eff==='wan'&&rank(lastOk)>=2));
if(lastOk&&lastFits&&altCacheFresh(last)){window.open(lastOk,'_blank','noopener');if(mark)mark();return}
let ordered;
if(eff==='lan'){let p=priv;
const du=_netDetected&&_netDetected.url;
if(du){try{const dh=new URL(du).hostname.split('.').slice(0,3).join('.');
p=[...priv].sort((a,b)=>((new URL(b).hostname.split('.').slice(0,3).join('.')===dh)?1:0)-((new URL(a).hostname.split('.').slice(0,3).join('.')===dh)?1:0))}catch(e){}}
ordered=[...p,main,...pub]}
else if(eff==='wan'){ordered=[main,...pub,...priv]}
else{ordered=[...(lastOk?[lastOk]:[]),...priv,main,...pub]}
const candidates=[...new Set(ordered)];
const w=window.open('about:blank','_blank');let chosen=null;const deadline=Date.now()+2000;
const go=u=>{if(mark)mark();if(w&&!w.closed){try{w.opener=null}catch(e){}w.location.href=u}else window.open(u,'_blank','noopener')};
for(const u of candidates){const left=deadline-Date.now();if(left<=60)break;
if(await probeAlt(u,Math.min(450,left),false,hints[u])){chosen=u;break}}
const ok=!!chosen;chosen=chosen||(eff==='lan'&&priv.length?priv[0]:main);
rememberAltChoice(main,chosen,ok);
if(!ok)toast('几个地址都没探通，先打开'+(chosen===main?'主地址':'局域网地址')+'试试');go(chosen)}
function openSmartBm(ev,id){if(ev&&(ev.ctrlKey||ev.metaKey||ev.shiftKey||ev.button===1))return true;
if(ev)ev.preventDefault();const b=allBookmarks().find(x=>x.id===id);if(!b)return false;
openSmart(b.url,altUrlsOf(noteOf(b)),()=>markOpened(b.url),altNetOf(noteOf(b)));return false}
function openSmartPrivate(ev,id){if(ev&&(ev.ctrlKey||ev.metaKey||ev.shiftKey||ev.button===1))return true;
if(ev)ev.preventDefault();const b=privateItems.find(x=>x.id===id);if(!b)return false;
openSmart(b.url,altUrlsOf(b),()=>markPrivateOpened(id),altNetOf(b));return false}
function altTagHtml(u,hint){const h=altHost(u);if(!h)return'';
if(altClass(u)==='local')return'<span class="altnet local" title="本机地址">本机</span>';
if(altIsIp(h))return''; /* 私有/公网 IP 一眼明确，不显示标签 */
const net=(hint==='lan'||hint==='wan')?hint:'auto';
const label=net==='lan'?'局域网':net==='wan'?'互联网':'自动';
return `<button type="button" class="altnet" data-net="${net}" title="这个域名算哪边？点一下切换：自动→局域网→互联网。域名只在家里/公司内网解析时选局域网" onclick="cycleAltNet(this)">${label}</button>`}
function cycleAltNet(btn){const order=['auto','lan','wan'];const cur=btn.dataset.net||'auto';
const next=order[(order.indexOf(cur)+1)%3];btn.dataset.net=next;
btn.textContent=next==='lan'?'局域网':next==='wan'?'互联网':'自动'}
function altRowSync(row){const inp=row.querySelector('input');if(!inp)return;
const old=row.querySelector('.altnet');const cur=old&&old.dataset?old.dataset.net:'auto';
const html=altTagHtml(inp.value.trim(),cur);
if(old)old.remove();
if(html)inp.insertAdjacentHTML('afterend',html)}
function altRowHtml(prefix,u,hint){return `<div class="altrow"><input class="${prefix}_alt_input" name="bm-alt-url" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')" value="${esc(u||'')}" placeholder="http://192.168.… 或 https://…" oninput="altRowSync(this.parentElement)">${altTagHtml(u||'',hint)}<button type="button" title="删除备用地址" aria-label="删除备用地址" onclick="const r=this.parentElement;r.remove();altAddSync('${prefix}')">✕</button></div>`}
function altEditHtml(prefix,alts,hints){hints=hints||{};const rows=(alts.length?alts:['']).map(u=>altRowHtml(prefix,u,hints[u])).join('');
return `<label class="altlabel">备用地址${helpBtnPop('备用地址','一个网站有多个地址时填，怕某个打不开可多填几个；点开自动选能用的。只填 IP 也行。域名只在局域网内解析的，点右边标签成「局域网」。')}<button type="button" class="altadd" id="${prefix}_altadd" title="添加备用地址" aria-label="添加备用地址" ${(alts.length||1)>=10?'disabled':''} onclick="addAltRow('${prefix}')">＋</button></label><div class="altedit" id="${prefix}_alts">${rows}</div>`}
function altAddSync(prefix){const box=$(prefix+'_alts'),btn=$(prefix+'_altadd');if(box&&btn)btn.disabled=box.children.length>=10}
function addAltRow(prefix){const box=$(prefix+'_alts');if(!box||box.children.length>=10){altAddSync(prefix);return}
box.insertAdjacentHTML('beforeend',altRowHtml(prefix,'','auto'));altAddSync(prefix);
const _ai=box.lastElementChild.querySelector('input');bmGuardEl(_ai);[30,150,400].forEach(t=>setTimeout(()=>{if(dlg.open)bmGuardRestore()},t));_ai.focus()}
function normalizeAltUrl(v){v=String(v||'').trim();if(!v||/^[a-z][a-z0-9+.-]*:\/\//i.test(v))return v;
const host=v.split(/[\/?#]/)[0].replace(/:\d+$/,'').toLowerCase();
const priv=v.startsWith('[')||/^(192\.168\.|10\.|169\.254\.|127\.)/.test(host)||/^172\.(1[6-9]|2\d|3[01])\./.test(host)||/^100\.(6[4-9]|[7-9]\d|1[01]\d|12[0-7])\./.test(host)||host==='localhost'||/\.(local|lan|home|internal|corp|intranet|localdomain)$/.test(host)||/^\d+\.\d+\.\d+\.\d+$/.test(host)||(!host.includes('.')&&/^[a-z0-9-]+$/i.test(host));
return (priv?'http://':'https://')+v}
function collectAlts(prefix){return [...document.querySelectorAll('.'+prefix+'_alt_input')].map(i=>normalizeAltUrl(i.value)).filter(Boolean)}
function collectAltNet(prefix){const out={};
document.querySelectorAll('#'+prefix+'_alts .altrow').forEach(row=>{const inp=row.querySelector('input');
const tag=row.querySelector('.altnet[data-net]');const u=normalizeAltUrl(inp?inp.value:'');
if(u&&tag&&(tag.dataset.net==='lan'||tag.dataset.net==='wan')&&!altIsIp(altHost(u)))out[u]=tag.dataset.net});
return out}
function toggleBatchAltMenu(ev){ev.stopPropagation();if(selected.size!==1)return;
const id=[...selected][0];const b=allBookmarks().find(x=>String(x.id)===String(id));
const alts=b?(curFolder==='private'?altUrlsOf(privateItems.find(x=>String(x.id)===String(id))||{}):altUrlsOf(noteOf(b))):[];
const m=$('batchAltMenu');if(m.parentElement!==document.body)document.body.appendChild(m);
m.innerHTML=alts.map((u,i)=>`<div class="mvitem" title="${esc(u)}" onclick="window.open('${esc(u)}','_blank','noopener');hideBatchAltMenu()">备用地址${alts.length>1?' '+(i+1):''} · ${esc(domainOf(u)||u)}</div>`).join('');
const show=!m.classList.contains('show');m.classList.toggle('show',show);
if(show){const r=$('batchAltBtn').getBoundingClientRect();m.style.left=Math.max(8,Math.min(r.left,innerWidth-328))+'px';m.style.bottom=(innerHeight-r.top+8)+'px'}}
function hideBatchAltMenu(){const m=$('batchAltMenu');if(m)m.classList.remove('show')}
document.addEventListener('click',e=>{if(!e.target.closest('#batchAltWrap')&&!e.target.closest('#batchAltMenu'))hideBatchAltMenu()});
function showRating(){return localStorage.bm_show_rating==='1'}
function setShowRating(on){localStorage.bm_show_rating=on?'1':'0';toast(on?'评分星已打开：有评分的书签会显示星星':'评分星已关闭');render()}
function srcSum(input,sumId){const el=$(sumId);if(!el)return;const v=input.value.trim();
el.textContent='↩ 出处（原帖）'+(v?' · '+(domainOf(v)||'已填'):' · 未填')}
/* 出处选填：裸 IP/域名自动补 http://；识别不了返回 '' 静默跳过，绝不红弹窗拦保存 */
function normSourceUrl(v){v=String(v||'').trim();if(!v)return'';
if(/^https?:\/\//i.test(v))return v;
if(/\s/.test(v))return'';
const host=v.split(/[\/?#]/)[0].replace(/:\d+$/,'');
if(host==='localhost'||/^\d{1,3}(\.\d{1,3}){3}$/.test(host)||/^[a-z0-9\u3400-\u9fff]([a-z0-9\u3400-\u9fff-]*[a-z0-9\u3400-\u9fff])?(\.[a-z0-9\u3400-\u9fff]([a-z0-9\u3400-\u9fff-]*[a-z0-9\u3400-\u9fff])?)+$/i.test(host))return'http://'+v;
return''}
function sourceIconHtml(b){const su=noteOf(b).source_url;if(!su)return'';
return `<a class="srcicon" href="${esc(su)}" target="_blank" rel="noopener" title="原帖：${esc(domainOf(su))}（点击回原帖）" onclick="event.stopPropagation();markSourceSeen('${b.id}')">↩</a>`}
async function markSourceSeen(id){const b=allBookmarks().find(x=>x.id===id);if(!b)return;
await saveNote(b.url,{source_seen:true})}
function openSource(id){const b=allBookmarks().find(x=>x.id===id);const su=b&&noteOf(b).source_url;
if(!su){toast('还没填出处',true);return}markSourceSeen(id);window.open(su,'_blank','noopener')}
async function saveNote(url,patch){const r=await fetch('/api/note',{method:'POST',
headers:{'Content-Type':'application/json'},body:JSON.stringify({url,...patch})});
const d=await r.json().catch(()=>({}));
if(r.ok){meta.notes=meta.notes||{};meta.notes[url]=d.note;return true}
toast(d.error||'保存失败',true);return false}
async function toggleStar(id){const b=allBookmarks().find(x=>x.id===id);if(!b)return;
if(await saveNote(b.url,{starred:!noteOf(b).starred})){toast(noteOf(b).starred?'已星标':'已取消星标');render()}}
async function loadArchiveDetail(b){const el=$('d_archive');if(!el)return;
try{const r=await fetch('/api/archive?url='+encodeURIComponent(b.url));const d=await r.json();
if(d.text){el.innerHTML=`<button type="button" aria-label="已存档，点击查看或收起存档正文" title="已存档 ${d.chars} 字 · ${new Date(d.at*1000).toLocaleDateString('zh-CN')} 抓取，点击查看/收起存档正文" onclick="const bd=$('d_archive_body');const show=bd.style.display==='none';bd.style.display=show?'block':'none';if(show)bd.scrollIntoView({behavior:'smooth',block:'nearest'})">📸</button>`;
const bd=$('d_archive_body');if(bd)bd.innerHTML=`<pre>${esc(d.text.slice(0,20000))}</pre>`}
else el.innerHTML=`<button type="button" aria-label="手动抓存档" title="手动抓存档：不星标也能抓，点一次立即抓正文存到服务器${d.error?'；上次失败：'+esc(d.error):''}" onclick="refetchArchive('${esc(b.url)}')">📸</button>`;
}catch(e){}}
async function refetchArchive(url){toast('正在抓取…');const r=await fetch('/api/archive',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({url,force:true})});
const d=await r.json().catch(()=>({}));toast(d.text?'存档成功':'抓取失败：'+(d.error||''),!d.text);
const b=allBookmarks().find(x=>x.url===url);if(b)loadArchiveDetail(b)}
let _bmDetailId=null,_bmDetailScrollY=0,_bmDetailPushed=false;
function bmDetailHtml(b){const n=noteOf(b),st=statuses[b.url];
const ST={ok:'正常',blocked:'被拦截',unreachable:'连不上',likely_dead:'大概率失效',dead:'失效'};
const fmt=t=>t?new Date(t*1000).toLocaleString('zh-CN',{month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit',hour12:false}):'未知';
const alts=altUrlsOf(n),oi=openInfo(b);
const lastCheck=meta.last_check?fmt(meta.last_check.at)+'（'+(SRCNAME[meta.last_check.source]||meta.last_check.source)+'）':'未知';
const folder=(b.path||'未分组').replace(/^📥 /,'');
const facts=[['状态',ST[st]||'未检测'],['文件夹',folder.split(' / ').pop()],['打开',oi.count+' 次']];
const linkRow=(href,lb,sub)=>`<a class="bdplink" href="${esc(href)}" target="_blank" rel="noopener" title="${esc(href)}"><span class="lb">${lb}</span><span class="sub">${esc(sub)}</span><span class="act">打开 ↗</span></a>`;
const links=`<a class="bdplink" href="${esc(b.url)}" target="_blank" rel="noopener" title="${esc(b.url)}" onclick="event.preventDefault();bmDetailOpen('${b.id}')"><span class="lb">主链接</span><span class="sub">${esc(b.url)}</span><span class="act">打开 ↗</span></a>`
+alts.map((u,i)=>linkRow(u,'备用'+(alts.length>1?' '+(i+1):''),u)).join('')
+(n.source_url?linkRow(n.source_url,'出处',n.source_url):'');
const rows=[['位置','📁 '+folder],
['收藏时间',fmt(createdOf(b))],['最近打开',fmt(oi.last)],
['链接状态',(ST[st]||'未检测')+' · 上次检查 '+lastCheck]];
if(showRating()&&n.rating)rows.push(['评分','★'.repeat(n.rating)+' '+n.rating+'/5']);
if((meta.reminders||{})[b.url])rows.push(['待看提醒',new Date(meta.reminders[b.url].at*1000).toLocaleString('zh-CN',{hour12:false})]);
if(n.source_url)rows.push(['原帖回看',n.source_last?fmt(n.source_last):'还没回看过']);
return `<div class="bdpbar"><button class="bdpback" onclick="closeBmDetail()" aria-label="返回书签列表">‹ 书签</button><span class="bdpbaracts"><button class="bdpedit" onclick="copyLink('${b.id}',this)" title="复制链接" aria-label="复制链接">🔗</button><button class="bdpedit" onclick="bmDetailEdit('${b.id}')" title="编辑" aria-label="编辑">✎</button><span id="d_archive"><button type="button" title="正文存档" aria-label="正文存档">📸</button></span></span></div>
<div class="bdphead"><span class="bdpfav">${faviconHtml(b,n)}</span><div class="bdpheadmain">
<div class="bdptitlerow"><h3>${esc(b.title)||esc(b.url)}</h3><button class="bdpstar ${n.starred?'on':''}" onclick="bmDetailStar('${b.id}')" title="${n.starred?'取消星标':'星标收藏'}" aria-label="${n.starred?'取消星标':'星标收藏'}">${n.starred?'★':'☆'}</button></div>
<div class="bdpsummary">${esc(domainOf(b.url))}</div></div></div>
<div class="bdpfacts">${facts.map(([k,v])=>`<div class="bdpfact"><div class="k">${k}</div><div class="v" title="${esc(v)}">${esc(v)}</div></div>`).join('')}</div>
${n.note?`<div class="bdpsec"><h4>备注</h4><div class="bdpnote">${esc(n.note)}</div></div>`:''}
<div class="bdpsec"><h4>链接</h4>${links}</div>
<div class="bdpsec"><h4>记录</h4>${rows.map(([k,v])=>`<div class="bdprow"><span class="k">${k}</span><span class="v">${esc(v)}</span></div>`).join('')}
<div id="d_archive_body" style="display:none"></div></div>`}
function openBmDetail(id){const b=allBookmarks().find(x=>String(x.id)===String(id));if(!b)return;
_bmDetailId=String(id);_bmDetailScrollY=window.scrollY;
$('bmDetailBody').innerHTML=bmDetailHtml(b);
const pg=$('bmDetailPage');pg.classList.add('open');pg.scrollTop=0;
document.body.classList.add('bmdetail-noscroll');
try{history.pushState({bmDetail:id},'');_bmDetailPushed=true}catch(e){_bmDetailPushed=false}
setTimeout(()=>loadArchiveDetail(b),0)}
function closeBmDetail(fromPop){if(!_bmDetailId)return;_bmDetailId=null;
$('bmDetailPage').classList.remove('open');$('bmDetailBody').innerHTML='';
document.body.classList.remove('bmdetail-noscroll');
window.scrollTo(0,_bmDetailScrollY);
if(_bmDetailPushed&&!fromPop){_bmDetailPushed=false;try{history.back()}catch(e){}}else _bmDetailPushed=false}
addEventListener('popstate',()=>{if(_bmDetailId)closeBmDetail(true)});
function bmDetailOpen(id){const b=allBookmarks().find(x=>String(x.id)===String(id));if(!b)return;
const alts=altUrlsOf(noteOf(b));
if(alts.length)openSmart(b.url,alts,()=>markOpened(b.url),altNetOf(noteOf(b)));
else{markOpened(b.url);window.open(b.url,'_blank','noopener')}}
function bmDetailEdit(id){closeBmDetail();setTimeout(()=>openDetailEdit(id),60)}
async function bmDetailStar(id){await toggleStar(id);
if(_bmDetailId===String(id)){const b=allBookmarks().find(x=>String(x.id)===String(id));
if(b){const pg=$('bmDetailPage'),st=pg.scrollTop;$('bmDetailBody').innerHTML=bmDetailHtml(b);pg.scrollTop=st;loadArchiveDetail(b)}}}
function openDetail(id){if(!sceneMode&&curFolder!=='private')openBmDetail(id);else openDetailEdit(id)}
function openDetailEdit(id){const b=allBookmarks().find(x=>x.id===id);if(!b)return;
const n=noteOf(b),st=statuses[b.url];
const ST={ok:'✅ 正常',blocked:'⛔ 被拦截',unreachable:'❓ 连不上',likely_dead:'⚠️ 大概率失效',dead:'❌ 失效'};
const fmt=t=>t?new Date(t*1000).toLocaleString('zh-CN',{month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit',hour12:false}):'未知';
const lastCheck=meta.last_check?fmt(meta.last_check.at)+'（'+(SRCNAME[meta.last_check.source]||meta.last_check.source)+'）':'未知';
const statusTxt=(ST[st]||'未知')+' · 上次检查 '+lastCheck;
const _dAlts=altUrlsOf(n);const locTxt='📁 '+(b.path||'未分组')+' · '+domainOf(b.url)+(_dAlts.length?' · 备用 '+_dAlts.map(domainOf).join('、'):'');
const recTxt='收藏 '+fmt(createdOf(b))+' · 最近 '+fmt(openInfo(b).last)+' · 打开 '+openInfo(b).count+' 次';
setTimeout(()=>loadArchiveDetail(b),0);showDlg('编辑书签',`<div class="dinfo">
<div class="drow"><span class="dk">状态</span><span class="dv dstatus"><span class="dstatustxt" title="${esc(statusTxt)}">${esc(statusTxt)}</span><span id="d_archive"></span></span></div><div id="d_archive_body" style="display:none"></div>
<div class="drow"><span class="dk">位置</span><span class="dv" title="${esc(locTxt)}">📁 ${esc(b.path||'未分组')} · ${esc(domainOf(b.url))}${_dAlts.map(u=>` · 备用 <a href="${esc(u)}" target="_blank" rel="noopener">${esc(domainOf(u))}</a>`).join('')}</span></div>
<div class="drow"><span class="dk">记录</span><span class="dv" title="${esc(recTxt)}">${esc(recTxt)}</span></div>
${st==='ok'&&!(meta.status_override||{})[b.url]&&(meta.status_inferred||{})[b.url]?'<div class="drow"><span class="dk">推断</span><span class="dv" title="同域名推断：同站本轮有正常条，本条被限流/拦截">同域名推断：同站本轮有正常条，本条被限流/拦截</span></div>':''}
${st==='likely_dead'&&(meta.status_changed||{})[b.url]?(meta.status_changed[b.url].level==='risk'?`<div class="drow dwarn"><span class="dk">⚠️ 风险</span><span class="dv" title="内容已变慎点：页面标题已变成「${esc(meta.status_changed[b.url].page_title||'')}」，域名可能已易主，不要轻易打开；确认没事可标记正常压制">内容已变慎点：页面标题已变成「${esc(meta.status_changed[b.url].page_title||'')}」，域名可能已易主，不要轻易打开；确认没事可标记正常压制</span></div>`:`<div class="drow dwarn"><span class="dk">提示</span><span class="dv" title="内容可能已变：页面标题已变成「${esc(meta.status_changed[b.url].page_title||'')}」，可能改版或易主（弱提示）；确认没事可标记正常压制">内容可能已变：页面标题已变成「${esc(meta.status_changed[b.url].page_title||'')}」，可能改版或易主（弱提示）；确认没事可标记正常压制</span></div>`):''}
</div>
<label>标题</label><textarea id="f_title" name="bm-edit-title" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')" class="titlegrow" rows="1" title="${esc(b.title)}">${esc(b.title)}</textarea>
<label>备注${helpBtnPop('备注','一句话写清用途即可。备注参与搜索，太长会把搜索搞乱；只在管理网页可见，不同步到浏览器。')}</label>
<textarea id="d_note" name="bm-edit-note" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')" rows="${Math.min(6,Math.max(2,Math.ceil((n.note||'').length/26)))}" placeholder="一句话写清用途">${esc(n.note||'')}</textarea>
<div class="dquick"><div><label>文件夹</label><select id="f_folder" class="folderpick">${folderOptions(b.folderId)}</select></div>
${starToggleHtml('d_star',n.starred)}</div>
${showRating()?'<div style="margin-top:16px;padding-top:12px;border-top:1px dashed var(--border)"><label style="margin-top:0">评分（再点同一颗取消）</label><div id="d_stars" style="font-size:22px;cursor:pointer;color:#f59e0b;line-height:1.2"></div></div>':''}
<details class="dmore"><summary>更多</summary>
<label>网址<span class="req" title="必填">*</span></label><input id="f_url" name="bm-edit-url" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')" required aria-required="true" value="${esc(b.url)}"><div id="f_hint" style="font-size:12.5px;color:var(--muted)"></div>
${altEditHtml('f',_dAlts,altNetOf(n))}
<label class="diconlabel">自定义图标${helpBtnPop('自定义图标','优先于自动抓取，可空。自动抓不到或抓错时用：填图片链接，或上传图片（自动缩到 64px 存服务器）；清除后恢复自动抓取。')}<img id="d_icon_prev" alt="" src="${esc(n.custom_icon||'')}" onerror="this.style.display='none'"></label>
<div class="diconrow">
<input id="d_icon" name="bm-edit-icon" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')" value="${esc(/^https?:/.test(n.custom_icon||'')?n.custom_icon:'')}" placeholder="${/^data:/.test(n.custom_icon||'')?'已上传图片（填链接可替换）':'图标图片链接 https://…'}">
<button type="button" id="d_icon_up">上传</button>
<button type="button" id="d_icon_clear">清除</button>
<input type="file" id="d_icon_file" accept="image/*" style="display:none"></div>
<div class="diconhelp">不填自动抓取</div>
<label>待看提醒</label><select id="d_rem">
<option value="">不提醒</option><option value="1">明天</option><option value="3">3 天后</option>
<option value="7">一周后</option><option value="custom">自定义日期…</option></select>
<input type="date" id="d_rem_date" style="display:none;margin-top:6px">
${(meta.reminders||{})[b.url]?`<div style="font-size:12.5px;color:var(--muted)">当前提醒：${new Date(meta.reminders[b.url].at*1000).toLocaleString('zh-CN',{hour12:false})}（选「不提醒」保存可取消）</div>`:''}
<label>出处链接（原帖）</label>
<input id="d_source" name="bm-source-url" value="${esc(n.source_url||'')}" placeholder="https://…（选填）" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')" oninput="srcSum(this,'d_source_sum')">
<label style="display:flex;gap:8px;align-items:center"><input type="checkbox" id="d_follow" ${n.source_follow?'checked':''} style="width:auto"> 关注原帖更新（太久没回看会在待处理提醒）</label>
${n.source_url?`<div style="font-size:12.5px;color:var(--muted)">上次回原帖：${n.source_last?fmt(n.source_last):'还没回看过'}　<a href="${esc(n.source_url)}" target="_blank" rel="noopener" onclick="markSourceSeen('${b.id}')">↩ 回出处看看</a></div>`:''}
</details>`,
async()=>{const newUrl=$('f_url').value.trim();
const ok=await mutate('edit_bookmark',{id,title:$('f_title').value,url:newUrl,folder_id:$('f_folder').value});
if(ok){const ok2=await saveNote(newUrl,{note:$('d_note').value,rating:window._rating||0,starred:getDetailStar(),alt_urls:collectAlts('f'),alt_net:collectAltNet('f'),custom_icon:window._customIcon||'',source_url:normSourceUrl($('d_source').value),source_follow:$('d_follow').checked});
if(ok2){await applyReminderChoice(newUrl,$('d_rem').value,$('d_rem_date').value);toast($('d_source').value.trim()&&!normSourceUrl($('d_source').value)?'已保存（出处没识别，已跳过）':'已保存');render()}return ok2}return ok});
dlg.classList.add('detaildlg');growTitle($('f_title'));const getDetailStar=bindStarToggle('d_star',n.starred);
$('d_rem').addEventListener('change',e=>{$('d_rem_date').style.display=e.target.value==='custom'?'block':'none'});
window._customIcon=n.custom_icon||'';
const iconPrev=()=>{const pv=$('d_icon_prev');if(!pv)return;pv.style.display=window._customIcon?'':'none';pv.src=window._customIcon||''};iconPrev();
$('d_icon').addEventListener('input',e=>{window._customIcon=e.target.value.trim();iconPrev()});
$('d_icon_up').onclick=()=>$('d_icon_file').click();
$('d_icon_clear').onclick=()=>{window._customIcon='';bmExpect($('d_icon'),'');$('d_icon').placeholder='图标图片链接 https://…';iconPrev();toast('已清除自定义图标，保存后恢复自动抓取')};
$('d_icon_file').addEventListener('change',e=>{const f=e.target.files[0];if(!f)return;
if(!/^image\//.test(f.type)){toast('请选择图片文件',true);return}
const img=new Image();img.onload=()=>{const c=document.createElement('canvas');c.width=c.height=64;
const x=c.getContext('2d'),s=Math.min(img.width,img.height);
x.drawImage(img,(img.width-s)/2,(img.height-s)/2,s,s,0,0,64,64);
window._customIcon=c.toDataURL('image/png');bmExpect($('d_icon'),'');$('d_icon').placeholder='已上传图片（填链接可替换）';iconPrev();toast('图标已选，保存后生效')};
img.onerror=()=>toast('图片读不出来，换一张试试',true);
const rd=new FileReader();rd.onload=()=>{img.src=rd.result};rd.onerror=()=>toast('图片读不出来，换一张试试',true);rd.readAsDataURL(f)});
window._rating=n.rating||0;
const draw=()=>{if(!$('d_stars'))return;$('d_stars').innerHTML=[1,2,3,4,5].map(i=>
`<span title="${i} 分${i===window._rating?'，再点取消':''}" onclick="window._rating=window._rating===${i}?0:${i};drawStars()">${i<=window._rating?'★':'☆'}</span>`).join('')};
window.drawStars=draw;draw();dlg._snap=dlgSnapshot(); /* 评分星星后画，重拍未保存基线 */
let lastFetchedUrl=b.url;
const fetchNewTitle=async()=>{const url=$('f_url').value.trim();
if(!url||url===lastFetchedUrl||!/^https?:\/\//i.test(url))return;
lastFetchedUrl=url;const hint=$('f_hint');if(!hint)return;
hint.textContent='网址变了，正在抓取新标题…';
try{const r=await fetch('/api/fetch-title',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({url})});
const d=await r.json();
if(!$('f_hint')||$('f_url').value.trim()!==url)return;
if(d.title&&d.title!==$('f_title').value.trim()){
if(!$('f_title').value.trim()){bmExpect($('f_title'),d.title);if($('f_title')._fitTitle)$('f_title')._fitTitle();hint.textContent='已自动填入抓到的标题'}
else{const origTitle=$('f_title').value;
const showChoice=mode=>{
if(mode==='new'){hint.innerHTML=`<span class="titlechoice"><span class="tctext">已替换为新标题</span><span class="tcbtns"><button type="button" class="tcsecondary" id="f_undo_title">撤销，恢复原标题</button></span></span>`;
$('f_undo_title').onclick=()=>{bmExpect($('f_title'),origTitle);if($('f_title')._fitTitle)$('f_title')._fitTitle();showChoice('keep')}}
else if(mode==='keep'){hint.innerHTML=`<span class="titlechoice"><span class="tctext">保留原标题</span><span class="tcbtns"><button type="button" class="tcprimary" id="f_use_title">改用新标题</button></span></span>`;
$('f_use_title').onclick=()=>{bmExpect($('f_title'),d.title);if($('f_title')._fitTitle)$('f_title')._fitTitle();showChoice('new')}}
else{hint.innerHTML=`<span class="titlechoice"><span class="tctext">抓到新标题：「${esc(d.title)}」</span><span class="tcbtns"><button type="button" class="tcprimary" id="f_use_title">替换为新标题</button><button type="button" class="tcsecondary" id="f_keep_title">保留原标题</button></span></span>`;
$('f_use_title').onclick=()=>{bmExpect($('f_title'),d.title);if($('f_title')._fitTitle)$('f_title')._fitTitle();showChoice('new')};
$('f_keep_title').onclick=()=>showChoice('keep')}};
showChoice('ask')}}
else hint.textContent=d.title?'抓到的标题和现在一样':(d.error||'没抓到新标题，原标题不变')}
catch(e){if($('f_hint'))hint.textContent='抓取新标题失败，原标题不变'}};
$('f_url').addEventListener('blur',fetchNewTitle);
$('f_url').addEventListener('paste',()=>setTimeout(fetchNewTitle,0))}


// ===== 全部书签分段卡片墙 + 分组维度 =====
const SEGCOLORS=['#2563eb','#0891b2','#059669','#d97706','#dc2626','#7c3aed','#db2777','#4d7c0f','#0f766e','#b45309','#4338ca','#be185d'];
function groupKey(b){const mode=$('groupSel').value;
if(mode==='none')return '全部';
if(mode==='domain')return domainOf(b.url)||'(无域名)';
if(mode==='time'){const t=createdOf(b);if(!t)return '更早/未知';
const now=new Date(),d=new Date(t*1000);
const day=x=>new Date(x.getFullYear(),x.getMonth(),x.getDate());
const diff=(day(now)-day(d))/86400000;
if(diff<1)return '今天';if(diff<7)return '本周';if(diff<30)return '本月';
if(d.getFullYear()===now.getFullYear())return '今年';return '更早'}
return b.path?b.path.split(' / ')[0]:'📥 未分组'}
function renderSegmented(items,dmode){const mode=$('groupSel').value;
const groups={};items.forEach(b=>{const k=groupKey(b);(groups[k]=groups[k]||[]).push(b)});
let keys=Object.keys(groups);
if(mode==='time'){const order=['今天','本周','本月','今年','更早','更早/未知'];
keys.sort((a,b)=>order.indexOf(a)-order.indexOf(b))}
else if(mode==='domain')keys.sort((a,b)=>groups[b].length-groups[a].length);
else if(mode==='folder'){const top=tree.filter(n=>n.type==='folder').map(n=>n.title);
keys.sort((a,b)=>{const ia=top.indexOf(a),ib=top.indexOf(b);
return (ia<0?99:ia)-(ib<0?99:ib)})}
$('list').className='';let idx=0,h='';
keys.forEach((k,gi)=>{const g=groups[k];const ck=mode==='folder'?k:mode+':'+k;const isCol=collapsed.has(ck);
const topNode=mode==='folder'?tree.find(n=>n.type==='folder'&&n.title===k):null;
const fst=topNode?folderStyle(topNode.id):{};
h+=`<div class="seghead" role="button" aria-expanded="${!isCol}" title="${isCol?'展开':'收起'}这一组" onclick="toggleSeg('${esc(ck)}')">
<span class="segbar" style="background:${fst.color||SEGCOLORS[gi%SEGCOLORS.length]}"></span>
${isCol?'▸':'▾'} ${mode==='folder'?(fst.icon?esc(fst.icon):folderSvg(!isCol,fst.color)):''}${esc(k.replace(/^📥 /,''))} <span class="cnt">${g.length} 条</span></div>`;
if(!isCol){h+=`<div class="seglist mode-${dmode}">`
+g.map(b=>itemHtml(b,idx++)).join('')+'</div>'}
else idx+=g.length});
$('list').innerHTML=h||'<div class="empty">这里没有书签</div>'}
function toggleSeg(k){collapsed.has(k)?collapsed.delete(k):collapsed.add(k);
localStorage.bm_collapsed=JSON.stringify([...collapsed]);render()}


// ===== 隐私区：隐藏入口 Ctrl+Shift+H / 连点标题 5 次，独立密码，10 分钟无操作锁定 =====
async function openPrivateGate(){const st=await (await fetch('/api/private/status',{method:'POST',
headers:{'Content-Type':'application/json'},body:'{}'})).json();
if(st.unlocked){enterPrivate();return}
showDlg(st.configured?'🪐 输入神秘星球密码':'🪐 首次设置神秘星球密码',
`<label>${st.configured?'神秘星球密码':'设置一个独立的神秘星球密码（与登录密码分开，请牢记，忘记无法找回）'}</label>
<input id="pv_pw" name="bm-private-pw" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')" type="password">`,
async()=>{const r=await fetch('/api/private/unlock',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({password:$('pv_pw').value})});
const d=await r.json().catch(()=>({}));
if(r.ok){toast(d.setup?'神秘星球密码已设置':'神秘星球已解锁');enterPrivate();return true}
toast(d.error||'解锁失败',true);return false});
$('dlgOk').textContent=st.configured?'解锁':'设置并进入'}
async function refreshPrivateData(){const r=await fetch('/api/private/list',{method:'POST',
headers:{'Content-Type':'application/json'},body:'{}'});
if(!r.ok){privateUnlocked=false;privateItems=[];privateTrash=[];privateFolders=[];syncInclDead();return false}
const d=await r.json();privateItems=d.items||[];privateTrash=d.trash||[];privateFolders=d.folders||[];
privateUnlocked=true;window._trashCount=privateTrash.length;syncInclDead();return true}
let _planetScene=0;
function heroSceneHtml(){const stars='<circle class="hs-tw" cx="18" cy="16" r="1.6" fill="#fff"/><circle class="hs-tw" cx="128" cy="12" r="1.3" fill="#e0e7ff" style="animation-delay:.8s"/><circle class="hs-tw" cx="108" cy="30" r="1.1" fill="#fde68a" style="animation-delay:1.5s"/><circle class="hs-tw" cx="34" cy="34" r="1.1" fill="#fff" style="animation-delay:.4s"/>';
const scenes=[
`<svg viewBox="0 0 150 96" aria-hidden="true">${stars}<ellipse cx="75" cy="98" rx="86" ry="26" fill="rgba(199,210,254,.28)"/><ellipse cx="46" cy="86" rx="13" ry="4" fill="rgba(148,163,255,.35)"/><ellipse cx="112" cy="90" rx="17" ry="5" fill="rgba(148,163,255,.30)"/><g class="hs-astro"><rect x="58" y="34" width="15" height="26" rx="6" fill="#c7d2fe"/><rect x="68" y="32" width="22" height="32" rx="10" fill="#f4f6ff"/><circle cx="79" cy="24" r="13" fill="#f4f6ff"/><circle cx="81" cy="24" r="9" fill="#2b3a7a"/><circle cx="78" cy="21" r="3" fill="rgba(191,219,254,.85)"/><rect x="86" y="42" width="16" height="7" rx="3.5" fill="#e6eaff" transform="rotate(24 86 42)"/><circle cx="79" cy="45" r="3.2" fill="#a78bfa"/></g><g class="hs-leg-a"><rect x="66" y="60" width="8" height="20" rx="4" fill="#e6eaff"/></g><g class="hs-leg-b"><rect x="79" y="60" width="8" height="20" rx="4" fill="#dbe2ff"/></g></svg>`,
`<svg viewBox="0 0 150 96" aria-hidden="true">${stars}<g class="hs-earth"><circle cx="75" cy="52" r="27" fill="#3b82f6"/><path d="M56 38q10-8 20-2t-2 12q-12 4-18-10Z" fill="#34d399"/><path d="M66 62q12-6 22 2t-6 10q-14 2-16-12Z" fill="#34d399"/><ellipse cx="64" cy="44" rx="12" ry="4" fill="rgba(255,255,255,.55)"/><ellipse cx="88" cy="60" rx="11" ry="3.6" fill="rgba(255,255,255,.45)"/></g><ellipse cx="75" cy="104" rx="92" ry="30" fill="rgba(199,210,254,.30)"/><ellipse cx="40" cy="88" rx="14" ry="4" fill="rgba(148,163,255,.35)"/></svg>`,
`<svg viewBox="0 0 150 96" aria-hidden="true">${stars}<circle cx="75" cy="48" r="21" fill="#e7eaf6"/><circle cx="67" cy="41" r="5" fill="rgba(148,163,255,.45)"/><circle cx="84" cy="56" r="4" fill="rgba(148,163,255,.40)"/><circle cx="80" cy="38" r="2.6" fill="rgba(148,163,255,.35)"/><ellipse cx="75" cy="48" rx="46" ry="15" fill="none" stroke="rgba(196,181,253,.45)" stroke-dasharray="3 5"/><g class="hs-orbit"><g transform="translate(121 48) rotate(90)"><path d="M0-11Q6-3 5 6L-5 6Q-6-3 0-11Z" fill="#f4f6ff"/><circle cx="0" cy="-2" r="2.6" fill="#60a5fa"/><path d="M-5 6L-9 12L-2 9Z" fill="#fb7185"/><path d="M5 6L9 12L2 9Z" fill="#fb7185"/><path d="M-2.6 9Q0 16 2.6 9Z" fill="#fbbf24"/></g></g></svg>`,
`<svg viewBox="0 0 150 96" aria-hidden="true">${stars}<g class="hs-sway"><circle cx="75" cy="48" r="23" fill="#8b5cf6"/><path d="M54 40q21-9 42 0t0 9q-21 8-42 0Z" fill="rgba(196,181,253,.55)"/><path d="M56 58q19 8 38 0t-3 8q-16 6-32 0Z" fill="rgba(96,165,250,.45)"/><ellipse cx="75" cy="52" rx="52" ry="14" fill="none" stroke="#fcd34d" stroke-width="3.4" opacity=".85" transform="rotate(-14 75 52)"/><ellipse cx="75" cy="52" rx="60" ry="17" fill="none" stroke="rgba(252,211,77,.35)" stroke-width="2" transform="rotate(-14 75 52)"/></g><g class="hs-orbit-fast"><circle cx="75" cy="8" r="4" fill="#e0e7ff"/></g></svg>`];
return `<div class="hero-scene" data-scene="${_planetScene}">${scenes[_planetScene%scenes.length]}</div>`}
async function enterPrivate(){if(!await refreshPrivateData()){toast('神秘星球已锁定',true);render();return}
_planetScene=Math.floor(Math.random()*4);
homeMode=false;curFolder='private';selected.clear();clearSearchState();armPrivateTimer();render()}
function armPrivateTimer(){clearTimeout(privateTimer);
if(privateUnlocked)privateTimer=setTimeout(()=>lockPrivate(true),10*60*1000)}
async function lockPrivate(auto){await fetch('/api/private/lock',{method:'POST',
headers:{'Content-Type':'application/json'},body:'{}'});
privateItems=[];privateTrash=[];privateFolders=[];privateUnlocked=false;window._trashCount=0;selected.clear();
clearTimeout(privateTimer);syncInclDead();const _tb=$('toasts');if(_tb)_tb.innerHTML='';
try{hideCtx()}catch(e){}try{closeSubModal()}catch(e){}try{if(dlg.open)dlg.close()}catch(e){}try{const _cm=$('ctxmenu');if(_cm)_cm.innerHTML=''}catch(e){}
if(curFolder==='private'){curFolder='all';homeMode=true}
toast(auto?'已超时自动锁定':'已锁定');render()}
function privateFolderPath(id){const by={};privateFolders.forEach(f=>by[f.id]=f);
const parts=[];let cur=by[id],guard=0;
while(cur&&guard++<20){parts.unshift(cur.title);cur=by[cur.parent_id]}return parts.join(' / ')}
function privateFolderOptions(sel,exclude){const out=[`<option value="" ${!sel?'selected':''}>未分组</option>`];
const walk=(parent,depth)=>{privateFolders.filter(f=>(f.parent_id||'')===parent)
.sort((a,b)=>a.title.localeCompare(b.title,'zh')).forEach(f=>{
if(f.id!==exclude)out.push(`<option value="${f.id}" ${String(f.id)===String(sel)?'selected':''}>${'　'.repeat(depth)}${esc(f.title)}</option>`);
walk(f.id,depth+1)})};walk('',0);return out.join('')}
function privateItemHtml(b){const rating=(showRating()&&b.rating)?` <span style="color:#f59e0b" title="评分 ${b.rating}/5">${'★'.repeat(b.rating)}</span>`:'';
return `<div class="item ${selected.has(b.id)?'sel':''}" data-pid="${b.id}" onclick="privateCardClick(event,'${b.id}')">
<input type="checkbox" ${selected.has(b.id)?'checked':''} onclick="event.stopPropagation()" onchange="togglePrivateSel('${b.id}',this.checked)" title="选择（可批量移出）">
${faviconHtml(b,b)}<div class="info"><div class="titlerow"><a href="${esc(b.url)}" target="_blank" rel="noopener" onclick="${altUrlsOf(b).length?`return openSmartPrivate(event,'${b.id}')`:`markPrivateOpened('${b.id}')`}" title="${esc(b.title)}">${esc(b.title)||esc(b.url)}</a><button type="button" class="starbtn ${b.starred?'on':''}" title="${b.starred?'取消星标':'星标收藏'}" onclick="togglePrivateStar('${b.id}')">${b.starred?'★':'☆'}</button>${rating}</div>
${b.note?`<div style="font-size:.8rem;color:var(--muted);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;margin-top:2px">📝 ${esc(b.note)}</div>`:''}
<div class="meta"><span class="metaline"><span class="domain" title="${esc(domainOf(b.url))}">${esc(domainOf(b.url).replace(/^www\./,''))}</span></span>
<span class="metaline"><span class="mpath" title="${esc(privateFolderPath(b.folder_id)||'未分组')}">${folderSvg(false)}<span class="mpathtext">${esc(displayMode()==='cards'?(privateFolderPath(b.folder_id)||'未分组').split(' / ').pop():(privateFolderPath(b.folder_id)||'未分组'))}</span></span>${displayMode()!=='cards'&&b.created?`<span>🕐 ${new Date(b.created*1000).toLocaleDateString('zh-CN')}</span>`:''}</span></div></div>
<div class="acts"><button title="详情 / 编辑" onclick="openPrivateEdit('${b.id}')">ℹ️</button>
<button title="复制链接" onclick="copyPrivateLink('${b.id}')">🔗</button>
<button title="移回普通书签" onclick="moveBackPrivate('${b.id}')">↩</button>
<button title="删除" onclick="delPrivate('${b.id}')">🗑</button></div></div>`}
function togglePfMenu(ev,btn){ev.stopPropagation();const menu=btn.parentElement.querySelector('.pf-menu');const was=menu.classList.contains('show');
document.querySelectorAll('.pf-menu.show').forEach(m=>m.classList.remove('show'));
if(!was)menu.classList.add('show')}
document.addEventListener('click',e=>{if(!e.target.closest('.pf-wrap'))document.querySelectorAll('.pf-menu.show').forEach(m=>m.classList.remove('show'))});
function renderPrivate(){$('list').className='seglist mode-'+displayMode();
$('listinfo').textContent=`🪐 神秘星球 ${privateItems.length} 条 · ${privateFolders.length} 个自建分组（不参与同步，浏览器里不存在）`;
let h=`<div class="planet-hero">${heroSceneHtml()}<div class="ph-text"><h3>🪐 神秘星球</h3><p>只在这里可见，不同步到浏览器书签栏 · ${privateFolders.length} 个自建分组 · ${privateItems.length} 条书签</p>
<div class="ph-acts"><button onclick="openPrivateFolderEdit(null,'')">＋ 新建分组</button>
<button onclick="openPrivateAdd('')">＋ 添加书签</button>
<button onclick="lockPrivate(false)">🔒 锁定星球</button></div></div></div>`;
const folderHead=(fid,title,depth,count)=>`<div class="seghead planet-folder" style="grid-column:1/-1;padding-left:${depth*18}px"><span>🪐</span><span class="pf-name">${esc(title)}</span><span class="cnt">${count} 条</span><span class="pf-sp"></span><span class="pf-acts"><button class="pf-ghost" onclick="openPrivateAdd('${fid}')">+ 书签</button>${fid?`<span class="pf-wrap" style="position:relative"><button class="pf-ghost pf-dots" title="文件夹操作" onclick="togglePfMenu(event,this)">⋯</button><span class="pf-menu"><button onclick="openPrivateFolderEdit(null,'${fid}')">＋ 子文件夹</button><button onclick="openPrivateFolderEdit('${fid}')">✏️ 改名</button><hr><button class="pf-danger" onclick="delPrivateFolder('${fid}')">🗑 删除文件夹</button></span></span>`:''}</span></div>`;
const section=(fid,title,depth,folder)=>{
const items=privateItems.filter(b=>(b.folder_id||'')===fid);
const subs=privateFolders.filter(f=>(f.parent_id||'')===fid);
if(fid&&!items.length&&!subs.length)return folderHead(fid,title,depth,0);
let out='';
if(fid||items.length)out+=folderHead(fid,title,depth,items.length)
+items.map(privateItemHtml).join('');
if(fid)subs.sort((a,b)=>a.title.localeCompare(b.title,'zh')).forEach(f=>{out+=section(f.id,f.title,depth+1,f)});
return out};
privateFolders.filter(f=>!(f.parent_id||'')).sort((a,b)=>a.title.localeCompare(b.title,'zh')).forEach(f=>{h+=section(f.id,f.title,0,f)});
h+=section('','未分组',0,null);
if(!privateItems.length&&!privateFolders.length)h+='<div class="empty">神秘星球是空的，先建个分组，再往里放书签</div>';
const trashOpen=window._trashOpen===true;
h+=`<div class="seghead trash-head" style="grid-column:1/-1" onclick="window._trashOpen=!window._trashOpen;render()"><span>${trashOpen?'▾':'▸'} 🗑 回收站 ${privateTrash.length} 条</span>${trashOpen?`<button onclick="event.stopPropagation();emptyTrash()">清空回收站</button>`:''}</div>`
+(trashOpen?`<div style="grid-column:1/-1;color:var(--muted);font-size:.85rem">回收站只在神秘星球显示，不同步到浏览器；恢复后回到原分类。</div>`
+(privateTrash.length?privateTrash.map(b=>`<div class="item">
${faviconHtml(b)}<div class="info"><a href="${esc(b.url)}" target="_blank" rel="noopener">${esc(b.title)||esc(b.url)}</a>
<div class="meta"><span class="domain">${esc(domainOf(b.url))}</span><span>原分类：${esc(b.kind==='private'?(privateFolderPath(b.folder_id)||'神秘星球未分组'):((b.orig_path||[]).join(' / ')||'未分组'))}</span></div></div>
<div class="acts"><button title="恢复到原分类" onclick="restoreTrash('${b.id}')">↩ 恢复</button>
<button title="彻底删除" onclick="delTrash('${b.id}')">🗑</button></div></div>`).join('')
:'<div class="empty">回收站是空的</div>'):'');
$('list').innerHTML=h}
async function privatePost(path,body){const r=await fetch(path,{method:'POST',
headers:{'Content-Type':'application/json'},body:JSON.stringify(body||{})});
const d=await r.json().catch(()=>({}));
if(r.ok){armPrivateTimer();await refreshPrivateData()}
return [r,d]}
async function restoreTrash(id){const [r,d]=await privatePost('/api/private/trash-restore',{id,hash});
if(r.ok){if(d.hash)hash=d.hash;await load();await refreshPrivateData();curFolder='private';render();toast('已恢复到原分类')}
else toast(d.error||'恢复失败',true)}
async function delTrash(id){const b=privateTrash.find(x=>x.id===id);
if(!await confirmDlg(`彻底删除「${b?b.title:id}」？不可恢复`,'彻底删除','彻底删除',true))return;
await privatePost('/api/private/trash-delete',{id});render();toast('已彻底删除 1 条')}
async function emptyTrash(){if(!privateTrash.length){toast('回收站已经是空的');return}
if(!await confirmDlg(`清空回收站 ${privateTrash.length} 条？不可恢复`,'清空','清空回收站',true))return;
const [r,d]=await privatePost('/api/private/trash-empty',{});render();
toast(`已清空回收站 ${d.count||0} 条`)}
function openPrivateFolderEdit(id,parentId){const f=privateFolders.find(x=>x.id===id)||{};
showDlg(id?'重命名文件夹':'新建文件夹',`<label>名称</label><input id="pv_fname" name="bm-pv-folder-name" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')" value="${esc(f.title||'')}">
<label>上级文件夹</label><select id="pv_fparent">${privateFolderOptions(id?(f.parent_id||''):(parentId||''),id||'__none__')}</select>`,
async()=>{const [r,d]=await privatePost('/api/private/folder-save',
{id:id||'',title:$('pv_fname').value,parent_id:$('pv_fparent').value});
if(r.ok){render();toast(id?'已重命名':'文件夹已创建');return true}
toast(d.error||'保存失败',true);return false})}
async function delPrivateFolder(id){const f=privateFolders.find(x=>x.id===id);if(!f)return;
const n=privateItems.filter(b=>b.folder_id===id).length;
if(!await confirmDlg(`删除文件夹「${f.title}」？里面的 ${n} 条书签和子文件夹会移到上级，不会删除书签。`,'删除文件夹','删除文件夹',true))return;
await privatePost('/api/private/folder-delete',{id});render();toast('文件夹已删除，书签已保留')}
function openPrivateAdd(folderId){openPrivateEdit(null,folderId||'')}
function openPrivateEdit(id,folderId){const b=privateItems.find(x=>x.id===id)||{folder_id:folderId||''};
const _fmt=t=>t?new Date(t*1000).toLocaleString('zh-CN',{hour12:false}):'未知';
showDlg(id?'详情 / 编辑':'添加隐私书签',`${id?`<div class="dinfo">
<div class="drow"><span class="dk">位置</span><span class="dv" title="📁 ${esc(privateFolderPath(b.folder_id)||'未分组')} · ${esc(domainOf(b.url))}${altUrlsOf(b).length?' · 备用 '+esc(altUrlsOf(b).map(domainOf).join('、')):''}">📁 ${esc(privateFolderPath(b.folder_id)||'未分组')} · ${esc(domainOf(b.url))}${altUrlsOf(b).map(u=>` · 备用 <a href="${esc(u)}" target="_blank" rel="noopener">${esc(domainOf(u))}</a>`).join('')}</span></div>
<div class="drow"><span class="dk">记录</span><span class="dv" title="收藏 ${_fmt(b.created)} · 最近 ${_fmt(b.last_open)} · 打开 ${b.open_count||0} 次">收藏 ${_fmt(b.created)} · 最近 ${_fmt(b.last_open)} · 打开 ${b.open_count||0} 次</span></div></div>`:''}<label>标题</label><textarea id="pv_t" name="bm-pv-title" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')" class="titlegrow" rows="1" title="${esc(b.title||'')}">${esc(b.title||'')}</textarea>
<label>备注</label><input id="pv_n" name="bm-pv-note" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')" value="${esc(b.note||'')}" placeholder="写一句备注…">
<div class="dquick"><div><label>文件夹</label><select id="pv_f">${privateFolderOptions(b.folder_id||'')}</select></div>
${starToggleHtml('pv_star',b.starred)}</div>
<details class="dmore"${id?'':' open'}><summary>更多</summary>
<label>网址<span class="req" title="必填">*</span></label><input id="pv_u" name="bm-pv-url" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')" required aria-required="true" value="${esc(b.url||'')}" placeholder="https://"><div id="pv_hint" style="font-size:12.5px;color:var(--muted)"></div>
${altEditHtml('pv',altUrlsOf(b),altNetOf(b))}
<label>评分</label><select id="pv_r">${[0,1,2,3,4,5].map(i=>`<option value="${i}" ${(b.rating||0)===i?'selected':''}>${i?('★'.repeat(i)+' '+i+' 分'):'不评分'}</option>`).join('')}</select>
</details>`,
async()=>{const [r,d]=await privatePost('/api/private/save',
{id:id||'',title:$('pv_t').value,url:$('pv_u').value,folder_id:$('pv_f').value,
note:$('pv_n').value,rating:+$('pv_r').value,alt_urls:collectAlts('pv'),alt_net:collectAltNet('pv'),starred:getPvStar()});
if(r.ok){render();toast('已保存');return true}
toast(d.error||'保存失败',true);return false});
dlg.classList.add('detaildlg');growTitle($('pv_t'));const getPvStar=bindStarToggle('pv_star',b.starred);
let lastUrl=b.url||'';
const fetchTitle=async()=>{const url=$('pv_u').value.trim();
if(!url||url===lastUrl||!/^https?:\/\//i.test(url))return;lastUrl=url;
const hint=$('pv_hint');if(hint)hint.textContent='正在抓取标题…';
try{const r=await fetch('/api/fetch-title',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({url})});
const d=await r.json();if(!$('pv_hint'))return;
if(d.title&&!$('pv_t').value.trim()){bmExpect($('pv_t'),d.title);if($('pv_t')._fitTitle)$('pv_t')._fitTitle();$('pv_hint').textContent='已自动填入抓到的标题'}
else if(d.title&&d.title!==$('pv_t').value.trim()){const origTitle=$('pv_t').value;const hint=$('pv_hint');
const showChoice=mode=>{
if(mode==='new'){hint.innerHTML=`<span class="titlechoice"><span class="tctext">已替换为新标题</span><span class="tcbtns"><button type="button" class="tcsecondary" id="pv_undo_title">撤销，恢复原标题</button></span></span>`;
$('pv_undo_title').onclick=()=>{bmExpect($('pv_t'),origTitle);if($('pv_t')._fitTitle)$('pv_t')._fitTitle();showChoice('keep')}}
else if(mode==='keep'){hint.innerHTML=`<span class="titlechoice"><span class="tctext">保留原标题</span><span class="tcbtns"><button type="button" class="tcprimary" id="pv_use_title">改用新标题</button></span></span>`;
$('pv_use_title').onclick=()=>{bmExpect($('pv_t'),d.title);if($('pv_t')._fitTitle)$('pv_t')._fitTitle();showChoice('new')}}
else{hint.innerHTML=`<span class="titlechoice"><span class="tctext">抓到新标题：「${esc(d.title)}」</span><span class="tcbtns"><button type="button" class="tcprimary" id="pv_use_title">替换为新标题</button><button type="button" class="tcsecondary" id="pv_keep_title">保留原标题</button></span></span>`;
$('pv_use_title').onclick=()=>{bmExpect($('pv_t'),d.title);if($('pv_t')._fitTitle)$('pv_t')._fitTitle();showChoice('new')};
$('pv_keep_title').onclick=()=>showChoice('keep')}};
showChoice('ask')}
else $('pv_hint').textContent=d.title?'抓到的标题和现在一样':(d.error||'没抓到标题，原标题不变')}
catch(e){if($('pv_hint'))$('pv_hint').textContent='抓取标题失败，原标题不变'}};
$('pv_u').addEventListener('blur',fetchTitle);
$('pv_u').addEventListener('paste',()=>setTimeout(fetchTitle,0))}
function openPrivateDetail(id){openPrivateEdit(id)}
async function togglePrivateStar(id){const b=privateItems.find(x=>x.id===id);if(!b)return;
const [r]=await privatePost('/api/private/save',{...b,starred:!b.starred});
if(r.ok){render();toast(b.starred?'已取消星标':'已星标')}}
async function copyPrivateLink(id){const b=privateItems.find(x=>x.id===id);if(!b)return;
try{await navigator.clipboard.writeText(b.url);toast('链接已复制')}
catch(e){showDlg('复制链接',`<label>手动复制这个链接</label><input id="cp_url" name="bm-copy-url" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly value="${esc(b.url)}">`,async()=>true);
$('dlgOk').textContent='关闭';setTimeout(()=>$('cp_url').select(),50)}}
function markPrivateOpened(id){fetch('/api/private/opened',{method:'POST',
headers:{'Content-Type':'application/json'},body:JSON.stringify({id})}).then(()=>armPrivateTimer()).catch(()=>{})}
async function delPrivate(id){const b=privateItems.find(x=>x.id===id);
if(!await confirmDlg(`删除隐私书签「${b?b.title:id}」？删除后可在回收站恢复。`,'删除','删除隐私书签',true))return;
await privatePost('/api/private/delete',{id});render();toast('已删除 1 条')}
async function moveToPrivate(id){const b=allBookmarks().find(x=>x.id===id);if(!b)return;
if(!privateUnlocked)return;
if(!await confirmDlg(`把「${b.title}」移入神秘星球？
移入后下次同步浏览器书签栏里也会消失。`,'移入神秘星球','移入神秘星球'))return;
const r=await fetch('/api/private/move-in',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({id,hash})});
const d=await r.json().catch(()=>({}));
if(r.ok){hash=d.hash;await refreshPrivateData();toast('已移入神秘星球');await load()}
else toast(d.error||'移动失败',true)}
function moveBackPrivate(id){const b=privateItems.find(x=>x.id===id);if(!b)return;
showDlg('移回普通书签',`<label>放回哪个文件夹</label><select id="pv_f" class="folderpick">${folderOptions('root')}</select>
<p style="font-size:13px;color:var(--muted)">移回后会重新出现在浏览器书签栏（下次同步）。</p>`,
async()=>{const r=await fetch('/api/private/move-back',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({id,hash,folder_id:$('pv_f').value})});
const d=await r.json().catch(()=>({}));
if(r.ok){hash=d.hash;await refreshPrivateData();toast('已移回普通书签');await load();curFolder='private';render();return true}
toast(d.error||'移动失败',true);return false})}
function togglePrivateSel(id,on){if(window.innerWidth<=700)return;on?selected.add(id):selected.delete(id);syncSelUI()}
function privateCardClick(ev,id){if(window.innerWidth<=700)return;if(ev.target.closest('a,button,input,select,label,.acts'))return;
selected.has(id)?selected.delete(id):selected.add(id);syncSelUI()}
async function batchMoveToPrivate(){
const items=[...selected].map(id=>allBookmarks().find(x=>String(x.id)===String(id))).filter(Boolean);
if(!items.length||!privateUnlocked)return;
if(!await confirmDlg(`把选中的 ${items.length} 条移入神秘星球？\n\n${items.slice(0,10).map(b=>'· '+(b.title||b.url)).join('\n')}${items.length>10?'\n…等 '+items.length+' 条':''}\n\n移入后下次同步浏览器书签栏里也会消失。`,
'移入神秘星球','批量移入神秘星球'))return;
const r=await fetch('/api/private/move-in-batch',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({ids:items.map(b=>b.id),hash})});
const d=await r.json().catch(()=>({}));
if(r.ok){hash=d.hash;selected.clear();await refreshPrivateData();toast(`移入神秘星球 ${d.moved} 条`);await load()}
else toast(d.error||'移动失败',true)}
async function moveFolderToPrivate(id){const f=findFolder(id);if(!f||!privateUnlocked)return;
const cnt=countBookmarks(f.children);
let subs=0;(function walk(nodes){for(const n of nodes)if(n.type==='folder'){subs++;walk(n.children)}})(f.children);
if(!await confirmDlg(`把文件夹「${f.title}」整组移入神秘星球？\n\n书签 ${cnt} 条 · 子分组 ${subs} 个（结构原样保留）\n\n移入后下次同步浏览器书签栏里也会消失。`,
'整组移入','整组移入神秘星球'))return;
const r=await fetch('/api/private/move-in-folder',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({folder_id:id,hash})});
const d=await r.json().catch(()=>({}));
if(r.ok){hash=d.hash;if(String(curFolder)===String(id))curFolder='all';
await refreshPrivateData();toast(`整组移入神秘星球 ${d.moved} 条`);await load()}
else toast(d.error||'移动失败',true)}
function batchMoveFromPrivate(){
const items=privateItems.filter(b=>selected.has(b.id));
if(!items.length)return;
showDlg('批量移出神秘星球',`<p style="font-size:13.5px;line-height:1.8">移出选中的 <b>${items.length} 条</b>：<br>
${items.slice(0,10).map(b=>'· '+esc(b.title||b.url)).join('<br>')}${items.length>10?'<br>…等 '+items.length+' 条':''}</p>
<label>放回哪个文件夹</label><select id="pv_f" class="folderpick">${folderOptions('root')}</select>
<p style="font-size:13px;color:var(--muted)">移回后下次同步重新出现在浏览器书签栏。</p>`,
async()=>{const r=await fetch('/api/private/move-back-batch',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({ids:items.map(b=>b.id),hash,folder_id:$('pv_f').value})});
const d=await r.json().catch(()=>({}));
if(r.ok){hash=d.hash;selected.clear();await refreshPrivateData();toast(`移出神秘星球 ${d.moved} 条`);await load();curFolder='private';render();return true}
toast(d.error||'移动失败',true);return false});
$('dlgOk').textContent='确认移出'}
document.addEventListener('keydown',e=>{
if(e.ctrlKey&&e.shiftKey&&e.key.toLowerCase()==='h'){e.preventDefault();if(!sceneMode)openPrivateGate()}});
document.addEventListener('click',()=>{if(privateUnlocked)armPrivateTimer()});
function planetTap(){titleClicks++;
setTimeout(()=>titleClicks=0,2000);
if(titleClicks>=5){titleClicks=0;openPrivateGate()}}
let _brandClickTimer=null;
$('apptitle').addEventListener('click',e=>{planetTap();
if(e.target.closest('.brandicon')){clearTimeout(_brandClickTimer);
_brandClickTimer=setTimeout(()=>{goHome()},280)}else goHome()});
document.querySelector('#apptitle .brandicon').addEventListener('dblclick',e=>{e.preventDefault();
clearTimeout(_brandClickTimer);const order=['auto','lan','wan'];
setNetMode(order[(order.indexOf(netMode())+1)%3])});
/* 手机标题已隐藏：星球入口改连点学习区5次（避开朗读行和↻/×按钮），零痕迹不变 */
document.querySelector('header').addEventListener('click',e=>{
if(window.innerWidth>700)return;
if(e.target.closest('button,input,.dl-learn,#engines,#searchHist'))return;
planetTap()});


// ===== 使用记录 =====
let activityFilter='all',_activityRows=null;
function relTime(t){const d=Math.floor(Date.now()/1000)-t;
if(d<60)return '刚刚';if(d<3600)return Math.floor(d/60)+' 分钟前';
if(d<86400)return Math.floor(d/3600)+' 小时前';return Math.floor(d/86400)+' 天前'}
function drawActivity(){const rows=_activityRows||[];
const KIND={login:'🔑 登录',open:'👀 打开',modify:'✏️ 修改',check:'🩺 检查',private:'🔒 隐私'};
const filt={all:()=>true,open:r=>r.kind==='open',login:r=>r.kind==='login',
modify:r=>r.kind==='modify'||r.kind==='check'};
const shown=rows.filter(filt[activityFilter]||filt.all);
subEl().innerHTML=`<div class="activity-tools">
${[['all','全部'],['open','打开'],['login','登录'],['modify','修改']].map(([v,l])=>
`<span class="chip ${activityFilter===v?'on':''}" onclick="activityFilter='${v}';drawActivity()">${l}</span>`).join('')}</div><div class="activity-list seglist mode-list">`
+(shown.length?shown.map(r=>`<div class="item"><div class="info">
<div>${KIND[r.kind]||r.kind} · ${esc(r.desc)}</div>
<div class="meta"><span>${relTime(r.at)}</span>
<span>${new Date(r.at*1000).toLocaleString('zh-CN',{hour12:false})}</span>
<span>${esc(r.device||'')}</span><span>${esc(r.ip||'')}</span></div></div></div>`).join('')
:'<div class="empty">暂无记录</div>')+'</div>'}
async function renderActivity(){subEl().className=(_subModal?'submodal-body ':'')+'activity-body seglist';if(!_subModal)$('listinfo').textContent='使用记录（最近 1000 条）';
if(_activityRows){drawActivity();return}
subEl().innerHTML='<div class="empty">加载中…</div>';
const ctl=new AbortController();const timer=setTimeout(()=>ctl.abort(),10000);
try{const r=await fetch('/api/activity',{signal:ctl.signal});
if(!r.ok)throw new Error('HTTP '+r.status);
const d=await r.json();_activityRows=d.activity||[];drawActivity()}
catch(e){subEl().innerHTML='<div class="empty">使用记录加载超时或失败。<br><button class="primary" style="margin-top:10px" onclick="renderActivity()">重试</button></div>'}
finally{clearTimeout(timer)}}


// ===== 备份与恢复 =====
async function renderBackups(){subEl().className=_subModal?'submodal-body':'';if(!_subModal)$('listinfo').textContent='备份与恢复';
subEl().innerHTML='<div class="empty">加载中…</div>';
const d=await (await fetch('/api/backups',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'})).json();
const rows=d.backups||[];
const now=new Date(),dayMs=86400000;
const startToday=new Date(now.getFullYear(),now.getMonth(),now.getDate()).getTime();
const groups={'今天':[],'本周':[],'更早':[]};
rows.forEach(r=>{const t=r.at*1000;
groups[t>=startToday?'今天':(Date.now()-t<7*dayMs?'本周':'更早')].push(r)});
let h=`<div class="viewcard"><h4>💾 备份与恢复</h4>
<p style="font-size:13px;color:var(--muted);line-height:1.7">每次修改书签前自动备份。保留策略：近 7 天全留（最多 50 份），
7–30 天每日一份，30 天前每周一份，最多留 3 个月，不会越积越乱。
恢复前会先预览差异，并自动备份当前数据；恢复后浏览器下次 Floccus 同步会跟随。</p>
<button class="primary" onclick="backupNow()">立即备份</button></div>`;
for(const [g,rs] of Object.entries(groups)){if(!rs.length)continue;
h+=`<div class="seghead">${g}</div><div class="seglist mode-list">`+rs.map(r=>`<div class="item"><div class="info">
<div>${new Date(r.at*1000).toLocaleString('zh-CN',{hour12:false})} · ${esc(r.reason)}</div>
<div class="meta"><span>${relTime(r.at)}</span><span>${r.count??'?'} 条书签</span></div></div>
<div class="acts" style="opacity:1"><button onclick="previewRestore('${r.name}')">恢复到这份</button></div></div>`).join('')+'</div>'}
subEl().innerHTML=h+(rows.length?'':'<div class="empty">还没有备份</div>')}
async function backupNow(){const r=await fetch('/api/backup-now',{method:'POST',
headers:{'Content-Type':'application/json'},body:'{}'});
if(r.ok){toast('已备份');renderBackups()}else toast('备份失败',true)}
async function previewRestore(name){
const r=await fetch('/api/backup-preview',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({name})});const d=await r.json().catch(()=>({}));
if(!r.ok){toast(d.error||'预览失败',true);return}
const fc=(d.folder_changes||[]).map(x=>`<div style="display:flex;align-items:center;gap:6px">· ${folderSvg(false)}${esc(x.folder.replace(/^📥 /,''))}：${x.from} → ${x.to} 条</div>`).join('');
showDlg('恢复备份确认',`<div style="font-size:14px;line-height:1.8">
<div>当前 ${d.current_total} 条，备份 ${d.backup_total} 条</div>
<div>恢复后：<b>多 ${d.more} 条、少 ${d.fewer} 条</b></div>
${fc?`<div style="margin-top:6px">文件夹变化：${fc}</div>`:'<div>文件夹结构无变化</div>'}
<p style="color:var(--muted);font-size:13px">恢复前会自动备份当前数据，恢复错了还能回来。
恢复后浏览器下次 Floccus 同步（15 分钟内或手动点同步）书签栏会跟随。</p></div>`,
async()=>{const rr=await fetch('/api/backup-restore',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({name,hash})});const dd=await rr.json().catch(()=>({}));
if(rr.ok){toast('已恢复');await load();return true}
toast(dd.error||'恢复失败',true);return false});
$('dlgOk').textContent='确认恢复'}

// ===== 设置 =====
async function openTitleClean(){
const r=await fetch('/api/title-clean/preview',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});
const d=await r.json().catch(()=>({}));
if(!r.ok){toast(d.error||'预览失败',true);return}
if(!d.items.length){toast('没有需要精简的标题');return}
window._tcHash=d.hash;
showDlg('✂️ 标题精简预览（'+d.count+' / '+d.total+' 条）',
`<p style="font-size:13px;color:var(--muted);line-height:1.7">下面是会被改短的标题，勾选确认后才批量修改（改前自动备份，同步后浏览器书签栏标题也会变短）。拿不准的取消勾选。</p>
<label style="display:flex;gap:8px;align-items:center"><input type="checkbox" id="tc_all" checked style="width:auto" onchange="document.querySelectorAll('.tc_cb').forEach(x=>x.checked=this.checked)"> 全选</label>
<div style="max-height:46vh;overflow:auto;margin-top:8px;display:flex;flex-direction:column;gap:8px">${d.items.map(x=>`<label style="display:flex;gap:10px;align-items:flex-start;padding:10px 12px;border:1px solid var(--border);border-radius:10px;background:var(--surface,var(--bg))">
<input type="checkbox" class="tc_cb" value="${x.id}" checked style="width:auto;margin-top:4px;flex:none">
<span style="min-width:0;flex:1">
<span style="display:block;font-size:12px;line-height:1.55;color:var(--muted);opacity:.62;text-decoration:line-through;text-decoration-thickness:1px;word-break:break-all"><span style="text-decoration:none;display:inline-block;font-size:11px;border:1px solid var(--border);border-radius:4px;padding:0 4px;margin-right:6px;vertical-align:1px">改前</span>${esc(x.title)}</span>
<span style="display:flex;gap:8px;align-items:flex-start;margin-top:6px;padding:7px 9px;border-left:3px solid var(--accent,#2563eb);border-radius:0 8px 8px 0;background:color-mix(in srgb,var(--accent,#2563eb) 8%,transparent)">
<span style="flex:none;color:var(--accent,#2563eb);font-weight:700;line-height:1.5">→</span>
<span style="min-width:0"><span style="display:inline-block;font-size:11px;font-weight:700;color:var(--accent,#2563eb);border:1px solid color-mix(in srgb,var(--accent,#2563eb) 45%,transparent);border-radius:4px;padding:0 4px;margin-right:6px;vertical-align:1px">改后</span><b style="font-size:15px;line-height:1.5;word-break:break-all">${esc(x.new_title)}</b></span></span>
<span style="display:block;margin-top:5px;font-size:11px;color:var(--muted);opacity:.75">${esc(x.domain)}${x.path?' · '+esc(x.path):''}</span></span></label>`).join('')}</div>`,
async()=>{const ids=[...document.querySelectorAll('.tc_cb:checked')].map(x=>x.value);
if(!ids.length){toast('没有勾选条目',true);return false}
const rr=await fetch('/api/title-clean/apply',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({hash:window._tcHash,ids})});
const dd=await rr.json().catch(()=>({}));
if(rr.ok){toast('已精简 '+dd.changed+' 条标题');window._tcCount=undefined;localStorage.removeItem('bm_tc_dismissed');localStorage.removeItem('bm_tc_dismissed_date');await load();render();return true}
toast(dd.error||'精简失败',true);return false});
$('dlgOk').textContent='确认精简勾选的标题'}
function openGuide(title,html){closeSubModal();const ov=document.createElement('div');ov.className='submodal';ov.id='subModalOv';
ov.innerHTML=`<div class="submodal-box" style="width:min(640px,96vw)"><div class="submodal-head"><h3>${title}</h3><button onclick="closeSubModal()">✕ 关闭</button></div><div class="submodal-body"><div style="line-height:1.85;font-size:14px">${html}</div></div></div>`;
ov.addEventListener('mousedown',e=>{if(e.target===ov)closeSubModal()});document.body.appendChild(ov);_lockModal(ov);_subModal=$('subModalBody')||ov}
function guideHtml(k){if(k==='planet'&&!privateUnlocked)return'';const _g={
paste:'在页面空白处（不在输入框里）按 Ctrl+V 粘贴含链接的文本：1 条链接弹「新增书签」弹窗，标题/文件夹确认后才保存；多条链接弹批量收藏（添加弹窗里粘贴多条也一样），显示识别条数和逐条标题预览，短链接会解析成最终地址，选文件夹后确认才存，都不会自动存。已收藏过的链接保存时会被拦下、不会重复存；标题没抓完就保存也没关系，保存后后台会自动补上真实标题（手填的标题不会被覆盖）。搜索框里粘贴完整链接（未收藏过）也会弹新增；粘贴普通关键词正常搜索，已收藏的链接正常定位。备注等输入框里粘贴不打扰。<br><br><b>同站提醒</b>：添加书签时若这个站已经收藏过（比如收藏过首页、这次是个人中心），弹窗会提醒「本站已收藏 N 条」，确认后仍可照常保存，不拦截；像论坛这种经常收藏帖子的站，点提醒旁的「忽略本站」，以后添加这个站就不再提醒（没有忽略名单管理页，忽略后不恢复）。完全相同的链接重复收藏仍会单独提醒，忽略本站不影响它。失效待恢复、重复副本、回收站、神秘星球里的条目不计入同站提醒。',
sync:'常用浏览器装 Floccus 连到本站 WebDAV，平时照常在浏览器收藏即可自动同步；临时/公司电脑不用装插件，打开本站网页登录使用。注意：装了 Floccus 的浏览器要关掉浏览器自带书签同步（只关「书签」一项），两边混用会重复或删掉又回来。Floccus 弹出 failsafe 保护时，先看清是下载覆盖本地还是上传覆盖服务器，别点反。标题精简三处共用同一套规则判定，确认方式分清：管理网页收藏时弹窗里能看到精简后的标题再保存，算已确认；浏览器同步进来的长标题和存量一样不自动改，进待处理提醒，在「标题精简预览」勾选确认后才改并同步回浏览器；手改过的标题不会被自动改。同步逻辑：Floccus 自动双向合并（浏览器收藏自动上服务器，管理网页改动自动回浏览器），不用手动确认；若出现重复书签，进「重复」视图处理，多余副本移入重复副本不直接删。',
dead:'链接检测只提示、绝不自动挪删；确认移动前会列清单二次确认。失效的移到「失效待恢复」先存着，站点恢复可移回；重复多余的移到「重复副本」，不计入书签总数。两者都不直接删除，删错找不回，所以处理前看清清单。<br><br><b>状态圆点五种</b>（卡片最后一排，悬停看文字）：🟢 正常能打开；🟣 被拦截——登录、验证码、防爬把服务器挡在门外，权限不够而已，<b>不算失效</b>，你浏览器里多半正常；⚪ 连不上——超时或没回应，也不算失效；🟠 大概率失效；🔴 失效——双端都确认死了。五种不合并，被拦截和连不上性质不同。<br><br><b>礼貌检测与同域名推断</b>：检测按书签逐条访问，但同域名并发只有 1、两次间隔 2-3 秒随机抖动，全局并发也低，不把站点打到限流——所以一轮检测要几分钟，周检慢没关系，手动检测会显示预计时长。同域名已有正常条，说明站点活着，其余被拦截多半是限流/验证码，推断为正常并标注「同域名推断」（圆点悬停、详情、检查记录都能看到；推断功能上线前留下的存量被拦截也会自动补算，不用等下次检测）；帖子真被删是 404，404/大概率失效/失效<b>不推断</b>，照样标出来。<br><br><b>内容已变（保守版）</b>：只查域名根/首页类书签，页面返回 200 但标题与书签标题完全对不上时分两档：标题含博彩/赌场/真人娱乐等高危词标「⚠️ 风险·内容已变慎点」（域名可能易主，不要轻易打开），仅零重合无高危词标「内容可能已变」弱提示，改标题的正常站不误伤；登录/验证码页不判，只提示不自动挪，确认没事标记正常即可压制。',
favicon:'网站图标是认站点的记忆点，显示时由服务器代理多级兜底抓取（缓存→网站 /favicon.ico→页面声明的图标→主域名→图标服务），浏览器不再直连重试，字母占位先垫底不空白。抓成功的图标缓存约 90 天，到期才重新拉、失败保留旧图标；抓失败缓存约 7 天、页面直接字母占位不反复重试，定期检测（后端内置、默认周五 20:00，设置页可改）时顺带复查失败图标；关掉定期检测时到期只在后台静默重试一次，页面仍先字母不等待，已有图标永不被一次失败覆盖。实在抓不到或抓错的站点，可在「编辑书签」的「更多」里填图标图片链接或上传图片作自定义图标，优先于自动抓取，清除后恢复自动；没设自定义图标时显示按域名配色的字母占位圆角底，不空白。',
daily:'顶部学习区两行：第一行每日一言（有趣有意义的短句，不是诗词名言），第二行英文日常短句或 AI 新词（带读音和人话意思）。每天一组 5 条，打开或刷新轮替，点 ↻ 换下一条，点英文行朗读，点 × 今天隐藏。设置→偏好设置可改一言或关。',
dual:'检查页三个按钮分清：「🩺 单端检测（国内）」只用 VPS 国内位置查全部链接；「🌐 双端检测」同时触发 VPS 国内检测和 GitHub 国外复查，几分钟后结果回传合并判定，比单端准。「💻 本机复测异常链接」只用你这台电脑的网络复测被拦截/连不上的异常条，不查全部。定期检测后端内置、默认周五 20:00 自动跑，设置页可改开关/星期/时间；双端令牌仅手动一键双端时可选，不配置则手动双端不生效，定期检测照常。令牌在设置→双端检测令牌粘贴，只给 bookmarks-link-check 单个仓库 Actions 读写权限、建议一年期到期更换，令牌只存服务器、不回显，不要发到聊天里；保存后可点测试可用性。检测完成右下角提醒常驻，不点查看或手动关闭不会消失，刷新切页回来还在。<br><br><b>久未打开整理（手动）</b>：检查页点「🧹 久未打开整理」才打开，不进自动任务。久未打开只算收藏满 90 天且从未在管理网页打开；收藏时间未知的单独分组，不冒充老书签，论坛帖可在未知组里单独筛。勾选后可批量保留（180 天内不再出现）、归档或移入回收站，移动/删除前会列清单二次确认。老书签同步文件不带收藏日期，覆盖率会在清单顶部写清；新收藏起自动记录。',
planet:'神秘星球是管理网页独有的隐藏区，不同步到浏览器，独立密码、10 分钟无操作自动锁定，忘记密码无法找回。进入星球后整站切换深空皮肤，离开或锁定立即恢复原主题。回收站放在神秘星球里，正常模式不显示名称和数量；搜索默认不搜回收站、仍搜失效待恢复。',
star:'已星标的书签卡片左上角压一个金色大星盖戳，一眼认出；未星标悬停时左上角淡入空星可点。添加书签时点弹窗右上角的 ☆ 星标，保存后自动抓一次网页正文纯文本存到服务器（轻存档）；移进「待看」也会自动抓。详情顶部状态行右侧还有 📸 小图标（悬停说明），不星标也能点一次立即手动抓存档；星标那个是保存时自动抓，两者抓的是同一份存档。平时不抓、不占地方。原站失效、删帖或改版后，在书签详情里还能看存档内容，也能搜正文。纯文本没有图片排版，定位是失效后找回内容。',
alt:'<b>备用地址是干啥的</b>：一条书签可以填多个备用地址，两种情况都用得上——在家或公司和在外面地址不一样（如局域网用 192.168.… 地址、在外面用域名；局域网就是家里、公司内部网络，家用 NAS 越来越多，这类地址只会越来越多），或一个网站有多个地址、怕某个打不开。编辑书签的「更多」里填，可填多个，只填 IP 也行（如 192.168.1.10:5667，会自动补 http://）。<br><br><b>双网判断</b>：先判断在局域网还是互联网，点书签才选对地址。顶栏星星绿=局域网、紫=互联网、黄=未知。设置→偏好设置→备用地址与双网判断里可手动切自动/局域网/互联网（按本设备记，最高优先）；自动时在高级里填家里/公司探测地址（如路由器），点「检测当前网络」，浏览器弹窗时允许本地网络，探通才确认局域网，<b>探不通只是未知、不会误判互联网</b>。授权一次后自动判断。装插件后可自动判断（后续），没装手动切换或点击顺次试都行，功能不缺只是少自动确认。<br><br><b>点开时怎么选</b>：没填备用的书签和以前完全一样。填了的按当前网络优先排序顺次试，通哪个开哪个，并记住上次成功的下次优先；成功记 15 分钟，失败只记 90 秒。几个地址都没探通时先打开优先地址。右键/长按也能手动选任意一个备用地址。标题前面的分支小标记表示有备用地址。域名只在家里/公司内网解析的，编辑备用地址时把域名右边小标签点成「局域网」；手动切过网络后星星悬浮会写明手动状态，设置状态行可一键回自动，探测和手动矛盾时只提醒一次、不会擅自改。',
keys:'Ctrl+K 聚焦搜索；Alt+N 添加书签（仅本页）；搜索支持拼音首字母、not/or 布尔（中间加空格）；不在输入框时粘贴链接会弹收藏确认；快速收藏插件「书途同归 · 先收着」在「工具与插件」里下载，每个常用浏览器装一次，工具栏书页图标点开即收藏。<br><br><b>拖拽移动（桌面）</b>：把书签卡片拖到左侧文件夹上，拖影是小标签不挡目标，文件夹强高亮并显示「松手移入」时放手即移动；拖到折叠的父文件夹上停约 0.6 秒会自动展开子文件夹，展开后不会自动收起，成功提示带「撤销」。先多选（点卡片空白或勾选，Shift 连选）再拖其中任意一条，整批一起移动；拖未选中的卡片只移那一条。同文件夹内上下拖动是排序（默认排序时）。<b>文件夹移动/排序</b>：拖左侧文件夹行（⠿ 悬停才显示），放到目标行<b>中间</b>是移入该文件夹（强高亮「松手移入」），放到目标行<b>上下边缘</b>是排到它前/后（横线指示，可跨级换父级，如把子文件夹拖到一级文件夹边缘即可升为一级）；不能拖入它自己或它的子文件夹。放手即保存并同步书签栏；右键文件夹也有「上移一位/下移一位」，手机上用这个。冷宫区（失效待恢复/重复副本）不参与。<br><br><b>本层未分组</b>：点父文件夹默认看含子文件夹的全部；筛选行点「本层未分组 n」只看直接放在本层、还没进子文件夹的书签，方便逐个拖走分组，再点一次回到全部。没有子文件夹时不显示这个按钮。<br><br><b>手机上</b>：点书签进详情页查看（同软件页，备注完整显示，点「主链接」打开、右上图标复制/编辑/存档，返回恢复列表位置）；右滑直接打开链接，左滑星标/待看/删除，长按进详情。<br><br><b>详情先看、编辑再改</b>：电脑和手机一致——详情是只读的（状态、备注全文、链接/备用/出处、记录与存档），点详情右上的「✎」才打开编辑弹窗改标题、备注、文件夹、星标，网址、备用地址、待看提醒、出处等低频项折在编辑的「更多」里。电脑入口：右键菜单「ℹ️ 详情」、底部批量栏只选 1 条时的「ℹ️ 详情」、点卡片上的备注；标题点击仍是打开网页。'};if(!privateUnlocked){_g.paste=_g.paste.replace('失效待恢复、重复副本、回收站、神秘星球里的条目','失效待恢复、重复副本里的条目');_g.dual=_g.dual.replace('归档或移入回收站','归档或删除')}return _g[k]||''}
function setNavGo(k){const el=$('set-sec-'+k);if(!el)return;window._setNavUntil=Date.now()+1200;window._setNavTarget=k;
document.querySelectorAll('.setnav button').forEach(b=>b.classList.toggle('on',b.dataset.sec===k));
el.scrollIntoView({behavior:'smooth',block:'start'})}
function initSetSpy(){if(window._setSpy)window._setSpy.disconnect();
const secs=[...document.querySelectorAll('.setgroup[id]')];if(!secs.length)return;
const mark=k=>{if(Date.now()<(window._setNavUntil||0)&&k!==window._setNavTarget)return;
document.querySelectorAll('.setnav button').forEach(b=>b.classList.toggle('on',b.dataset.sec===k))};
mark(secs[0].id.replace('set-sec-',''));
window._setSpy=new IntersectionObserver(es=>{es.forEach(e=>{if(e.isIntersecting)mark(e.target.id.replace('set-sec-',''))});
if(scrollY+innerHeight>=document.documentElement.scrollHeight-4)mark(secs[secs.length-1].id.replace('set-sec-',''))},
{rootMargin:'-15% 0px -70% 0px'});secs.forEach(el=>window._setSpy.observe(el));
if(window._setSpyScroll)removeEventListener('scroll',window._setSpyScroll);
window._setSpyScroll=()=>{if(curFolder==='settings'&&scrollY+innerHeight>=document.documentElement.scrollHeight-4)
mark(secs[secs.length-1].id.replace('set-sec-',''))};
addEventListener('scroll',window._setSpyScroll,{passive:true})}
let smtpData=null,nasData=null,smtpEditing=false;
function backupTimeText(raw){if(!raw)return'从未';let s=String(raw);
if(!/[zZ]|[+-]\d\d:?\d\d$/.test(s))s+='Z';
const dt=new Date(s);return isNaN(dt)?String(raw).replace('T',' ').slice(0,16)
:dt.toLocaleString('zh-CN',{timeZone:'Asia/Shanghai',hour12:false}).replace(/\//g,'-').slice(0,16)}
function smtpTestText(d){if(!d||!d.last_test_at)return'上次测试邮件：未测试';
return d.last_test_ok?`上次测试邮件：✅ 成功（${backupTimeText(d.last_test_at)}）`:`上次测试邮件：❌ 失败（${backupTimeText(d.last_test_at)}）`}
function smtpWeeklyText(d){if(!d||(!d.last_weekly_at&&!d.last_weekly))return'上次周汇报：尚未发送';
const t=d.last_weekly_at?backupTimeText(d.last_weekly_at):d.last_weekly;
return`上次周汇报：✅ 已发送（${t}）`}
function backupScheduleText(){const s=(nasData&&nasData.backup_schedule)||(smtpData&&smtpData.backup_schedule)||{weekday:4,time:'20:00'};
const names=['周一','周二','周三','周四','周五','周六','周日'];return `每${names[s.weekday??4]} ${s.time||'20:00'}`}
function renderBackup(){if(!$('smtp_summary'))return;const d=smtpData||{},n=nasData||{};
const row=(k,v)=>`<div style="display:grid;grid-template-columns:132px 1fr;gap:4px 12px;padding:3px 0"><span style="color:var(--muted)">${k}</span><span>${v}</span></div>`;
const both=d.backup_enabled&&n.enabled;
const _nasConfigured=!!(n.url&&n.user&&n.has_password);
$('smtp_summary').innerHTML=
row('邮箱周汇报/异常',d.configured?(d.enabled===false?'<span style="color:var(--muted)">○ 未开启</span>':'<b style="color:#16a34a">● 已开启</b>'):'<span style="color:var(--muted)">○ 尚未配置邮箱</span>')+
row('邮箱备份',!d.configured?'<span style="color:var(--muted)">○ 尚未配置邮箱</span>':(d.backup_enabled?'<b style="color:#16a34a">● 已开启</b>':'<span style="color:var(--muted)">○ 未开启</span>'))+
row('NAS 备份',n.enabled?(n.usable?'<b style="color:#16a34a">● 已开启 · 测试通过</b>':'<b style="color:#b45309">● 已勾选 · 待测试通过才可用</b>'):(_nasConfigured?'<span style="color:var(--muted)">○ 未开启</span>':'<span style="color:var(--muted)">○ 未开启 · 尚未配置</span>'))+
row('备份周期',`<b>${backupScheduleText()}</b>（周汇报与内置备份同一周期）`)+row('备份范围',n.backup_scope==='xbel'?'仅 xbel 书签（只有书签与文件夹）':'全备整包 zip（书签+备注/星标/评分+软件数据）')+
(both?row('两端都备份','⚠️ 邮箱附件和 NAS 各存一份，确认是否需要；不会自动取消任一'):'')+
row('上次周汇报',esc(smtpWeeklyText(d).replace('上次周汇报：','')))+
row('上次测试邮件',esc(smtpTestText(d).replace('上次测试邮件：','')))+
row('NAS 上次备份',!_nasConfigured?'<span style="color:var(--muted)">未配置</span>':(n.last_error?`<span style="color:#dc2626">失败：${esc(n.last_error)}</span>`:(n.last_success_at?`成功：${esc(backupTimeText(n.last_success_at))}`:'<span style="color:var(--muted)">尚未备份</span>')))+
row('NAS 测试',!_nasConfigured?'<span style="color:var(--muted)">未配置</span>':(n.last_test_at?(n.last_test_ok?`✅ 成功（${esc(backupTimeText(n.last_test_at))}）`:`<span style="color:#dc2626">❌ ${esc(n.last_test_error||'失败')}</span>`):'<span style="color:var(--muted)">未测试</span>'));
const sch=n.backup_schedule||d.backup_schedule||{weekday:4,time:'20:00'};
if($('backup_weekday'))$('backup_weekday').value=String(sch.weekday??4);
if($('backup_time'))$('backup_time').value=sch.time||'20:00';
document.querySelectorAll('input[name="backup_scope"]').forEach(el=>el.checked=el.value===(n.backup_scope||'full'));
toggleNasForm();
$('smtp_state').textContent=d.configured?'授权码已保存，不回显':'';['smtp_test_btn','weekly_now_btn'].forEach(id=>{const b=$(id);if(b){b.disabled=!d.configured;b.title=d.configured?'':'尚未配置邮箱，先填完整并保存'}});
if($('nas_state'))$('nas_state').textContent=n.has_password?'NAS 密码已保存，不回显':'';
const _sd=$('smtp_dot');if(_sd)_sd.style.color=(d.configured&&d.last_test_ok)?'#16a34a':'#9ca3af';
const _nd=$('nas_dot');if(_nd)_nd.style.color=n.usable?'#16a34a':'#9ca3af'}
function nasMissing(){const m=[];if(!$('nas_url')||!$('nas_url').value.trim())m.push('NAS WebDAV 地址');if(!$('nas_user')||!$('nas_user').value.trim())m.push('NAS 账号');if((!$('nas_pw')||!$('nas_pw').value)&&!(nasData&&nasData.has_password))m.push('NAS 密码');return m}
function toggleNasForm(){const en=$('nas_enabled');if(en&&en.checked){const m=nasMissing();if(m.length){en.checked=false;toast('NAS 尚未配置完整，缺：'+m.join('、')+'。填完整后再勾选，测试通过才算可用')}}
const bh=$('both_backup_hint');
if(bh)bh.style.display=($('email_backup_enabled')&&$('email_backup_enabled').checked&&$('nas_enabled')&&$('nas_enabled').checked)?'':'none';
const warn=$('nas_http_warn');
if(warn)warn.style.display=($('nas_url')&&/^http:\/\//i.test($('nas_url').value.trim()))?'':'none';
const nb=$('nas_now_btn');if(nb){const ready=!!(nasData&&nasData.usable)&&!nasMissing().length;
nb.disabled=!ready;nb.title=ready?'立即把当前书签数据备份到 NAS':'尚未配置完整或未测试通过，先填完整并点「测试连接」'}}
async function loadSmtp(keepOpen){try{const [sd,nd]=await Promise.all([
fetch('/api/smtp').then(r=>r.json()),fetch('/api/nas-backup').then(r=>r.json())]);
if(!$('smtp_host'))return;smtpData=sd;nasData=nd;
$('smtp_host').value=sd.host||'';$('smtp_port').value=sd.port||465;
$('smtp_user').value=sd.user||'';$('smtp_to').value=sd.to||'';$('smtp_ssl').checked=!!sd.ssl;
$('nas_url').value=nd.url||'';$('nas_user').value=nd.user||'';
$('nas_retention').value=nd.retention||12;
if($('mail_enabled'))$('mail_enabled').checked=sd.enabled!==false;
if($('email_backup_enabled'))$('email_backup_enabled').checked=!!sd.backup_enabled;
if($('nas_enabled'))$('nas_enabled').checked=!!nd.enabled;
renderBackup()}catch(e){}}
async function saveSmtp(){toast('正在测试邮箱配置…');const r=await fetch('/api/smtp',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({host:$('smtp_host').value,port:+$('smtp_port').value||465,user:$('smtp_user').value,
password:$('smtp_pw').value,to:$('smtp_to').value,ssl:$('smtp_ssl').checked,
enabled:$('mail_enabled')?$('mail_enabled').checked:true,
backup_enabled:$('email_backup_enabled')?$('email_backup_enabled').checked:false})});
const d=await r.json().catch(()=>({}));if(r.ok){toast('邮箱测试通过，配置已保存');$('smtp_pw').value='';loadSmtp(true)}else toast(d.error||'保存失败',true)}
async function saveNas(showToast=true,keepOpen=false){if($('nas_enabled')&&$('nas_enabled').checked){const m=nasMissing();if(m.length){$('nas_enabled').checked=false;toast('NAS 尚未配置完整，缺：'+m.join('、')+'。填完整保存后，再点测试连接，测试通过才算可用');toggleNasForm();return false}}
toast('正在测试 NAS 配置…');const r=await fetch('/api/nas-backup',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({url:$('nas_url').value,user:$('nas_user').value,
password:$('nas_pw').value,retention:+$('nas_retention').value||12,
enabled:$('nas_enabled')?$('nas_enabled').checked:undefined,
schedule_weekday:+$('backup_weekday').value,schedule_time:$('backup_time').value||'20:00',
backup_scope:(document.querySelector('input[name="backup_scope"]:checked')||{}).value||'full'})});
const d=await r.json().catch(()=>({}));
if(r.ok){nasData=d;$('nas_pw').value='';if(showToast)toast('NAS 测试通过，配置已保存');
await loadSmtp(keepOpen);return true}
toast(d.error||'保存失败',true);return false}
async function saveBackupSchedule(){const r=await fetch('/api/nas-backup',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({schedule_weekday:+$('backup_weekday').value,schedule_time:$('backup_time').value||'20:00',
backup_scope:(document.querySelector('input[name="backup_scope"]:checked')||{}).value||'full'})});
const d=await r.json().catch(()=>({}));
if(r.ok){nasData=d;renderBackup();toast('备份周期与范围已保存')}else toast(d.error||'保存失败',true)}
async function testNas(){if(!await saveNas(false,true))return;toast('正在测试 NAS 连接…');
const r=await fetch('/api/nas-backup/test',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});
const d=await r.json().catch(()=>({}));toast(r.ok?'NAS 连接测试成功':(d.error||'测试失败'),!r.ok);loadSmtp(true)}
async function nasBackupNow(){if(!await saveNas(false,true))return;toast('正在备份到 NAS…');
const r=await fetch('/api/nas-backup/now',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});
const d=await r.json().catch(()=>({}));toast(r.ok?`已备份到 NAS：${d.file}`:(d.error||'备份失败'),!r.ok);loadSmtp(true)}
async function testSmtp(){toast('正在发送测试邮件…');const r=await fetch('/api/smtp/test',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});
const d=await r.json().catch(()=>({}));toast(r.ok?'测试邮件已发送，去收件箱看看':(d.error||'发送失败'),!r.ok);loadSmtp(true)}
async function weeklyNow(){toast('正在发送周汇报…');const r=await fetch('/api/mail/weekly-now',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});
const d=await r.json().catch(()=>({}));toast(r.ok?`周汇报已发送（新增 ${d.added}、删除 ${d.deleted}）`:(d.error||'发送失败'),!r.ok)}
async function loadCheckSchedule(){try{const d=await (await fetch('/api/check-schedule')).json();
if(!$('cs_enabled'))return;$('cs_enabled').checked=d.enabled!==false;$('cs_weekday').value=String(d.weekday??4);
$('cs_time').value=d.time||'20:00';csSummary(d);csToggle()}catch(e){}}
function csToggle(){const on=$('cs_enabled')&&$('cs_enabled').checked;['cs_weekday','cs_time','cs_save'].forEach(id=>{if($(id))$(id).disabled=!on});if($('cs_state')&&!on)$('cs_state').textContent='未开启：不自动检测，图标失败缓存7天后后台静默重试'}
function csSummary(d){const names=['周一','周二','周三','周四','周五','周六','周日'];
if($('cs_state'))$('cs_state').textContent=d.enabled===false?'未开启：不自动检测，图标失败缓存7天后后台静默重试':`● 已开启：每${names[d.weekday??4]} ${d.time||'20:00'} 自动检测，顺带复查没图标的站点`}
async function saveCheckSchedule(){if(!$('cs_enabled').checked){toast('未开启定期检测，先勾选开启再保存',true);return}const body={enabled:$('cs_enabled').checked,weekday:+$('cs_weekday').value,time:$('cs_time').value||'20:00'};
const r=await fetch('/api/check-schedule',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
const d=await r.json().catch(()=>({}));if(r.ok){csSummary(d);toast('定期检测设置已保存')}else toast(d.error||'保存失败',true)}
async function loadGithubToken(){try{const d=await (await fetch('/api/github-token')).json();
if($('ght_state'))$('ght_state').textContent=d.configured?'✅ 已保存令牌（不回显），可测试或重新粘贴覆盖':'尚未保存令牌'}catch(e){}}
async function saveGithubToken(){const v=$('ght_token').value.trim();if(!v){toast('先粘贴令牌',true);return}
const r=await fetch('/api/github-token',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({token:v})});
const d=await r.json().catch(()=>({}));$('ght_token').value='';
toast(r.ok?'令牌已保存，去检查页点双端检测':(d.error||'保存失败'),!r.ok);loadGithubToken()}
async function testGithubToken(){toast('正在测试令牌…');
const r=await fetch('/api/github-token/test',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});
const d=await r.json().catch(()=>({}));toast(d.msg||(r.ok?'令牌可用':'测试失败'),!d.ok);loadGithubToken()}
function renderSettings(){fetchTcCount();$('list').className='';$('listinfo').textContent='设置';
$('list').innerHTML=`<div class="setlayout"><div class="setwrap"><div class="setgroup" id="set-sec-account"><h3>🔐 账号与安全</h3><p>登录密码、会话与只读场景密码</p></div><div class="viewcard"><h4>🔑 修改登录密码</h4>
<label>旧密码</label><input id="set_oldpw" type="password"> name="bm-set-oldpw" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')"
<label>新密码（至少 4 位）</label><input id="set_newpw" type="password"> name="bm-set-newpw" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')"
<label>再输一遍新密码</label><input id="set_newpw2" type="password"> name="bm-set-newpw2" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')"
<button class="primary" style="margin-top:14px" onclick="changeLoginPw()">修改密码</button>
<p style="font-size:13px;color:var(--muted)">修改后其他设备登录自动失效，本设备保持登录。</p></div>
${privateUnlocked?`<div class="viewcard"><h4>🪐 修改神秘星球密码</h4>
<label>旧隐私密码</label><input id="set_pv_old" type="password"> name="bm-set-pv-old" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')"
<label>新隐私密码（至少 4 位）</label><input id="set_pv_new" type="password"> name="bm-set-pv-new" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')"
<button class="primary" style="margin-top:14px" onclick="changePrivatePw()">修改隐私密码</button></div>`:''}
<div class="viewcard"><h4>👀 场景密码（只读登录）${helpBtn('场景密码','给公司/公共电脑用的<b>只读密码</b>：用它登录只能看勾选的文件夹，不能改、不能看其他内容和设置。<br>可多选文件夹；已建的在下面列表里，随时可删，删除后已登录会话立即失效。')}</h4>
<label style="margin-top:2px">已建场景密码</label><div id="scene_list" style="font-size:13.5px">正在读取…</div>
<label>场景名称</label><input id="scene_name" name="bm-scene-name" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')" placeholder="如：公司电脑 / 给家人看">
<label>场景密码（至少 4 位，不能和登录密码相同）</label><input id="scene_pw" type="password"> name="bm-scene-pw" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')"
<details style="margin:10px 0 2px"><summary style="cursor:pointer;font-size:13.5px">选择关联文件夹<span id="scene_sel_cnt" class="cnt">（已选 0）</span></summary><div class="scenefolders" id="scene_folders" style="margin-top:6px">${normalFolders().map(f=>`<label style="padding-left:${8+Math.max(0,f.depth-1)*18}px"><input type="checkbox" class="scene_folder_cb" value="${f.id}" onchange="sceneSelCnt()"><span>${esc(f.title.replace(/^📥 /,''))}</span></label>`).join('')||'<div class="cnt" style="padding:6px">暂无可关联的文件夹</div>'}</div></details>
<button class="primary" style="margin-top:14px" onclick="createScene()">＋ 新建场景密码</button></div>
<div class="viewcard setwide"><h4>🚪 会话${helpBtn('会话','默认登录保持 <b>30 分钟</b>（活动续期，关浏览器失效）；登录时勾选「信任此设备」才保持 <b>30 天</b>。<br>快速收藏插件令牌单独保持 30 天；改密码或退出所有设备后，插件需重新登录。')}</h4>
<p id="sess_info" style="font-size:13px;color:var(--muted)">正在读取当前会话…</p>
<button id="untrust_btn" style="display:none;margin-bottom:10px" onclick="untrust()">撤销信任此设备（改回 30 分钟）</button>
<button onclick="logout()" style="margin-bottom:10px">退出本设备登录</button>
<button class="danger" onclick="logoutAll()">退出所有设备登录</button></div>
<div class="setgroup" id="set-sec-display"><h3>🎨 偏好设置</h3><p>评分、标题、备用地址等偏好</p></div><div class="viewcard setwide"><h4>🎨 偏好设置</h4>
<div class="setrow"><label class="switch"><input type="checkbox" id="set_show_rating" ${showRating()?'checked':''} onchange="setShowRating(this.checked)"><span>⭐ 显示评分星</span><span class="track"></span></label><span class="cnt" style="margin-left:auto;text-align:right">开关打开才在卡片上显示评分；默认关，已有数据保留，星标不受影响</span></div>
<div class="setrow"><span>📖 顶部每日学习</span><span class="modebtns">${[['both','一言+单词'],['quote','一言'],['off','关']].map(([v,l])=>`<button type="button" class="${dailyMode()===v?'on':''}" onclick="setDailyMode('${v}');this.parentElement.querySelectorAll('button').forEach(b=>b.classList.toggle('on',b===this))">${l}</button>`).join('')}</span><span class="cnt" style="margin-left:auto;text-align:right">每日一言+日常英语/AI 新词，每天 5 条轮替，点学习行朗读</span></div>
<div class="setrow mobonly"><span>🏠 首页模块</span><span class="cnt">勾选首页显示哪些模块、排序与大小</span><button onclick="openHomeCustomize()">⚙ 首页模块</button></div>
<div class="setrow"><span>✂️ 标题精简</span><button id="tc_preview_btn" style="margin-left:0" onclick="openTitleClean()" ${window._tcCount?'':'disabled'}>${window._tcCount===undefined?'✂️ 标题精简预览（统计中…）':window._tcCount?'✂️ 标题精简预览（'+window._tcCount+' 条待确认）':'✂️ 标题精简预览（暂无待确认）'}</button><span class="cnt" style="margin-left:auto;text-align:right">收藏时自动去站点固定前后缀；存量先预览勾选确认才批量改</span></div>
<div class="altcompact"><div class="ac-head">🔀 备用地址与双网判断</div>
<div class="ac-item"><span>🌐 当前网络</span>${helpBtn('双网判断','先判断在<b>局域网</b>（家里/公司）还是<b>互联网</b>，点书签才选对地址。手动切换最高优先、按本设备记；自动时探通局域网才确认，<b>探不通只是未知、绝不误判互联网</b>，未知时点开顺次试地址。顶栏星星：绿=局域网，紫=互联网，黄=未知。装插件后可自动判断（后续），没装手动切换或点击试都行。<br><b>检测当前网络</b>：点检测时浏览器会弹本地网络权限，点<b>允许</b>；授权一次后自动判断。探通局域网才确认，探不通只是未知。')}<span class="modebtns netseg" id="net_seg">${[['auto','自动'],['lan','局域网'],['wan','互联网']].map(([v,l])=>`<button type="button" data-v="${v}" class="${netMode()===v?'on':''}" onclick="setNetMode('${v}')">${l}</button>`).join('')}</span><button type="button" onclick="netDetect(true)">🔍 检测当前网络</button><span id="net_status" style="display:none"></span></div>
<details class="ac-adv"><summary>高级：局域网探测地址（家里/公司可填多个）</summary>
<div class="ac-item"><span>🏠 探测地址</span>${helpBtn('局域网探测地址','填家里/公司路由器或 NAS 地址，探通任一就确认在对应局域网。写法举例：<b>192.168.1.1</b>、<b>192.168.1.1:80</b>（带端口）、<b>router.local</b>、<b>http://192.168.1.1</b>（带协议）。只探你自己填的地址，不扫网段。')}</div>
<div class="probe-rows" id="probe_rows">${probeRowsHtml()}</div>
<div class="ac-item" style="margin-top:6px"><button type="button" onclick="addProbeRow()">＋ 再加一个</button><button type="button" onclick="saveProbeTargets()">保存探测地址</button></div>
</details></div></div>
<div class="setgroup" id="set-sec-data"><h3>🗄️ 数据与记录</h3><p>导出、导入、备份与使用记录</p></div><div class="viewcard setwide"><h4>🗄️ 数据管理</h4>
<div class="setbtns"><button onclick="location.href='/api/export.html'">⬇ 导出 HTML（浏览器通用）</button>
<button onclick="location.href='/api/export.json'">⬇ 导出 JSON（含备注/星标）</button>
<button onclick="pick('import')">📥 导入书签（HTML / JSON）</button>
<button onclick="pick('backups')">💾 备份与恢复</button>
<button onclick="pick('history')">🩺 检查记录</button>
<button onclick="pick('activity')">📜 使用记录</button></div></div>
<div class="viewcard setwide"><h4>💾 备份与通知${helpBtn('备份与通知','这里管的是 <b>Markway 内置书签备份</b>：邮箱备份和 NAS 备份可分别勾选、也可都勾。备份周期可改星期和时间，周汇报与内置备份同一周期。<br>全备整包含书签、备注/星标/评分、软件数据；仅 xbel 只有书签与文件夹。两种都不含单独隔离保存的数据与密钥配置；NAS 明文存放，靠账号权限保护。')}</h4>
<div style="border:1px solid var(--border);border-radius:12px;padding:12px 14px;background:var(--surface)"><div style="font-weight:650;margin-bottom:6px">当前状态</div><div id="smtp_summary" style="font-size:13.5px;line-height:1.6">正在读取备份配置…</div>
<div style="border-top:1px solid var(--border);margin-top:12px;padding-top:12px;font-weight:650">备份设置</div><div class="csrow" style="margin-top:10px"><span style="font-weight:600">备份周期</span>
<span class="schedulebox"><label><select id="backup_weekday" aria-label="备份星期"><option value="0">周一</option><option value="1">周二</option><option value="2">周三</option><option value="3">周四</option><option value="4" selected>周五</option><option value="5">周六</option><option value="6">周日</option></select></label><label><input type="time" id="backup_time" aria-label="备份时间" value="20:00"></label></span>
<button class="primary" onclick="saveBackupSchedule()">保存周期</button></div>
<div class="scopegrid"><span>备份范围</span>
<label><input type="radio" name="backup_scope" value="full" checked onchange="saveBackupSchedule()"><span><b>全备整包 zip</b>（默认）<small>书签+备注/星标/评分+软件数据，不含单独隔离保存的数据与密钥</small></span></label>
<label><input type="radio" name="backup_scope" value="xbel" onchange="saveBackupSchedule()"><span><b>仅 xbel 书签</b><small>只有书签与文件夹</small></span></label></div>
<details style="margin-top:14px;border:1px solid var(--border);border-radius:10px;padding:10px 14px">
<summary style="cursor:pointer;font-weight:650">邮箱配置 <span id="smtp_dot" style="color:#9ca3af">●</span></summary>
<p style="font-size:13px;color:var(--muted);line-height:1.7">周汇报含本周新增/删除、点击较多、先收着未分类；异常提醒含数量异常、备份失败等紧急情况。邮箱备份单独勾选，勾了才在周汇报邮件附书签备份。</p>
<div style="display:flex;gap:18px;flex-wrap:wrap;margin:10px 0;font-size:14px">
<label style="display:flex;gap:6px;align-items:center;margin:0"><input type="checkbox" id="mail_enabled" checked style="width:auto"> 邮箱周汇报/异常提醒（勾选才生效）</label>
<label style="display:flex;gap:6px;align-items:center;margin:0"><input type="checkbox" id="email_backup_enabled" style="width:auto" onchange="toggleNasForm()"> 邮箱备份（勾选才附备份）</label></div>
<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:0 14px">
<div><label>SMTP 服务器</label><input id="smtp_host" name="bm-smtp-host" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')" placeholder="如 smtp.qq.com"></div>
<div><label>端口</label><input id="smtp_port" name="bm-smtp-port" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')" type="number" placeholder="465"></div>
<div><label>账号（发件邮箱）</label><input id="smtp_user" name="bm-smtp-user" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')" placeholder="you@example.com"></div>
<div><label>授权码</label><input id="smtp_pw" name="bm-smtp-pw" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')" type="password" placeholder="已保存则留空不改"></div>
<div><label>收件邮箱</label><input id="smtp_to" name="bm-smtp-to" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')" placeholder="收通知的邮箱"></div>
<div><label style="display:flex;gap:8px;align-items:center;margin-top:34px"><input type="checkbox" id="smtp_ssl" checked style="width:auto"> SSL（465 端口选这个）</label></div></div>
<div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:14px">
<button class="primary" onclick="saveSmtp()">保存邮箱配置</button>
<button id="smtp_test_btn" onclick="testSmtp()">发送测试邮件</button>
<button id="weekly_now_btn" onclick="weeklyNow()">立即发一次周汇报</button>
<span id="smtp_state" class="cnt" style="margin-left:8px"></span></div></details>
<details style="margin-top:12px;border:1px solid var(--border);border-radius:10px;padding:10px 14px">
<summary style="cursor:pointer;font-weight:650">NAS 备份配置 <span id="nas_dot" style="color:#9ca3af">●</span></summary>
<p style="font-size:13px;color:var(--muted);line-height:1.7">按上面的备份周期把 Markway 书签数据传到自己的 NAS。</p>
<label style="display:flex;gap:6px;align-items:center;margin:10px 0"><input type="checkbox" id="nas_enabled" style="width:auto" onchange="toggleNasForm()"> NAS 备份（勾选才生效）</label>
<span id="both_backup_hint" style="display:none;color:#b45309;font-size:13px">⚠️ 两端都备份：邮箱附件和 NAS 各存一份，确认是否需要</span>
<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:0 14px">
<div style="grid-column:span 2"><label>NAS WebDAV 地址（备份目录，先在 NAS 上建好）</label><input id="nas_url" name="bm-nas-url" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')" placeholder="https://nas.example.com:5006/backup/markway/" oninput="toggleNasForm()"></div>
<div><label>NAS 账号（建议专用备份账号）</label><input id="nas_user" name="bm-nas-user" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')" placeholder="backup-user" oninput="toggleNasForm()"></div>
<div><label>NAS 密码</label><input id="nas_pw" name="bm-nas-pw" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')" type="password" placeholder="已保存则留空不改" oninput="toggleNasForm()"></div>
<div><label>保留份数（1–52）</label><input id="nas_retention" name="bm-nas-retention" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')" type="number" min="1" max="52" value="12"></div></div>
<div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:14px">
<button class="primary" onclick="saveNas()">保存 NAS 配置</button>
<button onclick="testNas()">测试连接</button>
<button id="nas_now_btn" onclick="nasBackupNow()">立即备份到 NAS</button>
<span id="nas_state" class="cnt" style="margin-left:8px"></span></div>
<p id="nas_http_warn" style="display:none;color:#dc2626;font-size:13px;margin:10px 0 0">⚠️ http 地址会明文传输密码和书签，只适合内网 / Tailscale 组网；公网请用 https。</p>
<p style="font-size:13px;color:var(--muted);line-height:1.6;margin:10px 0 0">按备份范围自动备份（全备整包或仅 xbel；都不含单独隔离保存的数据与密钥配置），明文存 NAS、靠账号权限保护。服务器要能访问到 NAS（公网入口或组网），先点「测试连接」确认。</p>
</details></div></div>
<div class="viewcard setwide"><h4>🩺 定期检测${helpBtn('定期检测','后端内置自动检测全部链接，只提示不自动挪删，并顺带复查没图标的站点。默认每周五 20:00，可改星期和时间；关掉则不自动检测，图标失败缓存 7 天后只在后台静默重试一次，页面先字母占位不等待。')}</h4>
<label class="cscheck"><input type="checkbox" id="cs_enabled" checked onchange="csToggle()"><span>开启定期检测</span></label>
<div class="csrow">
<label><select id="cs_weekday" aria-label="检测星期"><option value="0">周一</option><option value="1">周二</option><option value="2">周三</option><option value="3">周四</option><option value="4" selected>周五</option><option value="5">周六</option><option value="6">周日</option></select></label>
<label><input type="time" id="cs_time" aria-label="检测时间" value="20:00"></label>
<button class="primary" id="cs_save" onclick="saveCheckSchedule()">保存定期检测</button></div>
<p id="cs_state" style="font-size:13px;color:var(--muted);line-height:1.6;margin:10px 0 0">正在读取…</p></div>
<div class="viewcard setwide"><h4>🌐 双端检测令牌${helpBtn('双端检测令牌','这是可选项：不配置则手动双端不生效，定期检测照常。定期检测后端内置、默认周五 20:00 自动跑。令牌仅用于手动一键双端时触发 GitHub 国外复查，需要只给 bookmarks-link-check 仓库 Actions 权限的令牌。粘贴保存即可，令牌只存服务器、不回显，不要发到聊天里。')}</h4>
<p style="font-size:13px;color:var(--muted);line-height:1.6;margin:0 0 8px">可选项：不配置则手动双端不生效，定期检测照常。配了才能在检查页手动一键双端（服务器 + GitHub 国外）。</p><p id="ght_state" style="font-size:13.5px;color:var(--muted)">正在读取…</p>
<label>GitHub 令牌（粘贴后保存）</label><input id="ght_token" name="bm-ght-token" type="password" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')" placeholder="粘贴令牌，不要发到聊天">
<div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:12px">
<button class="primary" onclick="saveGithubToken()">保存令牌</button>
<button onclick="testGithubToken()">测试令牌可用性</button></div></div>
<div class="setgroup" id="set-sec-tools"><h3>🧩 工具与插件</h3><p>快速收藏等浏览器工具</p></div><div class="viewcard setwide"><h4><img src="data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAADAAAAAwCAYAAABXAvmHAAALCElEQVR42s2aeXBcxZ3HP7/ufjMa3UayrNsGfGDHS0zA4iYchQuMEwsIJqESKrDJUrtL4aRwarObIonjYqs2ZpccUEnInWBnUS3h2IIQk02KhLBcTljAli9ky7YsWRayLWk0mnmvu/ePNxJWJCsSMthdNf+8mXn9/R39/V0tHLtaWjSrVlkAnv7mBXhW4lwTztbgMIj3eBHeyzW8hyJCqS5EXgH1BCtWvzAGIyBjwD/29SUkk+uw7hoSxuA8OMdJWUpAaQhzFqU2kY3u4fo1m48VQkaBf/y+20kE3yEwCdIZwFsQwXs5KQKIePAeRFNUADkbEYX/yMo1D/GVrxjWro3kHfDrb6Oo8EcMDnmctwiGU2l5b1FKUZQS+gfv4Po1D9HSogUQ/vsbH0DzJ6xTRE4QFKfi8ji0eIyBXLiU5jV/VoDHRusJgoDI+VMWfOzwCusg0Bq4L3705PqloF/EORl1qE/l5b3HaBB3icKpj5FMKPBu+FTLKSjHKO0KjkRCsH6VAn8+zjLM7957vLdoUWg5+YIoEbQovHd470foKY+5SYHMwnnAC95TZBLMTBZhc4PYMAeAEfW+WkWIQQO4KIfNZahIFlJkEjGrei9YB1Cl8F4PS4qzzCksZcuVn+ah81ZwycxGcI4oN4h371hF3nNtW2wuA87RVFHL15dcxe8vXcWcwhJwNsYaLz2G6yPvmZks5LNzPshn53yQlw938vDeLTx6YCcH0odBBEwCIwrnPQ4/bW0rEax3uDAH3jGrqIzrZp/BjXXzOHdGNSltyEQRkR+7lxnvsDg8znuUKJpm1NA0o4avLbqEJzt38bO9W/hdzz6i3CCYAK2DmKC9n7QoMmxxwFqLtSFiElxc1cBNdQtYNmsOdalics6StiEZG2JEj2t5czytGBE85IF5yoMCbm1czK2Ni3ntaDcb922lpWM77f1vj7ZKXphxXQRB8tq2YRaA+qJyPlJzJjfUzWNJeRUJpRmIcvTkMqi8dSZyWzMZv4RhYRxKhCVlVSwpq+LLZ13EU11v8bO9W3j2UDthNraK0mbEksPAPeBsBDbCBEkuqz6dVXULuLKqkeqCIrLOko5CBsihRGFkcvHUTIWHR5gh7/vFJsHN9Qu5uX4hW/t6+MX+Vh7p2MbOvp78n+LXWx8BMKfkNJpr5tJcN5fFpTMxShiIwlHanmosNe+WLdQxVhGERaWVrFt0KV9acCG/PtjGz7u28+xLf8R5xyVNF7Fq5ulcPquRykSKIWcZiHL4/Lsmq+0TJsBEVinQhpW187l4xnx+0Ho/+JBlc9eyqFw4lM3+hbZPAPWeSA43orDOAp6fvvoMK8t/z00V/8sv//Q0GRSRsxhRJwz8CRVgOA1RouhIW460P8DCGZYzyy3S8X129A5RFOhpRo33WADrLCLCo6/9lhXFz4IWUEJz6e/49eu/pcAUEtno5AowfHCtc1hncd4CDvAYbegZ8nS3PcD5s3K4SHCRcG5VjqF9P6CtL0dVYRIjHsHhvMU6i3VuSoFwWodYABE1iu0ioCcDh9IZNmx+lhvKNsXatzEkr4Ubyn7D959/mluWLqMg0JxWmKIooUiIQ3BE3pGLIkJnp0SkZiqaF6B7oI/23oPsOZqm63A7A+k9RIO7MeEeil0HHy7YS1NNFh/GTQUAH8J5M7Mc6ryTVzc10q9ryZrZSKqRgqJGKsoaaCgtpHZGJVXFpUTeTVoIM5UDisD+vgE+3/JVvtj4X1xVElKhPZWVoANA538bjQ5HQlwuXVvXzbV0gwUXQc8Q9GYUu7sD1rXfyNqPr6O2VAgjj0ySqdRUaNJ7+FBtLd/+5H/wau4qFpZ5ZpUblNE4r7Chwobj5y0C2FCwocJ5hWhNVbnhrDLHC9nLWfuJe2lqqCUThVOiWTVVrrfOcU71LK6+YiN3bWumLxMhOlaxlrhpcLylxaPFgfeI9vRnIv6h9aMs/fBPaKqvpjeTQU0xKk+ZhbRSRM5xcV05ty7/KV9q+xhHhizKxBb6664IysDRIcc/vXUDH73mIa5oLKU3M4hR6v2JA0YprHMsrS7l9ut+zD27P053xuO1TEiFPs9IPRnPP+9exfXXfpeL6kroyQxhlH5/A9mwJc6pKua2FT/kW3uXofD4CV7pUSg89++9muXLHuTCmkLezmTfNfhpR2Kt4rKyvqSQ8gI9pl98vFWW1NQWF9CfC9+V20wogAesn1ylG+c+ws6eHmb6HaAZaX14IPKKyKuRd3kfU+0sdrKnt4eCIDhu9TYW0/iReowAJp9VChB5N+EGw2APHOmgNjg4sp31CtGCSThMwiFasF7loUBd0E330S60mGN6PeMB90TeoUUoD5KYcehVHQtGlKYz08+GfVsYtCFBPvW13mPH3Sh+1n1kN3XJAaxTaK3QSUdnv+dfty3m3taz6ez36KRDa4V1ivqCAQ4f3YPDjLzj2OXy+yWVoTKRInSWDfu20pkZQJQexXZmFBQResMsn3zpCc4oreTWhkV8qnExZxSVj0rkVN5Cw6nCkaM7aShU6MDRfQR+0XkmQzNW86uaevpsDpftomTbA9xSu4uqcmhIKQb62hhy8k66cUzNXRIk0CLs6D/Mox07aNm/nd39vXG4F+FYCcw4QwV0IkVb+ghfffM51u96heaaeXxmztlcXtk4UoFF3qGAjIPScCs+5fje9jnsSn6ayy+4nevmNtC55Td05wb5l3NW8587lnPv6w+z6ODPuaV6N6dF2ziStRQrCL0joTRlQYqsjfjDof1s3NfKU127SWcHQRtUkIzbnpPJhax3KG1QOiBtLRv2vM6GvVu4sKKOz8w+mxvrFlAWJGP36U/zzJ5uuuvv4pwPfY6/O+v0OPfxlsGcJRNasi7DNfNquPLML/PM9k9w75YHeaOjjQsGeqmuKEGh6B5K88uOHWzY28pLvZ1gIzAJdCKFn6BVIzx23w4SZh65cNwMKnaVuN/j852zhuLTuKV+IbfN/htqdIIX9x/givnzCfLAc3n/veO1TRwKB9lw3nIODA1gBEqSSQaiJM/veJOl9dUcFXi4/U0e7djJ/oHDoBRiEigEdzw29N4TGCGye0y+GvkrFBb/RAUJBGFfpo9/a32eb7RtprlmHp+ffx4BLu4Aicb7aJTGhgv+QAWIFRI+TUVNKV/c/iJPdbWRzQ2BNqO0bSdX3jiDkoMoWRAP1CaOQjEojyiDTgZkveOR9jd4pP0Nzq2o429nn81N9WdRmUi9kzoAhcpQmSjk4FCajZ2tbNzXyp/f7oy/DZLoRCrPPJOchop4lBJwBw3wMkpfBjk/2aZSzM8+dq+81jYf7mTz2/v52vYXuLl2AXfOPRcjCiPC1oFevr1rM090vkVX+igojSSSqBHKnOoY13u0BglfER6//3y0fwE7vRGTEkEQrIsgzJJKlVCsAyyewShkaCgNQQKtzISHcvIjJgNeLosBP75+E0WFVzOQiaY7Xo2HE0KU7w8NP9VKjzSKpz1uLUppBjPPsXLNFSqflX2BMLQYJXimNZYfDv8igojKfySfX027K+TQCqLIYxJ3I+IVLS2aj9z9f+Ryf0+qQOdrRzv9ke7ozwnomllEoCilyYZ3smL1Zlpu0rEL5cf2PPbvd5A0D2C0IZ0B4dS4auDRFKUgso5ceBfNax4cvmEw9rLHk+uXYhLrcO5qAhMPlk/aZQ8FWkEu8mj5H0J7DyvvfnHsZY+/FALgV9+6FOua8a4J52rwaBAP77U18nsIFqW7MOplPE+wfPVzYzAC/w+Y1E76C2usgAAAAABJRU5ErkJggg==" width="20" height="20" style="vertical-align:-4px;border-radius:5px" alt=""> 快速收藏插件「书途同归 · 先收着 v1.0.8」</h4>
<p style="font-size:13px;color:var(--muted);line-height:1.6">点工具栏蓝色下载图标把当前页收藏进「先收着」；装好后新建标签页直接打开管理网页、搜索框自动聚焦。浏览器限制不能网页一键安装，每个浏览器手动加载一次即可。</p>
<button onclick="openBookmarklet()" style="margin-bottom:8px">⚡ 快速收藏书签按钮（临时电脑用）</button>
<a href="/api/extension.crx"><button class="primary" type="button">⬇️ 下载插件（.crx 免解压）</button></a>
<a href="/api/extension.zip"><button type="button" style="margin-top:8px">⬇️ 下载插件包（zip 解压版）</button></a>
<details style="margin-top:10px"><summary style="cursor:pointer;font-size:13.5px">安装步骤（每个浏览器一次）</summary><p style="font-size:13px;color:var(--muted);line-height:1.8">方式一（免解压）：下载 .crx，打开扩展管理页（百分/Chrome：chrome://extensions，夸克：插件中心），把 .crx 文件拖进去松手，确认安装。Chrome/Edge 新版会拦截非商店 .crx，被拦截就用方式二。<br>
方式二（解压加载）：解压 zip 把文件夹放到不会删的位置，扩展管理页开启「开发者模式」→「加载已解压的扩展程序」→选该文件夹（Edge：edge://extensions；夸克在插件中心开开发者模式加载本地扩展）。<br>
装好后把图标固定到工具栏，点它输一次管理密码即可。</p></details></div>
<div class="setgroup" id="set-sec-guide"><h3>📖 使用说明</h3><p>常用操作与注意事项，点开看</p></div>
<div class="viewcard setwide"><div class="setbtns" style="margin-top:0">
<button onclick="openGuide('书签同步怎么用？',guideHtml('sync'))">书签同步怎么用？</button>
<button onclick="openGuide('失效待恢复 / 重复副本？',guideHtml('dead'))">失效待恢复 / 重复副本？</button>
${privateUnlocked?`<button onclick="openGuide('神秘星球与回收站？',guideHtml('planet'))">神秘星球与回收站？</button>`:''}
<button onclick="openGuide('粘贴添加怎么触发？',guideHtml('paste'))">粘贴添加怎么触发？</button>
<button onclick="openGuide('星标与正文存档？',guideHtml('star'))">星标与正文存档？</button>
<button onclick="openGuide('网站图标与缓存？',guideHtml('favicon'))">网站图标与缓存？</button>
<button onclick="openGuide('每日一言与英文学习？',guideHtml('daily'))">每日一言与英文学习？</button>
<button onclick="openGuide('手动双端检测与令牌？',guideHtml('dual'))">手动双端检测与令牌？</button>
<button onclick="openGuide('备用地址怎么用？',guideHtml('alt'))">备用地址怎么用？</button>
<button onclick="openGuide('快捷键与整理技巧',guideHtml('keys'))">快捷键与整理技巧</button>
</div></div><div class="setgroup" id="set-sec-about" style="text-align:center"><h3 style="justify-content:center">ℹ️ 关于</h3><p style="text-align:center;margin:6px 0;-webkit-user-select:none;user-select:none;-webkit-tap-highlight-color:transparent" onclick="planetTap()">书途同归 Markway __MARKWAY_VERSION__</p><p id="aboutBeian" style="text-align:center;margin:6px 0"></p><div id="beianEditor" style="display:none;margin-top:8px"><div style="display:flex;gap:6px;justify-content:center;margin-top:6px"><input id="set_icp_beian" name="bm-icp-beian" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')" value="${esc(icpBeian())}" placeholder="如 京ICP备12345678号-1" maxlength="40" style="width:220px" onkeydown="if(event.key==='Enter')setIcpBeian(this.value)"><button type="button" onclick="setIcpBeian(document.getElementById('set_icp_beian').value)">保存</button><button type="button" onclick="toggleBeianEdit(false)">取消</button></div></div></div></div><nav class="setnav">${[['account','账号与安全'],['display','偏好设置'],['data','数据与记录'],['tools','工具与插件'],['guide','使用说明'],['about','关于']].map(([k,t])=>`<button data-sec="${k}" onclick="setNavGo('${k}')">${t}</button>`).join('')}</nav></div>`;
initSetSpy();try{renderBeian()}catch(e){}
fetch('/api/meta').then(r=>r.json()).then(m=>{try{prefInit(m.prefs)}catch(e){}try{renderBeian()}catch(e){}}).catch(()=>{});
fetch('/api/session-info').then(r=>r.json()).then(d=>{const el=$('sess_info');if(!el)return;
const mins=Math.max(0,Math.round((d.remaining||0)/60));
el.textContent=d.trusted?`当前会话：信任此设备，约 ${Math.floor(mins/1440)} 天 ${Math.floor(mins%1440/60)} 小时后到期`:`当前会话：默认短会话，约 ${mins} 分钟无操作后失效（活动自动续期）`;
if(d.trusted)$('untrust_btn').style.display=''}).catch(()=>{});
loadScenes();loadSmtp();loadGithubToken();loadCheckSchedule();
}
function sceneSelCnt(){const n=document.querySelectorAll('.scene_folder_cb:checked').length;
const el=$('scene_sel_cnt');if(el)el.textContent=`（已选 ${n}）`}
async function loadScenes(){const el=$('scene_list');if(!el)return;
try{const r=await fetch('/api/scene-passwords');const d=await r.json();
if(!r.ok)throw new Error(d.error||'读取失败');
const rows=d.scenes||[];
el.innerHTML=rows.length?rows.map(x=>{const ts=(x.folder_titles&&x.folder_titles.length)?x.folder_titles:[x.folder_title].filter(Boolean);
return `<div class="scenerow"><span>👀 <b>${esc(x.name)}</b><br><span class="cnt">📁 ${esc(ts.join('、')||'（文件夹已不存在）')}</span></span>
<button class="danger" onclick="deleteScene('${x.id}','${esc(x.name)}')">删除</button></div>`}).join('')
:'<div class="cnt" style="padding:4px 0 2px">还没有场景密码，在下面新建。</div>'}catch(e){el.innerHTML='<span style="color:var(--danger)">已建场景读取失败：'+esc(String(e.message||e))+'</span>'}}
async function createScene(){const name=$('scene_name').value.trim(),pw=$('scene_pw').value,fids=[...document.querySelectorAll('.scene_folder_cb:checked')].map(x=>x.value);
if(!name){toast('请填场景名称',true);return}
if(pw.length<4){toast('场景密码至少 4 位',true);return}
if(!fids.length){toast('请至少勾选一个关联文件夹',true);return}
const r=await fetch('/api/scene-passwords',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({action:'create',name,password:pw,folder_ids:fids})});
const d=await r.json().catch(()=>({}));
if(r.ok){toast('场景密码已创建');renderSettings()}
else toast(d.error||'创建失败',true)}
async function deleteScene(id,name){if(!await confirmDlg(`删除场景密码「${name}」？用它登录的只读会话会立即失效。`,'删除','删除场景密码',true))return;
const r=await fetch('/api/scene-passwords',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({action:'delete',id})});
if(r.ok){toast('场景密码已删除');renderSettings()}else toast('删除失败',true)}
async function changeLoginPw(){
if($('set_newpw').value!==$('set_newpw2').value){toast('两次新密码不一致',true);return}
const r=await fetch('/api/change-password',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({old:$('set_oldpw').value,new:$('set_newpw').value})});
const d=await r.json().catch(()=>({}));
if(r.ok){toast('密码已修改');renderSettings()}
else toast(d.error||'修改失败',true)}
async function changePrivatePw(){
const r=await fetch('/api/private/change-password',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({old:$('set_pv_old').value,new:$('set_pv_new').value})});
const d=await r.json().catch(()=>({}));
if(r.ok){armPrivateTimer();toast('隐私密码已修改');renderSettings()}
else toast(d.error||'修改失败',true)}
async function untrust(){if(!await confirmDlg('撤销信任此设备？本设备改回 30 分钟会话。','撤销信任','撤销信任'))return;
await fetch('/api/session/untrust',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});
toast('已撤销信任，改回 30 分钟会话');renderSettings()}
async function logoutAll(){if(!await confirmDlg('退出所有设备登录？本设备也要重新登录。','退出所有设备','退出登录',true))return;
await fetch('/api/logout-all',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});
location.reload()}

// ===== 导入书签 HTML / JSON =====
function renderImport(){subEl().className=_subModal?'submodal-body':'';if(!_subModal)$('listinfo').textContent='导入书签';
subEl().innerHTML=`<div class="viewcard"><h4>📥 导入书签（HTML / JSON）</h4>
<p style="font-size:13px;color:var(--muted);line-height:1.7">选择浏览器导出的书签 HTML，或本工具导出的 JSON，先预览分类再决定怎么合并：
同名分类可合并、没有的分类可新建、也可映射到已有分类或整类跳过。重复链接自动跳过；
JSON 里的备注、星标、评分、收藏时间会一并带回。</p>
<input type="file" id="imp_file" accept=".html,.htm,.json,text/html,application/json">
<div id="imp_preview"></div></div>`;
$('imp_file').addEventListener('change',async e=>{
const f=e.target.files[0];if(!f)return;
window._impHtml=await f.text();
window._impFmt=/\.json$/i.test(f.name)||window._impHtml.trimStart().startsWith('{')||window._impHtml.trimStart().startsWith('[')?'json':'html';
const r=await fetch('/api/import/preview',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({content:window._impHtml,format:window._impFmt})});
const d=await r.json().catch(()=>({}));
if(!r.ok){$('imp_preview').innerHTML=`<p style="color:var(--danger)">${esc(d.error||'解析失败')}</p>`;return}
window._impData=d;
const folderOpts=noTrashFolders().map(x=>`<option value="${x.id}">${'　'.repeat(x.depth)}${esc(x.title)}</option>`).join('');
$('imp_preview').innerHTML=`<p style="font-size:14px">共 <b>${d.total}</b> 条，其中重复 <b>${d.duplicates}</b> 条将自动跳过。</p>
<table class="imptable"><tr><th>导入分类</th><th>条数</th><th>处理方式</th><th>映射到</th></tr>
${d.categories.map((c,i)=>`<tr><td><b>${esc(c.name)}</b>${c.exists?' <span class="badge b-recovered">已有同名</span>':''}
<div style="color:var(--muted);font-size:12px">${c.sample.map(esc).join('、')}</div></td>
<td>${c.count}</td>
<td><select id="imp_mode_${i}" onchange="$('imp_target_${i}').disabled=this.value!=='map'">
<option value="merge" ${c.exists?'selected':''}>合并到同名分类</option>
<option value="new" ${c.exists?'':'selected'}>新建分类</option>
<option value="map">映射到已有分类</option>
<option value="skip">整类跳过</option></select></td>
<td><select id="imp_target_${i}" disabled>${folderOpts}</select></td></tr>`).join('')}
${d.loose?`<tr><td><b>无分类散书签</b></td><td>${d.loose}</td>
<td><select id="imp_loose"><option value="root">放未分组（书签栏根目录）</option>
<option value="todo">放 📥 先收着</option><option value="skip">跳过</option></select></td><td></td></tr>`:''}
</table>
<button class="primary" style="margin-top:14px" onclick="confirmImport()">确认导入</button>`})}
async function confirmImport(){const d=window._impData;if(!d)return;
const mapping={};
d.categories.forEach((c,i)=>{mapping[c.name]={mode:$('imp_mode_'+i).value,
target_id:$('imp_target_'+i).value}});
const r=await fetch('/api/import/confirm',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({content:window._impHtml,format:window._impFmt,mapping,hash,
loose_mode:$('imp_loose')?$('imp_loose').value:'root'})});
const dd=await r.json().catch(()=>({}));
if(r.ok){toast(`导入完成：新增 ${dd.added} 条，跳过 ${dd.skipped} 条`);closeSubModal();await load();if(curFolder!=='settings')pick('all');else render()}
else toast(dd.error||'导入失败',true)}

// ===== 文件夹颜色/图标 =====
const FOLDER_COLORS=['#2563eb','#0891b2','#059669','#65a30d','#d97706','#dc2626','#db2777','#7c3aed','#4f46e5','#0f766e','#b45309','#64748b'];
const FOLDER_ICONS=['⭐','🔥','💼','🛠','📚','🎬','🎮','💰','🏠','✈️','❤️','📌','🧪','🖥','📱'];
function normalFolderSiblings(id){
const SPECIAL=['失效待恢复','重复副本','回收站'];
let found=null;
(function walk(nodes,parentId){
const folders=nodes.filter(n=>n.type==='folder');
const normal=parentId?folders:folders.filter(n=>!SPECIAL.includes(n.title));
if(normal.some(n=>String(n.id)===String(id)))
found={parentId:parentId||'',ids:normal.map(n=>String(n.id))};
folders.forEach(n=>walk(n.children,String(n.id)))})(tree,'');
return found}
async function moveFolder(id,delta){
const sib=normalFolderSiblings(id);if(!sib)return;
const i=sib.ids.indexOf(String(id)),j=i+delta;
if(i<0||j<0||j>=sib.ids.length)return;
const ids=[...sib.ids];[ids[i],ids[j]]=[ids[j],ids[i]];
if(await mutate('reorder_folders',{parent_id:sib.parentId||'root',ids}))
toast('文件夹顺序已保存（同步书签栏）')}
function folderCtx(ev,id){ev.preventDefault();ev.stopPropagation();if(sceneMode)return false;
const _sib=normalFolderSiblings(id),_i=_sib?_sib.ids.indexOf(String(id)):-1;
const m=$('ctxmenu');
m.innerHTML=`<div onclick="pick('${id}');hideCtx()">${folderSvg(true)}打开文件夹</div>
<div onclick="openAddFolder('${id}');hideCtx()">${folderSvg(false)}新建子文件夹</div>
<div onclick="openFolderStyle('${id}');hideCtx()">🎨 设置颜色/图标</div>
<div onclick="openRename('${id}');hideCtx()">✏️ 重命名</div>
${_i>0?`<div onclick="moveFolder('${id}',-1);hideCtx()">⬆ 上移一位</div>`:''}
${_sib&&_i>=0&&_i<_sib.ids.length-1?`<div onclick="moveFolder('${id}',1);hideCtx()">⬇ 下移一位</div>`:''}
<div onclick="checkFolder('${id}');hideCtx()">🩺 检测本组（含子文件夹）</div>
${privateUnlocked?`<div onclick="moveFolderToPrivate('${id}');hideCtx()">🪐 整组移入神秘星球</div>`:''}
<div class="danger" onclick="delFolder('${id}');hideCtx()">🗑 删除文件夹</div>`;
placeCtx(ev);return false}
function openFolderStyle(id){const f=findFolder(id);if(!f)return;
const cur=folderStyle(id);window._fstyle={color:cur.color||'',icon:cur.icon||''};
showDlg(`🎨 文件夹样式 · ${f.title}`,
`<label>颜色</label><div class="swatches" id="fs_colors">
<span data-c="" title="无颜色" style="background:var(--hover);border:2px dashed var(--border)"></span>
${FOLDER_COLORS.map(c=>`<span data-c="${c}" style="background:${c}"></span>`).join('')}</div>
<label>图标</label><div class="emojipick" id="fs_icons">
<span data-i="" title="默认（文件夹）">${folderSvg(false)}</span>
${FOLDER_ICONS.map(i=>`<span data-i="${i}">${i}</span>`).join('')}</div>
<label>或自定义 emoji</label><input id="fs_custom" name="bm-folder-emoji" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')" maxlength="4" placeholder="如 🚀">`,
async()=>{const icon=$('fs_custom').value.trim()||window._fstyle.icon;
const r=await fetch('/api/folder-style',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({id,color:window._fstyle.color,icon})});
if(r.ok){meta.folder_styles=meta.folder_styles||{};
if(window._fstyle.color||icon)meta.folder_styles[id]={color:window._fstyle.color,icon};
else delete meta.folder_styles[id];
toast('文件夹样式已保存');render();return true}
toast('保存失败',true);return false});
const paint=()=>{document.querySelectorAll('#fs_colors span').forEach(el=>
el.classList.toggle('on',el.dataset.c===window._fstyle.color));
document.querySelectorAll('#fs_icons span').forEach(el=>
el.classList.toggle('on',el.dataset.i===window._fstyle.icon))};
document.querySelectorAll('#fs_colors span').forEach(el=>el.onclick=()=>{
window._fstyle.color=el.dataset.c;paint()});
document.querySelectorAll('#fs_icons span').forEach(el=>el.onclick=()=>{
window._fstyle.icon=el.dataset.i;paint()});
paint()}


// ===== 首页/文件夹标签：改名/颜色/图标（存 meta.folder_styles，跨端）=====
function navCtx(ev,id){ev.preventDefault();ev.stopPropagation();if(sceneMode)return false;
const m=$('ctxmenu');
m.innerHTML=id==='__home__'
?`<div onclick="goHome();hideCtx()">${homeSvg(folderStyle('__home__').color)}打开${esc(folderStyle('__home__').title||'首页')}</div>
<div onclick="openNavStyle('__home__');hideCtx()">✏️ 改名 / 颜色 / 图标</div>`
:`<div onclick="openNavStyle('__folders__');hideCtx()">🎨 设置颜色</div>
<div onclick="openAddFolder();hideCtx()">${folderSvg(false)}新建文件夹</div>`;
placeCtx(ev);return false}
function openNavStyle(id){const isHome=id==='__home__';
const cur=folderStyle(id);window._fstyle={color:cur.color||'',icon:cur.icon||''};
showDlg(isHome?'✏️ 首页样式':'🎨 文件夹标签颜色',
`${isHome?`<label>名称（留空恢复「首页」）</label><input id="ns_title" name="bm-nav-title" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')" maxlength="20" value="${esc(cur.title||'')}" placeholder="首页">`:''}
<label>颜色</label><div class="swatches" id="fs_colors">
<span data-c="" title="默认颜色" style="background:var(--hover);border:2px dashed var(--border)"></span>
${FOLDER_COLORS.map(c=>`<span data-c="${c}" style="background:${c}"></span>`).join('')}</div>
${isHome?`<label>图标</label><div class="emojipick" id="fs_icons">
<span data-i="" title="默认（房子）">${homeSvg()}</span>
${FOLDER_ICONS.map(i=>`<span data-i="${i}">${i}</span>`).join('')}</div>
<label>或自定义 emoji</label><input id="fs_custom" name="bm-nav-emoji" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')" maxlength="4" placeholder="如 🚀">`:''}`,
async()=>{const icon=isHome?($('fs_custom').value.trim()||window._fstyle.icon):'';
const title=isHome?$('ns_title').value.trim():'';
const r=await fetch('/api/folder-style',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({id,color:window._fstyle.color,icon,title})});
if(r.ok){meta.folder_styles=meta.folder_styles||{};
if(window._fstyle.color||icon||title)meta.folder_styles[id]={color:window._fstyle.color,icon,title};
else delete meta.folder_styles[id];
toast('已保存');render();return true}
toast('保存失败',true);return false});
const paint=()=>{document.querySelectorAll('#fs_colors span').forEach(el=>
el.classList.toggle('on',el.dataset.c===window._fstyle.color));
document.querySelectorAll('#fs_icons span').forEach(el=>
el.classList.toggle('on',el.dataset.i===window._fstyle.icon))};
document.querySelectorAll('#fs_colors span').forEach(el=>el.onclick=()=>{
window._fstyle.color=el.dataset.c;paint()});
document.querySelectorAll('#fs_icons span').forEach(el=>el.onclick=()=>{
window._fstyle.icon=el.dataset.i;paint()});
paint()}

// ===== 批量栏自定义移动下拉 =====
function renderMoveMenu(){const menu=$('moveMenu');if(!menu)return;
const cur=$('moveTarget').value;
menu.innerHTML=pickableFolders().map(f=>`<div class="mvitem ${f.id===cur?'on':''}" style="padding-left:${10+f.depth*16}px" onclick="chooseMoveTarget('${f.id}')">${folderSvg(false)}<span>${esc(f.title.replace(/^📥 /,''))}</span></div>`).join('');
const sel=folders().find(f=>f.id===cur);
$('moveLabel').textContent='📁 移动到…'}
function chooseMoveTarget(id){$('moveTarget').value=id;hideMoveMenu();batchMove()}
function toggleMoveMenu(ev){ev.stopPropagation();const m0=$('moveMenu');if(m0.parentElement!==document.body)document.body.appendChild(m0);renderMoveMenu();const m=$('moveMenu'),b=$('moveBtn');const show=!m.classList.contains('show');m.classList.toggle('show',show);if(show){const r=b.getBoundingClientRect();m.style.left=Math.max(8,Math.min(r.left,innerWidth-288))+'px';m.style.bottom=(innerHeight-r.top+8)+'px'}}
function hideMoveMenu(){const m=$('moveMenu');if(m)m.classList.remove('show')}
document.addEventListener('click',e=>{if(!e.target.closest('.movewrap')&&!e.target.closest('#moveMenu'))hideMoveMenu()});addEventListener('resize',hideMoveMenu);

// ===== 侧边栏折叠后悬停左边缘预览，点箭头固定展开 =====
let _previewTimer=null,_previewHide=null;
function sidePreview(on){const side=$('side');
if(on&&Date.now()<(window._previewSuppress||0))return;
if(window.innerWidth<=700||!panelCollapsed){side.classList.remove('preview');return}
clearTimeout(on?_previewHide:_previewTimer);
if(on){_previewTimer=setTimeout(()=>{if(panelCollapsed&&Date.now()>=(window._previewSuppress||0))side.classList.add('preview')},140)}
else{_previewHide=setTimeout(()=>side.classList.remove('preview'),260)}}
(function(){const edge=$('edgeHover'),side=$('side'),btn=$('expandBtn');
if(!edge||!side)return;
edge.addEventListener('mouseenter',()=>sidePreview(true));
edge.addEventListener('mouseleave',()=>sidePreview(false));
side.addEventListener('mouseenter',()=>{if(panelCollapsed)sidePreview(true)});
side.addEventListener('mouseleave',()=>{if(panelCollapsed)sidePreview(false)});
if(btn){btn.addEventListener('mouseenter',()=>sidePreview(true));
btn.addEventListener('mouseleave',()=>sidePreview(false));
btn.addEventListener('click',()=>side.classList.remove('preview'))}})();

// ===== 批量打开 =====
async function batchOpen(){const items=allBookmarks().filter(b=>selected.has(b.id));
await openMany(items,'批量打开')}

// ===== 待看提醒 =====
async function setReminder(url,at){
const r=await fetch('/api/reminder',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({url,at})});
if(r.ok){meta.reminders=meta.reminders||{};
if(at)meta.reminders[url]={at};else delete meta.reminders[url];return true}
toast('提醒保存失败',true);return false}
async function applyReminderChoice(url,choice,dateStr){
if(!choice){if((meta.reminders||{})[url])await setReminder(url,null);return}
let at=0;
if(choice==='custom'){if(!dateStr)return;at=Math.floor(new Date(dateStr+'T09:00:00').getTime()/1000)}
else at=Math.floor(Date.now()/1000)+parseInt(choice)*86400;
await setReminder(url,at)}
function openReminder(id){const b=allBookmarks().find(x=>x.id===id);if(!b)return;
const cur=(meta.reminders||{})[b.url];
showDlg('⏰ 待看提醒',`<p style="font-size:14px"><b>${esc(b.title)}</b></p>
${cur?`<p style="font-size:13px;color:var(--muted)">当前提醒：${new Date(cur.at*1000).toLocaleString('zh-CN',{hour12:false})}</p>`:''}
<label>提醒时间</label><select id="rm_choice">
<option value="">不提醒（取消现有）</option><option value="1">明天</option>
<option value="3" selected>3 天后</option><option value="7">一周后</option>
<option value="custom">自定义日期…</option></select>
<input type="date" id="rm_date" style="display:none;margin-top:6px">`,
async()=>{await applyReminderChoice(b.url,$('rm_choice').value,$('rm_date').value);
toast($('rm_choice').value?'提醒已设置，到期打开网页会提示':'提醒已取消');render();return true});
$('rm_choice').addEventListener('change',e=>{
$('rm_date').style.display=e.target.value==='custom'?'block':'none'})}
function dueReminders(){const now=Date.now()/1000;
return Object.entries(meta.reminders||{}).filter(([,r])=>r.at<=now)
.map(([url,r])=>({url,at:r.at,b:allBookmarks().find(x=>x.url===url)}))}
async function reminderAction(kind){
const due=dueReminders();
if(kind==='view'){showDlg('⏰ 到期提醒',due.map(x=>
`<div style="margin:8px 0"><a href="${esc(x.url)}" target="_blank" rel="noopener" onclick="markOpened('${esc(x.url)}')">${esc(x.b?x.b.title:x.url)}</a>
<span style="color:var(--muted);font-size:12px"> ${x.b?esc(x.b.path||'未分组'):''}</span></div>`).join(''),
async()=>true);$('dlgOk').textContent='关闭';return}
if(kind==='dismiss'){sessionStorage.bm_rem_dismissed=String(Date.now());render();return}
for(const x of due){
if(kind==='snooze')await setReminder(x.url,Math.floor(Date.now()/1000)+3*86400);
else await setReminder(x.url,null)}
toast(kind==='snooze'?'已延后 3 天':'已标为已读');render()}

function openDupView(){setPanel('views');curFolder='all';$('statusFilter').value='dup';render()}
async function dismissDup(){const dg=dupUrls().size;meta.dup_known=dg;
await fetch('/api/dup-ack',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({count:dg})});
render()}
// ===== 搜索历史 =====
const PAL_ACTIONS=[
{icon:'🏠',title:'首页',sub:'智能聚合',keys:'home shouye',run:()=>goHome()},
{icon:'📚',title:'全部书签',sub:'分段卡片墙',keys:'all quanbu',run:()=>{homeMode=false;curFolder='all';clearSearchState();render()}},
{icon:'➕',title:'新增书签',sub:'粘贴链接自动抓标题 · Alt+N',keys:'add new xinzeng alt+n',run:()=>openAdd()},
{icon:'📁',title:'新建文件夹',sub:'',keys:'folder wenjianjia',run:()=>openAddFolder()},
{icon:'⭐',title:'星标收藏',sub:'',keys:'star xingbiao',run:()=>pick('starred')},
{icon:'🕐',title:'最近打开',sub:'',keys:'recent zuijin',run:()=>pick('recent_open')},
{icon:'🎲',title:'随机翻旧账',sub:'',keys:'random suiji',run:()=>pickRandom()},
{icon:'🔁',title:'重复链接',sub:'查重处理',keys:'dup chongfu',run:()=>setFilter('dup')},
{icon:'⚠️',title:'异常链接',sub:'失效/连不上/被拦截',keys:'bad yichang',run:()=>setFilter('bad')},
{icon:'🩺',title:'检查记录',sub:'链接定期检查',keys:'check jiancha',run:()=>pick('history')},
{icon:'📥',title:'导入书签',sub:'HTML / JSON',keys:'import daoru',run:()=>pick('import')},
{icon:'⚙️',title:'设置',sub:'密码/备份/导出/插件',keys:'settings shezhi',run:()=>pick('settings')}];
let palItems=[],palIdx=0;
function palMatch(text,q){if(!q)return true;const t=(text||'').toLowerCase();
return t.includes(q)||pinyinInitials(text||'').includes(q)}
function paletteData(q){q=(q||'').trim().toLowerCase();const out=[];
const acts=PAL_ACTIONS.filter(a=>palMatch(a.title+' '+a.keys,q));
if(acts.length)out.push({group:'功能',items:acts.map(a=>({icon:a.icon,title:a.title,sub:a.sub,run:a.run}))});
const fs=noTrashFolders().filter(f=>f.id!=='root'&&palMatch(f.title,q)).slice(0,q?6:0);
if(fs.length)out.push({group:'文件夹',items:fs.map(f=>({icon:'📁',title:f.title,sub:'文件夹',run:()=>pick(f.id)}))});
let bms=allBookmarks().filter(b=>!b.path.startsWith('回收站'));
bms=q?bms.filter(b=>matchQuery(b,q)).slice(0,12)
:[...bms].sort((a,b)=>(openInfo(b).count-openInfo(a).count)||(openInfo(b).last-openInfo(a).last)).slice(0,8);
if(bms.length)out.push({group:q?'书签':'最常打开',items:bms.map(b=>({icon:'🔖',title:b.title||b.url,sub:(b.path?b.path+' · ':'')+domainOf(b.url),
run:()=>{const _pa=altUrlsOf(noteOf(b));if(_pa.length)openSmart(b.url,_pa,()=>markOpened(b.url),altNetOf(noteOf(b)));else{markOpened(b.url);window.open(b.url,'_blank','noopener')}}}))});
return out}
function renderPalette(){const q=$('paletteInput').value;const groups=paletteData(q);
palItems=[];let h='';
for(const g of groups){h+=`<div class="pal-group">${g.group}</div>`;
for(const it of g.items){const i=palItems.length;palItems.push(it);
h+=`<div class="pal-item${i===palIdx?' on':''}" data-i="${i}" onmouseenter="palHover(${i})" onclick="palRun(${i})">
<span>${it.icon}</span><span class="pt">${esc(it.title)}</span><span class="ps">${esc(it.sub||'')}</span>${i===palIdx?'<span class="pk">Enter</span>':''}</div>`}}
$('paletteList').innerHTML=h||'<div class="pal-empty">没找到，换个词试试</div>';
const on=$('paletteList').querySelector('.pal-item.on');if(on)on.scrollIntoView({block:'nearest'})}
function palHover(i){if(i!==palIdx){palIdx=i;renderPalette()}}
function palRun(i){const it=palItems[i];if(!it)return;closePalette();it.run()}
function openPalette(){$('palette').classList.add('open');$('paletteInput').value='';palIdx=0;
renderPalette();setTimeout(()=>$('paletteInput').focus(),30)}
function closePalette(){$('palette').classList.remove('open')}
$('palette').addEventListener('mousedown',e=>{if(e.target.id==='palette')closePalette()});
$('paletteInput').addEventListener('input',()=>{palIdx=0;renderPalette()});
$('paletteInput').addEventListener('keydown',e=>{
if(e.key==='ArrowDown'){e.preventDefault();palIdx=Math.min(palIdx+1,palItems.length-1);renderPalette()}
else if(e.key==='ArrowUp'){e.preventDefault();palIdx=Math.max(palIdx-1,0);renderPalette()}
else if(e.key==='Enter'){e.preventDefault();palRun(palIdx)}
else if(e.key==='Escape'){e.preventDefault();closePalette()}});
function syncEngines(force){const r=routeOf($('q').value);const cur=r?r.prefix:'bm';
document.querySelectorAll('#engines button').forEach(b=>b.classList.toggle('on',b.dataset.eng===cur));
$('engines').classList.toggle('show',!!$('q').value.trim())}
document.querySelectorAll('#engines button').forEach(b=>b.addEventListener('mousedown',e=>{
e.preventDefault();const eng=b.dataset.eng;const r=routeOf($('q').value);
const query=(r?r.query:$('q').value.trim());
if(eng==='bm'){$('q').value=query;if(query){homeMode=false;curFolder='all'}render();$('q').focus()}
else if(query){window.open(ROUTES[eng](query),'_blank','noopener')}
else{$('q').value=eng+' ';render();$('q').focus()}
syncEngines()}));
$('q').addEventListener('focus',()=>syncEngines());
$('q').addEventListener('input',syncEngines);
$('q').addEventListener('blur',()=>setTimeout(syncEngines,220));
function syncInclDead(){const slot=$('inclTrashSlot');if(!slot)return;
if(!privateUnlocked){slot.innerHTML='';return}
slot.innerHTML=`<label id="inclDeadWrap" title="搜索默认含失效待恢复、不含回收站"><input type="checkbox" id="inclDead" ${localStorage.bm_search_include_trash==='1'?'checked':''} onchange="inclTrashChanged(this)"> 含回收站</label>`}
function inclTrashChanged(el){if(!privateUnlocked)return;
localStorage.bm_search_include_trash=el.checked?'1':'0';
syncEngines(true);render();
toast(el.checked?'搜索包含回收站':'搜索已排除回收站（含失效待恢复）')}
syncInclDead();
function searchHistory(){try{return JSON.parse(localStorage.bm_search_hist||'[]')}catch(e){return[]}}
function saveSearchHist(q){q=(q||'').trim();if(q.length<2)return;
if(/^https?:\/\//i.test(q)||/^www\./i.test(q)||/^[\w-]+(\.[\w-]+)+(\/\S*)?$/.test(q))return; // 粘贴的 URL 不进搜索历史
let h=searchHistory().filter(x=>x!==q);h.unshift(q);h=h.slice(0,10);
localStorage.bm_search_hist=JSON.stringify(h)}
function showSearchHist(){const q=$('q').value.trim();const el=$('searchHist');
let h=searchHistory();
if(q)h=h.filter(x=>x.toLowerCase().includes(q.toLowerCase())&&x!==q); // 有输入只露匹配的历史，不盖结果
if(!h.length){el.style.display='none';return}
el.innerHTML=h.map(x=>`<div onclick="useSearchHist(this.dataset.q)" data-q="${esc(x)}">
<span>🕐 ${esc(x)}</span><span class="sh-del" title="删除这条历史" onclick="event.stopPropagation();delSearchHist(this.parentNode.dataset.q)">✕</span></div>`).join('')
+(q?'':'<div style="color:var(--muted);font-size:12px" onclick="clearSearchHist()"><span>清除搜索历史</span></div>');
el.style.display='block'}
function delSearchHist(q){localStorage.bm_search_hist=JSON.stringify(searchHistory().filter(x=>x!==q));showSearchHist()}
function useSearchHist(q){$('q').value=q;$('searchHist').style.display='none';saveSearchHist(q);if(q.trim()&&!routeOf(q)){homeMode=false;curFolder='all'}render()}
function clearSearchHist(){localStorage.removeItem('bm_search_hist');
$('searchHist').style.display='none'}
$('q').addEventListener('focus',showSearchHist);
$('q').addEventListener('input',showSearchHist);
$('q').addEventListener('blur',()=>{saveSearchHist($('q').value);
setTimeout(()=>{if(document.activeElement!==$('q'))$('searchHist').style.display='none'},200)});
$('q').addEventListener('keydown',e=>{if(e.key==='Enter')searchEnter($('q').value)});


fetch('/api/private/status',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'})
.then(r=>r.json()).then(async st=>{privateUnlocked=!!st.unlocked;
if(privateUnlocked){armPrivateTimer();await refreshPrivateData();syncInclDead();render()}
else syncInclDead();pollCheck()}).catch(()=>{});
enhanceSelects();syncCustomSelects();
const _cselObs=new MutationObserver(()=>{_cselObs.disconnect();
try{enhanceSelects();syncCustomSelects()}finally{
_cselObs.observe(document.body,{childList:true,subtree:true,attributes:true,attributeFilter:['disabled','style']})}});
_cselObs.observe(document.body,{childList:true,subtree:true,attributes:true,attributeFilter:['disabled','style']});
try{const _view=new URLSearchParams(location.search).get('view'); // 软件页顶栏直达：/?view=home|bookmarks|settings
if(['settings','bookmarks','home','software'].includes(_view)){homeMode=_view==='home';curFolder=_view==='settings'?'settings':_view==='software'?'software':'all';history.replaceState(null,'',location.pathname)}
else{const _nav=performance.getEntriesByType('navigation')[0]; // 仅浏览器刷新恢复视图，全新打开桌面默认首页、手机默认书签列表
if(_nav&&_nav.type==='reload'){const _v=JSON.parse(sessionStorage.bm_view||'null');
if(_v&&_v.folder&&_v.folder!=='private'){homeMode=!!_v.home;curFolder=homeMode?'all':String(_v.folder)}}}}catch(e){}

/* ===== 手机端手势层（≤760px）：点按进详情（同软件页）、左滑星标/待看/删除、右滑打开、长按详情；桌面零影响 ===== */
(function(){
const st=document.createElement('style');st.textContent=`
.swipeacts{position:absolute;top:0;bottom:0;right:-150px;width:144px;display:flex;gap:6px;align-items:stretch;padding:4px 0;z-index:3}
.swipeacts button{flex:1 1 0;min-width:0;border:0;border-radius:10px;color:#fff;font-size:12.5px;font-weight:700;cursor:pointer;min-height:0;padding:2px 1px;white-space:nowrap;overflow:hidden;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:3px;line-height:1.15}.swipeacts .sa-ico{font-size:16px;line-height:1}
.swipeacts .sa-star{background:#d97706}.swipeacts .sa-later{background:#0891b2}.swipeacts .sa-del{background:#dc2626}
.item.swiping{transition:none!important;z-index:4}
.item.swipe-open{transition:transform .18s ease}
.swipehint{position:absolute;top:50%;transform:translateY(-50%);font-size:13px;font-weight:700;pointer-events:none;z-index:3;white-space:nowrap}
.recentfolders{display:flex;gap:6px;flex-wrap:wrap;margin:6px 0 2px}
.recentfolders button{border:1px solid var(--border);background:var(--hover);border-radius:99px;padding:5px 12px;font-size:13px;min-height:32px;cursor:pointer;color:var(--text)}
.recentfolders button.on{border-color:var(--accent);color:var(--accent);font-weight:700}
.recentfolders .rflabel{font-size:12px;color:var(--faint);align-self:center}`;
document.head.appendChild(st);
const isMobile=()=>window.innerWidth<=760;
let suppressClickUntil=0;
document.addEventListener('click',e=>{if(Date.now()<suppressClickUntil&&!e.target.closest('.swipeacts')){e.preventDefault();e.stopPropagation()}},true);
document.addEventListener('click',e=>{if(!isMobile()||sceneMode||curFolder==='private'||dlg.open)return;
const el=e.target.closest('.item[data-id]');if(!el)return;
if(e.target.closest('button,input,select,label,.acts,.swipeacts,.srcicon'))return;
e.preventDefault();e.stopPropagation();closeSwipe();openBmDetail(el.dataset.id)},true);
function closeSwipe(except){document.querySelectorAll('.item.swipe-open').forEach(el=>{if(el!==except){el.style.transform='';el.classList.remove('swipe-open');el.querySelector('.swipeacts')?.remove()}})}
async function swipeLater(id){const f=folders().find(x=>x.title==='待看');
if(!f){toast('还没有「待看」文件夹',true);return}
if(await mutate('move_bookmarks',{ids:[id],folder_id:f.id}))toast('已移入待看')}
function ensureActs(el,id){if(el.querySelector('.swipeacts'))return;
const b=allBookmarks().find(x=>String(x.id)===String(id));const starred=b&&noteOf(b).starred;
const d=document.createElement('div');d.className='swipeacts';
d.innerHTML=`<button type="button" class="sa-star"><span class="sa-ico">${starred?'☆':'⭐'}</span><span>${starred?'取消':'星标'}</span></button><button type="button" class="sa-later"><span class="sa-ico">⏰</span><span>待看</span></button><button type="button" class="sa-del"><span class="sa-ico">🗑</span><span>删除</span></button>`;
d.querySelector('.sa-star').onclick=e=>{e.stopPropagation();closeSwipe();toggleStar(id)};
d.querySelector('.sa-later').onclick=e=>{e.stopPropagation();closeSwipe();swipeLater(id)};
d.querySelector('.sa-del').onclick=e=>{e.stopPropagation();closeSwipe();delOne(id)};
el.appendChild(d)}
let sx=0,sy=0,cur=null,curId=null,dx=0,locked=null,longTimer=null,longFired=false;
document.addEventListener('touchstart',e=>{
if(!isMobile()||dlg.open)return;
const el=e.target.closest('.item[data-id]');if(!el)return;
if(e.target.closest('button,input,select,.swipeacts'))return;
cur=el;curId=el.dataset.id;sx=e.touches[0].clientX;sy=e.touches[0].clientY;dx=0;locked=null;longFired=false;
closeSwipe(el);
longTimer=setTimeout(()=>{if(cur&&Math.abs(dx)<8){longFired=true;suppressClickUntil=Date.now()+600;
try{navigator.vibrate&&navigator.vibrate(12)}catch(_){}
closeSwipe();openDetail(curId)}},550);
},{passive:true});
document.addEventListener('touchmove',e=>{
if(!cur||longFired)return;
const x=e.touches[0].clientX,y=e.touches[0].clientY,ddx=x-sx,ddy=y-sy;
if(!locked){if(Math.abs(ddx)>10&&Math.abs(ddx)>Math.abs(ddy)*1.4){locked='h';clearTimeout(longTimer)}
else if(Math.abs(ddy)>12){locked='v';clearTimeout(longTimer);cur=null;return}else return}
if(locked!=='h')return;
e.preventDefault();dx=ddx;
if(sceneMode&&dx<0)dx=0;
dx=Math.max(-156,Math.min(110,dx));
cur.classList.add('swiping');cur.classList.remove('swipe-open');
if(dx<-20)ensureActs(cur,curId);
cur.style.transform=`translateX(${dx}px)`;
let hint=cur.querySelector('.swipehint');
if(dx>24){if(!hint){hint=document.createElement('span');hint.className='swipehint';hint.textContent='↗ 打开';cur.appendChild(hint)}
hint.style.left='-64px';hint.style.color='var(--accent)';hint.style.opacity=Math.min(1,dx/80)}
else if(hint)hint.remove();
},{passive:false});
function endTouch(){
clearTimeout(longTimer);
if(!cur)return;const el=cur,id=curId;cur=null;
el.classList.remove('swiping');el.querySelector('.swipehint')?.remove();
if(longFired){el.style.transform='';return}
if(locked==='h'&&Math.abs(dx)>8)suppressClickUntil=Date.now()+450;
if(dx<=-64&&!sceneMode){el.classList.add('swipe-open');el.style.transform='translateX(-150px)';ensureActs(el,id)}
else if(dx>=84){el.style.transform='';const b=allBookmarks().find(x=>String(x.id)===String(id));
if(b){const _sa=altUrlsOf(noteOf(b));if(_sa.length)openSmart(b.url,_sa,()=>markOpened(b.url),altNetOf(noteOf(b)));else{markOpened(b.url);window.open(b.url,'_blank','noopener')}}}
else{el.classList.add('swipe-open');el.style.transform='';setTimeout(()=>{el.classList.remove('swipe-open');el.querySelector('.swipeacts')?.remove()},200)}
dx=0;locked=null}
document.addEventListener('touchend',endTouch,{passive:true});
document.addEventListener('touchcancel',endTouch,{passive:true});
document.addEventListener('touchstart',e=>{if(isMobile()&&!e.target.closest('.item'))closeSwipe()},{passive:true});
document.addEventListener('contextmenu',e=>{if(isMobile()&&e.target.closest('.item[data-id]'))e.preventDefault()},true);
/* 添加书签：最近文件夹推荐 */
function recentFolderIds(){try{const v=JSON.parse(localStorage.bm_recent_folders||'[]');return Array.isArray(v)?v:[]}catch(e){return[]}}
function recordRecentFolder(id){if(!id||id==='root')return;
const v=[String(id),...recentFolderIds().filter(x=>String(x)!==String(id))].slice(0,5);
localStorage.bm_recent_folders=JSON.stringify(v)}
const _openAdd=openAdd;
openAdd=function(preset){_openAdd(preset);
const sel=$('f_folder');if(!sel)return;
const rec=recentFolderIds().map(id=>folders().find(f=>String(f.id)===String(id)))
.filter(f=>f&&!SPECIAL_FOLDERS.some(t=>f.path.includes(t))).slice(0,4);
if(rec.length){const wrap=document.createElement('div');wrap.className='recentfolders';
wrap.innerHTML='<span class="rflabel">最近用过</span>'+rec.map(f=>
`<button type="button" data-fid="${esc(f.id)}" class="${String(sel.value)===String(f.id)?'on':''}">${esc(f.title.replace(/^📥 /,''))}</button>`).join('');
sel.after(wrap);
wrap.querySelectorAll('button').forEach(b=>b.onclick=()=>{sel.value=b.dataset.fid;if(sel._cselSync)sel._cselSync(true);
wrap.querySelectorAll('button').forEach(x=>x.classList.toggle('on',x===b))})}
const ok=$('dlgOk');if(ok){const prev=ok.onclick;ok.onclick=async()=>{recordRecentFolder(sel.value);if(prev)await prev()}}};
})();

load();
</script></body></html>"""

if os.environ.get('BM_SOFTWARE_ENABLED', '1').strip().lower() in ('0', 'false', 'off', 'no'):
    APP_PAGE = re.sub(r'<button[^>]*data-panel="software"[^>]*>.*?</button>', '', APP_PAGE, count=1)
    APP_PAGE = re.sub(r'<button[^>]*onclick="location\.href=\'/software\'"[^>]*>.*?</button>', '', APP_PAGE, count=1)
from markway.config import VERSION as _MW_VERSION
APP_PAGE = APP_PAGE.replace('__MARKWAY_VERSION__', 'v' + _MW_VERSION)
APP_ETAG = '"' + hashlib.sha256(APP_PAGE.encode()).hexdigest()[:32] + '"'

__all__ = ['LOGIN_PAGE', 'QUICK_ADD_PAGE', 'APP_PAGE', 'APP_ETAG']
