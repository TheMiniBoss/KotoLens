Correctif 1.0.1 — les libellés du sélecteur de texte sont raccourcis pour éviter un chevauchement dans les réglages.

### Installation

- Depuis la version 0.4.0, ouvre **Mises à jour** et choisis **Télécharger**.
- Depuis KotoLens 0.2.0, 0.2.1 ou 0.3.0, ferme l’application et lance **KotoLens-Update-1.0.1.exe**. Si tu utilises la version portable, choisis le dossier de KotoLens.exe.
- Pour une nouvelle installation ou une version plus ancienne, lance **KotoLens-Setup.exe**. Tu peux aussi extraire le ZIP portable.

### Traduction en jeu

- **Réglages → Texte → Sous-titres** garde les textes d’origine visibles. La traduction apparaît juste au-dessus ou au-dessous de la sélection. Laisse au moins 62 pixels libres de ce côté. Pour RPG Maker, inclus le portrait et les choix dans la zone puis protège-les avec les cadres orange. Vérifie que le bandeau ne cache rien en dehors de la zone. **Alt + H** le masque.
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

### En jeu

Le panneau est écrit en [Veka](https://github.com/TheMiniBoss/Veka). Clique sur les valeurs pour changer de langue, de moteur ou de mode de masquage. Garde **Auto** et **Lettres** pour commencer. Sélectionne la boîte de dialogue avec **Alt + S**. En mode RPG Maker, trace les zones à protéger et valide par **Entrée**.

- Les caractères japonais sont masqués localement et le texte traduit est détouré. Si le fond est complexe, le mode Bloc reste disponible.
- Traduction par lots, cache des lignes reconnues et vérifications des nombres et de certaines négations.
- Le français passe par l’anglais. Les dialogues ambigus, les noms propres et les polices stylisées peuvent encore donner des erreurs. La latence varie selon la zone et le PC.

Version Windows non signée. Le jeu en conditions réelles reste à tester. [Guide et crédits](https://github.com/TheMiniBoss/KotoLens/blob/v1.0.1/LIRE-MOI.txt).

### Réviser et conserver ses favoris

Ouvre **Historique**, active **Favoris**, puis choisis **Réviser**. Les cartes sont mélangées. Active **Traduction en premier** pour travailler en sens inverse. **Espace** révèle la réponse, **←** marque la carte à revoir et **→** la classe comme acquise. À la fin, **Espace** relance uniquement les cartes à revoir ou toute la série si elle est réussie. **Échap** revient aux favoris. Le score reste temporaire.

Deux sauvegardes locales facultatives sont désactivées par défaut.

- **Historique → Favoris → Garder sur ce PC** conserve les favoris actuels et futurs. Désactive cette option pour retirer la copie locale tout en gardant les favoris de la session.
- **Réglages → Contexte du jeu → Garder ces notes sur ce PC → Appliquer** conserve le lexique et les notes de la zone et de la paire de langues actives. Décoche puis applique pour retirer la sauvegarde correspondante.

Les données choisies sont en clair dans les paramètres Windows du compte, sous `HKEY_CURRENT_USER\Software\KotoLens\KotoLens`. L’historique automatique et la mémoire de conversation restent temporaires. La désinstallation peut laisser les paramètres du compte en place.

