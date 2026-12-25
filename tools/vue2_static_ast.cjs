'use strict';
// Parse two classic-script texts. Never load, evaluate or transpile an author script.
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
const root=path.resolve(__dirname,'..');
const {dependencyRoot, dependencyPath}=require('./source_preview_dependencies.cjs');
const dep=dependencyRoot(root);
const f=dependencyPath(root,'node_modules','typescript','lib','typescript.js');
const clean=p=>process.platform==='win32'?p.toLowerCase():p;
for(let p=f;p!==dep;p=path.dirname(p)){
  if(fs.lstatSync(p).isSymbolicLink()||clean(fs.realpathSync.native(p))!==clean(p))throw Error('parser_path');
}
const bytes=fs.readFileSync(f);
if(bytes.length!==9112572||crypto.createHash('sha256').update(bytes).digest('hex')!==
   '3ae902c92cc44dace175c0e69e13a4b0899f6983c6121d76b9ab8dd5795e7675')throw Error('parser_integrity');
const ts=require(f);
const forbidden=new Set(['__proto__','constructor','prototype','arguments','eval','Function',
  'window','globalThis','global','document','location','fetch','XMLHttpRequest','WebSocket','postMessage','opener','parent','top']);
const ident=n=>n&&ts.isIdentifier(n)?n.text:'';
const safeWord=s=>/^[A-Za-z_][A-Za-z0-9_]{0,47}$/.test(s)&&!forbidden.has(s);
const fail=x=>{throw Error(x);};
function parse(source,id,rendered){
 if(typeof source!=='string'||source.length>128000||(id!==undefined&&(typeof id!=='string'||!safeWord(id.replace(/-/g,'_')))))fail('source');
 const ast=ts.createSourceFile('classic.js',source,ts.ScriptTarget.ES2020,true,ts.ScriptKind.JS);
 if(ast.parseDiagnostics.length||ast.statements.length!==1||!ts.isVariableStatement(ast.statements[0]))fail('syntax_or_init');
 const ds=ast.statements[0].declarationList.declarations;
 if(ds.length!==1||!safeWord(ident(ds[0].name)))fail('init');
 const e=ds[0].initializer;
 if(!e||!ts.isNewExpression(e)||ident(e.expression)!=='Vue'||e.arguments?.length!==1||
    !ts.isObjectLiteralExpression(e.arguments[0]))fail('init');
 const o=e.arguments[0],p=new Map();
 const opt=new Set(['el','data','methods','mounted','created','watch','computed','render','staticRenderFns']);
 for(const n of o.properties){
  const key=ident(n.name);
  if(!opt.has(key)||p.has(key)||(!rendered&&['render','staticRenderFns'].includes(key)))fail('init_option');
  if(!ts.isPropertyAssignment(n)&&!(ts.isMethodDeclaration(n)&&['mounted','created'].includes(key)))fail('init_property');
  p.set(key,n);
 }
 const value=(m,k)=>m.get(k)?.initializer;
 const el=value(p,'el');
 if(!el||!ts.isStringLiteral(el)||!/^#[A-Za-z][A-Za-z0-9_-]{0,47}$/.test(el.text)||id!==undefined&&el.text!=='#'+id)fail('root_binding');
 const d=value(p,'data'), methods=value(p,'methods'), computed=value(p,'computed');
 if(!d||!ts.isObjectLiteralExpression(d)||
    methods&&!ts.isObjectLiteralExpression(methods)||computed&&!ts.isObjectLiteralExpression(computed))fail('data_binding');
 function members(obj,kind){
  const names=[];
  for(const n of obj?.properties||[]){
   const k=ident(n.name);
   if(!safeWord(k)||names.includes(k)||kind==='data'&&!ts.isPropertyAssignment(n)||
      kind!=='data'&&!ts.isMethodDeclaration(n))fail('unsafe_binding');
   names.push(k);
  }
  return names;
 }
 const data=members(d,'data'),meth=members(methods,'methods'),comp=members(computed,'computed');
 if(new Set([...data,...meth,...comp]).size!==data.length+meth.length+comp.length)fail('duplicate_binding');
 return {source,o,p,ast,root:el.text.slice(1),data:[...data,...comp],meth,
  optTexts:[...p].filter(([k])=>k!=='render'&&k!=='staticRenderFns').map(([,v])=>v.getText(ast))};
}
function checkRender(node,data,methods){
 if(!node||!ts.isFunctionExpression(node)||node.asteriskToken||node.parameters.length||node.modifiers?.length||
    node.body.statements.length!==1||!ts.isWithStatement(node.body.statements[0]))fail('render_structure');
 const withNode=node.body.statements[0];
 if(withNode.expression.kind!==ts.SyntaxKind.ThisKeyword||!ts.isBlock(withNode.statement)||
    withNode.statement.statements.length!==1||!ts.isReturnStatement(withNode.statement.statements[0]))fail('render_structure');
 const helpers=new Set(['_c','_v','_s','_l','_m','_e','$set']);
 const kinds=new Set(['WithStatement','ThisKeyword','Block','ReturnStatement','CallExpression','Identifier',
   'StringLiteral','NumericLiteral','ArrayLiteralExpression','ObjectLiteralExpression','PropertyAssignment',
   'PropertyAccessExpression','ParenthesizedExpression','FunctionExpression','Parameter','IfStatement',
   'ExpressionStatement','BinaryExpression','PlusToken','CommaToken','ExclamationToken','PrefixUnaryExpression',
   'ConditionalExpression','TrueKeyword','FalseKeyword','NullKeyword']);
 function walk(n,scope){
   const kind=ts.SyntaxKind[n.kind];
   // TS aliases FirstLiteralToken/NumericLiteral in the enum.
   if(!kinds.has(kind)&&!ts.isNumericLiteral(n))fail('render_node_'+kind);
   let owned=scope;
   if(ts.isFunctionExpression(n)&&n!==node){
     if(n.name||n.asteriskToken||n.modifiers?.length)fail('nested_function');
     const vars=n.parameters.map(x=>ident(x.name));
     if(vars.length>2||new Set(vars).size!==vars.length||
        vars.some(x=>x!=='$event'&&!safeWord(x))||n.parameters.some(x=>x.initializer||x.dotDotDotToken))fail('nested_parameters');
     owned=new Set([...scope,...vars]);
   }
   if(ts.isCallExpression(n)){
     const k=ident(n.expression);
     if(!helpers.has(k)&&!methods.includes(k))fail('render_call');
   }
   if(ts.isPropertyAccessExpression(n)&&!safeWord(ident(n.name)))fail('render_property');
   if(ts.isPropertyAssignment(n)&&(!n.name||!ts.isIdentifier(n.name)&&!ts.isStringLiteral(n.name)||
      forbidden.has(n.name.text)))fail('render_key');
   if(ts.isBinaryExpression(n)&&n.operatorToken.kind!==ts.SyntaxKind.PlusToken)fail('render_binary');
   if(ts.isIdentifier(n)&&!((ts.isPropertyAssignment(n.parent)||ts.isPropertyAccessExpression(n.parent))&&n.parent.name===n)&&
      !helpers.has(n.text)&&!owned.has(n.text))fail('render_identifier');
   ts.forEachChild(n,x=>walk(x,owned));
 }
 walk(withNode,new Set([...data,...methods]));
}
try{
 const raw=fs.readFileSync(0);
 if(raw.length>450000)fail('input_budget');
 const j=JSON.parse(raw.toString('utf8'));
 const a=parse(j.script,j.root,false);
 if(typeof j.projected==='undefined'){
  // Return a UTF-8 byte insertion offset, not a UTF-16 JS character offset.
  process.stdout.write(JSON.stringify({ok:true,insert:Buffer.byteLength(a.source.slice(0,a.o.getStart(a.ast)+1)),
    data:a.data,methods:a.meth,root:a.root}));
 }else{
  const b=parse(j.projected,j.root,true);
  if(JSON.stringify(a.optTexts)!==JSON.stringify(b.optTexts))fail('original_options_changed');
  checkRender(b.p.get('render')?.initializer,b.data,b.meth);
  const ar=b.p.get('staticRenderFns')?.initializer;
  if(!ar||!ts.isArrayLiteralExpression(ar)||ar.elements.length>20)fail('static_render_list');
  for(const x of ar.elements)checkRender(x,b.data,b.meth);
  process.stdout.write('{"ok":true}');
 }
}catch(e){process.stdout.write(JSON.stringify({ok:false,reason:String(e.message).slice(0,96)}));}
