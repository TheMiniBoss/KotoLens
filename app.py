import ctypes as ct
from ctypes import wintypes as wt
import sys
from updater import VERSION
import languages as langs
from PySide6.QtCore import QSettings
from engine import translator_for
from update_ui import Updates
import time
import math
import mss
from PySide6.QtCore import Qt, QRect, QThread, Signal, QTimer, QAbstractNativeEventFilter
from PySide6.QtGui import QPainter, QColor, QFont, QFontMetrics, QPen, QLinearGradient, QRegion, QImage
from PySide6.QtWidgets import (QApplication,QWidget,QLabel,QPushButton,QComboBox,
                               QVBoxLayout,QHBoxLayout,QMessageBox,QCheckBox,QDialog,QPlainTextEdit)
from engine import GLOSSARY, clean_source, Reader, Translator, palette, cv2, np

if sys.platform == 'win32':
    user = ct.windll.user32
    user.SetProcessDpiAwarenessContext(ct.c_void_p(-4))
    user.SetWindowDisplayAffinity.argtypes = (wt.HWND,wt.DWORD)
    user.GetWindowRect.argtypes = (wt.HWND,ct.POINTER(wt.RECT))

FLAGS = Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool


class Selection(QWidget):
    selected = Signal(QRect)
    cancelled = Signal()

    def __init__(self):
        super().__init__(None,FLAGS)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setCursor(Qt.CrossCursor)
        self.reset(False)

    def reset(self, rpg):
        self.rpg = rpg
        self.start = None
        self.box = QRect()
        self.drag = QRect()
        self.exclusions = []
        self.update()

    def paintEvent(self,event):
        p = QPainter(self)
        p.fillRect(self.rect(),QColor(10,18,35,105))
        target = self.box if self.box.isValid() else self.drag
        if target.isValid():
            p.setCompositionMode(QPainter.CompositionMode_Source)
            # Keep alpha nonzero so Windows still accepts mouse input here.
            p.fillRect(target,QColor(0,0,0,1))
            p.setPen(QPen(QColor('#69f5d6'),2))
            p.drawRect(target)
        if self.box.isValid():
            p.setPen(QPen(QColor('#ffac84'),2))
            for rect in self.exclusions + [self.drag]:
                if rect.isValid():
                    p.fillRect(rect,QColor(190,55,20,110))
                    p.drawRect(rect)
            note = 'Encadre les zones à protéger  •  Entrée pour lancer  •  Clic droit pour annuler le dernier cadre'
            y = self.height()-54 if self.box.top()<self.height()/2 else 10
            banner = QRect(0,y,self.width(),44)
            p.fillRect(banner,QColor(14,24,46,242))
            p.setPen(Qt.white)
            p.setFont(QFont('Segoe UI',11))
            p.drawText(banner,Qt.AlignCenter,note)
        elif not self.drag.isValid():
            p.setPen(Qt.white)
            p.setFont(QFont('Segoe UI',15))
            p.drawText(self.rect(),Qt.AlignCenter,'Encadre le dialogue à la souris     •     Échap pour annuler')
        p.end()

    def mousePressEvent(self,e):
        if e.button()==Qt.RightButton:
            self.undo()
        elif e.button()==Qt.LeftButton:
            self.start=e.position().toPoint()
            self.drag=QRect()

    def mouseMoveEvent(self,e):
        if self.start is not None:
            limit=self.box if self.box.isValid() else self.rect()
            self.drag=QRect(self.start,e.position().toPoint()).normalized().intersected(limit)
            self.update()

    def mouseReleaseEvent(self,e):
        if self.start is None or e.button()!=Qt.LeftButton:
            return
        self.mouseMoveEvent(e)
        rect,self.drag,self.start=self.drag,QRect(),None
        if self.box.isValid():
            if rect.width()>=4 and rect.height()>=4:
                self.exclusions.append(rect)
        elif rect.width()>=60 and rect.height()>=24:
            self.box=rect
            if not self.rpg:
                self.finish()
        else:
            self.cancel()
        self.update()

    def finish(self):
        if self.box.isValid() and self.start is None:
            self.hide()
            self.selected.emit(self.box.translated(self.geometry().topLeft()))

    def undo(self):
        self.start=None
        self.drag=QRect()
        if self.exclusions:
            self.exclusions.pop()
        elif self.box.isValid():
            self.box=QRect()
        else:
            self.cancel()
        self.update()

    def cancel(self):
        self.hide()
        self.cancelled.emit()

    def keyPressEvent(self,e):
        if e.key()==Qt.Key_Escape:
            self.cancel()
        elif e.key() in (Qt.Key_Return,Qt.Key_Enter):
            self.finish()
        elif e.key()==Qt.Key_Backspace:
            self.undo()


def physical_masks(rects, ratio, width, height):
    # Round outwards: fractional Windows scales must not leave a one-pixel gap.
    return [(max(0, math.floor(r.x()*ratio)), max(0, math.floor(r.y()*ratio)),
             min(width, math.ceil((r.right()+1)*ratio)),
             min(height, math.ceil((r.bottom()+1)*ratio))) for r in rects]


def intersects_mask(coords, masks):
    x,y,r,b=coords
    return any(x<right and left<r and y<bottom and top<b
               for left,top,right,bottom in masks)


def safe_lines(lines, masks):
    # Never merge a choice with the line above. Split overlapping OCR padding
    # at the midpoint between two vertically stacked rows.
    lines=sorted((line for line in lines if not intersects_mask(line[:4],masks)),
                 key=lambda line:(line[1],line[0]))
    result=[]
    for x,y,r,b,text in lines:
        for index,(l,t,right,bottom,prev) in enumerate(result):
            if right<=x or l>=r or bottom<=y:
                continue
            if bottom-y > .4*min(bottom-t,b-y):
                break
            edge=(bottom+y)//2
            result[index]=(l,t,right,edge,prev)
            y=edge
        else:
            result.append((x,y,r,b,text))
    return result


def paragraphs(lines,source='ja'):
    """Join aligned wrapped dialogue, leaving menu labels and columns separate."""
    groups = []
    for line in sorted(lines, key=lambda a: (a[1], a[0])):
        x,y,r,b,word = line
        if groups:
            left,top,right,bottom,previous = groups[-1][-1]
            h = bottom-top
            if (0.72*h <= b-y <= 1.35*h and -.25*h <= y-bottom <= .7*h
                    and abs(x-left) <= h and right-left >= 5*h
                    and not previous.endswith(tuple("。！？!?」』:：."))
                    and clean_source(previous) not in GLOSSARY
                    and clean_source(word) not in GLOSSARY):
                groups[-1].append(line)
                continue
        groups.append([line])
    result = []
    for group in groups:
        left,top,right,bottom,text = zip(*group)
        result.append((min(left),min(top),max(right),max(bottom),('' if source=='ja' else ' ').join(text)))
    return result


def background(crop, base):
    # Estimate the horizontal colour trend without reproducing the glyphs.
    if crop.shape[1] < 24:
        return (base,base,base)
    stops=[]
    for part in np.array_split(crop,3,axis=1):
        median=np.median(part[::2,::2,::-1],axis=(0,1))
        stops.append(tuple(map(int,np.clip(median,np.subtract(base,35),np.add(base,35)))))
    return tuple(stops)


def fit_box(box, others, viewport, desired):
    # Limit expansion to the unoccupied space within the selected region.
    left,right=viewport.left(),viewport.right()
    for other in others:
        if other.bottom()<box.top() or other.top()>box.bottom():
            continue
        if other.left()>box.right():
            right=min(right,other.left()-4)
        elif other.right()<box.left():
            left=max(left,other.right()+4)
    width=max(box.width(),min(desired,right-left+1))
    return QRect(max(left,min(box.x(),right-width+1)),box.y(),width,box.height())


def ink_bounds(coords,lines,w,h,masks):
    x,y,r,b=coords
    margin=min(8,max(4,(b-y)//4))
    left,top,right,bottom=max(0,x-margin),max(0,y-margin),min(w,r+margin),min(h,b+margin)
    for l,t,u,v,*_ in [*lines,*masks]:
        if (l,t,u,v)==coords:
            continue
        if l<right and u>left:
            if v<=y:
                top=max(top,(v+y)//2)
            if t>=b:
                bottom=min(bottom,(t+b)//2)
        if t<bottom and v>top:
            if u<=x:
                left=max(left,(u+x)//2)
            if l>=r:
                right=min(right,(l+r)//2)
    return left,top,right,bottom


def glyph_patch(crop, bg, fg):
    """Cover source strokes only. The rest of the overlay stays transparent."""
    h,w=crop.shape[:2]
    gray=cv2.cvtColor(crop,cv2.COLOR_BGR2GRAY)
    # White RPG lettering on dark panels, or dark lettering on light panels.
    light=sum(fg)>sum(bg)
    channel=gray if light else cv2.bitwise_not(gray)
    radius=max(2,min(7,round(h*.135)))
    kernel=cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(2*radius+1,)*2)
    detail=cv2.morphologyEx(channel,cv2.MORPH_TOPHAT,kernel)
    contrast=abs(float(np.mean(fg))-float(np.mean(bg)))
    mask=(detail>max(20,min(52,contrast*.18))).astype(np.uint8)*255
    if not cv2.countNonZero(mask):
        return None
    mask=cv2.dilate(mask,cv2.getStructuringElement(cv2.MORPH_CROSS,(3,3)))
    # Blending a local reconstruction only under the ink preserves the original
    # scenery, including the spaces between lines and around punctuation.
    # Outlined fonts have a second, dark stroke. On a flat panel recover
    # the modal colour, rather than copying the shadow into the letter.
    mode=int(np.bincount(gray.ravel(),minlength=256).argmax())
    flat=np.abs(gray.astype(np.int16)-mode)<=3
    if flat.mean()>.36:
        base=np.median(crop[flat],axis=0).astype(np.uint8)
        nearby=cv2.dilate(mask,np.ones((11,11),np.uint8))
        mask=cv2.bitwise_and(nearby,(np.max(cv2.absdiff(crop,tuple(map(int,base))),axis=2)>5).astype(np.uint8)*255)
        restored=np.empty_like(crop)
        restored[:]=base
    elif mask.size>160000 or cv2.countNonZero(mask)>.72*mask.size:
        restored=np.empty_like(crop)
        restored[:]=bg[::-1]
    else:
        shadow=cv2.morphologyEx(channel,cv2.MORPH_BLACKHAT,kernel)
        edges=cv2.dilate(mask,np.ones((5,5),np.uint8))
        mask[(edges>0)&(shadow>18)]=255
        restored=cv2.inpaint(crop,mask,2,cv2.INPAINT_NS)
    rgba=cv2.cvtColor(restored,cv2.COLOR_BGR2RGBA)
    rgba[:,:,3]=mask
    return QImage(rgba.data,w,h,4*w,QImage.Format_RGBA8888).copy()


class Layer(QWidget):
    def __init__(self):
        super().__init__(None,FLAGS | Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.rows=[]
        self.hidden_text=False
        self.ratio=1
        self.rpg=False
        self.exclusions=[]

    def capture_area(self):
        hwnd=int(self.winId())
        rect=wt.RECT()
        if not user.SetWindowDisplayAffinity(hwnd,0x11) or not user.GetWindowRect(hwnd,ct.byref(rect)):
            raise RuntimeError("Impossible d’exclure la traduction de la capture Windows.")
        self.ratio=self.devicePixelRatioF()
        return dict(left=rect.left,top=rect.top,width=rect.right-rect.left,height=rect.bottom-rect.top)

    def paintEvent(self,event):
        p=QPainter(self)
        p.setRenderHint(QPainter.TextAntialiasing)
        p.setRenderHint(QPainter.Antialiasing)
        flags=Qt.AlignVCenter | Qt.AlignLeft | Qt.TextWordWrap
        if self.rpg:
            allowed=QRegion(self.rect())
            for rect in self.exclusions:
                allowed=allowed.subtracted(QRegion(rect))
            p.setClipRegion(allowed)
        boxes=[]
        for coords,*_ in self.rows:
            x,y,r,b=[round(v/self.ratio) for v in coords]
            boxes.append(QRect(x,y,r-x,b-y))
        occupied=boxes.copy()
        for index,(_,text,bg,fg) in enumerate([] if self.hidden_text else self.rows):
            original=boxes[index]
            font=QFont('Segoe UI')
            font.setWeight(QFont.DemiBold)
            size=max(10,min(34,round(original.height()*.70)))
            font.setPixelSize(size)
            ideal=QFontMetrics(font).horizontalAdvance(text)+10
            # Keep long multi-line blocks near the original width.
            compact=isinstance(bg,QImage)
            if self.rpg or compact:
                box=original.intersected(self.rect())
                if (box.width()<10 or box.height()<9 or
                        any(box.intersects(rect) for rect in self.exclusions)):
                    continue
            else:
                box=fit_box(original,occupied,self.rect(),min(ideal,round(original.width()*1.7)))
            occupied[index]=box
            area=box.adjusted(3,0,-3,0)
            while size>=9:
                font.setPixelSize(size)
                metrics=QFontMetrics(font)
                bounds=metrics.boundingRect(area,flags,text)
                if bounds.height()<=area.height() and bounds.width()<=area.width():
                    break
                size-=1
            if size<9:
                # A clipped translation can hide a negation or a number.
                continue
            p.save()
            p.setFont(font)
            if compact:
                p.setClipRect(box, Qt.IntersectClip)
                p.drawImage(box,bg)
                # A one-pixel outline keeps the new letters readable on textures.
                p.setPen(QColor(0,0,0,200) if sum(fg)>380 else QColor(255,255,255,215))
                for dx,dy in ((0,-1),(-1,0),(1,0),(0,1)):
                    p.drawText(area.translated(dx,dy),flags,text)
            else:
                grad=QLinearGradient(box.left(),0,box.right(),0)
                stops=(bg,bg,bg) if isinstance(bg[0],int) else bg
                for pos,color in zip((0,.5,1),stops):
                    grad.setColorAt(pos,QColor(*color))
                p.setPen(Qt.NoPen)
                p.setBrush(grad)
                if self.rpg:
                    p.setClipRect(box, Qt.IntersectClip)
                    p.fillRect(box,grad)
                else:
                    p.drawRoundedRect(box.adjusted(-1,-1,1,1),3,3)
            p.setPen(QColor(*fg))
            p.drawText(area,flags,text)
            p.restore()
        p.end()


def current_rows(rows, before, after):
    """Reject obsolete lines when a choice or a new message replaces them."""
    kept=[]
    for row in rows:
        x,y,r,b=row[0]
        delta=cv2.absdiff(before[y:b,x:r],after[y:b,x:r])
        if np.count_nonzero(delta>60) < max(8,delta.size*.045):
            kept.append(row)
    return kept


class Session:
    """One reader and translation route, used by one Live worker at a time."""
    def __init__(self):
        self.reader=self.translator=self.key=None

    def load(self,source,target,llm,precise):
        if self.reader is None or self.reader.source!=source:
            self.reader=Reader(source)
        key=(source,target,llm,precise)
        if key!=self.key or (llm and not self.translator.llm):
            self.translator=translator_for(*key)
            self.key=key
        return self.reader,self.translator


class Live(QThread):
    dialogue=Signal(tuple)
    output=Signal(list,str)
    failed=Signal(str)
    prepared=Signal()
    progress=Signal(str)

    def __init__(self,area,fr,llm,group,precise=True,rpg=False,masks=(),compact=True,source="ja",target=None,packs=(),session=None):
        super().__init__()
        self.session=session
        self.source,self.target,self.packs=source,target,packs
        self.precise=precise
        self.rpg=rpg
        self.masks=masks
        self.compact=compact
        self.area,self.fr,self.llm,self.group=area,fr,llm,group

    def run(self):
        try:
            for i,pair in enumerate(self.packs,1):
                try:
                    langs.install(pair,lambda n:self.progress.emit(f'Modèle {i}/{len(self.packs)}   ·   {n} %'),self.isInterruptionRequested)
                except InterruptedError:
                    return
            if self.isInterruptionRequested():
                return
            self.prepared.emit()
            if self.target:
                reader,tr=(self.session or Session()).load(self.source,self.target,self.llm,self.precise)
            else:
                reader,tr=Reader(self.source),Translator(self.fr,self.llm,self.precise)
            last=[]
            previous=None
            last_gray=None
            with mss.mss() as screen:
                while not self.isInterruptionRequested():
                    start=time.perf_counter()
                    frame=np.ascontiguousarray(np.asarray(screen.grab(self.area))[:,:,:3])
                    for l,t,r,b in self.masks:
                        frame[t:b,l:r]=0
                    gray=cv2.cvtColor(frame,cv2.COLOR_BGR2GRAY)
                    small=cv2.resize(gray,(max(1,gray.shape[1]//3),max(1,gray.shape[0]//3)),interpolation=cv2.INTER_AREA)
                    if previous is not None and np.count_nonzero(cv2.absdiff(small,previous)>18)<max(3,small.size*.00035):
                        self.msleep(22)
                        continue
                    previous=small
                    if last and (self.target or self.rpg):
                        valid=current_rows(last,last_gray,gray)
                        if len(valid)!=len(last):
                            last=valid
                            self.output.emit(last,'Dialogue en cours…')
                    lines=reader.read(frame)
                    if self.rpg:
                        lines=safe_lines(lines,self.masks)
                    elif self.group:
                        lines=paragraphs(lines,self.source)
                    rows=[]
                    originals={}
                    translations = (tr.many([line[-1] for line in lines]) if len(lines)>1
                                    else [tr.cached(line[-1]) for line in lines])
                    for (x,y,r,b,source),text in zip(lines, translations):
                        if self.isInterruptionRequested():
                            return
                        if text:
                            if self.compact:
                                x,y,r,b=ink_bounds((x,y,r,b),lines,frame.shape[1],frame.shape[0],self.masks)
                            coords=(x,y,r,b)
                            originals[coords]=source
                            stable=next((old for old in last if old[1]==text and
                                         max(abs(a-c) for a,c in zip(old[0],coords))<=3),None)
                            crop=frame[y:b,x:r]
                            bg,fg=palette(crop)
                            if self.compact:
                                patch=glyph_patch(crop,bg,fg)
                                if patch is not None:
                                    rows.append((coords,text,patch,fg))
                            elif stable and not self.rpg and max(abs(a-c) for a,c in zip(stable[2][1],bg))<=12:
                                rows.append(stable)
                            else:
                                rows.append((coords,text,background(crop,bg),fg))
                    if rows and (self.rpg or (self.target and time.perf_counter()-start>.055)):
                        # Translation may finish after a menu opened. Check again
                        # against the game before drawing anything over it.
                        latest=cv2.cvtColor(np.asarray(screen.grab(self.area)),cv2.COLOR_BGRA2GRAY)
                        valid=current_rows(rows,gray,latest)
                        if len(valid)!=len(rows):
                            previous=None
                        rows=valid
                    if rows:
                        last_gray=gray
                        self.dialogue.emit((self.source,self.target or ('fr' if self.fr else 'en'),
                            '\n'.join(originals[row[0]] for row in rows),
                            '\n'.join(row[1] for row in rows)))
                    last=rows
                    elapsed=round((time.perf_counter()-start)*1000)
                    name='Ollama' if tr.llm else ('FuguMT' if tr.direct else 'Argos')
                    state=f'{name}   ·   {elapsed} ms' if rows else 'En attente de texte · '+langs.NAMES[self.source]
                    self.output.emit(rows,state)
                    self.msleep(max(1,38-elapsed))
        except Exception as exc:
            self.failed.emit(str(exc))


class Keys(QAbstractNativeEventFilter):
    def __init__(self,panel):
        super().__init__()
        self.actions={1:panel.toggle,2:panel.select,3:panel.hide_text}
        self.ids=[i for i,k in enumerate('TSH',1) if user.RegisterHotKey(None,i,0x4001,ord(k))]

    def nativeEventFilter(self,kind,message):
        if bytes(kind).startswith(b'windows'):
            msg=wt.MSG.from_address(int(message))
            if msg.message==0x312 and msg.wParam in self.ids:
                self.actions[msg.wParam]()
                return True,0
        return False,0


class VekaPanel(QWidget):
    view="KotoLens"
    dimensions=(460,620)

    def initial(self):
        return dict(src=self.panel.source.currentData(),dst=self.panel.lang.currentData())

    action=Signal(str)
    failed=Signal()

    def __init__(self,panel):
        super().__init__(panel)
        self.timer=QTimer(self)
        self.hide()
        from veka_ui import Veka,fields,Event
        self.fields,self.Event=fields,Event
        self.panel=panel
        self.action.connect(self.dispatch,Qt.QueuedConnection)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.ui=Veka(self.action.emit,self.view,self.initial())
        self.picture=QImage()
        self.timer.timeout.connect(self.tick)
        try:
            self.sync()
            self.ui.start()
            self.setFixedSize(*self.dimensions)
            self.render_frame()
            if self.picture.isNull():
                raise RuntimeError('Empty Veka surface')
        except Exception:
            self.ui.close()
            raise

    def sync(self):
        p=self.panel
        zone=(f'{p.zone.width()} × {p.zone.height()}   ·   {len(p.exclusions)} zone(s) protégée(s)'
              if p.zone else 'Sélectionne le dialogue avec Alt + S')
        self.ui.model(self.fields(p.status.text(),p.route_label(),
            p.rpg.isChecked(),zone,bool(p.live),not p.go.isEnabled(),p.update_button.text()))

    def dispatch(self,action):
        p=self.panel
        if not self.ui.host or p.selector.isVisible() or p.updates.isVisible() or p.history.isVisible():
            return
        if action=='runLive' and p.go.isEnabled():
            p.toggle()
        elif p.live is None:
            if action=='showHistory':
                p.history.present()
            elif action=='checkUpdates':
                p.updates.present()
            elif action=='selectArea':
                p.select()
            elif ':' in action:
                key,value=action.split(':',1)
                if key in ('source','language') and value in langs.NAMES:
                    control=p.source if key=='source' else p.lang
                    control.setCurrentIndex(control.findData(value))
                elif key=='engine' and value in ('auto','argos','ollama'):
                    p.motor.setCurrentIndex(('auto','argos','ollama').index(value))
                elif key=='ink':
                    p.compact.setChecked(value=='ink')
            else:
                check={'protect':p.rpg,'joinLines':p.group}.get(action)
                if check and check.isEnabled():
                    check.toggle()
        self.tick()

    def render_frame(self):
        frame=self.ui.draw(self.width(),self.height(),self.devicePixelRatioF())
        if frame:
            data,w,h=frame
            self.picture=QImage(data,w,h,w*4,QImage.Format_RGBA8888).copy()
            self.update()

    def tick(self):
        if not self.ui.host or not self.isVisible() or self.panel.isMinimized():
            return
        try:
            self.sync()
            if self.ui.host_needs_frame(self.ui.host) or self.ui.size[-1]!=self.devicePixelRatioF():
                self.render_frame()
        except (RuntimeError,OSError,ValueError):
            self.failed.emit()

    def paintEvent(self,event):
        painter=QPainter(self)
        painter.drawImage(self.rect(),self.picture)
        painter.end()

    def showEvent(self,event):
        self.timer.start(24)
        self.setFocus()

    def hideEvent(self,event):
        self.timer.stop()

    def send(self,kind,event=None,key=0):
        if not self.ui.host:
            return
        x,y=(event.position().x(),event.position().y()) if event else (0.,0.)
        msg=self.Event(kind=kind,x=x,y=y,key=key,
                       modifiers=int(bool(QApplication.keyboardModifiers() & Qt.ShiftModifier)))
        self.ui.host_event(self.ui.host,ct.byref(msg))
        self.tick()

    def wheelEvent(self,e):
        msg=self.Event(kind=4,x=e.position().x(),y=e.position().y(),
                       dy=-e.angleDelta().y()/3,dx=-e.angleDelta().x()/3)
        self.ui.host_event(self.ui.host,ct.byref(msg))
        self.tick()

    def mouseMoveEvent(self,e):
        self.send(0,e)

    def mousePressEvent(self,e):
        if e.button()==Qt.LeftButton:
            self.send(0,e)
            self.send(1,e)

    def mouseReleaseEvent(self,e):
        if e.button()==Qt.LeftButton:
            self.send(2,e)

    def leaveEvent(self,e):
        self.send(3)

    def event(self,e):
        from PySide6.QtCore import QEvent
        if e.type() in (QEvent.KeyPress,QEvent.KeyRelease):
            keys={Qt.Key_Tab:1114113,Qt.Key_Backtab:1114113,Qt.Key_Return:1114112,
                  Qt.Key_Enter:1114112,Qt.Key_Space:32,Qt.Key_Escape:1114114}
            if e.key() in keys:
                self.send(5 if e.type()==QEvent.KeyPress else 6,key=keys[e.key()])
                return True
        return super().event(e)


class VekaUpdates(VekaPanel):
    view="Updates"
    dimensions=(460,456)

    def initial(self):
        return dict(startup=str(self.panel.auto.isChecked()).lower())

    def sync(self):
        d=self.panel
        release=d.release
        percent=max(0,d.bar.value())
        label=(f"Windows x64 · KotoLens-Update-{release.version}.exe · {release.size/1e6:.1f} Mo"
               if release else "")
        self.ui.model(dict(installed=f"KotoLens {VERSION}   ·   Windows x64",
            message=d.message.text(),checking=bool(d.task and not release),
            downloading=bool(d.task and release),percent=f"{percent} %",fraction=percent/100.,
            available=bool(release),fileLabel=label,cancel=d.cancel.text(),
            aborting=d.aborting,ready=not d.task,action=d.primary.text()))

    def dispatch(self,action):
        d=self.panel
        if not self.ui.host or not d.isVisible():
            return
        control={'autoCheck':d.auto,'advance':d.primary,'dismiss':d.cancel,'notes':d.notes}.get(action)
        if control and control.isEnabled():
            control.click()
        self.tick()

    def event(self,e):
        from PySide6.QtCore import QEvent
        if e.type()==QEvent.KeyPress and e.key()==Qt.Key_Escape:
            self.panel.reject()
            return True
        return super().event(e)


class VekaHistory(VekaUpdates):
    view="History"
    dimensions=(510,520)

    def initial(self):
        return {}

    def sync(self):
        self.ui.model(self.panel.fields())

    def dispatch(self,action):
        if self.ui.host and self.panel.isVisible():
            self.panel.perform(action)
            self.tick()


class History(QDialog):
    def __init__(self,panel):
        super().__init__(panel)
        self.setWindowTitle("KotoLens · Historique")
        self.setModal(True)
        self.entries=[]
        self.index=0
        self.veka=None
        self.hint="50 derniers dialogues · Effacés à la fermeture de KotoLens"
        self.outer=QVBoxLayout(self)
        self.outer.setContentsMargins(0,0,0,0)
        self.controls=QWidget()
        self.outer.addWidget(self.controls)
        layout=QVBoxLayout(self.controls)
        self.text=QPlainTextEdit()
        self.text.setReadOnly(True)
        layout.addWidget(self.text)
        self.buttons={}
        for pair in [(('older','Précédent'),('newer','Suivant')),
                     (('copyOriginal','Copier l’original'),('copyResult','Copier la traduction')),
                     (('erase','Effacer'),('dismiss','Fermer'))]:
            line=QHBoxLayout()
            for key,label in pair:
                button=QPushButton(label)
                button.clicked.connect(lambda _,k=key:self.perform(k))
                line.addWidget(button)
                self.buttons[key]=button
            layout.addLayout(line)
        self.setFixedSize(510,520)

    def add(self,item):
        if not self.entries or item!=self.entries[-1]:
            self.entries.append(item)
            del self.entries[:-50]

    def fields(self):
        n=len(self.entries)
        a,b,raw,result=self.entries[self.index] if n else ('','','Aucun dialogue pour le moment.','')
        return dict(position=f"{self.index+1} / {n}" if n else "",hint=self.hint,
            source=langs.NAMES.get(a,''),target=langs.NAMES.get(b,''),original=raw,result=result,
            first=self.index==0,last=self.index>=n-1,empty=not n)

    def present(self):
        if self.parent().live:
            return
        self.hint="50 derniers dialogues · Effacés à la fermeture de KotoLens"
        self.index=max(0,len(self.entries)-1)
        if self.parent().veka and not self.veka:
            try:
                self.veka=VekaHistory(self)
            except (RuntimeError, ValueError, OSError, AttributeError):
                self.veka=None
            if self.veka:
                self.controls.hide()
                self.outer.addWidget(self.veka)
                self.veka.failed.connect(self.fallback,Qt.QueuedConnection)
                QApplication.instance().aboutToQuit.connect(self.veka.ui.close)
                self.veka.show()
        self.open()
        self.refresh()

    def fallback(self):
        if self.veka:
            self.veka.hide()
            self.veka.ui.close()
            self.veka=None
            self.controls.show()
            self.refresh()

    def refresh(self):
        if self.veka:
            self.veka.tick()
            return
        f=self.fields()
        self.text.setPlainText('\n\n'.join(f[k] for k in ('position','source','original','target','result','hint')))
        for key,flag in [('older','first'),('newer','last'),('copyOriginal','empty'),('copyResult','empty'),('erase','empty')]:
            self.buttons[key].setDisabled(f[flag])

    def perform(self,action):
        if action=='dismiss':
            self.reject()
            return
        if not self.entries:
            return
        self.hint="50 derniers dialogues · Effacés à la fermeture de KotoLens"
        if action=='older':
            self.index=max(0,self.index-1)
        elif action=='newer':
            self.index=min(len(self.entries)-1,self.index+1)
        elif action in ('copyOriginal','copyResult'):
            QApplication.clipboard().setText(self.entries[self.index][2 if action=='copyOriginal' else 3])
            self.hint='Original copié' if action=='copyOriginal' else 'Traduction copiée'
        elif action=='erase':
            self.entries.clear()
            self.parent().layer.rows=[]
            self.index=0
            self.parent().session=Session()
            self.hint='Historique et caches effacés'
        self.refresh()


class Panel(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f'KotoLens {VERSION}')
        self.setFixedWidth(410)
        self.zone=None
        self.exclusions=[]
        self.live=None
        self.session=Session()
        self.layer=Layer()
        self.selector=Selection()
        self.selector.selected.connect(self.chosen)
        self.selector.cancelled.connect(self.restore)
        self.layer.hidden_text=False
        self.closing=False
        self.setStyleSheet("""
            QWidget {background:#f5f7fb;color:#17233a;font: 14px 'Segoe UI';}
            QLabel#title {font: bold 28px 'Segoe UI';}
            QLabel#hint {color:#50627a;font-size:13px;}
            QComboBox,QPushButton {background:white;border:1px solid #d5dfea;border-radius:8px;padding:10px;}
            QPushButton:hover,QComboBox:hover {border-color:#14766c;}
            QPushButton#main {background:#086a60;color:white;font-weight:600;padding:13px;}
            QPushButton#main:hover {background:#07564d;}
            QPushButton:disabled,QComboBox:disabled {color:#8190a3;}
            QCheckBox {padding:4px 0;}
        """)
        layout=QVBoxLayout(self)
        layout.setContentsMargins(25,23,25,24)
        layout.setSpacing(13)
        title=QLabel('KotoLens')
        title.setObjectName('title')
        layout.addWidget(title)
        self.status=QLabel('Local   •   Prêt à sélectionner une zone')
        self.status.setStyleSheet('color:#086a60')
        layout.addWidget(self.status)
        self.preferences=QSettings("KotoLens","KotoLens")
        self.source,self.lang=QComboBox(),QComboBox()
        for control,key,default in [(self.source,'Source','ja'),(self.lang,'Traduction','en')]:
            for code,label in langs.NAMES.items():
                control.addItem(key+'   ·   '+label,code)
            value=self.preferences.value(key,default)
            control.setCurrentIndex(control.findData(value if value in langs.NAMES else default))
        self.source.currentIndexChanged.connect(self.remember)
        self.lang.currentIndexChanged.connect(self.remember)
        self.swap=QPushButton("Inverser les langues")
        self.swap.clicked.connect(self.reverse)
        layout.addWidget(self.source)
        self.motor=QComboBox()
        self.motor.addItems(['Auto   ·   FuguMT ou Argos','Argos   ·   Rapide','Ollama   ·   Qwen 2.5 3B'])
        layout.addSpacing(4)
        layout.addWidget(self.lang)
        layout.addWidget(self.swap)
        layout.addWidget(self.motor)
        self.compact=QCheckBox('Affichage discret · Sans fond rectangulaire')
        self.compact.setChecked(True)
        layout.addWidget(self.compact)
        self.group=QCheckBox('Relier les phrases sur plusieurs lignes')
        self.group.setChecked(True)
        self.rpg=QCheckBox('RPG Maker · Protéger les portraits et les choix')
        self.rpg.toggled.connect(self.change_mode)
        layout.addWidget(self.rpg)
        layout.addWidget(self.group)
        self.pick=QPushButton('Sélectionner la zone     Alt + S')
        self.pick.clicked.connect(self.select)
        layout.addWidget(self.pick)
        self.go=QPushButton('Démarrer     Alt + T')
        self.go.setObjectName('main')
        self.go.clicked.connect(self.toggle)
        layout.addWidget(self.go)
        hint=QLabel('Alt + H   Afficher ou masquer la traduction')
        hint.setObjectName('hint')
        layout.addWidget(hint)
        self.history=History(self)
        self.history_button=QPushButton("Historique")
        self.history_button.clicked.connect(self.history.present)
        layout.addWidget(self.history_button)
        self.update_button=QPushButton("Mises à jour")
        layout.addWidget(self.update_button)
        self.updates=Updates(self)
        self.update_button.clicked.connect(self.updates.present)
        self.veka=None
        if sys.platform=='win32':
            try:
                self.veka=VekaPanel(self)
            except (ImportError,RuntimeError,OSError,ValueError,AttributeError):
                if sys.stderr:
                    import traceback
                    traceback.print_exc()
                self.setWindowTitle(f'KotoLens {VERSION} · Interface de secours')
                return
            self.veka.failed.connect(self.fallback,Qt.QueuedConnection)
            self.setFixedSize(self.veka.size())
            for i in range(layout.count()):
                widget=layout.itemAt(i).widget()
                if widget:
                    widget.hide()
            self.veka.move(0,0)
            self.veka.show()
            self.updates.use_veka(VekaUpdates)
            QApplication.instance().aboutToQuit.connect(self.veka.ui.close)

    def fallback(self):
        if not self.veka:
            return
        self.veka.hide()
        self.veka.ui.close()
        self.veka=None
        self.setWindowTitle(f'KotoLens {VERSION} · Interface de secours')
        self.setMinimumHeight(0)
        self.setMaximumHeight(16777215)
        for i in range(self.layout().count()):
            widget=self.layout().itemAt(i).widget()
            if widget:
                widget.show()
        self.adjustSize()

    def change_mode(self, enabled):
        self.zone=None
        self.exclusions=[]
        self.pick.setText('Sélectionner la zone     Alt + S')
        self.group.setEnabled(not enabled)

    def restore(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def select(self):
        if self.live or self.selector.isVisible() or self.updates.isVisible() or self.history.isVisible():
            return
        self.hide()
        s=self.selector
        s.reset(self.rpg.isChecked())
        s.setGeometry(QApplication.primaryScreen().geometry())
        s.show()
        s.activateWindow()

    def chosen(self,zone):
        self.zone=zone
        origin=self.selector.box.topLeft()
        self.exclusions=[r.translated(-origin.x(),-origin.y()) for r in self.selector.exclusions]
        self.pick.setText(f'Zone {zone.width()} × {zone.height()}    ·    Modifier    Alt + S')
        self.toggle()

    def hide_text(self):
        if self.live:
            self.layer.hidden_text=not self.layer.hidden_text
            self.layer.update()

    def toggle(self):
        if self.selector.isVisible() or self.updates.isVisible() or self.history.isVisible():
            return
        if self.live:
            self.live.requestInterruption()
            self.layer.hide()
            self.status.setText('Arrêt…')
            self.go.setEnabled(False)
            return
        if self.zone is None:
            self.select()
            return
        source,target=self.source.currentData(),self.lang.currentData()
        if source==target:
            self.restore()
            QMessageBox.information(self,'Langues','Choisis deux langues différentes.')
            return
        packs=langs.missing(source,target)
        if packs:
            self.restore()
            size=sum(langs.PACKS[k][1] for k in packs)/1e6
            prompt=f"{self.route_label()}\nTélécharger les modèles Argos manquants ({size:.1f} Mo) ? Ils resteront disponibles hors ligne."
            if QMessageBox.question(self,"Langues hors ligne",prompt)!=QMessageBox.Yes:
                return
        self.layer.hidden_text=False
        self.layer.rows=[]
        self.layer.rpg=self.rpg.isChecked()
        self.layer.exclusions=self.exclusions
        self.layer.setGeometry(self.zone)
        self.layer.show()
        try:
            area=self.layer.capture_area()
        except RuntimeError as err:
            self.layer.hide()
            self.restore()
            QMessageBox.warning(self,'Capture',str(err))
            return
        masks=physical_masks(self.exclusions,self.layer.ratio,area['width'],area['height'])
        self.live=Live(area,target=="fr",self.motor.currentIndex()==2,
                       self.group.isChecked(),self.motor.currentIndex()!=1,self.layer.rpg,masks,self.compact.isChecked(),source,target,packs,self.session)
        self.live.dialogue.connect(self.history.add)
        self.live.progress.connect(self.status.setText)
        self.live.prepared.connect(self.minimize_ready)
        self.live.output.connect(self.display)
        self.live.failed.connect(self.error)
        self.live.finished.connect(self.stopped)
        self.settings(False)
        self.status.setText('Chargement des modèles…')
        self.live.start()

    def minimize_ready(self):
        if self.live and not self.live.isInterruptionRequested():
            self.showMinimized()

    def reverse(self):
        a,b=self.source.currentIndex(),self.lang.currentIndex()
        self.source.setCurrentIndex(b)
        self.lang.setCurrentIndex(a)

    def remember(self):
        a,b=self.source.currentData(),self.lang.currentData()
        if a!=b:
            self.preferences.setValue('Source',a)
            self.preferences.setValue('Traduction',b)

    def route_label(self):
        a,b=self.source.currentData(),self.lang.currentData()
        if a==b:
            return 'Choisis deux langues différentes'
        via=' → Anglais' if 'en' not in (a,b) and self.motor.currentIndex()!=2 else ''
        name=('FuguMT' if a=='ja' else 'Argos','Argos','Ollama')[self.motor.currentIndex()]
        return f'{name}   ·   {langs.NAMES[a]}{via} → {langs.NAMES[b]}' 

    def settings(self,enabled):
        for widget in (self.source,self.swap,self.lang,self.motor,self.compact,self.rpg,self.pick,self.update_button,self.history_button):
            widget.setEnabled(enabled)
        self.group.setEnabled(enabled and not self.rpg.isChecked())
        self.go.setText('Démarrer     Alt + T' if enabled else 'Arrêter     Alt + T')

    def display(self,rows,state):
        if self.live and not self.live.isInterruptionRequested():
            self.layer.rows=rows
            self.layer.update()
            self.status.setText(state)

    def error(self,message):
        self.layer.hide()
        self.restore()
        QMessageBox.warning(self,'KotoLens',message)

    def stopped(self):
        self.layer.hide()
        self.live.deleteLater()
        self.live=None
        self.settings(True)
        self.go.setEnabled(True)
        self.status.setText('Local   •   En pause')
        if self.closing:
            self.close()
        else:
            self.restore()

    def closeEvent(self,event):
        if self.updates.task:
            self.closing=True
            self.updates.reject()
            event.ignore()
        elif self.live:
            self.closing=True
            self.toggle()
            event.ignore()
        else:
            QApplication.quit()


if __name__=='__main__':
    app=QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    panel=Panel()
    panel.show()
    keys=Keys(panel)
    app.installNativeEventFilter(keys)
    if len(keys.ids)!=3:
        QMessageBox.information(panel,'Raccourcis','Raccourci déjà utilisé : '+', '.join('Alt + '+k for i,k in enumerate('TSH',1) if i not in keys.ids))
    app.exec()
    for i in keys.ids:
        user.UnregisterHotKey(None,i)
