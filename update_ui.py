"""Optional startup checks and explicit, cancellable updates."""
from urllib.error import HTTPError
from PySide6.QtCore import QSettings, QThread, QTimer, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtCore import QUrl
from PySide6.QtCore import QObject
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


class Updates(QObject):
    def __init__(self, panel):
        super().__init__(panel)
        self.panel = panel
        self.task = self.release = self.file = None
        self.aborting = False
        self.settings = QSettings("KotoLens", "KotoLens")
        previous = self.settings.value("updates/previous","",type=str)
        if previous:
            updater.cleanup_previous(previous)
            self.settings.remove("updates/previous")
        self.message="Recherche sur GitHub…"
        self.primary="Vérifier maintenant"
        self.cancel="Fermer"
        self.percent=0
        self.auto=self.settings.value("updates/startup",False,type=bool)
        if self.auto:
            QTimer.singleShot(1500,self.startup)

    def fields(self):
        r=self.release
        label=(f"Windows x64 · KotoLens-Update-{r.version}.exe · {r.size/1e6:.1f} Mo" if r else "")
        return dict(installed=f"KotoLens {updater.VERSION}   ·   Windows x64",
            message=self.message,checking=bool(self.task and not r),
            downloading=bool(self.task and r),percent=f"{self.percent} %",fraction=self.percent/100.,
            available=bool(r),fileLabel=label,cancel=self.cancel,
            aborting=self.aborting,ready=not self.task,action=self.primary)

    def dispatch(self,action):
        if action=="autoCheck":
            self.auto=not self.auto
            self.settings.setValue("updates/startup",self.auto)
        elif action=="advance":
            self.advance()
        elif action=="dismiss" and not self.aborting:
            self.reject()
        elif action=="notes":
            QDesktopServices.openUrl(QUrl(updater.RELEASES))

    def startup(self):
        if self.auto and not self.panel.live and not self.task and not self.release and self.panel.page=="KotoLens":
            self.advance()

    def present(self):
        self.panel.navigate("Updates")
        if not self.task and not self.release:
            self.advance()

    def progress(self,n):
        self.percent=n

    def advance(self):
        if self.task:
            return
        if self.file:
            try:
                updater.install(self.file,self.release)
            except (OSError, updater.UpdateError) as error:
                self.message = str(error)
                return
            self.settings.setValue("updates/previous",str(self.file))
            self.settings.sync()
            self.file = None
            self.panel.close()
            return
        self.message = "Téléchargement depuis GitHub…" if self.release else "Recherche sur GitHub…"
        self.cancel = "Annuler"
        self.percent=0
        self.task = Task(self.release)
        self.task.progress.connect(self.progress)
        self.task.finished.connect(self.finished_task)
        self.task.start()

    def finished_task(self):
        task,self.task = self.task,None
        task.deleteLater()
        self.cancel = "Fermer"
        if self.panel.closing or self.aborting:
            if task.release and task.result:
                updater.cleanup(task.result)
            self.aborting = False
            if self.release:
                self.primary = "Télécharger à nouveau"
                self.message = "Téléchargement annulé."
            self.reject()
            if self.panel.closing:
                self.panel.close()
            return
        if task.error:
            self.message = task.error
            self.primary = "Réessayer"
        elif task.release:
            self.file = task.result
            self.message = "Empreinte SHA-256 vérifiée. KotoLens va se fermer et ouvrir l’assistant de mise à jour. Les modèles seront conservés."
            self.primary = "Fermer et installer"
            self.cancel = "Plus tard"
        elif task.result:
            self.release = task.result
            channel = "Préversion" if self.release.preview else "Version"
            self.message = f"{channel} {self.release.version} disponible sur GitHub. Le téléchargement commencera après ton accord."
            self.primary = f"Télécharger · {self.release.size/1e6:.1f} Mo"
            self.panel.update_label=f"Installer {self.release.version}"
        else:
            self.message = "KotoLens est à jour."
            self.primary = "Vérifier à nouveau"

    def reject(self):
        if self.task:
            self.aborting = True
            self.task.requestInterruption()
            self.message = "Annulation en cours…"
            return
        if self.file:
            updater.cleanup(self.file)
            self.file = None
            self.primary = "Télécharger à nouveau"
            self.message = "Installation reportée. Relance le téléchargement quand tu veux."
            self.cancel = "Fermer"
        if self.panel.page=="Updates" and not self.panel.closing:
            self.panel.navigate("KotoLens")
