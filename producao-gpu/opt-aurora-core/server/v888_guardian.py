
import asyncio, json, os, uuid, time, threading, contextvars, collections
from fastapi import APIRouter, Request, HTTPException

MAX_BODY=2*1024*1024
MAX_RESPONSE=16*1024*1024
def _env(name,default):
    try:return int(os.environ.get(name,default))
    except ValueError:return default
MAX_ACTIVE=max(1,_env('AURORA_GUARDIAN_MAX_ACTIVE',1))
MAX_QUEUE=_env('AURORA_GUARDIAN_MAX_QUEUE',6)            # waiting requests, all principals
MAX_QUEUE_PER=_env('AURORA_GUARDIAN_MAX_QUEUE_PER',3)    # waiting requests of one principal
QUEUE_WAIT=_env('AURORA_GUARDIAN_QUEUE_WAIT',30)         # seconds a request may wait for a slot
AGING=_env('AURORA_GUARDIAN_AGING',20)                   # a waiter older than this is served next (anti-starvation)
MAX_PROCESSING=_env('AURORA_GUARDIAN_MAX_PROCESSING',200)
MAX_READERS=16
CANCEL_GRACE=15
COUNTS={'accepted':0,'busy':0,'rejected':0,'failed':0,'completed':0,'cancelled':0,'queued':0,'timeouts':0}
CTX=contextvars.ContextVar('aurora_guardian_ctx',default=None)
LOCK=threading.Lock()

def increment(key):
    with LOCK:COUNTS[key]+=1

def _principal(scope):
    for k,v in scope.get('headers',[]):
        if k.lower()==b'x-aurora-principal':
            p=''.join(c for c in v.decode('latin-1')[:40] if c.isalnum() or c in '-_:.')
            return p or 'personal'
    return 'personal'

class Scheduler:
    """Start-time fair queueing over principals + aging. Runs on the event loop. A lease keeps its slot after the request returns."""
    def __init__(self):
        self.active=0;self.queues={};self.vt={};self.clock=0.0;self.leases={};self.readers=0
        self.weights={'personal':2.0}
    def waiting(self):return sum(len(q) for q in self.queues.values())
    def snapshot(self):
        return {'policy':'fair-queue(start-time)+aging','max_queue':MAX_QUEUE,'max_queue_per_principal':MAX_QUEUE_PER,'queue_wait_seconds':QUEUE_WAIT,
                'aging_seconds':AGING,'waiting':{p:len(q) for p,q in self.queues.items() if q},'leases':len(self.leases)}
    def _pick(self):
        now=time.monotonic();live=[p for p,q in self.queues.items() if q]
        if not live:return None
        aged=[p for p in live if now-self.queues[p][0][1]>AGING]
        if aged:return min(aged,key=lambda p:self.queues[p][0][1])      # oldest waiter first: no starvation
        return min(live,key=lambda p:self.vt.get(p,self.clock))
    def _grant(self,p):
        start=max(self.vt.get(p,0.0),self.clock);self.clock=start
        self.vt[p]=start+1.0/self.weights.get(p,1.0)
    async def acquire(self,principal):
        """Returns when a slot is held. Raises 'busy' if limits are exceeded or the wait expires."""
        if self.active<MAX_ACTIVE and not self.waiting():
            self.active+=1;self._grant(principal);increment('accepted');return
        q=self.queues.setdefault(principal,collections.deque())
        if self.waiting()>=MAX_QUEUE or len(q)>=MAX_QUEUE_PER:raise Busy()
        fut=asyncio.get_running_loop().create_future();entry=(fut,time.monotonic());q.append(entry);increment('queued')
        try:
            await asyncio.wait_for(asyncio.shield(fut),QUEUE_WAIT)
        except BaseException as e:
            if fut.done() and not fut.cancelled():self.release()      # granted just as we gave up: hand the slot back
            else:
                fut.cancel()
                try:q.remove(entry)
                except ValueError:pass
            if isinstance(e,asyncio.TimeoutError):raise Busy()
            raise
    def release(self):
        self.active=max(0,self.active-1);self.dispatch()
    def dispatch(self):
        while self.active<MAX_ACTIVE:
            p=self._pick()
            if p is None:return
            fut,_=self.queues[p].popleft()
            if fut.cancelled():continue
            self.active+=1;self._grant(p);increment('accepted');fut.set_result(True)

class Busy(Exception):pass
SCHED=Scheduler()

async def error(send,status,code,rid):
    body=json.dumps({'error':{'message':code,'type':'guardian_error','code':code},'request_id':rid}).encode()
    headers=[(b'content-type',b'application/json'),(b'content-length',str(len(body)).encode()),(b'x-aurora-request-id',rid.encode()),(b'x-aurora-guardian',b'blocked')]
    if status==503:headers.append((b'retry-after',b'5'))
    await send({'type':'http.response.start','status':status,'headers':headers})
    await send({'type':'http.response.body','body':body})

class Guardian:
    def __init__(self,app):self.app=app
    async def __call__(self,scope,receive,send):
        if scope['type']!='http' or not scope.get('path','').startswith('/v1/'):
            return await self.app(scope,receive,send)
        rid=uuid.uuid4().hex
        # Status and lease release consume no inference capacity; existing authentication still applies.
        if (scope.get('method')=='GET' and scope['path'] in ('/live','/v1/guardian/status','/v1/system','/v1/stats','/v1/engines','/v1/models')) or (False) or (scope['path'].startswith('/v1/scheduler/lease/') and scope.get('method')=='DELETE'):
            return await self.app(scope,receive,send)
        if SCHED.readers>=MAX_READERS:
            increment('busy');return await error(send,503,'GUARDIAN_BUSY',rid)
        SCHED.readers+=1;slot=False;started=False;watcher=None;app_task=None;ctx=None
        try:
            lengths=[v for k,v in scope.get('headers',[]) if k.lower()==b'content-length']
            if lengths and (len(lengths)!=1 or not lengths[0].isdigit() or len(lengths[0])>12):
                increment('rejected');return await error(send,400,'INVALID_CONTENT_LENGTH',rid)
            if lengths and int(lengths[0])>MAX_BODY:
                increment('rejected');return await error(send,413,'REQUEST_TOO_LARGE',rid)
            # The body is read BEFORE a slot is taken: a slow client can no longer hold inference capacity.
            chunks=[];size=0;deadline=time.monotonic()+15;extra=[]
            while True:
                remaining=deadline-time.monotonic()
                if remaining<=0:raise asyncio.TimeoutError()
                msg=await asyncio.wait_for(receive(),remaining)
                if msg['type']=='http.disconnect':increment('cancelled');return
                if msg['type']!='http.request':raise ValueError('invalid request event')
                data=msg.get('body',b'');size+=len(data)
                if size>MAX_BODY:
                    increment('rejected');return await error(send,413,'REQUEST_TOO_LARGE',rid)
                chunks.append(data)
                if not msg.get('more_body',False):break
            if lengths and size!=int(lengths[0]):
                increment('rejected');return await error(send,400,'CONTENT_LENGTH_MISMATCH',rid)
            # Sole consumer of the real receive(): detects client disconnect while queued or running.
            disc=asyncio.Event()
            async def watch():
                while True:
                    m=await receive()
                    if m['type']=='http.disconnect':disc.set();return
            watcher=asyncio.create_task(watch())
            principal=_principal(scope)
            acq=asyncio.create_task(SCHED.acquire(principal));dwait=asyncio.create_task(disc.wait())
            await asyncio.wait({acq,dwait},return_when=asyncio.FIRST_COMPLETED)
            if not acq.done():
                acq.cancel()
                try:await acq
                except BaseException:pass
                increment('cancelled');return                           # client left while queued
            dwait.cancel()
            try:acq.result()
            except Busy:
                increment('busy');return await error(send,503,'GUARDIAN_BUSY',rid)
            slot=True
            ctx={'rid':rid,'principal':principal,'lease':None};CTX.set(ctx)
            delivered=False
            async def replay():
                nonlocal delivered
                if not delivered:
                    delivered=True;return {'type':'http.request','body':b''.join(chunks),'more_body':False}
                await disc.wait();return {'type':'http.disconnect'}
            events=[];response_size=0;finished=False
            async def capture(msg):
                nonlocal response_size,finished
                if finished:raise ValueError('response after end')
                if msg['type']=='http.response.start':
                    if events:raise ValueError('duplicate start')
                elif msg['type']=='http.response.body':
                    if not events:raise ValueError('body before start')
                    response_size+=len(msg.get('body',b''))
                    if response_size>MAX_RESPONSE:raise ValueError('response too large')
                    finished=not msg.get('more_body',False)
                else:raise ValueError('unsupported response event')
                events.append(msg)
            app_task=asyncio.create_task(self.app(scope,replay,capture))
            dwait=asyncio.create_task(disc.wait())
            done,_=await asyncio.wait({app_task,dwait},timeout=MAX_PROCESSING,return_when=asyncio.FIRST_COMPLETED)
            if app_task not in done:
                # Client gone or deadline hit: cancel the handler so the upstream connection to the engine is closed.
                app_task.cancel()
                try:await asyncio.wait_for(asyncio.shield(app_task),CANCEL_GRACE)
                except BaseException:pass
                if not disc.is_set():increment('timeouts');increment('failed');await error(send,504,'GUARDIAN_TIMEOUT',rid)
                else:increment('cancelled')
                return
            dwait.cancel()
            app_task.result()
            if not finished:raise ValueError('incomplete response')
            first=events[0];headers=first.get('headers',[])
            raw=b''.join(x.get('body',b'') for x in events[1:])
            ctype=next((v for k,v in headers if k.lower()==b'content-type'),b'')
            verdict=b'not_fact_checked'
            if b'application/json' in ctype and raw:
                def bad_constant(x):raise ValueError('nonfinite JSON')
                obj=json.loads(raw,parse_constant=bad_constant)
                if isinstance(obj,dict):
                    if obj.get('state') in ('REVIEW_FAILED','INSUFFICIENT_MEMORY','UNAVAILABLE','CONFLICT_DETECTED'):
                        verdict=b'abstained_or_failed'
                        if obj.get('state') in ('REVIEW_FAILED','INSUFFICIENT_MEMORY','CONFLICT_DETECTED') and obj.get('answer') is not None:raise ValueError('unsafe abstention')
                    if obj.get('state')=='MEMORY_DRAFT' and (not isinstance(obj.get('answer'),str) or not obj['answer'].strip() or not obj.get('references')):raise ValueError('invalid memory draft')
            first['headers']=[(k,v) for k,v in headers if k.lower() not in (b'x-aurora-request-id',b'x-aurora-guardian')]+[(b'x-aurora-request-id',rid.encode()),(b'x-aurora-guardian',verdict)]
            started=True
            for msg in events:await send(msg)
            increment('completed')
        except asyncio.TimeoutError:
            increment('failed')
            if not started:await error(send,504,'GUARDIAN_TIMEOUT',rid)
            else:raise
        except Exception:
            increment('failed')
            if not started:await error(send,502,'GUARDIAN_PROCESSING_FAILED',rid)
            else:raise
        finally:
            SCHED.readers-=1
            if watcher:watcher.cancel()
            if app_task and not app_task.done():
                app_task.cancel()
                try:await asyncio.wait_for(asyncio.shield(app_task),CANCEL_GRACE)
                except BaseException:pass
            if slot:
                lid=ctx.get('lease') if ctx else None
                if lid and lid in SCHED.leases and started:pass      # slot now owned by the lease; freed by DELETE or expiry
                else:
                    if lid:SCHED.leases.pop(lid,None)
                    SCHED.release()

def _release_lease(lid):
    if SCHED.leases.pop(lid,None) is not None:
        SCHED.release();return True
    return False

def routes(authenticate):
    router=APIRouter()
    @router.get('/v1/guardian/status')
    def status(request:Request):
        authenticate(request)
        with LOCK:counts=dict(COUNTS)
        return {'version':'0.9.0-guardian-fair','active':SCHED.active,'max_active':MAX_ACTIVE,'max_body_bytes':MAX_BODY,'max_response_bytes':MAX_RESPONSE,'counters':counts,
                'scheduler':SCHED.snapshot(),'max_processing_seconds':MAX_PROCESSING,'cancel_on_disconnect':True,'factual_verification':False,'automatic_recovery':False,
                'scope':'single process /v1 envelope, non-streaming'}
    @router.post('/v1/scheduler/lease')
    async def lease(request:Request):
        """Passes through the Guardian queue like any request; the granted slot then stays held (counted as active) until released or expired.
        Used by engines that call the model outside this process so they share the same single slot."""
        authenticate(request)
        ctx=CTX.get()
        if ctx is None:raise HTTPException(500,'No Guardian context')
        try:body=json.loads((await request.body()) or b'{}')
        except ValueError:raise HTTPException(400,'Invalid JSON')
        secs=body.get('max_seconds',120) if isinstance(body,dict) else 120
        if not isinstance(secs,int) or not 1<=secs<=300:raise HTTPException(400,'max_seconds must be 1..300')
        lid=uuid.uuid4().hex;SCHED.leases[lid]=time.monotonic()+secs;ctx['lease']=lid
        asyncio.get_running_loop().call_later(secs,_release_lease,lid)
        return {'lease_id':lid,'max_seconds':secs,'principal':ctx['principal']}
    @router.delete('/v1/scheduler/lease/{lid}')
    def release(lid:str,request:Request):
        authenticate(request)
        return {'released':_release_lease(lid)}
    return router
