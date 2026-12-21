import ctypes as ct
from ctypes import wintypes as wt
import sys
import time
import mss
from PySide6.QtCore import Qt, QRect, QThread, Signal, QTimer, QAbstractNativeEventFilter
from PySide6.QtGui import QPainter, QColor, QFont, QFontMetrics, QPen
from PySide6.QtWidgets import (QApplication,QWidget,QLabel,QPushButton,QComboBox,
                               QVBoxLayout,QHBoxLayout,QMessageBox,QCheckBox)
from engine import Reader, Translator, palette, cv2, np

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
        self.start = None
        self.box = QRect()

    def paintEvent(self,event):
        p = QPainter(self)
        p.fillRect(self.rect(),QColor(10,18,35,105))
        if self.box.isValid():
            p.setCompositionMode(QPainter.CompositionMode_Source)
            p.fillRect(self.box,QColor(0,0,0,1))
            p.setPen(QPen(QColor('#69f5d6'),2))
            p.drawRect(self.box)
        else:
            p.setPen(Qt.white)
            p.setFont(QFont('Segoe UI',15))
            p.drawText(self.rect(),Qt.AlignCenter,'Encadre le dialogue à la souris     •     Échap pour annuler')
        p.end()

    def mousePressEvent(self,e):
        if e.button()==Qt.RightButton:
            self.cancel()
        else:
            self.start=e.position().toPoint()

    def mouseMoveEvent(self,e):
        if self.start is not None:
            self.box=QRect(self.start,e.position().toPoint()).normalized().intersected(self.rect())
            self.update()

    def mouseReleaseEvent(self,e):
        if self.start is None:
            return
        self.mouseMoveEvent(e)
        if self.box.width()>=60 and self.box.height()>=24:
            self.hide()
            self.selected.emit(self.box.translated(self.geometry().topLeft()))
        else:
            self.cancel()

    def cancel(self):
        self.hide()
        self.cancelled.emit()

    def keyPressEvent(self,e):
        if e.key()==Qt.Key_Escape:
            self.cancel()


class Layer(QWidget):
    def __init__(self):
        super().__init__(None,FLAGS | Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.rows=[]
        self.hidden_text=False
        self.ratio=1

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
        flags=Qt.AlignVCenter | Qt.AlignLeft | Qt.TextWordWrap
        for coords,text,bg,fg in ([] if self.hidden_text else self.rows):
            x,y,r,b=[round(v/self.ratio) for v in coords]
            box=QRect(x,y,r-x,b-y)
            font=QFont('Segoe UI')
            font.setWeight(QFont.DemiBold)
            size=max(10,min(38,round(box.height()*.71)))
            while True:
                font.setPixelSize(size)
                metrics=QFontMetrics(font)
                bounds=metrics.boundingRect(box,flags,text)
                if (bounds.height()<=box.height() and bounds.width()<=box.width()) or size<=9:
                    break
                size-=1
            if bounds.height()>box.height() or bounds.width()>box.width():
                box.setWidth(min(self.width()-x,max(box.width(),metrics.horizontalAdvance(text)+4)))
                box.setHeight(min(self.height()-y,max(box.height(),metrics.boundingRect(box,flags,text).height())))
            p.fillRect(box.adjusted(-2,-1,2,1),QColor(*bg))
            p.setFont(font)
            p.setPen(QColor(*fg))
            p.drawText(box,flags,text)
        p.end()


class Live(QThread):
    output=Signal(list,str)
    failed=Signal(str)

    def __init__(self,area,fr,llm,group):
        super().__init__()
        self.area,self.fr,self.llm,self.group=area,fr,llm,group

    def run(self):
        try:
            reader=Reader()
            tr=Translator(self.fr,self.llm)
            previous=None
            with mss.mss() as screen:
                while not self.isInterruptionRequested():
                    start=time.perf_counter()
                    frame=np.ascontiguousarray(np.asarray(screen.grab(self.area))[:,:,:3])
                    gray=cv2.cvtColor(frame,cv2.COLOR_BGR2GRAY)
                    small=cv2.resize(gray,(max(1,gray.shape[1]//3),max(1,gray.shape[0]//3)),interpolation=cv2.INTER_AREA)
                    if previous is not None and np.count_nonzero(cv2.absdiff(small,previous)>18)<max(3,small.size*.00035):
                        self.msleep(65)
                        continue
                    previous=small
                    lines=reader.read(frame)
                    if self.group and lines:
                        left,top,right,bottom,strings=zip(*lines)
                        lines=[(min(left),min(top),max(right),max(bottom),''.join(strings))]
                    rows=[]
                    for x,y,r,b,source in lines:
                        if self.isInterruptionRequested():
                            return
                        text=tr.cached(source)
                        if text:
                            rows.append(((x,y,r,b),text,*palette(frame[y:b,x:r])))
                    elapsed=round((time.perf_counter()-start)*1000)
                    name='Ollama' if tr.llm else 'Argos'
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
        self.setWindowTitle('KotoLens')
        self.setFixedWidth(410)
        self.zone=None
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
        self.motor.addItems(['Argos   ·   Rapide sur processeur','Ollama   ·   Qwen 2.5 3B + secours Argos'])
        layout.addSpacing(4)
        layout.addWidget(self.lang)
        layout.addWidget(self.motor)
        self.group=QCheckBox('Regrouper les lignes du dialogue')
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

    def restore(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def select(self):
        if self.live or self.selector.isVisible():
            return
        self.hide()
        s=self.selector
        s.start=None
        s.box=QRect()
        s.setGeometry(QApplication.primaryScreen().geometry())
        s.show()
        s.activateWindow()

    def chosen(self,zone):
        self.zone=zone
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
        self.layer.setGeometry(self.zone)
        self.layer.show()
        try:
            area=self.layer.capture_area()
        except RuntimeError as err:
            self.layer.hide()
            self.restore()
            QMessageBox.warning(self,'Capture',str(err))
            return
        self.live=Live(area,self.lang.currentIndex()==1,self.motor.currentIndex()==1,self.group.isChecked())
        self.live.output.connect(self.display)
        self.live.failed.connect(self.error)
        self.live.finished.connect(self.stopped)
        self.settings(False)
        self.status.setText('Chargement des modèles…')
        self.showMinimized()
        self.live.start()

    def settings(self,enabled):
        for widget in (self.lang,self.motor,self.group,self.pick):
            widget.setEnabled(enabled)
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
