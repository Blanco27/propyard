// A page that stayed open connects again, also as a tab in the background, and no second one is opened
import {test,wait} from "./lib.mjs";
test("reopen","states",async T=>{await T.has("list is there","Storage room");const other=await T.pg.browser().newPage();await other.bringToFront();T.srv.kill();await wait(3000);await T.serve("--open");await wait(4500);T.ok("the open page is recognised",T.said.includes("already open"),T.said);await T.pg.bringToFront();await T.until("it works again",()=>!/Propyard was closed/.test(document.body.innerText));T.errs=T.errs.filter(e=>!/ERR_/.test(e));
const r=await T.claude("serve","--open");T.ok("also when Propyard runs already",r.out.includes("already open"),r.out)});
