import json
import unittest
from unittest.mock import Mock, patch

import engine
from game_context import GameContext, glossary


class TestContext(unittest.TestCase):
    def setUp(self):
        self.model = Mock()
        self.model.cached.return_value = 'Default'
        self.model.many.side_effect = lambda texts: ['Default']*len(texts)
        self.ctx = GameContext('ja','en')

    def frame(self,*texts):
        result = self.ctx.translate(texts,self.model)
        self.ctx.commit(texts,result)
        return result

    def test_composed_events(self):
        self.ctx=GameContext('ja','fr',notes='リナ = Lina\n月の剣 = Lame lunaire')
        self.assertEqual(self.frame('リナのHPが１２０回復した！','月の剣を３００Ｇで買いますか？'),
                         ['Lina récupère 120 PV !','Acheter Lame lunaire pour 300 G ?'])
        self.assertEqual(self.frame('「薬草」を３個手に入れた。','リナが仲間になった！'),
                         ['Butin : Herbe médicinale × 3.','Lina rejoint le groupe !'])
        self.assertEqual(self.frame('【リナ】「こんにちは！」'),['Lina: Bonjour !'])
        self.assertEqual(self.frame('スライムに１，２００のダメージを与えた！'),['Slime subit 1 200 dégâts !'])
        self.model.many.assert_not_called()
        self.model.cached.assert_not_called()
        self.assertEqual(self.frame('謎の箱を使いますか？'),['Default'])

    def test_battle_and_prices(self):
        self.assertEqual(self.frame('スライムに１，２００のダメージを与えた！','あと５Ｇ足りません。'),
                         ['Dealt 1,200 damage to Slime!','You need 5 more G.'])
        self.assertEqual(self.frame('スライムは１２のダメージを受けた！'),['Slime took 12 damage!'])

    def test_named_dialogue(self):
        self.ctx=GameContext('ja','en',notes='リナ = Lina\nユウ = Yu')
        self.frame('リナ「大丈夫ですか？」')
        self.assertEqual(self.frame('ユウ「大丈夫です。」'),["Yu: I'm fine."])
        self.frame('【リナ】準備できた？')
        self.assertEqual(self.frame('うん！'),["I'm ready!"])

    def test_one_prompt_per_duplicate(self):
        self.ctx=GameContext('ja','en',use_llm=True)
        with patch('engine.ollama',return_value='Over there') as ask:
            self.assertEqual(self.frame('あそこだ','あそこだ','<unk>剣'),['Over there','Over there',''])
            ask.assert_called_once()

    def test_domain_switch(self):
        self.assertEqual(self.frame('買う','売る','やめる'),['Buy','Sell','Leave shop'])
        self.assertEqual(self.frame('攻撃','防御','やめる'),['Attack','Defend','Cancel'])
        self.assertEqual(len(self.ctx.turns),1)
        self.assertEqual(self.frame('ゲームオーバー'),['Game over'])
        self.assertEqual(self.frame('やめる'),['Quit'])

    def test_followup(self):
        self.frame('もう着いた？')
        self.assertEqual(self.frame('まだ。'),['Not yet.'])
        self.assertEqual(self.frame('まだ。'),['Not yet.'])
        self.assertEqual(len(self.ctx.turns),2)
        self.frame('大丈夫ですか？')
        self.assertEqual(self.frame('大丈夫です。'),["I'm fine."])
        self.assertEqual(len(self.ctx.turns),3)
        self.ctx.reset()
        self.assertEqual(self.frame('大丈夫です。'),['Default'])

    def test_timeout_and_ignored_frame(self):
        self.ctx.translate(['もう着いた？'],self.model)
        self.assertEqual(self.frame('まだ。'),['Default'])
        self.frame('もう着いた？')
        with patch('game_context.time.monotonic',return_value=self.ctx.last_time+46):
            self.assertEqual(self.frame('まだ。'),['Default'])

    def test_custom_terms(self):
        self.ctx=GameContext('ja','fr',notes='リナ = Lina\n月の剣 = Lame lunaire')
        self.assertEqual(self.frame('リナ「こんにちは！」'),['Lina: Bonjour !'])
        self.assertEqual(self.frame('月の剣'),['Lame lunaire'])
        self.assertFalse(glossary('HP 5 = PV 15\nリナ = <unk>'))

    def test_contextual_english(self):
        self.ctx=GameContext('en','fr')
        self.assertEqual(self.frame('Attack','Guard','Run')[1:],['Se défendre','Fuir'])
        self.assertEqual(self.frame('Shop','Change','Leave')[1:],['Monnaie','Sortir'])
        self.assertEqual(self.frame('Formation','Leave')[-1],'Quitter le groupe')
        self.assertEqual(self.frame('Formation','Party')[-1],'Équipe')

    def test_rpg(self):
        self.ctx=GameContext('ja','en','rpg')
        self.assertEqual(self.frame('魔王','勇者'),['Demon King','Hero'])

    def test_ollama_payload(self):
        self.ctx=GameContext('ja','en',notes='リナ = Lina',use_llm=True)
        self.frame('こんにちは。')
        with patch('engine.http.client.HTTPConnection') as conn:
            response=conn.return_value.getresponse.return_value
            response.status=200
            response.read.return_value=b'{"message":{"content":"Are you ready?"}}'
            self.assertEqual(self.frame('準備はいいか？','はい'),['Are you ready?','Yes'])
            conn.assert_called_once_with('127.0.0.1',11434,timeout=15)
            body=json.loads(conn.return_value.request.call_args.args[2])
            data=json.loads(body['messages'][1]['content'])
            self.assertEqual(data['previous'],[['こんにちは。','Hello.']])
            self.assertEqual(data['notes'],'リナ = Lina')
            self.assertEqual(data['current'],'準備はいいか？')
            self.assertEqual(data['nearby'],['はい'])
            self.frame('準備はいいか？','はい')
            self.assertEqual(conn.call_count,1)

    def test_bad_reply(self):
        self.ctx=GameContext('ja','en',use_llm=True)
        with patch('engine.ollama',side_effect=['Costs 100 gold','<unk>',OSError()]):
            self.assertEqual(self.frame('10枚です'),['Default'])
            self.assertEqual(self.frame('お元気ですか'),['Default'])
            self.assertEqual(self.frame('誰かいるか'),['Default'])
            self.assertFalse(self.ctx.llm)

if __name__=='__main__':
    unittest.main()
