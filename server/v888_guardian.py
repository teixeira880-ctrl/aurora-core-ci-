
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
TIMING=collections.deque(maxlen=1024)                     # (path, queue_ms, exec_ms, exec_start_monotonic) of recent completed requests: observability only
def _pct(xs,q):
    if not xs:return None
    xs=sorted(xs);return round(xs[min(len(xs)-1,int(q*len(xs)))],1)
def timing_snapshot():
    with LOCK:rows=list(TIMING)
    out={}
    for key,idx in (('queue_ms',1),('exec_ms',2)):
        v=[r[idx] for r in rows];out[key]={'p50':_pct(v,.5),'p95':_pct(v,.95),'p99':_pct(v,.99),'max':round(max(v),1) if v else None}
    out['samples']=len(rows);return out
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

# Workload classes (Stage B). The single slot exists to protect INFERENCE capacity (see the comments in Guardian.__call__ and the
# lease docstring); deterministic compute does not use the model server, so it gets its own scheduler and never waits for inference.
# The envelope (body/response limits, JSON checks, deadline, cancel on disconnect) is identical for every class.
CLASS_LIMITS={
    'inference':{'max_active':MAX_ACTIVE,'max_queue':MAX_QUEUE,'max_queue_per':MAX_QUEUE_PER,'queue_wait':QUEUE_WAIT,'aging':AGING,
                 'max_processing':MAX_PROCESSING,'max_readers':MAX_READERS},
    'compute':{'max_active':max(1,_env('AURORA_GUARDIAN_COMPUTE_MAX_ACTIVE',8)),'max_queue':_env('AURORA_GUARDIAN_COMPUTE_MAX_QUEUE',64),
               'max_queue_per':_env('AURORA_GUARDIAN_COMPUTE_MAX_QUEUE_PER',32),'queue_wait':_env('AURORA_GUARDIAN_COMPUTE_QUEUE_WAIT',10),
               'aging':AGING,'max_processing':_env('AURORA_GUARDIAN_COMPUTE_MAX_PROCESSING',30),'max_readers':0}}
CLASS_LIMITS['compute']['max_readers']=CLASS_LIMITS['compute']['max_active']+CLASS_LIMITS['compute']['max_queue']+8
# Explicit allowlist: a route is 'compute' only after reading its handler and confirming it never calls a model server.
# Everything else (including unknown and future routes) is 'inference': the conservative default.
ROUTE_CLASS={('POST','/v1/compute/concrete-volume'):'compute'}
def classify(method,path):return ROUTE_CLASS.get((method,path),'inference')

class Scheduler:
    """Start-time fair queueing over principals + aging. Runs on the event loop. A lease keeps its slot after the request returns."""
    def __init__(self,name='inference',limits=None):
        self.name=name;self.cfg=dict(limits or CLASS_LIMITS['inference'])
        self.active=0;self.queues={};self.vt={};self.clock=0.0;self.leases={};self.readers=0;self.hwm=0
        self.weights={'personal':2.0}
    def waiting(self):return sum(len(q) for q in self.queues.values())
    def snapshot(self):
        c=self.cfg
        return {'policy':'fair-queue(start-time)+aging','max_queue':c['max_queue'],'max_queue_per_principal':c['max_queue_per'],'queue_wait_seconds':c['queue_wait'],
                'aging_seconds':c['aging'],'waiting':{p:len(q) for p,q in self.queues.items() if q},'leases':len(self.leases)}
    def class_snapshot(self):
        return {'active':self.active,'active_high_water':self.hwm,'waiting':self.waiting(),'readers':self.readers,**self.cfg}
    def _pick(self):
        now=time.monotonic();live=[p for p,q in self.queues.items() if q]
        if not live:return None
        aged=[p for p in live if now-self.queues[p][0][1]>self.cfg['aging']]
        if aged:return min(aged,key=lambda p:self.queues[p][0][1])      # oldest waiter first: no starvation
        return min(live,key=lambda p:self.vt.get(p,self.clock))
    def _grant(self,p):
        start=max(self.vt.get(p,0.0),self.clock);self.clock=start
        self.vt[p]=start+1.0/self.weights.get(p,1.0)
        self.hwm=max(self.hwm,self.active)
    async def acquire(self,principal):
        """Returns when a slot is held. Raises 'busy' if limits are exceeded or the wait expires."""
        if self.active<self.cfg['max_active'] and not self.waiting():
            self.active+=1;self._grant(principal);increment('accepted');return
        q=self.queues.setdefault(principal,collections.deque())
        if self.waiting()>=self.cfg['max_queue'] or len(q)>=self.cfg['max_queue_per']:raise Busy()
        fut=asyncio.get_running_loop().create_future();entry=(fut,time.monotonic());q.append(entry);increment('queued')
        try:
            await asyncio.wait_for(asyncio.shield(fut),self.cfg['queue_wait'])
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
        while self.active<self.cfg['max_active']:
            p=self._pick()
            if p is None:return
            fut,_=self.queues[p].popleft()
            if fut.cancelled():continue
            self.active+=1;self._grant(p);increment('accepted');fut.set_result(True)

class Busy(Exception):pass
STREAM_PATHS=('/v1/core/chat/stream',)
MAX_STREAM_FRAME=256*1024
class StreamFrames:
    """Incremental validator for the streaming lane: every SSE frame must be `data: [DONE]` or `data: <JSON object>` with a
    `choices` list (a chunk; empty `choices` only together with `usage`) or an `error` object. Size-limited per frame and in total."""
    def __init__(self):self.buf=b'';self.total=0;self.sse=False;self.done=False;self.errored=False
    def feed(self,data,last=False):
        """Returns the bytes that may be forwarded now: only complete, validated frames (the rest waits in the buffer)."""
        self.total+=len(data)
        if self.total>MAX_RESPONSE:raise ValueError('response too large')
        if not self.sse:return data
        self.buf+=data;out=b''
        if len(self.buf)>MAX_STREAM_FRAME and b'\n\n' not in self.buf:raise ValueError('frame too large')
        while b'\n\n' in self.buf:
            frame,self.buf=self.buf.split(b'\n\n',1)
            self._check(frame);out+=frame+b'\n\n'
        if last and self.buf.strip():raise ValueError('truncated frame')
        return out
    def _check(self,frame):
            for line in frame.split(b'\n'):
                if not line or line.startswith(b':'):continue
                if self.done:raise ValueError('frame after [DONE]')
                if not line.startswith(b'data: '):raise ValueError('non-data frame')
                payload=line[6:]
                if payload==b'[DONE]':self.done=True;continue
                obj=json.loads(payload)
                if not isinstance(obj,dict):raise ValueError('frame not an object')
                if isinstance(obj.get('error'),dict):self.errored=True;continue
                ch=obj.get('choices')
                if not isinstance(ch,list):raise ValueError('frame without choices')
                if not ch and not isinstance(obj.get('usage'),dict):raise ValueError('empty choices without usage')
                for c in ch:
                    if not isinstance(c,dict) or not isinstance(c.get('delta',{}),dict):raise ValueError('invalid choice')
async def stream_error(send,code):
    await send({'type':'http.response.body','body':('data: '+json.dumps({'error':{'code':code,'message':code}})+'\n\n').encode(),'more_body':False})
SCHEDS={name:Scheduler(name,lim) for name,lim in CLASS_LIMITS.items()}
SCHED=SCHEDS['inference']                                # leases and the legacy status keys stay on inference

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
        wclass=classify(scope.get('method'),scope['path']);sched=SCHEDS[wclass];max_processing=sched.cfg['max_processing']
        if sched.readers>=sched.cfg['max_readers']:
            increment('busy');return await error(send,503,'GUARDIAN_BUSY',rid)
        sched.readers+=1;slot=False;started=False;watcher=None;app_task=None;ctx=None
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
            principal=_principal(scope);t_queue=time.monotonic()
            acq=asyncio.create_task(sched.acquire(principal));dwait=asyncio.create_task(disc.wait())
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
            slot=True;t_exec=time.monotonic()
            ctx={'rid':rid,'principal':principal,'lease':None,'class':wclass};CTX.set(ctx)
            delivered=False
            async def replay():
                nonlocal delivered
                if not delivered:
                    delivered=True;return {'type':'http.request','body':b''.join(chunks),'more_body':False}
                await disc.wait();return {'type':'http.disconnect'}
            if scope.get('method')=='POST' and scope['path'] in STREAM_PATHS:
                # Streaming lane: frames are validated and forwarded as they arrive; the slot is held until the stream ends.
                sv=StreamFrames()
                async def forward(msg):
                    nonlocal started
                    if msg['type']=='http.response.start':
                        if started:raise ValueError('duplicate start')
                        hdrs=[(k,v) for k,v in msg.get('headers',[]) if k.lower() not in (b'x-aurora-request-id',b'x-aurora-guardian')]
                        sv.sse=any(k.lower()==b'content-type' and b'text/event-stream' in v for k,v in hdrs)
                        msg={**msg,'headers':hdrs+[(b'x-aurora-request-id',rid.encode()),(b'x-aurora-guardian',b'not_fact_checked')]}
                        await send(msg);started=True;return
                    if msg['type']!='http.response.body' or not started:raise ValueError('invalid response event')
                    more=msg.get('more_body',False)
                    out=sv.feed(msg.get('body',b''),last=not more)
                    if out or not more:await send({**msg,'body':out})
                app_task=asyncio.create_task(self.app(scope,replay,forward))
                dwait=asyncio.create_task(disc.wait())
                done,_=await asyncio.wait({app_task,dwait},timeout=max_processing,return_when=asyncio.FIRST_COMPLETED)
                if app_task not in done:
                    app_task.cancel()
                    try:await asyncio.wait_for(asyncio.shield(app_task),CANCEL_GRACE)
                    except BaseException:pass
                    if disc.is_set():increment('cancelled');return
                    increment('timeouts');increment('failed')
                    if started:
                        if sv.sse:await stream_error(send,'GUARDIAN_TIMEOUT')
                        else:await send({'type':'http.response.body','body':b'','more_body':False})
                    else:await error(send,504,'GUARDIAN_TIMEOUT',rid)
                    return
                dwait.cancel()
                try:app_task.result()
                except Exception:
                    if started and sv.sse:increment('failed');await stream_error(send,'GUARDIAN_STREAM_INVALID');return
                    raise                                               # counted once, by the handler below
                increment('failed' if sv.errored else 'completed');return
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
            done,_=await asyncio.wait({app_task,dwait},timeout=max_processing,return_when=asyncio.FIRST_COMPLETED)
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
            q_ms=(t_exec-t_queue)*1000;x_ms=(time.monotonic()-t_exec)*1000
            first['headers']+=[(b'x-aurora-queue-ms',b'%.1f'%q_ms),(b'x-aurora-exec-ms',b'%.1f'%x_ms),(b'x-aurora-workload-class',wclass.encode())]
            with LOCK:TIMING.append((scope['path'],q_ms,x_ms,t_exec,wclass))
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
            sched.readers-=1
            if watcher:watcher.cancel()
            if app_task and not app_task.done():
                app_task.cancel()
                try:await asyncio.wait_for(asyncio.shield(app_task),CANCEL_GRACE)
                except BaseException:pass
            if slot:
                lid=ctx.get('lease') if ctx else None
                if lid and lid in sched.leases and started:pass      # slot now owned by the lease; freed by DELETE or expiry
                else:
                    if lid:sched.leases.pop(lid,None)
                    sched.release()

def _resources():
    try:
        from server import compute_resources as cr
        return cr.snapshot(cr.BACKENDS,cr.CONFIG_ERROR)
    except Exception as e:return {'error':type(e).__name__}

def _release_lease(lid):
    if SCHED.leases.pop(lid,None) is not None:
        SCHED.release();return True
    return False

def routes(authenticate):
    router=APIRouter()
    @router.get('/v1/guardian/status')
    def status(request:Request):
        authenticate(request)
        if request.query_params.get('intervals')=='1':      # benchmark observability: recent exec windows (monotonic clock, same host)
            with LOCK:return {'intervals':[{'path':r[0],'queue_ms':round(r[1],1),'exec_ms':round(r[2],1),'exec_start':r[3],'class':r[4]} for r in TIMING]}
        with LOCK:counts=dict(COUNTS)
        return {'version':'0.9.0-guardian-fair','active':SCHED.active,'max_active':MAX_ACTIVE,'max_body_bytes':MAX_BODY,'max_response_bytes':MAX_RESPONSE,'counters':counts,
                'scheduler':SCHED.snapshot(),'max_processing_seconds':MAX_PROCESSING,'cancel_on_disconnect':True,'factual_verification':False,'automatic_recovery':False,
                'scope':'single process /v1 envelope, non-streaming','timing':timing_snapshot(),
                'classes':{n:sc.class_snapshot() for n,sc in SCHEDS.items()},'compute_resources':_resources(),'routes_by_class':{'compute':sorted('%s %s'%k for k,v in ROUTE_CLASS.items() if v=='compute'),'inference':'every other /v1 route'}}
    @router.post('/v1/scheduler/lease')
    async def lease(request:Request):
        """Passes through the Guardian queue like any request; the granted slot then stays held (counted as active) until released or expired.
        Used by engines that call the model outside this process so they share the same single slot."""
        authenticate(request)
        ctx=CTX.get()
        if ctx is None:raise HTTPException(500,'No Guardian context')
        if ctx.get('class')!='inference':raise HTTPException(500,'Lease outside the inference class')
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
