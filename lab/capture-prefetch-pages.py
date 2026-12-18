"""Capture residency metadata for fixed public binaries; never read process memory."""
import glob,json,os,pathlib,pwd,struct

base='/opt/anos/electron/'
allowed={base+x for x in ['electron','icudtl.dat','v8_context_snapshot.bin','resources.pak']}
allowed.update(glob.glob('/usr/lib/x86_64-linux-gnu/libLLVM.so.*'))
allowed.update(glob.glob('/usr/lib/x86_64-linux-gnu/libgallium-*.so'))
uid=pwd.getpwnam('anos-kiosk').pw_uid
page=os.sysconf('SC_PAGE_SIZE'); selected={}
for proc in pathlib.Path('/proc').iterdir():
 if not proc.name.isdigit():continue
 try:
  if proc.stat().st_uid!=uid or (proc/'comm').read_text().strip() not in ['cage','electron']:continue
  with (proc/'pagemap').open('rb') as pagemap:
   for line in (proc/'maps').read_text().splitlines():
    fields=line.split(maxsplit=5)
    if len(fields)!=6 or fields[5] not in allowed:continue
    name=fields[5];start,end=(int(x,16) for x in fields[0].split('-'));offset=int(fields[2],16)
    pagemap.seek(start//page*8)
    data=pagemap.read((end-start)//page*8)
    pages=selected.setdefault(name,set())
    # Inspect only the present bit. PFNs, memory bytes, heap and user profiles are not used.
    for i,(entry,) in enumerate(struct.iter_unpack('<Q',data)):
     if entry & (1<<63):pages.add(offset+i*page)
 except (OSError,ValueError):pass
files=[]
for name,pages in sorted(selected.items()):
 size=os.stat(name).st_size
 intervals=[]
 for offset in sorted(pages):
  if offset>=size:continue
  start=offset//16384*16384;end=min(size,(offset+page+16383)//16384*16384)
  if intervals and start<=intervals[-1][1]+65536:intervals[-1][1]=max(intervals[-1][1],end)
  else:intervals.append([start,end])
 files.append({'path':name,'sizeBytes':size,'residentBytes':len(pages)*page,'ranges':[[a,b-a] for a,b in intervals]})
if not files:raise SystemExit('No public-binary residency metadata collected')
print(json.dumps({'version':1,'pageSize':page,'scope':'Public binary file offsets from kiosk process residency; no memory contents or credentials','files':files,'readBytes':sum(n for f in files for _,n in f['ranges'])},indent=2))
