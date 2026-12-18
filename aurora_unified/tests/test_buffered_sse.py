"""Isolated gateway ASGI tests with simulated core; no real inference."""
import asyncio, json, os, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch, AsyncMock
_tmp = tempfile.TemporaryDirectory()
os.environ['AUA_DATA'] = str(Path(_tmp.name)/'data')
os.environ['AUA_LOGS'] = str(Path(_tmp.name)/'logs')
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import httpx, app, core_client, keystore
from errors import ApiError


def tearDownModule():
    app.log.removeHandler(app._h)
    app._h.close()
    _tmp.cleanup()


class Tests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.key,self.kid = keystore.create('test',rate_chat=100)
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app.app),base_url='http://test',headers={'Authorization':'Bearer '+self.key})
        self.payload = {'model':'aurora-pro','messages':[{'role':'user','content':'Ola'}]}
        self.result = {'choices':[{'message':{'content':'Betão é resistente.\nOlá!'},'finish_reason':'stop'}], 'usage':{'prompt_tokens':12,'completion_tokens':8,'total_tokens':20}}
        self.mock=AsyncMock(side_effect=lambda *a,**k: core_client.CoreResult(200,self.result,{'x-aurora-guardian':'not_fact_checked'}))
        self.patcher=patch.object(core_client,'call',self.mock); self.patcher.start()
    async def asyncTearDown(self):
        self.patcher.stop(); await self.client.aclose()
    async def post(self, **kw): return await self.client.post('/v1/chat/completions',json={**self.payload,**kw})
    def events(self,r):
        self.assertEqual(r.status_code,200,r.text); self.assertTrue(r.headers['content-type'].startswith('text/event-stream')); self.assertEqual(r.headers['x-aurora-streaming'],'buffered-sse'); self.assertTrue(r.text.endswith('data: [DONE]\n\n'))
        return [json.loads(e[6:]) for e in r.text.split('\n\n') if e.startswith('data: ') and e!='data: [DONE]']
    async def test_plain(self):
        r=await self.post(stream=False); self.assertEqual(r.status_code,200); self.assertEqual(r.json()['choices'][0]['message']['content'],self.result['choices'][0]['message']['content']); self.assertIn('charset=utf-8',r.headers['content-type'])
    async def test_sse(self):
        e=self.events(await self.post(stream=True)); self.assertEqual(e[0]['choices'][0]['delta']['role'],'assistant'); self.assertEqual(e[1]['choices'][0]['delta']['content'],self.result['choices'][0]['message']['content']); self.assertEqual(e[-1]['choices'][0]['finish_reason'],'stop'); self.assertEqual(len({x['id'] for x in e}),1); self.assertFalse(self.mock.call_args.args[2]['stream']); self.assertEqual(app.ledger.consumed(self.kid)['day_tokens'],20)
    async def test_usage(self):
        e=self.events(await self.post(stream=True,stream_options={'include_usage':True})); self.assertEqual(e[-1]['choices'],[]); self.assertEqual(e[-1]['usage']['total_tokens'],20); self.assertIsNone(e[0]['usage'])
    async def test_tool(self):
        self.result['choices'][0]={'message':{'content':None,'tool_calls':[{'id':'call_1','function':{'name':'f','arguments':'{}'}}]},'finish_reason':'tool_calls'}
        e=self.events(await self.post(stream=True)); self.assertEqual(e[1]['choices'][0]['delta']['tool_calls'][0]['index'],0); self.assertEqual(e[-1]['choices'][0]['finish_reason'],'tool_calls')
    async def test_invalid_options(self):
        for kw in [{'stream':'true'},{'stream':True,'stream_options':{'include_usage':'yes'}},{'stream':False,'stream_options':{'include_usage':True}}]: self.assertEqual((await self.post(**kw)).status_code,400)
        self.mock.assert_not_awaited()
    async def test_unknown_model(self):
        self.assertEqual((await self.post(stream=True,model='gpt-4o')).status_code,404); self.mock.assert_not_awaited()
    async def test_auth(self):
        r=await self.client.post('/v1/chat/completions',json={**self.payload,'stream':True},headers={'Authorization':'Bearer invalid'}); self.assertEqual(r.status_code,401); self.mock.assert_not_awaited()
    async def test_scope(self):
        key,_=keystore.create('restricted',scopes=['calc']); r=await self.client.post('/v1/chat/completions',json={**self.payload,'stream':True},headers={'Authorization':'Bearer '+key}); self.assertEqual(r.status_code,403); self.mock.assert_not_awaited()
    async def test_core_error(self):
        self.mock.side_effect=ApiError(504,'timeout','Inference timeout'); r=await self.post(stream=True); self.assertEqual(r.status_code,504); self.assertNotIn('[DONE]',r.text)
    async def test_other_stream_unsupported(self):
        r=await self.client.post('/v1/responses',json={'model':'aurora-pro','input':'ola','stream':True}); self.assertEqual(r.status_code,400); self.mock.assert_not_awaited()
    async def test_model_limit(self):
        key,_=keystore.create('limited',models=['aurora-fast']); r=await self.client.post('/v1/chat/completions',json={**self.payload,'stream':True},headers={'Authorization':'Bearer '+key}); self.assertEqual(r.status_code,403); self.mock.assert_not_awaited()
    async def test_revoked(self):
        keystore.revoke(self.kid); self.assertEqual((await self.post(stream=True)).status_code,401); self.mock.assert_not_awaited()

if __name__=='__main__': unittest.main(verbosity=2)
