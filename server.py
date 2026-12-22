import os, sqlite3, secrets, sys, getpass, time, json, re
from datetime import date, datetime, timezone, timedelta
def clock():return datetime.now(timezone(timedelta(hours=2))).isoformat(timespec="seconds")
from pathlib import Path
from flask import Flask, request, g, abort, send_file
from werkzeug.security import generate_password_hash, check_password_hash
from waitress import serve
import controls, pyotp, retail, management

app=Flask(__name__,static_folder='assets')
app.config['MAX_CONTENT_LENGTH']=16384
base=Path(__file__).resolve().parent
path=os.getenv('LEDGER_DB',str(base/'ledger.sqlite'))
os.umask(0o077)
url=os.getenv('DATABASE_URL')
if os.getenv('RENDER') and not url:
    raise RuntimeError('Render requires persistent PostgreSQL storage')
if url:
    from postgres import Store, psycopg
    conflicts=(sqlite3.IntegrityError,psycopg.IntegrityError)
else:
    conflicts=(sqlite3.IntegrityError,)

def connect():
    if url:return Store(url)
    c=sqlite3.connect(path,timeout=10)
    c.row_factory=sqlite3.Row
    return c

SQLITE_SCHEMA="""
    CREATE TABLE IF NOT EXISTS businesses(id INTEGER PRIMARY KEY,name TEXT UNIQUE,note TEXT);
    CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY,name TEXT UNIQUE COLLATE NOCASE,pw TEXT,b INTEGER,active INTEGER DEFAULT 1);
    CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY,u INTEGER,expires INTEGER);
    CREATE TABLE IF NOT EXISTS records(id INTEGER PRIMARY KEY,b INTEGER,k INTEGER,u INTEGER,data TEXT,created TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS failures(ip TEXT,t INTEGER);
    """

def export_copy(data,format_name):
    if format_name!='sqlite':return data
    from recover import populate
    with sqlite3.connect(':memory:') as copy:
        copy.executescript(SQLITE_SCHEMA)
        controls.setup(copy,False)
        populate(copy,data)
        copy.commit()
        return dict(sqlite=controls.base64.b64encode(copy.serialize()).decode())

with connect() as c:
    if url:c.initialize()
    else:c.executescript(SQLITE_SCHEMA)
    controls.setup(c,bool(url))
    if url and not c.execute("select id from users where b is null").fetchone():
        secret=os.environ.get('OWNER_PASSWORD','').strip()
        if not 12<=len(secret)<=128:raise RuntimeError('Set OWNER_PASSWORD for first startup')
        c.execute("insert into users(name,pw) values('owner',?)",(generate_password_hash(secret),))
    if not c.execute('select day from snapshots limit 1').fetchone():
        controls.snapshot(c.execute,clock()[:10])
c.close()

@app.errorhandler(422)
def invalid(error):
    return {'message':error.description if error.description!=type(error).description else 'Check opening cash and explain any difference.'},422

@app.get('/worker.js')
def worker():return send_file(base/'assets'/'worker.js')

@app.get('/healthz')
def health():
    return {'ok':True}

@app.teardown_request
def close(error):
    if 'db' in g:g.db.close()

@app.after_request
def headers(r):
    r.headers.update({'Cache-Control':'no-store','X-Frame-Options':'DENY','X-Content-Type-Options':'nosniff','Content-Security-Policy':"default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; font-src data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"})
    return r

@app.get('/')
def home():return send_file(base/'index.html')

BUILTIN_TYPES=('Pharmacy','Auto spares','Bus transport','General')

def custom_types(q):
    return [x['name'] for x in q('select name from business_types order by name')]

def field(key,n=100):
    v=request.json.get(key)
    if not isinstance(v,str) or not 0<len(v.strip())<=n:abort(400)
    return v.strip()

def password():
    p=field('password',128)
    if len(p)<12:abort(400)
    return generate_password_hash(p)

@app.post('/api/<op>')
def api(op):
    if request.headers.get('X-Ledger')!='1' or not isinstance(request.json,dict):abort(400)
    d=request.json
    g.db=c=connect()
    q=c.execute
    token=request.cookies.get('ledger','')
    now=int(time.time())
    with c:
        def log(event,business=None,**details):
            q("insert into audit(stamp,actor,b,event,details,device) values(?,?,?,?,?,?)",
              (clock(),u['name'],business,event,json.dumps(details),request.user_agent.string[:160]))
        if op=='login':
            q('delete from failures where t<?',(now-300,))
            q('delete from sessions where expires<?',(now,))
            ip=request.remote_addr
            if q('select count(*) as attempts from failures where ip=?',(ip,)).fetchone()['attempts']>=15:abort(429)
            u=q('select * from users where lower(name)=lower(?) and active=1',(field('name'),)).fetchone()
            if not u or not check_password_hash(u['pw'],field('password',128)):
                q('insert into failures values(?,?)',(ip,now))
                return {},401
            factor=q('select enabled from mfa where uid=?',(u['id'],)).fetchone()
            if factor and factor['enabled']:
                success=controls.verify(q,u['id'],d.get('code'))
                if not success:
                    q('insert into failures values(?,?)',(ip,now))
                    log('Sign-in code rejected',u['b'])
                    return {},401
                if success=='recovered':log('Recovery code used',u['b'])
            log('Signed in',u['b'])
            token=secrets.token_urlsafe(32)
            q('insert into sessions values(?,?,?)',(token,u['id'],now+28800))
            r=app.json.response({})
            r.set_cookie('ledger',token,httponly=True,samesite='Strict',secure=bool(os.getenv('RENDER')) or os.getenv('HTTPS')=='1')
            return r
        q('BEGIN' if op=='state' else 'BEGIN IMMEDIATE')
        u=q('select users.* from users join sessions on users.id=sessions.u where token=? and expires>? and active=1',(token,now)).fetchone()
        if not u:abort(401)
        b=u['b']
        if op in ('history','backup','limit','decide','reset') and b:abort(403)
        uid=u['id']
        factor=q('select enabled from mfa where uid=?',(uid,)).fetchone()
        enabled=bool(factor and factor['enabled'])
        threshold=q('select threshold from settings where id=1').fetchone()['threshold']
        if op in ('reset','security','activate','backup','password'):
            bucket='account:'+str(uid)
            q('delete from failures where t<?',(now-300,))
            if q('select count(*) as n from failures where ip=?',(bucket,)).fetchone()['n']>=12:abort(429)
            if op!='activate' and not check_password_hash(u['pw'],field('current',128)):
                q('insert into failures values(?,?)',(bucket,now))
                return {},403
            if op=='activate' or (op=='security' and enabled):
                if (op=='activate' and enabled) or not controls.verify(q,uid,d.get('code')):
                    q('insert into failures values(?,?)',(bucket,now))
                    return {},403
        if op=='security':
            if enabled:
                q('delete from mfa where uid=?',(uid,))
                q('delete from sessions where u=? and token<>?',(uid,token))
                log('Two-step login disabled',b)
                return {}
            secret=pyotp.random_base32()
            q('delete from mfa where uid=?',(uid,))
            q('insert into mfa values(?,?,0,0,?)',(uid,secret,''))
            return dict(secret=secret)
        if op=='activate':
            key=secrets.token_hex(16)
            q('update mfa set enabled=1,recovery=? where uid=?',(controls.digest(key),uid))
            q('delete from sessions where u=? and token<>?',(uid,token))
            log('Two-step login enabled',b)
            return dict(recovery=key)
        if op=='history':
            before=d.get('before',2147483647)
            if type(before)!=int:abort(400)
            return dict(events=[dict(x) for x in q('select * from audit where id<? order by id desc limit 100',(before,))],
                        dates=[x['day'] for x in q('select day from snapshots order by day desc')])
        if op=='backup':
            day=d.get('day','')
            log('Downloaded backup',day=day)
            if not day:return export_copy(controls.snapshot(q,None),d.get('format'))
            row=q('select payload from snapshots where day=?',(day,)).fetchone()
            if not row:abort(404)
            return export_copy(json.loads(controls.zlib.decompress(controls.base64.b64decode(row['payload']))),d.get('format'))
        if op=='limit':
            n=d.get('limit')
            if type(n)!=int or not 1<=n<=99999999900:abort(400)
            q('update settings set threshold=? where id=1',(n,))
            log('Expense threshold changed',previous=threshold,amount=n)
            return {}
        if op=='reset':
            staff=q('select * from users where id=? and b is not null',(d.get('id'),)).fetchone()
            if not staff:abort(404)
            q('update users set pw=? where id=?',(password(),staff['id']))
            q('delete from sessions where u=?',(staff['id'],))
            log('Staff password reset',staff['b'],name=staff['name'])
            return {}
        if op=='logout':
            log('Signed out',b)
            q('delete from sessions where token=?',(token,))
            return {}
        if op=='password':
            log('Password changed',b)
            q('update users set pw=? where id=?',(password(),u['id']))
            q('delete from sessions where u=?',(u['id'],))
            return {}
        role=management.get_role(q,b,uid)
        management.allowed(role,op,d)
        if op=='state':
            db=[[],[dict(x) for x in q('select * from businesses where ? is null or id=?',(b,b))],[],[],[],[],[],[],[],[]]
            db.extend([] for _ in range(8))
            for x in q('select r.*,users.name author from records r join users on users.id=r.u where ? is null or r.b=? order by r.id desc',(b,b)):
                if not management.visible(role,uid,x['k'],json.loads(x['data'])):continue
                db[x['k']].append(dict(json.loads(x['data']),id=x['id'],b=x['b'],author=x['author'],created=x['created']))
            return dict(db=db,customTypes=[] if b else custom_types(q),uid=uid,role=role,threshold=threshold,mfa=enabled,name=u['name'],b=b,staff=[] if b else [dict(x) for x in q('select id,name,b,active from users where b is not null')])
        controls.snapshot(q,clock()[:10])
        if op in ('businessType','business','staff','toggle','void') and b:abort(403)
        if op=='businessType':
            name=' '.join(field('name').split())
            if len(name)>60 or not any(c.isalnum() for c in name):
                abort(422,description='Use a type name with a letter or number and up to 60 characters.')
            if name.casefold() in {n.casefold() for n in (*BUILTIN_TYPES,*custom_types(q))}:
                abort(422,description='That business type already exists. Choose it from the list.')
            q('insert into business_types(name) values(?)',(name,))
            log('Business type created',name=name)
            return dict(name=name)
        if op=='business':
            note=field('note')
            if note not in BUILTIN_TYPES and note not in custom_types(q):abort(400)
            log('Business created',name=field('name'),industry=note)
            try:q('insert into businesses(name,note) values(?,?)',(field('name'),note))
            except conflicts:abort(409)
            return {}
        target=d.get('b')
        if type(target)!=int or (b and b!=target) or not q('select id from businesses where id=?',(target,)).fetchone():abort(403)
        def closing(day):
            return q("select * from records where b=? and k=5 and json_extract(data,'$.date')=?",(target,day)).fetchone()
        def unlocked(day):
            x=closing(day)
            if x and json.loads(x['data'])['status']!='Returned':abort(423)
        if op in management.ACTIONS:
            return management.handle(q,target,uid,role,op,d,clock(),unlocked,log)
        if op in ('product','restock','checkout','collect','cancel'):
            return retail.handle(q,target,uid,b is None or (role=='Manager' and op=='product'),op,d,clock()[:10],unlocked,log)
        if op=='decide':
            row=q('select * from records where id=? and b=? and k=7',(d.get('id'),target)).fetchone()
            if not row:abort(409)
            data=json.loads(row['data'])
            unlocked(data['date'])
            if d.get('approve') is True:
                if data['type']=='Revenue':retail.check_movement(q,target,data,data.get('qty',0))
                data.update(approvedBy=u['name'],approvedAt=clock())
                q('update records set k=2,data=? where id=?',(json.dumps(data),row['id']))
                log('Transaction approved',target,record=row['id'],details=data)
            else:
                log('Transaction rejected',target,record=row['id'],details=data,reason=field('reason'))
                q('delete from records where id=?',(row['id'],))
            return {}
        if op in ('close','review','stock'):
            try:day=date.fromisoformat(field('date')).isoformat()
            except ValueError:abort(400)
            if day>clock()[:10]:abort(400)
            x=closing(day)
            if op=='review':
                if b or not x:abort(403)
                data=json.loads(x['data'])
                status=field('status')
                if status not in ('Approved','Returned') or (status=='Approved' and data['status']!='Pending') or data['status']=='Returned' or d.get('id')!=x['id']:abort(409)
                log('Closing '+status,target,record=x['id'],details=data)
                data.update(status=status,reviewer=u['name'],reviewed=clock())
                q('update records set data=? where id=?',(json.dumps(data),x['id']))
            else:
                unlocked(day)
                if op=='stock':
                    if type(d.get('qty'))!=int or not 0<d['qty']<1000000000:abort(400)
                    data=dict(date=day,name=field('name'),qty=d['qty'],detail=str(d.get('detail',''))[:100],other=str(d.get('other',''))[:100])
                    k=6
                else:
                    if type(d.get('cash'))!=int or not 0<=d['cash']<=9999999999999:abort(400)
                    ids=[r['id'] for r in q("select id from records where b=? and k in (2,6) and json_extract(data,'$.date')=? order by id",(target,day))]
                    if ids!=d.get('ids'):abort(409)
                    data=dict(date=day,status='Pending',submitted=clock(),cash=d['cash'],note=str(d.get('note',''))[:100])
                    data.update(controls.reconcile(q,target,day,d))
                    k=5
                log('Closing submitted' if k==5 else 'Stock received',target,details=data)
                q('insert into records(b,k,u,data) values(?,?,?,?)',(target,k,u['id'],json.dumps(data)))
                if k==5 and x:q('delete from records where id=?',(x['id'],))
        elif op=='staff':
            log('Staff added',target,name=field('name'))
            try:q('insert into users(name,pw,b) values(?,?,?)',(field('name'),password(),target))
            except conflicts:abort(409)
        elif op=='toggle':
            staff=q('select name,active from users where id=? and b=?',(d.get('id'),target)).fetchone()
            if not staff:abort(404)
            log('Access disabled' if staff['active'] else 'Access enabled',target,name=staff['name'])
            q('update users set active=1-active where id=? and b=?',(d['id'],target))
            q('delete from sessions where u in (select id from users where id=? and b=?)',(d['id'],target))
        elif op=='entry':
            k=d.get('k')
            if type(k)!=int or k not in (2,3,4):abort(400)
            data=dict(name=field('name'),note=str(d.get('note',''))[:250])
            if k in (2,3):
                try:data['date']=date.fromisoformat(field('date')).isoformat()
                except ValueError:abort(400)
            if k==2:
                if d.get('type') not in ('Revenue','Expense') or type(d.get('amount'))!=int or not 0<d['amount']<=99999999900:abort(400)
                qty=d.get('qty') or '0'
                if not isinstance(qty,str) or not re.fullmatch('[0-9]{1,9}',qty):abort(400)
                data['qty']=int(qty)
                unlocked(data['date'])
                data.update({key:str(d.get(key,''))[:100] for key in ['detail','other','payment','category']})
                data.update(amount=d['amount'],type=d['type'])
                if data['date']>clock()[:10] or data['payment'] not in [*management.CHANNELS,'Credit']:abort(400)
                if b and (data['date']<clock()[:10] or (data['type']=='Expense' and data['amount']>=threshold)):
                    k=7
            if k==2 and data['type']=='Revenue':retail.check_movement(q,target,data,data['qty'])
            if k==3:data['done']=False
            log({2:'Transaction recorded',3:'Task created',4:'Contact created',7:'Transaction awaiting approval'}[k],target,details=data if k in (2,7) else {'name':data['name']})
            q('insert into records(b,k,u,data) values(?,?,?,?)',(target,k,u['id'],json.dumps(data)))
        elif op in ('done','void'):
            x=q('select * from records where id=? and b=?',(d['id'],target)).fetchone()
            if not x:abort(403)
            if op=='done' and x['k']==3:
                data=json.loads(x['data'])
                log('Task updated',target,record=x['id'],done=bool(d.get('done')))
                data.update(done=bool(d.get('done')),updated=u['name'])
                q('update records set data=? where id=?',(json.dumps(data),x['id']))
            elif op=='void' and x['k'] in (2,3,4,6):
                if x['k'] in (2,6):unlocked(json.loads(x['data'])['date'])
                old=json.loads(x['data'])
                if old.get('sale') or old.get('bill'):abort(409)
                if x['k']==6:retail.check_movement(q,target,old,old['qty'])
                log('Record removed',target,record=x['id'],originalUser=x['u'],kind=x['k'],reason=field('reason'),details=json.loads(x['data']) if x['k'] in (2,6) else {})
                q('delete from records where id=?',(x['id'],))
            else:abort(400)
        else:abort(404)
        return {}

if __name__=='__main__':
    if 'init' in sys.argv:
        p=getpass.getpass('Choose owner password (12–128 characters): ').strip()
        if not 12<=len(p)<=128 or p!=getpass.getpass('Confirm password: ').strip():sys.exit('Invalid or mismatched password')
        with connect() as c:
            c.execute("insert into users(name,pw) values('owner',?) on conflict(name) do update set pw=excluded.pw",(generate_password_hash(p),))
            c.execute('delete from sessions where u in (select id from users where b is null)')
    elif 'backup' in sys.argv:
        if url:sys.exit('Use pg_dump for PostgreSQL backups')
        with connect() as c,sqlite3.connect('backup-'+str(time.time_ns())+'.sqlite') as dest:c.backup(dest)
    else:
        serve(app,host='0.0.0.0' if os.getenv('RENDER') else '127.0.0.1',
              port=int(os.getenv('PORT','8080')))
