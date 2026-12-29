#!/usr/bin/env python3
# Isolated fixture only. Stores native requests in memory, never tokens or account data.
import http.server,json,uuid,pathlib,hashlib,threading
records={};lock=threading.Lock()
class Handler(http.server.BaseHTTPRequestHandler):
 def log_message(self,*_): pass
 def answer(self,body,status=200):
  raw=json.dumps(body,ensure_ascii=False,separators=(',',':')).encode()
  self.send_response(status);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)
 def do_POST(self):
  if self.path=='/api/market/templates/publish':
   try:
    n=int(self.headers.get('Content-Length','0'));assert 0<n<1000000
    obj=json.loads(self.rfile.read(n)); dep=json.loads(obj['template_definition']['native_thing_model'])
    assert obj['template_definition']['native_thing_model_encoding']=='raw-json-string-v1'
    assert dep['source_model_id'] and dep['source_snapshot_id'] and dep['source_checksum'] and dep['dependency_checksum']
    ident=str(uuid.uuid4())
    with lock:records[ident]=(obj,str(uuid.uuid4()))
    return self.answer({'code':0,'data':{'id':ident,'status':'pending'}})
   except Exception:return self.answer({'code':400},400)
  if self.path.endswith('/usage'):return self.answer({'code':0})
  self.answer({'code':404},404)
 def do_GET(self):
  if self.path.startswith('/api/account/auth/user/exists'):return self.answer({'exists':True})
  if self.path.startswith('/api/market/templates/') and '/download?' in self.path:
   ident=self.path.split('/')[4]
   with lock:r=records.get(ident)
   if not r:return self.answer({'code':404},404)
   p,vid=r
   return self.answer({'code':0,'data':{**p,'model_number':p['model'],'version_id':vid,'cover_url':'','cover_sha256':''}})
  if self.path.startswith('/fixture/request/'):
   ident=self.path.split('/')[-1]
   with lock:r=records.get(ident)
   if not r:return self.answer({'code':404},404)
   return self.answer({'code':0,'data':r[0]})
  self.answer({'code':404},404)
http.server.ThreadingHTTPServer(('0.0.0.0',8081),Handler).serve_forever()
