const p=require('node:path'),home=process.env.LK_NODE_ROOT||p.resolve(__dirname,'../../../..')
require(p.join(home,'node_modules/esbuild')).buildSync({entryPoints:[p.join(__dirname,'client.jsx')],nodePaths:[p.join(home,'node_modules')],bundle:true,minify:true,outfile:p.join(__dirname,'dist/studio.js'),jsx:'automatic',define:{'process.env.NODE_ENV':'"production"'}})
