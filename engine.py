from pathlib import Path
from functools import lru_cache
import http.client
import json
import re
import sys
import unicodedata
import cv2
import numpy as np
import onnxruntime as ort
import ctranslate2
import sentencepiece as sp

ROOT = Path(__file__).resolve().parent / "models"
JP = re.compile(r"[ぁ-ヿ一-鿿]")
cv2.setNumThreads(2)


def session(name):
    opt = ort.SessionOptions()
    opt.intra_op_num_threads = 3
    opt.inter_op_num_threads = 1
    return ort.InferenceSession(str(ROOT / name), opt, providers=["CPUExecutionProvider"])


def run(model, img):
    x = img.transpose(2, 0, 1)[None].astype(np.float32) / 127.5 - 1
    return model.run(None, {model.get_inputs()[0].name: x})[0][0]


class Reader:
    def __init__(self):
        self.native = sys.platform == "win32"
        self.det = session("det.onnx")
        self.rec = session("japan.onnx")
        self.keys = [""] + self.rec.get_modelmeta().custom_metadata_map["character"].splitlines() + [" "]

    def recognize(self, crop):
        h, w = crop.shape[:2]
        width = min(1600, max(16, round(48*w/h)))
        img = cv2.resize(crop, (width, 48))
        img = cv2.copyMakeBorder(img, 0, 0, 0, max(0, 320-width), cv2.BORDER_CONSTANT, value=(127,)*3)
        p = run(self.rec, img)
        ids = p.argmax(axis=1)
        keep = (ids != 0) & (ids != np.r_[-1, ids[:-1]])
        text = "".join(self.keys[i] for i in ids[keep]).strip()
        return text, float(p.max(axis=1)[keep].mean()) if text else 0

    def scan(self, frame, enhanced):
        h,w = frame.shape[:2]
        scale = min(1.6 if enhanced else 1, (1600 if enhanced else 1152)/max(w,h))
        W,H = [max(32, round(n*scale/32)*32) for n in (w,h)]
        src = frame
        if enhanced:
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            src = cv2.cvtColor(cv2.createCLAHE(3.0).apply(gray), cv2.COLOR_GRAY2BGR)
        mask = run(self.det, cv2.resize(src,(W,H)))[0]
        contours,_ = cv2.findContours((mask > .28).astype('uint8'), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        lines = []
        for c in sorted(contours,key=cv2.contourArea,reverse=True)[:24]:
            x,y,a,b = cv2.boundingRect(c)
            if min(a,b)<3 or b>2*a or mask[y:y+b,x:x+a].mean()<.35:
                continue
            pad = .72*a*b/(a+b)
            l,t = max(0,int((x-pad)*w/W)),max(0,int((y-pad)*h/H))
            r,d = min(w,int((x+a+pad)*w/W)+1),min(h,int((y+b+pad)*h/H)+1)
            text,score = self.recognize(src[t:d,l:r])
            if score >= .57 and JP.search(text):
                lines.append((l,t,r,d,text))
        return sorted(lines,key=lambda row:row[1])

    def read(self, frame):
        lines = self.scan(frame,False)
        if not lines and self.native:
            try:
                lines = windows_ocr(frame)
                self.native = lines is not None
            except (ImportError, OSError, RuntimeError, ValueError, TypeError, AttributeError):
                self.native = False
        return lines or self.scan(frame,True)


# Reject whole results with unresolved tokens, including tokens split by OCR.
UNKNOWN = re.compile(r"(?:<|\[|&lt;)\s*u\s*n\s*k(?:nown)?\s*(?:>|\]|&gt;)|\ufffd|⁇", re.I)
DECORATION = re.compile(r"[\u2600-\u27bf\ufe0e\ufe0f\u200b-\u200d\U0001f300-\U0001faff]+")
EDGE = " \t\n「」『』【】\"♪♫★☆◆◇▼▶▷▲«»"
GLOSSARY = {
    "こんにちは": ("Hello", "Bonjour"),
    "セーブデータを上書きしますか": ("Overwrite the save data", "Écraser la sauvegarde"),
    "上書きしますか": ("Overwrite", "Écraser"),
    "セーブしますか": ("Save the game", "Sauvegarder la partie"),
    "ロードしますか": ("Load the game", "Charger la partie"),
    "セーブデータを削除しますか": ("Delete the save data", "Supprimer la sauvegarde"),
    "セーブデータをロードしますか": ("Load the save data", "Charger la sauvegarde"),
    "セーブが完了しました": ("Game saved", "Partie sauvegardée"),
    "セーブしました": ("Game saved", "Partie sauvegardée"),
    "レベルが上がった": ("Level up", "Niveau supérieur"),
    "レベルアップ": ("Level up", "Niveau supérieur"),
    "このアイテムは使えません": ("You can't use this item", "Impossible d’utiliser cet objet"),
    "お金が足りません": ("Not enough money", "Pas assez d’argent"),
    "経験値": ("EXP", "Expérience"),
    "攻撃力": ("Attack", "Attaque"),
    "防御力": ("Defense", "Défense"),
    "体力": ("Health", "Santé"),
    "魔力": ("Magic power", "Puissance magique"),
    "獲得経験値": ("EXP gained", "Expérience gagnée"),
    "所持金": ("Money", "Argent"),
    "残り時間": ("Time left", "Temps restant"),
    "難易度": ("Difficulty", "Difficulté"),
    "回復": ("Heal", "Soigner"),
    "所持数": ("Owned", "En stock"),
    "購入": ("Purchase", "Acheter"),
    "売却": ("Sell", "Vendre"),
    "仲間": ("Allies", "Alliés"),
    "勝利": ("Victory", "Victoire"),
    "敗北": ("Defeat", "Défaite"),
    "ゲームオーバー": ("Game over", "Partie terminée"),
    "もう一度": ("Try again", "Réessayer"),
    "はい": ("Yes", "Oui"),
    "いいえ": ("No", "Non"),
    "決定": ("Confirm", "Confirmer"),
    "確認": ("Confirm", "Confirmer"),
    "選択": ("Select", "Sélectionner"),
    "キャンセル": ("Cancel", "Annuler"),
    "戻る": ("Back", "Retour"),
    "閉じる": ("Close", "Fermer"),
    "開く": ("Open", "Ouvrir"),
    "次へ": ("Next", "Suivant"),
    "前へ": ("Previous", "Précédent"),
    "設定": ("Settings", "Paramètres"),
    "オプション": ("Options", "Options"),
    "環境設定": ("Preferences", "Préférences"),
    "音量": ("Volume", "Volume"),
    "言語": ("Language", "Langue"),
    "メニュー": ("Menu", "Menu"),
    "タイトルに戻る": ("Return to title", "Retour au titre"),
    "スタート": ("Start", "Démarrer"),
    "開始": ("Start", "Démarrer"),
    "新しいゲーム": ("New game", "Nouvelle partie"),
    "はじめから": ("New game", "Nouvelle partie"),
    "最初から": ("New game", "Nouvelle partie"),
    "続きから": ("Continue", "Continuer"),
    "つづきから": ("Continue", "Continuer"),
    "続ける": ("Continue", "Continuer"),
    "再開": ("Resume", "Reprendre"),
    "セーブ": ("Save", "Sauvegarder"),
    "保存": ("Save", "Sauvegarder"),
    "ロード": ("Load", "Charger"),
    "読み込む": ("Load", "Charger"),
    "削除": ("Delete", "Supprimer"),
    "スキップ": ("Skip", "Passer"),
    "終了": ("Quit", "Quitter"),
    "やめる": ("Quit", "Quitter"),
    "ゲーム終了": ("Quit game", "Quitter le jeu"),
    "ゲームを終了しますか": ("Quit the game", "Quitter le jeu"),
    "攻撃": ("Attack", "Attaquer"),
    "防御": ("Defend", "Défendre"),
    "逃げる": ("Flee", "Fuir"),
    "戦う": ("Fight", "Combattre"),
    "魔法": ("Magic", "Magie"),
    "移動": ("Move", "Se déplacer"),
    "装備": ("Equipment", "Équipement"),
    "剣を装備する": ("Equip the sword", "Équiper l’épée"),
    "スキル": ("Skills", "Compétences"),
    "アイテム": ("Items", "Objets"),
    "持ち物": ("Inventory", "Inventaire"),
    "道具": ("Items", "Objets"),
    "使う": ("Use", "Utiliser"),
    "調べる": ("Examine", "Examiner"),
    "買う": ("Buy", "Acheter"),
    "売る": ("Sell", "Vendre"),
    "話す": ("Talk", "Parler"),
    "休む": ("Rest", "Se reposer"),
    "主人公": ("Protagonist", "Personnage principal"),
    "地図": ("Map", "Carte"),
    "ありがとう": ("Thank you", "Merci"),
    "ありがとうございます": ("Thank you", "Merci beaucoup"),
    "おはよう": ("Good morning", "Bonjour"),
    "おはようございます": ("Good morning", "Bonjour"),
    "お疲れ様": ("Good work", "Bon travail"),
    "どうしたの": ("What's wrong", "Qu’est-ce qui se passe"),
    "ごめん": ("Sorry", "Pardon"),
    "助けて": ("Help me", "Au secours"),
    "誰だ": ("Who are you", "Qui es-tu"),
    "お前は誰だ": ("Who are you", "Qui es-tu"),
}


def clean_source(text):
    text = unicodedata.normalize("NFKC", text.replace("⁇", " "))
    text = DECORATION.sub("", UNKNOWN.sub(" ", text)).strip(EDGE)
    text = text.replace("!", "！").replace("?", "？")
    return re.sub(r"(?<=[ぁ-ヿ一-鿿])\s+(?=[ぁ-ヿ一-鿿])", "", text)


def usable(text):
    return (any(c.isalnum() for c in text)
            and not UNKNOWN.search(text)
            and not UNKNOWN.search(unicodedata.normalize("NFKC", text)))


# Full-line templates preserve exact amounts and avoid treating ordinary
# dialogue as combat messages.
MESSAGES = [
    (r"敵に([0-9,]+)のダメージを与えた", "Dealt {} damage to the enemy", "{} dégâts infligés à l’ennemi"),
    (r"([0-9,]+)のダメージを受けた", "Took {} damage", "{} dégâts subis"),
    (r"([0-9,]+)の経験値を獲得した", "Gained {} EXP", "{} points d’expérience gagnés"),
    (r"HPが([0-9,]+)回復した", "Recovered {} HP", "{} PV récupérés"),
    (r"レベルが([0-9,]+)に上がった", "Reached level {}", "Niveau {} atteint"),
    (r"残り([0-9]+)秒", "{} s remaining", "Temps restant : {} s"),
]


def lookup(text, french):
    text = unicodedata.normalize("NFKC", text)
    key = text.rstrip(".。!?").strip()
    suffix = text[len(key):].strip().replace("。", ".")
    if french and suffix.startswith(("!", "?")):
        suffix = " " + suffix
    if key in GLOSSARY:
        return GLOSSARY[key][int(french)] + suffix
    for pattern, en, fr in MESSAGES:
        match = re.fullmatch(pattern, key)
        if match:
            return (fr if french else en).format(*match.groups()) + suffix
    stat = re.fullmatch(r"(攻撃力|防御力|体力|魔力|経験値|獲得経験値|所持金|残り時間|所持数)\s*:?\s*([+-]?[0-9][0-9,:./]*%?)", key)
    if stat:
        label, value = stat.groups()
        return GLOSSARY[label][int(french)] + (" : " if french else ": ") + value + suffix
    return ""


class Model:
    def __init__(self, path):
        self.tokenizer = sp.SentencePieceProcessor(model_file=str(ROOT/path/'sentencepiece.model'))
        self.translator = ctranslate2.Translator(str(ROOT/path/'model'),device="cpu",
                                                compute_type="int8",intra_threads=4)

    def decode(self, pieces):
        result = self.translator.translate_batch([pieces], beam_size=2, max_decoding_length=128,
                                                 no_repeat_ngram_size=4)[0]
        return "".join(result.hypotheses[0]).replace("▁", " ").strip()

    def __call__(self, text):
        pieces = self.tokenizer.encode(text, out_type=str)
        if not pieces:
            return ""
        result = self.decode(pieces)
        if usable(result):
            return result
        # The Japanese model is sensitive to SentencePiece's initial space.
        # Retry with a different segmentation only when the first pass failed.
        if JP.search(text) and pieces[0].startswith("▁"):
            alt = pieces[1:] if pieces[0] == "▁" else ["▁", pieces[0][1:], *pieces[1:]]
            if alt and all(self.tokenizer.piece_to_id(p) != self.tokenizer.unk_id() for p in alt):
                result = self.decode(alt)
                if usable(result):
                    return result
        if not text.endswith((".", "。", "!", "?", "！", "？")):
            ending = "。" if JP.search(text) else "."
            result = self.decode(self.tokenizer.encode(text + ending, out_type=str))
            if usable(result):
                return result.removesuffix(".")
        return ""


class Fugu:
    def __init__(self):
        folder = ROOT / "fugu"
        self.tokenizer = sp.SentencePieceProcessor(model_file=str(folder / "source.spm"))
        self.translator = ctranslate2.Translator(str(folder), device="cpu",
                                                compute_type="int8", intra_threads=4)

    def __call__(self, text):
        # This Marian conversion has add_source_eos=false.
        tokens = self.tokenizer.encode(text, out_type=str) + ["</s>"]
        result = self.translator.translate_batch([tokens], beam_size=3,
            max_decoding_length=160, no_repeat_ngram_size=4)[0]
        words = "".join(result.hypotheses[0]).replace("▁", " ").strip()
        return words[:1].upper() + words[1:]


def faithful(source, result):
    if not usable(result) or re.search(r"&\s*#|<pad>|</?s>", result):
        return False
    # Prefer the original over a mistranslated count, price, HP or timer.
    def amounts(value):
        return sorted(re.findall(r"[0-9]+", re.sub(r"(?<=\d)[,\u202f](?=\d{3}\b)", "", value)))
    return amounts(source) == amounts(result)


def ollama(text, lang):
    conn = http.client.HTTPConnection('127.0.0.1',11434,timeout=15)
    try:
        body = json.dumps(dict(model='qwen2.5:3b',stream=False,options=dict(temperature=0,num_predict=150),
            messages=[dict(role='system',content=f'Translate Japanese game dialogue to {lang}. Output only the translation.'),
                      dict(role='user',content=text)]))
        conn.request('POST','/api/chat',body,{'Content-Type':'application/json'})
        response = conn.getresponse()
        data = json.loads(response.read())
        if response.status != 200:
            raise ValueError(data.get('error','Ollama'))
        return data['message']['content'].strip()
    finally:
        conn.close()


class Translator:
    def __init__(self, french=False, use_llm=False, precise=True):
        self.llm = use_llm
        self.french = french
        self.direct = None
        if precise and (ROOT / 'fugu/model.bin').is_file():
            try:
                self.direct = Fugu()
            except (RuntimeError, ValueError, OSError):
                pass
        self.en = Model('ja_en')
        self.fr = Model('translate-en_fr-1_9') if french else None
        self.cached = lru_cache(512)(self.translate)

    def translate(self, text):
        text = clean_source(text)
        if not JP.search(text):
            return ""
        entry = lookup(text, self.french)
        if entry:
            return entry
        # Translate complete sentences separately to avoid losing the second
        # sentence in a multi-line dialogue. Keep the full text for Ollama.
        if not self.llm:
            parts = re.split(r"(?<=[。！？])(?=[^。！？])", text)
            if 1 < len(parts) <= 5 and all(JP.search(part) for part in parts):
                results = [self.cached(part) for part in parts]
                if all(results):
                    return " ".join(results)
        if self.llm:
            try:
                result = ollama(text,'French' if self.french else 'English')
                if faithful(text, result):
                    return result
            except (OSError,ValueError,KeyError,http.client.HTTPException):
                self.llm = False
        prefix = ""
        name, sep, sentence = text.partition("、")
        if (sep and 1 <= len(name) <= 6 and JP.search(sentence)
                and self.en.tokenizer.unk_id() in self.en.tokenizer.encode(name)):
            prefix, text = name + ", ", sentence
        if self.direct:
            english = self.direct(text)
            if faithful(text, english):
                result = self.fr(english) if self.fr else english
                if faithful(text, result):
                    return prefix + result
        english = self.en(text)
        if not faithful(text, english):
            return ""
        result = self.fr(english) if self.fr else english
        return prefix + result if faithful(text, result) else ""


def palette(img):
    pixels = img[::2,::2,::-1].reshape(-1,3).astype(int)
    bg = np.median(pixels,axis=0)
    diff = np.abs(pixels-bg).sum(axis=1)
    fg = np.median(pixels[diff>=np.percentile(diff,92)],axis=0)
    if abs((fg-bg) @ [.299,.587,.114]) < 115:
        fg = [255]*3 if bg.mean()<135 else [14]*3
    return tuple(map(int,bg)),tuple(map(int,fg))


def windows_ocr(frame):
    from winrt.runtime import init_apartment, uninit_apartment, ApartmentType
    from winrt.windows.globalization import Language
    from winrt.windows.media.ocr import OcrEngine
    from winrt.windows.graphics.imaging import SoftwareBitmap, BitmapPixelFormat
    import winrt.windows.foundation.collections
    init_apartment(ApartmentType.MULTI_THREADED)
    try:
        engine = OcrEngine.try_create_from_language(Language('ja-JP'))
        if engine is None:
            return None
        h,w = frame.shape[:2]
        bitmap = SoftwareBitmap.create_copy_from_buffer(
            cv2.cvtColor(frame,cv2.COLOR_BGR2GRAY).tobytes(),BitmapPixelFormat.GRAY8,w,h)
        result = engine.recognize_async(bitmap).get()
        rows = []
        for line in result.lines:
            boxes = [word.bounding_rect for word in line.words]
            if boxes and JP.search(line.text):
                rows.append((max(0,int(min(b.x for b in boxes))-2),
                             max(0,int(min(b.y for b in boxes))-2),
                             min(w,int(max(b.x+b.width for b in boxes))+3),
                             min(h,int(max(b.y+b.height for b in boxes))+3),
                             line.text.replace(' ','')))
        return rows
    finally:
        uninit_apartment()
