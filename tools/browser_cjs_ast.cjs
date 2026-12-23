'use strict';

const fs = require('node:fs');
const path = require('node:path');
const {createHash} = require('node:crypto');

const ROOT = path.resolve(__dirname, '..');
const TS_ROOT = path.join(ROOT, 'node_modules', 'typescript');
const TS_MAIN = path.join(TS_ROOT, 'lib', 'typescript.js');
const TS_PKG = path.join(TS_ROOT, 'package.json');
const MAX_INPUT = 256 * 1024;
const MAX_EDGES = 32;
const MAX_NODES = 250000;
const VERSION = '5.9.3';
const MAIN_SHA = '3ae902c92cc44dace175c0e69e13a4b0899f6983c6121d76b9ab8dd5795e7675';
const PKG_SHA = '822ef7ca6452205657b6288b066481ecf508bfbf43455d715cf7d3ec457561e6';
const DENIED = new Set([
  'require', '__require', 'module', 'eval', 'Function', 'Bun', 'Deno',
  'XMLHttpRequest', 'WebSocket', 'EventSource', 'fetch', 'WebTransport',
  'Worker', 'SharedWorker', 'ServiceWorker', 'importScripts', 'sendBeacon',
  'showOpenFilePicker', 'showDirectoryPicker'
]);
class Refuse extends Error {}
function check(ok, reason) { if (!ok) throw new Refuse(reason); }
function local(target, reason) {
  check(typeof target === 'string' && path.isAbsolute(target), reason);
  const direct = path.resolve(target);
  const rel = path.relative(ROOT, direct);
  check(rel && !rel.startsWith('..') && !path.isAbsolute(rel), reason);
  function canonical(x) {
    const real = fs.realpathSync.native(x);
    return process.platform === 'win32' ? real.toLowerCase() === x.toLowerCase() : real === x;
  }
  try {
    check(canonical(ROOT) && canonical(direct), reason);
    for (let p = direct; path.relative(ROOT, p) !== ''; p = path.dirname(p)) {
      check(!fs.lstatSync(p).isSymbolicLink(), reason);
    }
  } catch (_) {
    throw new Refuse(reason);
  }
  return direct;
}
function environment() {
  check(!process.env.NODE_PATH && !process.env.NODE_OPTIONS &&
        process.execArgv.length === 0 && process.argv.length === 2, 'invalid_module_map_process_environment');
  for (const k of ['TEMP', 'TMP', 'TMPDIR']) {
    const tmp = local(process.env[k], 'invalid_local_temp_environment');
    try {
      check(fs.statSync(tmp).isDirectory(), 'invalid_local_temp_environment');
    } catch (_) {
      throw new Refuse('invalid_local_temp_environment');
    }
  }
}
function pinned(name, digest, size) {
  const approved = local(name, 'pinned_typescript_module_unavailable');
  const meta = fs.statSync(approved);
  check(meta.isFile() && meta.size === size, 'pinned_typescript_content_changed');
  const data = fs.readFileSync(approved);
  check(data.length === size && createHash('sha256').update(data).digest('hex') === digest,
        'pinned_typescript_content_changed');
  return data;
}
function compiler() {
  const pkg = JSON.parse(pinned(TS_PKG, PKG_SHA, 3620));
  check(pkg.name === 'typescript' && pkg.version === VERSION, 'pinned_typescript_version_changed');
  pinned(TS_MAIN, MAIN_SHA, 9112572);
  const ts = require(TS_MAIN);
  check(ts.version === VERSION && typeof ts.createSourceFile === 'function',
        'pinned_typescript_version_changed');
  return ts;
}
function input() {
  const bytes = Buffer.allocUnsafe(MAX_INPUT + 1);
  let len = 0;
  while (true) {
    const n = fs.readSync(0, bytes, len, Math.min(65536, bytes.length - len), null);
    if (n === 0) break;
    len += n;
    check(len <= MAX_INPUT, 'module_map_input_budget');
  }
  for (let i = 0; i < len; i++) {
    check(bytes[i] > 0 && bytes[i] < 0x7f, 'module_map_ascii_required');
  }
  return bytes.toString('ascii', 0, len);
}

const NAME=/^[A-Za-z_$][A-Za-z0-9_$]{0,127}$/;
const EXTRAS=new Set(['global','globalThis','window','self','top','parent','frames','opener','navigator',
  'Buffer','__filename','__dirname','arguments','location','indexedDB','localStorage','sessionStorage',
  'caches','postMessage','BroadcastChannel','setTimeout','setInterval','Image','Audio','RTCPeerConnection',
  'WebAssembly','AsyncFunction','GeneratorFunction','constructor','prototype','__proto__','importScripts',
  'showSaveFilePicker','FileSystemHandle','SharedArrayBuffer','Atomics','Reflect','Proxy']);
function word(ts,n){return n && ts.isIdentifier(n) && NAME.test(n.text)?n.text:null;}
function dot(ts,n,obj,key){
  return n && ts.isPropertyAccessExpression(n) && !n.questionDotToken &&
         word(ts,n.name)===key && word(ts,n.expression)===obj;
}
function required(ts, n){
  return n && ts.isCallExpression(n) && !n.questionDotToken && word(ts,n.expression)==='require';
}
function assignment(ts,n){
  return n && ts.isBinaryExpression(n) && n.operatorToken.kind===ts.SyntaxKind.EqualsToken;
}
function moduleObject(ts,n){return dot(ts,n,'module','exports');}
function namedTarget(ts,n){
  if (!n || !ts.isPropertyAccessExpression(n) || n.questionDotToken) return null;
  const name=word(ts,n.name);
  return name && (word(ts,n.expression)==='exports'||moduleObject(ts,n.expression))?name:null;
}
function envNode(ts,n){
  return n && ts.isPropertyAccessExpression(n) && !n.questionDotToken &&
         word(ts,n.name)==='NODE_ENV' && dot(ts,n.expression,'process','env');
}
function exactString(ts,n,text,sf){
  if (!n||!ts.isStringLiteral(n))return false;
  const s=text.slice(n.getStart(sf),n.end);
  return s.length>=2 && !s.includes('\\') && s.slice(1,-1)===n.text;
}

function productionRedirect(ts,st,text,sf){
  const directive=st.length===2 && ts.isExpressionStatement(st[0]) &&
       exactString(ts,st[0].expression,text,sf) && st[0].expression.text==='use strict';
  const top=st.length===1?st[0]:directive?st[1]:null;
  if(!top || !ts.isIfStatement(top))return null;
  const e=top.expression;
  if(!ts.isBinaryExpression(e) || !envNode(ts,e.left) || !exactString(ts,e.right,text,sf) ||
     e.right.text!=='production')return null;
  const k=e.operatorToken.kind;
  if(![ts.SyntaxKind.EqualsEqualsEqualsToken,ts.SyntaxKind.ExclamationEqualsEqualsToken].includes(k))return null;
  function branch(node){
    if(!node || !ts.isBlock(node) || node.statements.length!==1)return null;
    const s=node.statements[0];
    if(!ts.isExpressionStatement(s)||!assignment(ts,s.expression)||!moduleObject(ts,s.expression.left))return null;
    const call=s.expression.right;
    if(!required(ts,call)||call.arguments.length!==1||!exactString(ts,call.arguments[0],text,sf))return null;
    const v=call.arguments[0].text;
    return /^\.\/(?:[A-Za-z0-9_-][A-Za-z0-9_.-]*\/)*[A-Za-z0-9_-][A-Za-z0-9_.-]*\.(?:c?js)$/.test(v)?v:null;
  }
  const a=branch(top.thenStatement), b=branch(top.elseStatement);
  if(!a || !b)return null;
  return k===ts.SyntaxKind.EqualsEqualsEqualsToken?a:b;
}
function main(ts,text){
  check(!text.includes('__studioCjs_'),'reserved_wrapper_identifier');
  const sf=ts.createSourceFile('input.js',text,ts.ScriptTarget.ES2022,true,ts.ScriptKind.JS);
  check(!sf.parseDiagnostics.length,'cjs_parse_failed');
  const st=sf.statements, redirect=productionRedirect(ts,st,text,sf);
  if(redirect)return {requires:[redirect],namedExports:[],selectors:[],wholeExport:true,
                       productionRedirect:redirect};
  check(st.length && ts.isExpressionStatement(st[0]) && exactString(ts,st[0].expression,text,sf) &&
        st[0].expression.text==='use strict','cjs_strict_directive_required');
  const allow=new Set(), requires=[], named=new Set(), selectors=[], seenRequire=new Set();
  let prologue=true, whole=false, exportWrite=false;
  for(let i=1;i<st.length;i++){
    const s=st[i], e=ts.isExpressionStatement(s)?s.expression:null;
    let call=required(ts,e)?e:null;
    if(ts.isVariableStatement(s)&&s.declarationList.declarations.length===1){
      const dec=s.declarationList.declarations[0], init=dec.initializer;
      if(required(ts,init)){
        const name=word(ts,dec.name);
        check(name && !['require','module','exports'].includes(name),'cjs_invalid_require_binding');
        call=init;
      }
    }
    if(call){
      check(prologue && call.arguments.length===1 && exactString(ts,call.arguments[0],text,sf),
            'cjs_require_not_literal_prologue');
      allow.add(call.expression);
      const value=call.arguments[0].text;
      if(!seenRequire.has(value)){seenRequire.add(value);requires.push(value);}
      check(requires.length<=MAX_EDGES,'cjs_dependency_budget');
      continue;
    }
    prologue=false;
    if(!assignment(ts,e))continue;
    const l=e.left;
    if(moduleObject(ts,l)){
      // Whole-object replacement is supported only as a last, sole export write.
      check(!exportWrite && i===st.length-1,'cjs_conflicting_export_writes');
      whole=true;exportWrite=true;allow.add(l.expression);allow.add(l.name);
      if(ts.isObjectLiteralExpression(e.right)){
        const props=e.right.properties;
        const valid=props.every(p=>(ts.isShorthandPropertyAssignment(p)||ts.isPropertyAssignment(p)) &&
                        word(ts,p.name) && !p.objectAssignmentInitializer);
        if(valid){
          const ns=props.map(p=>word(ts,p.name));
          if(new Set(ns).size===ns.length)for(const key of ns)named.add(key);
        }
      }
    }else{
      const key=namedTarget(ts,l);
      if(!key)continue;
      exportWrite=true;
      if(word(ts,l.expression)==='exports')allow.add(l.expression);
      else {allow.add(l.expression.expression);allow.add(l.expression.name);}
      named.add(key);
    }
  }
  check(exportWrite,'cjs_no_supported_export_write');
  const stack=[sf];
  let visits=0;
  while(stack.length){
    const n=stack.pop();
    check(++visits<=MAX_NODES,'cjs_ast_budget');
    const k=n.kind;
    check(!ts.isImportDeclaration(n)&&!ts.isExportDeclaration(n)&&!ts.isImportEqualsDeclaration(n)&&
          !ts.isExportAssignment(n)&&!ts.isMetaProperty(n)&&k!==ts.SyntaxKind.ImportKeyword&&
          k!==ts.SyntaxKind.WithStatement&&!(n.modifiers||[]).some(m=>m.kind===ts.SyntaxKind.ExportKeyword),
          'cjs_mixed_or_dynamic_module');
    check(!n.type && !n.typeArguments && !n.typeParameters && !ts.isTypeNode(n) &&
          !ts.isTypeAliasDeclaration(n) && !ts.isInterfaceDeclaration(n) && !ts.isEnumDeclaration(n) &&
          !ts.isModuleDeclaration(n) && !ts.isAsExpression(n) && !ts.isTypeAssertionExpression(n) &&
          !ts.isNonNullExpression(n) && !ts.isSatisfiesExpression(n) && !ts.isDecorator(n),
          'cjs_typescript_syntax_not_supported');
    if(envNode(ts,n)){
      const p=n.parent, other=p?.left===n?p.right:p?.right===n?p.left:null;
      check(ts.isBinaryExpression(p) && [ts.SyntaxKind.EqualsEqualsEqualsToken,ts.SyntaxKind.ExclamationEqualsEqualsToken,
             ts.SyntaxKind.EqualsEqualsToken,ts.SyntaxKind.ExclamationEqualsToken].includes(p.operatorToken.kind)
            && exactString(ts,other,text,sf) && ['production','development','test'].includes(other.text),
            'cjs_process_api_not_supported');
      allow.add(n.expression.expression);
      selectors.push({lo:n.getStart(sf),hi:n.end});
    }
    if(ts.isIdentifier(n)&&!allow.has(n)){
      const a=n.text;
      check(!DENIED.has(a)&&!EXTRAS.has(a)&&!['process','exports'].includes(a),'cjs_runtime_reference_not_supported');
    }
    if(ts.isElementAccessExpression(n) && (ts.isStringLiteral(n.argumentExpression)||
       ts.isNoSubstitutionTemplateLiteral(n.argumentExpression))){
      const a=n.argumentExpression.text;
      check(!DENIED.has(a)&&!EXTRAS.has(a)&&a!=='process','cjs_runtime_reference_not_supported');
    }
    ts.forEachChild(n,c=>{stack.push(c);});
  }
  check(selectors.length<=200&&named.size<=100,'cjs_ast_budget');
  return {requires,namedExports:[...named].sort(),selectors:selectors.sort((a,b)=>a.lo-b.lo),wholeExport:whole};
}
try {
  environment();
  const text=input();
  check(/^[\t\n\r\x20-\x7e]*$/.test(text),'cjs_source_ascii_required');
  process.stdout.write(JSON.stringify(main(compiler(),text))+'\n');
} catch(e) {
  process.stderr.write((e instanceof Refuse?e.message:'cjs_ast_invalid_input')+'\n');
  process.exitCode=1;
}
