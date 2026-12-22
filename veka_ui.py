"""Veka 0.98 C host. All calls and callbacks run on the GUI thread."""
import ctypes as c
from pathlib import Path
import time
from updater import VERSION

ROOT=Path(__file__).resolve().parent
P,S,I,F,U=c.c_void_p,c.c_char_p,c.c_int32,c.c_float,c.c_uint32
Callback=c.CFUNCTYPE(None,S,S,P,P)


class Event(c.Structure):
    _fields_=[('kind',I),('x',F),('y',F),('button',U),('dx',F),('dy',F),
              ('phase',U),('key',U),('modifiers',U),('repeat',c.c_bool),('character',U)]


class Veka:
    def __init__(self,emit):
        dll=c.CDLL(str(ROOT/'veka.dll'))
        def bind(name,ret,*args):
            fn=getattr(dll,'veka_'+name)
            fn.argtypes=args
            fn.restype=ret
            setattr(self,name,fn)
        bind('last_error',S)
        bind('vk_load',P,S)
        bind('vk_free',None,P)
        bind('vk_view',P,P,S)
        bind('element_free',None,P)
        bind('vk_set_model',I,P,P)
        bind('vk_on_event',I,P,Callback,P)
        bind('data_string',P,S)
        bind('data_bool',P,c.c_bool)
        bind('data_record',P)
        bind('data_set',I,P,S,P)
        bind('host_new_vk',P,P,P,S)
        bind('host_free',None,P)
        bind('host_resize',I,P,F,F,F)
        bind('host_event',U,P,c.POINTER(Event))
        bind('host_needs_frame',I,P)
        bind('host_render_rgba',I,P,c.c_double,P,c.c_size_t,c.POINTER(U),c.POINTER(U))
        self.host=None
        self.vk=self.vk_load((ROOT/'KotoLens.vk').read_bytes())
        if not self.vk:
            self.error()
        self.callback=Callback(lambda view,event,value,user: emit(event.decode('utf-8')))
        if self.vk_on_event(self.vk,self.callback,None)<0:
            self.error()
        self.previous=None

    def error(self):
        raise RuntimeError((self.last_error() or b'Veka unavailable').decode('utf-8','replace'))

    def model(self,fields):
        if self.previous==fields:
            return
        data=self.data_record()
        for key,value in fields.items():
            item=self.data_bool(value) if isinstance(value,bool) else self.data_string(value.encode())
            if self.data_set(data,key.encode(),item)<0:
                self.error()
        if self.vk_set_model(self.vk,data)<0:
            self.error()
        self.previous=fields

    def start(self):
        self.host=self.host_new_vk(None,self.vk,b'KotoLens')
        if not self.host:
            self.error()
        self.size=None

    def draw(self,w,h,scale):
        if self.size!=(w,h,scale):
            if self.host_resize(self.host,w,h,scale)<0:
                self.error()
            self.size=(w,h,scale)
            self.pixels=c.create_string_buffer((int(w*scale)+2)*(int(h*scale)+2)*4)
        width,height=U(),U()
        rc=self.host_render_rgba(self.host,time.monotonic(),self.pixels,len(self.pixels),
                                 c.byref(width),c.byref(height))
        if rc<0:
            self.error()
        if rc:
            return self.pixels.raw[:width.value*height.value*4],width.value,height.value

    def close(self):
        if self.host:
            self.host_free(self.host)
            self.host=None
        if self.vk:
            self.vk_free(self.vk)
            self.vk=None


def fields(status='Prêt',language='Anglais',engine='FuguMT',compact=True,rpg=False,group=True,
           zone='Sélectionne la zone de dialogue',running=False,stopping=False,updates='Mises à jour'):
    return dict(updateLabel=updates,versionLabel='v'+VERSION,status=status,languageLabel=language,engineLabel=engine,
                inkLabel='Caractères' if compact else 'Rectangle',
                protectLabel='Activé' if rpg else 'Désactivé',
                joinLabel='Oui' if group and not rpg else 'Non',
                zone=zone,action='Arrêter   Alt + T' if running else 'Démarrer   Alt + T',
                running=running,stopping=stopping,lockJoin=running or rpg)


if __name__=='__main__':
    ui=Veka(print)
    ui.model(fields())
    view=ui.vk_view(ui.vk,b'KotoLens')
    if not view:
        ui.error()
    ui.element_free(view)
    ui.close()
    print('KotoLens.vk loaded and view evaluated')
