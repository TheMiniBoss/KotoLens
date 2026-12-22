"""Run with runtime\\python.exe test_local.py from the extracted directory."""
import os
os.environ['QT_QPA_PLATFORM']='offscreen'
import unittest
from unittest.mock import patch
import app
import engine
from app import QApplication, QPainter, QColor, QFont, np
from PySide6.QtGui import QImage

qt=QApplication([])

def dialogue(text):
    im=QImage(740,104,QImage.Format_ARGB32)
    im.fill(QColor(32,34,41))
    p=QPainter(im)
    p.setFont(QFont('Yu Gothic UI' if os.name=='nt' else 'Noto Sans CJK JP',26))
    p.setPen(QColor('white'))
    p.drawText(38,63,text)
    p.end()
    return np.frombuffer(im.bits(),np.uint8).reshape(104,740,4).copy()


class TestLocal(unittest.TestCase):
    def test_live(self):
        worker=app.Live({},False,False,False)
        outputs=[]
        worker.output.connect(lambda rows,state:outputs.append(rows))
        frames=[dialogue('こんにちは。'),dialogue('こんにちは。'),dialogue('一緒に行こう！'),dialogue('')]
        with patch.object(app.mss,'mss') as grab:
            grab.return_value.__enter__.return_value.grab.side_effect=frames
            with patch.object(worker,'isInterruptionRequested',side_effect=lambda:len(outputs)>=3):
                worker.run()
        assert len(outputs)==3,outputs
        assert 'Hello' in outputs[0][0][1],outputs
        assert 'together' in outputs[1][0][1],outputs
        assert outputs[2]==[]
        layer=app.Layer()
        layer.resize(740,104)
        layer.rows=outputs[0]
        self.assertGreater(layer.grab().toImage().pixelColor(80,48).alpha(),0)
        layer.hidden_text=True
        self.assertEqual(layer.grab().toImage().pixelColor(80,48).alpha(),0)

    def test_rpg_protection(self):
        for ratio in (1,1.25,1.5,2):
            layer=app.Layer()
            layer.resize(640,180)
            layer.rpg=True
            layer.ratio=ratio
            portrait=app.QRect(0,0,140,180)
            choices=app.QRect(420,0,220,180)
            layer.exclusions=[portrait,choices]
            rgb=(22,36,64)
            def row(x,y,r,b,text):
                return (tuple(round(v*ratio) for v in (x,y,r,b)),text,rgb,(255,255,255))
            layer.rows=[row(140,12,370,46,'A long translation in a very narrow space'),
                        row(150,55,390,90,'Next choice'),
                        row(46,102,178,142,'Portrait'),
                        row(418,100,560,144,'Menu')]
            im=layer.grab().toImage().convertToFormat(QImage.Format_ARGB32)
            alpha=np.frombuffer(im.bits(),np.uint8).reshape(180,640,4)[:,:,3]
            self.assertTrue(alpha[60:86,170:350].any())
            self.assertFalse(alpha[:,:140].any())
            self.assertFalse(alpha[:,390:].any())
            self.assertFalse(alpha[90:,:].any())
            self.assertFalse(alpha[46:55,:].any())
            self.assertFalse(alpha[12:46,370:].any())

    def test_rpg_rows(self):
        masks=app.physical_masks([app.QRect(1,1,93,119)],1.25,800,400)
        self.assertEqual(masks,[(1,1,118,150)])
        boxes=[(5,2,47,37,'顔'), (120,10,310,47,'宿屋に泊まる'),
               (120,42,289,79,'道具を購入する'),(120,83,290,110,'戻る')]
        rows=app.safe_lines(boxes,masks)
        self.assertEqual(len(rows),3)
        self.assertEqual(rows[0][3],rows[1][1])
        self.assertEqual([r[-1] for r in rows],[r[-1] for r in boxes[1:]])

    def test_rpg_menu_transition(self):
        frame=dialogue('こんにちは。')
        after=dialogue('セーブ')
        worker=app.Live({},False,False,True,rpg=True,masks=[(0,0,20,104)])
        outputs=[]
        worker.output.connect(lambda rows,state:outputs.append(rows))
        with patch.object(app,'Reader') as reader, patch.object(app,'Translator') as tr, patch.object(app.mss,'mss') as grab:
            reader.return_value.read.return_value=[(40,22,255,76,'こんにちは。'),(0,0,20,70,'顔')]
            tr.return_value.cached.return_value='Hello.'
            grab.return_value.__enter__.return_value.grab.side_effect=[frame,after]
            with patch.object(worker,'isInterruptionRequested',side_effect=lambda:bool(outputs)):
                worker.run()
            tr.return_value.cached.assert_called_once_with('こんにちは。')
            self.assertFalse(reader.return_value.read.call_args.args[0][:,:20].any())
            self.assertEqual(outputs,[[]])

    def test_rpg_selection(self):
        from PySide6.QtCore import QPoint, Qt
        from PySide6.QtTest import QTest
        panel=app.Panel()
        panel.rpg.setChecked(True)
        self.assertFalse(panel.group.isEnabled())
        with patch.object(panel,'toggle') as launch:
            panel.select()
            sel=panel.selector
            def drag(x,y,r,b):
                QTest.mousePress(sel,Qt.LeftButton,pos=QPoint(x,y))
                QTest.mouseRelease(sel,Qt.LeftButton,pos=QPoint(r,b))
            drag(30,40,630,210)
            drag(20,40,160,210)
            drag(450,45,625,209)
            QTest.keyClick(sel,Qt.Key_Backspace)
            self.assertFalse(launch.called)
            QTest.keyClick(sel,Qt.Key_Return)
            launch.assert_called_once()
            self.assertEqual(panel.exclusions,[app.QRect(0,0,131,171)])
        panel.rpg.setChecked(False)
        self.assertIsNone(panel.zone)
        self.assertEqual(panel.exclusions,[])
        panel.deleteLater()

    def test_game_text(self):
        en, fr = app.Translator(), app.Translator(True)
        for text, expected, french in [
            ('「ありがとう♡」', 'Thank you', 'Merci'),
            ('セーブ', 'Save', 'Sauvegarder'),
            ('設 定', 'Settings', 'Paramètres'),
            ('ｷｬﾝｾﾙ', 'Cancel', 'Annuler'),
            ('🗡️剣を装備する', 'Equip the sword', 'Équiper l’épée'),
            ('<unk>はい', 'Yes', 'Oui'),
            ('続きから', 'Continue', 'Continuer'),
        ]:
            self.assertEqual(en.cached(text), expected)
            self.assertEqual(fr.cached(text), french)
        for text in ['<unk>', '……', '【UNK】', '�']:
            self.assertEqual(en.cached(text), '')

    def test_failed_decoding(self):
        tr = app.Translator(True, True, precise=False)
        with patch('engine.ollama',return_value='Test <UNK>'), \
                patch.object(tr.en,'decode',return_value='Bad <unk>'), \
                patch.object(tr,'fr') as french:
            self.assertEqual(tr.translate('あの町に行こう'), '')
            french.assert_not_called()
        for bad in ['<unk>', 'Hello < UNK >', '[UNK]', 'a�b', '&lt;unk&gt;', '＜ｕｎｋ＞']:
            self.assertFalse(engine.usable(bad))

    def test_retry(self):
        model = app.Translator().en
        with patch.object(model,'decode',side_effect=['<unk>', 'Thank you']):
            self.assertEqual(model('ありがとう'), 'Thank you')

    def test_amounts(self):
        self.assertEqual(engine.lookup("敵に125のダメージを与えた！", True),
                         "125 dégâts infligés à l’ennemi !")
        self.assertEqual(engine.lookup("体力：１００／２００", False), "Health: 100/200")
        self.assertEqual(engine.lookup("セーブデータを上書きしますか？", True),
                         "Écraser la sauvegarde ?")
        self.assertFalse(engine.faithful("30枚", "300 coins"))
        self.assertFalse(engine.faithful("30枚", "coins"))
        self.assertTrue(engine.faithful("30枚", "30 coins"))

    def test_alignment(self):
        line=(10,0,350,28,'扉を開けるには')
        continuation=(11,30,225,59,'鍵が必要です。')
        self.assertEqual(app.paragraphs([continuation,line]),
                         [(10,0,350,59,'扉を開けるには鍵が必要です。')])
        self.assertEqual(len(app.paragraphs([line,(11,30,133,59,'キャンセル')])),2)
        box=app.QRect(5,6,60,30)
        other=app.QRect(80,8,90,30)
        grown=app.fit_box(box,[box,other],app.QRect(0,0,200,75),145)
        self.assertTrue(grown.contains(box))
        self.assertFalse(grown.intersects(other))

    @unittest.skipUnless((engine.ROOT / 'fugu/model.bin').exists(), 'FuguMT optional')
    def test_dialogue(self):
        tr=app.Translator()
        self.assertIsNotNone(tr.direct)
        self.assertIn('never forgive', tr.cached('お前を絶対に許さない！').lower())
        self.assertIn('main character', tr.cached('主人公は魔法を使った。').lower())
        self.assertEqual(tr.cached('ありがとう！おはよう！'), 'Thank you! Good morning!')
        with patch.object(tr, 'direct', return_value='300 coins'), patch.object(tr,'en',return_value='30 coins'):
            self.assertEqual(tr.cached('30枚'), '30 coins')

    def test_french(self):
        tr=app.Translator(True)
        self.assertEqual(tr.cached('こんにちは。'),'Bonjour.')
        tr.cached('こんにちは。')
        self.assertEqual(tr.cached.cache_info().hits,1)

if __name__=='__main__':
    unittest.main()
