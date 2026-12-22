import os, sqlite3, secrets, sys, getpass, time, json, re
from datetime import date, datetime, timezone, timedelta
def clock():return datetime.now(timezone(timedelta(hours=2))).isoformat(timespec="seconds")
from pathlib import Path
from flask import Flask, request, g, abort, send_file
from werkzeug.security import generate_password_hash, check_password_hash
from waitress import serve

app=Flask(__name__,static_folder=None)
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

with connect() as c:
    if url:c.initialize()
    else:c.executescript("""
    CREATE TABLE IF NOT EXISTS businesses(id INTEGER PRIMARY KEY,name TEXT UNIQUE,note TEXT);
    CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY,name TEXT UNIQUE COLLATE NOCASE,pw TEXT,b INTEGER,active INTEGER DEFAULT 1);
    CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY,u INTEGER,expires INTEGER);
    CREATE TABLE IF NOT EXISTS records(id INTEGER PRIMARY KEY,b INTEGER,k INTEGER,u INTEGER,data TEXT,created TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS failures(ip TEXT,t INTEGER);
    """)
    if url and not c.execute("select id from users where b is null").fetchone():
        secret=os.environ.get('OWNER_PASSWORD','').strip()
        if not 12<=len(secret)<=128:raise RuntimeError('Set OWNER_PASSWORD for first startup')
        c.execute("insert into users(name,pw) values('owner',?)",(generate_password_hash(secret),))
c.close()

@app.get('/healthz')
def health():
    return {'ok':True}

@app.teardown_request
def close(error):
    if 'db' in g:g.db.close()

@app.after_request
def headers(r):
    r.headers.update({'Cache-Control':'no-store','X-Frame-Options':'DENY','X-Content-Type-Options':'nosniff','Content-Security-Policy':"default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'unsafe-inline'; font-src data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"})
    return r

@app.get('/')
def home():return send_file(base/'index.html')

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
        if op=='login':
            q('delete from failures where t<?',(now-300,))
            q('delete from sessions where expires<?',(now,))
            ip=request.remote_addr
            if q('select count(*) as attempts from failures where ip=?',(ip,)).fetchone()['attempts']>=15:abort(429)
            u=q('select * from users where lower(name)=lower(?) and active=1',(field('name'),)).fetchone()
            if not u or not check_password_hash(u['pw'],field('password',128)):
                q('insert into failures values(?,?)',(ip,now))
                return {},401
            token=secrets.token_urlsafe(32)
            q('insert into sessions values(?,?,?)',(token,u['id'],now+28800))
            r=app.json.response({})
            r.set_cookie('ledger',token,httponly=True,samesite='Strict',secure=bool(os.getenv('RENDER')) or os.getenv('HTTPS')=='1')
            return r
        q('BEGIN' if op=='state' else 'BEGIN IMMEDIATE')
        u=q('select users.* from users join sessions on users.id=sessions.u where token=? and expires>? and active=1',(token,now)).fetchone()
        if not u:abort(401)
        b=u['b']
        if op=='logout':
            q('delete from sessions where token=?',(token,))
            return {}
        if op=='password':
            if not check_password_hash(u['pw'],field('current',128)):abort(403)
            q('update users set pw=? where id=?',(password(),u['id']))
            q('delete from sessions where u=?',(u['id'],))
            return {}
        if op=='state':
            db=[[],[dict(x) for x in q('select * from businesses where ? is null or id=?',(b,b))],[],[],[],[],[]]
            for x in q('select r.*,users.name author from records r join users on users.id=r.u where ? is null or r.b=? order by r.id desc',(b,b)):
                db[x['k']].append(dict(json.loads(x['data']),id=x['id'],b=x['b'],author=x['author'],created=x['created']))
            return dict(db=db,name=u['name'],b=b,staff=[] if b else [dict(x) for x in q('select id,name,b,active from users where b is not null')])
        if op in ('business','staff','toggle','void') and b:abort(403)
        if op=='business':
            note=field('note')
            if note not in ['Pharmacy','Auto spares','Bus transport','General']:abort(400)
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
                    k=5
                q('insert into records(b,k,u,data) values(?,?,?,?)',(target,k,u['id'],json.dumps(data)))
                if k==5 and x:q('delete from records where id=?',(x['id'],))
        elif op=='staff':
            try:q('insert into users(name,pw,b) values(?,?,?)',(field('name'),password(),target))
            except conflicts:abort(409)
        elif op=='toggle':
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
            if k==3:data['done']=False
            q('insert into records(b,k,u,data) values(?,?,?,?)',(target,k,u['id'],json.dumps(data)))
        elif op in ('done','void'):
            x=q('select * from records where id=? and b=?',(d['id'],target)).fetchone()
            if not x:abort(403)
            if op=='done' and x['k']==3:
                data=json.loads(x['data'])
                data.update(done=bool(d.get('done')),updated=u['name'])
                q('update records set data=? where id=?',(json.dumps(data),x['id']))
            elif op=='void' and x['k']!=5:
                if x['k'] in (2,6):unlocked(json.loads(x['data'])['date'])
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
