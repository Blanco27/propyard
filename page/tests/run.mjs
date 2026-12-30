// Runs the tests, each with its own browser and project. Usage: node tests/run.mjs [name ...]
import {spawn} from "node:child_process";import {readdirSync} from "node:fs";import {join} from "node:path";
// They measure single frames or how fast a page answers, and need the computer for themselves
const here=import.meta.dirname,ALONE=["choose","wave","reopen"],pick=process.argv.slice(2),all=readdirSync(here).filter(f=>f.endsWith(".mjs")).map(f=>f.slice(0,-4)).filter(n=>!["lib","run"].includes(n)),odd=pick.filter(n=>!all.includes(n));
if(odd.length){console.log("There is no test called "+odd.join(", "));process.exit(1)}
const todo=all.filter(n=>!pick.length||pick.includes(n)),bad=[];
const run=n=>new Promise(done=>{const p=spawn(process.execPath,[join(here,n+".mjs")]);let out="",late=false;p.stdout.on("data",d=>out+=d);p.stderr.on("data",d=>out+=d);const k=setTimeout(()=>{late=true;p.kill()},240000);
 p.on("close",c=>{clearTimeout(k);const ok=!c&&!late;console.log((ok?"ok   ":"FAIL ")+n);if(!ok)bad.push(n+"\n"+(late?"  took longer than 4 minutes\n":"")+out.split("\n").filter(l=>l&&!l.startsWith("ok ")).map(l=>"  "+l.slice(0,600)).join("\n"));done()})});
const crowd=todo.filter(n=>!ALONE.includes(n));await Promise.all(Array.from({length:4},async()=>{for(let n;n=crowd.shift();)await run(n)}));for(const n of todo.filter(n=>ALONE.includes(n)))await run(n);
console.log(`${todo.length-bad.length} of ${todo.length} passed`);if(bad.length){console.log("\n"+bad.join("\n"));process.exit(1)}
