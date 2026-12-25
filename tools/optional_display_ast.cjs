'use strict';
// Analyze source text only. Never evaluate the scripts submitted to this process.
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
const root=path.resolve(__dirname,'..');
const {dependencyRoot, dependencyPath}=require('./source_preview_dependencies.cjs');
const dep=dependencyRoot(root);
const lib=dependencyPath(root,'node_modules','typescript','lib','typescript.js');
const norm=p=>process.platform==='win32'?p.toLowerCase():p;
for(let p=lib;p!==dep;p=path.dirname(p)){
  if(fs.lstatSync(p).isSymbolicLink()||norm(fs.realpathSync.native(p))!==norm(p))throw Error('parser_path');
}
const raw=fs.readFileSync(lib);
if(raw.length!==9112572||crypto.createHash('sha256').update(raw).digest('hex')!==
   '3ae902c92cc44dace175c0e69e13a4b0899f6983c6121d76b9ab8dd5795e7675')throw Error('parser_integrity');
const ts=require(lib);
const input=JSON.parse(fs.readFileSync(0,'utf8'));
const display={hljs:new Set(['addPlugin','highlightElement','highlightAll']),
               Prism:new Set(['highlightElement','highlightAll','highlightAllUnder'])};
const methods=display[input.global];
if(!methods||!Array.isArray(input.sources)) throw Error('input');
let calls=0;
for(const source of input.sources){
  const ast=ts.createSourceFile('ordinary.js',source,ts.ScriptTarget.ES2020,true,ts.ScriptKind.JS);
  if(ast.parseDiagnostics.length)throw Error('parse');
  function visit(n){
    if(ts.isImportDeclaration(n)||ts.isExportDeclaration(n)||n.kind===ts.SyntaxKind.ImportKeyword)throw Error('module');
    if((ts.isStringLiteral(n)||ts.isNoSubstitutionTemplateLiteral(n))&&n.text.toLowerCase().includes(input.global.toLowerCase())){
      const c=n.parent, prop=c.expression;
      if(n.text!==input.global||!ts.isCallExpression(c)||c.arguments.length!==1||c.arguments[0]!==n||
         !ts.isPropertyAccessExpression(prop)||prop.name.text!=='remove'||
         !ts.isPropertyAccessExpression(prop.expression)||prop.expression.name.text!=='classList')throw Error('indirect_name');
    }
    if(ts.isIdentifier(n)&&n.text===input.global){
      const access=n.parent, call=access.parent, statement=call.parent;
      if(!ts.isPropertyAccessExpression(access)||access.expression!==n||!methods.has(access.name.text)||
         !ts.isCallExpression(call)||call.expression!==access||!ts.isExpressionStatement(statement)||
         statement.expression!==call||call.questionDotToken||access.questionDotToken)throw Error('unguarded_use');
      const block=statement.parent, attempt=block.parent;
      if(!ts.isBlock(block)||!ts.isTryStatement(attempt)||attempt.tryBlock!==block||block.statements.length!==1||
         !attempt.catchClause||attempt.catchClause.block.statements.length||attempt.finallyBlock)throw Error('guard');
      let p=statement;
      while(p.parent&&!ts.isFunctionLike(p.parent))p=p.parent;
      if(p.parent&&(!ts.isFunctionDeclaration(p.parent)||!p.parent.name||p.parent.asteriskToken||p.parent.modifiers?.some(m=>m.kind===ts.SyntaxKind.AsyncKeyword)))throw Error('async_or_callback');
      if(call.arguments.some(a=>ts.isAwaitExpression(a)||ts.isSpreadElement(a)))throw Error('arguments');
      calls++;
    }
    ts.forEachChild(n,visit);
  }
  visit(ast);
}
if(!calls)throw Error('no_use');
process.stdout.write(JSON.stringify({calls}));
