"""Owner-triggered protected read of the admitted product reference; no storage."""
import http.client
from fastapi import Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from .wsf_manual_context import ManualContextError
from .wsf_procurement_finite import FiniteProcurementRelease
from .wsf_procurement_reference import RuntimeProcurementReference


_NO_STORE = {"Cache-Control":"no-store","Pragma":"no-cache"}


class _FiniteProcurementJSONResponse(JSONResponse):
    def __init__(self, result: FiniteProcurementRelease):
        self._verify_current = result.verify_current
        super().__init__(result.payload,headers=_NO_STORE)

    async def __call__(self, scope, receive, send):
        # JSONResponse has already serialized the payload. Do not start a
        # success response until this last check; committed bytes cannot be recalled.
        try:
            await run_in_threadpool(self._verify_current)
        except (ManualContextError,HTTPException,OSError,http.client.HTTPException,ValueError,TypeError,KeyError):
            response=JSONResponse({"detail":"REFERENCE_UNAVAILABLE"},status_code=503,headers=_NO_STORE)
            await response(scope,receive,send)
            return
        await super().__call__(scope,receive,send)


def install_procurement_reference_routes(app, authorize_current, csrf_protected, runtime):
    @app.post("/api/app/v1/procurement-reference")
    async def read(request:Request,current=Depends(csrf_protected)):
        if (request.url.query or request.headers.get("content-length","0")!="0"
            or request.headers.get("transfer-encoding")):
            raise HTTPException(400,"INVALID_REFERENCE_REQUEST")
        if runtime is None:raise HTTPException(503,"REFERENCE_NOT_ADMITTED")
        def authorize():
            _,a=csrf_protected(request,authorize_current(request))
            return a
        try:
            reader=runtime.read_for_response if isinstance(runtime, RuntimeProcurementReference) else runtime.read
            data=await run_in_threadpool(reader,authorize)
        except ManualContextError:
            raise HTTPException(503,"REFERENCE_UNAVAILABLE") from None
        except (OSError,http.client.HTTPException,ValueError,TypeError,KeyError):
            raise HTTPException(503,"REFERENCE_UNAVAILABLE") from None
        if type(data) is FiniteProcurementRelease:
            return _FiniteProcurementJSONResponse(data)
        return JSONResponse(data,headers=_NO_STORE)
