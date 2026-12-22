"""Run against a fresh isolated SQLite copy."""
import os
import tempfile

if os.getenv('RENDER') or os.getenv('DATABASE_URL'):
    raise SystemExit('Local checks only')
tmp=tempfile.TemporaryDirectory()
os.environ['LEDGER_DB']=tmp.name+'/check.sqlite'
import server as s

with s.connect() as c:
    c.execute('insert into users(name,pw) values(?,?)',('owner',s.generate_password_hash('fictional-test-only')))
owner,staff=s.app.test_client(),s.app.test_client()
def api(client,op,status=200,**d):
    r=client.post('/api/'+op,json=d,headers={'X-Ledger':'1'})
    assert r.status_code==status,(op,status,r.status_code,r.data[:250])
    return r.json

def setup():
    api(owner,'login',name='owner',password='fictional-test-only')
    for name in ('One','Two'):api(owner,'business',name=name,note='Pharmacy')
    api(owner,'staff',b=1,name='Staff',password='fictional-test-only')
    api(staff,'login',name='Staff',password='fictional-test-only')

if __name__=='__main__':
    setup()
    day=s.clock()[:10]
    item=dict(b=1,name='Vitamin C',detail='Lot A',expiry='2099-01-01',barcode='12345678',price=750,low=2,id=0)
    api(staff,'product',403,**item)
    pid=api(owner,'product',**item)['id']
    api(owner,'product',422,**item)
    api(staff,'restock',403,b=2,id=pid,qty=8)
    api(staff,'restock',b=1,id=pid,qty=8)
    line=dict(product=pid,price=750,qty=3)
    sale=dict(b=1,ref='a',lines=[line],payment='Cash',tender=2500)
    api(staff,'checkout',422,**dict(sale,lines=[dict(line,price=1)]))
    api(staff,'checkout',422,**dict(sale,tender=1))
    rid=api(staff,'checkout',**sale)['id']
    assert rid==api(staff,'checkout',**sale)['id']
    tx=api(owner,'state')['db'][2]
    assert len(tx)==1 and tx[0]['amount']==2250
    api(owner,'void',409,id=tx[0]['id'],b=1,reason='test')
    invoice=api(staff,'checkout',**dict(sale,ref='b',payment='Invoice',customer='Test',due=day))['id']
    api(staff,'checkout',422,**dict(sale,ref='c'))
    api(staff,'cancel',403,b=1,id=invoice,reason='test')
    partial=dict(b=1,id=invoice,payment='Cash',instalment=750,expected=2250)
    api(staff,'collect',**partial)
    api(staff,'collect',422,**partial)
    api(staff,'collect',422,**dict(partial,expected=1500,instalment=1501))
    entries=[x for x in api(owner,'state')['db'][2] if x.get('sale')==invoice]
    assert [(x['qty'],x['amount']) for x in entries]==[(0,750)]
    api(staff,'collect',b=1,id=invoice,payment='Mobile money',expected=1500)
    entries=[x for x in api(owner,'state')['db'][2] if x.get('sale')==invoice]
    assert sum(x['qty'] for x in entries)==3 and sum(x['amount'] for x in entries)==2250
    api(staff,'collect',422,b=1,id=invoice,payment='Mobile money')
    api(owner,'cancel',b=1,id=invoice,reason='Refund')
    db=api(staff,'state')['db']
    assert len(db[2])==1 and len(db[9])==2
    api(staff,'close',b=1,opening=0,cash=2250,date=day,ids=sorted(x['id'] for x in db[2]+db[6]))
    api(owner,'cancel',423,b=1,id=rid,reason='Locked')
    api(staff,'checkout',423,**dict(sale,ref='d'))
    bad=api(owner,'product',**dict(item,b=2,expiry='2001-01-01'))['id']
    api(owner,'restock',b=2,id=bad,qty=8)
    api(owner,'checkout',422,**dict(sale,b=2,lines=[dict(line,product=bad)]))
    api(staff,'checkout',403,**dict(sale,b=2))
    assert all(x['b']==1 for x in api(staff,'state')['db'][8])
    print('POS checks passed')
