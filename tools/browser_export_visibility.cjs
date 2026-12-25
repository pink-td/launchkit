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

/* Syntax-only closed-world projection of unanimous, finite named demands.
 * Caller must verify exact package integrity, ESM and sideEffects:false; this
 * process never resolves/loads input modules. The output still requires the
 * unmodified strict browser graph verifier. */
const NAME = /^[A-Za-z_$][A-Za-z0-9_$]{0,119}$/;
const refuse = (reason) => { throw new Refuse('export_visibility_' + reason); };
const PRODUCTION_REACT18 = Object.freeze({
  'react.mjs': '0b697bc60e6244effe551851fd7bc0a7f75ddbd83d841e55da392a962bd0871c',
  'react-runtime.mjs': '9d95f54fb2bb7ef36fb2d560a9cb3d0b5080c99cb982fcef5a8ff75990f2cfb1',
  'react-dom.mjs': '563c2e164468b29220ddcbd2908e5373f2e49462acef3dc87916ed834c06e042',
  'react-runtime-dom.mjs': 'd5946acd5543cfaf97f06fdd7669d5c2f82be51027b7f68d8ad8982aa933eb97',
  'PROVENANCE.json': 'd4f2212df00144098b874b6ca39dc28c52a71041cc4beb943d5d83f63f404572'
});
function verifyProductionReact18() {
  for (const [file, expected] of Object.entries(PRODUCTION_REACT18)) {
    const full = local(path.join(ROOT, 'tools', 'vendor_local_react18', file), 'export_visibility_unpinned_react_runtime');
    const meta = fs.statSync(full);
    if (!meta.isFile() || !meta.size || meta.size > 1024 * 1024) refuse('unpinned_react_runtime');
    const bytes = fs.readFileSync(full);
    if (bytes.length !== meta.size || createHash('sha256').update(bytes).digest('hex') !== expected)
      refuse('unpinned_react_runtime');
  }
}
function compactBundlerMode(ts, text) {
  const sf = ts.createSourceFile('before-mode.js', text, ts.ScriptTarget.ES2022, true, ts.ScriptKind.JS);
  if (sf.parseDiagnostics.length || !ts.isExternalModule(sf)) refuse('not_unambiguous_esm');
  const bareName = (node, name) => ts.isIdentifier(node) && node.text === name && node.getText(sf) === name;
  const access = (node, name) => ts.isPropertyAccessExpression(node) && !node.questionDotToken && bareName(node.name, name);
  function modeEnv(node) {
    return access(node, 'env') && ts.isMetaProperty(node.expression) &&
      node.expression.keywordToken === ts.SyntaxKind.ImportKeyword && bareName(node.expression.name, 'meta');
  }
  function matches(node) {
    if (!ts.isBinaryExpression(node) || node.operatorToken.kind !== ts.SyntaxKind.ExclamationEqualsEqualsToken ||
        !ts.isStringLiteral(node.right) || node.right.text !== 'production' ||
        !/^(['"])production\1$/.test(node.right.getText(sf)) ||
        !ts.isParenthesizedExpression(node.left)) return false;
    const a = node.left.expression;
    if (!ts.isConditionalExpression(a) || !modeEnv(a.condition) ||
        !access(a.whenTrue, 'MODE') || !modeEnv(a.whenTrue.expression)) return false;
    return bareName(a.whenFalse, 'undefined') || (ts.isVoidExpression(a.whenFalse) &&
      ts.isNumericLiteral(a.whenFalse.expression) && a.whenFalse.expression.getText(sf) === '0');
  }
  const edits = [], queue = [sf];
  let visits = 0;
  while (queue.length) {
    if (++visits > MAX_NODES) refuse('node_budget');
    const n = queue.pop();
    if (matches(n)) {
      if (edits.length >= 128) refuse('bundler_mode_guard_budget');
      const lo = n.getStart(sf), hi = n.end;
      edits.push({lo, hi, replacement: ' false ' + text.slice(lo, hi).replace(/[^\r\n]/g, ' ')});
      continue;
    }
    ts.forEachChild(n, child => { queue.push(child); });
  }
  if (!edits.length) return {text, count: 0};
  edits.sort((a,b) => a.lo-b.lo);
  let cursor = 0;
  const parts = [];
  for (const e of edits) {
    if (!(cursor <= e.lo && e.lo < e.hi && e.hi <= text.length)) refuse('invalid_spans');
    parts.push(text.slice(cursor,e.lo),e.replacement);
    cursor = e.hi;
  }
  parts.push(text.slice(cursor));
  const out = parts.join('');
  const expected = [];
  let i = 0;
  for (const st of sf.statements) {
    const begin = st.getStart(sf);
    let at = begin;
    const bits = [];
    while (i < edits.length && edits[i].lo < st.end) {
      const e = edits[i++];
      if (!(at <= e.lo && e.hi <= st.end)) refuse('invalid_spans');
      bits.push(text.slice(at,e.lo),e.replacement);at=e.hi;
    }
    bits.push(text.slice(at,st.end));
    expected.push(bits.join('').trim());
  }
  const checkFile = ts.createSourceFile('after-mode.js', out, ts.ScriptTarget.ES2022, true, ts.ScriptKind.JS);
  if (i !== edits.length || checkFile.parseDiagnostics.length || !ts.isExternalModule(checkFile) ||
      checkFile.statements.length !== expected.length ||
      checkFile.statements.some((st,n) => st.getText(checkFile) !== expected[n]))
    refuse('retained_statement_boundary_changed');
  return {text:out,count:edits.length};
}
function project(ts, text, names, productionReactForwardRef) {
  let folded = 0;
  if (productionReactForwardRef) {
    const guard = compactBundlerMode(ts, text);
    text = guard.text;
    folded = guard.count;
  }
  const sf = ts.createSourceFile('input.js', text, ts.ScriptTarget.ES2022, true, ts.ScriptKind.JS);
  if (sf.parseDiagnostics.length || !ts.isExternalModule(sf)) refuse('not_unambiguous_esm');
  // A bare external star prevents proving the complete export-use closure. It
  // does not affect the earlier independent expression/statement parity check.
  // Return that prepass only; do not remove any declaration, edge, or metadata.
  if (folded && sf.statements.some(st => ts.isExportDeclaration(st) &&
      !st.exportClause && !st.isTypeOnly && !st.attributes && !st.assertClause &&
      st.moduleSpecifier && ts.isStringLiteral(st.moduleSpecifier))) {
    return {source: text, removedFunctions: [], removedExports: [], removedFactories: [],
      removedFalseGuards: 0, foldedBundlerModeGuards: folded};
  }
  const takeName = x => {
    if (!x || !ts.isIdentifier(x) || !NAME.test(x.text)) refuse('unsupported_export_binding');
    return x.text;
  };
  const demand = new Set(names), known = new Set(), functions = new Map(), named = [], roots = [], held = new Set();
  const falseGuards = [];
  function isInertFalseAssignment(st) {
    if (!productionReactForwardRef || !ts.isIfStatement(st) || st.expression.kind !== ts.SyntaxKind.FalseKeyword ||
        st.elseStatement) return false;
    const body = ts.isBlock(st.thenStatement) && st.thenStatement.statements.length === 1
      ? st.thenStatement.statements[0] : st.thenStatement;
    if (!ts.isExpressionStatement(body) || !ts.isBinaryExpression(body.expression) ||
        body.expression.operatorToken.kind !== ts.SyntaxKind.EqualsToken) return false;
    const {left, right} = body.expression;
    return ts.isPropertyAccessExpression(left) && !left.questionDotToken &&
      ts.isIdentifier(left.expression) && ts.isIdentifier(left.name) &&
      (ts.isStringLiteral(right) || ts.isNumericLiteral(right) || ts.isBigIntLiteral(right) ||
       [ts.SyntaxKind.TrueKeyword, ts.SyntaxKind.FalseKeyword, ts.SyntaxKind.NullKeyword].includes(right.kind));
  }
  const namespaces = sf.statements.filter(st => ts.isImportDeclaration(st) &&
    ts.isStringLiteral(st.moduleSpecifier) && st.moduleSpecifier.text === 'react' &&
    !st.attributes && !st.assertClause && !st.importClause?.isTypeOnly &&
    st.importClause?.namedBindings && ts.isNamespaceImport(st.importClause.namedBindings));
  const namespace = productionReactForwardRef && namespaces.length === 1
    ? takeName(namespaces[0].importClause.namedBindings.name) : null;
  function factory(st, mods) {
    if (!namespace || !ts.isVariableStatement(st) || !(st.declarationList.flags & ts.NodeFlags.Const) ||
        st.declarationList.declarations.length !== 1 ||
        mods.some(m => m.kind !== ts.SyntaxKind.ExportKeyword)) return null;
    const d = st.declarationList.declarations[0], call = d.initializer;
    if (!ts.isIdentifier(d.name) || d.name.text === namespace || d.type || d.exclamationToken ||
        !call || !ts.isCallExpression(call) || call.questionDotToken || call.typeArguments ||
        call.arguments.length !== 1) return null;
    const callee = call.expression;
    if (!ts.isPropertyAccessExpression(callee) || callee.questionDotToken ||
        !ts.isIdentifier(callee.expression) || callee.expression.text !== namespace ||
        callee.name.text !== 'forwardRef') return null;
    const cb = call.arguments[0];
    if (!(ts.isArrowFunction(cb) || ts.isFunctionExpression(cb) && !cb.name) ||
        cb.modifiers?.length || cb.asteriskToken || cb.typeParameters || cb.type ||
        !cb.body || !ts.isBlock(cb.body) ||
        cb.parameters.some(p => !ts.isIdentifier(p.name) || p.initializer || p.type ||
          p.dotDotDotToken || p.questionToken || p.modifiers?.length) ||
        new Set(cb.parameters.map(p => p.name.text)).size !== cb.parameters.length)
      return null;
    return takeName(d.name);
  }
  const introduce = label => {
    if (known.has(label)) refuse('duplicate_export');
    known.add(label);
  };
  function binds(node) {
    if (ts.isIdentifier(node)) return [takeName(node)];
    if (!ts.isArrayBindingPattern(node) && !ts.isObjectBindingPattern(node)) refuse('unsupported_binding');
    return node.elements.flatMap(x => ts.isOmittedExpression(x) ? [] : binds(x.name));
  }
  for (const st of sf.statements) {
    if (isInertFalseAssignment(st)) { falseGuards.push(st); continue; }
    const mods = ts.canHaveModifiers(st) ? ts.getModifiers(st) || [] : [];
    const isExport = mods.some(m => m.kind === ts.SyntaxKind.ExportKeyword);
    const isDefault = mods.some(m => m.kind === ts.SyntaxKind.DefaultKeyword);
    if (ts.isImportEqualsDeclaration(st)) refuse('unsupported_import');
    if (ts.isImportDeclaration(st)) {
      if (!ts.isStringLiteral(st.moduleSpecifier) || st.attributes || st.assertClause || st.importClause?.isTypeOnly ||
          (st.importClause?.namedBindings && ts.isNamedImports(st.importClause.namedBindings) &&
           st.importClause.namedBindings.elements.some(x => x.isTypeOnly)))
        refuse('unsupported_import');
      // An incoming namespace import is an unchanged external dependency edge,
      // not an outgoing namespace demand for the module being projected.
      if (st.importClause?.namedBindings && ts.isNamespaceImport(st.importClause.namedBindings))
        takeName(st.importClause.namedBindings.name);
      roots.push(st); continue;
    }
    if (ts.isExportDeclaration(st)) {
      if (!st.exportClause || !ts.isNamedExports(st.exportClause) || st.attributes || st.assertClause || st.isTypeOnly)
        refuse('unsupported_reexport');
      const members = st.exportClause.elements.map(e => {
        if (e.isTypeOnly) refuse('unsupported_reexport');
        const label = takeName(e.name), local = takeName(e.propertyName || e.name);
        introduce(label); return {e, label, local};
      });
      if (st.moduleSpecifier) roots.push(st); // preserve exact external edges and their bindings
      else named.push({clause: st.exportClause, members});
      continue;
    }
    if (ts.isExportAssignment(st)) {
      if (st.isExportEquals) refuse('unsupported_default');
      introduce('default'); roots.push(st); continue;
    }
    if (ts.isFunctionDeclaration(st)) {
      if (isDefault && !st.name) refuse('unsupported_default');
      if (isExport) introduce(isDefault ? 'default' : takeName(st.name));
      // Only ordinary synchronous declarations have removal semantics here.
      if (!isDefault && st.name && st.body && !st.asteriskToken &&
          mods.every(m => m.kind === ts.SyntaxKind.ExportKeyword)) {
        const label = takeName(st.name);
        if (functions.has(label)) refuse('duplicate_function');
        functions.set(label, {st, isExport});
        if (isExport && demand.has(label)) held.add(label);
        continue;
      }
      roots.push(st); continue;
    }
    if (isExport) {
      if (isDefault) {
        if (!ts.isClassDeclaration(st) || !st.name) refuse('unsupported_default');
        introduce('default');
      } else if (ts.isClassDeclaration(st)) introduce(takeName(st.name));
      else if (ts.isVariableStatement(st)) {
        for (const d of st.declarationList.declarations) for (const k of binds(d.name)) introduce(k);
      } else refuse('unsupported_export_statement');
    }
    const candidateFactory = factory(st, mods);
    if (candidateFactory) {
      if (functions.has(candidateFactory)) refuse('duplicate_function');
      functions.set(candidateFactory, {st, isExport, factory: true});
      if (isExport && demand.has(candidateFactory)) held.add(candidateFactory);
      continue;
    }
    roots.push(st); // every other initializer, class and statement is retained
  }
  if (names.some(x => !known.has(x))) refuse('demand_not_explicitly_exported');
  for (const x of named) for (const m of x.members) if (demand.has(m.label) && functions.has(m.local)) held.add(m.local);
  let visits = 0;
  const queue = [...held];
  function keep(name) { if (functions.has(name) && !held.has(name)) { held.add(name); queue.push(name); } }
  function observe(root) {
    const pending = [root];
    while (pending.length) {
      if (++visits > MAX_NODES) refuse('node_budget');
      const n = pending.pop();
      if (ts.isIdentifier(n)) {
        // Only adds retention, not removals: shadowing, member names, labels and
        // other false positives are intentionally treated as possible references.
        keep(n.text);
        if (n.text === 'eval' || n.text === 'Function') refuse('dynamic_binding_visibility');
      }
      if (n.kind === ts.SyntaxKind.ImportKeyword) refuse('dynamic_binding_visibility');
      ts.forEachChild(n, c => { pending.push(c); });
    }
  }
  for (const root of roots) observe(root);
  for (let i = 0; i < queue.length; i++) observe(functions.get(queue[i]).st);
  const gone = new Set([...functions.keys()].filter(n => !held.has(n)));
  if (!gone.size && !falseGuards.length && !folded) refuse('no_proven_removal');
  const removedExports = [], edits = [];
  function mask(st) {
    const lo = st.getStart(sf), hi = st.end;
    edits.push({lo, hi, statement: st, mask: true, replacement: text.slice(lo, hi).replace(/[^\r\n]/g, ' ')});
  }
  for (const st of falseGuards) mask(st);
  for (const label of gone) {
    const {st, isExport} = functions.get(label);
    if (isExport) removedExports.push(label);
    mask(st);
  }
  for (const {clause, members} of named) {
    if (!members.some(m => gone.has(m.local))) continue;
    const chosen = members.filter(m => !gone.has(m.local));
    for (const m of members) if (gone.has(m.local)) removedExports.push(m.label);
    edits.push({lo: clause.getStart(sf), hi: clause.end, statement: clause.parent,
      replacement: '{ ' + chosen.map(m => m.e.getText(sf)).join(', ') + ' }'});
  }
  edits.sort((a, b) => b.lo - a.lo);
  let projected = text, boundary = text.length;
  for (const {lo, hi, replacement} of edits) {
    if (!(lo >= 0 && lo < hi && hi <= boundary)) refuse('invalid_spans');
    projected = projected.slice(0, lo) + replacement + projected.slice(hi);
    boundary = lo;
  }
  const checkFile = ts.createSourceFile('projected.js', projected, ts.ScriptTarget.ES2022, true, ts.ScriptKind.JS);
  if (checkFile.parseDiagnostics.length || !ts.isExternalModule(checkFile)) refuse('invalid_projection');
  // An otherwise valid parse can silently join retained neighbors via ASI.
  // Check precisely that every unmasked top-level statement still has its
  // original isolated token span, including the one permitted alias edit.
  const byStatement = new Map(edits.map(e => [e.statement, e]));
  const expected = [];
  for (const st of sf.statements) {
    const edit = byStatement.get(st);
    if (edit?.mask) continue;
    const begin = st.getStart(sf);
    expected.push(edit ? text.slice(begin, edit.lo) + edit.replacement + text.slice(edit.hi, st.end) : text.slice(begin, st.end));
  }
  if (checkFile.statements.length !== expected.length ||
      checkFile.statements.some((st, i) => st.getText(checkFile) !== expected[i]))
    refuse('retained_statement_boundary_changed');
  const result = {source: projected,
    removedFunctions: [...gone].filter(n => !functions.get(n).factory).sort(), removedExports: removedExports.sort()};
  if (productionReactForwardRef) {
    result.removedFactories = [...gone].filter(n => functions.get(n).factory).sort();
    result.removedFalseGuards = falseGuards.length;
    result.foldedBundlerModeGuards = folded;
  }
  return result;
}
function request() {
  const buf = Buffer.allocUnsafe(MAX_INPUT + 1);
  let length = 0;
  while (true) {
    const next = fs.readSync(0, buf, length, Math.min(65536, buf.length - length), null);
    if (!next) break;
    length += next;
    if (length > MAX_INPUT) refuse('input_budget');
  }
  let r;
  try {
    r = JSON.parse(new TextDecoder('utf-8', {fatal: true}).decode(buf.subarray(0, length)));
  } catch (_) { refuse('invalid_request'); }
  const keys = r && Object.keys(r).sort().join(',');
  const guardOnly = keys === 'modeGuardOnly,names,productionReactForwardRef,text' &&
    r.modeGuardOnly === true && r.productionReactForwardRef === true;
  const ordinary = keys === 'names,text' ||
    (keys === 'names,productionReactForwardRef,text' && r.productionReactForwardRef === true);
  if (!r || (!ordinary && !guardOnly) || typeof r.text !== 'string' ||
      !r.text || Buffer.byteLength(r.text) > 384 * 1024 || r.text.includes('\0') ||
      !Array.isArray(r.names) || r.names.length < 1 || r.names.length > 100 ||
      (guardOnly ? !(r.names.length === 1 && r.names[0] === '*') :
       (!r.names.every(n => typeof n === 'string' && NAME.test(n)) || new Set(r.names).size !== r.names.length)))
    refuse('invalid_request');
  return r;
}
try {
  environment();
  const r = request();
  if (r.productionReactForwardRef) verifyProductionReact18();
  const ts = compiler();
  let out;
  if (r.modeGuardOnly) {
    const folded = compactBundlerMode(ts, r.text);
    if (!folded.count) refuse('no_proven_removal');
    // Open export graph: the only admissible change is the independently
    // parity-checked environment expression prepass. Never examine liveness.
    out = {source:folded.text, removedFunctions:[], removedExports:[], removedFactories:[],
           removedFalseGuards:0, foldedBundlerModeGuards:folded.count};
  } else out = project(ts, r.text, r.names, r.productionReactForwardRef === true);
  process.stdout.write(JSON.stringify(out) + '\n');
} catch (e) {
  process.stderr.write((e instanceof Refuse ? e.message : 'export_visibility_internal_failure') + '\n');
  process.exitCode = 1;
}
