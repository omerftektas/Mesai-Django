const fs=require('fs'),vm=require('vm'),assert=require('assert/strict');
const html=fs.readFileSync('templates/index.html','utf8'),files=[...html.matchAll(/static '([^']+\.js)'/g)].map(m=>'static/'+m[1]);
const c={console,URL,URLSearchParams,AbortController,setTimeout:()=>0,clearTimeout(){},setInterval:()=>0,queueMicrotask(){},location:{search:'',origin:'http://localhost'},navigator:{},document:{addEventListener(){},querySelector(){return null}},window:{addEventListener(){}}};vm.createContext(c);
for(const file of files){let source=fs.readFileSync(file,'utf8');if(file.endsWith('/app.js'))source=source.slice(0,source.indexOf('(async()=>{try{const status='))+source.slice(source.indexOf('setInterval(()=>refresh(),5000);'));vm.runInContext(source,c,{filename:file})}
for(const name of ['showShell','renderContent','schoolPlanner','updateSchoolTotal','openWork','decisionForm','weeklyNavigationMessage'])assert.equal(vm.runInContext('typeof '+name,c),'function',name);
// Route orchestration keeps content rendering and common decoration in a single entry point.
c.trace=[];for(const name of ['personalRenderContent','decorateBackNavigation','decorateManagementTools','decorateReliabilityUI','decorateWorkflow','decorateMakeupUI','decoratePenaltyContext','decorateMakeupPlannerContext','decorateDebtDeadlines'])c[name]=()=>c.trace.push(name);
vm.runInContext('renderContent()',c);assert.equal(c.trace[0],'personalRenderContent');assert.equal(c.trace.filter(x=>x==='decorateManagementTools').length,1);
c.trace=[];c.personalShowShell=()=>vm.runInContext('renderContent()',c);c.decorateRepresentativeModes=()=>{};vm.runInContext('showShell()',c);assert.equal(c.trace.filter(x=>x==='decorateManagementTools').length,1);
console.log('All browser scripts load together; shared render lifecycle: OK');
