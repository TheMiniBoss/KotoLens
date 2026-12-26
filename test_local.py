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
    def setUp(self):
        import tempfile
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.prefs=app.QSettings(os.path.join(self.temp.name,'prefs.ini'),app.QSettings.IniFormat)

    def test_caption_area(self):
        screen=app.QRect(0,0,1280,720)
        for y in (0,180,560):
            zone=app.QRect(980,y,300,160)
            strip=app.caption_area(zone,screen)
            self.assertTrue(screen.contains(strip))
            self.assertFalse(strip.intersects(zone))
        self.assertIsNone(app.caption_area(screen,screen))
        layer=app.Layer()
        layer.captions=True
        layer.resize(640,150)
        layer.rows=[((1,1,5,9),'Even a narrow original can fit here.',None,None)]
        self.assertTrue(layer.grab().toImage().pixelColor(320,75).alpha())
        layer.hidden_text=True
        self.assertFalse(layer.grab().toImage().pixelColor(320,75).alpha())

    def test_caption_settings(self):
        p=app.Panel(self.prefs)
        p.dispatch('options')
        p.dispatch('ink:sub')
        p.dispatch('speed:eco')
        q=app.Panel(self.prefs)
        self.assertEqual(q.initial('Options')['mask'],'sub')
        self.assertEqual(q.pace,'eco')
        q.live=app.Live({},False,False,False)
        q.live.generation=1
        q.refresh_text()
        self.assertEqual(q.live.generation,2)
        q.display([], 'obsolete',0,('ja','en','古い','Old'))
        self.assertIsNone(q.current)

    def test_stable_rejects_replaced_text(self):
        worker=app.Live({},False,False,False,pace='stable')
        frame=dialogue('こんにちは。')
        with patch.object(app,'Reader') as reader, patch.object(app,'Translator') as tr, patch.object(app.mss,'mss') as grab:
            reader.return_value.read.return_value=[(40,22,255,76,'こんにちは。')]
            capture=grab.return_value.__enter__.return_value.grab
            capture.side_effect=[frame,dialogue('セーブ')]
            with patch.object(worker,'isInterruptionRequested',side_effect=lambda:capture.call_count>=2):
                worker.run()
            tr.return_value.cached.assert_not_called()

    def test_digit_change(self):
        before=np.zeros((32,700),np.uint8)
        after=before.copy()
        after[5:25,640:644]=255
        row=[((0,0,700,32),'Price 100')]
        self.assertEqual(app.current_rows(row,before,after),[])

    def test_persistent_favorites(self):
        p=app.Panel(self.prefs)
        h=p.history
        a=('ja','fr','こんにちは','Bonjour')
        b=('en','fr','See you!','À bientôt !')
        h.add(b)
        h.bookmark(a)
        self.assertFalse(app.Panel(self.prefs).history.favorites)
        h.present()
        h.perform('filterFavorites')
        h.perform('keepFavorites')
        h.bookmark(b)
        restored=app.Panel(self.prefs).history
        self.assertEqual(restored.favorites,[a,b])
        self.assertFalse(restored.entries)
        restored.present()
        restored.perform('filterFavorites')
        restored.perform('pin')
        self.assertEqual(app.Panel(self.prefs).history.favorites,[a])
        restored.perform('keepFavorites')
        self.assertFalse(self.prefs.contains('library/favorites'))
        self.assertFalse(app.Panel(self.prefs).history.favorites)
        self.assertEqual(restored.favorites,[a])

    def test_corrupt_favorites(self):
        self.prefs.setValue('library/favorites','{')
        self.assertFalse(app.Panel(self.prefs).history.favorites)
        self.prefs.setValue('library/favorites','[null,["en","xx","x","y"],["ja","en","こんにちは","Hello"]]')
        self.assertEqual(app.Panel(self.prefs).history.favorites,[('ja','en','こんにちは','Hello')])

    def test_saved_note_scope(self):
        p=app.Panel(self.prefs)
        p.dispatch('options')
        p.dispatch('editContext')
        p.draft='リナ = Lina'
        p.dispatch('keepNotes')
        p.dispatch('dismiss')
        self.assertFalse(app.Panel(self.prefs).notes)
        p.dispatch('editContext')
        p.draft='リナ = Lina'
        p.dispatch('keepNotes')
        p.dispatch('applyContext')
        second=app.Panel(self.prefs)
        self.assertEqual(second.notes,{('one','ja','en'):'リナ = Lina'})
        second.dispatch('profile:two')
        self.assertNotIn(second.notes_key(),second.notes)
        second.dispatch('profile:one')
        second.dispatch('options')
        second.dispatch('editContext')
        self.assertTrue(second.draft_keep)
        second.dispatch('keepNotes')
        second.dispatch('applyContext')
        self.assertFalse(app.Panel(self.prefs).notes)
        self.assertEqual(second.notes[second.notes_key()],'リナ = Lina')

    def test_review(self):
        p=app.Panel(self.prefs)
        h=p.history
        for item in [('ja','fr','こんにちは','Bonjour'),('ja','fr','はい','Oui')]:
            h.bookmark(item)
        h.present()
        p.dispatch('filterFavorites')
        p.dispatch('review')
        self.assertEqual(p.page,'Review')
        self.assertFalse(p.fields()['back'])
        p.dispatch('learned')
        self.assertEqual(p.review.index,0)
        first=p.review.cards[0]
        p.dispatch('flipDirection')
        self.assertEqual(p.fields()['front'],first[3])
        p.dispatch('revealCard')
        self.assertEqual(p.fields()['back'],first[2])
        p.dispatch('again')
        self.assertFalse(p.fields()['revealed'])
        self.assertEqual(p.fields()['progress'],.5)
        p.dispatch('revealCard')
        p.dispatch('learned')
        self.assertTrue(p.fields()['done'])
        p.dispatch('nextRound')
        self.assertEqual(p.review.cards,[first])
        p.dispatch('revealCard')
        p.dispatch('learned')
        self.assertTrue(p.fields()['done'])
        p.dispatch('nextRound')
        self.assertEqual(len(p.review.cards),2)
        p.dispatch('dismiss')
        self.assertTrue(p.history.filtered)
        self.assertEqual(p.page,'History')
        self.assertIsNone(p.review)

    def test_slots(self):
        p=app.Panel(self.prefs)
        z=app.QRect(30,40,300,120)
        mask=app.QRect(0,0,45,65)
        p.zones['one']=(z,[mask],True,p.screen_key())
        p.apply_slot()
        p.dispatch('profile:two')
        self.assertIsNone(p.zone)
        p.dispatch('profile:one')
        self.assertEqual(p.exclusions,[mask])
        self.assertEqual(p.zone,z)
        self.assertFalse(self.prefs.contains('zones'))
        p.dispatch('options')
        p.dispatch('saveZones')
        p.dispatch('engine:argos')
        p.dispatch('ink:box')
        p.dispatch('logHistory')
        p.history.add(('en','fr','Go','Aller'))
        self.assertFalse(p.history.entries)
        restored=app.Panel(self.prefs)
        self.assertTrue(restored.rpg)
        self.assertEqual(restored.exclusions,[mask])
        self.assertEqual(restored.motor,'argos')
        self.assertFalse(restored.compact)
        with patch.object(app.Panel,'screen_key',return_value=[0,0,800,600,3]):
            self.assertIsNone(app.Panel(self.prefs).zone)
        p.dispatch('forget')
        self.assertIsNone(app.Panel(self.prefs).zone)
        p.dispatch('saveZones')
        self.assertFalse(self.prefs.contains('zones'))

    def test_context_controls(self):
        panel=app.Panel(self.prefs)
        panel.dispatch('options')
        panel.dispatch('editContext')
        with patch.object(app.QApplication,'clipboard') as cb:
            cb.return_value.text.return_value='リナ = Lina'
            panel.dispatch('pasteNotes')
            panel.dispatch('contextMode:rpg')
            panel.dispatch('applyContext')
        self.assertEqual(panel.notes[panel.notes_key()],'リナ = Lina')
        self.assertEqual(panel.context_mode,'rpg')
        panel.dispatch('editContext')
        panel.dispatch('clearNotes')
        panel.dispatch('dismiss')
        self.assertEqual(panel.notes[panel.notes_key()],'リナ = Lina')
        panel.dispatch('dismiss')
        panel.dispatch('profile:two')
        self.assertNotIn(panel.notes_key(),panel.notes)
        panel.dispatch('profile:one')
        panel.dispatch('language:fr')
        self.assertNotIn(panel.notes_key(),panel.notes)
        self.assertFalse(app.Panel(self.prefs).notes)
        self.assertEqual(app.Panel(self.prefs).context_mode,'rpg')

    def test_notice(self):
        p=app.Panel(self.prefs)
        p.dispatch('language:ja')
        p.toggle()
        self.assertEqual(p.page,'Notice')
        p.dispatch('dismiss')
        self.assertEqual(p.page,'KotoLens')
        p.dispatch('language:es')
        p.zone=app.QRect(20,20,300,100)
        p.zones['one']=(p.zone,[],False,p.screen_key())
        with patch.object(app.langs,'missing',return_value=['en_es']):
            p.toggle()
            self.assertTrue(p.fields()['confirm'])
            p.dispatch('dismiss')
            self.assertIsNone(p.live)

    def test_recent_ocr(self):
        reader=engine.Reader()
        frame=dialogue('こんにちは。')[:,:,:3].copy()
        with patch.object(reader,'scan',return_value=[(0,0,40,40,'こんにちは。')]) as scan:
            reader.read(frame).clear()
            self.assertTrue(reader.read(frame.copy()))
            self.assertEqual(scan.call_count,1)
            for i in range(1,27):
                frame[0,0,0]=i
                reader.read(frame)
            self.assertEqual(scan.call_count,27)
            self.assertEqual(len(reader.recent),24)

    def test_reuse(self):
        session=app.Session()
        reader,tr=session.load('en','fr',False,True)
        self.assertEqual((reader,tr),session.load('en','fr',False,True))
        self.assertIsNot(session.load('ja','en',False,True)[0],reader)

    def test_multilingual_batch(self):
        model=engine.translator_for('en','fr')
        texts=['Open the door!','Where is the castle?', 'Open the door!', '123']
        with patch.object(model.steps[0],'many',wraps=model.steps[0].many) as batch:
            result=model.many(texts)
            self.assertIn('porte',result[0])
            self.assertIn('château',result[1])
            self.assertEqual(result[0],result[2])
            self.assertEqual(result[-1],'')
            self.assertEqual(model.many(texts),result)
            batch.assert_called_once_with(texts[:2])

    def test_history(self):
        panel=app.Panel(self.prefs)
        h=panel.history
        for i in range(55):
            for _ in range(2):
                h.add(('en','fr',str(i),'Réponse '+str(i)))
        self.assertEqual(len(h.entries),50)
        h.present()
        h.perform('older')
        self.assertEqual(h.fields()['original'],'53')
        h.perform('copyResult')
        self.assertEqual(qt.clipboard().text(),'Réponse 53')
        h.perform('erase')
        self.assertEqual(len(h.entries),50)
        h.perform('erase')
        self.assertTrue(h.fields()['empty'])
        h.perform('dismiss')

    def test_bookmarks(self):
        p=app.Panel(self.prefs)
        h=p.history
        item=('ja','fr','こんにちは','Bonjour')
        h.add(item)
        h.present()
        h.perform('pin')
        self.assertEqual(h.bookmark(item),"Déjà en favori")
        for i in range(60):
            h.add(('en','fr',str(i),str(i)))
        self.assertNotIn(item,h.entries)
        h.perform('filterFavorites')
        self.assertEqual(h.fields()['original'],item[2])
        h.perform('copyList')
        self.assertEqual(qt.clipboard().text(),'[Japonais → Français]\nこんにちは\nBonjour')
        h.perform('erase')
        h.perform('filterFavorites')
        self.assertFalse(h.confirm)
        h.perform('erase')
        h.perform('erase')
        self.assertFalse(h.entries)
        self.assertEqual(h.favorites,[item])
        h.perform('filterFavorites')
        h.perform('pin')
        self.assertTrue(h.fields()['empty'])
        self.assertEqual(h.index,0)

    def test_freeze_and_resume(self):
        p=app.Panel(self.prefs)
        p.live=app.Live({},False,False,False)
        p.record=False
        a=('ja','fr','こんにちは','Bonjour')
        b=('ja','fr','はい','Oui')
        p.freeze()
        self.assertEqual(p.live.generation,0)
        p.display([], "Test",0,a)
        p.dispatch('freeze')
        self.assertEqual(p.fields()['freezeLabel'],'Reprendre')
        p.display([], "Late",0,b)
        p.dispatch('copyLive')
        self.assertEqual(qt.clipboard().text(),'Bonjour')
        p.dispatch('bookmarkLive')
        self.assertEqual(p.history.favorites,[a])
        self.assertFalse(p.history.entries)
        p.dispatch('freeze')
        p.display([], "Stale",0,a)
        self.assertIsNone(p.current)
        p.display([], "Fresh",2,b)
        self.assertEqual(p.current,b)

    def test_frozen_worker(self):
        worker=app.Live({},False,False,False)
        worker.generation=1
        with patch.object(app,'Reader'), patch.object(app,'Translator'), patch.object(app.mss,'mss') as grab:
            with patch.object(worker,'isInterruptionRequested',side_effect=[False,False,True]):
                worker.run()
            grab.return_value.__enter__.return_value.grab.assert_not_called()

    def test_play_keys(self):
        p=app.Panel(self.prefs)
        with patch.object(app,'user',create=True) as win:
            win.RegisterHotKey.side_effect=lambda hwnd,i,mods,vk:i!=5
            keys=app.Keys(p)
            self.assertEqual(keys.ids,[1,2,3])
            keys.enable_play(True)
            self.assertEqual(keys.ids,[1,2,3,4,6,7])
            self.assertNotIn('Copier',keys.hint())
            keys.enable_play(False)
            self.assertEqual(keys.ids,[1,2,3])
            self.assertEqual(win.UnregisterHotKey.call_count,3)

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
        img=layer.grab().toImage().convertToFormat(QImage.Format_ARGB32)
        alpha=np.frombuffer(img.bits(),np.uint8).reshape(104,740,4)[:,:,3]
        self.assertTrue(alpha[30:68,40:200].any())
        self.assertFalse(alpha[:,300:].any())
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
        panel=app.Panel(self.prefs)
        panel.rpg=False
        panel.dispatch('options')
        panel.dispatch('protect')
        self.assertTrue(panel.fields()['lockJoin'])
        panel.dispatch('dismiss')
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
        panel.dispatch('options')
        panel.dispatch('protect')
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

    def test_compact(self):
        for base,letter in [(18,240),(238,20)]:
            crop=np.full((42,220,3),base,np.uint8)
            for x in range(10,215,26):
                crop[10:30,x:x+3]=letter
                crop[14:18,x-4:x+11]=letter
            img=app.glyph_patch(crop,(base,)*3,(letter,)*3)
            alpha=np.frombuffer(img.bits(),np.uint8).reshape(42,220,4)[:,:,3]
            self.assertTrue((alpha[crop[:,:,0]==letter]==255).all())
            self.assertLess(np.count_nonzero(alpha),alpha.size*.4)
            self.assertEqual(alpha[0,0],0)
            layer=app.Layer()
            layer.resize(350,70)
            layer.rows=[((35,12,255,54),'Save game',img,(letter,)*3)]
            result=layer.grab().toImage().convertToFormat(QImage.Format_ARGB32)
            painted=np.frombuffer(result.bits(),np.uint8).reshape(70,350,4)[:,:,3]
            self.assertFalse(painted[:,255:].any())
            self.assertFalse(painted[:,:35].any())
            self.assertTrue(painted[20:40,52:100].any())

    def test_compact_margins(self):
        rect=app.ink_bounds((25,15,155,55),[(25,55,180,95,'次へ')],200,100,[(0,0,24,80)])
        self.assertGreaterEqual(rect[0],24)
        self.assertLessEqual(rect[3],55)

    def test_reliability(self):
        self.assertFalse(engine.faithful('装備できません。','You can equip this.'))
        self.assertTrue(engine.faithful('装備できません。',"You can't equip this."))
        self.assertFalse(engine.faithful('体力20/100','HP 100/20'))
        self.assertFalse(engine.faithful('攻撃力-5%','Attack +5%'))
        self.assertTrue(engine.faithful('体力50%','Santé 50 %'))
        self.assertEqual(engine.lookup('この武器はまだ装備できません。',True),
                         'Tu ne peux pas encore équiper cette arme.')

    @unittest.skipUnless((engine.ROOT / 'fugu/model.bin').exists(), 'FuguMT optional')
    def test_batch(self):
        sources=['君を信じている。','戻る','君を信じている。','早く逃げろ！']
        for french in (False,True):
            tr=engine.Translator(french)
            with patch.object(tr.direct,'batch',wraps=tr.direct.batch) as batch:
                results=tr.many(sources)
                self.assertEqual(tr.many(sources),results)
                batch.assert_called_once_with([sources[0],sources[-1]])
            self.assertEqual(results[0],results[2])
            self.assertEqual(results[1],'Retour' if french else 'Back')
            self.assertTrue(all(results))

    def test_french(self):
        tr=app.Translator(True)
        self.assertEqual(tr.cached('こんにちは。'),'Bonjour.')
        tr.cached('こんにちは。')
        self.assertEqual(tr.cached.cache_info().hits,1)

if __name__=='__main__':
    unittest.main()
