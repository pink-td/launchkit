'use strict';
/* Only parse static ESM edges. Never resolve, transpile, import, or execute candidate code. */
const fs=require('node:fs'), path=require('node:path'), crypto=require('node:crypto');
const root=path.resolve(__dirname,'..');
const {dependencyRoot, dependencyPath}=require('./source_preview_dependencies.cjs');
const dep=dependencyRoot(root);
const SHA={
  'node_modules/typescript/package.json':[3620,'822ef7ca6452205657b6288b066481ecf508bfbf43455d715cf7d3ec457561e6'],
  'node_modules/typescript/lib/typescript.js':[9112572,'3ae902c92cc44dace175c0e69e13a4b0899f6983c6121d76b9ab8dd5795e7675']
};
function local(p){
  if(typeof p!=='string'||!path.isAbsolute(p)||path.normalize(p)!==p)throw Error();
  const rel=path.relative(dep,p);
  if(!rel||rel.startsWith('..')||path.isAbsolute(rel))throw Error();
  const norm=x=>process.platform==='win32'?x.toLowerCase():x;
  if(norm(fs.realpathSync.native(dep))!==norm(dep)||norm(fs.realpathSync.native(p))!==norm(p))throw Error();
  for(let q=p;q!==dep;q=path.dirname(q)){if(fs.lstatSync(q).isSymbolicLink())throw Error();}
  return p;
}
function pinned(relative){
  const p=local(dependencyPath(root,...relative.split('/'))); const [size,hash]=SHA[relative];
  const stat=fs.statSync(p); if(!stat.isFile()||stat.size!==size)throw Error();
  const data=fs.readFileSync(p);
  if(data.length!==size||crypto.createHash('sha256').update(data).digest('hex')!==hash)throw Error();
  return p;
}
function read(n,eof=false){
  const out=Buffer.allocUnsafe(n);
  for(let i=0;i<n;){
    const got=fs.readSync(0,out,i,n-i,null);
    if(!got){if(eof&&!i)return null;throw Error();}
    i+=got;
  }
  return out;
}
function write(b){
  for(let i=0;i<b.length;)i+=fs.writeSync(1,b,i,b.length-i);
}
function analyze(ts,source){
  const ast=ts.createSourceFile('module.mjs',source,ts.ScriptTarget.ESNext,true,ts.ScriptKind.JS);
  const status=ast.parseDiagnostics.length?'syntax':null;
  if(status)return {links:[],uncertain:status,dynamic:0,meta:0};
  const links=[];
  let uncertain=null, dynamic=0, meta=0;
  for(const n of ast.statements){
    if(ts.isImportEqualsDeclaration(n)){uncertain='typescript';continue;}
    if(!ts.isImportDeclaration(n)&&!ts.isExportDeclaration(n))continue;
    if(!n.moduleSpecifier)continue;
    if(n.isTypeOnly||n.importClause?.isTypeOnly||!ts.isStringLiteral(n.moduleSpecifier)){
      uncertain='typescript';continue;
    }
    if(n.attributes || n.assertClause)uncertain='attributes';
    const text=n.moduleSpecifier.text;
    if(links.length>=96||text.length>320)return {links,uncertain:'edges',dynamic:0,meta:0};
    links.push(text);
  }
  const todo=[ast];
  let seen=0;
  while(todo.length){
    const n=todo.pop();
    if(++seen>150000)return {links,uncertain:'nodes',dynamic,meta};
    if(ts.isCallExpression(n)&&n.expression.kind===ts.SyntaxKind.ImportKeyword)++dynamic;
    if(ts.isMetaProperty(n)&&n.keywordToken===ts.SyntaxKind.ImportKeyword)++meta;
    if(ts.isInterfaceDeclaration(n)||ts.isTypeAliasDeclaration(n)||ts.isEnumDeclaration(n)||
       ts.isModuleDeclaration(n)||n.type||n.typeParameters||ts.isAsExpression(n)||
       ts.isTypeAssertionExpression(n)||ts.isNonNullExpression(n))uncertain=uncertain||'typescript';
    ts.forEachChild(n,c=>{todo.push(c);});
  }
  return {links,uncertain,dynamic,meta};
}
try{
  if(process.argv.length!==2||process.execArgv.length||process.env.NODE_OPTIONS||process.env.NODE_PATH)throw Error();
  for(const k of ['TEMP','TMP','TMPDIR'])if(!fs.statSync(local(process.env[k])).isDirectory())throw Error();
  if(JSON.parse(fs.readFileSync(pinned('node_modules/typescript/package.json'),'utf8')).version!=='5.9.3')throw Error();
  const ts=require(pinned('node_modules/typescript/lib/typescript.js'));
  if(ts.version!=='5.9.3')throw Error();
  let count=0,total=0;
  for(;;){
    const head=read(4,true);if(!head)break;
    const size=head.readUInt32BE(0);total+=size+4;
    if(size<1||size>6*1024*1024||++count>128||total>18*1024*1024)throw Error();
    const q=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(read(size)));
    if(!q||typeof q!=='object'||Object.keys(q).length!==1||typeof q.source!=='string'||q.source.length>1024*1024)throw Error();
    const data=Buffer.from(JSON.stringify(analyze(ts,q.source)));
    if(data.length>220000)throw Error();
    const hdr=Buffer.alloc(4);hdr.writeUInt32BE(data.length);write(hdr);write(data);
  }
}catch(_){
  fs.writeSync(2,'static_module_parser_unavailable\n');
  process.exitCode=1;
}
