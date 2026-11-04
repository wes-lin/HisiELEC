#!/usr/bin/env python3
"""Record HDMI transmitter changes, optionally across an idle Kodi restart.

--notify supports a temporary Type=notify boot audit ordered before Kodi.
--strict requires continuous PHY output, no mute/HPD loss or timing change.
"""
import argparse
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import time

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('output',type=Path)
p.add_argument('--restart',action='store_true')
p.add_argument('--notify',action='store_true')
p.add_argument('--strict',action='store_true')
p.add_argument('--expect-1080p',action='store_true',help='Also require a native 1080p framebuffer and DISP canvas')
p.add_argument('--seconds',type=float,default=20)
a=p.parse_args()
if a.restart and a.notify:p.error('Select at most one startup mode')
if a.seconds<1:p.error('Record for at least one second')
if a.notify and 'NOTIFY_SOCKET' not in os.environ:p.error('No systemd notification socket')
if a.restart:
    reply=json.loads(subprocess.check_output(['/opt/hisielec/kodi-control','Player.GetActivePlayers'],text=True))
    if reply.get('result')!=[]:raise SystemExit('Kodi must be idle')
a.output.mkdir(parents=True,exist_ok=True)
(a.output/'boot-id').write_text(Path('/proc/sys/kernel/random/boot_id').read_text())
keys=['RunStatus','KernelCnt','UserCnt','TransitState','PhyOutputEnable','PhyPowerEnable','HotPlug','Rsen','AvMute','HsyncTotal','HactiveCnt','VsyncTotal','VactiveCnt','PreformatInTime','SetformatInTime','AttachInTime','DeattachInTime']
pattern=re.compile(r'('+'|'.join(keys)+r')\s*:\s*([^\n:]+?)(?=\s{2,}[A-Za-z]|\n|$)')
start=time.monotonic();events=[];last=None;process=None;samples=0
while True:
    if a.restart and process is None and time.monotonic()-start>.5:
        process=subprocess.Popen(['systemctl','restart','hisielec.service'])
    raw=Path('/proc/msp/hdmi0').read_text();vo=Path('/proc/msp/hdmi0_vo').read_text()
    state={k:v.strip() for k,v in pattern.findall(raw)}
    for key in ['VideoTiming','DispFmt','PixelClk','VideoMute','OutBitDepth','DeepColorMode']:
        match=re.search(r'^'+key+r'\s*:\s*([^|\n]+)',vo,re.M)
        if match:state[key]=match[1].strip()
    if a.expect_1080p:
        canvas=Path('/proc/msp/hifb0').read_text()
        disp=Path('/proc/msp/disp1').read_text()
        match=re.search(r'\[xres,yres\]\s*:\s*\((\d+),\s*(\d+)\)',canvas)
        state['Framebuffer']=list(map(int,match.groups())) if match else None
        match=re.search(r'VirtualScreen\s*:\s*(\d+)/(\d+)',disp)
        state['Canvas']=list(map(int,match.groups())) if match else None
    if 'PhyOutputEnable' not in state:raise RuntimeError('HDMI diagnostics are unavailable')
    samples+=1
    if state!=last:
        events.append(dict(time=round(time.monotonic()-start,4),state=state))
        (a.output/('state-{:02}.txt'.format(len(events)))).write_text(raw+'\n'+vo)
        (a.output/'events.json').write_text(json.dumps(events,indent=2))
        last=state
    if samples==1 and a.notify:
        address=os.environ['NOTIFY_SOCKET']
        if address.startswith('@'):address='\0'+address[1:]
        with socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM) as notify:
            notify.connect(address);notify.sendall(b'READY=1')
    if time.monotonic()-start>a.seconds:break
    time.sleep(.015)
if process:process.wait(timeout=40)
initial=events[0]['state'];failures=[]
for event in events:
    state=event['state']
    for key,wanted in {'RunStatus':'OPEN START','PhyOutputEnable':'YES','PhyPowerEnable':'YES','HotPlug':'YES','Rsen':'YES','AvMute':'NO','VideoMute':'NO'}.items():
        if state.get(key)!=wanted:failures.append(dict(time=event['time'],field=key,value=state.get(key)))
    if a.expect_1080p:
        for key,wanted in {'Framebuffer':[1920,1080],'Canvas':[1920,1080],'HactiveCnt':'1920','VactiveCnt':'1080'}.items():
            if state.get(key)!=wanted:failures.append(dict(time=event['time'],field=key,value=state.get(key)))
    for key in ['HsyncTotal','VsyncTotal','HactiveCnt','VactiveCnt','VideoTiming','PixelClk']:
        if state.get(key)!=initial.get(key):failures.append(dict(time=event['time'],field=key,value=state.get(key)))
report=dict(samples=samples,seconds=round(time.monotonic()-start,3),state_changes=len(events)-1,continuous=not failures,failures=failures)
(a.output/'result.json').write_text(json.dumps(report,indent=2))
print(json.dumps(report),flush=True)
raise SystemExit(1 if a.strict and failures else 0)
