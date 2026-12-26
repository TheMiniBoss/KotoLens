import ctypes as ct
from ctypes import wintypes as wt
import sys
from updater import VERSION
from game_context import GameContext, glossary
import languages as langs
from PySide6.QtCore import QSettings
from engine import translator_for
from update_ui import Updates
import time
import math
import mss
from PySide6.QtCore import Qt, QRect, QThread, Signal, QTimer, QAbstractNativeEventFilter
from PySide6.QtGui import QPainter, QColor, QFont, QFontMetrics, QPen, QLinearGradient, QRegion, QImage
from PySide6.QtWidgets import QApplication,QWidget
import json
import random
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
        self.guide=None
        if sys.platform=="win32":
            from veka_ui import Veka
            self.guide=Veka(lambda action:None,"Guide")
            self.guide.model(dict(hint="Sélection"))
            self.guide.start()
            self.guide_image=QImage()
            QApplication.instance().aboutToQuit.connect(self.guide.close)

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
        if self.guide and (self.box.isValid() or not self.drag.isValid()):
            instruction=("Protège les portraits et les choix   ·   Entrée pour lancer   ·   Clic droit pour annuler"
                         if self.box.isValid() else "Encadre le dialogue à la souris   ·   Échap pour annuler")
            w=min(self.width(),620 if self.box.isValid() else 420)
            y=self.height()-54 if self.box.isValid() and self.box.top()<self.height()/2 else 12
            self.guide.model(dict(hint=instruction))
            frame=self.guide.draw(w,42,self.devicePixelRatioF())
            if frame:
                pixels,width,height=frame
                self.guide_image=QImage(pixels,width,height,width*4,QImage.Format_RGBA8888).copy()
            p.drawImage(QRect((self.width()-w)//2,y,w,42),self.guide_image)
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


def caption_area(zone,screen):
    """Prefer a strip just above the source. Never cover the selected area."""
    width=min(screen.width(),max(540,min(zone.width(),960)))
    left=max(screen.left(),min(zone.center().x()-width//2,screen.right()-width+1))
    above=zone.top()-screen.top()-6
    below=screen.bottom()-zone.bottom()-6
    height=min(150,max(above,below))
    if height<56:
        return None
    y=zone.top()-height-6 if above>=height else zone.bottom()+7
    return QRect(left,y,width,height)


def paint_caption(p,rect,rows):
    text='\n'.join(row[1] for row in rows)
    if not text:
        return
    area=rect.adjusted(14,7,-14,-7)
    flags=Qt.AlignCenter | Qt.TextWordWrap | Qt.TextWrapAnywhere
    font=QFont('Segoe UI')
    font.setWeight(QFont.DemiBold)
    for size in range(23,9,-1):
        font.setPixelSize(size)
        bounds=QFontMetrics(font).boundingRect(area,flags,text)
        if bounds.height()<=area.height() and bounds.width()<=area.width():
            break
    else:
        text="Texte trop long · Ctrl + Alt + C pour copier"
        bounds=QFontMetrics(font).boundingRect(area,flags,text)
    bounds.moveCenter(rect.center())
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(13,16,24,222))
    p.drawRoundedRect(bounds.adjusted(-11,-5,11,5),9,9)
    p.setFont(font)
    p.setPen(Qt.white)
    p.drawText(area,flags,text)


class Layer(QWidget):
    def __init__(self):
        super().__init__(None,FLAGS | Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.rows=[]
        self.captions=False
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
        if self.captions:
            if not self.hidden_text:
                paint_caption(p,self.rect(),self.rows)
            p.end()
            return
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
        changed=delta>60
        if np.count_nonzero(changed)>=max(8,delta.size*.045):
            continue
        # A single changed digit can occupy less than 1% of a long line.
        if r-x>4*(b-y) and changed.any():
            columns=np.count_nonzero(changed,axis=0)
            span=max(8,min(32,b-y))
            sums=np.cumsum(np.r_[0,columns])
            if np.any(sums[span:]-sums[:-span]>=max(18,span*(b-y)*.06)):
                continue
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
    output=Signal(list,str,int,object)
    failed=Signal(str)
    prepared=Signal()
    progress=Signal(str)

    def __init__(self,area,fr,llm,group,precise=True,rpg=False,masks=(),compact=True,source="ja",target=None,packs=(),session=None,context_mode="auto",notes="",captions=False,pace="direct"):
        super().__init__()
        # Odd generations are frozen. Ignore work queued before a freeze or resume.
        self.captions,self.pace=captions,pace
        self.reset_at=0
        self.generation=0
        self.context=(GameContext(source,target,context_mode,notes,llm)
                      if target and context_mode!='off' else None)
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
                reader,tr=(self.session or Session()).load(self.source,self.target,self.llm and not self.context,self.precise)
            else:
                reader,tr=Reader(self.source),Translator(self.fr,self.llm,self.precise)
            last=[]
            previous=None
            last_gray=last_frame=None
            window=None
            processed=0
            with mss.mss() as screen:
                while not self.isInterruptionRequested():
                    generation=self.generation
                    if generation%2:
                        self.msleep(30)
                        continue
                    if generation!=processed:
                        if self.context and processed<self.reset_at<=generation:
                            self.context.reset()
                        previous=last_gray=None
                        last=[]
                        processed=generation
                    start=time.perf_counter()
                    if self.context and sys.platform=="win32":
                        active=user.GetForegroundWindow()
                        if active!=window:
                            self.context.reset()
                            window,previous=active,None
                    frame=np.ascontiguousarray(np.asarray(screen.grab(self.area))[:,:,:3])
                    for l,t,r,b in self.masks:
                        frame[t:b,l:r]=0
                    gray=cv2.cvtColor(frame,cv2.COLOR_BGR2GRAY)
                    small=cv2.resize(gray,(max(1,gray.shape[1]//3),max(1,gray.shape[0]//3)),interpolation=cv2.INTER_AREA)
                    if previous is not None and np.count_nonzero(cv2.absdiff(small,previous)>18)<max(3,small.size*.00035):
                        self.msleep(90 if self.pace=="eco" else 22)
                        continue
                    previous=small
                    if last and (self.target or self.rpg):
                        valid=current_rows(last,last_gray,gray)
                        if len(valid)!=len(last):
                            last=valid
                            self.output.emit(last,'Dialogue en cours…',generation,None)
                    lines=reader.read(frame)
                    if self.rpg:
                        lines=safe_lines(lines,self.masks)
                    elif self.group:
                        lines=paragraphs(lines,self.source)
                    if lines and (self.pace=="stable" or self.llm):
                        # Skip a stale inference before sending a prompt or decoding.
                        if self.pace=="stable":
                            self.msleep(max(0,85-round((time.perf_counter()-start)*1000)))
                        check=cv2.cvtColor(np.asarray(screen.grab(self.area)),cv2.COLOR_BGRA2GRAY)
                        candidates=[(line[:4],) for line in lines]
                        if len(current_rows(candidates,gray,check))!=len(lines):
                            previous=None
                            continue
                    if generation!=self.generation or self.isInterruptionRequested():
                        continue
                    rows=[]
                    originals={}
                    texts=[line[-1] for line in lines]
                    if self.context:
                        translations=self.context.translate(texts,tr)
                    else:
                        translations=tr.many(texts) if len(texts)>1 else [tr.cached(t) for t in texts]
                    for (x,y,r,b,source),text in zip(lines, translations):
                        if self.isInterruptionRequested():
                            return
                        if text:
                            if self.captions:
                                coords=(x,y,r,b)
                                originals[coords]=source
                                rows.append((coords,text,None,None))
                                continue
                            if self.compact:
                                x,y,r,b=ink_bounds((x,y,r,b),lines,frame.shape[1],frame.shape[0],self.masks)
                            coords=(x,y,r,b)
                            originals[coords]=source
                            stable=next((old for old in last if old[1]==text and
                                         max(abs(a-c) for a,c in zip(old[0],coords))<=3),None)
                            crop=frame[y:b,x:r]
                            if (stable and stable[0]==coords and last_gray is not None
                                    and np.array_equal(last_frame[y:b,x:r],crop)):
                                rows.append(stable)
                                continue
                            bg,fg=palette(crop)
                            if self.compact:
                                patch=glyph_patch(crop,bg,fg)
                                if patch is not None:
                                    rows.append((coords,text,patch,fg))
                            elif stable and not self.rpg and max(abs(a-c) for a,c in zip(stable[2][1],bg))<=12:
                                rows.append(stable)
                            else:
                                rows.append((coords,text,background(crop,bg),fg))
                    if generation!=self.generation:
                        continue
                    if rows and (self.rpg or (self.target and time.perf_counter()-start>.055)):
                        # Translation may finish after a menu opened. Check again
                        # against the game before drawing anything over it.
                        latest=cv2.cvtColor(np.asarray(screen.grab(self.area)),cv2.COLOR_BGRA2GRAY)
                        valid=current_rows(rows,gray,latest)
                        if len(valid)!=len(rows):
                            previous=None
                        rows=valid
                    if generation!=self.generation:
                        continue
                    if self.context:
                        if sys.platform=="win32" and user.GetForegroundWindow()!=window:
                            self.context.reset()
                            previous=None
                            rows=[]
                        else:
                            self.context.commit([originals[r[0]] for r in rows],[r[1] for r in rows])
                    entry=None
                    if rows:
                        last_gray,last_frame=gray,frame
                        entry=(self.source,self.target or ('fr' if self.fr else 'en'),
                            '\n'.join(originals[row[0]] for row in rows),
                            '\n'.join(row[1] for row in rows))
                    last=rows
                    elapsed=round((time.perf_counter()-start)*1000)
                    name='Ollama' if (self.context.llm if self.context else tr.llm) else ('FuguMT' if tr.direct else 'Argos')
                    state=f'{name}   ·   {elapsed} ms' if rows else 'En attente de texte · '+langs.NAMES[self.source]
                    self.output.emit(rows,state,generation,entry)
                    self.msleep(max(1,(150 if self.pace=="eco" else 38)-elapsed))
        except Exception as exc:
            self.failed.emit(str(exc))


class Keys(QAbstractNativeEventFilter):
    def __init__(self,panel):
        super().__init__()
        self.actions={1:panel.toggle,2:panel.select,3:panel.hide_text}
        self.ids=[i for i,k in enumerate('TSH',1) if user.RegisterHotKey(None,i,0x4001,ord(k))]
        self.play={4:panel.freeze,5:panel.copy_live,6:panel.bookmark_live,7:panel.refresh_text}
        self.actions.update(self.play)
        panel.keys=self

    def hint(self):
        labels=[f"{key} · {label}" for i,(key,label) in enumerate(zip("FCB",("Figer","Copier","Favori")),4)
                if i in self.ids]
        return "Ctrl + Alt    "+"     ".join(labels) if labels else "Raccourcis de jeu indisponibles"

    def enable_play(self,enabled):
        for i,k in enumerate('FCBR',4):
            if enabled and i not in self.ids and user.RegisterHotKey(None,i,0x4003,ord(k)):
                self.ids.append(i)
            elif not enabled and i in self.ids:
                user.UnregisterHotKey(None,i)
                self.ids.remove(i)

    def nativeEventFilter(self,kind,message):
        if bytes(kind).startswith(b'windows'):
            msg=wt.MSG.from_address(int(message))
            if msg.message==0x312 and msg.wParam in self.ids:
                self.actions[msg.wParam]()
                return True,0
        return False,0


class VekaPanel(QWidget):
    action=Signal(str)
    sizes={"Review":(384,378),"Context":(384,444),"KotoLens":(384,260),"History":(384,448),"Options":(384,426),
           "Updates":(384,394),"Notice":(384,242)}

    def __init__(self,panel,view):
        super().__init__(panel)
        from veka_ui import Veka,Event
        self.Event=Event
        self.panel=panel
        self.timer=QTimer(self)
        self.action.connect(self.dispatch,Qt.QueuedConnection)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.ui=Veka(self.action.emit,view,panel.initial(view))
        self.picture=QImage()
        self.timer.timeout.connect(self.tick)
        try:
            self.sync()
            self.ui.start()
            self.setFixedSize(*self.sizes[view])
            self.render_frame()
            if self.picture.isNull():
                raise RuntimeError('Empty Veka surface')
        except Exception:
            self.ui.close()
            raise

    def sync(self):
        self.ui.model(self.panel.fields())

    def dispatch(self,action):
        if self.ui.host and self.panel.veka is self and not self.panel.selector.isVisible():
            self.panel.dispatch(action)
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
            self.timer.stop()
            raise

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
        if e.type()==QEvent.KeyPress:
            if e.key()==Qt.Key_Escape and self.panel.page!='KotoLens':
                self.dispatch('dismiss')
                return True
            if self.panel.page=='Review' and e.key() in (Qt.Key_Space,Qt.Key_Left,Qt.Key_Right):
                if not e.isAutoRepeat():
                    action={Qt.Key_Space:'nextRound' if self.panel.review.done else 'revealCard',
                            Qt.Key_Left:'again',Qt.Key_Right:'learned'}[e.key()]
                    self.dispatch(action)
                return True
            if self.panel.page=='History' and e.key() in (Qt.Key_Left,Qt.Key_Right):
                self.dispatch('older' if e.key()==Qt.Key_Left else 'newer')
                return True
            if e.key()==Qt.Key_Comma and e.modifiers() & Qt.ControlModifier and self.panel.page=='KotoLens':
                self.dispatch('options')
                return True
        if e.type() in (QEvent.KeyPress,QEvent.KeyRelease):
            keys={Qt.Key_Tab:1114113,Qt.Key_Backtab:1114113,Qt.Key_Return:1114112,
                  Qt.Key_Enter:1114112,Qt.Key_Space:32,Qt.Key_Escape:1114114}
            if e.key() in keys:
                self.send(5 if e.type()==QEvent.KeyPress else 6,key=keys[e.key()])
                return True
        return super().event(e)


class Review:
    """One shuffled round. Retry only cards marked for review."""
    def __init__(self,items):
        self.reverse=False
        self.all_cards=list(items)
        self.start(items)

    def start(self,items):
        self.cards=list(items)
        random.shuffle(self.cards)
        self.retry=[]
        self.index=0
        self.revealed=False

    @property
    def done(self):
        return self.index>=len(self.cards)

    def perform(self,action):
        if self.done:
            if action=='nextRound':
                self.start(self.retry or self.all_cards)
            return
        if not self.revealed:
            if action=='flipDirection':
                self.reverse=not self.reverse
            elif action=='revealCard':
                self.revealed=True
        elif action in ('again','learned'):
            if action=='again':
                self.retry.append(self.cards[self.index])
            self.index+=1
            self.revealed=False

    def fields(self):
        n=len(self.cards)
        count=len(self.retry)
        a,b,raw,result=self.cards[self.index] if not self.done else ('','','','')
        if self.reverse:
            a,b,raw,result=b,a,result,raw
        hint='Espace pour révéler'
        if self.done:
            hint='Espace pour continuer'
        elif self.revealed:
            hint='Gauche : à revoir · Droite : acquis'
        return dict(done=self.done,revealed=self.revealed,
                    position=f'{min(self.index+1,n)} / {n}',progress=self.index/max(1,n),
                    frontLabel=langs.NAMES.get(a,''),front=raw,
                    backLabel=langs.NAMES.get(b,''),back=result if self.revealed else '',
                    summary=f'{n-count} / {n} acquis',
                    message=f'À revoir : {count}' if count else 'Toutes les cartes de cette série sont acquises.',
                    restart='Revoir les cartes restantes' if count else 'Recommencer avec tous les favoris',
                    hint=hint)


class History:
    def __init__(self,panel):
        self.panel=panel
        self.entries=[]
        self.favorites=[]
        self.keep=panel.preferences.contains("library/favorites")
        if self.keep:
            try:
                saved=json.loads(panel.preferences.value("library/favorites","[]",type=str))
                if isinstance(saved,list):
                    for row in saved[:100]:
                        if (isinstance(row,list) and len(row)==4 and
                                all(isinstance(s,str) and s and chr(0) not in s for s in row)
                                and row[0] in langs.NAMES and row[1] in langs.NAMES
                                and tuple(row) not in self.favorites):
                            self.favorites.append(tuple(row))
            except (ValueError,TypeError):
                self.keep=False
        self.filtered=False
        self.index=0
        self.hint=""
        self.confirm=False

    @property
    def items(self):
        return self.favorites if self.filtered else self.entries

    def present(self):
        self.filtered=False
        self.rewind()
        self.panel.navigate("History")

    def rewind(self):
        self.confirm=False
        self.index=max(0,len(self.items)-1)
        self.hint=self.description()

    def description(self):
        if self.filtered:
            return "Favoris sur ce PC · 100 maximum" if self.keep else "Favoris de la session · 100 maximum"
        return "50 derniers dialogues · En mémoire" if self.panel.record else "Historique désactivé dans Réglages"

    def add(self,item):
        if self.panel.record and (not self.entries or item!=self.entries[-1]):
            self.entries.append(item)
            del self.entries[:-50]

    def save(self):
        prefs=self.panel.preferences
        if self.keep:
            prefs.setValue("library/favorites",json.dumps(self.favorites,ensure_ascii=False))
        else:
            prefs.remove("library/favorites")
        prefs.sync()
        return prefs.status()==QSettings.NoError

    def bookmark(self,item):
        if item in self.favorites:
            return "Déjà en favori"
        if len(self.favorites)>=100:
            return "100 favoris · Retire une entrée"
        self.favorites.append(item)
        if self.keep and not self.save():
            return "Favori en mémoire · Écriture impossible"
        return "Favori ajouté"

    def fields(self):
        n=len(self.items)
        item=self.items[self.index] if n else None
        empty="Aucun favori pour le moment." if self.filtered else "Aucun dialogue pour le moment."
        a,b,raw,result=item or ('','',empty,'')
        return dict(position=f"{self.index+1} / {n}" if n else "",hint=self.hint,
            source=langs.NAMES.get(a,''),target=langs.NAMES.get(b,''),original=raw,result=result,
            bookmarkLabel="Retirer" if item in self.favorites else "Épingler",
            filterLabel=f"Favoris ({len(self.favorites)})",
            eraseLabel="Confirmer" if self.confirm else "Effacer",
            first=self.index==0,last=self.index>=n-1,empty=not n)

    def perform(self,action):
        if action=='dismiss':
            self.panel.navigate('KotoLens')
            return
        if action=='filterFavorites':
            self.filtered=not self.filtered
            self.rewind()
            return
        if action=='keepFavorites' and self.filtered:
            self.confirm=False
            self.keep=not self.keep
            self.hint=self.description() if self.save() else "Écriture impossible sur ce PC"
            return
        if not self.items:
            return
        if action!='erase':
            self.confirm=False
        self.hint=self.description()
        item=self.items[self.index]
        if action=='review' and self.filtered:
            self.panel.review=Review(self.favorites)
            self.panel.navigate('Review')
        elif action=='older':
            self.index=max(0,self.index-1)
        elif action=='newer':
            self.index=min(len(self.items)-1,self.index+1)
        elif action in ('copyOriginal','copyResult'):
            QApplication.clipboard().setText(item[2 if action=='copyOriginal' else 3])
            self.hint='Original copié' if action=='copyOriginal' else 'Traduction copiée'
        elif action=='copyList':
            blocks=[f"[{langs.NAMES[a]} → {langs.NAMES[b]}]\n{raw}\n{result}"
                    for a,b,raw,result in self.items]
            QApplication.clipboard().setText('\n\n'.join(blocks))
            self.hint='Liste bilingue copiée'
        elif action=='pin':
            if item in self.favorites:
                self.favorites.remove(item)
                self.index=min(self.index,max(0,len(self.items)-1))
                self.hint="Favori retiré"
                if self.keep and not self.save():
                    self.hint="Écriture impossible sur ce PC"
            else:
                self.hint=self.bookmark(item)
        elif action=='erase':
            if not self.confirm:
                self.confirm=True
                self.hint="Effacer tous les favoris ?" if self.filtered else "Effacer l’historique ? Favoris conservés."
                return
            self.items.clear()
            self.rewind()
            if self.filtered:
                self.hint="Favoris effacés"
                if self.keep and not self.save():
                    self.hint="Écriture impossible sur ce PC"
            else:
                self.panel.layer.rows=[]
                self.panel.session=Session()
                self.hint='Historique et caches effacés'


SLOTS=('one','two','three')
MOTORS=('auto','argos','ollama')


class Panel(QWidget):
    def __init__(self,preferences=None):
        super().__init__()
        self.setWindowTitle(f'KotoLens {VERSION}')
        self.live=self.veka=None
        self.current=self.keys=None
        self.feedback=""
        self.feedback_timer=QTimer(self)
        self.feedback_timer.setSingleShot(True)
        self.feedback_timer.timeout.connect(self.clear_feedback)
        self.closing=self.stopping=False
        self.session=Session()
        self.layer=Layer()
        self.selector=Selection()
        self.selector.selected.connect(self.chosen)
        self.selector.cancelled.connect(self.restore)
        self.status='Prêt'
        self.update_label='Mises à jour'
        self.page='KotoLens'
        self.preferences=preferences or QSettings("KotoLens","KotoLens")
        def read(key,allowed,default):
            value=self.preferences.value(key,default)
            return value if value in allowed else default
        self.source=read('Source',langs.NAMES,'ja')
        self.lang=read('Traduction',langs.NAMES,'en')
        self.pace=read('pace',('direct','stable','eco'),'direct')
        self.captions=self.preferences.value('captions',False,type=bool)
        self.motor=read('motor',MOTORS,'auto')
        self.context_mode=read('context_mode',('auto','rpg','off'),'auto')
        self.notes={}
        self.review=None
        for key in self.preferences.allKeys():
            parts=key.split('/')
            if (len(parts)==4 and parts[0]=='lexicon' and parts[1] in SLOTS
                    and parts[2] in langs.NAMES and parts[3] in langs.NAMES):
                value=self.preferences.value(key,'',type=str)
                if value and len(value)<=600 and chr(0) not in value:
                    self.notes[tuple(parts[1:])]=value
        self.slot=read('slot',SLOTS,'one')
        for key in ('persist','record','compact','group','rpg'):
            setattr(self,key,self.preferences.value(key,key in ('compact','group','record'),type=bool))
        self.zones={}
        self.load_zones()
        self.apply_slot()
        self.history=History(self)
        self.updates=Updates(self)
        self.navigate('KotoLens')
        QApplication.instance().aboutToQuit.connect(self.release_view)

    def screen_key(self):
        screen=QApplication.primaryScreen()
        return [*screen.geometry().getRect(),screen.devicePixelRatio()]

    def load_zones(self):
        if not self.persist:
            return
        try:
            data=json.loads(self.preferences.value('zones','{}',type=str))
            if data['screen']!=self.screen_key():
                return
            for key,entry in data['slots'].items():
                if key not in SLOTS or type(entry['rpg'])!=bool:
                    continue
                zone=QRect(*entry['box'])
                bounds=QRect(0,0,zone.width(),zone.height())
                masks=[QRect(*r) for r in entry['masks']]
                if (zone.width()>=60 and zone.height()>=24 and
                        QApplication.primaryScreen().geometry().contains(zone) and
                        all(r.isValid() and bounds.contains(r) for r in masks)):
                    self.zones[key]=(zone,masks,entry['rpg'],data['screen'])
        except (ValueError,TypeError,KeyError,AttributeError,OverflowError):
            self.zones.clear()

    def save_zones(self):
        if not self.persist:
            self.preferences.remove('zones')
            return
        screen=self.screen_key()
        slots={key:dict(box=z.getRect(),masks=[r.getRect() for r in masks],rpg=rpg)
               for key,(z,masks,rpg,display) in self.zones.items() if display==screen}
        self.preferences.setValue('zones',json.dumps(dict(screen=screen,slots=slots)))

    def apply_slot(self):
        self.zone=None
        self.exclusions=[]
        if self.slot in self.zones:
            zone,masks,rpg,screen=self.zones[self.slot]
            if screen==self.screen_key():
                self.zone,self.exclusions,self.rpg=zone,masks,rpg
            else:
                self.zones.pop(self.slot)
                self.status="Écran modifié"

    def notes_key(self):
        return self.slot,self.source,self.lang

    def lexicon_key(self):
        return 'lexicon/'+'/'.join(self.notes_key())

    def initial(self,page):
        if page=='History':
            return dict(favorites=str(self.history.filtered).lower(),keep=str(self.history.keep).lower())
        if page=='Context':
            return dict(mode=self.context_mode,keep=str(self.draft_keep).lower())
        if page=='KotoLens':
            return dict(src=self.source,dst=self.lang,slot=self.slot)
        if page=='Updates':
            return dict(startup=str(self.updates.auto).lower())
        if page=='Options':
            return dict(motor=self.motor,pace=self.pace,mask='sub' if self.captions else 'ink' if self.compact else 'box',
                        rpg=str(self.rpg).lower(),joined=str(self.group).lower(),
                        persist=str(self.persist).lower(),record=str(self.record).lower())
        return {}

    def fields(self):
        if self.page=='Review':
            return self.review.fields()
        if self.page=='Context':
            return dict(place=f"Zone {SLOTS.index(self.slot)+1} · {langs.NAMES[self.source]} → {langs.NAMES[self.lang]}",
                        hint=self.notes_hint,preview=self.draft or "Exemple\nリナ = Lina\nLina est une magicienne.",
                        empty=not self.draft,
                        count=f"{len(glossary(self.draft))} terme(s) · {len(self.draft)}/600")
        if self.page=='History':
            return self.history.fields()
        if self.page=='Updates':
            return self.updates.fields()
        if self.page=='Notice':
            return self.notice
        if self.page=='Options':
            return dict(versionLabel='v'+VERSION,routeLabel=self.route_label(),lockJoin=self.rpg,
                        contextLabel={'auto':'Auto','rpg':'RPG','off':'Non'}[self.context_mode],
                        forget=f'Oublier la zone {SLOTS.index(self.slot)+1}',noZone=self.slot not in self.zones)
        from veka_ui import fields
        zone=f'{self.zone.width()} × {self.zone.height()}' if self.zone else 'À définir'
        if self.rpg and self.zone:
            zone=f'RPG · {len(self.exclusions)} masque' + ('s' if len(self.exclusions)!=1 else '')
        frozen=bool(self.live and self.live.generation%2)
        status=self.feedback or ('Traduction figée' if frozen and not self.stopping else self.status)
        return fields(status,zone,bool(self.live),self.stopping,self.update_label,
                      bool(self.zone),self.layer.hidden_text,self.rpg,frozen,
                      bool(self.current and not self.stopping),self.current in self.history.favorites,
                      self.keys.hint() if self.keys and self.live else "Ctrl + Alt    F · Figer     C · Copier     B · Favori")

    def release_view(self):
        if self.veka:
            self.veka.timer.stop()
            self.veka.hide()
            self.veka.ui.close()
            self.veka.deleteLater()
            self.veka=None

    def navigate(self,page):
        self.release_view()
        self.page=page
        if sys.platform!='win32':
            return
        self.veka=VekaPanel(self,page)
        self.setFixedSize(self.veka.size())
        self.veka.show()
        self.veka.setFocus()
        area=self.screen().availableGeometry()
        if self.isVisible() and self.frameGeometry().bottom()>area.bottom():
            self.move(self.x(),max(area.top(),self.y()+area.bottom()-self.frameGeometry().bottom()))

    def inform(self,title,message,confirm=False):
        self.notice=dict(title=title,message=message,confirm=confirm,action='Télécharger' if confirm else 'Fermer')
        self.navigate('Notice')

    def dispatch(self,action):
        if self.page=='Review':
            if action=='dismiss':
                self.review=None
                self.navigate('History')
            else:
                self.review.perform(action)
            return
        if self.page=='Context':
            if action in ('contextMode:auto','contextMode:rpg','contextMode:off'):
                self.draft_mode=action.split(':')[1]
            elif action=='keepNotes':
                self.draft_keep=not self.draft_keep
                self.notes_hint="Sur ce PC après application." if self.draft_keep else "Session uniquement après application."
            elif action=='pasteNotes':
                value=QApplication.clipboard().text().strip()
                if not value or len(value)>600 or chr(0) in value:
                    self.notes_hint="Colle entre 1 et 600 caractères."
                else:
                    self.draft=value.replace('\r\n','\n')
                    self.notes_hint="Vérifie le texte avant de l’appliquer."
            elif action=='clearNotes':
                self.draft=''
                self.notes_hint="Applique pour effacer les notes de cette zone."
            elif action in ('applyContext','dismiss'):
                if action=='applyContext':
                    if self.draft and self.draft_keep:
                        self.preferences.setValue(self.lexicon_key(),self.draft)
                    else:
                        self.preferences.remove(self.lexicon_key())
                    self.preferences.sync()
                    if self.preferences.status()!=QSettings.NoError:
                        self.notes_hint="Écriture impossible. Vérifie les paramètres Windows."
                        return
                    self.context_mode=self.draft_mode
                    self.preferences.setValue('context_mode',self.context_mode)
                    if self.draft:
                        self.notes[self.notes_key()]=self.draft
                    else:
                        self.notes.pop(self.notes_key(),None)
                self.draft=''
                self.navigate('Options')
            return
        if self.page=='History':
            self.history.perform(action)
            return
        if self.page=='Updates':
            self.updates.dispatch(action)
            return
        if action=='dismiss':
            self.navigate('KotoLens')
            return
        if self.page=='Notice':
            if action=='accept':
                accepted=self.notice['confirm']
                self.navigate('KotoLens')
                if accepted:
                    self.toggle(approved=True)
            return
        if action=='runLive' and not self.stopping:
            self.toggle()
        elif action=='freeze':
            self.freeze()
        elif action=='copyLive':
            self.copy_live()
        elif action=='bookmarkLive':
            self.bookmark_live()
        elif action=='visibility':
            self.hide_text()
        elif not self.live:
            if action=='showHistory':
                self.history.present()
            elif action=='checkUpdates':
                self.updates.present()
            elif action=='options':
                self.navigate('Options')
            elif action=='editContext':
                self.draft=self.notes.get(self.notes_key(),'')
                self.draft_mode=self.context_mode
                self.draft_keep=self.preferences.contains(self.lexicon_key())
                self.notes_hint="Notes conservées sur ce PC." if self.draft_keep else "Notes en mémoire pour cette session."
                self.navigate("Context")
            elif action=='selectArea':
                self.select()
            elif action=='forget':
                self.zones.pop(self.slot,None)
                self.apply_slot()
                self.save_zones()
            elif ':' in action:
                key,value=action.split(':',1)
                if key in ('source','language') and value in langs.NAMES:
                    setattr(self,'source' if key=='source' else 'lang',value)
                    if self.source!=self.lang:
                        self.preferences.setValue('Source',self.source)
                        self.preferences.setValue('Traduction',self.lang)
                        self.status='Prêt'
                    else:
                        self.status='Langues identiques'
                elif key=='profile' and value in SLOTS:
                    self.slot=value
                    self.preferences.setValue('slot',value)
                    self.status='Prêt'
                    self.apply_slot()
                elif key=='engine' and value in MOTORS:
                    self.motor=value
                    self.preferences.setValue('motor',value)
                elif key=='speed' and value in ('direct','stable','eco'):
                    self.pace=value
                    self.preferences.setValue('pace',value)
                elif key=='ink' and value in ('ink','box','sub'):
                    self.captions=value=='sub'
                    self.preferences.setValue('captions',self.captions)
                    self.compact=value=='ink'
                    self.preferences.setValue('compact',self.compact)
            elif action in ('protect','joinLines','saveZones','logHistory'):
                key={'protect':'rpg','joinLines':'group','saveZones':'persist','logHistory':'record'}[action]
                if key=='group' and self.rpg:
                    return
                setattr(self,key,not getattr(self,key))
                self.preferences.setValue(key,getattr(self,key))
                if key=='rpg':
                    if self.slot in self.zones and self.zones[self.slot][2]==self.rpg:
                        self.apply_slot()
                    else:
                        self.zone=None
                        self.exclusions=[]
                if key in ('rpg','persist'):
                    self.save_zones()

    def restore(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def select(self):
        if self.live or self.selector.isVisible() or self.page!='KotoLens':
            return
        self.hide()
        s=self.selector
        s.reset(self.rpg)
        s.setGeometry(QApplication.primaryScreen().geometry())
        s.show()
        s.activateWindow()

    def chosen(self,zone):
        origin=self.selector.box.topLeft()
        masks=[r.translated(-origin.x(),-origin.y()) for r in self.selector.exclusions]
        self.zones[self.slot]=(zone,masks,self.rpg,self.screen_key())
        self.save_zones()
        self.apply_slot()
        self.toggle()

    def clear_feedback(self):
        self.feedback=""

    def notify(self,message):
        self.feedback=message
        self.feedback_timer.start(1800)

    def freeze(self):
        if not self.live or self.stopping:
            return
        if not self.current and not self.live.generation%2:
            return
        self.live.generation+=1
        self.clear_feedback()
        if not self.live.generation%2:
            self.layer.rows=[]
            self.layer.update()
            self.current=None
            self.status="Reprise…"

    def refresh_text(self):
        if self.live and not self.stopping:
            # Invalidate queued displays and resume even from a frozen frame.
            generation=self.live.generation
            self.live.reset_at=generation+2-generation%2
            self.live.generation=self.live.reset_at
            self.current=None
            self.layer.rows=[]
            self.layer.update()
            self.notify("Nouvelle scène")

    def copy_live(self):
        if self.live and self.current and not self.stopping:
            QApplication.clipboard().setText(self.current[3])
            self.notify("Traduction copiée")

    def bookmark_live(self):
        if self.live and self.current and not self.stopping:
            self.notify(self.history.bookmark(self.current))

    def hide_text(self):
        if self.live:
            self.layer.hidden_text=not self.layer.hidden_text
            self.layer.update()

    def toggle(self,approved=False):
        if self.selector.isVisible() or self.page!='KotoLens':
            return
        if self.live:
            self.live.requestInterruption()
            self.layer.hide()
            self.clear_feedback()
            self.status='Arrêt…'
            self.stopping=True
            return
        source,target=self.source,self.lang
        if source==target:
            self.restore()
            self.inform('Langues','Choisis deux langues différentes.')
            return
        if self.zone is not None:
            self.apply_slot()
        if self.zone is None:
            self.select()
            return
        packs=langs.missing(source,target)
        if packs:
            self.restore()
            if not approved:
                size=sum(langs.PACKS[k][1] for k in packs)/1e6
                self.inform('Langues hors ligne',f"{self.route_label()}\nTélécharger les modèles Argos ({size:.1f} Mo) ? Ils resteront disponibles hors ligne.",True)
                return
        self.layer.hidden_text=False
        self.layer.rows=[]
        self.layer.rpg=self.rpg
        self.layer.exclusions=self.exclusions
        self.layer.captions=self.captions
        if self.captions:
            strip=caption_area(self.zone,QApplication.primaryScreen().availableGeometry())
            if strip is None:
                self.restore()
                self.inform("Sous-titres","Laisse au moins 62 pixels libres au-dessus ou au-dessous de la zone, ou choisis Caractères.")
                return
        self.layer.setGeometry(self.zone)
        self.layer.show()
        try:
            area=self.layer.capture_area()
        except RuntimeError as err:
            self.layer.hide()
            self.restore()
            self.inform('Capture',str(err))
            return
        if self.captions:
            self.layer.setGeometry(strip)
        masks=physical_masks(self.exclusions,self.layer.ratio,area['width'],area['height'])
        self.live=Live(area,target=="fr",self.motor=='ollama',self.group,self.motor!='argos',
                       self.rpg,masks,self.compact,source,target,packs,self.session,
                       self.context_mode,self.notes.get(self.notes_key(),""),self.captions,self.pace)
        self.current=None
        self.live.progress.connect(self.progress)
        self.live.prepared.connect(self.minimize_ready)
        self.live.output.connect(self.display)
        self.live.failed.connect(self.error)
        self.live.finished.connect(self.stopped)
        self.status='Chargement…'
        self.live.start()

    def progress(self,message):
        if not self.stopping:
            self.status=message

    def minimize_ready(self):
        if self.live and not self.live.isInterruptionRequested():
            if self.keys:
                self.keys.enable_play(True)
            self.showMinimized()

    def route_label(self):
        a,b=self.source,self.lang
        if a==b:
            return 'Choisis deux langues différentes'
        via=' → Anglais' if 'en' not in (a,b) and self.motor!='ollama' else ''
        name={'auto':'FuguMT' if a=='ja' else 'Argos','argos':'Argos','ollama':'Ollama'}[self.motor]
        return f'{name}   ·   {langs.NAMES[a]}{via} → {langs.NAMES[b]}'

    def display(self,rows,state,generation,entry):
        if self.live and not self.stopping and generation==self.live.generation and not generation%2:
            self.current=entry
            if entry:
                self.history.add(entry)
            self.layer.rows=rows
            self.layer.update()
            self.status=state

    def error(self,message):
        self.layer.hide()
        if not self.closing:
            self.inform('Traduction interrompue',message)

    def stopped(self):
        if self.keys:
            self.keys.enable_play(False)
        self.current=None
        self.clear_feedback()
        self.layer.rows=[]
        self.layer.hide()
        self.live.deleteLater()
        self.live=None
        self.stopping=False
        self.status='En pause'
        if self.closing:
            self.close()
        else:
            self.restore()

    def closeEvent(self,event):
        self.closing=True
        if self.updates.task:
            self.updates.reject()
            event.ignore()
        elif self.live:
            self.live.requestInterruption()
            event.ignore()
        else:
            self.updates.reject()
            self.release_view()
            QApplication.quit()


if __name__=='__main__':
    app=QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    panel=Panel()
    panel.show()
    keys=Keys(panel)
    app.installNativeEventFilter(keys)
    if len(keys.ids)!=3:
        panel.inform('Raccourcis','Raccourci déjà utilisé : '+', '.join('Alt + '+k for i,k in enumerate('TSH',1) if i not in keys.ids))
    app.exec()
    for i in keys.ids:
        user.UnregisterHotKey(None,i)
