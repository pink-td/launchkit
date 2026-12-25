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
function map(ts, text) {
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
      result.push({value: spec.text, lo, hi, sideEffect: i && !n.importClause});
      check(result.length <= MAX_EDGES, 'module_map_edge_budget');
    }
    // AST visitor sees expressions inside template substitutions but does not
    // treat literal chunks, regex contents or slash-as-division as module names.
    ts.forEachChild(n, c => { pending.push(c); });
  }
  return result.sort((l, r) => l.lo - r.lo);
}
try {
  environment();
  const text = input(), ts = compiler();
  process.stdout.write(JSON.stringify(map(ts, text)) + '\n');
} catch (e) {
  process.stderr.write((e instanceof Refuse ? e.message : 'module_map_internal_failure') + '\n');
  process.exitCode = 1;
}
