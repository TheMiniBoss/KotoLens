# KotoLens

Traducteur local de dialogues pour Windows 11 x64. La traduction se superpose à la zone sélectionnée sur l'écran principal. Le mode Argos fonctionne hors ligne, sans compte ni quota.

## [KotoLens 1.0.0 pour Windows](https://github.com/TheMiniBoss/KotoLens/releases/tag/v1.0.0)

- Depuis la version 0.4.0, ouvre **Mises à jour** et choisis **Télécharger**.
- Depuis 0.2.0, 0.2.1 ou 0.3.0, ferme le programme et lance **KotoLens-Update-1.0.0.exe**.
- Pour une première installation, utilise **KotoLens-Setup.exe**. Le ZIP reste disponible en version portable.

La version Windows inclut BIZ UDGothic sous licence SIL OFL 1.1 pour afficher le japonais dans Veka. Pour les sources, lance `python installer/font.py`.

### Traduction en jeu

- **Réglages → Affichage → Sous-titres** garde les textes d’origine visibles. La traduction apparaît juste au-dessus ou au-dessous de la sélection. Laisse au moins 62 pixels libres de ce côté. Pour RPG Maker, inclus le portrait et les choix dans la zone puis protège-les avec les cadres orange. Vérifie que le bandeau ne cache rien en dehors de la zone. **Alt + H** le masque.
- **Direct** privilégie la réactivité. **Stable** vérifie la zone du texte après au moins 85 ms pour éviter de traduire des fragments en cours de frappe. **Éco** espace les captures pour réduire la charge. Le réglage se trouve dans **Réglages → Rythme**.
- **Ctrl + Alt + R** efface le contexte récent, quitte le gel et relit la zone, sans toucher au lexique. Utilise ce raccourci quand tu changes de scène.
- Avec le contexte **Auto** ou **RPG**, le lexique japonais sert aussi pour des achats, du butin et des messages de combat en anglais ou en français. Avec `リナ = Lina`, « リナのHPが１２０回復した！ » devient « Lina récupère 120 PV ! ». Les formulations inconnues passent au moteur local.
- Les petites modifications de nombres sur de longues lignes sont mieux détectées. KotoLens réutilise le rendu des lignes inchangées et évite les requêtes Ollama en double dans une même image.

### Raccourcis en jeu et favoris

- **Ctrl + Alt + F** fige la traduction en cours et suspend la capture. Le jeu continue. Répète le raccourci pour relire l’écran et reprendre. **Alt + H** masque le texte sans interrompre la capture.
- **Ctrl + Alt + C** copie la traduction affichée.
- **Ctrl + Alt + B** épingle la réplique et sa traduction. Cette action manuelle fonctionne même si l’historique automatique est désactivé.

Ces raccourcis sont réservés uniquement pendant la traduction. Si un autre programme en utilise un, ouvre KotoLens via la barre des tâches pour utiliser les boutons du direct.

Après une pause avec **Alt + T**, ouvre **Historique** et active **Favoris**. Tu peux conserver jusqu’à 100 favoris en mémoire, indépendamment des 50 derniers dialogues. **Copier la liste** copie les deux langues de chaque entrée de la liste affichée. **Effacer** demande confirmation et ne supprime que la liste sélectionnée. À la fermeture, seuls les favoris dont la sauvegarde est activée sont conservés. Le presse-papiers de Windows reste indépendant.

### Contexte du jeu

Dans **Réglages → Contexte du jeu**, **Auto** utilise les lignes voisines et les dernières répliques pour certains choix ambigus. Par exemple, « やめる » devient « Leave shop » dans un menu d’achat et « Cancel » avec les commandes de combat. **RPG** ajoute des termes de jeu de rôle. **Non** désactive le contexte et le lexique. Le choix du mode vaut pour toutes les zones.

Copie tes notes, ouvre **Coller des notes**, vérifie l’aperçu puis clique sur **Appliquer**. Exemple pour le japonais vers l’anglais, avec une entrée par ligne et 600 caractères au total.

    リナ = Lina
    月の剣 = Moonblade
    Lina is a mage searching for her brother.

Le lexique reconnaît les lignes entières et certains noms en tête de réplique. Les notes libres servent uniquement au moteur local **Ollama** avec `qwen2.5:3b`. Les notes sont séparées par zone et par paire de langues. Elles restent temporaires par défaut. Pour changer de jeu dans la même zone, efface les notes ou remplace-les, puis applique la modification.

La mémoire de conversation est distincte de l’historique. Elle conserve au maximum trois échanges et repart à zéro à la reprise, au changement de fenêtre ou après 45 secondes sans nouvelle réplique. Elle peut aussi se vider sur des indices de changement de menu. Le moteur lit le texte reconnu à l’écran, sans accéder aux fichiers ni à la mémoire du jeu.

Les règles locales ciblent surtout le japonais vers l’anglais ou le français et l’anglais vers le français. Avec Ollama, les sept langues bénéficient du contexte dans la requête locale, au prix d’un délai possible. Les réponses incertaines peuvent encore contenir des erreurs. En cas de panne du serveur, la traduction embarquée prend le relais.

### Panneau compact

Choisis les langues, puis **Choisir la zone**. Après une pause avec **Alt + T**, sélectionne **1**, **2** ou **3** pour changer de zone. Chaque emplacement garde son cadre et ses protections RPG Maker. **Modifier** ou **Alt + S** redessine la zone active.

Ouvre **Réglages** avec **Ctrl + ,** pour changer le moteur, le masquage, le mode RPG Maker ou le regroupement des lignes. **Échap** revient au panneau principal. Les flèches gauche et droite parcourent l’historique.

La conservation des zones au redémarrage est désactivée par défaut. Si tu l’actives, KotoLens enregistre les coordonnées et les protections, jamais les images. Il ignore les zones si la résolution ou la mise à l’échelle de l’écran principal a changé. Vérifie la position du jeu avant de relancer la traduction. Désactive l’historique pour arrêter d’ajouter des répliques. Utilise **Effacer** pour supprimer les anciennes.

### Historique et performances

Après une pause avec **Alt + T**, ouvre **Historique** pour parcourir les 50 derniers dialogues et copier l’original ou la traduction. Les répétitions consécutives sont regroupées. L’historique reste en mémoire jusqu’à la fermeture de KotoLens. **Effacer** vide aussi les caches de la session. Le presse-papiers de Windows reste indépendant.

KotoLens réutilise les modèles à la reprise et reconnaît les 24 dernières images déjà lues grâce à leur empreinte. Les nouvelles lignes sont traitées par lots avec Argos sur les parcours multilingues. Après une traduction lente, KotoLens vérifie si le dialogue est toujours à l’écran avant de l’afficher.

### Langues et interface

Choisis la source et la traduction dans les deux menus Veka. **Inverser** échange les langues. La dernière paire valide est mémorisée. Les sept langues sont le japonais, l’anglais, le français, l’espagnol, l’allemand, l’italien et le portugais.

Le mode **Auto** utilise FuguMT pour le japonais vers l’anglais et Argos pour les autres étapes. Le passage par l’anglais peut réduire la précision. Japonais → anglais, japonais → français et anglais → français fonctionnent immédiatement. Pour les autres paires, accepte le téléchargement des modèles Argos à la première utilisation. Ils restent dans `%LOCALAPPDATA%\KotoLens\languages` après désinstallation. Seuls les modèles sont téléchargés, aucun texte du jeu n’est envoyé.

Les réglages, les confirmations, l’historique et les mises à jour utilisent le même panneau Veka.

### Mises à jour intégrées

Arrête la traduction avec **Alt + T** si elle est active. Clique sur **Mises à jour** dans le panneau Veka. La recherche inclut les préversions GitHub. Tu peux activer **Vérifier au démarrage** pour afficher la disponibilité des prochaines versions. Cette option est désactivée par défaut.

Choisis **Télécharger**, puis **Fermer et installer**. KotoLens contrôle la taille et l’empreinte SHA-256 publiées par GitHub et ouvre l’assistant dans le dossier actuel. Les modèles sont conservés. Les exécutables ne sont pas signés.

Le panneau [KotoLens.vk](KotoLens.vk) est rendu par [Veka](https://github.com/TheMiniBoss/Veka) en mode hôte. Le segment **Caractères** active le masquage local des traits. Le mode **Bloc** reste disponible pour les fonds difficiles. Active **RPG Maker** et sélectionne les zones à protéger manuellement si nécessaire. Voir le [guide](LIRE-MOI.txt).

## Lancer depuis les sources

Pour l’interface Veka, copie la bibliothèque Windows x64 `KotoLens/veka.dll` du [ZIP portable 0.5.0](https://github.com/TheMiniBoss/KotoLens/releases/download/v0.5.0/KotoLens-Win11.zip) à côté de `KotoLens.vk`. La distribution Windows l’inclut. La bibliothèque est indispensable. Toutes les commandes sont définies en Veka. Qt assure l’hébergement de la fenêtre, les événements système et la composition des images de traduction.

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
| [Reconnaissance latine](https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.10.0/onnx/PP-OCRv5/rec/latin_PP-OCRv5_rec_mobile.onnx) | Renommer en `models/latin.onnx` |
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

### Réviser et conserver ses favoris

Ouvre **Historique**, active **Favoris**, puis choisis **Réviser**. Les cartes sont mélangées. Active **Traduction en premier** pour travailler en sens inverse. **Espace** révèle la réponse, **←** marque la carte à revoir et **→** la classe comme acquise. À la fin, **Espace** relance uniquement les cartes à revoir ou toute la série si elle est réussie. **Échap** revient aux favoris. Le score reste temporaire.

Deux sauvegardes locales facultatives sont désactivées par défaut.

- **Historique → Favoris → Garder sur ce PC** conserve les favoris actuels et futurs. Désactive cette option pour retirer la copie locale tout en gardant les favoris de la session.
- **Réglages → Contexte du jeu → Garder ces notes sur ce PC → Appliquer** conserve le lexique et les notes de la zone et de la paire de langues actives. Décoche puis applique pour retirer la sauvegarde correspondante.

Les données choisies sont en clair dans les paramètres Windows du compte, sous `HKEY_CURRENT_USER\Software\KotoLens\KotoLens`. L’historique automatique et la mémoire de conversation restent temporaires. La désinstallation peut laisser les paramètres du compte en place.

