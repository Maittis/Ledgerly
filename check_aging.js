// Run with node check_aging.js. Uses synthetic records only.
const vm=require('node:vm'), assert=require('node:assert/strict')
const today=()=> '2026-05-01'
const docs=[-1,0,1,30,31,60,61,90,91].map((days,i)=>({
 id:i+1,customer:'Customer '+i,status:'Open',amount:100,invoice:true,
 due:new Date(Date.parse(today())-days*86400000).toISOString().slice(0,10),
 lines:[{name:'Part',barcode:'sku'+i}]
}))
docs.push({...docs[8],id:10,status:'Paid'},{...docs[8],id:11,status:'Cancelled'})
const ctx=vm.createContext({window:{addEventListener(){}},modal:{addEventListener(){}},pages:[],symbols:[],today,rows:()=>docs,money:String,esc:String,action:()=>''})
vm.runInContext(require('node:fs').readFileSync('assets/shop.js','utf8'),ctx)
const run=(filter,term='')=>{
 ctx.filter=filter
 ctx.term=term
 return vm.runInContext('docFilter=filter;docQuery=term;docResults()',ctx)
}
const all=run('All')
assert.match(all,/11 matching documents · 9 unpaid · 900/)
assert(all.indexOf('Invoice #9')<all.indexOf('Invoice #1'))
assert.match(run('Overdue'),/7 unpaid · 700/)
for(const label of ['1–30','31–60','61–90'])assert.match(run(label+' days overdue'),/2 unpaid · 200/)
assert.match(run('Over 90 days overdue'),/1 unpaid · 100/)
assert.match(run('All','#1'),/1 matching documents · 1 unpaid/)
assert.match(run('Open','SKU2'),/Invoice #3/)
assert.match(run('Paid','customer 8'),/1 matching documents · 0 unpaid/)
assert.match(run('Overdue','customer 0'),/No matching documents/)
console.log('Aging and search checks passed')
