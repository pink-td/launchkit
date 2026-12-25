'use strict';
const test=require('node:test'),assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const {dependencyRoot,dependencyPath}=require('../tools/source_preview_dependencies.cjs');
const id='123456789abc'+'0'.repeat(28);
function make(t){
  const base=fs.realpathSync.native(path.resolve(__dirname,'../workbench/tmp'));
  const parent=fs.mkdtempSync(path.join(base,'lk-deps-test-'));
  t.after(()=>{if(path.dirname(fs.realpathSync.native(parent))!==base)throw Error('fixture boundary');fs.rmSync(parent,{recursive:true,force:true});});
  const stage=path.join(parent,'workbench','release-builds','source-'+id.slice(0,12)+'-1234abcd');
  const marker=path.join(stage,'.launchkit-source-preview.json');
  fs.mkdirSync(stage,{recursive:true});
  fs.mkdirSync(path.join(parent,'.git'));
  const helper=path.join(parent,'node_modules','typescript','lib','typescript.js');
  fs.mkdirSync(path.dirname(helper),{recursive:true});
  fs.writeFileSync(helper,'fixture');
  const value={schema:'launchkit.local-source-preview/v1',workspace:parent,commit:id,port:44330};
  const write=v=>fs.writeFileSync(marker,JSON.stringify(v));
  return {parent,stage,marker,value,write,helper};
}
test('plain checkout and exact independent marker',t=>{
  const {parent,stage,write,value,helper}=make(t);
  assert.equal(dependencyRoot(parent),parent);
  assert.throws(()=>dependencyRoot(stage));
  write(value);
  assert.equal(dependencyRoot(stage),parent);
  assert.equal(dependencyPath(stage,'node_modules','typescript','lib','typescript.js'),helper);
});
test('bad marker cannot fall back or collide with the other profile',t=>{
  const {stage,marker,write,value}=make(t);
  for(const changes of [{port:44328},{commit:'9'.repeat(40)},{schema:'unknown'},{extra:true},{workspace:stage}]){
    write({...value,...changes}); assert.throws(()=>dependencyRoot(stage));
  }
  fs.writeFileSync(marker,JSON.stringify(value).replace('"port":44330','"port":4328,"port":44330'));
  assert.throws(()=>dependencyRoot(stage));
  write(value);
  fs.writeFileSync(path.join(stage,'.launchkit-acceptance.json'),'{}');
  assert.throws(()=>dependencyRoot(stage));
});
test('unlisted, link, traversing and missing dependency are refused',t=>{
  const {parent,stage,write,value}=make(t);write(value);
  for(const bits of [['workbench'],['tools','not-approved'],['node_modules','..'],['.runtime','missing'],['node_modules','CON.txt']]){
    assert.throws(()=>dependencyPath(stage,...bits));
  }
  fs.symlinkSync(path.join(parent,'node_modules','typescript'),path.join(parent,'node_modules','alias'),
                 process.platform==='win32'?'junction':'dir');
  assert.throws(()=>dependencyPath(stage,'node_modules','alias','lib','typescript.js'));
});
