import os,time
from collections import defaultdict,deque
from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
LIMIT=int(os.getenv("AUTH_RATE_LIMIT","20")); WINDOW=int(os.getenv("AUTH_RATE_WINDOW_SECONDS","60"))
_hits=defaultdict(deque)
class AuthRateLimitMiddleware(BaseHTTPMiddleware):
 async def dispatch(self,request:Request,call_next):
  if request.url.path in {"/auth/login","/auth/register","/auth/token","/oauth/token","/oauth/register","/oauth/revoke"}:
   key=(request.client.host if request.client else "unknown",request.url.path); now=time.monotonic(); q=_hits[key]
   while q and q[0]<=now-WINDOW:q.popleft()
   if len(q)>=LIMIT:return JSONResponse({"detail":"Too many auth attempts, try again later"},status_code=429,headers={"Retry-After":str(WINDOW)})
   q.append(now)
  return await call_next(request)
def reset_rate_limits():_hits.clear()
