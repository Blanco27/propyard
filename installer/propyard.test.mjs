// A stand-in for claude, python and blender on an otherwise empty PATH: nothing on this computer is touched.
import { test } from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { chmodSync, existsSync, mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const WIN = process.platform === "win32", tool = join(dirname(fileURLToPath(import.meta.url)), "propyard.mjs");
function world({ claude = "2.1 (Claude Code)", python = "Python 3.12.1", blender = "Blender 5.3.0", fail = "" } = {}) {
  const dir = mkdtempSync(join(tmpdir(), "propyard-")), log = join(dir, "log.txt");
  const put = (name, text) => {
    if (!text) return;
    writeFileSync(join(dir, name + ".mjs"), `import{appendFileSync}from"node:fs";const a=process.argv.slice(2).join(" ");if(a==="--version")console.log(${JSON.stringify(text)});else{appendFileSync(${JSON.stringify(log)},a+"\\n");if(${JSON.stringify(fail)}&&a.includes(${JSON.stringify(fail)}))process.exit(1)}`);
    const f = join(dir, name + (WIN ? ".cmd" : "")); writeFileSync(f, WIN ? `@"${process.execPath}" "%~dp0${name}.mjs" %*\r\n` : `#!/bin/sh\nexec "${process.execPath}" "${join(dir, name + ".mjs")}" "$@"\n`); chmodSync(f, 0o755);
  };
  put("claude", claude); put("python", python); put("blender", blender);
  const env = { PATH: dir + (WIN ? ";" + join(process.env.SystemRoot, "System32") : ":/bin"), SystemRoot: process.env.SystemRoot, ComSpec: process.env.ComSpec, PATHEXT: process.env.PATHEXT, ProgramFiles: dir, LOCALAPPDATA: dir, "ProgramFiles(x86)": dir, HOME: dir, USERPROFILE: dir };
  return (...args) => { const r = spawnSync(process.execPath, [tool, ...args], { env, encoding: "utf8", input: "" }); return { code: r.status, out: r.stdout + r.stderr, ran: existsSync(log) ? readFileSync(log, "utf8").trim().split("\n") : [] }; };
}

test("installs with two commands", () => { const r = world()("--yes"); assert.equal(r.code, 0, r.out); assert.deepEqual(r.ran, ["plugin marketplace add Blanco27/propyard", "plugin install propyard@propyard"]); assert.match(r.out, /Python 3\.12[\s\S]*Blender 5\.3[\s\S]*\/propyard:open/); });
test("changes nothing without a yes", () => { const r = world()(); assert.equal(r.code, 1); assert.deepEqual(r.ran, []); assert.match(r.out, /--yes/); });
test("stops without Claude Code", () => { const r = world({ claude: "" })("--yes"); assert.equal(r.code, 1); assert.deepEqual(r.ran, []); assert.match(r.out, /claude\.com\/claude-code/); });
test("names what is missing or too old, installs anyway", () => { const r = world({ python: "Python 3.8.2", blender: "" })("--yes"); assert.equal(r.code, 0, r.out); assert.match(r.out, /Python 3\.8 is too old/); if (WIN) assert.match(r.out, /Blender wasn't found/); assert.equal(r.ran.length, 2); });
test("says so when a command fails", () => { const r = world({ fail: "marketplace add" })("--yes"); assert.equal(r.code, 1); assert.equal(r.ran.length, 1); assert.match(r.out, /didn't work/); assert.doesNotMatch(r.out, /is installed/); });
test("update and remove", () => { assert.deepEqual(world()("update").ran, ["plugin marketplace update propyard", "plugin update propyard@propyard"]); assert.deepEqual(world()("remove", "--yes").ran, ["plugin uninstall propyard@propyard", "plugin marketplace remove propyard"]); });
test("unknown words show the help", () => { const r = world()("instal"); assert.equal(r.code, 1); assert.deepEqual(r.ran, []); assert.match(r.out, /npx propyard update/); });
