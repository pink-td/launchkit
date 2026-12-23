// Only run the installed compiler. Never load the repository's build scripts, plugins or config.
const fs=require("node:fs"),path=require("node:path")
const {build}=require(path.join(process.argv[2],"node_modules/esbuild"))
const [base,entry,prefix] = process.argv.slice(3)
const out=path.join(base,'_output')
const dependencies=path.resolve(process.argv[2],'node_modules')
const guarded={name:'local-files',setup(b){
 b.onLoad({filter:/.*/},arg=>{
  const filename=fs.realpathSync(arg.path)
  if(![base,dependencies].some(p=>filename.startsWith(p+path.sep))||!/[.](m?js|jsx|ts|tsx|css|json|woff2?|ttf|avif|webp|png|jpe?g|gif|svg)$/i.test(filename))
    return {errors:[{text:'Import outside demo resources'}]}
 })
}}
async function compile(){
const result=await build({plugins:[guarded],absWorkingDir:base,entryPoints:[entry],outdir:out,bundle:true,format:'esm',target:'es2021',
  alias:{'@':path.join(base,prefix,'src')},tsconfigRaw:{compilerOptions:{jsx:"react-jsx"}},jsx:'automatic',
  nodePaths:[path.join(process.argv[2],"node_modules")],entryNames:'app',assetNames:'files/[name]-[hash]',
  loader:{'.woff':'file','.woff2':'file','.ttf':'file','.avif':'file','.webp':'file','.png':'file','.jpg':'file','.gif':'file','.svg':'file'},
  define:{'process.env.NODE_ENV':'"production"','import.meta.env.PROD':'true','import.meta.env.DEV':'false','import.meta.env.BASE_URL':'"/"'},
  logLevel:'silent',minify:true,write:false})
for(const item of result.outputFiles){
  if(!item.path.startsWith(out+path.sep)||item.contents.length>15000000)throw Error("bundle size or path")
  fs.mkdirSync(path.dirname(item.path),{recursive:true})
  fs.writeFileSync(item.path,item.contents)
}
}
compile().catch(e=>{console.error(e.message);process.exitCode=1})
