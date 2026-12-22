"""Run from the root of an unpacked KotoLens release on the Windows runner."""
import os
from pathlib import Path
from unittest.mock import patch
dlls=os.add_dll_directory(str(Path('runtime/Lib/site-packages/PySide6').resolve()))
import app
from PySide6.QtCore import Qt,QPoint
from PySide6.QtTest import QTest

qt=app.QApplication([])
panel=app.Panel()
panel.show()
QTest.qWait(250)
assert panel.veka is not None, 'Veka fallback in use'
view=panel.veka
assert not view.picture.isNull()
assert panel.grab().save('KotoLens-Veka.png')
# Hit the language control through Qt -> Veka -> Python.
for y in range(25,252,10):
    QTest.mouseClick(view,Qt.LeftButton,pos=QPoint(350,y))
    qt.processEvents()
    if panel.lang.currentIndex()==1:
        break
assert panel.lang.currentIndex()==1, 'No language callback'
print('Veka control changed the language to French')
QTest.qWait(120)
assert view.ui.previous['languageLabel']=='Français'
with patch('updater.check',return_value=None):
    view.dispatch('checkUpdates')
    for _ in range(100):
        QTest.qWait(20)
        if not panel.updates.task:
            break
    assert panel.updates.isVisible() and 'à jour.' in panel.updates.message.text()
    panel.updates.reject()
reader=app.Reader()
tr=app.Translator()
assert tr.direct is not None
assert 'never forgive' in tr.cached('お前を絶対に許さない！').lower()
print(tr.many(['この武器はまだ装備できません。','君を信じている。']))
view.timer.stop()
view.ui.close()
print('Embedded Windows runtime and models OK')
