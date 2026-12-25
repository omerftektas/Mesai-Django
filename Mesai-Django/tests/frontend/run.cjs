'use strict';
const fs=require('fs'),path=require('path'),vm=require('vm'),{execFileSync}=require('child_process');
const root=path.resolve(__dirname,'../..');process.chdir(root);
for(const file of fs.readdirSync('static/mesai').filter(f=>f.endsWith('.js')))new vm.Script(fs.readFileSync(path.join('static/mesai',file),'utf8'),{filename:file});
const html=fs.readFileSync('templates/index.html','utf8'),sources=[...html.matchAll(/static '([^']+\.js)'/g)].map(m=>m[1]),definitions=new Map();
for(const source of sources){if(source.includes('/vendor/')||source.endsWith('/qrcode.js'))continue;for(const match of fs.readFileSync(path.join('static',source),'utf8').matchAll(/^(?:async )?function (\w+)\(/gm)){if(definitions.has(match[1]))throw Error('Repeated function '+match[1]+': '+definitions.get(match[1])+' / '+source);definitions.set(match[1],source)}}
for(const file of fs.readdirSync(__dirname).filter(f=>f.endsWith('.test.cjs')).sort())execFileSync(process.execPath,[path.join(__dirname,file)],{stdio:'inherit'});
console.log('Frontend syntax, unique active functions and regression tests: OK');
