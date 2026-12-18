"""Root-side lab harness. Key passes through inherited stdin, never read or logged here."""
import json,os,pathlib,pwd,queue,shutil,signal,socket,subprocess,sys,threading,time

work=pathlib.Path('/run/anos-stage0-load')
account=pwd.getpwnam('anos-kiosk')
preflight='--preflight' in sys.argv
env={'PATH':'/usr/bin:/bin','LANG':'C.UTF-8','HOME':str(work),
 'XDG_RUNTIME_DIR':f'/run/user/{account.pw_uid}','WAYLAND_DISPLAY':'wayland-0',
 'RUNTIME_DIRECTORY':str(work),'ANOS_OPENCODE':'/opt/anos/bin/opencode',
 'ANOS_PYTHON':'/opt/anos/bin/anos-python'}
try:
 with socket.create_connection(('127.0.0.1',12334),timeout=0.3): pass
 env['ANOS_OPENCODE_PROXY']='http://127.0.0.1:12334'
except OSError: pass
def memory():
 d={x.split(':',1)[0]:int(x.split()[1]) for x in pathlib.Path('/proc/meminfo').read_text().splitlines()}
 return {'totalKiB':d['MemTotal'],'usedKiB':d['MemTotal']-d['MemAvailable']}
def video():
 try:return json.loads((work/'video-load.json').read_text())
 except (OSError,ValueError):return {}
def cleanup():
 # Only processes of the kiosk user inside this diagnostic runtime are targeted.
 for p in pathlib.Path('/proc').iterdir():
  if not p.name.isdigit():continue
  try:
   cwd=str((p/'cwd').resolve())
   if p.stat().st_uid==account.pw_uid and (cwd==str(work) or cwd.startswith(str(work)+'/')):
    os.kill(int(p.name),signal.SIGKILL)
  except (OSError,ProcessLookupError):pass
 for p in work.glob('anos-*'):
  try:
   if p.is_dir() and not p.is_symlink() and p.stat().st_uid==account.pw_uid:
    shutil.rmtree(p)
  except FileNotFoundError:pass
def interrupted(_signal,_frame):
 raise KeyboardInterrupt
signal.signal(signal.SIGHUP,interrupted)
signal.signal(signal.SIGTERM,interrupted)
for name in ['video-load.json','result.json']:
 (work/name).unlink(missing_ok=True)
baseline=memory(); samples=[]; trace={}; usage={}; model_frames=None; success=False; mcp=False; received=False; failure=None
start=time.monotonic()
command=['/usr/sbin/runuser','-u','anos-kiosk','--','/usr/bin/dbus-run-session','--',
 '/opt/anos/electron/electron','--ozone-platform=wayland','--enable-features=AcceleratedVideoDecodeLinuxGL',
 str(work/'video-agent-load.cjs'),'--mcp-smoke' if preflight else '--agent-smoke']
if not preflight:command.append('--opencode-key-stdin')
child=subprocess.Popen(command,env=env,cwd=work,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,start_new_session=True)
lines=queue.Queue()
def reader():
 for line in child.stdout:
  if len(line)<16000:lines.put(line.strip())
threading.Thread(target=reader,daemon=True).start()
timed_out=False
try:
 while child.poll() is None or not lines.empty():
  samples.append(memory()['usedKiB'])
  if time.monotonic()-start>120:
   timed_out=True;os.killpg(child.pid,signal.SIGTERM);break
  try:line=lines.get(timeout=0.1)
  except queue.Empty:continue
  if line=='ANOS_KEY_RECEIVED':received=True;print(line,flush=True)
  elif line=='ANOS_MCP_READY':
   mcp=True;model_frames=video().get('video',{}).get('frames');print(line,flush=True)
  elif line.startswith('ANOS_MCP_SMOKE_OK'):mcp=True;success=True
  elif line.startswith('ANOS_AGENT_SMOKE_OK'):success=True
  elif line.startswith('ANOS_AGENT_TRACE '):
   try:
    d=json.loads(line.split(' ',1)[1]);trace={k:d.get(k,0) for k in ['anos_browser_catalog','anos_browser_select','failed']}
    if not all(isinstance(v,int) and 0<=v<=1000 for v in trace.values()):trace={}
   except ValueError:pass
   print('ANOS_AGENT_TRACE '+json.dumps(trace),flush=True)
  elif line.startswith('ANOS_USAGE '):
   try:
    d=json.loads(line.split(' ',1)[1]);usage={k:v for k,v in d.items() if isinstance(v,(int,float,bool)) and k in ['steps','costReported','costUSD','input','output','reasoning','cacheRead','cacheWrite']}
   except ValueError:pass
  else:
   for message in ['OpenCode отклонил ключ','OpenCode сообщил о проблеме с балансом','OpenCode сообщил об ограничении квоты','OpenCode завершился без ответа','OpenCode недоступен','OpenCode потерял связь с сервером','OpenCode просит переподключить Console','OpenCode не ответил за 90 секунд','OpenCode не выбрал Луну']:
    if message in line:failure=message;print(message,flush=True);break
 child.wait(timeout=5)
finally:
 if child.poll() is None:
  os.killpg(child.pid,signal.SIGKILL);child.wait()
 cleanup()
final_video=video(); dec=final_video.get('decoder',{}); frames=final_video.get('video',{}).get('frames',0)
hardware=dec.get('kIsPlatformVideoDecoder')=='true' and frames>0
overlap=isinstance(model_frames,int) and frames>model_frames
peak=max(samples) if samples else 0
passed=child.returncode==0 and success and mcp and hardware and (preflight or overlap) and peak*1024<=3600000000
report={'passed':passed,'preflight':preflight,'modelRequest':not preflight,'keyReceived':received,'mcpReady':mcp,
 'exitCode':child.returncode,'timedOut':timed_out,'failure':failure,'elapsedSeconds':round(time.monotonic()-start,3),
 'baseline':baseline,'peakSystemUsedKiB':peak,'limitBytes':3600000000,'after':memory(),
 'video':final_video,'videoFramesAtModelStart':model_frames,'videoModelOverlapObserved':None if preflight else overlap,
 'tools':trace,'usage':usage,'proxyUsed':bool(env.get('ANOS_OPENCODE_PROXY')),
 'scope':'OS plus original AI Shell and diagnostic shell, local H264 and real OpenCode/MCP. Voice module absent; not full NF-5/NF-6 acceptance.'}
(work/'result.json').write_text(json.dumps(report,indent=2)+'\n')
print('ANOS_LOAD_RESULT '+json.dumps(report),flush=True)
if passed:print('ANOS_MCP_SMOKE_OK' if preflight else 'ANOS_AGENT_SMOKE_OK',flush=True)
else:print('Нагрузочный прогон не прошёл; повторно ключ пока не вводите.',flush=True)
raise SystemExit(0 if passed else 1)
