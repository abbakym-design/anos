"""Read an x86 System RAM map and calculate an address ceiling for 4 GiB.

mem= limits addresses, not the sum of RAM ranges. Do not invent memory maps.
"""
import json, pathlib, re

def calculate(text, target=4*1024**3):
    ranges=[]
    for line in text.splitlines():
        match=re.fullmatch(r'\s*([0-9a-fA-F]+)-([0-9a-fA-F]+) : System RAM',line)
        if match:
            start,end=(int(x,16) for x in match.groups())
            if end>start:ranges.append((start,end+1))
    ranges.sort()
    if any(a[1]>b[0] for a,b in zip(ranges,ranges[1:])):
        raise ValueError('Overlapping System RAM ranges')
    remaining=target
    for start,end in ranges:
        if remaining<=end-start:
            ceiling=(start+remaining+1023)//1024
            break
        remaining-=end-start
    else:
        raise ValueError('Cannot obtain 4 GiB from this RAM map; addresses may be hidden')
    mapped=sum(max(0,min(end,ceiling*1024)-start) for start,end in ranges)
    return {'targetMappedRAMBytes':target,'memoryCapKiB':ceiling,'kernelArgument':f'mem={ceiling}K','mappedRAMBytesBeforeKernelReservations':mapped,'scope':'For this machine RAM map only; verify MemTotal after boot; excludes later kernel reservations'}

if __name__=='__main__':
    try: print(json.dumps(calculate(pathlib.Path('/proc/iomem').read_text()),indent=2))
    except ValueError as error: raise SystemExit(str(error))
