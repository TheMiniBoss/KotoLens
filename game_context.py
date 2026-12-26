"""Ephemeral context for one capture run. Only displayed text feeds the next turn."""
from collections import deque
import http.client
import re
import time
import unicodedata

import engine
from languages import PROMPT

# Strong cues only. Bare ambiguous words are deliberately not triggers.
SCENES = {
    'shop': r'購入|売却|所持金|買う|売る|いらっしゃいませ|何を買|お買い上げ|武器屋|道具屋|\b(?:shop|buy|sell|merchant|price|gold owned)\b',
    'battle': r'ダメージ|攻撃|防御|戦闘|魔物|敵が|逃げる|\b(?:attack|defend|flee|battle|enemy|damage)\b',
    'save': r'セーブ|ロード|上書き|保存先|\b(?:save game|load game|save data|save file|overwrite)\b',
    'inn': r'宿屋|一泊|泊まり|お泊まり|\b(?:inn|spend the night|stay overnight)\b',
    'magic': r'魔法|呪文|魔力|詠唱|\b(?:magic|mana|spells|spellbook)\b',
    'party': r'仲間|編成|隊列|メンバー|\b(?:members|formation|teammates)\b',
}
RESET = re.compile(r'^(?:タイトルに戻る|ゲームオーバー|ニューゲーム|game over|new game|return to title)$',re.I)
# (Japanese label, English rendering, French rendering)
TERMS = {
    'shop': [('やめる','Leave shop','Quitter la boutique'),('戻る','Back','Retour'),
             ('決定','Confirm','Confirmer'),('いくら','How much','Combien'),
             ('売る','Sell','Vendre'),('買う','Buy','Acheter'),('個数','Quantity','Quantité'),
             ('所持数','In inventory','En stock'),('合計','Total','Total')],
    'battle': [('やめる','Cancel','Annuler'),('守る','Defend','Se défendre'),
               ('ためる','Charge','Charger'),('逃走','Flee','Fuir'),('技','Skills','Compétences'),
               ('回復','Heal','Soigner'),('敵全体','All enemies','Tous les ennemis'),
               ('助けて','Help me','Au secours')],
    'save': [('やめる','Cancel','Annuler'),('記録する','Save game','Sauvegarder'),
             ('消す','Delete','Supprimer'),('上書き','Overwrite','Écraser')],
    'inn': [('休む','Rest','Se reposer'),('泊まる','Stay the night','Passer la nuit'),
            ('やめる','Never mind','Laisser tomber')],
    'magic': [('唱える','Cast','Lancer'),('術','Spell','Sort'),('消費','Cost','Coût')],
    'party': [('外す','Remove','Retirer'),('並び替え','Formation','Formation'),
              ('入れ替え','Swap','Permuter'),('パーティー','Party','Équipe')],
    'rpg': [('勇者','Hero','Héros'),('魔王','Demon King','Roi démon'),
            ('村人','Villager','Villageois'),('宝箱','Treasure chest','Coffre'),
            ('装備','Equipment','Équipement'),('仲間','Allies','Alliés'),
            ('パーティー','Party','Équipe'),('呪文','Spell','Sort'),('回復','Heal','Soigner')],
}
EN_FR = {
    'battle': {'guard':'Se défendre','miss':'Raté','critical':'Coup critique','run':'Fuir'},
    'shop': {'change':'Monnaie','leave':'Sortir','back':'Retour','sold out':'Épuisé'},
    'save': {'slot':'Emplacement','load':'Charger','save':'Sauvegarder','empty':'Vide'},
    'party': {'leave':'Quitter le groupe','leader':'Chef du groupe'},
    'magic': {'cast':'Lancer','spell':'Sort','light':'Lumière'},
    'inn': {'stay':'Passer la nuit','rest':'Se reposer'},
}


def norm(text):
    return unicodedata.normalize("NFKC",text).strip().casefold()


def scene_of(texts):
    joined='\n'.join(texts)
    scores={name:len(re.findall(rx,joined,re.I)) for name,rx in SCENES.items()}
    top=max(scores.values())
    return next(k for k,v in scores.items() if v==top) if top and list(scores.values()).count(top)==1 else ''


def glossary(notes):
    pairs={}
    for line in notes.splitlines():
        key,sep,value=line.partition('=')
        key,value=norm(key),value.strip()
        if (sep and 0<len(key)<=64 and len(value)<=100 and engine.usable(key)
                and engine.usable(value) and engine.same_amounts(key,value)):
            pairs[key]=value
    return pairs


# Composable messages use only known nouns. Unknown names go to the model intact.
NOUNS={
    'ポーション':('Potion','Potion'), 'ハイポーション':('Hi-Potion','Super potion'),
    '薬草':('Medicinal herb','Herbe médicinale'), '毒消し':('Antidote','Antidote'),
    '鉄の剣':('Iron sword','Épée de fer'), '木の盾':('Wooden shield','Bouclier en bois'),
    '鍵':('Key','Clé'), '宝箱':('Treasure chest','Coffre'),
    'スライム':('Slime','Slime'), 'ゴブリン':('Goblin','Gobelin'),
}
EVENTS=[
    (r'(.+?)を([0-9,]+)個(?:手に入れた|入手した)', 'Obtained {0} × {1}', 'Butin : {0} × {1}'),
    (r'(.+?)を(?:手に入れた|入手した)', 'Obtained {0}', 'Butin : {0}'),
    (r'(.+?)を([0-9,]+)gで買いますか', 'Buy {0} for {1} G', 'Acheter {0} pour {1} G'),
    (r'(.+?)を([0-9,]+)gで売りますか', 'Sell {0} for {1} G', 'Vendre {0} pour {1} G'),
    (r'(.+?)を使いますか', 'Use {0}', 'Utiliser {0}'),
    (r'(.+?)を捨てますか', 'Discard {0}', 'Jeter {0}'),
    (r'(.+?)を装備しますか', 'Equip {0}', 'Équiper {0}'),
    (r'(.+?)が仲間になった', '{0} joined the party', '{0} rejoint le groupe'),
    (r'(.+?)が現れた', '{0} appeared', '{0} apparaît'),
    (r'(.+?)の攻撃', '{0} attacks', '{0} attaque'),
    (r'(.+?)(?:は|が)([0-9,]+)のダメージを受けた', '{0} took {1} damage', '{0} subit {1} dégâts'),
    (r'(.+?)に([0-9,]+)のダメージを与えた', 'Dealt {1} damage to {0}', '{0} subit {1} dégâts'),
    (r'(.+?)のhpが([0-9,]+)回復した', '{0} recovered {1} HP', '{0} récupère {1} PV'),
    (r'(.+?)はレベル([0-9,]+)になった', '{0} reached level {1}', '{0} passe au niveau {1}'),
]


def game_event(base,french,terms):
    for pattern,en,fr in EVENTS:
        match=re.fullmatch(pattern,base)
        if match:
            name=match[1].strip('「」『』 ')
            label=terms.get(norm(name)) or NOUNS.get(name,('',''))[int(french)]
            if label:
                amounts=match.groups()[1:]
                if french:
                    amounts=[re.sub(r'(?<=\d),(?=\d{3}(?:,|$))',' ',n) for n in amounts]
                result=(fr if french else en).format(label,*amounts)
                if engine.same_amounts(base,result):
                    return result
    return ''


def spoken(text):
    return re.sub(r'^(?:【[^】]{1,24}】|[^：「]{1,24}[:：「])','',text).strip('「」『』 ')


class GameContext:
    def __init__(self,source,target,mode='auto',notes='',use_llm=False):
        self.source,self.target,self.mode=source,target,mode
        self.notes=notes[:600]
        self.terms=glossary(self.notes)
        self.llm=use_llm
        self.turns=deque(maxlen=3)
        self.reset()

    def reset(self):
        self.turns.clear()
        self.previous=()
        self.results=()
        self.last_time=None
        self.scene=''

    def commit(self,texts,translations):
        """Called only after checking for stale overlays and excluding protected areas."""
        if not texts:
            self.previous=()
            return
        current=tuple(texts)
        if current==self.previous:
            return
        self.previous=current
        self.results=tuple(translations)
        self.last_time=time.monotonic()
        turn=('\n'.join(texts)[:320],'\n'.join(translations)[:320])
        if self.turns:
            old=self.turns[-1][0]
            if old==turn[0]:
                return
            if turn[0].startswith(old) and not old.endswith(('。','?','!','？','！','.')):
                self.turns.pop()
        self.turns.append(turn)

    def local(self,text):
        key=norm(text)
        if key.startswith("【") and key.endswith("】") and key[1:-1] in self.terms:
            return self.terms[key[1:-1]]
        if key in self.terms:
            return self.terms[key]
        base=key.rstrip('.。!?').strip()
        suffix=key[len(base):].strip().replace('。','.')
        if self.target=='fr' and suffix.startswith(('!','?')):
            suffix=' '+suffix
        if base in self.terms:
            return self.terms[base]+suffix
        if (self.source,self.target) not in (('ja','en'),('ja','fr'),('en','fr')):
            return ''
        french=self.target=='fr'
        # Short replies that change meaning depending on the preceding question.
        prior=self.turns[-1][0] if self.turns else ''
        if self.source=='ja' and prior and '\n' not in prior:
            prior=spoken(prior)
            if '?' not in suffix and re.search(r'(準備はいい(?:か|ですか)?|準備できた)[?？]$',prior):
                if base in ('うん','いいよ'):
                    return ('Oui, on peut y aller' if french else "I'm ready")+suffix
            if '?' not in suffix and re.search(r'(一緒に行く|一緒に行かない|一緒に行きませんか)[?？]$',prior):
                if base in ('うん','いいよ'):
                    return ('Oui, allons-y' if french else "Sure, let's go")+suffix
            if base in ('大丈夫','大丈夫です') and re.search(r'(大丈夫(?:です)?か?|怪我はないか?|けがはないか?)[?？]$',prior):
                if '?' not in suffix:
                    return ('Je vais bien' if french else "I'm fine")+suffix
            if base in ('まだ','まだです') and re.search(r'(終わった|終わりましたか|準備できた|着いた|できた)[?？]$',prior):
                if '?' not in suffix:
                    return ('Pas encore' if french else 'Not yet')+suffix
        for scene in (self.scene,'rpg' if self.mode=='rpg' else ''):
            if self.source=='en' and base in EN_FR.get(scene,{}):
                return EN_FR[scene][base]+suffix
            for ja,en,fr in TERMS.get(scene,()):
                if base==(ja if self.source=='ja' else en.casefold()):
                    return (fr if french else en)+suffix
        if self.source=='ja':
            event=game_event(base,french,self.terms)
            if event:
                return event+suffix
            if self.mode=='rpg' and base in NOUNS:
                return NOUNS[base][int(french)]+suffix
            return engine.lookup(engine.clean_source(text),french)
        return ''

    def generate(self,text,neighbors):
        data=dict(scene=self.scene or ('RPG' if self.mode=='rpg' else 'game'),
                  notes=self.notes,previous=list(self.turns),
                  nearby=[s[:140] for s in neighbors if s!=text][:4])
        try:
            result=engine.ollama(text,PROMPT[self.target],PROMPT[self.source],context=data)
        except (OSError,ValueError,TypeError,KeyError,AttributeError,http.client.HTTPException):
            self.llm=False
            return ''
        if (not engine.usable(result) or len(result)>max(80,len(text)*6)
                or '\n' in result or result.startswith(('{','[','```'))
                or not engine.same_amounts(text,result)
                or any(result==answer and text!=question for question,answer in self.turns)):
            return ''
        if self.target=='ja':
            return result if engine.JP.search(result) else ''
        if self.target in ('fr','en') and not engine.faithful(text,result):
            return ''
        return result if engine.LATIN.search(result) and not engine.JP.search(result) else ''

    def translate(self,texts,model):
        if self.last_time is not None and time.monotonic()-self.last_time>45:
            self.reset()
        if not texts:
            self.previous=()
            return []
        if tuple(texts)==self.previous:
            return list(self.results)
        if any(RESET.fullmatch(norm(t).rstrip('。.!?')) for t in texts):
            self.reset()
        cue=scene_of(texts)
        if cue and self.scene and cue!=self.scene:
            self.reset()
        # Only the last accepted turn may carry a menu cue into an isolated label.
        self.scene=cue or (scene_of([self.turns[-1][0]]) if self.turns else '')
        neighbors=list(dict.fromkeys(texts))
        out=['']*len(texts)
        pending={}
        prefixes={}
        generated={}
        for i,raw in enumerate(texts):
            if not engine.usable(raw):
                continue
            if norm(raw) in self.terms:
                out[i]=self.terms[norm(raw)]
                continue
            text=raw
            # Keep speaker identity outside sentence translation.
            speaker=re.fullmatch(r'([^:：「]{1,32})(?:[:：]\s*|「)(.+?)」?',text)
            if self.source=='ja':
                speaker=re.fullmatch(r'【([^】]{1,32})】\s*「?(.+?)」?',text) or speaker
            if self.source=='ja' and not speaker:
                speaker=re.fullmatch(r'([^、]{1,16})、(.+)',text)
                if speaker and norm(speaker[1]) in self.terms:
                    prefixes[i]=self.terms[norm(speaker[1])]+', '
                    text=speaker[2]
            elif speaker and norm(speaker[1]) in self.terms:
                prefixes[i]=self.terms[norm(speaker[1])]+('：' if self.target=='ja' else ': ')
                text=speaker[2]
            value=self.local(text)
            if not value and self.llm and engine.usable(text):
                if raw not in generated:
                    generated[raw]=self.generate(text,[s for s in neighbors if s!=raw])
                value=generated[raw]
            if value:
                out[i]=value
            else:
                pending.setdefault(text,[]).append(i)
        if pending:
            values=model.many(list(pending)) if len(pending)>1 else [model.cached(next(iter(pending)))]
            for indices,value in zip(pending.values(),values):
                for i in indices:
                    out[i]=value
        return [prefixes.get(i,'')+v if v else '' for i,v in enumerate(out)]
