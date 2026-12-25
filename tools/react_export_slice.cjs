'use strict';

/*
 * Read static ESM link names or reduce a strictly declarative re-export barrel. No evaluator, Resolver, Program, config discovery, or project import.
 * stdout: bounded JSON; stderr/exit 1: one fixed reason with no source text.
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
const WORKER_ARG='--framed-worker';
function environment() {
  const worker=process.argv.length===3&&process.argv[2]===WORKER_ARG;
  check(!process.env.NODE_PATH && !process.env.NODE_OPTIONS &&
        process.execArgv.length===0&&(process.argv.length===2||worker),'invalid_module_map_process_environment');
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
// Classify two known syntax roles, never a network operation. Returned nodes
// are object identities from this very SourceFile, not supplied spans. The
// original verifier still visits all enclosing expressions and function bodies.
function localMethodFetchTokens(ts, sf) {
  const no = () => new Set();
  const fetches = [], queue = [sf];
  let count = 0;
  while (queue.length) {
    const n = queue.pop();
    if (++count > MAX_NODES) return no();
    if ((ts.isStringLiteral(n) || ts.isNoSubstitutionTemplateLiteral(n)) && n.text === 'fetch') return no();
    if (ts.isIdentifier(n) && n.text === 'fetch') {
      if (n.getText(sf) !== 'fetch' || fetches.length >= 2) return no();
      fetches.push(n);
    }
    ts.forEachChild(n, c => { queue.push(c); });
  }
  if (fetches.length !== 2) return no();
  const binding = fetches.find(n => ts.isFunctionDeclaration(n.parent) && n.parent.name === n);
  const shorthand = fetches.find(n => ts.isShorthandPropertyAssignment(n.parent) && n.parent.name === n);
  if (!binding || !shorthand) return no();
  const fn = binding.parent, body = fn.parent, owner = body.parent, prop = shorthand.parent, object = prop.parent;
  if (!fn.body || fn.asteriskToken || fn.modifiers?.length || !ts.isBlock(body) ||
      !ts.isFunctionDeclaration(owner) || owner.parent !== sf || owner.body !== body ||
      prop.objectAssignmentInitializer || !ts.isObjectLiteralExpression(object) ||
      object.properties.length > 128) return no();
  const keys = new Set();
  for (const item of object.properties) {
    if (!ts.isShorthandPropertyAssignment(item) && !ts.isPropertyAssignment(item) && !ts.isGetAccessorDeclaration(item))
      return no();
    const key = item.name;
    if (!key || (!ts.isIdentifier(key) && !ts.isStringLiteral(key) && !ts.isNumericLiteral(key)) ||
        (key.text === 'fetch' && item !== prop) || keys.has(key.text)) return no();
    keys.add(key.text);
  }
  const consumer = object.parent;
  if (ts.isReturnStatement(consumer) && consumer.parent === body && consumer.expression === object)
    return new Set(fetches);
  // The only other permitted carrier is one simple, uninitialized direct-body
  // let, written exactly once to the literal and otherwise used only by bare
  // returns. Extra declarations, aliases, property reads and writes disqualify.
  if (!ts.isBinaryExpression(consumer) || consumer.right !== object ||
      consumer.operatorToken.kind !== ts.SyntaxKind.EqualsToken ||
      !ts.isIdentifier(consumer.left) || consumer.left.getText(sf) !== consumer.left.text ||
      !ts.isExpressionStatement(consumer.parent) || consumer.parent.parent !== body)
    return no();
  const carrier = consumer.left.text;
  const descendants = [owner];
  let foundDecl = false, foundReturn = false, inBody = 0;
  while (descendants.length) {
    const n = descendants.pop();
    if (++inBody > MAX_NODES) return no();
    if (ts.isIdentifier(n) && n.text === carrier && n !== consumer.left) {
      const decl = n.parent;
      if (n.getText(sf) !== carrier) return no();
      if (ts.isVariableDeclaration(decl) && decl.name === n && !decl.initializer && !decl.exclamationToken &&
          !decl.type && ts.isVariableDeclarationList(decl.parent) && decl.parent.declarations.length === 1 &&
          (decl.parent.flags & ts.NodeFlags.Let) && ts.isVariableStatement(decl.parent.parent) &&
          decl.parent.parent.parent === body && decl.end <= consumer.getStart(sf)) {
        if (foundDecl) return no();
        foundDecl = true;
      } else if (ts.isReturnStatement(decl) && decl.expression === n) {
        if (decl.parent === body && consumer.end <= decl.getStart(sf)) foundReturn = true;
      } else return no();
    }
    ts.forEachChild(n, c => { descendants.push(c); });
  }
  return foundDecl && foundReturn ? new Set(fetches) : no();
}


function localLazyCall(ts,n,text,sf) {
  const arg=n.arguments[0];
  check(!n.questionDotToken && !n.typeArguments && n.arguments.length===1 && arg && ts.isStringLiteral(arg),
        'local_lazy_import_literal_required');
  const lo=arg.getStart(sf), hi=arg.end, raw=text.slice(lo,hi), value=arg.text;
  check((raw === '"'+value+'"' || raw === "'"+value+"'") &&
        /^(?:[.]\/|(?:[.][.]\/){1,8})[A-Za-z0-9_][A-Za-z0-9_.\/-]{0,147}$/.test(value),
        'local_lazy_import_literal_required');
  return {node:n,value,lo,hi,sideEffect:false,importedNames:['*'],localLazy:true};
}
function authoredLazy(ts, source, kind) {
  const types={js:ts.ScriptKind.JS,jsx:ts.ScriptKind.JSX,ts:ts.ScriptKind.TS,tsx:ts.ScriptKind.TSX};
  const sf=ts.createSourceFile('authored.'+kind,source,ts.ScriptTarget.ES2022,true,types[kind]);
  check(Array.isArray(sf.parseDiagnostics) && sf.parseDiagnostics.length===0,'module_map_parse_failed');
  const pending=[sf], output=[];
  let count=0;
  while(pending.length){
    const node=pending.pop();
    check(++count<=MAX_NODES,'module_map_ast_budget');
    if(ts.isCallExpression(node)&&node.expression.kind===ts.SyntaxKind.ImportKeyword){
      output.push(localLazyCall(ts,node,source,sf).value);
      check(output.length<=10,'module_map_edge_budget');
      continue;
    }
    ts.forEachChild(node,c=>{pending.push(c);});
  }
  return output.sort();
}

function analyze(ts, text, limit = MAX_EDGES, localFetchBinding = false, localProjectLazy = false) {
  let sf;
  try {
    sf = ts.createSourceFile('input.js', text, ts.ScriptTarget.ES2022, true, ts.ScriptKind.JS);
  } catch (_) {
    throw new Refuse('module_map_parse_failed');
  }
  check(Array.isArray(sf.parseDiagnostics) && sf.parseDiagnostics.length === 0,
        'module_map_parse_failed');
  const localFetchTokens = localFetchBinding ? localMethodFetchTokens(ts,sf) : new Set();
  const pending = [sf], result = [];
  let count = 0, lazyCount = 0;
  while (pending.length) {
    const n = pending.pop();
    check(++count <= MAX_NODES, 'module_map_ast_budget');
    if (ts.isCallExpression(n) && n.expression.kind === ts.SyntaxKind.ImportKeyword) {
      // Permit only a known, relative, single string. The caller binds it to a
      // real ZIP file and links every module it can load. No live URLs/options.
      check(localProjectLazy && ++lazyCount<=10,'runtime_import_not_supported');
      result.push(localLazyCall(ts,n,text,sf));
      check(result.length <= limit, 'module_map_edge_budget');
      continue; // children are precisely the keyword and literal checked above
    }
    if (ts.isImportEqualsDeclaration(n) || ts.isImportTypeNode(n) ||
        n.kind === ts.SyntaxKind.ImportKeyword ||
        (ts.isMetaProperty(n) && n.keywordToken === ts.SyntaxKind.ImportKeyword)) {
      throw new Refuse('runtime_import_not_supported');
    }
    if (ts.isIdentifier(n) && DENIED.has(n.text) && !localFetchTokens.has(n)) {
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
  return validateRequest(b.subarray(0,len));
}
function validateRequest(b) {
  check(Buffer.isBuffer(b)&&b.length>0&&b.length<=MAX_WIRE,'export_slice_wire_budget');
  for (let i=0;i<b.length;i++) check(b[i]>0 && b[i]<127,'export_slice_ascii_required');
  let q;
  try { q=JSON.parse(b.toString('ascii')); }
  catch (_) { throw new Refuse('export_slice_invalid_request'); }
  check(q && typeof q==='object' && !Array.isArray(q) &&
        Object.keys(q).every(k=>['source','mode','names','sources','localFetchBinding','localProjectLazy','spans','authoredKind'].includes(k)), 'export_slice_invalid_request');
  const mode=q.mode===undefined?'slice':q.mode;
  if(mode==='authored-local-lazy'){
    check(typeof q.source==='string' && q.source.length<=MAX_INPUT &&
          !/[\u0000-\u0008\u000b\u000c\u000e-\u001f]/.test(q.source) &&
          ['js','jsx','ts','tsx'].includes(q.authoredKind) &&
          Object.keys(q).every(k=>['source','mode','authoredKind'].includes(k)),'export_slice_invalid_request');
    return {source:q.source,mode,authoredKind:q.authoredKind};
  }
  check(q.authoredKind===undefined && typeof q.source==='string' && q.source.length<=MAX_INPUT &&
        /^[\t\r\n\x20-\x7e]*$/.test(q.source), 'export_slice_ascii_or_source_budget');
  check(q.localFetchBinding===undefined || (mode==='links' && typeof q.localFetchBinding==='boolean'),
        'export_slice_invalid_request');
  check(q.localProjectLazy===undefined || (mode==='links' && q.localProjectLazy===true && !q.localFetchBinding),
        'export_slice_invalid_request');
  if(mode==='esm-comment-spans'){
    check(q.names===undefined && q.sources===undefined && Array.isArray(q.spans) && q.spans.length>0 && q.spans.length<=64 &&
          q.spans.every(s=>Array.isArray(s) && s.length===2 && s.every(Number.isSafeInteger) &&
                        0<=s[0] && s[0]<s[1] && s[1]<=q.source.length),'export_slice_invalid_request');
    return {source:q.source,mode,spans:q.spans};
  }
  check(q.spans===undefined,'export_slice_invalid_request');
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
  return {source:q.source, mode, names:q.names, sources:q.sources, localFetchBinding:q.localFetchBinding===true,
          localProjectLazy:q.localProjectLazy===true};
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

function commentSpans(ts,source,spans){
  const result={allCommentOnly:false,spanCount:spans.length};
  const sf=ts.createSourceFile('input.mjs',source,ts.ScriptTarget.ES2022,true,ts.ScriptKind.JS);
  if(sf.parseDiagnostics.length!==0 || !sf.externalModuleIndicator ||
     !sf.statements.some(n=>ts.isImportDeclaration(n)||ts.isExportDeclaration(n)||ts.isExportAssignment(n)&&!n.isExportEquals||
                         n.modifiers?.some(m=>m.kind===ts.SyntaxKind.ExportKeyword)))return result;
  const pending=[sf],anchors=new Set(), found=new Set();
  let count=0;
  while(pending.length){
    const n=pending.pop();
    check(++count<=MAX_NODES,'module_map_ast_budget');
    if(n!==sf){
      const pos=n.getFullStart(),start=n.getStart(sf);
      if(pos<start && !anchors.has(pos) && spans.some(([a,z],i)=>!found.has(i)&&pos<=a&&z<=start)){
        anchors.add(pos);
        const ranges=[...(ts.getLeadingCommentRanges(source,pos)||[]),...(ts.getTrailingCommentRanges(source,pos)||[])];
        for(const r of ranges){
          if(r.pos<pos||r.end>start||(r.kind!==ts.SyntaxKind.SingleLineCommentTrivia&&r.kind!==ts.SyntaxKind.MultiLineCommentTrivia))continue;
          spans.forEach(([a,z],i)=>{if(r.pos<=a&&z<=r.end)found.add(i);});
        }
        if(found.size===spans.length){result.allCommentOnly=true;return result;}
      }
    }
    // Literal/template and JSX text is code, not a source of trivia anchors.
    if(ts.isTemplateExpression(n)||ts.isJsxElement(n)||ts.isJsxSelfClosingElement(n)||ts.isJsxFragment(n))continue;
    for(const c of n.getChildren(sf))pending.push(c);
  }
  return result;
}

function outputFor(ts,q) {
  if(q.mode==='esm-comment-spans')return commentSpans(ts,q.source,q.spans);
  if(q.mode==='authored-local-lazy')return authoredLazy(ts,q.source,q.authoredKind);
  const result=analyze(ts,q.source,q.mode==='links'?MAX_EDGES:4096,q.localFetchBinding,q.localProjectLazy);
  return q.mode==='links'?result.links.map(({node,...link})=>link):
    q.mode==='star-index'?starBarrel(ts,result).map(x=>x.value):
    q.mode==='star-select'?reduceStars(ts,q.source,result,q.names,q.sources):
    reduceBarrel(ts,q.source,q.names,result);
}

const MAX_WORKER_CALLS=400, MAX_WORKER_IN=128*1024**2, MAX_WORKER_OUT=32*1024**2;
const MAX_FRAMED_RESULT=1500001; // one status byte + unchanged caller's bounded JSON
function readExact(count,allowBoundaryEof) {
  const out=Buffer.allocUnsafe(count);
  let offset=0;
  while(offset<count){
    const n=fs.readSync(0,out,offset,count-offset,null);
    if(!n){
      if(!offset&&allowBoundaryEof)return null;
      throw new Refuse('export_worker_truncated_frame');
    }
    offset+=n;
  }
  return out;
}
function writeExact(buffer){
  let offset=0;
  while(offset<buffer.length){
    const n=fs.writeSync(1,buffer,offset,buffer.length-offset,null);
    check(n>0,'export_worker_output_failed');
    offset+=n;
  }
}
function worker(ts) {
  let count=0, received=0, sent=0;
  for(;;){
    const head=readExact(4,true);
    if(!head)return;
    const size=head.readUInt32BE(0);
    check(size>0&&size<=MAX_WIRE,'export_worker_frame_budget');
    received+=4+size;
    check(++count<=MAX_WORKER_CALLS&&received<=MAX_WORKER_IN,'export_worker_input_budget');
    // Invalid request syntax/schema is a protocol failure, not a refusal frame.
    const q=validateRequest(readExact(size,false));
    let status=0, data;
    try{
      data=JSON.stringify(outputFor(ts,q));
    } catch(e){
      if(!(e instanceof Refuse)||!/^([a-z][a-z0-9_]{1,100})$/.test(e.message)||e.message.includes('_budget'))throw e;
      status=1;data=e.message;
    }
    check(typeof data==='string','export_worker_internal_failure');
    const bytes=Buffer.from(data,'utf8'), length=bytes.length+1;
    sent+=4+length;
    check(length<=MAX_FRAMED_RESULT&&sent<=MAX_WORKER_OUT,'export_worker_output_budget');
    const header=Buffer.allocUnsafe(5);
    header.writeUInt32BE(length,0);header[4]=status;
    writeExact(header);writeExact(bytes);
  }
}

try {
  environment();
  if(process.argv[2]===WORKER_ARG)worker(compiler());
  else {
    const q=readRequest(),output=outputFor(compiler(),q);
    process.stdout.write(JSON.stringify(output)+'\n');
  }
} catch (e) {
  process.stderr.write((e instanceof Refuse?e.message:'export_slice_internal_failure')+'\n');
  process.exitCode=1;
}
