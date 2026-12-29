<h1 align="center">Liaison OS for Debian</h1>
<p align="center">
  <em>Explore. Connect. Respond.</em><br>
  <em>Explorer. Connecter. Répondre.</em>
</p>

<p align="center">
  <a href="https://liaisonos.com"><img src="https://img.shields.io/badge/Version-3.0-f59e0b?style=for-the-badge" alt="Version 3.0"></a>
  <a href="https://liaisonos.com/download"><img src="https://img.shields.io/badge/T%C3%A9l%C3%A9charger-ISO-22c55e?style=for-the-badge" alt="Télécharger l'ISO"></a>
  <a href="https://opensource.org/licenses/MS-PL"><img src="https://img.shields.io/badge/Licence-Ms--PL-3b82f6?style=for-the-badge" alt="Licence Ms-PL"></a>
  <a href="https://va2ops.ca"><img src="https://img.shields.io/badge/Auteur-va2ops.ca-8b5cf6?style=for-the-badge" alt="Auteur"></a>
</p>

<p align="center">
  Une distribution Linux bilingue (FR/EN) basée sur Debian, conçue pour les communications d'urgence radioamateur.<br>
  Démarrez sur USB, branchez votre radio, et vous êtes en ondes — avec JS8Call, Pat-Winlink, VARA, VarAC, YAAC, fldigi et un plugin SAR pour YAAC prêts à l'emploi.
</p>

---

## Français | English

<table>
<tr>
<td width="50%" valign="top">

<h3>Français</h3>

<p>LiaisonOS (FR/EN) basée sur Debian pour radioamateurs.</p>

<p><strong>Mainteneur :</strong> <a href="https://va2ops.ca/fr/">Sylvain Deguire (VA2OPS)</a></p>

<p>
📖 <a href="FUTURES_fr.md">Documentation</a><br>
💾 <a href="https://liaisonos.com/download">Téléchargements ISO</a><br>
⚠️ <a href="DISCLAIMER.md">Avis de non-responsabilité</a>
</p>

</td>
<td width="50%" valign="top">

<h3>English</h3>

<p>LiaisonOS (EN/FR) Debian-based Linux for Ham Radio.</p>

<p><strong>Maintainer:</strong> <a href="https://va2ops.ca">Sylvain Deguire (VA2OPS)</a></p>

<p>
📖 <a href="FUTURES.md">Documentation</a><br>
💾 <a href="https://liaisonos.com/download">ISO Downloads</a><br>
⚠️ <a href="DISCLAIMER.md">Disclaimer</a>
</p>

</td>
</tr>
</table>

---

## ✨ Nouveautés de la version 3.0

### 📻 Le Pool de radios — deux radios, deux modes, en même temps

- **Fini la seule « radio active »** — liez chaque poste à son propre adaptateur USB et chaque mode tourne sur une radio capable de faire le travail
- **Testé sur le terrain deux à la fois** — deux WSJT-X, deux JS8Call et deux réseaux Mesh25 distincts, chacun avec ses réglages, ses journaux et son historique
- **Une règle de bandes qui protège vos radios** — cochez HF, VHF ou UHF pour chaque radio ; un mode qui demande une autre bande refuse d'y démarrer et dit pourquoi
- **Mesh25, deux réseaux sur un ordinateur** — chaque réseau garde son historique, ses compteurs, sa carte et son suivi ; le courrier est conservé par indicatif

### 🎛️ Configuration Radio — une nouvelle application native, rebâtie autour de la vérité

- **Une application native LiaisonOS qui suit votre matériel en direct** — branchez ou débranchez un adaptateur et la liste de vos radios change aussitôt, sans bouton de rechargement
- **Une radio est reconnue par son adaptateur**, pas par un numéro de port qui change selon l'ordre de branchement
- **« Connectée » veut dire connectée** — une radio dont le périphérique manque est désactivée sur-le-champ et ne peut pas être réactivée tant que son périphérique n'est pas là
- **Un adaptateur appartient à une seule radio** — l'application demande avant de retirer quoi que ce soit à une radio
- **Les tests CAT et PTT visent le poste exact que vous avez choisi** — tester une radio ne fait jamais émettre une autre, et le PTT se relâche tout seul après 10 secondes
- **Niveaux audio bien visibles** — les vraies valeurs appliquées, sans rien de caché dans un script à part
- **Bouton Rapport de diagnostic** — écrit ce qu'il a trouvé dans un fichier de vos Documents, sans terminal

### 🧭 Votre radio reste où vous l'avez laissée

- **Démarrer un mode ne déplace plus la radio** — la bascule de VFO qui envoyait les postes de type FT-817/857/897 sur une autre fréquence à chaque démarrage de mode a disparu
- **L'ancien QSY automatique au démarrage d'un mode est retiré**
- **Rien ne démarre tout seul** — le GPS ne démarre plus de lui-même ; l'application de synchro GPS accepte maintenant un GPS USB en plus de votre téléphone, quand vous le demandez
- **Fermer un mode** arrête d'abord son application et nettoie lorsqu'elle est vraiment terminée — aucune attente fixe

### 📬 Winlink et balises

- **La liste des stations Winlink s'ouvre filtrée sur la bande de votre radio**
- **Application de balise APRS** — choisir Manuel reprend la position de votre profil
- **Data2G 1.0.0, sorti de la bêta** — le modem logiciel Data2G passe à sa première version complète et travaille sur la carte de son de la radio que vous avez choisie ; utilisez la même version de Data2G aux deux bouts d'une liaison

### 🗺️ Mesh25 (bureau) — téléchargez une zone de carte pour l'usage hors ligne

- **Nouveau bouton ⬇ Area sur la carte du Mesh25 de bureau** (pas dans l'application Android) — télécharge toutes les tuiles de la zone affichée, du zoom actuel jusqu'à la profondeur que vous choisissez, dans le cache hors ligne
- **Il vous prévient d'abord** — le nombre de tuiles et la durée sont affichés avant le début du téléchargement
- **Re-download view** — rafraîchit les tuiles de la zone affichée, même celles déjà dans le cache

### 🔭 QtPredict — la propagation HF, maintenant en application native

- **Réécrit en application native LiaisonOS** — il s'ouvre tout de suite au lieu de vous faire attendre
- **Départ et cible à votre façon** — un locator, des coordonnées, ou la recherche d'un indicatif américain ou d'une ville
- **Fiabilité du circuit pour chaque bande, heure par heure** — choisissez puissance et mode, appuyez sur Predict, et lisez toute la journée d'un coup d'œil, avec l'heure UTC courante affichée
- **Le trajet sur la carte hors ligne** — même moteur VOACAP en dessous, sans internet

### 🎨 Dix thèmes, et un bureau qui vous suit

- **Une application de thèmes rhabille tout le bureau en un clic** — Blue est le nouveau thème par défaut
- **Le tableau de bord est visible sur tous les espaces de travail**, et il y en a deux par défaut
- **Configuration Radio est dans la barre des tâches**

### 💾 Une clé qui retient davantage, et de nouveaux noms

- **Un jeu de réglages JS8Call et WSJT-X par radio, ainsi que vos journaux de contacts**, sont sauvegardés sur votre clé — un journal plus gros n'est jamais remplacé par un plus petit
- **Les outils passent des anciens noms `et-` à `li-`** — le dossier sur votre clé devient `li-config` à la première sauvegarde, et une clé plus ancienne est restaurée telle quelle

## ✨ Nouveautés de la version 2.4.1

### 📡 Meilleure antenne pour la cible — le Journal de Terrain sait ce que vos antennes font

- **Nouvel onglet Antennes** dans le Journal de Terrain pour configurer votre station complète — Sloper EFHW, verticales, inverted-V NVIS, **Boucle delta**, **Boucle horizontale / skywarmer**, **EFHW horizontal / NVIS**
- **Modélisation NEC-2 réelle via PyNEC** — le patron de rayonnement est calculé pour chaque antenne sur chaque bande, sans tables de correspondance
- **Superposition polaire du patron sur la carte** près de votre QTH — infobulle avec gain max/min et classe d'étalement (quasi-omni / directionnel / figure-8)
- **Cliquez sur n'importe quel indicatif ou parc** → l'app vous dit quelle antenne donne le meilleur gain vers cette station, avec une ligne colorée (vert / orange / rouge) et le gain prédit en dBi
- **Sélecteur d'angle de radiation** sur la carte — basculez entre DX 12°, régional 22° et NVIS 50° pour la même antenne ; le patron change par élévation
- **Estimateur du pic de radiation** dérivé de la géométrie vous indique à quel angle votre antenne est réellement la meilleure, par bande
- **Les bandes acceptent simplement les noms** (`40m, 20m, 10m`) — la fréquence centrale est choisie automatiquement ; `band:freq` explicite fonctionne toujours
- **Lat/lon du site pré-remplis** depuis le profil de l'opérateur

### 📻 QtPatWinlink : saisie manuelle RMS (support passerelles hors-ligne)

- **Nouveau bouton *+ Manuel*** pour quand la liste RMS en ligne de Winlink ne peut pas se rafraîchir, ou pour joindre un BBS non listé
- Indicatif, fréquence à **résolution 10 Hz** (ex : 7,10325 MHz), bande passante, et modem (VARA HF/FM, Winmor, Pactor, Packet)
- Les entrées persistent d'un lancement à l'autre, modifiables par clic droit, auto-sélectionnées après ajout pour qu'un seul clic Connect les envoie
- Les entrées manuelles se fondent dans la table RMS avec un badge *M* ; les filtres bande/modem et favoris fonctionnent identiquement

### 🛰 QtGpsSync : sauvegarde du carré locator en cas de succès partiel

- Quand l'horloge système est décalée de plus de quelques secondes du GPS, la synchronisation d'horloge pouvait expirer et perdre silencieusement la position aussi
- Corrigé : si GpsSync obtient une position GPS valide, le carré locator est envoyé au Tableau de bord même si la synchronisation d'horloge échoue — état orange « synchronisation d'horloge échouée — carré mis à jour » au lieu d'un échec rouge total
- Le badge de carré locator en haut à droite du Journal de Terrain respecte les modifications manuelles de `user.json` en moins de 30 secondes (était bloqué sur des coordonnées obsolètes d'une session GPS précédente)

### 📦 VarAC mis à jour à 15.0.18

- L'installation Wine intégrée de VarAC rafraîchie avec la dernière version amont

## ✨ Nouveautés de la version 2.4.0

### 📮 Missions Publication BBS

- **Nouveau flux de publication de bulletins côté push** — LiaisonOS 2.4.0 ajoute un flux « publier quand la propagation est meilleure » pour les opérateurs sans serveur BBS
- **Composez dans QtTermTCP** — nouvel onglet `[Bulletins]` avec un Compositeur texte simple (assorti à la palette du terminal ; sans éditeur riche, sans règle) et une Boîte d'envoi en lecture seule sur `~/.config/liaisonos/bulletins/`
- **Planifiez dans l'éditeur d'automation** — chaque carte de mission gagne un menu déroulant *Type* (*Winlink* / *Publication BBS*). Les cartes Publication BBS affichent un sélecteur de transport (Telnet / VARA HF), un sélecteur de bulletin qui balaie `pending/`, et des champs d'identifiants par transport (Utilisateur + Mot de passe pour Telnet, Indicatif pour VARA HF)
- **Dispatch par le démon** — à l'heure du créneau, `li-automation` lance `QtTermTCP --send-bulletin` sans-interface vers le BBS cible, surveille la session pour la confirmation **BID** depuis LinBPQ, et déplace le fichier de `pending/` → `sent/` en cas de succès avec le BID et le numéro de message capturés
- **Le système de fichiers est le bus de messages** — stockage à `~/.config/liaisonos/bulletins/{pending,sent,failed}/`. Le démon écrit le statut ; QtTermTCP ne fait que lire et surveiller via inotify. Sans IPC, sans D-Bus
- **Même flux UDP de progression** (`127.0.0.1:7456`) et mêmes politiques `on_fail` (`retry_alt` / `retry_same`) que les missions Winlink

### 🔧 Bascule AUTOMATION fonctionne au premier clic

- **Bogue corrigé** — après l'arrêt manuel d'une présence via le bouton STOP du tableau de bord, ré-engager AUTOMATION demandait deux ou trois cycles de bascule OFF/ON avant que la présence ne revienne
- **Cause racine** — la branche DEFER du démon (`our_presence_mode` obsolète + pas de `current_mode` + délai de grâce de ré-engagement) avalait l'appel `start_presence` au tick de ré-engagement, puis le délai de grâce expirait et l'automatisation se mettait en pause avec un message trompeur « operator stopped X »
- **Correctif** — le démon efface maintenant la propriété de présence obsolète à la ré-engagement, retente `start_presence` toutes les 5 secondes tant qu'il en doit une, et affiche la vraie raison de l'échec (`rigctld unresponsive`, `supervisor: already in mode X`, `QSY failed`) en notification bureau au lieu de retenter silencieusement

## ✨ Nouveautés de la version 2.3.9

### 📡 Programme QSY par présence

- **Table QSY chronologique par présence** — chaque présence (JS8Call, VarAC, Serveur BBS, …) dispose maintenant d'un `qsy_schedule` d'événements `{at: "HH:MM", qsy_khz: …}` avec `band`, `rig_mode`, `rig_bw`, `rig_levels` optionnels
- **Rattrapage à l'activation** — lorsqu'une présence devient active en cours de journée (engagement opérateur, (re)démarrage du démon), le démon déclenche la dernière entrée passée, donc une présence démarrée la veille adopte la bonne fréquence au lever du soleil
- **Synchronisation DialFreq de JS8Call** — l'écriture pré-lancement du superviseur dans `JS8Call.ini` est réutilisée pour les QSY en cours de présence, donc le « force sync » de démarrage de JS8Call n'annule jamais un saut planifié
- **Modifiable depuis l'Éditeur d'Automation** — nouveau sous-bloc QSY par carte de présence

### 📬 Lanceur Lecteur de courriel Winlink

- **Nouvelle entrée Applications → Radio amateur → *Lecteur de courriel Winlink*** — lance QtPatWinlink en mode courriel seul (`--mail-viewer`)
- **Démarre son propre `pat http`** — lire, composer et mettre en file les messages Winlink pendant qu'un mode présence garde la radio sur VARA. Sans conflit, sans vue Connect, sans seconde chaîne modem
- **Cas d'usage** — l'opérateur gère son courrier pendant une fenêtre de présence sans perturber la session active

### 🔍 Sélecteur RMS amélioré dans l'Éditeur d'Automation

- **Bascule vers l'analyse texte de `pat rmslist`** — `pat rmslist --json` n'existe pas dans Pat amont ; le sélecteur analyse maintenant la sortie texte standard et fonctionne avec toutes les versions de Pat
- **Colonne bande auto-dérivée** — quand Pat n'imprime pas la bande, le sélecteur mappe la fréquence à la bande amateur canonique (160m à 70cm)
- **Tri par distance** — passerelles les plus proches d'abord ; les milles se convertissent en km pour que les versions Pat à unités mixtes se trient correctement
- **Filtre indicatif en direct** — correspondance par sous-chaîne, côté client, donc la frappe ne réinterroge pas Pat (qui peut prendre 5–30 s aller-retour)
- **Vraies erreurs en ligne** — pas d'Internet, indicatif non configuré, mauvais mode → le sélecteur affiche le code de sortie de Pat, stderr et la commande exacte au lieu d'une liste vide silencieuse

### 🔧 Plus de fausse « intervention de l'opérateur » après Enregistrer et redémarrer

- **Bug de longue date corrigé** — enregistrer l'horaire (*Enregistrer et redémarrer* dans l'éditeur) mettait à tort l'automatisation en pause ~30 s plus tard avec un toast trompeur « opérateur a lancé 'varac' », parce que le drapeau de propriété en mémoire du démon était perdu au redémarrage
- **Le démon adopte maintenant la présence en cours au (re)démarrage** lorsqu'elle correspond à la fenêtre attendue — modifier l'horaire en cours de présence n'a aucun effet sur la radio
- **Le même correctif couvre** le `systemctl --user restart liaisonos-automation` manuel, la récupération après plantage du démon, et le basculement AUTOMATION off→on pendant qu'une présence est en cours

## ✨ Nouveautés de la version 2.3.8

### 🖥️ Éditeur d'Automation (UI web)

- **Nouvelle app Flask** à Applications → Radio amateur → *Éditeur d'Automation*. Remplace l'édition manuelle de `~/.config/liaisonos/automation.json`
- **Cartes de présence** pour JS8Call / VarAC / Serveur BBS avec menu modem complet (VARA HF, VARA FM, Mercury, HF 300, Pkt 1200, Pkt 9600)
- **Cartes de mission** avec sélecteur de jours, politique on_fail, éditeur alt_rms intégré quand `retry_alt` est sélectionné
- **Sélecteur RMS intégré** — interroge `pat rmslist --json` pour le modem et la bande choisis, construit automatiquement la `connect_url`
- Valide avec `li-automation validate` avant sauvegarde · redémarrage du démon en un clic · sauvegarde horodatée à chaque enregistrement

### ⚡ Toast d'engagement — feedback instantané

- La pause inactive du démon est passée d'un blocage de 60 secondes à un sondage rapide de 2 secondes
- Activer AUTOMATION fait apparaître un toast de bureau en ~2 secondes nommant le prochain événement
- Fenêtre de grâce d'engagement de 30 secondes pour éviter les fausses auto-pauses sur basculement rapide

### 🔔 Échecs visibles partout

- Les erreurs du démon silencieuses dans 2.3.7 déclenchent maintenant des toasts `notify-send` avec causes explicites
- `DBUS_SESSION_BUS_ADDRESS` et `DISPLAY` sont définis explicitement pour que les notifications atteignent la barre XFCE

### ⚙️ Service systemd utilisateur à l'échelle du système

- L'unité est passée de `/etc/skel/.config/systemd/user/` (par utilisateur) à `/etc/systemd/user/` (tout le système)
- Chaque utilisateur — démarrage Live, installation disque, comptes futurs — l'obtient auto-activé à l'ouverture de session
- Aucune action de l'opérateur, aucune dépendance au moment où skel est copié

### 📡 Présence Serveur BBS multi-modems

- L'horaire de présence accepte maintenant un champ `modem` ; le démon le transmet au superviseur
- La présence Serveur BBS peut fonctionner avec VARA HF, VARA FM, Mercury, HF 300, Pkt 1200 ou Pkt 9600

### 🐛 Mode debug

- `LI_DEBUG=1` (env) ou `--debug` (CLI) → état par tick + code retour de notify-send + drapeau in-grace dans le journal
- Activé par défaut après `install-all.sh`

## ✨ Nouveautés de la version 2.3.7

### 🤖 Automation des communications autonomes

- **Nouveau démon `li-automation`** — exécute des vérifications Winlink planifiées et des modes de présence par fenêtre horaire (JS8, VarAC, BBS) sans intervention de l'opérateur
- **Horaire piloté par JSON** dans `~/.config/liaisonos/automation.json` (modèle d'exemple dans `~/Documents/automation.example.json` couvrant toutes les fonctionnalités avec espaces réservés N0CALL)
- **Service systemd `--user`** — installé désactivé ; l'opérateur choisit d'activer avec `systemctl --user enable --now liaisonos-automation`
- **Conformité légale par défaut** : le démon est mis en pause à l'expédition — réservé aux titulaires Supérieure selon les règles d'ISDE

### 🟠 Bouton AUTOMATION dans QtDashboard

- **Nouvelle tuile dans le groupe OUTILS** — orange = ACTIVÉE, gris = DÉSACTIVÉE
- **État sauvegardé dans un fichier** à `~/.cache/liaisonos/automation-paused` (touch pour mettre en pause, rm pour engager)
- **Surveillance en direct via `QFileSystemWatcher`** — lorsque le démon met l'automation en pause automatiquement, la tuile bascule visuellement dans la même image

### 🔁 Orchestration de mission : retry_alt

- **`on_fail: "retry_alt"`** — liste de RMS de secours parcourue de haut en bas en cas d'échec
- Chaque entrée alt peut surcharger `mode`, fréquence (via `connect_url`), `rig_mode`, `rig_bw`, `rig_levels`, `rig_memory`, `timeout_min` indépendamment
- Flux exemple : principale échoue → secours dans la bande 40m → repli 80m → repli VHF en dernier recours

### 🛡️ Auto-pause de sécurité pour l'opérateur

- **Démarrage manuel de mode pendant que l'automation est ACTIVÉE** → le démon détecte, écrit le drapeau de pause, déclenche un toast `notify-send`
- **Arrêt de la présence en cours du démon** → même auto-pause + notification
- Le démon reste à l'écart jusqu'à ce que l'opérateur rétablisse explicitement le contrôle via la tuile AUTOMATION

### 📡 Hamlib 5.0.0

- **Mise à niveau depuis le 4.6.2 de Debian** — backends radio plus récents, gestion fraîche des modes PKT/data
- **Niveaux du FT-991A tous réglables via CAT** (SQL, gain RF, RFPOWER, MICGAIN, etc.) — permet la véritable automation multi-bandes
- **Installation parallèle** — le 4.6.2 de Debian reste à `/usr/bin/rigctld` comme repli réversible en une ligne
- Compilé depuis HEAD amont, déployé à `/usr/local/bin/rigctld` et `/usr/local/lib/libhamlib.so.5.0.0`

### 📬 Ajouts de modes QtPatWinlink

- **Mode `--auto-mission`** — session Winlink sans interface graphique pilotée par le démon
- **Diffusion de progression UDP** sur `:7456` avec événements d'état indexés par `mission_id` — `li-listen` les affiche en couleur
- **Mode `--mail-viewer`** — lire et composer du courrier Winlink pendant qu'une présence (JS8/VarAC) est en ondes. Lance sa propre instance `pat http`, ne touche pas VARA

### 🎯 Correctif du sync DialFreq pour JS8Call

- **Bug de longue date corrigé** : le sync CAT de démarrage de JS8Call ramenait la radio à la dernière fréquence sauvegardée, annulant un QSY d'automation
- **Le superviseur écrit maintenant la fréquence cible dans `JS8Call.ini` avant le lancement** — le « force sync » de JS8Call confirme la bonne fréquence au lieu de la remplacer
- Activé par les nouveaux champs `ini_target` / `ini_key` de l'action `qsy-band`

### ⛓️ Repli qsy-band pour démarrages multi-bandes

- Lorsque la radio est sur une bande inconnue du nouveau mode, le superviseur **se replie sur la première bande définie dans la table de fréquences** au lieu de ne rien faire silencieusement
- Élimine la surprise « la radio est restée sur 2m après le démarrage de JS8 »
- L'ordre des entrées dans le JSON du mode compte maintenant — placez en premier la bande HF la plus courante

## ✨ Nouveautés de la version 2.3.6

### 📻 Prise en charge des radios sans CAT

- **Digirig Lite, Digirig Mobile (Sans CAT) et Yaesu FTX-1** sont maintenant reconnues comme configurations sans CAT via un drapeau `"cat": false` dans leur profil radio
- **Vérifications CAT sautées automatiquement** — `service-active rigctld` et `device-exists /dev/et-cat` ne bloquent plus le lancement des modes quand la radio active n'a pas de CAT
- **Actions de pré-démarrage sautées** — `prime-rigctld`, `qsy-band`, `set-radio-width` sont contournées (plus d'attente de 5 secondes pendant que le Hamlib Dummy ne répond pas)
- **La tuile d'état CAT affiche « N/A » en gris** au lieu du ✗ rouge — seulement pour les radios explicitement marquées sans CAT, donc un CAT débranché par accident s'affiche toujours en rouge

### 🔄 Redémarrage automatique de rigctld lors du changement de radio

- **Changer la radio active dans le tableau de bord recharge maintenant `rigctld`** dans le bon mode (Dummy pour sans-CAT, CAT complet autrement)
- **Fini le piège « débrancher/rebrancher l'USB »** — `rigctld` restait accroché au port série de la radio précédente et causait une obscure « Rig Control Error » au démarrage du mode suivant

### 🏷️ Finition du tableau de bord

- **Les boutons Récents utilisent des étiquettes verbatim** — format `<Mode> - <Modem>`
- **Toast intégré pour les erreurs légères** — remplace la boîte de dialogue modale
- **Garde proactive au lancement** + messages de prévérification du superviseur plus clairs

## ✨ Nouveautés de la version 2.3.5.1

### 🗺️ YAAC / LiaisonSAR — Cache de cartes rétabli

- **Bogue de longue date corrigé** — le cache hors-ligne était silencieusement contourné et le plugin retombait sur Internet pour chaque tuile
- **Rendu fluide façon BlueMap** — rendu tuile-par-tuile remplaçant l'ancien modèle « régénérer toute la vue »
- **Toggle Cache Only** (menu LiaisonOS) — saute complètement la tentative Internet en cas de cache miss
- **Bouton Patch Missing in View** (dialogue Map Sources) — télécharge uniquement les tuiles manquantes dans la vue actuelle plus un tampon d'une vue
- **Espaces réservés « Tile not in cache »** — les tuiles manquantes affichent un cadre étiqueté avec leurs coordonnées z/x/y
- **Auto-réparation d'et-persistence-restore** — corrige automatiquement `cacheDirectory` quand un instantané passe d'un nom d'utilisateur à un autre

## ✨ Nouveautés de la version 2.3.5

### 🗺️ LiaisonSAR — Cartographie SAR pour YAAC

- **Renommé et étoffé** — le plugin YAAC PNGTileLayer devient **LiaisonSAR**, avec un ensemble complet d'outils pour la recherche-sauvetage
- **Cartes PNG hors-ligne** avec basculement niveaux de gris à la volée pour les conditions de faible luminosité ou les cartes imprimées
- **Grille UTM** avec accrochage aux échelles cartographiques standard : 1:2 500 / 1:5 000 / 1:10 000 / 1:25 000 / 1:50 000 / 1:100 000 / 1:250 000 — espacement de grille auto-ajusté
- **Stockage SQLite persistant** — positions des stations et objets SAR survivent à un redémarrage ou plantage de YAAC, restaurés automatiquement à la session suivante
- **Noms d'opérateurs dans les pop-ups de clic** — résolus automatiquement depuis la base de licences amateurs LiaisonOS (US + Canada)
- **Style de piste configurable** — marqueurs triangle ou cercle, deux tailles, lignes pleine ou pointillée, piste complète ou 3 derniers points
- **Catalogue d'indices SAR** — marqueurs typés pour Vêtements / Feu / Nourriture / Abri / Traces / Outils / Sacs / Personnalisé
- **Phase Out par station** — un seul levier contrôle désormais la durée d'affichage des anciennes positions (remplace le plafond caché de 24h de YAAC pour les stations restaurées)

### 🎛️ Éditeur de menu — Masquer et renommer

- **Éditeur web** — lancé depuis le menu Applications (*Éditeur de menu*), s'ouvre dans une fenêtre native
- **Masquer des groupes ou des modes** avec des cases à cocher — y compris les lanceurs paramétrés (serveur BBS, clients BBS, etc.)
- **Renommer n'importe quoi** — étiquette Bureau et étiquette Tactile indépendantes par mode ; titres de groupes aussi
- **Champ vide = défaut**, tapez pour personnaliser — modèle mental propre
- Réglages écrits dans `~/.config/liaisonos/dashboard-menu.overrides.json`, chargés par QtDashboard au prochain lancement
- **Restauration en un clic** — retour aux défauts système

## ✨ Nouveautés de la version 2.3.4

### 🧩 Menu du tableau de bord — Entièrement personnalisable

- **Piloté par JSON** — le menu des modes est désormais défini dans un seul fichier de configuration, pas compilé dans le tableau de bord
- **Masquez les modes inutilisés**, réorganisez les groupes, renommez les libellés, créez vos propres groupes personnalisés
- **Rechargement en direct** — modifiez le fichier, le tableau de bord se rafraîchit automatiquement (sans redémarrage)
- **Une config, deux interfaces** — les dispositions Bureau et Tactile partagent la même configuration
- **Modèle au premier démarrage** — documente toutes les options de personnalisation pour faciliter la découverte

### 📐 Mode Strip — Récupérez votre bureau

- **Tableau de bord rétractable** — cliquez sur `⮕ STRIP` et le tableau de bord Bureau se rétracte en une barre verticale fine de 80&nbsp;px
- **Statut visible d'un coup d'œil** — horloge, GPS, indicatif, radio, statut CAT/audio, mode actif et modes récents toujours sur le bord droit
- **Un clic pour développer** — `⮜` revient à pleine taille avec une animation fluide de 250&nbsp;ms
- **Icônes et étiquettes courtes** — chaque mode récent affiche une icône emoji et une abréviation de 3-5 caractères, configurable par mode dans le JSON

### 🛰️ GPS — Indicateur 3-états en direct

- **Rouge** — aucune source GPS connectée
- **Jaune** — en attente d'un fix ou signal perdu
- **Vert** — fix actif et en streaming
- Les pertes de signal sont signalées en direct, sans délai

### 🧱 Modernisation des chemins internes

- Chemins de configuration internes renommés à la marque LiaisonOS
- Couche de compatibilité qui garde tous les scripts existants fonctionnels de manière transparente
- Votre indicatif, vos radios, répéteurs, VARA, VarAC, journal et base POTA migrent automatiquement la première fois que vous restaurez votre configuration sur 2.3.4

## ✨ Nouveautés de la version 2.3.3

### 📧 QtPatWinlink — Pat Winlink, version LiaisonOS

- **Application Qt entièrement native** — fini les onglets de navigateur, Pat Winlink repensé comme une expérience LiaisonOS d'abord
- **Mode Tactile dès le premier jour** — conçu pour tablettes 7&quot; et écrans en véhicule
- **Vues Inbox / Outbox / Envoyés / Archive** — récupération en un tap, marquer-comme-lu, visualiseur de messages avec réponse/transfert
- **Table RMS connectable au double-tap** — filtres bande / mode / distance, favoris, dernier choix mémorisé
- **Console de session** — barre de progression en direct, bouton Abort / Disconnect intelligent, gestion des reprises VARA et Mercury

### 📝 Formulaires Pat — Intégrés

- **Catalogue complet des formulaires Pat** affiché dans l'application via une vue web intégrée — choisir, remplir, envoyer
- **Rapports de position** — transmission de votre position GPS actuelle vers la session Winlink active en un tap

### ⚙️ et-supervisor — Solidifié et réactif

- **Détection de fin de processus pilotée par SIGCHLD** — le tableau de bord se met à jour instantanément lorsqu'un modem ferme (fini les modes à moitié bloqués)
- **Diffusion d'état précoce** — élimine le délai « il fallait cliquer Stop deux fois »
- **Gestion des processus zombies** — fermer VARA HF/FM termine maintenant le mode actif de façon fiable
- **Vérification de sûreté multithread** — état avec RLock, attentes annulables, modèle réacteur complet

### 🔗 Chaînes de modes, raffinées

- **QtPatWinlink dans la chaîne** — chaque mode Winlink lance QtPatWinlink comme étape de la chaîne ; fermez l'application et tout le mode s'arrête proprement
- **JS8Spotter ignore-exit** — JS8Spotter rejoint la chaîne JS8Call sans arrêter JS8Call lorsqu'on le ferme

## ✨ Nouveautés de la version 2.3.2 / 2.3.1

### 🖥️ QtDashboard — Tableau de bord natif C++

- **Application Qt5 native en C++** — remplace l'ancien tableau de bord Python/GTK. Plus rapide, plus propre, conçu spécifiquement pour LiaisonOS
- **Horloge UTC intégrée avec secondes** — toujours visible dans la barre supérieure, sans délai
- **Sélecteur de modem en ligne** — choisissez votre modem directement sous le mode actif, sans popup ni menu
- **Configuration radio/CAT et profil utilisateur** — accessibles directement depuis le tableau de bord
- **6 modes récents** — toujours prêts à relancer en un seul tap

### 📱 Mode Bureau &amp; Mode Tactile

- **Deux modes d'interface distincts** — Bureau optimisé pour souris et clavier, Tactile conçu pour tablettes 7&quot; et écrans en véhicule
- **Bascule instantanée** — sans redémarrage, stockée dans `user.json`
- **Fonctionnalité de plateforme** — les applications compatibles s'adaptent automatiquement. et-repeater inclut déjà une grille de cartes, un tiroir de filtres et une recherche en temps réel en mode Tactile. D'autres applications suivront.

### 🖧 QtTerminal — Terminal natif (v2.3.2)

LiaisonOS a introduit sa propre application de terminal pour héberger Paracon, Chattervox et LinBPQ — un meilleur contrôle des modes qui ont encore besoin d'une interface terminal.

## ✨ Nouveautés de la version 2.3.0

### 🛰️ GPS Sync et QtGpsSync

- **Bouton GPS Sync** dans le tableau de bord — synchronisez l'heure système en un tap depuis un appareil Android Bluetooth exécutant l'application LiaisonGPS, ou depuis un récepteur GPS série (Kenwood TH-D74, TH-D75)
- **QtGpsSync reconstruit en C++** — se connecte par Bluetooth en deux modes : *Sync* règle l'heure système et le locator Maidenhead, *GPS* fournit un flux continu en direct

### 📡 Modem HF Mercury — Bêta

Mercury v2 (HERMES/Rhizomatica, sponsorisé par ARDC) est inclus en bêta. Les applications clientes se connectent via le nom de protocole VARA — même protocole client, modem Mercury en dessous.

## ✨ Nouveautés de la version 2.2.7 (1)

### 🛰️ GPS — Refonte pilotée par événements

- **Architecture événementielle** — Le moteur GPS du tableau de bord est entièrement reconstruit sur un système de notification par socket Unix. Plus de minuteur de scrutation ni de fichier de statut — les changements d'état sont instantanés et fiables
- **États visuels GPS** — L'indicateur GPS du tableau de bord affiche maintenant vert (actif avec fix), jaune (actif, sans données) et rouge (inactif), avec un clignotement à chaque mise à jour GPS

## ✨ Nouveautés de la version 2.2.6

### 🛰️ Synchronisation GPS Bluetooth

- **Synchronisation depuis Android** — Installez l'app LiaisonGPS sur n'importe quel téléphone Android et synchronisez votre horloge système et votre locator Maidenhead via Bluetooth — sans internet
- **Synchronisation depuis une radio Kenwood** — Les radios Kenwood TH-D74 et TH-D75 diffusent les trames NMEA via Bluetooth nativement — aucune application requise

### 📡 Sauvegarde/restauration Bluetooth &amp; WiFi

- **Jumelages Bluetooth** — Les appareils jumelés sont sauvegardés avec la persistance USB et restaurés automatiquement au prochain démarrage
- **Identifiants WiFi** — Les réseaux connus sont sauvegardés et reconnectés automatiquement après chaque démarrage

## ✨ Nouveautés de la version 2.2.3

### 🏕️ Correctif — Scripts overlay

Une erreur de script dans la v2.2.2 a corrompu plusieurs fichiers overlay (wrapper-rigctld.sh, wrapper-gpsd.sh, et-audio, et-log, profils audio radio, et autres), empêchant rigctld, gpsd et et-supervisor de démarrer. Tous les fichiers affectés ont été restaurés.

## ✨ Nouveautés de la version 2.2.2

### 🏕️ Pat Winlink — Mis à jour vers v1.0.0

Nouvelle application de journalisation de terrain pour les activations Parks on the Air et Summits on the Air.

- **Mis à jour vers v1.0.0** — Dernière version amont du client Pat Winlink

### 📡 QtTermTCP — Cache de sessions BBS

- **Cache de sessions BBS** — Les sessions avec les nœuds BBS packet sont maintenant mises en cache localement par indicatif avec SQLite. Les listes de bulletins et le corps des messages sont enregistrés automatiquement pendant votre session
- **Consultation hors ligne** — Parcourez les bulletins en cache et lisez les messages à tout moment via la fenêtre BBS Cache, même sans connexion radio

---

## 📻 Fonctionnalités clés

| Fonctionnalité | Description |
|---------|-------------|
| 🌐 **Bilingue** | Français et anglais, avec choix de la langue au premier démarrage |
| 📧 **Pat-Winlink** | Courriel par radio avec VARA HF/FM et ARDOP |
| 💬 **JS8Call / VarAC** | Messagerie clavier et clavardage HF |
| 📡 **APRS (YAAC)** | Suivi de position avec plugin SAR pour marquer les indices sur le terrain |
| 📟 **BBS / Packet** | Serveur LinBPQ, clients QtTermTCP et Paracon |
| 🔭 **WSJT-X / fldigi** | FT8, FT4, PSK, RTTY, CW et plus |
| 🏕️ **Journal POTA/SOTA** | Journal de terrain intégré avec export ADIF |
| 📻 **Répertoire de répéteurs** | Consultation hors ligne avec import RepeaterBook et programmation de la radio en un clic |
| 🛰️ **Suivi GPS** | Mise à jour du locator en temps réel avec rafraîchissement des distances aux répéteurs |
| 🗺️ **Cartes hors ligne** | Navigation Navit + serveur MBTile pour la cartographie hors ligne |
| 📖 **Référence hors ligne** | Kiwix avec Wikipédia et des fichiers ZIM d'encyclopédie |
| 🔌 **24+ radios** | Icom, Yaesu, Kenwood, Xiegu, Elecraft, QRP Labs et plus |
| 💾 **Persistance USB** | Environnement complet sauvegardé et restauré d'un démarrage à l'autre |
| 🖥️ **Tableau de bord web** | Lancement des modes en un clic, avec 16 modes opérationnels |

---

## 📥 Démarrage rapide

1. **Téléchargez** l'ISO depuis [liaisonos.com/download](https://liaisonos.com/download)
2. **Écrivez-la** sur une clé USB avec [balenaEtcher](https://etcher.balena.io) ou [Ventoy](https://ventoy.net)
3. **Démarrez** sur la clé USB — choisissez votre langue (FR/EN)
4. **Configurez** votre indicatif et votre radio
5. **Opérez** — choisissez un mode dans le tableau de bord et vous êtes en ondes

> **Astuce :** Utilisez [Ventoy](https://ventoy.net) pour une clé USB multi-démarrage avec une partition de données distincte pour les cartes et les fichiers Wikipédia. Voir le [guide Ventoy](https://liaisonos.com/blog/ventoy-usb-setup_fr.html) pour la configuration complète.

---

## 📻 Radios supportées

### USB direct

| Fabricant | Modèle | Notes |
|--------|-------|-------|
| BG2FX | FX-4CR | CAT USB + audio |
| Icom | IC-705, IC-7100, IC-7200, IC-7300, IC-9700 | CAT USB + audio |
| QRP Labs | QMX | CAT USB |
| Xiegu | X6100 | CAT USB + audio |
| Yaesu | FT-710, FT-891, FT-991A, FTX-1 | CAT USB + audio (variable) |

### Via l'interface DigiRig

Elecraft KX-2, Lab599 TX-500MP, Xiegu G90, Yaesu FT-818ND, FT-857D, FT-897D, et toute radio avec une DigiRig Mobile ou Lite.

### TNC KISS Bluetooth

Kenwood TH-D74, Kenwood TH-D75, VGC VR-N76, BTECH UV-PRO

---

## 🏗️ Modes opérationnels

Le tableau de bord offre **16 modes opérationnels en un clic :**

| Catégorie | Modes |
|----------|-------|
| **Winlink** | VARA HF, VARA FM, Packet, ARDOP |
| **Clavardage** | JS8Call, VarAC, Fldigi, Chattervox, Chattervox BT |
| **BBS** | Paracon, QtTermTCP, Serveur BBS (LinBPQ) |
| **APRS** | Client YAAC, YAAC BT, Digipeater APRS |
| **Autres** | FT8/FT4 (WSJT-X), TNC KISS Direwolf |

---

## 🔗 Liens

| | |
|---|---|
| 💾 **Téléchargements ISO** | [liaisonos.com/download](https://liaisonos.com/download) |
| 🐙 **GitHub** | [LiaisonOS/debian](https://github.com/liaisonos/debian/) |
| 👤 **Mainteneur** | [va2ops.ca](https://va2ops.ca/fr/) |
| 📧 **Contact** | <a href="/cdn-cgi/l/email-protection" class="__cf_email__" data-cfemail="c5acaba3aa85a0a8a6aaa8a8e8b1aaaaa9b6eba6a4">[email&#160;protected]</a> |

---

## 🙏 Remerciements

- **L'équipe Debian Ham Radio** — Pour le maintien d'excellents paquets radioamateur
- **José Alberto Nieto Ros (EA5HVK)** — Développement des modems VARA HF/FM
- **Irad Deutsch (4Z1AC) et l'équipe de développement VarAC** — VarAC
- **Andrew Pavlin (KA2DDO)** — YAAC (Yet Another APRS Client)
- **Martin Hebnes Pedersen (LA5NTA)** — Pat Winlink
- **John Wiseman (G8BPQ)** — linBPQ / QtTermTCP
- **Martin F N Cooper** — Paracon
- **David Freese (W1HKJ)** — fldigi
- **Joe Taylor (K1JT) et l'équipe de développement WSJT** — WSJT-X

---

## 📄 Licence

LiaisonOS est distribué sous la **[Microsoft Public License (Ms-PL)](https://opensource.org/licenses/MS-PL)**.
