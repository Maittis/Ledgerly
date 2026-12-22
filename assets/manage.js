pages.push('Team & pay','Operations','Accounts','Alerts','Insights')
symbols.push('users-round','clipboard-list','landmark','bell','sparkles')
const channels=['Bank','MTN MoMo','Airtel Money','Zamtel Money','Mobile money','Card']
let payPeriod=today().slice(0,7)
const admin=()=>me.role==='Owner', financeRole=()=>admin()||me.role==='Accountant'
function canSee(i){
 if(i===1)return admin()
 if(i===11)return financeRole()
 if(i===10)return !['Accountant','Cashier'].includes(me.role)
 if([7,8].includes(i))return !['Viewer','Accountant'].includes(me.role)
 return true
}
const box=(title,body,tools='')=>'<section class="unit"><div class="spread"><h2>'+esc(title)+'</h2><div class="row">'+tools+'</div></div>'+body+'</section>'
const item=(label,desc='',tools='')=>'<article class="spread line"><div><strong>'+esc(label)+'</strong><small>'+esc(desc)+'</small></div><div class=row>'+tools+'</div></article>'
const selectBox=(n,label,values,selected)=>'<label>'+label+'<select name="'+n+'">'+opts(values.map(x=>[x,x]),selected)+'</select></label>'
const numBox=(n,label,v=0)=>input(label+' (K)',n,'number','min=0 max=999999999 required step=.01 value="'+v/100+'"')
const monthBox=()=>'<input aria-label="Month" type=month value="'+payPeriod+'" onchange="if(this.value){payPeriod=this.value;render()}">'
const txtBox=(n,label,v='',required=false)=>input(label,n,'text',(required?'required ':'')+'value="'+esc(v)+'"')
const sumBy=(a,fn)=>a.reduce((t,x)=>t+fn(x),0)
const emptyMsg='<p class=empty>No entries yet</p>'
const btn=(n,fn)=>action(n,fn,'link')
function savePanel(title,body,op,details={},label='Save'){
 show(title,form(body,label))
 shopSubmit(op,{b:scope,...details},d=>{
  for(let key of ['amount','salary','bonus','deductions','net'])if(key in d)d[key]=Math.round(+d[key]*100)
  if('units' in d)d.units=+d.units
  return d
 })
}
function dashboardSection(){
 if(!canSee(page))return box('Restricted','<p>You do not have access to this section.</p>')
 if(page===12)return alertsPanel()
 if(page===13)return insights()
 if(!scope)return box('Select a business',db[1].map(x=>item(x.name,x.note,btn('Open','go('+page+','+x.id+')'))).join(''))
 return [teamPage,workPage,accounts][page-9]()
}
function teamPage(){
 let people=admin()?me.staff.filter(x=>x.b==scope):[{id:me.uid,name:me.name,active:1}]
 let time=rows(11),entries=rows(12).filter(x=>x.month==payPeriod)
 let controls=admin()?action('Add staff','edit(5)','primary'):time.some(x=>x.arrival&&!x.departure)?action('Clock out',"punch('out')",'primary'):action('Clock in',"punch('in')",'primary')
 let html=box(admin()?'Employees':'My employment',people.map(x=>{
  let p=rows(10).find(t=>t.employee==x.id)
  return item(p?.full||x.name,[x.active?p?.role||'Staff':'Disabled',p?.title,p?'Base '+money(p.salary):'Profile pending'].filter(Boolean).join(' · '),admin()?btn('Profile','profileForm('+x.id+')')+btn('Shift','shiftForm('+x.id+')'):'')
 }).join('')||emptyMsg,controls)
 html+=box('Monthly pay',people.map(x=>{
  let lines=entries.filter(t=>t.employee==x.id),paid=lines.find(t=>t.kind=='Payroll')
  let advances=sumBy(lines.filter(t=>t.kind=='Advance'),t=>t.amount)
  return item(x.name,'Advances '+money(advances)+(paid?' · Net '+money(paid.amount):' · Not posted'),paid?btn('Payslip','payslip('+paid.id+')'):admin()?btn('Advance','payForm('+x.id+',true)')+btn('Payroll','payForm('+x.id+',false)'):'')
 }).join('')+entries.filter(t=>t.kind=='Advance').map(x=>item(x.name+' · '+money(x.amount),x.date+' · '+x.channel+' · '+x.note)).join(''),monthBox())
 let shifts=time.filter(t=>t.date.startsWith(payPeriod)).sort((a,b)=>b.date.localeCompare(a.date))
 return html+box('Shifts & attendance',shifts.map(x=>item(x.name+' · '+x.date,x.start?'Scheduled '+x.start.slice(11)+' – '+x.end.replace('T',' '):'In '+x.arrival.slice(11,16)+(x.departure?' · Out '+x.departure.slice(11,16)+' · '+(x.minutes/60).toFixed(2)+' h':' · On duty'))).join('')||emptyMsg)
}
function punch(mode){change('punch',{mode,b:me.b})}
function profileForm(id){
 let p=rows(10).find(x=>x.employee===id)||{}
 savePanel('Employee profile',txtBox('full','Full name',p.full,true)+txtBox('title','Job title',p.title,true)+selectBox('role','Access',['Staff','Manager','Cashier','Accountant','Viewer'],p.role)+numBox('salary','Monthly base',p.salary)+'<p>All roles can view this business’s sales and reports. Only the owner and employee can see individual pay.</p>','profile',{employee:id})
}
function shiftForm(id){
 savePanel('Schedule a shift',input('Start · Zambia time','start','datetime-local')+input('End · Zambia time','end','datetime-local'),'shift',{employee:id})
}
function payForm(id,advance){
 let p=rows(10).find(x=>x.employee===id)
 if(!p)return profileForm(id)
 let a=sumBy(rows(12).filter(t=>t.employee==id&&t.month===payPeriod&&t.kind=='Advance'),t=>t.amount)
 let body='<p>'+esc(p.full)+' · '+payPeriod+'</p><p>Base '+money(p.salary)+' · Advances '+money(a)+'</p>'
 body+=advance?numBox('amount','Advance'):numBox('bonus','Bonus or allowances')+numBox('deductions','Verified deductions including tax')+'<input type=hidden name=net><h2 id=takehome></h2>'
 savePanel(advance?'Record advance':'Record payroll',body+selectBox('channel','Paid from',channels)+txtBox('note','Reference')+'<p>Only record payments already made outside Ledgerly. Payroll is final for this month. This does not send funds or calculate statutory deductions.</p>',advance?'advance':'payroll',{employee:id,month:payPeriod},'Record payment')
 if(!advance){
  let f=$('dialog form')
  f.oninput=()=>{
   let net=p.salary+Math.round(f.elements.bonus.value*100)-Math.round(f.elements.deductions.value*100)-a
   f.elements.net.value=net/100
   $('#takehome').textContent='Net pay · '+money(net)
  };f.oninput()
 }
}
function payslip(id){
 let x=rows(12).find(t=>t.id==id)
 show('Payslip','<div id=slip><h2>'+esc(biz(x.b).name)+'</h2><p>'+esc(x.full)+' · '+x.month+'</p>'+[['Base',x.salary],['Bonus',x.bonus],['Deductions',x.deductions],['Advances',x.advances],['Net paid',x.amount]].map(([n,v])=>item(n,money(v))).join('')+'<p>'+x.date+' · '+esc(x.channel)+'</p></div>'+action('Print / PDF','printSlip()','primary'))
}
const workKinds={'Pharmacy':['Batch check','Stock count','Supplier','Purchase order','Delivery'],'Auto spares':['Quotation','Purchase order','Supplier','Delivery','Stock count'],'Bus transport':['Vehicle','Route','Driver assignment','Maintenance','Ticket','Service'],'General':['Service','Quotation','Purchase order','Delivery','Supplier']}
function workPage(){
 let kind=biz(scope).note
 return box(kind+' operations',workKinds[kind].map(k=>{
  let a=rows(13).filter(t=>t.kind==k)
  return item(k,a.filter(x=>!x.finished).length+' open',me.role=='Viewer'?'':btn('+ Add',"workForm('"+k+"')"))
 }).join(''))+box('Work register',rows(13).map(t=>item(t.kind+' #'+t.id+' · '+t.name,[t.ref,t.finished?'Completed '+t.finished:'Due '+t.due,t.units?t.units+' units':'',t.amount?money(t.amount):'',t.note,t.author].filter(Boolean).join(' · '),btn('View','workDetail('+t.id+')'))).join('')||emptyMsg)
}
function workForm(k){
 let bus=biz(scope).note=='Bus transport'
 savePanel(k,txtBox('name',bus?'Route, vehicle or task':'Item, supplier or customer','',true)+txtBox('ref',bus?'Registration or driver':'Reference or batch')+input('Due or travel date','due','date','required value="'+today()+'"')+input(bus?'Passengers or odometer':'Units','units','number','min=0 required value=0')+numBox('amount','Reference amount')+txtBox('note','Details')+'<p>Planning record only. Use checkout, stock receipts or transactions for actual movements. Do not enter patient details.</p>','work',{kind:k})
}
function workDetail(id){
 let x=rows(13).find(t=>t.id===id)
 show(x.kind+' #'+x.id,'<div id=slip><h2>'+esc(biz(x.b).name)+'</h2>'+item(x.kind+' #'+id,x.due)+item(x.name,x.ref)+item(money(x.amount),x.units+' units · '+x.note)+'</div>'+action('Print / PDF','printSlip()')+(x.finished||me.role=='Viewer'?'':action('Mark complete',"change('finish',{b:"+scope+",id:"+id+"})",'primary')))
}
function financeForm(){
 let kinds=['Supplier bill','Statement balance','Inventory value','Tax provision']
 if(admin())kinds.push('Capital','Withdrawal','Asset purchase','Loan received','Loan repayment','Tax paid')
 savePanel('Accounting entry',selectBox('kind','Entry',kinds)+txtBox('name','Name or reference','',true)+numBox('amount','Amount')+selectBox('channel','Account (cash for statement checks only)',[...channels,'Cash'])+input('Due or reference date','due','date','required value="'+today()+'"')+txtBox('note','Details')+'<p>Posted today. Use reviewed tax amounts. A bill records a payable until settled. Statement and inventory values replace earlier estimates.</p>','finance')
}
function settle(id){
 savePanel('Record supplier payment',selectBox('channel','Paid from',channels)+'<p>This posts the full bill as an expense. Record only payments already made.</p>','settle',{id})
}
function accounts(){
 let journal=rows(14),tx=rows(2),pay=rows(12),payouts=admin()?pay:[],inMonth=x=>x.date.startsWith(payPeriod)
 let sum=(list,fn)=>sumBy(list.filter(fn),x=>x.amount),by=k=>sum(journal,x=>x.kind==k)
 let line=(k,n,note='')=>item(k,note,'<b>'+money(n)+'</b>')
 let monthTx=tx.filter(inMonth),[sales,expenses]=totals(monthTx),wages=sum(payouts,inMonth)
 let credits=sum(tx,x=>x.payment=='Credit'&&x.type=='Revenue'),debts=sum(tx,x=>x.payment=='Credit'&&x.type=='Expense')
 let due=sum(journal,x=>x.kind=='Supplier bill'&&!x.finished)
 let tax=by('Tax provision')-by('Tax paid'),inventory=journal.find(x=>x.kind=='Inventory value')?.amount||0
 let balances={},inflow=0,outflow=0
 function post(account,n,x){
  balances[account]=(balances[account]||0)+n
  if(inMonth(x)){if(n>0)inflow+=n;else outflow-=n}
 }
 for(let x of tx)if(x.payment!='Credit')post(x.payment||'Unclassified',x.type=='Revenue'?x.amount:-x.amount,x)
 for(let x of payouts)post(x.channel,-x.amount,x)
 for(let x of journal){
  if(['Capital','Loan received'].includes(x.kind))post(x.channel,x.amount,x)
  if(['Asset purchase','Withdrawal','Loan repayment','Tax paid'].includes(x.kind))post(x.channel,-x.amount,x)
 }
 let cash=Object.values(balances).reduce((a,b)=>a+b,0),assets=cash+inventory+by('Asset purchase')+credits,loans=by('Loan received')-by('Loan repayment'),liabilities=due+tax+loans+debts
 let html=box('Monthly performance',line('Recorded sales',sales)+line('Operating expenses',expenses)+
 (admin()?line('Salary & advance payments',wages):'<p>Private payroll excluded from this view.</p>')+
 line('Operating result',sales-expenses-wages,'Before tax · includes credit transactions')+
 line('Money in',inflow)+line('Money out',outflow)+line('Net cash flow',inflow-outflow),monthBox())
 html+=box('Account reconciliation',Array.from(new Set(['Cash',...channels,...Object.keys(balances)])).map(k=>{
  let ref=journal.find(t=>t.kind=='Statement balance'&&t.channel==k),balance=balances[k]||0
  return line(k,balance,ref?'Last statement '+ref.date+' · '+money(ref.amount)+' · Difference now '+money(balance-ref.amount):'No statement recorded')
 }).join('')+'<p>Cumulative movements from zero. Enter opening funding as capital. Balances exclude unpaid invoices.</p>',btn('Add entry','financeForm()'))
 html+=box('Estimated position today',line('Funds',cash)+line('Inventory at last count',inventory)+line('Fixed assets at cost',by('Asset purchase'))+line('Credit sales',credits)+line('Total assets',assets)+line('Outstanding bills and credit expenses',due+debts)+line('Loan balance',loans)+line('Tax provision less payments',tax)+line('Total liabilities',liabilities)+line('Net assets',assets-liabilities)+line('Capital less withdrawals',by('Capital')-by('Withdrawal'))+'<p>Management estimate. No depreciation, statutory returns or automatic tax calculations. Manual credit entries assume outstanding balances. Use invoices for customer collections.</p>')
 html+=box('Supplier bills',journal.filter(t=>t.kind=='Supplier bill').map(t=>item(t.name+' · '+money(t.amount),t.finished?'Paid '+t.finished:'Due '+t.due,t.finished||!admin()?'':btn('Settle','settle('+t.id+')'))).join('')||emptyMsg)
 return html+box('Journal',journal.map(t=>item(t.kind+' · '+money(t.amount),[t.date,t.name,t.channel,t.note].join(' · '))).join('')||emptyMsg,btn('Export CSV','accountCSV()'))
}
function accountCSV(){
 let data=[['Date','Category','Reference','Payment account','ZMW','Status']]
 for(let x of rows(2))data.push([x.date,x.type,x.name,x.payment,x.amount/100,'Recorded'])
 for(let x of rows(14))data.push([x.date,x.kind,x.name,x.channel,x.amount/100,x.finished||''])
 if(admin())for(let x of rows(12))data.push([x.date,x.kind,x.name,x.channel,x.amount/100,x.month])
 let csv=data.map(a=>a.map(v=>'"'+String(v??'').replace(/^([\s]*[=+@-])/,"'$1").replaceAll('"','""')+'"').join(',')).join('\r\n')
 let a=document.createElement('a');a.href=URL.createObjectURL(new Blob([csv],{type:'text/csv'}));a.download='Accounts-'+scope+'.csv';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),30000)
}
function alerts(){
 let list=[]
 let add=(x,msg,p)=>list.push({b:x.b,msg,p})
 for(let x of rows(7))add(x,'Approval needed · '+x.name,0)
 for(let x of rows(5))if(x.status=='Pending')add(x,x.date+' · Review closing · '+variance(x.variance),5)
 for(let x of rows(9))if(x.status=='Open'&&x.due<=today())add(x,'Invoice #'+x.id+' due · '+money(x.amount),8)
 for(let x of rows(13))if(!x.finished&&x.due<=move(today(),7))add(x,x.kind+' · '+x.name+' · '+x.due,10)
 for(let x of rows(14))if(x.kind=='Supplier bill'&&!x.finished&&x.due<=move(today(),7))add(x,'Supplier due · '+x.name+' · '+x.due,11)
 for(let x of rows(3))if(!x.done&&x.date<=today())add(x,'Task due · '+x.name,3)
 let days=new Set()
 for(let x of rows(2))if(x.date<today()&&x.date>=move(today(),-30)&&!closeAt(x.b,x.date)&&!days.has(x.b+x.date)){
  days.add(x.b+x.date);add(x,'Missing closing · '+x.date,5)
 }
 for(let b of rows(1))for(let p of products(b.id)){
  if(p.tracked&&p.free<=p.low)add(p,'Low stock · '+p.name+' · '+p.free+' available',6)
  if(p.onHand>0&&p.expiry&&p.expiry<=move(today(),30))add(p,'Expiry · '+p.name+' · '+p.expiry,6)
 }
 return list
}
function alertsPanel(){
 let a=alerts()
 let body=encodeURIComponent('Please review '+a.length+' current alerts in Ledgerly.')
 return box('Share a reminder','<p>Only the count is included. Choose the recipient and review before sending.</p><a href="mailto:?subject=Ledgerly%20review&body='+body+'">Draft email</a> · <a target="_blank" rel="noopener noreferrer" href="https://wa.me/?text='+body+'">Draft WhatsApp message</a>')+box('Needs attention · '+a.length,a.map(x=>item(x.msg,biz(x.b).name,canSee(x.p)?btn('Open','go('+x.p+','+x.b+')'):'')).join('')||'<p>No current alerts</p>')
}
function setGoal(){savePanel('Monthly sales target',input('Month','month','month','required value="'+today().slice(0,7)+'"')+numBox('amount','Target'),'goal')}
function insightResults(){
 let month=today().slice(0,7),a=rows(2).filter(x=>x.date.startsWith(month)),sales=a.filter(x=>x.type=='Revenue')
 let performance=rows(1).map(b=>{
  let [r,e,p]=totals(a.filter(x=>x.b==b.id)),g=db[15].find(x=>x.b==b.id&&x.month==month)?.amount
  return {name:b.name,r,p,g}
 }).sort((x,y)=>y.p-x.p)
 let rank=(a,k,v)=>group(a,k).map(([name,items])=>[name,sumBy(items,v)]).sort((x,y)=>y[1]-x[1])
 let fuel=rank(a.filter(x=>x.category=='Fuel'&&x.type=='Expense'),x=>x.detail||'Unassigned',x=>x.amount)
 let short=sumBy(rows(5).filter(x=>x.date.startsWith(month)&&x.status!='Returned'&&x.variance<0),x=>-x.variance)
 let history=rows(2).filter(x=>x.date<today()&&x.date>=move(today(),-28)&&x.type=='Revenue')
 let forecast='Need sales on seven or more prior days.'
 if(new Set(history.map(x=>x.date)).size>=7){
  let weekly=Array.from({length:4},(_,i)=>sumBy(history.filter(x=>x.date>=move(today(),-28+i*7)&&x.date<move(today(),-21+i*7)),x=>x.amount))
  let mean=weekly.reduce((s,x)=>s+x,0)/4,slope=weekly.reduce((s,x,i)=>s+(i-1.5)*(x-mean),0)/5
  forecast=money(Math.round(Math.max(0,mean+2.5*slope)))+' estimated next 7 days using a four-week linear trend. Missing days count as zero.'
 }
 return {performance,answers:[
 ['profit earnings best business profitable',performance.map(x=>x.name+' · '+money(x.p)).join(' / ')+' before private payroll and tax'],
 ['sales turnover revenue target',money(totals(a)[0])+' recorded sales'],
 ['shortage cash missing short till',money(short)+' in reported shortages including pending closings'],
 ['bus fuel diesel cost vehicle',fuel.length?fuel[0][0]+' has the highest recorded fuel cost at '+money(fuel[0][1]):'No fuel expenses recorded.'],
 ['restock stock reorder low products',alerts().filter(x=>x.msg.startsWith('Low stock')).map(x=>biz(x.b).name+' · '+x.msg).join(' / ')||'No low-stock alerts.'],
 ['forecast estimate predict next week',forecast],
 ['debts invoice owed unpaid outstanding',money(sumBy(rows(9).filter(x=>x.status=='Open'),x=>x.amount))+' outstanding across all dates.']
 ]}
}
function insights(){
 let {performance,answers}=insightResults()
 return box('Ask about your business','<p>Local report lookup · this month unless indicated</p><div class="row query"><input id=question placeholder="Which business earns the most profit?" onkeydown="if(event.key===\'Enter\')answerQuestion()">'+action('Ask','answerQuestion()','primary')+'</div><p id=answer role=status></p>')+
 box('Sales targets · '+today().slice(0,7),performance.map(x=>item(x.name,money(x.r)+' sales · '+(x.g?Math.round(100*x.r/x.g)+'% of '+money(x.g):'No target'))).join(''),admin()&&scope?btn('Set target','setGoal()'):'')+
 (window.LanguageModel?box('On-device AI','<p>Uses summary figures on this device. Check suggestions against your records.</p>'+btn('Summarize','localBrief()')+'<p id=brief role=status></p>'):'')+
 box('Weekly sales outlook','<p>'+esc(answers[5][1])+'</p>')+
 box('Quick answers',answers.filter((_,i)=>i!=5).map(([keys,result],i)=>item(['Profit ranking','Sales','Cash shortages','Fuel','Restock','Outstanding invoices'][i],result)).join(''))
}
async function localBrief(){
 let output=$('#brief'),session
 output.textContent='Checking device support…'
 try{
  if(await LanguageModel.availability()!=='available')throw Error()
  let facts=insightResults().answers
  output.textContent='Preparing summary…'
  session=await LanguageModel.create()
  output.textContent=await session.prompt('Write a three sentence review in English for a Zambian business owner. Use only the figures below. K means Zambian kwacha. Suggest one practical check. Monthly sales and shortages, forecast, unpaid invoices: '+[1,2,5,6].map(i=>facts[i][1]).join('. '))
 }catch{output.textContent='An installed browser AI model is required. Quick answers are available below.'}
 finally{session?.destroy()}
}
function answerQuestion(){
 let words=$('#question').value.toLowerCase().match(/[a-z]+/g)||[]
 let scores=insightResults().answers.map(([k,a])=>[k.split(' ').filter(t=>words.includes(t)).length,a]).sort((a,b)=>b[0]-a[0])
 $('#answer').textContent=scores[0][0]?scores[0][1]:'Ask about sales, profit, cash shortages, stock, fuel, unpaid invoices or the forecast.'
}
function headerTools(){
 if(page>=9)return page==12?btn('Notifications','notifyMe()'):''
 if(page>=6)return retailHeader()
 if(me.role=='Viewer')return ''
 if(me.role=='Cashier')return action('New sale','go(7)','primary')
 if(page===5)return action('Add transaction','edit(2)','primary')
 return action(ico('plus')+(page?'Add '+names[page]:'Add new'),page?'edit('+page+')':'choose()','primary')
}
let alertFingerprint=''
async function notifyMe(){
 if(!('Notification' in window))return alert('This browser supports in-app alerts only.')
 if(await Notification.requestPermission()!='granted')return alert('Notifications are disabled in browser settings.')
 localStorage.setItem('notify:'+me.uid,'yes');alertFingerprint='';notifyVisible()
 alert('Notifications enabled while this app is open. Manage permissions in browser settings.')
}
function notifyVisible(){
 if(!me||!('Notification' in window)||Notification.permission!='granted'||localStorage.getItem('notify:'+me.uid)!='yes')return
 let a=alerts(),fingerprint=JSON.stringify(a)
 if(a.length&&fingerprint!==alertFingerprint){
  let opts={body:a.length+' items need review. Open Alerts in Ledgerly.',tag:'ledgerly'}
  if(navigator.serviceWorker)navigator.serviceWorker.ready.then(r=>r.showNotification('Ledgerly',opts)).catch(()=>{})
  else new Notification('Ledgerly',opts)
 }
 alertFingerprint=fingerprint
}
const queueKey=()=> 'ledgerly-pending-'+me.uid
function queued(){try{return JSON.parse(localStorage.getItem(queueKey())||'[]')}catch{return []}}
function offlineBox(){
 let a=queued()
 if(!a.length)return ''
 return box('Unposted sales · '+a.length,a.map((v,i)=>item(biz(v.b)?.name||'Business',v.offlineDay+' · '+money(sumBy(v.lines,l=>l.qty*l.price))+' · '+v.payment,btn('Retry','sendQueued('+i+')')+btn('Discard','discardQueued('+i+')'))).join('')+'<p>Review before closing. Only sales from today retry automatically. Other entries need manual review.</p>')
}
function discardQueued(i){
 if(confirm('Discard this local draft? Check the receipts first. This cannot reverse a posted sale.')){
 let a=queued();a.splice(i,1);localStorage.setItem(queueKey(),JSON.stringify(a));render()
 }}
function queueSale(data){
 if(data.payment=='Invoice'||data.customer||!confirm('No server response. Save item IDs, quantities and amounts on this device and retry automatically today when online? This is not a receipt.'))return false
 let a=queued()
 if(!a.some(x=>x.ref==data.ref))a.push(data)
 try{localStorage.setItem(queueKey(),JSON.stringify(a))}catch{alert('Device storage unavailable. Check receipts before retrying.');return false}basket.clear();modal.close();render();return true
}
let syncingSales=false
async function sendQueued(i=-1){
 if(!me||syncingSales||!navigator.onLine)return
 let owner=me.uid, key=queueKey(),a=queued()
 if(!a.length)return
 syncingSales=true
 try{
 for(let [j,v] of a.entries()){
  if((i>=0&&j!==i)||(i<0&&v.offlineDay!==today())||me?.uid!==owner)continue
  try{
   await api('checkout',v)
   localStorage.setItem(key,JSON.stringify(JSON.parse(localStorage.getItem(key)||'[]').filter(x=>x.ref!==v.ref)))
  }catch(e){if(i>=0)alert(e.message)}
 }
 if(me?.uid===owner)await sync(true)
 }finally{syncingSales=false}
}
window.addEventListener('online',()=>sendQueued())
if('serviceWorker' in navigator)navigator.serviceWorker.register('/worker.js').catch(()=>{})
