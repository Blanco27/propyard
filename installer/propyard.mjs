#!/usr/bin/env node
// Installs the plugin through the "claude plugin" commands. Holds no copy of the plugin itself.
import { spawnSync } from "node:child_process";
import { existsSync, readdirSync } from "node:fs";
import { homedir } from "node:os";
import { join, sep } from "node:path";
import { createInterface } from "node:readline/promises";

const SOURCE = process.env.PROPYARD_SOURCE || "Blanco27/propyard", PLUGIN = "propyard@propyard";
const WIN = process.platform === "win32", COLOR = process.stdout.isTTY && !process.env.NO_COLOR;
const paint = (n, t) => COLOR ? `\x1b[${n}m${t}\x1b[0m` : t;
const bold = t => paint(1, t), say = (t = "") => console.log(t);
const good = t => say(`  ${paint(32, "ok")}  ${t}`), bad = t => say(`  ${paint(33, "!!")}  ${t}`);

// Windows starts claude.cmd only through a shell, so every argument is quoted there
const run = (cmd, args, show) => {
  const o = { encoding: "utf8", stdio: show ? "inherit" : "pipe", timeout: show ? 0 : 60000, windowsHide: true };
  return WIN && !/\.exe$/i.test(cmd) ? spawnSync([cmd, ...args].map(a => /[\s&|<>^()]/.test(a) ? `"${a}"` : a).join(" "), { ...o, shell: true }) : spawnSync(cmd, args, o);
};
const version = (cmd, name) => {
  const r = run(cmd, ["--version"]), m = r.status === 0 && new RegExp(name + "\\D*(\\d+)\\.(\\d+)").exec(r.stdout + r.stderr);
  return m ? [+m[1], +m[2]] : null;
};
const enough = (v, w) => v[0] > w[0] || v[0] === w[0] && v[1] >= w[1];

// paths with a * in one or more parts
const spots = path => path.split(/[\\/]/).reduce((L, part) => !part.includes("*") ? L.map(p => p === null ? part || sep : join(p + (/^[a-z]:$/i.test(p) ? sep : ""), part))
  : L.flatMap(p => { try { const re = new RegExp("^" + part.replace(/[.]/g, "\\.").replace(/\*/g, ".*") + "$"); return readdirSync(p).filter(n => re.test(n)).map(n => join(p, n)); } catch { return []; } }), [null]).filter(existsSync);

function blender() {
  const e = process.env, h = homedir();
  const places = WIN ? [`${e.ProgramFiles}/Blender Foundation/Blender */blender.exe`, `${e.LOCALAPPDATA}/Programs/Blender Foundation/Blender */blender.exe`, `${e["ProgramFiles(x86)"]}/Steam/steamapps/common/Blender/blender.exe`]
    : process.platform === "darwin" ? ["/Applications/Blender*.app/Contents/MacOS/Blender", `${h}/Applications/Blender*.app/Contents/MacOS/Blender`]
    : ["/usr/bin/blender", "/opt/blender*/blender", "/snap/bin/blender", `${h}/blender*/blender`];
  const L = [e.BLENDER_EXE, ...places.flatMap(spots), "blender"].filter(Boolean).map(p => version(p, "Blender")).filter(Boolean);
  return L.sort((a, b) => b[0] - a[0] || b[1] - a[1])[0];
}

function check() {
  const claude = run("claude", ["--version"]).status === 0;
  claude ? good("Claude Code") : bad("Claude Code wasn't found. Get it from https://claude.com/claude-code and run this again.");
  if (!claude) return false;
  const py = ["python", "python3"].map(c => version(c, "Python")).filter(Boolean), p = py.find(v => enough(v, [3, 9]));
  p ? good(`Python ${p.join(".")}`) : bad(`${py.length ? `Python ${py[0].join(".")} is too old` : "Python wasn't found"}. Propyard needs 3.9 or newer: https://www.python.org/downloads/`);
  const b = blender();
  b && enough(b, [5, 2]) ? good(`Blender ${b.join(".")}`) : bad(`${b ? `Blender ${b.join(".")} is too old` : "Blender wasn't found"}. Propyard needs 5.2 or newer: https://www.blender.org/download/`);
  if (!p || !b || !enough(b, [5, 2])) say("\nYou can install the plugin now and add what is missing afterwards.");
  return true;
}

async function sure(question) {
  if (process.argv.includes("--yes") || process.argv.includes("-y")) return true;
  if (!process.stdin.isTTY) { say("\nNothing was changed. Run this again with --yes to go ahead without a question."); return false; }
  const r = createInterface({ input: process.stdin, output: process.stdout });
  r.on("SIGINT", () => { say("\nNothing was changed."); process.exit(1); });
  const a = (await r.question(`\n${question} ${paint(2, "[Y/n]")} `)).trim().toLowerCase(); r.close();
  if (["", "y", "yes"].includes(a)) return true;
  say("Nothing was changed."); return false;
}

function claude(...args) {
  say(paint(2, `\n> claude ${args.join(" ")}`));
  if (run("claude", args, true).status === 0) return;
  say(`\nThat didn't work. You can run the line above yourself to see more, or tell us: https://github.com/Blanco27/propyard/issues`); process.exit(1);
}

const what = process.argv.slice(2).find(a => !a.startsWith("-")) || (process.argv.slice(2).some(a => ["-h", "--help"].includes(a)) ? "help" : "install");
say(bold("\nPropyard") + "  Whole sets of 3D assets that belong together\n");
if (what === "install") {
  if (!check()) process.exit(1);
  if (!await sure("Install the Propyard plugin for Claude Code?")) process.exit(1);
  claude("plugin", "marketplace", "add", SOURCE); claude("plugin", "install", PLUGIN);
  say(`\n${bold("Propyard is installed.")} Restart Claude Code, open your project and type ${bold("/propyard:open")}`);
} else if (what === "update") {
  claude("plugin", "marketplace", "update", "propyard"); claude("plugin", "update", PLUGIN);
  say("\nRestart Claude Code to use the new version.");
} else if (what === "remove") {
  if (!await sure("Remove the Propyard plugin? Your lists and models stay in your projects.")) process.exit(1);
  claude("plugin", "uninstall", PLUGIN); claude("plugin", "marketplace", "remove", "propyard");
  say("\nPropyard is removed. Your lists and models are still in your projects.");
} else {
  say("  npx propyard          install the plugin\n  npx propyard update   get the newest version\n  npx propyard remove   remove the plugin, your models stay\n\n  --yes                 don't ask");
  if (what !== "help") process.exit(1);
}
