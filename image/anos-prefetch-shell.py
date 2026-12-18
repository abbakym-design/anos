#!/usr/bin/python3
"""Read a bounded public-binary profile into reclaimable filesystem cache."""
import json,os,pathlib,re

def boot():return pathlib.Path('/proc/uptime').read_text().split()[0]
profile=pathlib.Path('/opt/anos/share/build/prefetch-pages.json')
if not profile.is_file():
 print('ANOS_PREFETCH skipped=no-profile',flush=True)
 raise SystemExit(0)
data=json.loads(profile.read_text())
if data.get('version')!=1:raise SystemExit('Unsupported prefetch profile')
allowed=re.compile(r'^(/opt/anos/electron/(electron|icudtl\.dat|v8_context_snapshot\.bin|resources\.pak)|/usr/lib/x86_64-linux-gnu/(libLLVM\.so\.[^/]+|libgallium-[^/]+\.so))$')
print('ANOS_PREFETCH start='+boot(),flush=True)
count=0
for entry in data['files']:
 name=entry['path']
 if not allowed.fullmatch(name):raise SystemExit('Non-public prefetch path rejected')
 try:
  with open(name,'rb',buffering=0) as source:
   size=os.fstat(source.fileno()).st_size
   if size!=entry['sizeBytes']:continue
   for offset,length in entry['ranges']:
    if not isinstance(offset,int) or not isinstance(length,int) or offset<0 or length<0 or offset+length>size:raise SystemExit('Invalid prefetch range')
    source.seek(offset)
    while length:
     chunk=source.read(min(length,1024**2))
     if not chunk:break
     length-=len(chunk);count+=len(chunk)
 except FileNotFoundError:continue
print('ANOS_PREFETCH end='+boot()+' bytes='+str(count),flush=True)
