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
def screenshot(page,name):
    QTest.qWait(170)
    assert panel.page==page and not panel.veka.picture.isNull()
    assert panel.size()==panel.veka.size()
    assert panel.grab().save('KotoLens-'+name+'.png')

screenshot("KotoLens","Veka")
assert panel.veka.ui.font_family, 'Japanese font registration failed' 
for y in range(45,115,6):
    QTest.mouseClick(panel.veka,Qt.LeftButton,pos=QPoint(192,y))
    QTest.qWait(70)
    if panel.source=='en':
        break
assert (panel.source,panel.lang)==('en','ja'),panel.route_label()
# Exercise all three zones through the Veka picker, including a stored mask.
for x,slot in ((249,'two'),(283,'three'),(214,'one'),(249,'two')):
    QTest.mouseClick(panel.veka,Qt.LeftButton,pos=QPoint(x,127))
    QTest.qWait(120)
    assert panel.slot==slot,(x,panel.slot,slot)
panel.zones['two']=(app.QRect(30,40,640,144),[app.QRect(0,0,40,60)],True,panel.screen_key())
panel.apply_slot()
screenshot("KotoLens","Zone")
panel.zones.clear()
panel.rpg=False
panel.apply_slot()
panel.live=app.Live({},False,False,False)
panel.display([], "Test",0,('ja','en','こんにちは。','Hello.'))
panel.dispatch("freeze")
screenshot("KotoLens","Live")
panel.dispatch("bookmarkLive")
assert panel.history.favorites
panel.dispatch("freeze")
panel.live=None
panel.history.entries.clear()
panel.status='Prêt'
panel.dispatch("options")
panel.dispatch("ink:sub")
panel.dispatch("speed:stable")
panel.navigate("KotoLens")
panel.dispatch("options")
assert panel.initial("Options")["mask"]=="sub" and panel.pace=="stable"
screenshot("Options","Options")
layer=app.Layer()
layer.captions=True
layer.resize(650,120)
layer.rows=[((0,0,50,24),"Lina récupère 120 PV !",None,None)]
assert layer.grab().toImage().pixelColor(325,60).alpha()
layer.close()
panel.dispatch("editContext")
screenshot("Context","Context")
panel.dispatch("contextMode:rpg")
panel.dispatch("applyContext")
assert panel.context_mode=="rpg" and panel.page=="Options"
panel.dispatch("protect")
assert panel.rpg and panel.fields()["lockJoin"]
panel.dispatch("engine:argos")
panel.dispatch("ink:box")
panel.dispatch("protect")
panel.dispatch("joinLines")
assert not panel.group and not panel.compact
QTest.keyClick(panel.veka,Qt.Key_Escape)
assert panel.page=='KotoLens'
panel.inform("Langues hors ligne","Télécharger le modèle ?",True)
QTest.qWait(90)
assert not panel.veka.picture.isNull()
panel.dispatch("dismiss")
assert app.Reader('en').rec is not None
assert 'porte' in app.translator_for('en','fr').cached('Open the door!').lower()
with patch('updater.check',return_value=None):
    panel.dispatch('checkUpdates')
    for _ in range(100):
        QTest.qWait(20)
        if not panel.updates.task:
            break
    assert 'à jour.' in panel.updates.message
    screenshot("Updates","Updates")
    panel.dispatch('dismiss')
h=panel.history
h.add(('ja','en','こんにちは。','Hello.'))
h.add(('en','fr','Where is the castle?', 'Où est le château ?'))
panel.dispatch('showHistory')
screenshot("History","History")
QTest.keyClick(panel.veka,Qt.Key_Left)
assert h.index==0
screenshot("History","Japanese")
QTest.keyClick(panel.veka,Qt.Key_Right)
assert h.index==1
panel.dispatch('erase')
assert h.entries and h.confirm
panel.dispatch('erase')
assert not h.entries and h.favorites
panel.dispatch('filterFavorites')
assert h.fields()['result']=='Hello.'
panel.dispatch('review')
screenshot('Review','Review')
assert not panel.fields()['back']
QTest.keyClick(panel.veka,Qt.Key_Space)
assert panel.fields()['back']=='Hello.'
screenshot('Review','Answer')
QTest.keyClick(panel.veka,Qt.Key_Left)
assert panel.review.done and len(panel.review.retry)==1
QTest.keyClick(panel.veka,Qt.Key_Space)
assert not panel.review.done
QTest.keyClick(panel.veka,Qt.Key_Space)
QTest.keyClick(panel.veka,Qt.Key_Right)
assert panel.review.done and not panel.review.retry
QTest.keyClick(panel.veka,Qt.Key_Escape)
screenshot('History','Favorites')
assert h.filtered and h.items==h.favorites
panel.dispatch('keepFavorites')
assert panel.preferences.contains('library/favorites')
panel.dispatch('keepFavorites')
assert not panel.preferences.contains('library/favorites')
panel.dispatch('dismiss')
assert panel.page=="KotoLens"
reader=app.Reader()
tr=app.Translator()
assert tr.direct is not None
assert 'never forgive' in tr.cached('お前を絶対に許さない！').lower()
print(tr.many(['この武器はまだ装備できません。','君を信じている。']))
import unittest, test_context
result=unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromModule(test_context))
assert result.wasSuccessful()
panel.release_view()
print('Embedded Windows runtime and models OK')
