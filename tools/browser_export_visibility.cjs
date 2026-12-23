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

/* Syntax-only closed-world projection of unanimous, finite named demands.
 * Caller must verify exact package integrity, ESM and sideEffects:false; this
 * process never resolves/loads input modules. The output still requires the
 * unmodified strict browser graph verifier. */
const NAME = /^[A-Za-z_$][A-Za-z0-9_$]{0,119}$/;
const refuse = (reason) => { throw new Refuse('export_visibility_' + reason); };
function project(ts, text, names) {
  const sf = ts.createSourceFile('input.js', text, ts.ScriptTarget.ES2022, true, ts.ScriptKind.JS);
  if (sf.parseDiagnostics.length || !ts.isExternalModule(sf)) refuse('not_unambiguous_esm');
  const takeName = x => {
    if (!x || !ts.isIdentifier(x) || !NAME.test(x.text)) refuse('unsupported_export_binding');
    return x.text;
  };
  const demand = new Set(names), known = new Set(), functions = new Map(), named = [], roots = [], held = new Set();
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
    roots.push(st); // declarations with initializers, classes, statements are never removed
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
  if (!gone.size) refuse('no_proven_removal');
  const removedExports = [], edits = [];
  for (const label of gone) {
    const {st, isExport} = functions.get(label);
    if (isExport) removedExports.push(label);
    // Preserve surrounding token separation and line breaks.
    const lo = st.getStart(sf), hi = st.end;
    edits.push({lo, hi, replacement: text.slice(lo, hi).replace(/[^\r\n]/g, ' ')});
  }
  for (const {clause, members} of named) {
    if (!members.some(m => gone.has(m.local))) continue;
    const chosen = members.filter(m => !gone.has(m.local));
    for (const m of members) if (gone.has(m.local)) removedExports.push(m.label);
    edits.push({lo: clause.getStart(sf), hi: clause.end,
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
  return {source: projected, removedFunctions: [...gone].sort(), removedExports: removedExports.sort()};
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
  if (!r || Object.keys(r).sort().join(',') !== 'names,text' || typeof r.text !== 'string' ||
      !r.text || Buffer.byteLength(r.text) > 384 * 1024 || r.text.includes('\0') ||
      !Array.isArray(r.names) || r.names.length < 1 || r.names.length > 100 ||
      !r.names.every(n => typeof n === 'string' && NAME.test(n)) || new Set(r.names).size !== r.names.length)
    refuse('invalid_request');
  return r;
}
try {
  environment();
  const r = request();
  const out = project(compiler(), r.text, r.names);
  process.stdout.write(JSON.stringify(out) + '\n');
} catch (e) {
  process.stderr.write((e instanceof Refuse ? e.message : 'export_visibility_internal_failure') + '\n');
  process.exitCode = 1;
}
