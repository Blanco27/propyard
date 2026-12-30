// What a list leaves behind: spots of a model don't follow into the next list, sizes are exact, and the page doesn't say that Claude writes while it isn't there
import {test,wait} from "./lib.mjs";import {join} from "node:path";import {writeFileSync} from "node:fs";
test("after","states",async T=>{const{pg,ok,click,has,until,shot}=T,W=join(T.dir,".asset-review/work");await has("list is there","Storage room");
 const spots=()=>pg.evaluate(()=>[...document.querySelectorAll(".pins button")].filter(b=>!b.hidden&&b.checkVisibility()).length);let n=0;
 await click('[data-act="select:treasure-chest"]');await wait(1200);await click('[data-act="pinning"]');for(const[x,y]of[[640,440],[700,480],[600,400]]){await pg.mouse.click(x,y);await wait(150);n=(await pg.$$("[data-note]")).length;if(n)break}ok("spot is set",n===1);await click('[data-act="pinning"]');await pg.type("#msg","Look here");await click(".act [type=submit]");await T.has("sent","Changes requested");await wait(800);
 await wait(900);n=await spots();ok("a model with a spot",n>0);
 await click("#blist");await wait(600);const sizes=await pg.$$eval(".cz",L=>L.map(e=>e.textContent));ok("sizes to the centimetre",sizes.length&&sizes.every(x=>x.split(" × ").every(v=>/^\d+\.\d{2,}/.test(v))),sizes[0]);await shot("list");
 await click('[data-act="start:quick"]');await until("the first question",()=>!!document.querySelector("#widea"));await wait(900);ok("no spot on the example",await spots()===0);await shot("new");
 const f=join(W,"claude.json"),there=on=>writeFileSync(f,JSON.stringify({t:on?Date.now()/1e3:1,until:on?Date.now()/1e3+300:1}));there(true);await wait(3500);
 await pg.type("#widea","Lamps");await click(".wgo");await until("writing",()=>/Claude is writing your list/.test(document.querySelector(".wbody h1")?.textContent||""));
 await shot("writing");there(false);
 await until("says that it waits",()=>/waiting for Claude/.test(document.querySelector(".wbody h1")?.textContent||"")&&/isn't running/.test(document.body.innerText)&&!document.querySelector(".wwait"),60000);await shot("waiting")});
