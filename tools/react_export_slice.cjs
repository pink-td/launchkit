'use strict';

/*
 * Read static ESM link names or reduce a strictly declarative re-export barrel. No evaluator, Resolver, Program, config discovery, or project import.
 * stdout: bounded JSON; stderr/exit 1: one fixed reason with no source text.
 */
const fs = require('node:fs');
const path = require('node:path');
const {createHash} = require('node:crypto');

const ROOT = path.resolve(__dirname, '..');
const TS_ROOT = path.join(ROOT, 'node_modules', 'typescript');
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
function analyze(ts, text, limit = MAX_EDGES) {
  let sf;
  try {
    sf = ts.createSourceFile('input.js', text, ts.ScriptTarget.ES2022, true, ts.ScriptKind.JS);
  } catch (_) {
    throw new Refuse('module_map_parse_failed');
  }
  check(Array.isArray(sf.parseDiagnostics) && sf.parseDiagnostics.length === 0,
        'module_map_parse_failed');
  const pending = [sf], result = [];
  let count = 0;
  while (pending.length) {
    const n = pending.pop();
    check(++count <= MAX_NODES, 'module_map_ast_budget');
    if (ts.isImportEqualsDeclaration(n) || ts.isImportTypeNode(n) ||
        n.kind === ts.SyntaxKind.ImportKeyword ||
        (ts.isMetaProperty(n) && n.keywordToken === ts.SyntaxKind.ImportKeyword) ||
        (ts.isCallExpression(n) && n.expression.kind === ts.SyntaxKind.ImportKeyword)) {
      throw new Refuse('runtime_import_not_supported');
    }
    if (ts.isIdentifier(n) && DENIED.has(n.text)) {
      throw new Refuse('host_or_remote_runtime_dependency');
    }
    if (ts.isElementAccessExpression(n) && n.argumentExpression &&
        (ts.isStringLiteral(n.argumentExpression) || ts.isNoSubstitutionTemplateLiteral(n.argumentExpression)) &&
        DENIED.has(n.argumentExpression.text)) {
      throw new Refuse('host_or_remote_runtime_dependency');
    }
    const i = ts.isImportDeclaration(n), e = ts.isExportDeclaration(n);
    const spec = i || e ? n.moduleSpecifier : undefined;
    if (spec) {
      check(n.parent === sf && ts.isStringLiteral(spec) && !n.attributes && !n.assertClause &&
            !(i && n.importClause?.isTypeOnly) && !(e && n.isTypeOnly), 'static_import_literal_required');
      const lo = spec.getStart(sf), hi = spec.end;
      const raw = text.slice(lo, hi);
      check(hi > lo + 2 && raw.length <= 167 &&
            (raw[0] === '"' || raw[0] === "'") && raw.at(-1) === raw[0] &&
            raw.slice(1, -1) === spec.text && !raw.includes('\\'), 'static_import_literal_required');
      const names = linkNames(ts, n);
      result.push({node: n, value: spec.text, lo, hi, sideEffect: i && !n.importClause,
                   importedNames: names});
      check(result.length <= limit, 'module_map_edge_budget');
    }
    // AST visitor sees expressions inside template substitutions but does not
    // treat literal chunks, regex contents or slash-as-division as module names.
    ts.forEachChild(n, c => { pending.push(c); });
  }
  return {sf, links: result.sort((l, r) => l.lo - r.lo)};
}

const STAR_MAX=400, STAR_BYTES=3*1024*1024;
const MAX_WIRE = 2 * STAR_BYTES + MAX_INPUT + 65536;
const NAME = /^[A-Za-z_$][A-Za-z0-9_$]{0,127}$/;
function readRequest() {
  const b = Buffer.allocUnsafe(MAX_WIRE + 1);
  let len = 0;
  for (;;) {
    const n = fs.readSync(0, b, len, Math.min(65536, b.length - len), null);
    if (!n) break;
    len += n;
    check(len <= MAX_WIRE, 'export_slice_wire_budget');
  }
  for (let i=0;i<len;i++) check(b[i]>0 && b[i]<127,'export_slice_ascii_required');
  let q;
  try { q=JSON.parse(b.toString('ascii',0,len)); }
  catch (_) { throw new Refuse('export_slice_invalid_request'); }
  check(q && typeof q==='object' && !Array.isArray(q) &&
        Object.keys(q).every(k=>['source','mode','names','sources'].includes(k)), 'export_slice_invalid_request');
  check(typeof q.source==='string' && q.source.length<=MAX_INPUT &&
        /^[\t\r\n\x20-\x7e]*$/.test(q.source), 'export_slice_ascii_or_source_budget');
  const mode=q.mode===undefined?'slice':q.mode;
  if (mode==='links'||mode==='star-index') {
    check(q.names===undefined && q.sources===undefined,'export_slice_invalid_request');
  } else {
    check(['slice','star-select'].includes(mode) && Array.isArray(q.names) && q.names.length>0 && q.names.length<=100 &&
          q.names.every(n=>typeof n==='string' && NAME.test(n)) && new Set(q.names).size===q.names.length,
          'export_slice_invalid_request');
    if (mode==='slice') check(q.sources===undefined,'export_slice_invalid_request');
    else {
      check(q.sources && typeof q.sources==='object' && !Array.isArray(q.sources) &&
            Object.keys(q.sources).length>0 && Object.keys(q.sources).length<=STAR_MAX &&
            Object.values(q.sources).every(x=>typeof x==='string' && x.length<=MAX_INPUT),
            'export_star_source_budget');
      check(Object.values(q.sources).reduce((s,x)=>s+x.length,0)<=STAR_BYTES,'export_star_source_budget');
    }
  }
  return {source:q.source, mode, names:q.names, sources:q.sources};
}
function word(ts, node) {
  check(node && ts.isIdentifier(node) && NAME.test(node.text), 'unsupported_module_export_name');
  return node.text;
}
function named(ts, binding) {
  check(!binding.isTypeOnly,'static_import_literal_required');
  return word(ts,binding.propertyName || binding.name);
}
function linkNames(ts, n) {
  const out=[];
  if (ts.isImportDeclaration(n)) {
    const c=n.importClause;
    if (!c) return ['*'];
    if (c.name) out.push('default');
    const b=c.namedBindings;
    if (b && ts.isNamespaceImport(b)) return ['*'];
    if (b) {
      check(ts.isNamedImports(b), 'unsupported_import_binding');
      if (!b.elements.length && !out.length) return ['*'];
      for (const e of b.elements) out.push(named(ts,e));
    }
  } else {
    const c=n.exportClause;
    if (!c || ts.isNamespaceExport(c)) return ['*'];
    check(ts.isNamedExports(c), 'unsupported_export_binding');
    if (!c.elements.length) return ['*'];
    for (const e of c.elements) out.push(named(ts,e));
  }
  check(out.length<=1000,'export_slice_name_budget');
  return Array.from(new Set(out));
}
function reduceBarrel(ts, source, requested, analysis) {
  const {sf,links}=analysis;
  check(sf.statements.length>0 && sf.statements.length<=4096,'export_slice_barrel_budget');
  const byNode=new Map(links.map(x=>[x.node,x])), locals=new Map();
  const names=new Set(), wanted=new Set(requested), spans=[], lines=[];
  const quote=(x)=>source.slice(x.lo,x.hi);
  const collect=(name,importedName,x)=>{
    check(!names.has(name),'ambiguous_barrel_export');
    names.add(name);
    if (!wanted.has(name)) return null;
    spans.push({name,importedName,value:x.value,lo:x.lo,hi:x.hi});
    if (importedName==='*') {
      lines.push('export * as '+name+' from '+quote(x)+';');
      return null;
    }
    return importedName===name?name:importedName+' as '+name;
  };
  for (const stmt of sf.statements) {
    if (!ts.isImportDeclaration(stmt)) continue;
    const link=byNode.get(stmt), clause=stmt.importClause, bindings=clause?.namedBindings;
    check(link && clause && !clause.name && bindings && ts.isNamespaceImport(bindings),
          'not_an_exact_reexport_barrel');
    const id=word(ts,bindings.name);
    check(!locals.has(id),'ambiguous_barrel_import');
    locals.set(id,link);
  }
  for (const stmt of sf.statements) {
    if (ts.isImportDeclaration(stmt)) continue;
    check(ts.isExportDeclaration(stmt) && !stmt.isTypeOnly && stmt.exportClause &&
          !stmt.attributes && !stmt.assertClause,'not_an_exact_reexport_barrel');
    const c=stmt.exportClause, x=byNode.get(stmt), retained=[];
    if (ts.isNamespaceExport(c)) {
      check(x,'not_an_exact_reexport_barrel');
      collect(word(ts,c.name),'*',x);
    } else {
      check(ts.isNamedExports(c) && c.elements.length>0,'not_an_exact_reexport_barrel');
      for (const e of c.elements) {
        const imported=named(ts,e), name=word(ts,e.name);
        if (!x) {
          check(locals.has(imported),'not_an_exact_reexport_barrel');
          collect(name,'*',locals.get(imported));
        } else {
          const part=collect(name,imported,x);
          if (part) retained.push(part);
        }
      }
      if (retained.length) lines.push('export { '+retained.join(', ')+' } from '+quote(x)+';');
    }
  }
  check(spans.length===requested.length,'barrel_export_not_found');
  const prefix=source.slice(0,sf.statements[0].getStart(sf));
  check(prefix.length<=16000,'export_slice_leading_notice_budget');
  return {source:prefix+lines.join('\n')+'\n',spans};
}


const LOCAL_MJS=/^\.(?:\/[A-Za-z0-9_.-]{1,80})*\/[A-Za-z0-9_.-]{1,80}\.mjs$/;
function starBarrel(ts,a) {
  const {sf,links}=a;
  check(links.length>0 && links.length<=STAR_MAX && sf.statements.length===links.length,
        'not_an_exact_star_barrel');
  const seen=new Set();
  for (const x of links) {
    check(ts.isExportDeclaration(x.node) && !x.node.exportClause &&
          LOCAL_MJS.test(x.value) && !x.value.split('/').slice(1).some(p=>p==='.'||p==='..') &&
          !seen.has(x.value),'not_an_exact_star_barrel');
    seen.add(x.value);
  }
  return links;
}
function declaredExports(ts,text) {
  // Inspect all declarations with a pinned parser, not by matching file names
  // or guessing that the visible package subpath implements an export.
  const sf=ts.createSourceFile('member.mjs',text,ts.ScriptTarget.ES2022,false,ts.ScriptKind.JS);
  check(sf.parseDiagnostics.length===0 && sf.statements.length<=2400,'star_export_member_parse_failed');
  const names=new Set(), take=(s)=>{check(!names.has(s),'ambiguous_star_export_member');names.add(s);};
  const mods=(s,k)=>s.modifiers?.some(m=>m.kind===k);
  for (const s of sf.statements) {
    if (ts.isExportDeclaration(s)) {
      const ex=s.exportClause;
      check(ex && !s.attributes && !s.assertClause && !s.isTypeOnly,'compound_star_exports_not_supported');
      if (ts.isNamespaceExport(ex)) take(word(ts,ex.name));
      else {
        check(ts.isNamedExports(ex),'compound_star_exports_not_supported');
        for (const n of ex.elements) take(word(ts,n.name));
      }
    } else if (ts.isExportAssignment(s)) {
      check(!s.isExportEquals,'compound_star_exports_not_supported');
      take('default');
    } else if (mods(s,ts.SyntaxKind.ExportKeyword)) {
      if (mods(s,ts.SyntaxKind.DefaultKeyword)) take('default');
      else if (ts.isVariableStatement(s)) for(const x of s.declarationList.declarations) take(word(ts,x.name));
      else if (ts.isClassDeclaration(s)||ts.isFunctionDeclaration(s)) take(word(ts,s.name));
      else throw new Refuse('compound_star_exports_not_supported');
    }
  }
  return names;
}
function reduceStars(ts,source,analysis,requested,sources) {
  const links=starBarrel(ts,analysis);
  check(Object.keys(sources).length===links.length && requested.every(x=>x!=='default'),
        'star_source_inventory_incomplete');
  const hits=new Map(), wanted=new Set(requested);
  for (const x of links) {
    check(Object.hasOwn(sources,x.value),'star_source_inventory_incomplete');
    for (const n of declaredExports(ts,sources[x.value])) if (wanted.has(n)) {
      check(!hits.has(n),'ambiguous_star_export');
      hits.set(n,x);
    }
  }
  check(hits.size===wanted.size,'star_export_not_found');
  const prefix=source.slice(0,analysis.sf.statements[0].getStart(analysis.sf));
  check(prefix.length<=16000,'export_slice_leading_notice_budget');
  return {
    source:prefix+requested.map(n=>'export { '+n+' } from '+source.slice(hits.get(n).lo,hits.get(n).hi)+';').join('\n')+'\n',
    spans:requested.map(n=>({name:n,importedName:n,value:hits.get(n).value,lo:hits.get(n).lo,hi:hits.get(n).hi}))
  };
}

try {
  environment();
  const q=readRequest(), ts=compiler(), result=analyze(ts,q.source,q.mode==='links'?MAX_EDGES:4096);
  const output=q.mode==='links'?result.links.map(({node,...link})=>link):
    q.mode==='star-index'?starBarrel(ts,result).map(x=>x.value):
    q.mode==='star-select'?reduceStars(ts,q.source,result,q.names,q.sources):
    reduceBarrel(ts,q.source,q.names,result);
  process.stdout.write(JSON.stringify(output)+'\n');
} catch (e) {
  process.stderr.write((e instanceof Refuse?e.message:'export_slice_internal_failure')+'\n');
  process.exitCode=1;
}
