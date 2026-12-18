import json,os,pathlib,pwd,signal,subprocess,time
work=pathlib.Path('/run/anos-stage0-mcp')
account=pwd.getpwnam('anos-kiosk')
env={'PATH':'/usr/bin:/bin','LANG':'C.UTF-8','HOME':str(work),
 'XDG_RUNTIME_DIR':f'/run/user/{account.pw_uid}','WAYLAND_DISPLAY':'wayland-0',
 'RUNTIME_DIRECTORY':str(work),'ANOS_OPENCODE':'/opt/anos/bin/opencode',
 'ANOS_PYTHON':'/opt/anos/bin/anos-python'}
def memory():
 entries={line.split(':',1)[0]:int(line.split()[1]) for line in pathlib.Path('/proc/meminfo').read_text().splitlines()}
 return {'totalKiB':entries['MemTotal'],'usedKiB':entries['MemTotal']-entries['MemAvailable']}
baseline=memory()
samples=[]
start=time.monotonic()
with (work/'test.log').open('w') as log:
 child=subprocess.Popen(['/usr/sbin/runuser','-u','anos-kiosk','--','/usr/bin/dbus-run-session','--',
 '/opt/anos/electron/electron','--ozone-platform=wayland','--enable-features=AcceleratedVideoDecodeLinuxGL',
 '/opt/anos/apps/ai-shell','--mcp-smoke'],env=env,cwd=work,stdout=log,stderr=log,start_new_session=True)
 timed_out=False
 while child.poll() is None:
  samples.append(memory()['usedKiB'])
  if time.monotonic()-start>70:
   timed_out=True
   os.killpg(child.pid,signal.SIGTERM)
   try: child.wait(timeout=5)
   except subprocess.TimeoutExpired: os.killpg(child.pid,signal.SIGKILL);child.wait()
   break
  time.sleep(0.1)
output=(work/'test.log').read_text(errors='replace')
report={'passed':child.returncode==0 and 'ANOS_MCP_SMOKE_OK' in output,
 'exitCode':child.returncode,'timedOut':timed_out,'elapsedSeconds':round(time.monotonic()-start,3),
 'baseline':baseline,'peakSystemUsedKiB':max(samples) if samples else None,'after':memory(),'samples':len(samples),
 'scope':'Real OpenCode and Python MCP readiness; OS plus original AI Shell and a separate diagnostic shell. Voice module absent; no model request or paid provider call.'}
(work/'result.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report))
raise SystemExit(0 if report['passed'] else 1)
