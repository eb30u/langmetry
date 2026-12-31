// DOM and HTTP doubles only. No browser, listener, network or benchmark.
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const path = require('node:path');
const code = fs.readFileSync(path.join(__dirname,'../../website/research.html'),'utf8').split('<script>')[1].split('</script>')[0];
class Element {
 constructor(){this.value='';this.children=[];this.style={};this.hidden=true}
 replaceChildren(...nodes){this.children=nodes;if(nodes[0]?.value)this.value=nodes[0].value}
 append(...nodes){this.children.push(...nodes)}
 insertRow(){const row=new Element();this.append(row);return row}
 insertCell(){return this.insertRow()}
}
const elements=new Map();
function get(id){if(!elements.has(id))elements.set(id,new Element());return elements.get(id)}
const row={language:'synthetic',kind:'reference',run_id:'synthetic',verification:'Development',started:'2020-01-01',status:'ok',mean:1,unit:'ms',metric:'warm_e2e_ms',variant:'mock'};
const urls=[];
const responses={cohorts:[],catalog:[row],compare:[row],history:[{...row,status:'ok'},{...row,status:'ok'}],raw_samples:[{value:1}],resource_trace:[{rss_bytes:1}]};
const context=vm.createContext({
 document:{getElementById:get,createElement:()=>new Element()},
 location:{protocol:'file:'},URLSearchParams,
 Option:class{constructor(label,value){this.value=value}},
 fetch:async url=>(urls.push(url),{ok:true,json:async()=>responses[url.split('?')[0].split('/').pop()]})
});
vm.runInContext(code,context);
(async()=>{
 await context.init();
 assert.match(get('notice').textContent,/No V3/);
 responses.cohorts=[{origin:'synthetic',protocol:'mock',cohort:'synthetic'}];
 get('mode').value='History';
 await context.init();
 assert.equal(get('main').hidden,false);
 assert.equal(get('rows').children[0].children.length,2);
 assert.equal(get('raw').children[0].children.length,3);
 for(const mode of ['Latency distribution','RSS profile','Accuracy heatmap','Pareto frontier']){
   get('mode').value=mode;
   await context.draw();
   assert.ok(get('raw').children[0].children.length>1);
 }
 assert.equal(get('test').disabled,true);
 assert.ok(urls.some(url=>url.includes('/history?')&&url.includes('variant=mock')));
 assert.ok(urls.some(url=>url.includes('runs=synthetic')&&!url.includes('offset=')));
 responses.compare=[1,2].map(i=>({...row,run_id:String(i),engine:i===1?'3.3.0':'3.4.0',origin:'measured',verification:'Experimental'}));
 await context.loadPage();
 assert.equal(get('test').disabled,true);
 get('filter').value='none';await context.loadPage();
 assert.match(get('caption').textContent,/No matching/);
 console.log('Synthetic dashboard assertions passed');
})().catch(error=>{console.error(error);process.exitCode=1});
