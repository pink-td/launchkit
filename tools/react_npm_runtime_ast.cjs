'use strict';

// Only parse production bytes from already pinned official React tarballs.
const fs=require('node:fs');
const path=require('node:path');
const {createHash}=require('node:crypto');
const ROOT=path.resolve(__dirname,'..');
const {dependencyRoot, dependencyPath}=require('./source_preview_dependencies.cjs');
const LIMIT=620000, NODE_CAP=270000;
const HASH='3ae902c92cc44dace175c0e69e13a4b0899f6983c6121d76b9ab8dd5795e7675';
const DENY=new Set(['eval','Function','XMLHttpRequest','WebSocket','EventSource','WebTransport',
 'Worker','SharedWorker','ServiceWorker','importScripts','sendBeacon','showOpenFilePicker','showDirectoryPicker',
 'Bun','Deno','Buffer','process','__require','__filename','__dirname']);
const NAME=/^[A-Za-z_$][A-Za-z0-9_$]{0,100}$/;
function need(ok){if(!ok)throw Error('react_official_source_layout_not_admitted');}
try{
 need(process.argv.length===2&&!process.env.NODE_PATH&&!process.env.NODE_OPTIONS&&!process.execArgv.length);
 const dep=dependencyRoot(ROOT);
 const dir=dependencyPath(ROOT,'node_modules','typescript','lib');
 for(let s=dir;s!==dep;s=path.dirname(s)){
  need(fs.lstatSync(s).isDirectory()&&!fs.lstatSync(s).isSymbolicLink());
  const x=fs.realpathSync.native(s);
  need(process.platform==='win32'?x.toLowerCase()===s.toLowerCase():x===s);
 }
 const entry=path.join(dir,'typescript.js');
 const st=fs.lstatSync(entry);
 need(st.isFile()&&!st.isSymbolicLink()&&st.size===9112572&&
      createHash('sha256').update(fs.readFileSync(entry)).digest('hex')===HASH);
 const ts=require(entry);
 need(ts.version==='5.9.3');
 const buf=Buffer.alloc(LIMIT+1);
 let size=0;
 while(size<=LIMIT){
  const n=fs.readSync(0,buf,size,Math.min(65536,buf.length-size),null);
  if(!n)break;
  size+=n;
 }
 need(size>0&&size<=LIMIT);
 const input=buf.subarray(0,size);
 for(const n of input)need(n===9||n===10||n===13||n>=32&&n<127);
 const file=ts.createSourceFile('locked.js',input.toString('ascii'),ts.ScriptTarget.ES2020,true,ts.ScriptKind.JS);
 need(file.parseDiagnostics.length===0);
 const requires=[], exports=new Set();
 let nodes=0;
 function walk(n){
  need(++nodes<=NODE_CAP);
  need(!ts.isImportDeclaration(n)&&!ts.isExportDeclaration(n)&&!ts.isExportAssignment(n)&&!ts.isImportEqualsDeclaration(n));
  if(ts.isCallExpression(n))need(n.expression.kind!==ts.SyntaxKind.ImportKeyword);
  if(ts.isIdentifier(n)){
   const p=n.parent,k=n.text;
   if(k==='require'){
    need(ts.isCallExpression(p)&&p.expression===n&&!p.questionDotToken&&p.arguments.length===1&&ts.isStringLiteral(p.arguments[0]));
    requires.push(p.arguments[0].text);need(requires.length<=8);
   }else if(k==='exports'){
    // The audited browser branch uses the CJS exports object directly. A
    // replacement/alias/dynamic property is a different module contract.
    need(ts.isPropertyAccessExpression(p)&&p.expression===n&&NAME.test(p.name.text)&&!p.questionDotToken);
    const x=p.parent;
    if(ts.isBinaryExpression(x)&&x.left===p&&x.operatorToken.kind===ts.SyntaxKind.EqualsToken)
     exports.add(p.name.text);
   }else if(k==='module'){
    // "module" is allowed as an ordinary property name but not as the
    // ambient Node CommonJS object in this production-only recipe.
    need(ts.isPropertyAccessExpression(p)&&p.name===n||ts.isPropertyAssignment(p)&&p.name===n);
   }else if(k==='process'){
    // React's browser build first probes an absent Node process for a
    // report-error fallback. The enclosing module pins this name to undefined.
    need(ts.isTypeOfExpression(p)&&p.expression===n ||
         ts.isPropertyAccessExpression(p)&&p.expression===n&&p.name.text==='emit');
   }else if(DENY.has(k)){
    const field=ts.isPropertyAccessExpression(p)&&p.name===n || ts.isPropertyAssignment(p)&&p.name===n;
    need(field&& !['__require','__filename','__dirname','eval','Function'].includes(k));
   }
  }
  ts.forEachChild(n,walk);
 }
 walk(file);
 need(exports.size>0&&exports.size<=80);
 process.stdout.write(JSON.stringify({requires,exports:[...exports].sort()}));
}catch(_){
 process.stderr.write('react_official_source_layout_not_admitted');
 process.exitCode=2;
}
