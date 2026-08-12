const fs = require("fs");
const path = require("path");
const src = path.join(process.cwd(), "mobile");
const dest = path.join(process.cwd(), "dist");
fs.rmSync(dest, {recursive:true, force:true});
fs.cpSync(src, dest, {recursive:true});
console.log("Mobile web assets copied to dist/");
