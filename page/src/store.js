// What the page knows. Everything real comes from the server, S also holds what is only on screen.
window.FIG=+document.documentElement.dataset.figure;
export const STATUS={planned:"Planned",asking:"Claude has a question",building:"Building",checking:"Claude is checking",changes:"Reworking",review:"Your turn",failed:"Stopped",approved:"Approved",removed:"Removed",own:"Your model"};
export const ORDER=["asking","review","failed","checking","building","changes","planned","approved","removed"];
export const assets=[];
const BLANK={id:"",name:"",agent:"",desc:"",status:"planned",size:[1,1,1],clips:[],thread:[],fit:[],refs:[],progress:0};
export const S={sel:"",build:null,mode:"3d",shade:"tex",light:"studio",person:false,compare:null,spin:false,pinning:false,drafts:{},texts:{},skip:{},photo:1,shut:{},stamp:null,page:null,open:null,qs:"",rounds:{},ri:0,neighbors:false,side:"",refs:{},style:null,limits:null,known:[],mine:[],draft:null,elsewhere:[],parts:[],testIds:[],pause:{on:false,spans:[]},tests:true,fit:true,kit:true,classes:[],texture:2048,far:[],format:"both",level:0,clashes:[],missing:{},born:0,inked:true,toast:"",undo:null,down:"",waiting:0,ready:false,
 theme:"light",color:"#f4b93b",byStatus:true,hist:true,cards:true,max:3,agents:3,height:1.8,target:"",blender:"",keepOld:false,inside:true,look:{},list:null,lists:[],setup:null,found:{ok:null,text:""},isNew:false,project:"",claude:true};
const SETTINGS=["theme","color","byStatus","hist","cards","max","agents","height","target","blender","keepOld","look","tests","fit","kit","inside","format","classes","texture","far","triSmall","triMedium","triFigure"];
let subs=[];export const sub=f=>subs.push(f),emit=()=>subs.forEach(f=>f()),set=o=>{Object.assign(S,o);emit()};

// ---------- server ----------
const token=document.documentElement.dataset.token;
export async function call(path,body,head={}){let r;try{r=await fetch(path,{method:"POST",headers:{"X-Propyard":token,...head},body:body instanceof Blob?body:JSON.stringify(body)})}catch{gone(true);throw Error("Propyard was closed. Nothing was saved.")}
 const d=await r.json().catch(()=>({}));if(!r.ok)throw Error(d.error||"That didn't work. Reload the page and try again.");return d}
let home="",mark="",skew=0,typical=null,lost=false;
function gone(x){if(lost===x)return;lost=x;down();emit()}
export async function pull(wait){const r=await fetch("/api/state"+(wait?"?seen="+encodeURIComponent(mark):""));if(!r.ok)throw Error(r.status);const d=await r.json();if(home&&d.root!==home)throw Error("another project");home=d.root;take(d)}
// Browsers slow down timers of tabs in the background, but not those of a worker
const beat=new Worker("/beat.js"),breathe=()=>new Promise(r=>{beat.onmessage=()=>{beat.onmessage=null;r()}});
export async function listen(){for(;;){try{await pull(S.ready);gone(false)}catch{gone(true);await breathe()}}}
// Lists keep sizes as width, depth, height. On screen y is up.
const up=([w,d,h])=>[w,h,d];
function take(d){if(d.mark===mark&&S.ready){skew=d.now-Date.now()/1000;return}mark=d.mark;skew=d.now-Date.now()/1000;typical=d.typical;for(const k of SETTINGS)if(!(k in saving))S[k]=d.config[k];
 const old=S.list?.id,was=new Map(assets.map(a=>[a.id,a.status]));Object.assign(S,{list:d.list,lists:d.lists,setup:d.setup,found:d.blender,isNew:d.new,refs:d.refs||{},style:d.style,limits:d.limits,clashes:d.clashes||[],missing:d.missing||{},born:d.born||0,known:d.known||[],draft:d.draft||null,mine:d.mine||[],elsewhere:d.elsewhere||[],parts:d.parts||[],testIds:d.tests||[],pause:d.pause||{on:false,spans:[]},project:d.project,claude:d.claude,waiting:d.waiting||0});
 assets.splice(0,assets.length,...d.assets.map(a=>({...a,agent:a.group,size:up(a.size),ref:`${d.list.id}/${a.id}`,progress:0,clips:a.clips.map(c=>({...c,start:c.start,size:c.size?up(c.size):null}))})));
 if(isOwn(S.sel)){const a=assets.find(a=>a.origin&&keyOf(a)===S.sel);if(a)S.sel=a.id}
 if(old!==S.list?.id||!(isOwn(S.sel)?S.mine.some(m=>"own:"+m.id===S.sel):assets.some(a=>a.id===S.sel))){const f=assets.find(a=>a.status==="asking")||assets.find(a=>a.status==="review")||assets.find(a=>a.status!=="removed"&&a.clips.length)||assets[0];Object.assign(S,{sel:f?.id||"",build:null,compare:null})}
 if(S.ready&&old===S.list?.id)for(const a of assets){const b=was.get(a.id);if(b&&b!==a.status&&a.status==="review"&&a.id!==S.sel)toast(a.name+" is ready for you");if(b&&b!==a.status&&a.status==="asking")toast("Claude has a question about "+a.name);if(b&&b!==a.status&&a.status==="failed")toast(a.name+" stopped and needs your help")}
 S.ready=true;down();grow();emit()}
function down(){const open=assets.some(a=>["planned","building","changes","checking"].includes(a.status))||S.waiting>0||S.setup?.want&&!S.setup.ready;S.down=lost?"page":!S.claude&&open?"claude":S.found?.ok===false&&assets.some(a=>["planned","building","changes"].includes(a.status))?"blender":""}
export const now=()=>Date.now()/1000+skew;

// ---------- progress ----------
// The steps are facts, the time inside a step is a guess from earlier assets. It slows down instead of being full too early.
const PART=["write","build","photo"],inside=(t,T)=>{const x=t/Math.max(1,T);return x<.8?x:.8+.17*(1-Math.exp(-(x-.8)/.35))};
export function guess(a,t=now()){if(!typical||!["building","changes","checking"].includes(a.status)||!a.step)return null;const T=typical[a.kind]||typical.new,el=Math.max(0,t-a.since-S.pause.spans.reduce((s,[x,y])=>s+Math.max(0,(y??t)-Math.max(x,a.since)),0));
 if(a.status==="checking")return{p:100*inside(el,T.check),left:T.check-el,late:el>T.check*1.5};
 const c=a.clips.at(-1);if(!c||c.type!=="build")return null;if(c.end!=null&&a.step!=="photo")return{p:100,left:0,look:true};const st=a.step==="test"?"write":a.step,i=PART.indexOf(st),all=PART.reduce((s,k)=>s+T[k],0),before=PART.slice(0,i).reduce((s,k)=>s+T[k],0);
 return{p:100*(before+T[st]*inside(el,T[st]))/all,left:Math.max(T[st]-el,T[st]*.1)+PART.slice(i+1).reduce((s,k)=>s+T[k],0),late:el>T[st]*2}}
export const left=g=>g.late?"taking longer than usual":g.left<50?"less than a minute left":`about ${Math.max(1,Math.round(g.left/60))} min left`;
function grow(){let any=false;for(const a of assets){const g=guess(a);a.guess=g;a.progress=g?g.p:0;any||=!!g}return any}
export const swap=async on=>{set({swapping:true});const ok=await decide(on?"replace":"put_original_back");set({swapping:false});if(ok)toast(on?`Original replaced. ${byId(S.sel).name} is in ${byId(S.sel).agent} now`:"Your original is back in its place")};
export function tick(){if(!S.down&&!S.pause.on&&grow())emit()}
export const halted=()=>!!S.down||S.pause.on,canPause=()=>S.pause.on||assets.some(a=>["planned","building","changes","checking"].includes(a.status));
export async function pause(on){try{await call("/api/pause",{on});await pull();toast(on?"Paused. What Blender is doing right now still finishes":S.down==="claude"?"Claude goes on when it's back":"Claude goes on")}catch(e){toast(e.message)}}

// ---------- reading ----------
export const isOwn=id=>id.startsWith("own:"),keyOf=a=>a.origin?"own:"+a.origin.known:a.id;
export const own=()=>S.mine.map(m=>m._a??={...BLANK,id:"own:"+m.id,name:m.name,agent:"Your models",status:"own",failed:m.failed,origin:{known:m.id,file:m.file,bytes:m.bytes,state:m.state,t:m.t,loses:m.loses},size:m.size?up(m.size):[1,1,1],ref:`known/${m.id}@${m.t||0}`,clips:[{type:"build",n:1,own:true,start:0,end:m.size?m.t||1:null,tris:m.tris,size:m.size?up(m.size):null,photos:1}]});
// yours: still a model of the user. Once the original is replaced it is an asset like the others, in its group
export const yours=a=>a.status==="own"||!!a.origin&&!a.origin.replaced,settled=a=>a.status==="own"||yours(a)&&a.status==="approved",models=()=>[...own(),...assets.filter(settled)].sort((x,y)=>x.name.localeCompare(y.name));
export const byId=id=>(isOwn(id)?own():assets).find(a=>a.id===id)||BLANK;
export const builds=a=>a.clips.filter(c=>c.type==="build"&&c.end!=null),curBuild=a=>{const b=builds(a);return S.sel===a.id&&S.build!=null&&b[S.build]?b[S.build]:b.at(-1)};
export const refOf=(a,b)=>b?a.status==="own"?a.ref:a.ref+"/"+b.n:null;
export const canApprove=a=>a.status==="review",unchecked=a=>["building","checking","changes"].includes(a.status),count=s=>assets.filter(a=>a.status===s).length,total=()=>assets.length-count("removed");
export const allDone=()=>assets.some(a=>a.status==="approved")&&assets.every(a=>["approved","removed"].includes(a.status));
export const drafts=()=>S.drafts[S.sel]??=[],sentPins=a=>a.thread.flatMap(t=>t.pins||[]);
export const clock=t=>{const d=new Date(t*1000);return d.toDateString()===new Date().toDateString()?d.toLocaleTimeString("en-GB",{hour:"2-digit",minute:"2-digit"}):d.toLocaleDateString("en-GB",{day:"numeric",month:"short"})};
export const label=c=>c.own?"Original":c.type==="build"?"Build "+c.n:c.type==="more"?`Up to ${c.left} more`:c.type==="photos"?"Photos":c.type==="check"?"Claude's check":c.verdict==="approved"?"You approved":c.verdict==="changes"?"You asked for changes":c.verdict==="restart"?"You started over":"Your review";
// Steps in rounds. A round ends when you ask for changes.
export function steps(a){let r=1,n=0;const L=[];for(const c of a.clips){L.push({...c,ref:c,round:r,state:c.end==null?"now":"done",bad:a.status==="failed"&&c.end==null});if(c.type==="build")n++;if(c.type==="you"&&["changes","restart"].includes(c.verdict)){r++;n=0}}
 if(a.status==="own")return L;/* nobody waits for a removed asset */if(a.status==="removed")return L.filter(c=>c.state!=="now");const l=L.at(-1),next=x=>L.push({state:"next",round:r,...x}),waiting=a.status==="planned"||l?.type==="you"&&l.end!=null&&a.status!=="approved";if(waiting)next({type:"build",n:builds(a).length+1});
 if(a.status==="asking")return L;if(waiting||l?.type==="build"||l?.type==="check"&&l.ok===false){const more=S.max-Math.max(1,n);if(more>0)next({type:"more",left:more});next({type:"photos"});next({type:"check"})}if(!["approved","review"].includes(a.status))next({type:"you"});return L}

// ---------- doing ----------
let tt;export function toast(t,undo=null){S.toast=t;S.undo=undo;clearTimeout(tt);tt=setTimeout(()=>{S.toast="";S.undo=null;emit()},undo?7000:4200);emit()}
// The chosen tab stays, whatever the next asset has to show there
export function select(id){Object.assign(S,{build:null,compare:null,sel:id,page:null,ri:0,pinning:false,neighbors:false,side:""});const m=S.mine.find(m=>"own:"+m.id===id);if(m&&!m.size){reading.set(id,performance.now());delete m.failed;m._a=null}if(m||byId(id).origin)call("/api/open-model",{model:m?m.id:"asset:"+id}).then(()=>pull()).catch(e=>toast(e.message));emit()}
const reading=new Map;export const readFor=id=>performance.now()-(reading.get(id)??performance.now());
export function addSpot(p){const n=Math.max(0,...sentPins(byId(S.sel)).map(x=>x.n),...drafts().map(x=>x.n))+1;drafts().push({...p,n,note:""});emit();return n}
export function removeSpot(n){const base=Math.max(0,...sentPins(byId(S.sel)).map(x=>x.n));S.drafts[S.sel]=drafts().filter(p=>p.n!==n).map((p,i)=>({...p,n:base+i+1}));emit()}
let sending=false;
async function decide(type,more={},then){if(sending)return false;sending=true;const id=S.sel;try{await call("/api/event",{type,asset:id,...more});then?.();await pull();return true}catch(e){toast(e.message);return false}finally{sending=false}}
export const said=t=>S.down==="claude"?"Saved. Claude reads it when it's back":t,nextReview=a=>{const L=assets.filter(x=>x.status==="review"),i=assets.indexOf(a);return L.find(x=>assets.indexOf(x)>i)||L[0]};
let stampNo=0;
export async function approve(){const a=byId(S.sel);if(!canApprove(a)||!await decide("approve",{build:builds(a).at(-1).n}))return;const mine=++stampNo;S.build=null;S.stamp=a.id;toast(a.name+" approved",a.id);
 setTimeout(()=>{if(S.stamp!==a.id||stampNo!==mine)return;S.stamp=null;if(byId(a.id).origin)return emit();const n=nextReview(byId(a.id));if(allDone()&&S.sel===a.id&&!S.page)set({from:null,page:"done",compare:null,person:false,mode:"3d"});else if(n&&S.sel===a.id&&!S.page)select(n.id);else emit()},1900)}
export async function undoApprove(id){S.stamp=null;S.sel=id;if(await decide("undo")){select(id);toast(`Approval of ${byId(id).name} taken back`)}}
// Text and spots stay in the form until the server has them
async function withText(type,text,done){const id=S.sel,pins=drafts().map(p=>({...p,note:p.note.trim()}));if(!await decide(type,{text:text.trim(),pins}))return false;S.drafts[id]=[];S.texts[id]="";Object.assign(S,{pinning:false,build:null,compare:null});toast(done);return true}
export const send=(kind,text)=>{const a=byId(S.sel);return a.status==="asking"?withText("decided",text,said("Answer sent")):kind==="question"?withText("question",text,said("Question sent")):["review","approved","own"].includes(a.status)?withText("change",text,said("Changes requested for "+a.name)):withText("note",text,said("Note sent. The agent reads it before the next build"))};
// What Claude left open goes back as a change, without having to write it down again
export const openPoints=a=>a.points?.length?a.points.filter((_,i)=>!S.skip[a.id+":"+a.clips.length+":"+i]):a.open&&!a.done?[a.open]:[];
export const fixOpen=text=>{const a=byId(S.sel),L=openPoints(a),keep=(a.points||[]).filter(x=>!L.includes(x)),li=l=>l.map(x=>"- "+x).join("\n");return withText("change","Fix what is still open:\n"+li(L)+(keep.length?"\n\nKeep as it is:\n"+li(keep):"")+(text.trim()?"\n\n"+text.trim():""),said("Claude works on what is still open"))};
// Approved before the style guide moved on
export const isOld=a=>a.old?.length>0,oldOnes=()=>assets.filter(isOld);
export const restyle=()=>{const a=byId(S.sel);return withText("change","Bring it in line with the current style guide. New since this build:\n"+a.old.map(x=>"- "+x).join("\n"),said(a.name+" gets the new style"))};
export const keepStyle=async()=>{const n=byId(S.sel).name;if(await decide("keep_style"))toast(n+" stays as it is")};
export const startOver=text=>withText("restart",text,said("Starting over with "+byId(S.sel).name));
export const retry=text=>withText("retry",text,said("Claude tries again"));
export const useLast=async()=>{if(await decide("use_last"))toast(said("Claude checks the last build as it is"))};
export const removeAsset=async()=>{const a=byId(S.sel);if(a.origin){if(await decide("remove"))select("own:"+a.id),toast("Back to your original. The change is dropped");return}const n=a.status==="review"&&nextReview(a);const on=n&&n.id!==a.id&&n.id;/* the next one is there at once, nobody sees the removed one in between */if(await decide("remove",{},()=>{if(on)Object.assign(S,{build:null,compare:null,sel:on,ri:0,pinning:false,neighbors:false,side:""})})){toast(a.name+" removed. You can put it back from the group Removed")}};
export const putBack=async()=>{if(await decide("put_back"))toast(byId(S.sel).name+" is back on the list")};
// Settings: on screen at once, on disk a moment later
const saving={};
export async function keep(o){Object.assign(S,o);Object.assign(saving,o);emit();try{const r=await call("/api/settings",o);if("blender"in o)S.found=r;return""}catch(e){return e.message}finally{for(const k in o)delete saving[k];pull().catch(()=>{})}}

// ---------- images, style, neighbours ----------
export const refsOf=a=>a.refs.filter(n=>S.refs[n]),curRef=a=>{const L=refsOf(a);return L[Math.min(S.ri,L.length-1)]};
export async function upload(files,to,use=""){const out=[];for(const f of files){if(!/^image\/(png|jpeg|webp)$/.test(f.type)){toast(f.name+" isn't a PNG, JPG or WebP image");continue}try{out.push((await call("/api/refs",f,{"X-Name":encodeURIComponent(f.name),"X-For":encodeURIComponent(to),"X-Use":use})).name)}catch(e){toast(e.message)}}await pull().catch(()=>{});return out}
// Saves one change and says "" or what went wrong
export async function put_(path,o){try{await call(path,o);await pull();return""}catch(e){return e.message}}
// What stands next to an asset: what Claude compared it with, otherwise finished ones of its group
export function neighbors(a){const at=id=>{if(id.startsWith("known:")){const k=S.known.find(k=>k.id===id.slice(6));return k&&{ref:"known/"+k.id,name:k.name}}const x=byId(id),b=builds(x).at(-1);return b&&{ref:refOf(x,b),name:x.name,id}};
 const ids=[...new Set(a.fit.map(f=>f.with))],ok=assets.filter(x=>x.status==="approved"&&x.id!==a.id);if(!ids.length)ids.push(...ok.filter(x=>x.group===a.group).map(x=>x.id),...ok.filter(x=>x.group!==a.group).map(x=>x.id),...S.known.map(k=>"known:"+k.id));return ids.map(at).filter(Boolean).slice(0,2)}
export const nameOf=id=>id.startsWith("known:")?S.known.find(k=>k.id===id.slice(6))?.name||id.slice(6):byId(id).name||id;
