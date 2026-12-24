"""Render and exercise the Veka panel on a Windows runner."""
import sys
import struct
import zlib
import time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from veka_ui import Veka, Event, fields

def chunk(tag, data):
    return struct.pack('>I',len(data))+tag+data+struct.pack('>I',zlib.crc32(tag+data))

actions=[]
ui=Veka(actions.append)
ui.model(fields())
ui.start()
picture=ui.draw(460,620,1.)
assert picture, "Veka did not draw"
pixels,w,h=picture
assert len(set(pixels))>12
raw=b''.join(b'\0'+pixels[i:i+w*4] for i in range(0,len(pixels),4*w))
Path("panel.png").write_bytes(b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>2I5B',w,h,8,6,0,0,0))+
                              chunk(b'IDAT',zlib.compress(raw))+chunk(b'IEND',b''))
for y in range(20,h-15,12):
    for x in (400,70,230):
        for kind in (0,1,2):
            ui.host_event(ui.host,Event(kind=kind,x=x,y=y))
        if ui.host_needs_frame(ui.host):
            ui.draw(w,h,1.)
print('Veka actions',set(actions))
assert {'showHistory','checkUpdates','runLive','selectArea','source:en','language:ja','protect','joinLines','engine:ollama','ink:box'}<=set(actions)
ui.model(fields(route='Argos',rpg=True))
assert ui.draw(w,h,1.)
ui.close()
