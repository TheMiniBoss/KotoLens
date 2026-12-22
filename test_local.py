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
