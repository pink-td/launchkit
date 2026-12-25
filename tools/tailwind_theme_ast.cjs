'use strict';

/*
 * Map only the static module specifiers in the bounded result of a local ESM
 * transform. No evaluator, Resolver, Program, config discovery, or project import.
 * stdout: a JSON array; stderr/exit 1: one fixed reason with no source text.
 */
const fs = require('node:fs');
const path = require('node:path');
const {createHash} = require('node:crypto');

const ROOT = path.resolve(__dirname, '..');
const {dependencyRoot, dependencyPath} = require('./source_preview_dependencies.cjs');
const DEP_ROOT = dependencyRoot(ROOT);
const TS_ROOT = dependencyPath(ROOT, 'node_modules', 'typescript');
const TS_MAIN = path.join(TS_ROOT, 'lib', 'typescript.js');
const TS_PKG = path.join(TS_ROOT, 'package.json');
const MAX_INPUT = 1024 * 1024;
const MAX_EDGES = 100;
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

function parse(ts,text) {
  const sf=ts.createSourceFile('theme.js',text,ts.ScriptTarget.ES2022,true,ts.ScriptKind.JS);
  check(sf.parseDiagnostics.length===0,'theme_parse_failed');
  const st=sf.statements;
  const name=(x)=>x&&(ts.isIdentifier(x)||ts.isStringLiteral(x)||ts.isNumericLiteral(x))?x.text:null;
  const binding=st.length===1?st[0]:st.length===2&&ts.isExpressionStatement(st[0])&&
    ts.isStringLiteral(st[0].expression)&&st[0].expression.text==='use strict'?st[1]:null;
  check(binding,'theme_expected_single_literal_export');
  let body;
  if(ts.isExportAssignment(binding)&&!binding.isExportEquals) body=binding.expression;
  if(ts.isExpressionStatement(binding)) {
    const a=binding.expression;
    if(ts.isBinaryExpression(a)&&a.operatorToken.kind===ts.SyntaxKind.EqualsToken&&
       ts.isPropertyAccessExpression(a.left)&&ts.isIdentifier(a.left.expression)&&
       a.left.expression.text==='module'&&a.left.name.text==='exports') body=a.right;
  }
  check(body&&ts.isObjectLiteralExpression(body),'theme_expected_single_literal_export');
  let total=0;
  function literal(n,depth=0) {
    check(depth<=8&&++total<=1400,'theme_literal_budget');
    if(ts.isObjectLiteralExpression(n)) {
      const out=Object.create(null);
      for(const el of n.properties) {
        check(ts.isPropertyAssignment(el),'theme_nonliteral_property');
        const k=name(el.name);
        check(k&&/^[A-Za-z0-9_.-]{1,80}$/.test(k)&&!['__proto__','prototype','constructor'].includes(k)&&!Object.hasOwn(out,k),
             'theme_unsafe_or_duplicate_key');
        out[k]=literal(el.initializer,depth+1);
      }
      return out;
    }
    if(ts.isArrayLiteralExpression(n)) {
      check(n.elements.length<=220,'theme_literal_budget');
      return Array.from(n.elements,x=>literal(x,depth+1));
    }
    if(ts.isStringLiteral(n)||ts.isNoSubstitutionTemplateLiteral(n)) {
      // A static template config is intentionally not admitted.
      check(ts.isStringLiteral(n)&&n.text.length<=220&&/^[\x20-\x7e]*$/.test(n.text)&&
        !n.getText(sf).includes('\\'),'theme_unsafe_literal_string');
      return n.text;
    }
    if(ts.isNumericLiteral(n)&&/^(?:0|[1-9][0-9]{0,5})(?:\.[0-9]{1,4})?$/.test(n.getText(sf))) return Number(n.text);
    if(n.kind===ts.SyntaxKind.NullKeyword)return null;
    if(n.kind===ts.SyntaxKind.TrueKeyword||n.kind===ts.SyntaxKind.FalseKeyword)return n.kind===ts.SyntaxKind.TrueKeyword;
    throw new Refuse('theme_nonliteral_value');
  }
  return literal(body);
}

try {
  environment();
  const b=Buffer.alloc(48*1024+1);
  let i=0;
  for(;;){
    const n=fs.readSync(0,b,i,b.length-i,null);
    if(!n)break;
    i+=n;
    check(i<b.length,'theme_literal_budget');
  }
  const output=JSON.stringify(parse(compiler(),b.toString('utf8',0,i)));
  check(output.length<64*1024,'theme_literal_budget');
  process.stdout.write(output);
} catch(e) {
  process.stderr.write((e instanceof Refuse?e.message:'theme_ast_unavailable')+'\n');
  process.exitCode=1;
}
