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
# Activate the swap control via Qt -> Veka -> Python.
for y in range(90,210,8):
    QTest.mouseClick(view,Qt.LeftButton,pos=QPoint(230,y))
    QTest.qWait(70)
    if panel.source.currentData()=='en':
        break
print("Swap",panel.source.currentData(),panel.lang.currentData())
assert (panel.source.currentData(),panel.lang.currentData())==('en','ja')
assert app.Reader('en').rec is not None
assert 'porte' in app.translator_for('en','fr').cached('Open the door!').lower()
with patch('updater.check',return_value=None):
    view.dispatch('checkUpdates')
    for _ in range(100):
        QTest.qWait(20)
        if not panel.updates.task:
            break
    assert panel.updates.isVisible() and 'à jour.' in panel.updates.message.text()
    assert panel.updates.veka is not None
    QTest.qWait(150)
    assert panel.updates.grab().save("KotoLens-Updates.png")
    panel.updates.veka.dispatch('dismiss')
    assert not panel.updates.isVisible()
h=panel.history
h.add(('ja','en','こんにちは。','Hello.'))
h.add(('en','fr','Where is the castle?', 'Où est le château ?'))
view.dispatch('showHistory')
QTest.qWait(250)
assert h.veka is not None and h.isVisible()
assert h.grab().save('KotoLens-History.png')
h.veka.dispatch('older')
assert h.index==0
h.veka.dispatch('newer')
assert h.index==1
h.veka.dispatch('erase')
assert not h.entries
h.veka.dispatch('dismiss')
assert not h.isVisible()
reader=app.Reader()
tr=app.Translator()
assert tr.direct is not None
assert 'never forgive' in tr.cached('お前を絶対に許さない！').lower()
print(tr.many(['この武器はまだ装備できません。','君を信じている。']))
view.timer.stop()
view.ui.close()
print('Embedded Windows runtime and models OK')
