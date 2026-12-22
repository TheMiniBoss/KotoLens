# KotoLens

Traducteur local de dialogues japonais pour Windows 11 x64. La traduction anglaise ou française se superpose à la zone sélectionnée sur l'écran principal. Le mode Argos fonctionne hors ligne, sans compte ni quota.

## Correctif RPG Maker 0.2.1

Sur KotoLens 0.2.0, ferme l’application puis lance [le correctif visuel](https://github.com/TheMiniBoss/KotoLens/releases/download/v0.2.1/KotoLens-Correctif-0.2.1.exe). Coche **RPG Maker**, choisis la zone avec **Alt + S**, trace des rectangles sur les éléments à préserver puis appuie sur **Entrée**. Les zones protégées sont fixes. Si le jeu change de position, refais la sélection.

## Version Windows 0.2.0

[Téléchargements GitHub](https://github.com/TheMiniBoss/KotoLens/releases/tag/v0.2.0). Si tu as déjà KotoLens 0.1.0 ou 0.1.1, ferme le programme et utilise uniquement KotoLens-Update-0.2.0.exe. Pour une première installation, choisis KotoLens-Setup.exe.

## Lancer depuis les sources

Installe Python 3.12 x64 et exécute ces commandes dans PowerShell à la racine du dépôt.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Crée un dossier `models` et télécharge les quatre modèles suivants.

| Modèle | Emplacement attendu |
| --- | --- |
| [Détection PP-OCRv4](https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.4.0/onnx/PP-OCRv4/det/ch_PP-OCRv4_det_infer.onnx) | Renommer en `models/det.onnx` |
| [Reconnaissance japonaise](https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.4.0/onnx/PP-OCRv4/rec/japan_PP-OCRv4_rec_infer.onnx) | Renommer en `models/japan.onnx` |
| [Argos japonais → anglais](https://argos-net.com/v1/translate-ja_en-1_1.argosmodel) | Extraire dans `models` pour obtenir `models/ja_en/model/model.bin` |
| [Argos anglais → français](https://argos-net.com/v1/translate-en_fr-1_9.argosmodel) | Extraire dans `models` pour obtenir `models/translate-en_fr-1_9/model/model.bin` |

Pour ajouter le moteur de dialogue FuguMT (s-taka, conversion INT8 de pankotaro, [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)), copie les fichiers `model.bin`, `config.json`, `shared_vocabulary.json`, `source.spm` et `README.md` de [cette révision](https://huggingface.co/pankotaro/fugumt-ja-en-ct2-int8/tree/791ad4b3304250f06c1da4fb92258dfaf1483df4) dans `models/fugu`. Sans ces fichiers, KotoLens utilise Argos.

Les fichiers Argos sont des archives ZIP. Renomme leur extension en `.zip` si nécessaire et conserve tous les fichiers extraits, dont `sentencepiece.model`. Le modèle anglais → français est facultatif pour jouer en anglais.

```powershell
.\.venv\Scripts\python.exe app.py
```

Ouvre [Essai.html](Essai.html) dans un navigateur. Utilise **Alt + S** pour encadrer la réplique, **Alt + H** pour masquer la traduction et **Alt + T** pour arrêter ou reprendre. Privilégie le mode fenêtré sans bordure en jeu.

## Tests et version portable

Avec les deux modèles Argos, lance `.\.venv\Scripts\python.exe test_local.py`. Les tests utilisent des images simulées. La capture Windows et les raccourcis en jeu restent à vérifier sur la machine cible.

Le lanceur C et `start.py` sont destinés à la distribution portable avec Python embarqué dans `runtime`. Consulte le [guide de la version portable](LIRE-MOI.txt) pour les limites, les crédits et l'option Ollama.
