'use strict';
// Read-only dependency locator. Never changes NODE_PATH or installs anything.
const fs = require('node:fs');
const path = require('node:path');
const MARKER = '.launchkit-source-preview.json';
const OTHER = '.launchkit-acceptance.json';
const SCHEMA = 'launchkit.local-source-preview/v1';
const VENDOR = new Set(['vendor_local_react','vendor_local_react18','vendor_tailwind']);
const bad = () => { throw Error('source_preview_dependency_boundary'); };
const fold = p => process.platform === 'win32' ? p.toLowerCase() : p;
const same = (a,b) => fold(a) === fold(b);

function statMaybe(p) {
  try { return fs.lstatSync(p); }
  catch (e) { if (e.code === 'ENOENT') return null; throw e; }
}
function plain(p, kind, optional=false) {
  const s=statMaybe(p);
  if (!s && optional) return null;
  if (!s || s.isSymbolicLink() || (kind==='dir' ? !s.isDirectory() : !s.isFile()) ||
      !same(fs.realpathSync.native(p),p)) bad();
  return s;
}
function canonical(p) {
  return typeof p==='string' && path.isAbsolute(p) && path.resolve(p)===p &&
    (process.platform!=='win32' || /^[A-Za-z]:[\\/]/.test(p));
}
function plainDirTree(p) {
  if (!canonical(p)) bad();
  const segments=[];
  for(let q=p;;q=path.dirname(q)) {
    segments.unshift(q);
    if(q===path.dirname(q)) break;
  }
  for(const q of segments) plain(q,'dir');
}

function dependencyRoot(projectRoot) {
  if (!canonical(projectRoot)) bad();
  const marker=path.join(projectRoot,MARKER);
  // An inaccessible marker is an error, not a reason to pick other dependencies.
  if (!statMaybe(marker)) {
    const releases=path.dirname(projectRoot);
    if (/^source-[a-f0-9]{12}-[a-f0-9]{8}$/.test(path.basename(projectRoot)) &&
        same(path.basename(releases),'release-builds') &&
        same(path.basename(path.dirname(releases)),'workbench')) bad();
    return projectRoot;
  }
  plainDirTree(projectRoot);
  const st=plain(marker,'file');
  if (st.size<2 || st.size>1800 || st.nlink!==1 ||
      [OTHER,'.runtime','node_modules'].some(n=>statMaybe(path.join(projectRoot,n)))) bad();
  const f=fs.openSync(marker,'r');
  let value;
  try {
    const opened=fs.fstatSync(f);
    if (opened.dev!==st.dev || opened.ino!==st.ino || opened.size!==st.size) bad();
    const raw=fs.readFileSync(f,'utf8');
    // These four scalar keys must occur once, not merely survive JSON last-key-wins.
    const keys=[...raw.matchAll(/"([^"\\]*)"\s*:/g)].map(m=>m[1]).sort().join(',');
    if (keys!=='commit,port,schema,workspace') bad();
    value=JSON.parse(raw);
  } finally { fs.closeSync(f); }
  if (!value || Array.isArray(value) || Object.keys(value).sort().join(',')!=='commit,port,schema,workspace' ||
      value.schema!==SCHEMA || value.port!==44330 || typeof value.commit!=='string' ||
      !/^[a-f0-9]{40}$/.test(value.commit) || !canonical(value.workspace)) bad();
  const root=value.workspace;
  const releases=path.join(root,'workbench','release-builds');
  if (!same(path.dirname(projectRoot),releases) || same(root,projectRoot) ||
      !(new RegExp('^source-'+value.commit.slice(0,12)+'-[a-f0-9]{8}$')).test(path.basename(projectRoot))) bad();
  plainDirTree(root);
  plain(path.join(root,'.git'),'dir');
  for(const q of [path.join(root,'workbench'), releases]) plain(q,'dir');
  if(statMaybe(path.join(root,MARKER)) || statMaybe(path.join(root,OTHER))) bad();
  return root;
}
function dependencyPath(projectRoot,...pieces) {
  const valid = p => typeof p==='string' && /^[A-Za-z0-9_@.+-]{1,150}$/.test(p) &&
    p!=='.' && p!=='..' && !p.endsWith('.') && !/^(?:con|prn|aux|nul|com[0-9]|lpt[0-9])(?:\..*)?$/i.test(p);
  if (!pieces.length || !pieces.every(valid) || !(
      pieces[0]==='.runtime' || pieces[0]==='node_modules' ||
      (pieces[0]==='tools' && VENDOR.has(pieces[1])))) bad();
  const root=dependencyRoot(projectRoot);
  plainDirTree(root);
  let p=root;
  pieces.forEach((piece,i)=>{
    p=path.join(p,piece);
    if(i<pieces.length-1 || ['.runtime','node_modules','tools',...VENDOR].includes(piece)) plain(p,'dir');
    else {
      const s=statMaybe(p);
      if (!s) bad();
      plain(p,s.isDirectory()?'dir':'file');
    }
  });
  return p;
}
module.exports=Object.freeze({dependencyRoot,dependencyPath});
