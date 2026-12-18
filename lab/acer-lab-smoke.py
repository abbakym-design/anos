"""Run two-core Acer application tests from Mac. Uses a disposable kiosk home."""
import json
import os
from pathlib import Path
import subprocess as sp
import sys

project = Path(__file__).resolve().parents[1]
env = dict(os.environ)
env.setdefault('ANOS_ACER_IP','192.168.50.55')

def ssh(command, data=b''):
    return sp.check_output([str(project/'image/out/Connect-to-Acer.command'), command], env=env, input=data)

if ssh('hostname; id -u') != b'anos-acer\n0\n':
    sys.exit('Wrong machine')
ssh('python3 -', (project/'lab/check-acer-lab.py').read_bytes())
remote = r"""
import json, os, pwd, subprocess as sp, tempfile, time
from pathlib import Path
user=pwd.getpwnam('anos-kiosk')
cpus={0,2}
cores=[int(Path(f'/sys/devices/system/cpu/cpu{i}/topology/core_id').read_text()) for i in cpus]
if len(set(cores))!=2 or not cpus<=os.sched_getaffinity(0):
    raise SystemExit('Expected Acer CPU topology')
report={'scope':'Two physical cores for diagnostic apps only. OS and main kiosk retain normal CPU access. Synthetic input and local catalog, no model request.',
        'cpuIds':sorted(cpus),'coreIds':sorted(cores),'modelRequests':0}
for name,args,marker in [('form',['probe.cjs','--expect-auto'],None),
                           ('browser',['/opt/anos/apps/ai-shell','--smoke'],b'ANOS_SMOKE_OK'),
                           ('mcp',['/opt/anos/apps/ai-shell','--mcp-smoke'],b'ANOS_MCP_SMOKE_OK')]:
    with tempfile.TemporaryDirectory(dir='/run', prefix='anos-probe-') as tmp:
        work=Path(tmp)
        (work/'probe.cjs').write_text(source)
        (work/'probe.cjs').chmod(0o644)
        os.chown(work,user.pw_uid,user.pw_gid)
        env={'LANG':'C.UTF-8','PATH':'/usr/bin:/bin','HOME':tmp,'RUNTIME_DIRECTORY':tmp,'TMPDIR':tmp,
             'WAYLAND_DISPLAY':'wayland-0','XDG_RUNTIME_DIR':f'/run/user/{user.pw_uid}',
             'ANOS_SHELL_ENTRY':'/opt/anos/apps/ai-shell/main.cjs','ANOS_OPENCODE':'/opt/anos/bin/opencode',
             'ANOS_PYTHON':'/opt/anos/bin/anos-python'}
        if name=='form': args[0]=str(work/'probe.cjs')
        command=['systemd-run','--quiet','--wait','--pipe','--collect','--uid=anos-kiosk',
                 '--property=RuntimeMaxSec=90s','--property=AllowedCPUs=0 2','--working-directory='+tmp]
        command+=['--setenv='+k+'='+v for k,v in env.items()]
        command+=['/usr/bin/dbus-run-session','--','/opt/anos/electron/electron','--ozone-platform=wayland',
                  '--enable-features=AcceleratedVideoDecodeLinuxGL',*args]
        start=time.monotonic()
        p=sp.run(command,capture_output=True,stdin=sp.DEVNULL,timeout=110)
        result=report[name]={'exit':p.returncode,'seconds':round(time.monotonic()-start,3)}
        result['passed']=p.returncode==0 and (marker is None or marker in p.stdout)
        if name=='form':
            if (work/'shell-performance.json').is_file():
                perf=json.loads((work/'shell-performance.json').read_text())
                for key in ['inputToPaintMs','autoChat','characters','memoryAfter','videoCheck']:
                    result[key]=perf.get(key)
            samples=result.get('inputToPaintMs') or []
            result['passed']=bool(result['passed'] and result.get('autoChat') and result.get('characters')==30
              and len(samples)==30 and max(samples)<=100 and result['videoCheck']['status']=='hardware')
report['passed']=all(report[k]['passed'] for k in ['form','browser','mcp'])
print(json.dumps(report))
"""
report = json.loads(ssh('python3 -', ('source=' + repr((project/'lab/shell-performance-probe.cjs').read_text())+'\n'+remote).encode()))
print(json.dumps(report,indent=2))
sys.exit(0 if report['passed'] else 1)
