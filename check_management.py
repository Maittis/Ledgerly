"""Isolated role, privacy, attendance, payroll and settlement checks."""
from check_shop import s, api, setup, owner, staff

setup()
today=s.clock()[:10]
month=today[:7]
uid=api(staff,'state')['uid']
api(owner,'staff',b=1,name='Other',password='fictional-test-only')
other=s.app.test_client()
api(other,'login',name='Other',password='fictional-test-only')
profile=dict(employee=uid,b=1,full='Staff Example',title='Sales',salary=400000,role='Cashier')
api(staff,'profile',403,**profile)
api(owner,'profile',403,**dict(profile,b=2))
api(owner,'profile',**profile)
assert api(staff,'state')['role']=='Cashier'
api(staff,'entry',403,k=2,b=1)
api(owner,'shift',employee=uid,b=1,start=today+'T08:00',end=today+'T17:00')
api(staff,'punch',b=1,mode='in')
api(staff,'punch',422,b=1,mode='in')
api(staff,'punch',b=1,mode='out')
api(staff,'punch',422,b=1,mode='out')
base=dict(b=1,employee=uid,month=month,channel='Bank')
api(owner,'advance',**base,amount=30000)
api(staff,'payroll',403,**base,net=370000)
api(owner,'payroll',422,**base,net=400000)
api(owner,'payroll',**base,net=370000)
api(owner,'payroll',422,**base,net=370000)
api(owner,'advance',422,**base,amount=500)
assert len(api(staff,'state')['db'][12])==2
assert all(not api(other,'state')['db'][k] for k in [10,11,12])
api(owner,'profile',**dict(profile,role='Accountant'))
bill=api(staff,'finance',b=1,name='Supplier',kind='Supplier bill',amount=20000,channel='Bank',due=today)['id']
api(staff,'settle',403,b=1,id=bill,channel='Bank')
api(owner,'settle',b=1,id=bill,channel='MTN MoMo')
api(owner,'settle',409,b=1,id=bill,channel='MTN MoMo')
assert not api(other,'state')['db'][14]
assert len(api(owner,'state')['db'][2])==1
api(owner,'goal',b=1,month=month,amount=120000)
work=api(owner,'work',b=1,kind='Purchase order',name='Stock',due=today)['id']
api(staff,'finish',403,b=1,id=work)
api(owner,'profile',**dict(profile,role='Manager'))
api(staff,'finish',b=1,id=work)
api(owner,'profile',**dict(profile,role='Viewer'))
api(staff,'checkout',403,b=1)
api(staff,'product',403,b=1)
api(staff,'close',403,b=1)
print('Management checks passed')
api(owner,'business',name='Buses',note='Bus transport')
ticket=dict(b=3,kind='Ticket',name='Lusaka',due=today,ref='ABC 123',units=1,departure='08:30')
seat=api(owner,'work',**ticket)['id']
api(owner,'work',422,**dict(ticket,ref='abc123'))
api(owner,'work',**dict(ticket,departure='09:30'))
api(owner,'finish',b=3,id=seat)
api(owner,'work',**ticket)
api(owner,'work',b=3,kind='Trip result',name='Lusaka',ref='Driver',amount=60000,cost=20000,due=today)
print('Seat checks passed')
api(staff,'branding',403,b=1,loyalty='On')
api(owner,'branding',b=3,group='Fleet',loyalty='On')
assert not api(staff,'state')['db'][16]
api(owner,'reward',422,b=3,customer='A',expected=10,note='Gift')
pid=api(owner,'product',b=3,id=0,name='Ride',barcode='01',low=0,price=1000)['id']
for n in range(10):
    api(owner,'checkout',b=3,ref='ride'+str(n),customer='A',payment='Cash',lines=[dict(product=pid,price=1000,qty=1)])
api(owner,'reward',b=3,customer='A',expected=10,note='Gift')
api(owner,'reward',422,b=3,customer='A',expected=10,note='Gift')
assert len(api(owner,'state')['db'][17])==1 and not api(staff,'state')['db'][17]
print('Reward checks passed')
api(staff,'businessType',403,name='Staff type')
api(owner,'businessType',422,name='PHARMACY')
api(owner,'businessType',name='  Food   & Drinks  ')
api(owner,'businessType',422,name='food & drinks')
assert api(owner,'state')['customTypes']==['Food & Drinks']
assert api(staff,'state')['customTypes']==[]
api(owner,'business',name='Cafe',note='Food & Drinks')
pid=api(owner,'product',b=4,id=0,name='Tea',barcode='02',price=800,low=1,tracked=True,detail='Bag')['id']
assert next(x for x in api(owner,'state')['db'][8] if x['id']==pid)['tracked']
assert api(owner,'backup',current='fictional-test-only')['business_types'][0]['name']=='Food & Drinks'
print('Owner business type checks passed')
