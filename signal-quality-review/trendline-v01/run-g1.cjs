'use strict';
// Reproducible offline suite runner. Writes only explicit test evidence, NOT G2 research ledger.
const {spawnSync}=require('node:child_process'),fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
const dir=__dirname,html=path.resolve(dir,'../../bybit-012-scanner-v1.3.0.html');
const tests=['test-context.cjs','test-trendline.cjs','test-parity.cjs','test-default.cjs','test-matrix.cjs','test-incremental.cjs','test-baseline-invariance.cjs'];
const results=tests.map(test=>{const r=spawnSync(process.execPath,[path.join(dir,test),...(['test-context.cjs','test-parity.cjs','test-baseline-invariance.cjs'].includes(test)?[html]:[])],{encoding:'utf8',timeout:60000});return {test,exitCode:r.status,stdout:r.stdout,stderr:r.stderr,error:r.error?String(r.error):null};});
const files=['context-adapter.js','trendline-core.js','incremental-replay.js','baseline-loader.cjs',...tests,'run-g1.cjs','fixtures/line-oracle.json','fixtures/default-4-3.json','fixtures/matrix-cases.json'];
const sha256=f=>crypto.createHash('sha256').update(fs.readFileSync(f)).digest('hex');
const evidence={scope:'G1 offline synthetic contracts only; no G2/G3, no market result, no UI runtime test',node:process.version,baselineSha256:sha256(html),files:Object.fromEntries(files.map(f=>[f,sha256(path.join(dir,f))])),results,passed:results.every(v=>v.exitCode===0)};
fs.writeFileSync(path.join(dir,'G1-TEST-EVIDENCE.json'),JSON.stringify(evidence,null,2)+'\n');
const text=results.map(v=>'$ node '+v.test+'\n'+v.stdout+v.stderr+'exit '+v.exitCode+'\n').join('\n');fs.writeFileSync(path.join(dir,'G1-TEST-RESULTS.txt'),text);console.log(text);if(!evidence.passed)process.exit(1);
