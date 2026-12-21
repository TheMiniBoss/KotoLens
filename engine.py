from pathlib import Path
from functools import lru_cache
import http.client
import json
import re
import sys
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


class Model:
    def __init__(self, path):
        self.tokenizer = sp.SentencePieceProcessor(model_file=str(ROOT/path/'sentencepiece.model'))
        self.translator = ctranslate2.Translator(str(ROOT/path/'model'),device="cpu",
                                                compute_type="int8",intra_threads=4)

    def __call__(self, text):
        pieces = self.tokenizer.encode(text,out_type=str)
        result = self.translator.translate_batch([pieces],beam_size=2,max_decoding_length=128,
                                                 no_repeat_ngram_size=4)[0]
        return "".join(result.hypotheses[0]).replace("▁", " ").strip()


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
    def __init__(self, french=False, use_llm=False):
        self.llm = use_llm
        self.french = french
        self.en = Model('ja_en')
        self.fr = Model('translate-en_fr-1_9') if french else None
        self.cached = lru_cache(512)(self.translate)

    def translate(self, text):
        if self.llm:
            try:
                result = ollama(text,'French' if self.french else 'English')
                if result:
                    return result
            except (OSError,ValueError,KeyError,http.client.HTTPException):
                pass
            self.llm = False
        english = self.en(text)
        return self.fr(english) if self.fr and english else english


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
