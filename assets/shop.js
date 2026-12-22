pages.push('Inventory','Point of sale','Invoices & receipts')
symbols.push('package','shopping-cart','receipt')
let basket=new Map(),shopId=0,searchText='',docQuery='',docFilter='All',camera,scanSession=0
function resetShop(){
 $('#printing')?.remove();basket.clear();shopId=0;searchText='';docQuery='';docFilter='All';stopCamera()
}
function retailHeader(){
 if(!scope||!db[1].length)return ''
 if(page===6)return (canSee(7)?action('Sell','go(7)'):'')+(me.b&&me.role!='Manager'?'':action('+ Product','productForm()','primary'))
 return page===7?action('Inventory','go(6)'):action('+ New sale','go(7)','primary')
}
function products(business=scope){
 let map=new Map()
 const key=x=>JSON.stringify([x.name.trim().toLowerCase(),(x.detail||'').trim().toLowerCase()])
 for(let p of db[8].filter(t=>t.b===business))map.set(key(p),{...p,onHand:0,held:0})
 for(let r of [...db[6],...db[2].filter(x=>x.type=='Revenue')].filter(t=>t.b===business)){
  let p=map.get(key(r))
  if(p)p.onHand+=r.type?-(r.qty||0):r.qty
 }
 for(let r of db[9])if(r.b===business&&r.status=='Open')for(let l of r.lines){
  let p=map.get(key(l));if(p)p.held+=l.qty
 }
 return [...map.values()].map(p=>({...p,free:p.onHand-p.held,expired:p.expiry&&p.expiry<today()}))
}
function shop(){
 if(shopId!==scope){resetShop();shopId=scope}
 if(!scope)return '<section class="shop paper"><h2>Choose a business</h2><p>Each business has its own prices, stock and sales.</p>'+db[1].map(x=>action(esc(x.name),'go('+page+','+x.id+')')).join('')+'</section>'
 if(page===8)return documents()
 let a=products(),stock=a.filter(x=>x.tracked)
 if(!a.length)return '<section class="shop paper"><h2>Set up your catalogue</h2><p>'+(me.b?'Ask the owner to add products for this business.':'Add a product or service with a price and barcode or SKU. Match earlier receipts by using the same name and reference.')+'</p>'+(me.b?'':action('Add product','productForm()','primary'))+'</section>'
 let summary=page===6?'<div class="grid">'+[['Products',a.length],['Low or empty',stock.filter(x=>x.free<=x.low).length],['Expired batches',stock.filter(x=>x.expired).length]].map(([n,v])=>'<section><small>'+n+'</small><div class=value>'+v+'</div></section>').join('')+'</div>':''
 return summary+`<div class="shop ${page===7?'register':''}"><section><div class="row find"><input id=find aria-label="Search or scan" autocomplete=off placeholder="Name, reference or barcode" value="${esc(searchText)}" oninput="searchText=this.value;refreshList()" onkeydown="if(event.key==='Enter')lookup(this.value)">${action(ico('scan-line')+'Scan','scan()')}</div><p role=status id=notice></p><div id=items>${catalogList(a)}</div></section>${page===7?'<section id=cart>'+cartView()+'</section>':''}</div>`
}
function catalogList(a){
 let q=searchText.trim().toLowerCase()
 return a.filter(x=>[x.name,x.barcode,x.detail,x.other].join(' ').toLowerCase().includes(q)).map(x=>{
 let note=!x.tracked?'Service':x.expired?'Expired':x.free<=0?'Out of stock':x.free<=x.low?'Low stock':'In stock'
 let details=[x.barcode,x.detail,x.other,x.expiry&&'Exp. '+x.expiry].filter(Boolean).map(esc).join(' · ')
 return `<article class=sku id="sku${x.id}"><div class="spread"><strong>${esc(x.name)}</strong><b>${money(x.price)}</b></div><p>${details}</p><div class="spread controls"><div><span class="pill ${x.tracked&&(x.expired||x.free<=x.low)?'red':''}">${note}</span>${x.tracked?'<small>'+x.onHand+' on hand · '+x.free+' available · '+x.held+' reserved</small>':''}</div><div class="row">${page===7?(x.expired||x.tracked&&x.free<1?'':action('+ Add','adjustQty('+x.id+',1)','primary')):(me.b&&me.role!='Manager'?'':action('Edit','productForm('+x.id+')','link'))+(x.tracked&&['Owner','Manager','Staff'].includes(me.role)?action('Receive','restock('+x.id+')'):'')}</div></div></article>`
 }).join('')||'<p class=empty>No matches</p>'
}
function refreshList(){$('#items').innerHTML=catalogList(products())}
function lookup(code){
 let x=products().find(x=>x.barcode==code.trim())
 if(!x){$('#notice').textContent='No matching barcode or SKU.';return}
 if(page===7){adjustQty(x.id,1);searchText='';$('#find').value='';refreshList();$('#find').focus()}
 else{searchText=code;$('#find').value=code;refreshList()}
}
function cartView(){
 let total=0,html=''
 for(let [id,x] of basket){
  total+=x.price*x.qty
  html+=`<article class=sku><strong>${esc(x.name)}</strong><small>${esc(x.detail)} · ${money(x.price)} each</small><div class="spread controls"><div class="row">${action('−','adjustQty('+id+',-1)')}<input type=number aria-label="Units" min=0 max=999999 value="${x.qty}" onchange="adjustQty(${id},Number(this.value)-${x.qty})">${action('+','adjustQty('+id+',1)')}</div><b>${money(x.qty*x.price)}</b></div></article>`
 }
 return '<div class=spread><h2>Basket</h2>'+action('Clear','basket.clear();refreshCart()','link')+'</div>'+(html||'<p class=empty>Add or scan your first item</p>')+'<div class="spread total"><strong>Total</strong><b>'+money(total)+'</b></div>'+(basket.size?action('Checkout','checkout()','primary pay'):'')
}
function refreshCart(){$('#cart').innerHTML=cartView()}
function adjustQty(id,n){
 let p=products().find(t=>t.id===id),qty=(basket.get(id)?.qty||0)+n
 if(!p||p.expired&&qty>0||!Number.isInteger(qty)||qty<0||qty>999999||p.tracked&&qty>p.free){
  $('#notice').textContent='Check quantity, expiry and available stock.';refreshCart();return
 }
 if(qty)basket.set(id,{...p,qty});else basket.delete(id)
 $('#notice').textContent=qty?p.name+' × '+qty:'Item removed'
 refreshCart()
}
function productForm(id=0){
 let x=db[8].find(x=>x.id==id)||{},type=biz(scope).note,ph=type=='Pharmacy'
 let f=(label,k,t='text',extra='')=>input(label,k,t,'value="'+esc(x[k]??'')+'" '+extra)
 let fixed=id?'readonly':''
 show(id?'Edit product':'Add product',form(f('Product, route or service','name','text','required '+fixed)+f('Barcode or unique SKU','barcode','text','required')+'<button type=button onclick="scan(true)">Scan barcode</button><div id=cameraSlot></div>'+f(ph?'Batch number':type=='Auto spares'?'Part number':type=='Bus transport'?'Bus registration':'Reference','detail','text',fixed+(['Pharmacy','Auto spares'].includes(type)?' required':''))+(ph?f('Expiry','expiry','date','required '+fixed):f(type=='Bus transport'?'Driver':'Description or model','other'))+input('Unit price (ZMW)','price','number','required min=.01 step=.01 value="'+(x.price?x.price/100:'')+'"')+(profileKey(type)=='General'?'<label><select name=tracked '+(id?'disabled':'')+'>'+opts([['yes','Stock item · reference required'],['no','Service']],x.tracked===false?'no':'yes')+'</select></label>':'')+input('Low stock threshold','low','number','required min=0 value="'+(x.low??5)+'"')+'<p>Use a unique SKU per batch. Match existing stock by name and reference. Receive new units after saving.</p>'))
 shopSubmit('product',{id,b:scope},d=>({...d,tracked:id?x.tracked:d.tracked=='yes',price:Math.round(+d.price*100),low:+d.low}))
}
function restock(id){
 let p=db[8].find(x=>x.id==id)
 show('Receive stock',form('<p>'+esc(p.name)+' · '+esc(p.detail)+'</p>'+input('Units received today','qty','number','required min=1')+'<p>Record purchase costs separately as expenses.</p>'))
 shopSubmit('restock',{id,b:scope},d=>({qty:+d.qty}))
}
function shopSubmit(op,data,parse=d=>d){
 let f=$('dialog form'),save=f.querySelector('button.primary')
 f.onsubmit=async e=>{
  e.preventDefault()
  if(save.disabled)return
  let d=parse(Object.fromEntries(new FormData(f)))
  save.disabled=true
  try{
   let result
   try{result=await api(op,{...data,...d})}
   catch(err){if(op==='checkout'&&err instanceof TypeError&&queueSale({...data,...d}))return;throw err}
   if(op=='checkout')basket.clear()
   modal.close()
   await sync(true)
   if(['checkout','collect','cancel'].includes(op)&&me)printView(result.id)
  }catch(err){f.querySelector('[role=alert]').textContent=err.message}
  finally{save.disabled=false}
 }
}
function checkout(id=0){
 let doc=id&&db[9].find(x=>x.id==id)
 let lines=doc?doc.lines:[...basket.values()].map(x=>({product:x.id,price:x.price,qty:x.qty}))
 let amount=doc?outstanding(doc):lines.reduce((s,x)=>s+x.price*x.qty,0)
 let methods=['Cash','Mobile money','MTN MoMo','Airtel Money','Zamtel Money','Card','Bank']
 if(!doc)methods.push('Invoice')
 show(doc?'Collect payment':'Checkout',form('<div class=value>'+money(amount)+'</div>'+(doc?input('Payment amount (ZMW)','instalment','number','required step=.01 min=.01 max="'+amount/100+'" value="'+amount/100+'"')+'<p>Stock stays reserved until paid in full.</p>':'')+'<label>Payment<select name=payment>'+opts(methods.map(x=>[x,x]))+'</select></label><div id=paymentFields></div>','Complete sale'))
 let f=$('dialog form')
 function update(){
  if(doc)amount=Math.round(+f.elements.instalment.value*100)
  let payment=f.elements.payment.value,invoice=payment=='Invoice'
  $('#paymentFields').innerHTML=(doc?'<p>'+esc(doc.customer)+'</p>':input(invoice?'Customer or reference':'Customer or reference (optional)','customer','text',invoice?'required':''))+(invoice?input('Payment due','due','date','required min="'+today()+'" value="'+move(today(),7)+'"')+'<p>Stock will be reserved. Revenue is recorded on payment.</p>':payment=='Cash'?input('Cash received (ZMW)','tender','number','required step=.01 min="'+amount/100+'" value="'+amount/100+'"')+'<p id=change>Change · K 0.00</p>':'')
  f.querySelector('button.primary').textContent=invoice?'Issue invoice':doc?'Confirm payment':'Complete sale'
  if(payment=='Cash')f.elements.tender.oninput=()=>{
   let diff=Math.round(+f.elements.tender.value*100)-amount
   $('#change').textContent=(diff<0?'Still due · ':'Change · ')+money(Math.abs(diff))
  }
 }
 if(doc)f.elements.instalment.oninput=update
 f.elements.payment.onchange=update;update()
 shopSubmit(doc?'collect':'checkout',doc?{b:scope,id,expected:outstanding(doc)}:{b:scope,lines,ref:crypto.randomUUID(),actor:me.uid,offlineDay:today()},d=>({...d,instalment:Math.round(+d.instalment*100),tender:d.tender?Math.round(+d.tender*100):null}))
}
function outstanding(x){
 return x.amount-(x.payments||[]).reduce((s,p)=>s+p.amount,0)
}
function paymentList(x){
 return (x.payments||[]).map(p=>'<p>'+esc(p.paid)+' · '+esc(p.payment)+' · '+money(p.amount)+(p.tender>p.amount?' · Change '+money(p.tender-p.amount):'')+'</p>').join('')
}
function statement(id){
 let doc=rows(9).find(x=>x.id===id)
 let list=rows(9).filter(x=>x.b===doc.b&&x.invoice&&x.customer===doc.customer&&x.status!=='Cancelled')
 let due=list.reduce((s,x)=>s+(x.status==='Open'?outstanding(x):0),0)
 show('Customer statement','<div id=slip><h2>'+esc(biz(doc.b).name)+'</h2><p>'+esc(doc.customer)+' · '+today()+'</p><strong>Outstanding '+money(due)+'</strong>'+list.map(x=>'<article class=sku>Invoice #'+x.id+' · '+x.date+' · '+money(x.amount)+paymentList(x)+'<b>'+(x.status==='Paid'?'Paid '+x.paid:'Due '+x.due+' · '+money(outstanding(x)))+'</b></article>').join('')+'</div><p>Grouped by exact customer reference. Verify before sharing.</p>'+action('Print / Save PDF','printSlip()'))
}
const ageBands=['Not yet due','Due today','1–30 days overdue','31–60 days overdue','61–90 days overdue','Over 90 days overdue']
function ageBand(due,day){
 const days=(Date.parse(day)-Date.parse(due))/86400000
 return ageBands[days<0?0:days===0?1:days<=30?2:days<=60?3:days<=90?4:5]
}
function documents(){
 const filters=['All','Open','Overdue',...ageBands,'Paid','Cancelled']
 return loyaltyPanel()+`<section class="shop paper">
 <div class="docTools">
 <input type="search" aria-label="Search documents" placeholder="Customer, # number or item" value="${esc(docQuery)}" oninput="docQuery=this.value;refreshDocs()">
 <select aria-label="Payment status" onchange="docFilter=this.value;refreshDocs()">${opts(filters.map(x=>[x,x]),docFilter)}</select>
 </div><div id="docResults">${docResults()}</div></section>`
}
function refreshDocs(){
 $('#docResults').innerHTML=docResults()
}
function docResults(){
 const day=today(),term=docQuery.trim().toLowerCase()
 const docs=rows(9).filter(x=>{
  if(docFilter==='Overdue'?(x.status!=='Open'||x.due>=day):
   ageBands.includes(docFilter)?(x.status!=='Open'||ageBand(x.due,day)!==docFilter):
   docFilter!=='All'&&x.status!==docFilter)return false
  if(term.startsWith('#'))return String(x.id)===term.slice(1).trim()
  return !term||[x.customer,x.id,...x.lines.flatMap(l=>[l.name,l.barcode])].some(v=>String(v??'').toLowerCase().includes(term))
 })
 const due=docs.filter(x=>x.status==='Open').sort((a,b)=>a.due.localeCompare(b.due))
 const total=list=>money(list.reduce((s,x)=>s+outstanding(x),0))
 const groups=ageBands.map(label=>{
  const group=due.filter(x=>ageBand(x.due,day)===label)
  return group.length?`<div class="spread controls"><span>${label} (${group.length})</span><b>${total(group)}</b></div>`:''
 }).join('')
 const ordered=[...due,...docs.filter(x=>x.status!=='Open')]
 return `<p role="status">${docs.length} matching documents · ${due.length} unpaid · ${total(due)}</p>
 ${groups?'<div class="aging">'+groups+'</div>':''}
 ${ordered.map(x=>`<article class=sku>
 <div class=spread><strong>${x.invoice?'Invoice':'Receipt'} #${x.id} · ${esc(x.customer||'Walk-in')}</strong><b>${money(x.status==='Open'?outstanding(x):x.amount)}</b></div>
 <p>${x.date} · ${esc(x.author)}${x.status=='Open'?' · Due '+x.due:''}</p>
 <div class="spread controls"><span class="pill ${x.status=='Cancelled'||x.status=='Open'&&x.due<day?'red':''}">${x.status=='Open'&&x.due<day?'Overdue':x.status}</span>${action('View / print','printView('+x.id+')')}</div></article>`).join('')||'<p class=empty>No matching documents</p>'}`
}
function printView(id){
 let x=db[9].find(t=>t.id==id)
 if(!x)return alert('Refresh Invoices & receipts to view the document.')
 let paid=x.status=='Paid',open=x.status=='Open'
 let body=`<div id=slip><h2>${esc(biz(x.b).name)}</h2><p>${esc(brand(x.b).contact||'')}</p><p>${paid||!x.invoice?'Receipt':'Invoice'} #${id} · ${x.status}</p><p>${x.date} · ${esc(x.author)}</p><p>${esc(x.customer||'Walk-in')}</p>${x.invoice?'<p>Invoice #'+id+' · Due '+x.due+'</p>':''}${x.lines.map(l=>`<article class=sku><strong>${esc(l.name)}</strong><small>${esc(l.detail)} · ${esc(l.barcode)}</small><div class=spread><span>${l.qty} × ${money(l.price)}</span><b>${money(l.qty*l.price)}</b></div></article>`).join('')}<div class="spread total"><strong>Total</strong><b>${money(x.amount)}</b></div>${paymentList(x)}${open?'<p>Due '+money(outstanding(x))+'</p>':''}${paid&&x.payments?'Paid in full':paid?'<p>'+esc(x.payment)+' · '+x.paid+'</p>'+(x.payment=='Cash'?'<p>Received '+money(x.tender)+' · Change '+money(x.tender-x.amount)+'</p>':''):open?'':'<p>Cancelled · '+esc(x.reason)+'</p>'}<p>All amounts in ZMW</p><p>${esc(brand(x.b).footer||'')}</p></div>`
 show('Document #'+id,body+action('Print / Save PDF','printSlip()','primary')+(x.invoice?action('Statement','statement('+id+')'):'')+(open?action('Collect payment','checkout('+id+')'):'')+(!me.b&&(paid||open)?action('Cancel document','cancelDoc('+id+')','red'):''))
}
function cancelDoc(id){
 show('Cancel #'+id,form('<p>This releases reserved stock or reverses the linked sale. Record any actual refund separately in your payment system.</p>'+reason(),'Confirm cancellation'))
 shopSubmit('cancel',{b:scope,id})
}
function printSlip(){
 $('#printing')?.remove()
 let node=$('#slip').cloneNode(true)
 node.id='printing';document.body.append(node);modal.close()
 window.addEventListener('afterprint',()=>node.remove(),{once:true})
 window.print()
}
function stopCamera(){
 scanSession++
 camera?.stop();camera=null
 let video=$('#reader')
 if(video){video.srcObject?.getTracks().forEach(t=>t.stop());video.remove()}
}
modal.addEventListener('close',stopCamera)
window.addEventListener('pagehide',stopCamera)
async function scan(product=false){
 stopCamera()
 if(!product)show('Scan a barcode','<div id=cameraSlot></div>')
 let slot=$('#cameraSlot'),run=scanSession
 slot.innerHTML='<video muted playsinline id=reader></video><p>Hold the barcode in the centre.</p><button type=button onclick="stopCamera();this.parentNode.replaceChildren()">Stop camera</button>'
 try{
  if(!window.ZXingBrowser)await new Promise((ok,fail)=>{
   let script=document.createElement('script');script.src='/assets/scanner.js';script.onload=ok;script.onerror=fail;document.head.append(script)
  })
  if(run!==scanSession)return
  let reader=new ZXingBrowser.BrowserMultiFormatReader()
  let handle=await reader.decodeFromConstraints({video:{facingMode:{ideal:'environment'}}},$('#reader'),(result,err,controls)=>{
   if(!result||run!==scanSession)return
   controls.stop();stopCamera();slot.replaceChildren()
   if(product)$('dialog [name=barcode]').value=result.getText()
   else{modal.close();lookup(result.getText())}
  })
  if(run!==scanSession)handle.stop();else camera=handle
 }catch(err){if(run===scanSession){stopCamera();slot.textContent='Camera unavailable. Allow camera access or type the code manually.'}}
}
