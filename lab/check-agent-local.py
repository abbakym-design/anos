"""Linux-only integration check: real OpenCode/MCP/Electron with a loopback model stub.

No provider credential is read. Changes to model routing are confined to a temporary copy.
"""
import json,os,shutil,tempfile,pathlib,subprocess,threading,time,sys,signal
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
if sys.platform != 'linux': raise SystemExit('Run this check inside the Debian lab VM.')
root=pathlib.Path(sys.argv[1]).resolve() if len(sys.argv)>1 else pathlib.Path(__file__).resolve().parent.parent
tmp=pathlib.Path(tempfile.mkdtemp(prefix='anos-local-model-'))
for d in ['apps/ai-shell','agent','services','tests']:
 shutil.copytree(root/d,tmp/d,ignore=shutil.ignore_patterns('node_modules','__pycache__'))
(tmp/'apps/ai-shell/node_modules').symlink_to(root/'apps/ai-shell/node_modules')
(tmp/'.venv').symlink_to(root/'.venv')
p=tmp/'apps/ai-shell/provider.cjs';p.write_text(p.read_text().replace('opencode/deepseek-v4.1-flash-free','anos-test/model'))
calls=[]
class Handler(BaseHTTPRequestHandler):
 def log_message(self,*a):pass
 def do_POST(self):
  b=json.loads(self.rfile.read(int(self.headers['content-length'])))
  names=[t.get('function',{}).get('name') or t.get('name') for t in b.get('tools',[])]
  print('LOCAL_MODEL_TOOLS',json.dumps(names),flush=True)
  n=sum(1 for c in calls if c);calls.append(names)
  tool=next((x for x in names if x and x.endswith('_catalog' if n==0 else '_select')),None) if n<2 else None
  delta={'role':'assistant'}
  if tool:delta['tool_calls']=[{'index':0,'id':f'local{n}','type':'function','function':{'name':tool,'arguments':json.dumps({} if n==0 else {'item':'luna'})}}]
  else:delta['content']='Local model completed.'
  chunks=[{'id':'local','object':'chat.completion.chunk','created':int(time.time()),'model':'gpt-4o-mini','choices':[{'index':0,'delta':delta,'finish_reason':None}]},{'id':'local','object':'chat.completion.chunk','created':int(time.time()),'model':'gpt-4o-mini','choices':[{'index':0,'delta':{},'finish_reason':'tool_calls' if tool else 'stop'}]}]
  if 'input' in b:
   item={'id':f'item{n}','type':'function_call','call_id':f'local{n}','name':tool,'arguments':json.dumps({} if n==0 else {'item':'luna'}),'status':'completed'} if tool else {'id':f'item{n}','type':'message','role':'assistant','status':'completed','content':[{'type':'output_text','text':'Local model completed.','annotations':[]}]}
   response={'id':f'resp{n}','object':'response','status':'completed','model':'gpt-4o-mini','output':[item],'usage':{'input_tokens':100,'output_tokens':10,'total_tokens':110}}
   events=[('response.created',{'response':{**response,'status':'in_progress','output':[]}}),('response.output_item.added',{'output_index':0,'item':{**item,'arguments':''} if tool else {**item,'content':[]}})]
   if tool:
    events += [('response.function_call_arguments.delta',{'output_index':0,'item_id':item['id'],'delta':item['arguments']}),('response.function_call_arguments.done',{'output_index':0,'item_id':item['id'],'arguments':item['arguments']})]
   else:
    events += [('response.content_part.added',{'output_index':0,'item_id':item['id'],'content_index':0,'part':{'type':'output_text','text':'','annotations':[]}}),('response.output_text.delta',{'output_index':0,'item_id':item['id'],'content_index':0,'delta':'Local model completed.'}),('response.output_text.done',{'output_index':0,'item_id':item['id'],'content_index':0,'text':'Local model completed.'})]
   events += [('response.output_item.done',{'output_index':0,'item':item}),('response.completed',{'response':response})]
   self.send_response(200);self.send_header('content-type','text/event-stream');self.end_headers()
   for kind,data in events:self.wfile.write(('event: '+kind+'\ndata: '+json.dumps({'type':kind,**data})+'\n\n').encode())
   self.wfile.flush();return
  self.send_response(200);self.send_header('content-type','text/event-stream');self.end_headers()
  for x in chunks:self.wfile.write(('data: '+json.dumps(x)+'\n\n').encode())
  self.wfile.write(b'data: [DONE]\n\n');self.wfile.flush()
srv=ThreadingHTTPServer(('127.0.0.1',0),Handler);threading.Thread(target=srv.serve_forever,daemon=True).start()
p=tmp/'agent/opencode/opencode.json';c=json.loads(p.read_text());c['providers']={'anos-test':{'canonical':'openai','settings':{'baseURL':f'http://127.0.0.1:{srv.server_port}/v1','apiKey':'local-only'},'models':{'model':{'modelID':'gpt-4o-mini','capabilities':{'tools':True},'limit':{'context':32000,'output':2000}}}}}
for rule in c['policies']:
 if rule['action']=='provider.use' and rule['resource']=='opencode':rule['resource']='anos-test'
p.write_text(json.dumps(c))
env={**os.environ,'PATH':str(pathlib.Path.home()/'.local/node-v22.12.0/bin')+':'+os.environ['PATH'],'ANOS_PYTHON':str(tmp/'.venv/bin/python'),'ANOS_OPENCODE':str(pathlib.Path.home()/'anos-tools/node_modules/.bin/opencode')}
env.pop('OPENCODE_API_KEY',None)
env.pop('OPENCODE_PASSWORD',None)
try:
 r=subprocess.run(['xvfb-run','-a',str(tmp/'apps/ai-shell/node_modules/.bin/electron'),str(tmp/'apps/ai-shell'),'--agent-smoke'],env=env,capture_output=True,text=True,timeout=110)
 print('exit',r.returncode,'\n'+r.stdout+'\n'+r.stderr,flush=True)
 if r.returncode or 'ANOS_AGENT_SMOKE_OK' not in r.stdout: raise SystemExit(1)
 traces=[json.loads(line.split(' ',1)[1]) for line in r.stdout.splitlines() if line.startswith('ANOS_AGENT_TRACE ')]
 if not traces or traces[-1] != {'anos_browser_catalog':1,'anos_browser_select':1,'failed':0}: raise SystemExit('Unexpected tool execution counts.')
finally:
 srv.shutdown()
 shutil.rmtree(tmp)
