'use strict';
const fs=require('node:fs'),crypto=require('node:crypto'),vm=require('node:vm');
const EXPECTED='6df3c025097f59119ac61200aba9d8abe2bc83f0f096358b54adee6b4e28c75e';
function readPinnedBlock(file){
 const bytes=fs.readFileSync(file);if(crypto.createHash('sha256').update(bytes).digest('hex')!==EXPECTED)throw Error('baseline_hash_mismatch');
 const text=bytes.toString('utf8'),start='const Engine=(()=>{',end='\nconst Safety=(()=>{';
 if(text.split(start).length!==2||text.split(end).length!==2)throw Error('baseline_markers');
 const block=text.slice(text.indexOf(start),text.indexOf(end));
 return block;
}
function loadBaseline(file){
 const engine=vm.runInNewContext(readPinnedBlock(file)+'\nEngine;',Object.create(null),{timeout:1000});
 for(const k of ['atr','quality','analyze'])if(typeof engine[k]!=='function')throw Error('baseline_exports');
 return engine;
}
module.exports={loadBaseline,readPinnedBlock,EXPECTED};
