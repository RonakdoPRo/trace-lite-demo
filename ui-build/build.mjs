import {build} from "esbuild"
import {readFileSync, writeFileSync} from "node:fs"
import {fileURLToPath} from "node:url"
process.chdir(fileURLToPath(new URL(".",import.meta.url)))
const ui="../trace_lite/ui/"
await build({
  loader:{".css":"text"}, entryPoints:["top.jsx"], bundle:true, format:"iife", target:["safari17","chrome114"],
  minify:true,jsx:"automatic",define:{"process.env.NODE_ENV":'"production"'},
  outfile:ui+"glisse.js", legalComments:"eof", supported:{"inline-script":true},
})
const license=["glisse","react","react-dom","scheduler","@noble/hashes"].map(
  pkg=>pkg+"\n"+readFileSync("node_modules/"+pkg+"/LICENSE","utf8"))
writeFileSync(ui+"NOTICE.txt",license.join("\n\n"))
