import os,sys,json,time,threading,sqlite3,platform,hashlib
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root.parents[1]))
from app.db import Database
from app.schemas import ProductCreate,Adjustment,OrderCreate
from app import service
results=[]
for n in (50,100):
 for stock in (1,10):
  for repeat in range(1,4):
   name=f'n{n}_stock{stock}_repeat{repeat}'
   path=root/(name+'.db')
   if path.exists(): raise RuntimeError('Refusing to overwrite database')
   db=Database(path);db.initialize()
   pid=service.create_product(db,ProductCreate(sku='SYNTHETIC',name='Synthetic product',price_cents=100))['id']
   service.adjust_stock(db,pid,Adjustment(delta=stock,request_key='initial-stock',reason='Synthetic experiment'))
   barrier=threading.Barrier(n)
   def buy(i):
    barrier.wait(timeout=30)
    start=time.perf_counter()
    try:
     order=service.place_order(db,OrderCreate(request_key=f'request-{i:05}',items=[{'product_id':pid,'quantity':1}]))
     result={'i':i,'outcome':'created','order_id':order['id']}
    except service.BusinessError as exc: result={'i':i,'outcome':exc.code,'status':exc.status}
    except Exception as exc: result={'i':i,'outcome':'unexpected_error','error_type':type(exc).__name__,'error':str(exc)}
    result['elapsed_ms']=round((time.perf_counter()-start)*1000,3)
    return result
   with ThreadPoolExecutor(max_workers=n) as pool: rows=list(pool.map(buy,range(n)))
   with db.connection() as c:
    available=c.execute('select available from inventory').fetchone()[0]
    orders=c.execute('select count(*) from orders').fetchone()[0]
    sales=c.execute("select count(*),coalesce(sum(delta),0) from stock_movements where kind='SALE'").fetchone()
    ledger=c.execute('select coalesce(sum(delta),0) from stock_movements').fetchone()[0]
    unique=c.execute('select count(distinct request_key) from orders').fetchone()[0]
   counts=dict(Counter(x['outcome'] for x in rows))
   integrity=service.check_integrity(db,100)
   r={'case':name,'concurrent_threads':n,'initial_stock':stock,'quantity_per_request':1,'counts':counts,'remaining_stock':available,'orders':orders,'distinct_order_keys':unique,'sale_movements':sales[0],'sale_delta':sales[1],'ledger_balance':ledger,'oversold_units':max(0,orders-stock),'duplicate_order_keys':orders-unique,'integrity':integrity,'requests':rows}
   r['matches_expected']=counts=={'created':stock,'INSUFFICIENT_STOCK':n-stock} and available==0 and orders==stock and sales[0]==stock and ledger==0 and integrity['healthy']
   results.append(r)
   print(json.dumps({k:v for k,v in r.items() if k not in ('requests','integrity')}),flush=True)
report={'environment':{'platform':platform.platform(),'python':sys.version,'sqlite':sqlite3.sqlite_version,'cpu_logical':os.cpu_count(),'journal':'WAL','busy_timeout_ms':5000},'method':'Direct service-layer calls, independent SQLite connections, synchronized thread barrier; not HTTP/TCP or real users','code_sha256':{x:hashlib.sha256((root.parents[1]/x).read_bytes()).hexdigest() for x in ('app/db.py','app/service.py','app/schema.sql')},'results':results}
(root/'results.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print('REPORT',root/'results.json',flush=True)
