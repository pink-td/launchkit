const path=require('node:path')
const home=process.env.LK_NODE_ROOT||path.resolve(__dirname,'..')
const esbuild=require(path.join(home,'node_modules/esbuild'))
esbuild.buildSync({entryPoints:[path.join(__dirname,'main.jsx')],bundle:true,minify:true,nodePaths:[path.join(home,'node_modules')],outfile:path.join(__dirname,'dist/app.js'),jsx:'automatic',define:{'process.env.NODE_ENV':'"production"'}})
