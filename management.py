"""Team, operations and finance records. All amounts are integer ngwee."""
import json
from datetime import date, datetime
from flask import abort
from retail import require

ROLES = ('Staff','Manager','Cashier','Accountant','Viewer')
MOBILE = ('MTN MoMo','Airtel Money','Zamtel Money')
CHANNELS = ('Cash','Bank','Mobile money','Card',*MOBILE)
ACTIONS = ('profile','shift','punch','advance','payroll','work','finish','finance','settle','goal','branding','reward')
KINDS = ('Purchase order','Quotation','Delivery','Batch check','Vehicle','Maintenance',
         'Driver assignment','Route','Ticket','Stock count','Supplier','Service','Compatibility','Warranty','Return','Trip result','Prescription check')
FINANCE = ('Supplier bill','Capital','Withdrawal','Asset purchase','Loan received',
           'Loan repayment','Tax provision','Tax paid','Statement balance','Inventory value')


def records(q,b,k):
    for row in q('select id,data from records where b=? and k=? order by id desc',(b,k)):
        yield dict(json.loads(row['data']),id=row['id'])


def get_role(q,b,uid):
    if not b:return 'Owner'
    return next((x['role'] for x in records(q,b,10) if x['employee']==uid),'Staff')


def allowed(role,op,d):
    if role=='Owner':return
    if op in ('punch','state','logout','security','activate','password'):return
    if op in ('profile','shift','advance','payroll','goal','branding','reward'):abort(403)
    if role=='Viewer':abort(403)
    if role=='Cashier' and op not in ('checkout','collect','close','done'):abort(403)
    if role=='Accountant' and op in ('checkout','collect','restock','stock','work','finish'):abort(403)
    if op in ('finance','settle') and role!='Accountant':abort(403)
    if op in ('work','finish') and role!='Manager' and role!='Staff':abort(403)


def visible(role,uid,k,data):
    if role=='Owner':return True
    if k in (10,11,12):return data['employee']==uid
    if k==14:return role=='Accountant'
    if k==13:return role in ('Staff','Manager','Viewer')
    return True


def handle(q,b,uid,role,op,d,now,unlocked,log):
    today=now[:10]
    def value(key,mandatory=True):
        v=d.get(key,'')
        require(isinstance(v,str) and len(v)<=100 and (not mandatory or v.strip()),'Check '+key)
        return v.strip()
    def number(key,minimum=0):
        n=d.get(key,0)
        require(type(n)==int and minimum<=n<=99999999900,'Invalid '+key)
        return n
    def day(key):
        try:return date.fromisoformat(value(key)).isoformat()
        except ValueError:abort(422,description='Invalid date')
    def period():
        m=value('month')
        try:date.fromisoformat(m+'-01')
        except ValueError:abort(422,description='Choose a month')
        return m
    def save(k,obj,rid=None):
        if rid:
            q('update records set data=? where id=? and b=? and k=?',(json.dumps(obj),rid,b,k))
        else:
            rid=q('insert into records(b,k,u,data) values(?,?,?,?) returning id',(b,k,uid,json.dumps(obj))).fetchone()['id']
        log(op.title(),b,record=rid,details=obj)
        return {'id':rid}
    def find(k,**fields):
        return next((x for x in records(q,b,k) if all(x.get(f)==v for f,v in fields.items())),None)
    def channel():
        ch=value('channel')
        require(ch in CHANNELS,'Choose a payment channel')
        return ch
    if op in ('profile','shift','punch','advance','payroll'):
        employee=uid if op=='punch' else number('employee',1)
        person=q('select name from users where id=? and b=?',(employee,b)).fetchone()
        if not person:abort(403)
        profile=find(10,employee=employee)
        obj=dict(employee=employee,name=person['name'],date=today)
        if op=='profile':
            require(value('role') in ROLES,'Unknown role')
            obj.update(full=value('full'),title=value('title'),role=value('role'),salary=number('salary'))
            return save(10,obj,profile and profile['id'])
        if op=='shift':
            start,end=value('start'),value('end')
            try:
                a,c=datetime.fromisoformat(start),datetime.fromisoformat(end)
                require(0<(c-a).total_seconds()<=86400,'Choose an end within 24 hours after the start')
            except (TypeError,ValueError):abort(422,description='Invalid shift')
            obj.update(date=a.date().isoformat(),start=start,end=end)
            require(not find(11,employee=employee,start=start),'Already scheduled')
            return save(11,obj)
        if op=='punch':
            if not b or role=='Owner':abort(403)
            active=next((x for x in records(q,b,11) if x['employee']==employee and x.get('arrival') and not x.get('departure')),None)
            if value('mode')=='in':
                require(not active,'Already clocked in')
                obj.update(arrival=now)
                return save(11,obj)
            require(active and value('mode')=='out','No active attendance record')
            rid=active.pop('id')
            active.update(departure=now,minutes=int((datetime.fromisoformat(now)-datetime.fromisoformat(active['arrival'])).total_seconds()/60))
            return save(11,active,rid)
        month=period()
        require(profile,'Save the employee profile first')
        entries=[x for x in records(q,b,12) if x['employee']==employee and x['month']==month]
        require(not any(x['kind']=='Payroll' for x in entries),'Payroll already posted for this employee and month')
        advances=sum(x['amount'] for x in entries)
        obj.update(month=month,full=profile['full'],note=value('note',False),channel=channel())
        require(obj['channel']!='Cash','Payroll must use a separate non-till payment channel')
        unlocked(today)
        if op=='advance':
            amount=number('amount',1)
            require(advances+amount<=profile['salary'],'Advances exceed base pay')
            obj.update(kind='Advance',amount=amount)
        else:
            bonus,deductions=number('bonus'),number('deductions')
            net=profile['salary']+bonus-deductions-advances
            require(net>=0 and net==number('net'),'Check net pay and refresh before posting')
            obj.update(kind='Payroll',salary=profile['salary'],bonus=bonus,deductions=deductions,advances=advances,amount=net)
        return save(12,obj)
    if op in ('work','finance'):
        kind=value('kind')
        require(kind in (KINDS if op=='work' else FINANCE),'Unknown record type')
        obj=dict(date=today,kind=kind,name=value('name'),note=value('note',False),amount=number('amount'),due=day('due'))
        if op=='work':
            obj.update(ref=value('ref',False),units=number('units'))
            if kind=='Ticket':
                vehicle=''.join(obj['ref'].upper().split())
                seat=number('units',1)
                departure=value('departure')
                from datetime import time
                try:departure=time.fromisoformat(departure).strftime('%H:%M')
                except ValueError:abort(422,description='Enter a departure time')
                require(vehicle and seat<=999 and obj['due']>=today,'Check bus registration, seat and date.')
                obj.update(ref=vehicle,departure=departure)
                for ticket in records(q,b,13):
                    if ticket.get('kind')!='Ticket' or ticket.get('finished'):continue
                    require(any(ticket.get(field)!=obj[field] for field in ('due','departure','ref','units')),
                            'This seat is already booked on that departure.')
            if kind in ('Compatibility','Warranty','Return','Prescription check'):
                require(obj['ref'],'Reference required.')
            if kind=='Trip result':
                obj['cost']=number('cost')
                require(obj['ref'],'Driver reference required.')
            return save(13,obj)
        require(role=='Owner' or kind in ('Statement balance','Inventory value','Supplier bill','Tax provision'),'Owner access required')
        unlocked(today)
        obj.update(channel=channel())
        require(obj['channel']!='Cash' or kind=='Statement balance','Use a non-till account')
        require(obj['amount'] or kind in ('Statement balance','Inventory value'),'Enter a positive amount')
        return save(14,obj)
    if op in ('finish','settle'):
        k=13 if op=='finish' else 14
        obj=find(k,id=number('id',1))
        if not obj or obj.get('finished'):abort(409)
        rid=obj.pop('id')
        if k==14:
            if role!='Owner' or obj['kind']!='Supplier bill':abort(403)
            unlocked(today)
            obj['channel']=channel()
            require(obj['channel']!='Cash','Use a non-till account')
            expense=dict(name=obj['name'],date=today,amount=obj['amount'],type='Expense',payment=obj['channel'],
                         category='Supplier',qty=0,note='Supplier bill #'+str(rid),bill=rid)
            obj['transaction']=save(2,expense)['id']
        obj['finished']=today
        return save(k,obj,rid)
    if op=='branding':
        previous=find(16)
        return save(16,dict(group=value('group',False),contact=value('contact',False),
                            footer=value('footer',False),loyalty=value('loyalty')=='On'),previous and previous['id'])
    if op=='reward':
        require((find(16) or {}).get('loyalty'),'Enable rewards first.')
        customer=value('customer')
        earned=sum(x.get('customer')==customer and x['status']=='Paid' for x in records(q,b,9))
        spent=sum(x['units'] for x in records(q,b,17) if x['customer']==customer)
        require(earned-spent>=10 and number('expected')==earned-spent,'Check current stamps.')
        return save(17,dict(customer=customer,units=10,date=today,note=value('note')))
    if op=='goal':
        m=period()
        old=find(15,month=m)
        return save(15,dict(month=m,amount=number('amount',1)),old and old['id'])
    abort(400)
