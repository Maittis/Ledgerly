import sys,os,tempfile
if os.getenv("DATABASE_URL") or os.getenv("RENDER"):raise SystemExit("Run locally only")
with tempfile.TemporaryDirectory(dir='.') as temp:
 os.environ['LEDGER_DB']=temp+'/test.db'
 import server as s
 with s.connect() as c:c.execute('insert into users(name,pw) values(?,?)',('owner',s.generate_password_hash('fictional-test-only')))
 o=s.app.test_client();u=s.app.test_client()
 def post(client,op,expected=200,**kw):
  r=client.post('/api/'+op,json=kw,headers={'X-Ledger':'1'})
  assert r.status_code==expected,(op,r.status_code,r.data)
  return r.json
 post(o,'login',name='owner',password='fictional-test-only')
 post(o,'business',name='One',note='Pharmacy')
 post(o,'business',name='Two',note='General')
 post(o,'staff',name='user',password='fictional-test-only',b=1)
 post(u,'login',name='user',password='fictional-test-only')
 d=s.clock()[:10]
 post(u,'stock',b=1,date=d,name='Item',qty=10)
 tx=dict(b=1,k=2,type='Revenue',date=d,amount=2500,name='Item',qty='2',payment='Cash')
 post(u,'entry',**tx)
 post(u,'close',403,b=2,date=d,ids=[],opening=0,cash=0)
 post(u,'close',b=1,date=d,ids=[1,2],opening=0,cash=2500)
 post(u,'entry',423,**tx)
 post(o,'void',423,b=1,id=1)
 post(u,'review',403,b=1,date=d,id=3,status='Approved')
 post(o,'review',b=1,date=d,id=3,status='Approved')
 assert post(o,'state')['db'][5][0]['status']=='Approved'
 post(o,'review',b=1,date=d,id=3,status='Returned')
 post(u,'entry',**tx)
 post(u,'close',b=1,date=d,ids=[1,2,4],opening=0,cash=5000)
 assert len(post(u,'state')['db'][5])==1
 print('Server checks passed')
 post(u,'history',403)
 post(u,'limit',403,limit=70000)
 post(o,'review',b=1,date=d,id=5,status='Returned')
 post(u,'entry',**dict(tx,type='Expense',amount=100000))
 state=post(o,'state')['db']
 assert len(state[7])==1 and len(state[2])==2
 post(u,'decide',403,b=1,id=6,approve=True)
 post(u,'close',412,b=1,date=d,ids=[1,2,4],opening=0,cash=5000)
 post(o,'decide',b=1,id=6,approve=True)
 post(u,'entry',**dict(tx,payment='Mobile money'))
 closing=dict(b=1,date=d,ids=[1,2,4,6,7],opening=100000,cash=4500)
 post(u,'close',422,**closing)
 post(u,'close',**closing,note='Drawer short')
 state=post(o,'state')['db']
 assert state[5][0]['variance']==-500 and state[5][0]['expected']==5000
 assert post(o,'history')['dates']
 backup=post(o,'backup',current='fictional-test-only')
 assert 'pw' not in backup['users'][0] and 'sessions' not in backup
 post(u,'backup',403)
 import base64,sqlite3
 copy=sqlite3.connect(':memory:')
 copy.deserialize(base64.b64decode(post(o,'backup',current='fictional-test-only',format='sqlite')['sqlite']))
 assert copy.execute('select count(*) from records').fetchone()[0]==len(backup['records'])
 assert copy.execute('select count(*) from sessions').fetchone()[0]==0
 copy.close()
 import pyotp
 secret=post(u,'security',current='fictional-test-only')['secret']
 otp=pyotp.TOTP(secret).now()
 key=post(u,'activate',code=otp)['recovery']
 post(u,'logout')
 creds=dict(name='user',password='fictional-test-only')
 post(u,'login',401,**creds)
 post(u,'login',401,code=otp,**creds)
 post(u,'login',code=key,**creds)
 assert not post(u,'state')['mfa']
 print('Controls passed')
 import subprocess,json,sqlite3
 with open(temp+'/export.json','w') as f:json.dump(backup,f)
 subprocess.run([sys.executable,'recover.py',temp+'/export.json',temp+'/copy.sqlite'],check=True)
 with sqlite3.connect(temp+'/copy.sqlite') as restored:
  assert restored.execute('select count(*) from records').fetchone()[0]==len(backup['records'])
  assert restored.execute('select count(*) from sessions').fetchone()[0]==0
  try:restored.execute('delete from audit')
  except sqlite3.IntegrityError:pass
  else:raise AssertionError('audit deletion allowed')
 print('Offline recovery passed')
