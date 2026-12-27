// Exercise actual browser script in a lightweight DOM mock; cryptography is
// native WebCrypto. This is not visual browser QA.
const assert = require("node:assert/strict");
const fs=require("node:fs"), vm=require("node:vm"), path=require("node:path"), crypto=require("node:crypto").webcrypto;
const src=fs.readFileSync(path.join(__dirname,"../web/index.html"),"utf8").match(/<script>([\s\S]*?)<\/script>/)[1];
function element(){
 return {children:[],attrs:{},value:"",textContent:"",disabled:false,append(...xs){this.children.push(...xs)},replaceChildren(...xs){this.children=xs},insertRow(){let x=element();this.children.push(x);return x},insertCell(){return this.insertRow()},querySelector(){return element()},setAttribute(k,v){this.attrs[k]=v},scrollIntoView(){},click(){if(this.onclick)this.onclick()}};
}
const ids=new Map();
function get(id){if(!ids.has(id))ids.set(id,element());return ids.get(id);}
let downloaded;
const env={document:{getElementById:get,createElementNS:()=>element(),createElement:()=>element(),createTextNode:s=>s},crypto,TextEncoder,Blob,URL:{createObjectURL:b=>{downloaded=b;return "blob:mock"},revokeObjectURL(){}},setTimeout,console};
vm.createContext(env);
vm.runInContext(src,env);
(async()=>{
 for(let i=0;i<80&&get("txCount").textContent!==4;i++)await new Promise(r=>setTimeout(r,10));
 assert.equal(get("txCount").textContent,4);
 assert.equal(get("walletCount").textContent,4);
 await get("verify").onclick();assert.match(get("exportStatus").textContent,/4 linked/);
 get("chain").value="fixture-beta";get("chain").onchange();
 assert.equal(get("txCount").textContent,1);
 get("txRows").children[0].children[4].children[0].onclick();
 assert.match(get("detail").children[6].children[1],/Synthetic exercise marker/);
 get("decision").value="context-needed";
 await get("reviewForm").onsubmit({preventDefault(){}});
 assert.equal(get("reviewCount").textContent,1);
 await get("verify").onclick();assert.match(get("exportStatus").textContent,/5 linked/);
 await get("download").onclick();
 const report=JSON.parse(await downloaded.text());
 assert.equal(report.events.length,5);
 assert.equal(report.events[4].event_type,"fixture.review");
 const destination=process.argv[2];
 if(destination)fs.writeFileSync(destination,JSON.stringify(report));
 await vm.runInContext("runReset()",env);
 assert.equal(get("reviewCount").textContent,0);
 assert.equal(get("txCount").textContent,4);
 console.log("PASS: scripted filters, inspect, review, SHA-256 chain, export, reset (DOM mock)");
})().catch(e=>{console.error(e);process.exitCode=1});
