"""Optional startup checks and explicit, cancellable updates."""
from urllib.error import HTTPError
from PySide6.QtCore import QSettings, QThread, QTimer, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import QApplication, QWidget, QCheckBox, QDialog, QLabel, QProgressBar, QPushButton, QVBoxLayout
import updater


class Task(QThread):
    progress = Signal(int)

    def __init__(self, release=None):
        super().__init__()
        self.release = release
        self.result = None
        self.error = ""

    def run(self):
        try:
            if self.release:
                self.result = updater.download(self.release, self.progress.emit,
                                               self.isInterruptionRequested)
            else:
                self.result = updater.check()
        except InterruptedError:
            pass
        except updater.UpdateError as error:
            self.error = str(error)
        except HTTPError as error:
            self.error = ("Limite GitHub atteinte. Réessaie plus tard." if error.code in (403,429)
                          else f"GitHub indisponible (HTTP {error.code}).")
        except Exception:
            self.error = "Vérification impossible. Vérifie la connexion et l’espace disque."


class Updates(QDialog):
    def __init__(self, panel):
        super().__init__(panel)
        self.panel = panel
        self.setWindowTitle("KotoLens · Mises à jour")
        self.setFixedWidth(390)
        self.setModal(True)
        self.task = self.release = self.file = None
        self.aborting = False
        self.settings = QSettings("KotoLens", "KotoLens")
        previous = self.settings.value("updates/previous","",type=str)
        if previous:
            updater.cleanup_previous(previous)
            self.settings.remove("updates/previous")
        self.veka = None
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0,0,0,0)
        self.controls = QWidget()
        outer.addWidget(self.controls)
        layout = QVBoxLayout(self.controls)
        layout.setContentsMargins(22,22,22,22)
        layout.setSpacing(12)
        title = QLabel("KotoLens  " + updater.VERSION)
        title.setObjectName("title")
        layout.addWidget(title)
        self.message = QLabel("Recherche des versions sur GitHub, préversions incluses.")
        self.message.setWordWrap(True)
        layout.addWidget(self.message)
        self.bar = QProgressBar()
        self.bar.hide()
        layout.addWidget(self.bar)
        self.auto = QCheckBox("Vérifier au démarrage")
        self.auto.setChecked(self.settings.value("updates/startup",False,type=bool))
        self.auto.toggled.connect(lambda on:self.settings.setValue("updates/startup",on))
        layout.addWidget(self.auto)
        self.primary = QPushButton("Vérifier maintenant")
        self.primary.setObjectName("main")
        self.primary.clicked.connect(self.advance)
        layout.addWidget(self.primary)
        self.notes = notes = QPushButton("Voir les versions sur GitHub")
        notes.clicked.connect(lambda:QDesktopServices.openUrl(QUrl(updater.RELEASES)))
        layout.addWidget(notes)
        self.cancel = QPushButton("Fermer")
        self.cancel.clicked.connect(self.reject)
        layout.addWidget(self.cancel)
        if self.auto.isChecked():
            QTimer.singleShot(1500,self.startup)

    def use_veka(self, view):
        try:
            self.veka = view(self)
        except (RuntimeError, ValueError, OSError, AttributeError):
            return
        self.veka.failed.connect(self.fallback)
        self.controls.hide()
        self.layout().addWidget(self.veka)
        self.setFixedSize(self.veka.size())
        self.veka.show()
        QApplication.instance().aboutToQuit.connect(self.veka.ui.close)

    def fallback(self):
        if self.veka:
            self.veka.hide()
            self.veka.ui.close()
            self.veka = None
            self.controls.show()
            self.setMinimumHeight(0)
            self.setMaximumHeight(16777215)
            self.adjustSize()

    def startup(self):
        if not self.panel.live and self.auto.isChecked() and not self.isVisible() and not self.task and not self.release:
            self.advance()

    def present(self):
        if self.panel.live or self.panel.closing:
            return
        self.open()
        if self.veka:
            self.veka.tick()
        if not self.task and not self.release:
            self.advance()

    def advance(self):
        if self.task:
            return
        if self.file:
            try:
                updater.install(self.file,self.release)
            except (OSError, updater.UpdateError) as error:
                self.message.setText(str(error))
                return
            self.settings.setValue("updates/previous",str(self.file))
            self.settings.sync()
            self.file = None
            self.accept()
            self.panel.close()
            return
        self.message.setText("Téléchargement depuis GitHub…" if self.release else "Recherche sur GitHub…")
        self.primary.setEnabled(False)
        self.cancel.setText("Annuler")
        self.bar.setRange(0,100 if self.release else 0)
        self.bar.setValue(0)
        self.bar.show()
        self.task = Task(self.release)
        self.task.progress.connect(self.bar.setValue)
        self.task.finished.connect(self.finished_task)
        self.task.start()

    def finished_task(self):
        task,self.task = self.task,None
        task.deleteLater()
        self.bar.hide()
        self.primary.setEnabled(True)
        self.cancel.setEnabled(True)
        self.cancel.setText("Fermer")
        if self.panel.closing or self.aborting:
            if task.release and task.result:
                updater.cleanup(task.result)
            self.aborting = False
            if self.release:
                self.primary.setText("Télécharger à nouveau")
                self.message.setText("Téléchargement annulé.")
            self.reject()
            if self.panel.closing:
                self.panel.close()
            return
        if task.error:
            self.message.setText(task.error)
            self.primary.setText("Réessayer")
        elif task.release:
            self.file = task.result
            self.message.setText("Empreinte SHA-256 vérifiée. KotoLens va se fermer et ouvrir l’assistant de mise à jour. Les modèles seront conservés.")
            self.primary.setText("Fermer et installer")
            self.cancel.setText("Plus tard")
        elif task.result:
            self.release = task.result
            channel = "Préversion" if self.release.preview else "Version"
            self.message.setText(f"{channel} {self.release.version} disponible sur GitHub. Le téléchargement commencera après ton accord.")
            self.primary.setText(f"Télécharger · {self.release.size/1e6:.1f} Mo")
            self.panel.update_button.setText(f"Version {self.release.version} disponible")
        else:
            self.message.setText("KotoLens est à jour.")
            self.primary.setText("Vérifier à nouveau")

    def reject(self):
        if self.task:
            self.aborting = True
            self.task.requestInterruption()
            self.message.setText("Annulation en cours…")
            self.cancel.setEnabled(False)
            return
        if self.file:
            updater.cleanup(self.file)
            self.file = None
            self.primary.setText("Télécharger à nouveau")
            self.message.setText("Installation reportée. Relance le téléchargement quand tu veux.")
            self.cancel.setText("Fermer")
        super().reject()
