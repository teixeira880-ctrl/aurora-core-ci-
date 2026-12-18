from fastapi import APIRouter, Request
ROUTES={'chat':('/v1/chat/completions','POST'),'memory':('/v1/v881/ask','POST'),'volume':('/v1/compute/concrete-volume','POST'),'research':('/v1/v87/research','POST'),'guardian':('/v1/guardian/status','GET'),'phoenix':('/v1/phoenix/status','GET'),'knowledge':('/v1/v81/status','GET'),'vision':(None,None),'voice':(None,None),'agents':(None,None)}
GATES=['functional','intelligence','security','privacy','performance','license','resilience','regression','production']
def routes(authenticate, app):
    router=APIRouter()
    @router.get('/v1/universal/status')
    def status(request: Request):
        authenticate(request)
        # Public schema resolves included routers; hidden routes are not discoverable.
        paths=app.openapi().get('paths',{})
        caps={}
        for k,(p,m) in ROUTES.items():
            present=bool(p and m and m.lower() in paths.get(p,{}))
            caps[k]={'endpoint':p,'registered':present,'state':'LAB_ROUTE' if present else ('NOT_INTEGRATED' if p is None else 'NOT_DISCOVERED'),'runtime_verified':False}
        return {'version':'0.9.0-rc0.1','production_ready':False,'capabilities':caps,'release_gates':{g:'PENDING' for g in GATES},'commercial_fallback':False,'discovery':'openapi_schema','scope':'single administrator local laboratory; schema registration is not runtime validation; hidden routes may not be discovered'}
    return router
