'use strict';

const fs = require('node:fs');
const path = require('node:path');
const {createHash} = require('node:crypto');

const ROOT = path.resolve(__dirname, '..');
const {dependencyRoot, dependencyPath} = require('./source_preview_dependencies.cjs');
const DEP_ROOT = dependencyRoot(ROOT);
const TS_ROOT = dependencyPath(ROOT, 'node_modules', 'typescript');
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
  const rel = path.relative(DEP_ROOT, direct);
  check(rel && !rel.startsWith('..') && !path.isAbsolute(rel), reason);
  function canonical(x) {
    const real = fs.realpathSync.native(x);
    return process.platform === 'win32' ? real.toLowerCase() === x.toLowerCase() : real === x;
  }
  try {
    check(canonical(DEP_ROOT) && canonical(direct), reason);
    for (let p = direct; path.relative(DEP_ROOT, p) !== ''; p = path.dirname(p)) {
      check(!fs.lstatSync(p).isSymbolicLink(), reason);
    }
  } catch (_) {
    throw new Refuse(reason);
  }
  return direct;
}
const DOM_PROBE_OPTION='--isolated-dom-feature-probe';
function environment() {
  const hosted=process.argv.length===3&&process.argv[2]===DOM_PROBE_OPTION;
  check(!process.env.NODE_PATH && !process.env.NODE_OPTIONS &&
        process.execArgv.length===0&&(process.argv.length===2||hosted),'invalid_module_map_process_environment');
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
    const direct=/^\.\/(?:[A-Za-z0-9_-][A-Za-z0-9_.-]*\/)*[A-Za-z0-9_-][A-Za-z0-9_.-]*\.(?:c?js)$/.test(v);
    if(direct)return {direct:true,path:v};
    // Some published shims are one directory beneath their paired CJS entry
    // files. Recognize just that layout; the caller still resolves it inside
    // the same verified archive and analyzes the selected CJS module.
    const m=v.length<=165 && /^(\.\.\/(?:[A-Za-z0-9_-][A-Za-z0-9_.-]*\/)*[A-Za-z0-9_-][A-Za-z0-9_.-]*)\.(production|development)\.(c?js)$/.exec(v);
    const left=s.expression.left;
    if(!m || call.typeArguments || call.expression.getText(sf)!=='require' ||
       left.expression.getText(sf)!=='module' || left.name.getText(sf)!=='exports')return null;
    return {direct:false,path:v,stem:m[1],mode:m[2],ext:m[3]};
  }
  const a=branch(top.thenStatement), b=branch(top.elseStatement);
  if(!a || !b)return null;
  const forward=k===ts.SyntaxKind.EqualsEqualsEqualsToken, prod=forward?a:b, dev=forward?b:a;
  if(a.direct&&b.direct)return prod.path;
  if(a.direct||b.direct||prod.mode!=='production'||dev.mode!=='development'||
     prod.stem!==dev.stem||prod.ext!==dev.ext||
     e.left.expression.expression.getText(sf)!=='process'||e.left.expression.name.getText(sf)!=='env'||
     e.left.name.getText(sf)!=='NODE_ENV')return null;
  return prod.path;
}
function writesOrDeclaresBinding(ts,n) {
  for(let child=n, p=n.parent;p;child=p,p=p.parent){
    if((ts.isVariableDeclaration(p)||ts.isParameter(p)||ts.isBindingElement(p)||
        ts.isFunctionLike(p)||ts.isClassLike(p)) && p.name===child)return true;
    if(ts.isBinaryExpression(p)&&p.left===child &&
       p.operatorToken.kind>=ts.SyntaxKind.FirstAssignment&&p.operatorToken.kind<=ts.SyntaxKind.LastAssignment)
      return true;
    if(((ts.isPrefixUnaryExpression(p)||ts.isPostfixUnaryExpression(p))&&p.operand===child &&
        [ts.SyntaxKind.PlusPlusToken,ts.SyntaxKind.MinusMinusToken].includes(p.operator)) ||
       (ts.isDeleteExpression(p)&&p.expression===child))return true;
    if((ts.isForOfStatement(p)||ts.isForInStatement(p))&&p.initializer===child)return true;
  }
  return false;
}
// Preserve source and classify exactly one isolated-browser feature probe.
// Property reads are not asserted pure: the caller must retain its sandbox.
function isolatedDomFeatureProbe(ts,sf,text){
  const ordered=[['window'],['window','document'],['window','document','createElement']];
  const labels=new Set(ordered[2]), topFns=new Map();
  for(const st of sf.statements)if(ts.isFunctionDeclaration(st)&&st.name){
    const key=word(ts,st.name);
    if(key)topFns.set(key,(topFns.get(key)||0)+1);
  }
  const ordinary=(n,key)=>word(ts,n)===key&&n.getText(sf)===key;
  const results=[];
  for(const st of sf.statements){
    if(!ts.isVariableStatement(st)||st.modifiers?.length||st.declarationList.declarations.length!==1||
       st.declarationList.getFirstToken(sf)?.kind!==ts.SyntaxKind.VarKeyword)continue;
    const d=st.declarationList.declarations[0],e=d.initializer;
    if(!word(ts,d.name)||d.type||d.exclamationToken||!e||!ts.isConditionalExpression(e))continue;
    const branches=[e.whenTrue,e.whenFalse].map(n=>word(ts,n));
    if(!branches.every((v,i)=>v&&ordinary(i?e.whenFalse:e.whenTrue,v)&&topFns.get(v)===1)||branches[0]===branches[1])
      continue;
    const split=n=>ts.isBinaryExpression(n)&&n.operatorToken.kind===ts.SyntaxKind.BarBarToken;
    const root=e.condition;
    if(!split(root)||!split(root.left))continue;
    const leaves=[root.left.left,root.left.right,root.right], refs=new Set();
    function compare(leaf,path){
      if(!ts.isBinaryExpression(leaf)||leaf.operatorToken.kind!==ts.SyntaxKind.EqualsEqualsEqualsToken||
         !exactString(ts,leaf.left,text,sf)||leaf.left.text!=='undefined'||!ts.isTypeOfExpression(leaf.right))
        return false;
      let node=leaf.right.expression;
      for(let i=path.length-1;i>0;i--){
        if(!ts.isPropertyAccessExpression(node)||node.questionDotToken||!ordinary(node.name,path[i]))return false;
        refs.add(node.name);node=node.expression;
      }
      if(!ordinary(node,path[0]))return false;
      refs.add(node);
      return true;
    }
    if(leaves.every((leaf,i)=>compare(leaf,ordered[i])))results.push(refs);
  }
  check(results.length===1,'cjs_isolated_dom_probe_unproven');
  const approved=results[0], pending=[sf];
  let count=0;
  while(pending.length){
    const n=pending.pop();
    check(++count<=MAX_NODES,'cjs_ast_budget');
    if((ts.isIdentifier(n)||ts.isStringLiteral(n)||ts.isNoSubstitutionTemplateLiteral(n))&&labels.has(n.text))
      check(approved.has(n),'cjs_isolated_dom_probe_unproven');
    ts.forEachChild(n,c=>{pending.push(c);});
  }
  return approved;
}
function main(ts,text,hosted=false){
  check(!text.includes('__studioCjs_'),'reserved_wrapper_identifier');
  const sf=ts.createSourceFile('input.js',text,ts.ScriptTarget.ES2022,true,ts.ScriptKind.JS);
  check(!sf.parseDiagnostics.length,'cjs_parse_failed');
  const allowedDom=hosted?isolatedDomFeatureProbe(ts,sf,text):new Set();
  const st=sf.statements, redirect=productionRedirect(ts,st,text,sf);
  if(redirect)return {requires:[redirect],namedExports:[],selectors:[],wholeExport:true,
                       productionRedirect:redirect};
  check(st.length && ts.isExpressionStatement(st[0]) && exactString(ts,st[0].expression,text,sf) &&
        st[0].expression.text==='use strict','cjs_strict_directive_required');
  const allow=new Set(), requires=[], named=new Set(), selectors=[], seenRequire=new Set();
  const leadNames=new Set(), groupedNames=new Set(), leadBindingNodes=new Set();
  let prologue=true, whole=false, exportWrite=false;
  for(let i=1;i<st.length;i++){
    const s=st[i], e=ts.isExpressionStatement(s)?s.expression:null;
    const calls=required(ts,e)?[e]:[];
    if(ts.isVariableStatement(s)&&s.declarationList.declarations.some(d=>required(ts,d.initializer))){
      const group=s.declarationList.declarations, bundled=group.length>1;
      check(group.length<=4 && (!bundled || (!s.modifiers?.length &&
            [ts.SyntaxKind.VarKeyword,ts.SyntaxKind.ConstKeyword].includes(
                s.declarationList.getFirstToken(sf)?.kind))), 'cjs_unsupported_require_group');
      for(const dec of group){
        const init=dec.initializer,name=word(ts,dec.name);
        check(required(ts,init) && (!bundled || (init.expression.getText(sf)==='require' && !init.typeArguments &&
             !dec.type && !dec.exclamationToken && dec.name.getText(sf)===name)) &&
             name && !DENIED.has(name) && !EXTRAS.has(name) && !['process','exports'].includes(name) &&
             !leadNames.has(name), 'cjs_invalid_require_binding');
        leadNames.add(name);leadBindingNodes.add(dec.name);
        if(bundled)groupedNames.add(name);
        calls.push(init);
      }
    }
    if(calls.length){
      for(const call of calls){
        check(prologue && call.arguments.length===1 && exactString(ts,call.arguments[0],text,sf),
              'cjs_require_not_literal_prologue');
        allow.add(call.expression);
        const value=call.arguments[0].text;
        if(!seenRequire.has(value)){seenRequire.add(value);requires.push(value);}
        check(requires.length<=MAX_EDGES,'cjs_dependency_budget');
      }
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
    if(ts.isIdentifier(n)&&groupedNames.has(n.text)&&!leadBindingNodes.has(n))
      check(n.getText(sf)===n.text&&!writesOrDeclaresBinding(ts,n),'cjs_grouped_require_binding_reassigned');
    if(ts.isIdentifier(n)&&!allow.has(n)&&!(n.text==='window'&&allowedDom.has(n))){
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
  process.stdout.write(JSON.stringify(main(compiler(),text,process.argv[2]===DOM_PROBE_OPTION))+'\n');
} catch(e) {
  process.stderr.write((e instanceof Refuse?e.message:'cjs_ast_invalid_input')+'\n');
  process.exitCode=1;
}
