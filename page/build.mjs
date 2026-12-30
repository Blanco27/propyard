// Builds the page into page/dist. Only needed when you change the page itself: npm install, then npm run build
import {build} from "esbuild";import {cpSync,mkdirSync,readFileSync,rmSync,writeFileSync} from "node:fs";
process.chdir(import.meta.dirname);// First the part that can fail, so a mistake never takes the running page away
const out=await build({entryPoints:["src/main.js"],bundle:true,minify:true,format:"iife",write:false,legalComments:"eof",logLevel:"warning"});rmSync("dist",{recursive:true,force:true});mkdirSync("dist");writeFileSync("dist/app.js",out.outputFiles[0].contents);
cpSync("static","dist",{recursive:true});cpSync("node_modules/@fontsource-variable/bricolage-grotesque/files/bricolage-grotesque-latin-wght-normal.woff2","dist/font.woff2");
const b=readFileSync("static/figure.webp"),v=b.toString("latin1",12,16),[w,h]=v==="VP8X"?[1+b.readUIntLE(24,3),1+b.readUIntLE(27,3)]:v==="VP8L"?[(b.readUInt32LE(21)&16383)+1,(b.readUInt32LE(21)>>14&16383)+1]:[b.readUInt16LE(26)&16383,b.readUInt16LE(28)&16383];
writeFileSync("dist/style.css","@font-face{font-family:'Bricolage Grotesque Variable';font-weight:200 800;font-display:block;src:url(font.woff2) format('woff2')}\n"+readFileSync("src/style.css","utf8"));
writeFileSync("dist/index.html",`<!doctype html>\n<html lang="en" data-token="%TOKEN%" data-figure="${(w/h).toFixed(4)}">\n<head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Propyard</title><link rel="icon" type="image/svg+xml" href="icon.svg"><link rel="stylesheet" href="style.css"></head>\n<body><div id="app" class="v-a"></div><div id="toast" role="status" hidden></div><script src="app.js"></script></body>\n</html>\n`);
console.log("page/dist, figure",w,"x",h);
