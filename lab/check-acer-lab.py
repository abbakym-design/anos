"""Read-only Acer Lab acceptance check. No profile contents or process arguments."""
from pathlib import Path
import json
import os
import subprocess as sp
import sys

def out(*cmd):
    return sp.check_output(cmd, text=True, stderr=sp.DEVNULL).strip()

def mount(dest):
    return out('findmnt','-n','-o','SOURCE,OPTIONS','-M',dest).split()

def service(name):
    return out('systemctl','is-active',name)=='active'

def check():
    if os.uname().nodename!='anos-acer' or os.geteuid()!=0:
        sys.exit('Wrong machine or user')
    root, flags = mount('/')
    if not root.startswith('/dev/loop'):
        sys.exit('Not booted from ANOS SSD')
    net='/etc/NetworkManager/system-connections'
    work,workflags=mount('/opt/anos')
    config,netflags=mount(net)
    profile=Path(net)/'ANOS-Lab.nmconnection'
    iface='wlp7s0b1'
    active=out('nmcli','-g','GENERAL.CONNECTION','device','show',iface)
    report={
      'rootReadOnly': 'ro' in flags.split(',') and out('losetup','-nlO','BACK-FILE',root)=='/ANOS/root.ext4',
      'labApps': work=='/dev/sda1[/ANOS/lab/opt]' and 'rw' in workflags.split(',') and 'noexec' not in workflags,
      'labNetwork': config=='/dev/sda1[/ANOS/lab/network]' and 'rw' in netflags.split(','),
      'mediaPrivate': Path('/run/anos-private').stat().st_mode & 0o077==0,
      'profileRestricted': not profile.is_symlink() and profile.is_file() and profile.stat().st_uid==0 and profile.stat().st_mode & 0o777==0o600,
      'labWifiActive': active=='ANOS-Lab',
      'automatic': out('nmcli','-g','connection.autoconnect','con','show','ANOS-Lab')=='yes',
      'kiosk': service('anos-kiosk'),
      'ssh': service('anos-lab-sshd'),
      'noFailedUnits': not out('systemctl','list-units','--failed','--no-legend','--plain'),
    }
    print(json.dumps(report,indent=2))
    sys.exit(0 if all(report.values()) else 1)

if __name__=='__main__':
    try:
        check()
    except (OSError,ValueError,sp.CalledProcessError):
        sys.exit('Lab mounts, network or services not ready')
