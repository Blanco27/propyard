// Claude learns the style from the user's models. Left a bar that never jumps, right every model as a tile that fills when it was read
import {S,now} from "./store.js";import {esc,icon} from "./ui.js";import {calm} from "./motion.js";
export const F={on:false,found:0,quick:24,how:"",data:null,only:false,kind:"match"};
const MAX=600,B={x:0,v:0,said:0,id:"",end:0,then:null};
let cv,cx,lab,tiles=[],VW=0,VH=0,dpr=1,scene="field",glideAt=null,raf=0,last=0,stamp="",byId=new Map();
const $=s=>document.querySelector(s);

// ---------- the tiles ----------
let load=0;const line=[],probe=document.createElement("canvas");
// The part of the picture that shows something, so that every model fits into its tile, wide ones too
function edges(im){const W=probe.width=160,H=probe.height=Math.max(1,Math.round(160*im.height/im.width)),g=probe.getContext("2d",{willReadFrequently:true});g.clearRect(0,0,W,H);g.drawImage(im,0,0,W,H);const d=g.getImageData(0,0,W,H).data;let l=W,r=-1,t=H,b=-1;for(let y=0;y<H;y++)for(let x=0;x<W;x++)if(d[(y*W+x)*4+3]>10){if(x<l)l=x;if(x>r)r=x;if(y<t)t=y;if(y>b)b=y}const k=im.width/W;if(r<0)return[0,0,im.width,im.height];l=Math.max(0,l-1);t=Math.max(0,t-1);return[l*k,t*k,Math.min(im.width-l*k,(r-l+2)*k),Math.min(im.height-t*k,(b-t+2)*k)]}
function pic(t){if(t.im||t.want)return;t.want=true;line.push(t);more()}
function more(){while(load<6&&line.length){const t=line.shift(),im=new Image;load++;const done=()=>{load--;more()};im.onload=()=>{const[x,y,w,h]=edges(im);t.im=[28,56,112,224].map(s=>{const c=document.createElement("canvas");c.width=c.height=s;const g=c.getContext("2d"),k=s*.84/Math.max(w,h);g.imageSmoothingQuality="high";g.drawImage(im,x,y,w,h,(s-w*k)/2,(s-h*k)/2,w*k,h*k);return c});done();wake()};im.onerror=()=>{t.want=false;done()};im.src=`/known/${t.id}/thumb.webp`}}
const area=()=>{const l=VW*.56+Math.max(20,VW*.02);return{l,t:88,w:VW-Math.max(28,VW*.03)-l,h:VH-88-Math.max(36,VH*.05)}};
function make(){const n=Math.min(MAX,F.found);if(tiles.length===n)return;tiles=Array.from({length:n},(_,i)=>({i,d:(i*7919%997)/997,x:0,y:0,w:0,a:0,f:0}));const q=Math.min(n,F.quick);for(let k=0;k<q;k++)tiles[Math.floor((k+(k*.618+.3)%1)*n/q)].q=true;stamp=""}
// Which model belongs to which tile is known as soon as Claude starts reading
function bind(){const d=F.data;if(!d||stamp===d.id)return;stamp=d.id;byId=new Map;for(const t of tiles)Object.assign(t,{id:null,ids:null,read:false,im:null,want:false});const M=d.models,all=d.full||M.length>=tiles.length,T=all?tiles:tiles.filter(t=>t.q);T.forEach((t,k)=>{t.id=M[Math.floor(k*M.length/T.length)];byId.set(t.id,t)});for(const t of tiles)t.off=!t.id}
const put=(L,x,y,cols,s)=>L.forEach((t,i)=>Object.assign(t,{tx:x+i%cols*s,ty:y+Math.floor(i/cols)*s,tw:s*.88}));
function fitCols(n,w,h,max=1e9,c=1){for(;c<n;c++){const s=Math.min(max,w/c);if(Math.ceil(n/c)*s<=h)break}return{c,s:Math.min(max,w/c)}}
const groups=()=>F.data?.kinds?.length>1?F.data.kinds.map(k=>({...k,t:k.models.map(m=>byId.get(m)).filter(Boolean)})):null;
let boxes=[];
function place(){if(!tiles.length)return;const a=area(),G=scene==="groups"&&groups();for(const t of tiles)t.ta=0;boxes=[];
 if(G){const rows=Math.ceil(G.length/2),cw=(a.w-36)/2,ch=(a.h-18*(rows-1))/rows,text=ch>=190,room=ch-(text?132:74),most=Math.max(...G.map(g=>g.t.length)),{c:c0,s}=fitCols(most,cw,Math.max(24,room),86),c=Math.max(c0,Math.floor(cw/s+.01));G.forEach((g,i)=>{const x=a.l+i%2*(cw+36),y=a.t+Math.floor(i/2)*(ch+18);put(g.t,x,y+34,c,s);g.t.forEach(t=>t.ta=1);boxes.push({x,y,w:cw,below:y+34+Math.ceil(g.t.length/c)*s+8,text,g})})}
 else if(scene==="few"){const L=tiles.filter(t=>F.data?t.id:t.q||tiles.length<=F.quick),{c,s}=fitCols(L.length,a.w,a.h-96,150,Math.min(L.length,Math.ceil(Math.sqrt(L.length*1.6))));const x=a.l+(a.w-c*s)/2,H=Math.ceil(L.length/c)*s,y=a.t+Math.max(0,(a.h-96-H)/2);put(L,x,y,c,s);L.forEach(t=>t.ta=1);boxes.push({x,y,w:c*s,below:y+H+10,text:true,one:true,g:F.data?.kinds?.[0]||{}})}
 else{const{c,s}=fitCols(tiles.length,a.w,a.h);put(tiles,a.l+(a.w-c*s)/2,a.t+(a.h-Math.ceil(tiles.length/c)*s)/2,c,s);for(const t of tiles)t.ta=(F.data?t.id:F.how==="full"||t.q&&F.how==="quick")?.95:.3}
 for(const t of tiles){if(!t.w){t.x=t.tx??a.l+a.w/2;t.y=t.ty??a.t+a.h/2;t.w=t.tw||8}}}
function to(next){if(scene===next)return;scene=next;for(const t of tiles)Object.assign(t,{sx:t.x,sy:t.y,sw:t.w});place();glideAt=calm()?null:performance.now();wake()}
function labels(){if(!lab)return;const h=boxes.map(({x,y,w,below,text,one,g})=>`${one?"":`<div class="wfl" style="left:${x}px;top:${y}px;width:${w}px"><b>${esc(g.name)}</b> ${g.models.length}</div>`}<div class="wfn ${g.rule?"on":""}" style="left:${x}px;top:${below}px;width:${w}px"><div>${(g.colors||[]).map(c=>`<i style="background:${esc(c)}"></i>`).join("")}</div>${text?`<p>${esc(g.rule||"")}</p>`:""}</div>`);
 // Same boxes stay and only change, so that a new rule fades in alone
 if(lab.children.length&&lab._n===h.length&&lab._s===scene){const tmp=document.createElement("div");tmp.innerHTML=h.join("");[...tmp.children].forEach((n,i)=>{const o=lab.children[i];o.style.cssText=n.style.cssText;if(n.classList.contains("on")&&!o.classList.contains("on")){o.innerHTML=n.innerHTML;o.offsetWidth;o.classList.add("on")}});return}
 lab.innerHTML=h.join("");lab._n=h.length;lab._s=scene;const L=[...lab.querySelectorAll(".wfl")];if(!calm())for(const e of L)e.animate([{opacity:0},{opacity:1}],{duration:420,delay:glideAt?850:0,fill:"backwards"})}
function paint(dt,t){const w=innerWidth,h=innerHeight,r=Math.min(2,devicePixelRatio||1);if(w!==VW||h!==VH||r!==dpr||cv.width!==Math.round(w*r)){VW=w;VH=h;dpr=r;cv.width=Math.round(w*r);cv.height=Math.round(h*r);place();for(const k of tiles)if(glideAt==null)Object.assign(k,{x:k.tx??k.x,y:k.ty??k.y,w:k.tw||k.w});labels()}
 cx.setTransform(dpr,0,0,dpr,0,0);cx.clearRect(0,0,VW,VH);let busy=glideAt!=null;const dark=S.dark,q=calm()?1:1-Math.exp(-dt*7),qf=calm()?1:1-Math.exp(-dt*5);
 for(const k of tiles){if(glideAt!=null&&k.ta){const p=Math.min(1,Math.max(0,(t-glideAt-k.d*420)/900)),e=p<.5?4*p*p*p:1-Math.pow(-2*p+2,3)/2;k.x=k.sx+(k.tx-k.sx)*e;k.y=k.sy+(k.ty-k.sy)*e;k.w=k.sw+(k.tw-k.sw)*e}else if(k.ta&&glideAt==null){k.x=k.tx;k.y=k.ty;k.w=k.tw}
  const full=k.im&&k.read?1:0,want=F.on?k.ta:0;k.a+=(want-k.a)*q;k.f+=(full-k.f)*qf;if(Math.abs(want-k.a)>.004||Math.abs(full-k.f)>.004)busy=true;if(k.a<.004)continue;
  cx.globalAlpha=k.a*((dark?.2:.62)+(dark?.75:.38)*k.f);cx.fillStyle="#fff";cx.beginPath();cx.roundRect(k.x,k.y,k.w,k.w,k.w*.2);cx.fill();if(k.f>.01){cx.globalAlpha=k.a*k.f;cx.drawImage(k.im.find(c=>c.width>=k.w*dpr)||k.im[3],k.x,k.y,k.w,k.w)}}
 if(glideAt!=null&&t-glideAt>1400)glideAt=null;return busy}

// ---------- the bar ----------
// Finished pieces count fully, the running one comes close to its end without reaching it: the bar never stands still, never jumps and never goes back
// Seconds, measured with 27 models. From words alone guide and list took 39 together. Looking takes longer the more pictures there are, 48 models on each
const T={each:.8,kind:7,guide:38,list:22},sortFor=n=>8+7*Math.ceil(n/48);
export const minutes=(n,quick,only)=>Math.max(only?1:2,Math.round((n*T.each+sortFor(n)+(n>quick?4:0)*T.kind+T.guide+(only?0:T.list))/60));
export const studying=()=>!!F.busy;
function plan(){const d=F.data,n=d?d.models.length:Math.min(F.found,F.how==="full"?1e9:F.quick),done=d?.read.length||0,each=done>5?Math.min(8,((d.step==="read"?d.t:d.since)-d.began)/done):T.each,kinds=d?.kinds.length>1?d.kinds.length:n>F.quick?4:1,ready=d?d.kinds.filter(k=>k.rule).length:0,sort=sortFor(n);
 const m=F.kind==="match",P=[m?n*Math.max(.15,each):0,m?sort+(kinds>1?kinds*T.kind:0):F.kind==="images"?8+12*n:0,m?T.guide:30,F.only?0:m?T.list:15],at=d?["read","compare","guide","list","done"].indexOf(d.step):0,gone=d?Math.max(0,now()-(d.ask?d.ask.t:Math.max(d.t||0,d.since))):Math.max(0,(performance.now()-F.since)/1000);
 let e=P.slice(0,at).reduce((s,x)=>s+x,0);const part=(len,k=.92)=>len*k*(1-Math.exp(-1.4*gone/Math.max(1,len)));
 if(at===0)e+=d?Math.min(P[0],done*each+part(each*3)):0;else if(at===1){const s=kinds>1&&d.kinds.length?sort+ready*T.kind:0;e+=s+part(kinds>1&&d.kinds.length?T.kind:sort)}else if(at<4)e+=part(P[at]);
 const all=P.reduce((s,x)=>s+x,0),run=Math.max(0,d?now()-d.began-(d.waited||0)-(d.ask?now()-d.ask.t:0):gone)/all;
 // Claude often reports several steps at once. Until then the time that has passed moves the bar, slower the closer it gets to the end
 const timed=run<.7?run:.7+.25*(1-Math.exp(-(run-.7)/.5));return{at,all,want:at===4||B.end?1:Math.min(.985,Math.max(e/all,timed)),late:at<4&&gone>2.5*[each*4+20,sort+30,T.guide+20,T.list+20][at]}}
const said=(m,late)=>late?"Taking a little longer":m>1?`About ${m} minutes left`:"Less than a minute left";
function bar(dt,t){const p=plan(),K=B.end?4.5:2.4,e=$(".wtrack i"),blind=F.kind==="match"&&!F.data&&!F.found&&!B.end,hold=S.down==="claude"||F.data?.ask||blind;if(!e)return;if(!hold||B.end)for(let i=0;i<2;i++){B.v+=(K*K*(p.want-B.x)-2*K*B.v)*dt/2;B.v=Math.max(0,B.v);B.x=Math.min(1,B.x+B.v*dt/2)}
 e.style.transform=`translateX(${(B.x-1)*100}%)`;const pc=Math.round(B.x*100);if(e._p!==pc){e._p=pc;e.parentElement.setAttribute("aria-valuenow",pc)}title();
 const m=Math.max(1,Math.ceil((1-B.x)*p.all/60-.15));if(!B.said||m<B.said||m>B.said*1.25+1)B.said=m;const l=$("#wleft"),s=blind?(B.said=0,""):hold&&!B.end?"Waiting for you":said(B.said,p.late&&!B.end);if(l&&l.textContent!==s)l.textContent=s;
 if(B.end&&(B.x>.997||t-B.end>2200)){const f=B.then;B.then=null;B.end=0;F.busy=false;f?.()}}
const title=()=>{const s=Math.floor(B.x*100)+" % Propyard";if(document.title!==s)document.title=s};

const HEAD={match:"Claude is studying your models",images:"Claude is studying your images",words:"Claude is writing your style guide"},first=()=>({match:0,images:1,words:2})[F.kind];
const steps=()=>{const end=["Writing the style guide",...(F.only?[]:["Suggesting your list"])];if(F.kind==="words")return end;if(F.kind==="images")return["Looking at your images",...end];const n=F.data?F.data.models.length:Math.min(F.found,F.how==="full"?1e9:F.quick);return[n?`Reading ${n} model${n===1?"":"s"}`:"Reading your models",n>F.quick?"Comparing them by kind":"Comparing them","Writing the style guide",...(F.only?[]:["Suggesting your list"])]};
const OK='<svg viewBox="0 0 20 20" aria-hidden="true"><circle cx="10" cy="10" r="7"/><path d="M4 10.5l4 4L16 6"/></svg>';
export const studyHtml=()=>`<h1>${HEAD[F.kind]}</h1><p class="wl">You can leave the page open and do something else.</p><div class="wask"></div><div class="wtrack" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-label="Learning your style"><i style="transform:translateX(${(B.x-1)*100}%)"></i></div><p class="wleft" id="wleft"></p><ol class="wtodo">${steps().map(s=>`<li>${OK}<span>${s}</span><em></em></li>`).join("")}</ol>`;
function list(){const L=document.querySelectorAll(".wbody>.wtodo li");if(!L.length)return;const d=F.data,o=first(),at=plan().at-o,k=d?.kinds.length>1?d.kinds:null,T=steps(),num=o?[o===1&&d?`${d.read.length} of ${d.models.length}`:"","","",""]:[d?`${d.read.length} of ${d.models.length}`:"",k?`${k.filter(x=>x.rule).length} of ${k.length}`:"","",""];
 L.forEach((l,i)=>{l.classList.toggle("done",i<at);l.classList.toggle("now",i===at);const s=l.children[1],e=l.children[2];if(s.textContent!==T[i])s.textContent=T[i];if(num[i]&&e.textContent!==num[i])e.textContent=num[i];e.classList.toggle("on",!!num[i]&&i<=at)})}

// ---------- outside ----------
function wake(){if(!raf&&cv?.isConnected){last=performance.now();raf=requestAnimationFrame(tick)}}
function tick(t){raf=0;if(!cv?.isConnected)return;const dt=Math.min(.05,(t-last)/1000);last=t;const busy=paint(dt,t);if(F.busy)bar(dt,t);if(busy||F.busy)raf=requestAnimationFrame(tick);else if(!F.on)cx.clearRect(0,0,VW,VH)}
export const fieldHtml='<canvas class="wfield" aria-hidden="true"></canvas><div class="wlab"></div>';
/** Shows or hides the tiles. how: which of them light up */
export function field(on,found=F.found,quick=F.quick,how=F.how){const c=$(".wfield");if(c!==cv){cv=c;cx=c?.getContext("2d");lab=$(".wlab");VW=0;for(const t of tiles)Object.assign(t,{a:0,w:0})}if(!cv)return;const same=F.on===on&&F.found===found&&F.how===how;Object.assign(F,{on,found,quick,how});cv.classList.toggle("on",on);lab.classList.toggle("on",on);if(same)return wake();if(on){make();if(!F.data&&scene!=="field"&&!few0())scene="field";if(few0())scene="few";if(VW){place();labels()}}wake()}
const few0=()=>F.found<=F.quick;
export function startStudy(){F.busy=true;F.since=performance.now();if(!F.data)Object.assign(B,{x:0,v:0,said:0,id:""});B.end=0;B.then=null;list();ask();wake()}
export function stopStudy(){F.busy=false;F.data=null;B.end=0;B.then=null;stamp="";if(tiles.length){for(const t of tiles)Object.assign(t,{id:null,read:false,off:false});if(F.on&&scene!=="field"&&!few0())to("field");place()}if(lab)lab.innerHTML="",lab._n=0;wake()}
export const refresh=()=>{list();ask();wake()};
/** Fills the bar to its end, then calls fn */
export function finishStudy(fn){if(document.hidden||calm()||!$(".wtrack")){F.busy=false;return fn()}B.end=performance.now();B.then=fn;document.querySelectorAll(".wtodo li").forEach(l=>{l.classList.add("done");l.classList.remove("now")});wake()}
export function news(d){if(!d||!F.busy||B.end)return;const fresh=B.id!==d.id,open=fresh&&!F.data;F.data=d;if(fresh&&F.kind!=="match")B.id=d.id;else if(fresh){B.id=d.id;if(F.found!==d.found)F.found=d.found;F.how=d.full?"full":"quick";make();if(few0())scene="few";place()}if(F.kind==="match")bind();for(const m of d.read){const t=byId.get(m);if(t&&!t.read){t.read=true;pic(t)}}
 if(open&&B.x<.01&&now()-d.began>5){B.x=plan().want;B.v=0}else if(fresh&&!open)Object.assign(B,{x:0,v:0,said:0});
 if(F.kind!=="match"){list();ask();if(document.hidden){B.x=Math.max(B.x,plan().want);title()}return wake()}
 const g=groups();if(g)to("groups");else if(d.step!=="read"&&!d.full)to("few");place();labels();list();ask();if(document.hidden){B.x=Math.max(B.x,plan().want);title()}wake()}
// Claude found two styles or no textures and needs a word from the user
function ask(){const e=$(".wbody>.wask");if(!e)return;const a=F.data?.ask,k=a?a.t:"";if(e._k===k)return;e._k=k;const h=e.offsetHeight;e.innerHTML=a?`<div class="wq"><b>${esc(a.text)}</b><div>${a.options.map(o=>`<button class="btn1" data-act="wanswer:${esc(encodeURIComponent(o))}">${esc(o)}</button>`).join("")}</div></div>`:"";grow(e,h)}
export function grow(e,from,ms=380){if(calm())return;const t=e.offsetHeight;if(Math.abs(t-from)<1)return;for(const a of e.getAnimations())a.cancel();e.animate([{height:from+"px",overflowX:"visible",overflowY:"clip"},{height:t+"px",overflowX:"visible",overflowY:"clip"}],{duration:ms,easing:"cubic-bezier(.4,0,.2,1)"})}
