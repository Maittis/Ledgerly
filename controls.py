import json, zlib, base64, secrets, hashlib, time
import pyotp
from flask import abort

def setup(c,pg):
    key='serial' if pg else 'integer'
    c.execute(f'create table if not exists business_types(id {key} primary key,name text unique not null)')
    c.execute(f'create table if not exists audit(id {key} primary key,stamp text,actor text,b integer,event text,details text,device text)')
    c.execute('create table if not exists snapshots(day text primary key,payload text)')
    c.execute('create table if not exists settings(id integer primary key,threshold bigint)')
    c.execute('insert into settings values(1,100000) on conflict(id) do nothing')
    c.execute('create table if not exists mfa(uid integer primary key,secret text,enabled integer,last_step bigint,recovery text)')
    if pg:
        c.execute("""CREATE OR REPLACE FUNCTION ledgerly.protect_history() RETURNS trigger
        LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'Read-only audit trail'; END $$""")
        c.execute('DROP TRIGGER IF EXISTS protect_history ON ledgerly.audit')
        c.execute('CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE OR TRUNCATE ON ledgerly.audit FOR EACH STATEMENT EXECUTE FUNCTION ledgerly.protect_history()')
    else:
        for verb in ['UPDATE','DELETE']:
            c.execute(f"CREATE TRIGGER IF NOT EXISTS protect_{verb} BEFORE {verb} ON audit BEGIN SELECT RAISE(ABORT,'Read-only audit trail'); END")

def snapshot(q,day):
    if day and q('select day from snapshots where day=?',(day,)).fetchone():return
    content={'currency':'ZMW','format':1}
    for table in ['business_types','businesses','users','records','settings']+([] if day else ['audit']):
        cols='id,name,b,active' if table=='users' else '*'
        content[table]=[dict(r) for r in q(f'select {cols} from {table} order by id')]
    if not day:return content
    payload=base64.b64encode(zlib.compress(json.dumps(content).encode())).decode()
    q('insert into snapshots values(?,?) on conflict(day) do nothing',(day,payload))
    q('delete from snapshots where day not in (select day from snapshots order by day desc limit 7)')

def digest(code):return hashlib.sha256(code.encode()).hexdigest()

def verify(q,uid,code):
    row=q('select * from mfa where uid=?',(uid,)).fetchone()
    if not row or not isinstance(code,str) or not code.strip():return False
    code=code.strip()
    if row['enabled'] and secrets.compare_digest(row['recovery'],digest(code)):
        q('delete from mfa where uid=?',(uid,))
        q('delete from sessions where u=?',(uid,))
        return 'recovered'
    step=int(time.time())//30
    if not code.isascii() or not code.isdigit():return False
    otp=pyotp.TOTP(row['secret'])
    for n in (step,step-1,step+1):
        if n>row['last_step'] and otp.verify(code,for_time=n*30):
            return q('update mfa set last_step=? where uid=? and last_step<?',(n,uid,n)).rowcount==1
    return False

def reconcile(q,b,day,d):
    opening=d.get('opening')
    if type(opening)!=int or not 0<=opening<=9999999999999:abort(422)
    sales=expenses=0
    for row in q("select k,data from records where b=? and k in (2,7) and json_extract(data,'$.date')=?",(b,day)):
        if row['k']==7:abort(412)
        item=json.loads(row['data'])
        if item.get('payment')!='Cash':continue
        if item['type']=='Revenue':sales+=item['amount']
        else:expenses+=item['amount']
    expected=opening+sales-expenses
    variance=d['cash']-expected
    note=d.get('note','')
    if not isinstance(note,str) or len(note)>100 or (variance and not note.strip()):abort(422)
    return dict(opening=opening,cashSales=sales,cashExpenses=expenses,expected=expected,variance=variance)
