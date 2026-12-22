"""Business-scoped inventory and sales. Caller holds Ledgerly's write lock."""
import json
from datetime import date
from flask import abort


def key(item):
    return (item['name'].strip().lower(), item.get('detail','').strip().lower())


def require(ok, msg):
    if not ok:
        abort(422, description=msg)


def catalog(q,b):
    products={}
    balances={}
    reserved={}
    for row in q('select id,k,data from records where b=? and k in (2,6,8,9)',(b,)):
        x=json.loads(row['data'])
        if row['k']==8:
            products[row['id']]=x
        elif row['k']==9:
            if x['status']=='Open':
                for line in x['lines']:
                    pid=line['product']
                    reserved[pid]=reserved.get(pid,0)+line['qty']
        elif row['k']==6 or x.get('type')=='Revenue':
            k=key(x)
            balances[k]=balances.get(k,0)+(1 if row['k']==6 else -1)*x.get('qty',0)
    for pid,x in products.items():
        x['available']=balances.get(key(x),0)-reserved.get(pid,0)
    return products


def check_movement(q,b,data,qty):
    for product in catalog(q,b).values():
        if key(product)!=key(data) or not product['tracked']:
            continue
        require(product['available']>=qty,'This change would use reserved or unavailable stock.')
        if data.get('type')=='Revenue':
            require(qty>0,'Enter the units sold for this stock item.')
            require(not product['expiry'] or product['expiry']>=data['date'],'This batch has expired.')


def handle(q,b,uid,owner,op,d,today,unlocked,log):
    def string(name,required=False):
        value=d.get(name,'')
        require(isinstance(value,str) and len(value)<=100 and (not required or value.strip()),'Check '+name)
        return value.strip()
    def number(name,low=0):
        n=d.get(name)
        require(type(n)==int and low<=n<=999999999,'Check '+name)
        return n
    def add(k,data):
        return q('insert into records(b,k,u,data) values(?,?,?,?) returning id',
                 (b,k,uid,json.dumps(data))).fetchone()['id']
    def update(rid,data):
        q('update records set data=? where id=? and b=?',(json.dumps(data),rid,b))
    def checked_date(name):
        try:return date.fromisoformat(string(name,True)).isoformat()
        except ValueError:abort(422,description='Check the date.')
    industry=q('select note from businesses where id=?',(b,)).fetchone()['note']
    products=catalog(q,b)
    if op=='product':
        if not owner:abort(403)
        pid=number('id')
        prior=products.get(pid)
        if pid and not prior:abort(404)
        tracked=industry in ('Pharmacy','Auto spares') or (industry!='Bus transport' and d.get('tracked') is True)
        item=dict(name=string('name',True),detail=string('detail',tracked),barcode=string('barcode',True),
                  other=string('other'),price=number('price',1),low=number('low'),tracked=tracked,
                  expiry=checked_date('expiry') if industry=='Pharmacy' else '')
        if prior:
            require(all(item[k]==prior[k] for k in ('name','detail','tracked','expiry')),'Stock identity cannot be changed.')
        for other_id,x in products.items():
            if other_id==pid:continue
            require(key(item)!=key(x),'This product and reference already exist.')
            require(item['barcode']!=x['barcode'],'Use a unique barcode or SKU for each batch.')
        if prior:update(pid,item)
        else:pid=add(8,item)
        log('Product saved',b,record=pid,details=item)
        return {'id':pid}
    if op=='restock':
        product=products.get(number('id',1))
        require(product and product['tracked'],'Choose a stocked product.')
        unlocked(today)
        data=dict(date=today,name=product['name'],detail=product['detail'],other=product['expiry'] or product['other'],qty=number('qty',1))
        rid=add(6,data)
        log('Stock received',b,record=rid,details=data)
        return {'id':rid}
    if op=='checkout':
        if d.get('actor',uid)!=uid:abort(403)
        ref=string('ref',True)
        for row in q('select id,data from records where b=? and k=9 and u=?',(b,uid)):
            if json.loads(row['data'])['ref']==ref:return {'id':row['id']}
        require(d.get('offlineDay',today)==today,'Prior-day draft. Check receipts before manually reconciling.')
        cart=d.get('lines')
        require(isinstance(cart,list) and 1<=len(cart)<=80,'Add 1 to 80 items.')
        lines=[]
        seen=set()
        for line in cart:
            require(isinstance(line,dict) and type(line.get('product'))==int,'Check the product.')
            pid=line['product']
            product=products.get(pid)
            require(product and pid not in seen,'Check your basket.')
            seen.add(pid)
            qty=line.get('qty')
            require(type(qty)==int and 1<=qty<=999999,'Check the quantity.')
            require(product['price']==line.get('price'),'Price changed. Refresh the basket.')
            require(not product['tracked'] or qty<=product['available'],'Not enough available stock for '+product['name'])
            require(not product['expiry'] or today<=product['expiry'],'This batch has expired.')
            lines.append(dict(product=pid,qty=qty,**{k:product[k] for k in ['name','detail','barcode','other','expiry','price']}))
        total=sum(x['price']*x['qty'] for x in lines)
        require(total<=99999999900,'Amount too large.')
        invoice=d.get('payment')=='Invoice'
        due=checked_date('due') if invoice else ''
        require(not due or due>=today,'Due date must be today or later.')
        doc=dict(date=today,due=due,customer=string('customer',invoice),lines=lines,amount=total,
                 ref=ref,status='Open',invoice=invoice)
        unlocked(today)
        rid=add(9,doc)
        if invoice:
            log('Invoice issued',b,record=rid,details=doc)
            return {'id':rid}
    else:
        rid=number('id',1)
        record=q('select data from records where b=? and id=? and k=9',(b,rid)).fetchone()
        if not record:abort(404)
        doc=json.loads(record['data'])
        if op=='cancel':
            if not owner:abort(403)
            require(doc['status'] in ('Paid','Open'),'Already cancelled.')
            if doc.get('transactions'):
                for part in doc.get('payments',[doc]):
                    unlocked(part['paid'])
                for tx in doc['transactions']:
                    q('delete from records where b=? and k=2 and id=?',(b,tx))
            doc.update(status='Cancelled',cancelled=today,reason=string('reason',True))
            update(rid,doc)
            log('Sale or invoice cancelled',b,record=rid,details=doc)
            return {'id':rid}
        require(doc['status']=='Open','Invoice already processed.')
        unlocked(today)
        for line in doc['lines']:
            require(not line['expiry'] or line['expiry']>=today,'Expired batch. Cancel and reissue.')
            p=products[line['product']]
            require(not p['tracked'] or p['available']>=0,'Resolve the stock shortage before collecting payment.')
    payment=string('payment',True)
    require(payment in ('Cash','Mobile money','Bank','Card','MTN MoMo','Airtel Money','Zamtel Money'),'Choose a payment method.')
    previous=sum(p['amount'] for p in doc.get('payments',[]))
    balance=doc['amount']-previous
    amount=balance
    if op=='collect':
        require(d.get('expected',doc['amount'])==balance,'Balance changed. Refresh before collecting.')
        amount=d.get('instalment',balance)
        require(type(amount)==int and 0<amount<=balance,'Check the payment amount.')
    tender=d.get('tender') if payment=='Cash' and d.get('tender') is not None else amount
    require(type(tender)==int and amount<=tender<=99999999900,'Check cash received.')
    final=amount==balance
    doc.setdefault('transactions',[])
    if doc['invoice']:
        doc.setdefault('payments',[]).append(dict(amount=amount,paid=today,payment=payment,tender=tender,cashier=uid))
    if final:
        doc.update(status='Paid',paid=today,payment=payment,tender=tender,cashier=uid)
    # Allocate payments in line order. Move reserved units only once at settlement.
    offset=0
    for item in doc['lines']:
        cost=item['qty']*item['price']
        portion=max(0,min(offset+cost,previous+amount)-max(offset,previous))
        offset+=cost
        if not portion and not final:continue
        tx=dict(name=item['name'],date=today,detail=item['detail'],qty=item['qty'] if final else 0,payment=payment,
                amount=portion,type='Revenue',other=item['expiry'] or item['other'],
                category='POS',sale=rid,note='Receipt #'+str(rid)+' · '+item['barcode'])
        doc['transactions'].append(add(2,tx))
    update(rid,doc)
    log('Payment recorded',b,record=rid,details=doc)
    return {'id':rid}
