// Shared materials: made with the real Blender, shown in the style guide
import {test,wait} from "./lib.mjs";import {join} from "node:path";import {mkdirSync,writeFileSync,appendFileSync} from "node:fs";
test("kit","states",async T=>{const{pg,ok,click,has,shot,until}=T,k=join(T.dir,".asset-review","kit");await has("list is there","Storage room");ok("nobody builds without it",/shared kit first/.test((await T.claude("brief","Storage")).err));ok("plan asks for it",/shared_kit/.test((await T.claude("plan")).out));await click("#bstyle");await wait(500);ok("no empty card",!await pg.$(".s-kit"));
mkdirSync(k,{recursive:true});writeFileSync(join(k,"parts.py"),`import kit
@kit.part("Oak", "boards, lids and beams", show=[{}, {"dark": True}])
def oak(dark=False): return kit.cel("Oak dark" if dark else "Oak", "#9a6638" if dark else "#c98f55", "#5e3a1c" if dark else "#8f5c30")
@kit.part("Iron", "bands and nails")
def iron(): return kit.paint("Iron", "#56606b", .45, .9)
@kit.part("Brass", "locks and rings")
def brass(): return kit.paint("Brass", "#c79a3c", .35, .9)
@kit.part("Rope", "handles, as an object")
def rope(): return kit.limb("Rope", [(0, 0, .02), (.2, 0, .1), (.4, 0, .02)], .02, kit.paint("Rope", "#b8935a"))
`);const r=await T.claude("kit");ok("Blender takes the pictures",!r.code,r.err+r.out);await until("four parts on the page",()=>document.querySelectorAll(".s-kit figure").length===4&&[...document.querySelectorAll(".s-kit img")].every(i=>{i.loading="eager";return i.complete&&i.naturalWidth}));
await pg.evaluate(()=>document.querySelector(".s-kit").scrollIntoView({block:"center"}));await wait(500);await shot("guide");ok("nothing cut off",await pg.evaluate(()=>[...document.querySelectorAll(".s-kit figure")].every(f=>f.scrollWidth<=f.clientWidth+1)));const b=await T.claude("brief","Storage");ok("agents get it",/parts\.oak\(dark=False\)/.test(b.out),b.err);
appendFileSync(join(k,"parts.py"),"\n# changed\n");ok("unchecked change stops the work",/changed but not checked/.test((await T.claude("brief","Storage")).err));await click("#bset");await wait(400);ok("can be switched off",await pg.$eval('[data-chk="kit"]',e=>e.checked));await click('[data-chk="kit"]');await wait(500);ok("then nobody asks for it",!(await T.claude("brief","Storage")).code)});
