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

function scan(ts, text, ext) {
  const sf = ts.createSourceFile('source'+ext,text,ts.ScriptTarget.ES2022,true,
      ext==='.tsx'?ts.ScriptKind.TSX:ext==='.jsx'||ext==='.js'?ts.ScriptKind.JSX:ts.ScriptKind.TS);
  const values=[], unresolved=[];
  const issue=(node,reason)=>{
    const line=sf.getLineAndCharacterOfPosition(node.getStart(sf)).line+1;
    if(unresolved.length>=64) throw new Refuse('class_facts_ast_budget');
    unresolved.push({line,reason});
  };
  if(sf.parseDiagnostics.length) {
    for(const d of sf.parseDiagnostics.slice(0,12))
      unresolved.push({line:sf.getLineAndCharacterOfPosition(d.start||0).line+1,reason:'class_source_parse_failed'});
    return {values,unresolved};
  }
  const fuse=(left,right)=>{
    if(!left||!right||left.length*right.length>64) return null;
    const out=left.flatMap(a=>right.map(b=>a+b));
    return out.some(s=>s.length>4096)?null:[...new Set(out)];
  };
  const union=(left,right)=>left&&right&&left.length+right.length<=64?[...new Set([...left,...right])]:null;
  function finite(x, depth=0) {
    if(!x||depth>12) return null;
    const next=(n)=>finite(n,depth+1);
    if(ts.isStringLiteral(x)||ts.isNoSubstitutionTemplateLiteral(x)) return [x.text];
    if(x.kind===ts.SyntaxKind.NullKeyword||x.kind===ts.SyntaxKind.FalseKeyword) return [''];
    if(ts.isParenthesizedExpression(x)||ts.isAsExpression(x)||ts.isNonNullExpression(x)) return next(x.expression);
    if(ts.isConditionalExpression(x)) return union(next(x.whenTrue),next(x.whenFalse));
    if(ts.isBinaryExpression(x)) {
      if(x.operatorToken.kind===ts.SyntaxKind.PlusToken) {
        const a=next(x.left),b=next(x.right);
        return a?.length===1&&b?.length===1&&a[0]&&b[0]?fuse(a,b):null;
      }
      if(x.operatorToken.kind===ts.SyntaxKind.AmpersandAmpersandToken && (
          x.left.kind===ts.SyntaxKind.TrueKeyword || ts.isPrefixUnaryExpression(x.left)&&x.left.operator===ts.SyntaxKind.ExclamationToken ||
          ts.isBinaryExpression(x.left)&&[ts.SyntaxKind.EqualsEqualsEqualsToken,ts.SyntaxKind.ExclamationEqualsEqualsToken,
          ts.SyntaxKind.LessThanToken,ts.SyntaxKind.GreaterThanToken,ts.SyntaxKind.LessThanEqualsToken,ts.SyntaxKind.GreaterThanEqualsToken].includes(x.left.operatorToken.kind)
      )) return union([''],next(x.right));
      return null;
    }
    if(ts.isTemplateExpression(x)) {
      let out=[x.head.text], prior=x.head.text;
      for(const span of x.templateSpans) {
        const tail=span.literal.text, end=span.literal.kind===ts.SyntaxKind.TemplateTail;
        if((prior? !/\s$/.test(prior) : span!==x.templateSpans[0]) ||
           (tail? !/^\s/.test(tail) : !end)) return null;
        out=fuse(fuse(out,next(span.expression)),[tail]);
        if(!out)return null;
        prior=tail;
      }
      return out;
    }
    return null;
  }
  const isClass=(n)=>n&&(ts.isIdentifier(n)||ts.isStringLiteral(n))&&['className','class'].includes(n.text);
  function record(node, options) {
    if(!options||options.some(v=>v.length>4096)) {issue(node,'class_expression_not_finite');return;}
    const line=sf.getLineAndCharacterOfPosition(node.getStart(sf)).line+1;
    if(values.length>=512) throw new Refuse('class_facts_ast_budget');
    for(const v of options) values.push({line,value:v});
  }
  const pending=[sf];
  let visits=0;
  while(pending.length) {
    const n=pending.pop();
    if(++visits>150000) throw new Refuse('class_facts_ast_budget');
    if(ts.isJsxAttribute(n)&&isClass(n.name)) {
      const x=n.initializer;
      if(x&&ts.isStringLiteral(x)) record(n,[x.text]);
      else if(x&&ts.isJsxExpression(x)) record(n,finite(x.expression));
      else issue(n,'class_expression_not_finite');
    } else if(ts.isJsxSpreadAttribute(n)) issue(n,'class_jsx_spread_unverified');
    else if(ts.isPropertyAssignment(n)&&isClass(n.name)) record(n,finite(n.initializer));
    else if(ts.isShorthandPropertyAssignment(n)&&isClass(n.name)) issue(n,'class_expression_not_finite');
    else if(ts.isBinaryExpression(n)&&ts.isPropertyAccessExpression(n.left)&&isClass(n.left.name)) {
      if(n.operatorToken.kind===ts.SyntaxKind.EqualsToken) record(n,finite(n.right));
      else if(n.operatorToken.kind===ts.SyntaxKind.PlusEqualsToken) issue(n,'class_mutation_unverified');
    } else if(ts.isCallExpression(n)&&ts.isPropertyAccessExpression(n.expression)) {
      const p=n.expression, base=p.expression;
      if(p.name.text==='setAttribute'&&n.arguments.length>=2&&isClass(n.arguments[0])) record(n,finite(n.arguments[1]));
      else if(ts.isPropertyAccessExpression(base)&&base.name.text==='classList') {
        const method=p.name.text;
        if (['add','remove','toggle','replace','contains'].includes(method))
          for(const arg of (method==='toggle'||method==='contains'?n.arguments.slice(0,1):n.arguments)) record(n,finite(arg));
        else issue(n,'class_mutation_unverified');
      }
    }
    ts.forEachChild(n,c=>{pending.push(c);});
  }
  return {values,unresolved};
}

try {
  environment();
  const bytes=Buffer.alloc(1536*1024+1);
  let size=0;
  for(;;) {
    const used=fs.readSync(0,bytes,size,bytes.length-size,null);
    if(!used)break;
    size+=used;
    check(size<bytes.length,'class_facts_wire_budget');
  }
  const files=JSON.parse(bytes.toString('utf8',0,size));
  check(Array.isArray(files)&&files.length<=120,'class_facts_input_invalid');
  const ts=compiler();
  const output=files.map(row=>{
    check(row&&typeof row.text==='string'&&row.text.length<=262144&&['.tsx','.jsx','.ts','.js','.mjs'].includes(row.ext),
          'class_facts_input_invalid');
    return scan(ts,row.text,row.ext);
  });
  const out=JSON.stringify(output);
  check(out.length<=512*1024,'class_facts_output_budget');
  process.stdout.write(out);
} catch(e) {
  process.stderr.write((e instanceof Refuse?e.message:'class_facts_parser_failed')+'\n');
  process.exitCode=1;
}
