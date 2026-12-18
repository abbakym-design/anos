"""One-time Acer-only enrollment. Receive a binary WPA2 PSK from the local kiosk."""
import hashlib, os, pwd, re, socket, struct, subprocess as sp, sys, tempfile, time
from pathlib import Path

here = Path(__file__).resolve().parent
device = 'wlp7s0b1'
expected = '0634f8b4631be68d9a22e5dcc38d9e04a63f8bd4079149bc0ba862524b53a046'
ssd = '/dev/sda1'
user = pwd.getpwnam('anos-kiosk')
override = Path('/run/systemd/system/anos-kiosk.service.d/90-enroll.conf')

def check(ok):
    if not ok:
        raise RuntimeError('Enrollment precondition failed')

def cmd(*args, data=None):
    return sp.check_output(args, input=data, stderr=sp.DEVNULL)

def profile(ssid,key):
    check(len(key)==32 and 1<=len(ssid)<=32 and b'\n' not in ssid)
    config=cmd('nmcli','--offline','connection','add','type','wifi','ifname',device,
               'con-name','ANOS-Lab','ssid',ssid.decode(),'wifi-sec.key-mgmt','wpa-psk',
               'ipv4.method','auto','ipv6.method','auto')
    check(config.count(b'[wifi-security]\n')==1)
    config=config.replace(b'[wifi-security]\n',b'[wifi-security]\npsk='+key.hex().encode()+b'\n')
    result=cmd('nmcli','--offline','connection','modify','connection.autoconnect','yes',
               'connection.autoconnect-priority','50','wifi-sec.psk-flags','0',data=config)
    check(b'\npsk='+key.hex().encode()+b'\n' in result and b'\nautoconnect=false' not in result
          and b'\nkey-mgmt=wpa-psk\n' in result and b'\nautoconnect-priority=50\n' in result)
    return result

def status(state):
    (here/'state').write_text(state+'\n')

def save(config):
    check(cmd('findmnt','-no','SOURCE','/').strip()==b'/dev/sdb2')
    check(cmd('blkid','-p','-s','UUID','-o','value',ssd).strip()==b'254066f1-5143-431e-8594-17f5b8fd6edd')
    check(not Path('/proc/fs/ext4/sda1').exists())
    with tempfile.TemporaryDirectory(dir='/run') as temp:
        cmd('mount','-t','ext4','-o','rw,noatime,nosuid,nodev,noexec',ssd,temp)
        try:
            lab=Path(temp)/'ANOS/lab'
            folder=lab/'network'
            check(folder.resolve()==folder and folder.stat().st_uid==0 and folder.stat().st_mode & 0o077==0)
            check(hashlib.sha256((lab/'initrd.img').read_bytes()).hexdigest()=='5079567203c8861db29ba6328e25e2d37c50582c9d98dc7b5970046eb1eec55d')
            path=folder/'ANOS-Lab.nmconnection'
            check(not list(folder.iterdir()))
            with tempfile.NamedTemporaryFile(dir=folder,delete=False) as f:
                os.fchmod(f.fileno(),0o600)
                f.write(config)
                f.flush()
                os.fsync(f.fileno())
            os.replace(f.name,path)
            os.sync()
            check(path.read_bytes()==config and path.stat().st_mode & 0o777==0o600 and path.stat().st_uid==0)
        finally:
            cmd('umount',temp)

def enroll():
    check(here==Path('/run/anos-wifi-lab') and not override.exists())
    check(cmd('findmnt','-no','SOURCE','/').strip()==b'/dev/sdb2')
    uuid=cmd('nmcli','-g','GENERAL.CON-UUID','device','show',device).decode().strip()
    ssid=cmd('nmcli','-e','no','-g','802-11-wireless.ssid','con','show',uuid)
    check(hashlib.sha256(ssid).hexdigest()==expected)
    check(cmd('nmcli','-g','802-11-wireless-security.key-mgmt','con','show',uuid).strip()==b'wpa-psk')
    ssid=ssid.rstrip(b'\n')
    profile(ssid,os.urandom(32))
    (here/'ssid').write_bytes(ssid)
    (here/'ssid').chmod(0o644)
    endpoint=here/'enroll.sock'
    with socket.socket(socket.AF_UNIX) as server:
        server.bind(str(endpoint))
        os.chown(endpoint,user.pw_uid,user.pw_gid)
        endpoint.chmod(0o600)
        server.listen(1)
        server.settimeout(600)
        override.parent.mkdir(parents=True,exist_ok=True)
        try:
            override.write_text('[Service]\nExecStart=\nExecStart=/usr/bin/dbus-run-session -- /usr/bin/cage -m last -- /opt/anos/electron/electron --ozone-platform=wayland /run/anos-wifi-lab/main.cjs\nStandardOutput=null\nStandardError=null\nLimitCORE=0\nRestart=no\n')
            cmd('systemctl','daemon-reload')
            cmd('systemctl','restart','anos-kiosk.service')
            for _ in range(60):
                if Path('/run/anos-kiosk/enroll-ready').exists():
                    break
                time.sleep(.5)
            else:
                raise RuntimeError('No UI')
            status('ready')
            conn,_=server.accept()
            with conn:
                _,uid,_=struct.unpack('3i',conn.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))
                check(uid==user.pw_uid)
                conn.settimeout(10)
                key=conn.recv(32,socket.MSG_WAITALL)
                check(len(key)==32)
                save(profile(ssid,key))
                status('saved')
                conn.sendall(b'ok')
                time.sleep(5)
        finally:
            override.unlink(missing_ok=True)
            endpoint.unlink(missing_ok=True)
            (here/'ssid').unlink(missing_ok=True)
            cmd('systemctl','daemon-reload')
            cmd('systemctl','restart','anos-kiosk.service')

if __name__=='__main__':
    os.umask(0o077)
    if sys.argv[1:]==['--test']:
        profile(b'ANOS-mock',os.urandom(32))
        print('NetworkManager offline test OK')
    else:
        status('starting')
        try:
            enroll()
        except Exception as exc:
            status('stopped '+type(exc).__name__+' line '+str(exc.__traceback__.tb_lineno))
            sys.exit(1)
        status('saved-and-restored')
