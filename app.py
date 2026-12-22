import ctypes as ct
from ctypes import wintypes as wt
import sys
import time
import math
import mss
from PySide6.QtCore import Qt, QRect, QThread, Signal, QTimer, QAbstractNativeEventFilter
from PySide6.QtGui import QPainter, QColor, QFont, QFontMetrics, QPen, QLinearGradient, QRegion
from PySide6.QtWidgets import (QApplication,QWidget,QLabel,QPushButton,QComboBox,
                               QVBoxLayout,QHBoxLayout,QMessageBox,QCheckBox)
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


def paragraphs(lines):
    """Join aligned wrapped dialogue, leaving menu labels and columns separate."""
    groups = []
    for line in sorted(lines, key=lambda a: (a[1], a[0])):
        x,y,r,b,word = line
        if groups:
            left,top,right,bottom,previous = groups[-1][-1]
            h = bottom-top
            if (0.72*h <= b-y <= 1.35*h and -.25*h <= y-bottom <= .7*h
                    and abs(x-left) <= h and right-left >= 5*h
                    and not previous.endswith(tuple("。！？!?」』:："))
                    and clean_source(previous) not in GLOSSARY
                    and clean_source(word) not in GLOSSARY):
                groups[-1].append(line)
                continue
        groups.append([line])
    result = []
    for group in groups:
        left,top,right,bottom,text = zip(*group)
        result.append((min(left),min(top),max(right),max(bottom),''.join(text)))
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
            if self.rpg:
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
            grad=QLinearGradient(box.left(),0,box.right(),0)
            stops=(bg,bg,bg) if isinstance(bg[0],int) else bg
            for pos,color in zip((0,.5,1),stops):
                grad.setColorAt(pos,QColor(*color))
            p.setPen(Qt.NoPen)
            p.setBrush(grad)
            p.save()
            if self.rpg:
                p.setClipRect(box, Qt.IntersectClip)
                p.fillRect(box,grad)
            else:
                p.drawRoundedRect(box.adjusted(-1,-1,1,1),3,3)
            p.setFont(font)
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


class Live(QThread):
    output=Signal(list,str)
    failed=Signal(str)

    def __init__(self,area,fr,llm,group,precise=True,rpg=False,masks=()):
        super().__init__()
        self.precise=precise
        self.rpg=rpg
        self.masks=masks
        self.area,self.fr,self.llm,self.group=area,fr,llm,group

    def run(self):
        try:
            reader=Reader()
            tr=Translator(self.fr,self.llm,self.precise)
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
                        self.msleep(65)
                        continue
                    previous=small
                    if self.rpg and last:
                        valid=current_rows(last,last_gray,gray)
                        if len(valid)!=len(last):
                            last=valid
                            self.output.emit(last,'Dialogue en cours…')
                    lines=reader.read(frame)
                    if self.rpg:
                        lines=safe_lines(lines,self.masks)
                    elif self.group:
                        lines=paragraphs(lines)
                    rows=[]
                    for x,y,r,b,source in lines:
                        if self.isInterruptionRequested():
                            return
                        text=tr.cached(source)
                        if text:
                            coords=(x,y,r,b)
                            stable=next((old for old in last if old[1]==text and
                                         max(abs(a-c) for a,c in zip(old[0],coords))<=3),None)
                            crop=frame[y:b,x:r]
                            bg,fg=palette(crop)
                            if stable and not self.rpg and max(abs(a-c) for a,c in zip(stable[2][1],bg))<=12:
                                rows.append(stable)
                            else:
                                rows.append((coords,text,background(crop,bg),fg))
                    if self.rpg and rows:
                        # Translation may finish after a menu opened. Check again
                        # against the game before drawing anything over it.
                        latest=cv2.cvtColor(np.asarray(screen.grab(self.area)),cv2.COLOR_BGRA2GRAY)
                        valid=current_rows(rows,gray,latest)
                        if len(valid)!=len(rows):
                            previous=None
                        rows=valid
                        last_gray=gray
                    last=rows
                    elapsed=round((time.perf_counter()-start)*1000)
                    name='Ollama' if tr.llm else ('FuguMT' if tr.direct else 'Argos')
                    state=f'{name}   ·   {elapsed} ms' if rows else 'En attente de texte japonais'
                    self.output.emit(rows,state)
                    self.msleep(max(10,140-elapsed))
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


class Panel(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('KotoLens 0.2.1')
        self.setFixedWidth(410)
        self.zone=None
        self.exclusions=[]
        self.live=None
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
        self.lang=QComboBox()
        self.lang.addItems(['Japonais   →   Anglais','Japonais   →   Français'])
        self.motor=QComboBox()
        self.motor.addItems(['FuguMT   ·   Dialogues','Argos   ·   Rapide','Ollama   ·   Qwen 2.5 3B'])
        layout.addSpacing(4)
        layout.addWidget(self.lang)
        layout.addWidget(self.motor)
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
        if self.live or self.selector.isVisible():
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
        if self.selector.isVisible():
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
        self.live=Live(area,self.lang.currentIndex()==1,self.motor.currentIndex()==2,
                       self.group.isChecked(),self.motor.currentIndex()!=1,self.layer.rpg,masks)
        self.live.output.connect(self.display)
        self.live.failed.connect(self.error)
        self.live.finished.connect(self.stopped)
        self.settings(False)
        self.status.setText('Chargement des modèles…')
        self.showMinimized()
        self.live.start()

    def settings(self,enabled):
        for widget in (self.lang,self.motor,self.rpg,self.pick):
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
        if self.live:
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
