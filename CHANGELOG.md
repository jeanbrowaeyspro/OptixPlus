# Nouveautés

Le format suit [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/). À partir de 1.3.0 : versions d'essai `X.Y.n` (préversions), livraisons `X.Y` ou `X.Y.0`.

## [1.4.0] - 2026-12-22

### Corrigé
- Mises à jour : le dialogue de téléchargement a une largeur minimale de 400 px et n'affiche plus le pourcentage, la barre ne faisant que 6 px de haut le texte serait coupé.
- Nouveautés : la fenêtre ne s'ouvre plus au démarrage quand seule l'écriture du numéro a changé (1.3 et 1.3.0 sont la même version).

## [1.3.2]

### Corrigé
- Mises à jour : le dialogue de téléchargement a une largeur minimale de 400 px et n'affiche plus le pourcentage, la barre ne faisant que 6 px de haut le texte serait coupé.

## [1.3.1]

### Corrigé
- Nouveautés : la fenêtre ne s'ouvre plus au démarrage quand seule l'écriture du numéro a changé (1.3 et 1.3.0 sont la même version).

## [1.3.0] - 2026-12-21

### Ajouté
- Paramètres › Mises à jour : la case "Inclure les versions d'essai" (décochée par défaut) propose aussi les versions d'essai. La recherche ne lit plus que la dernière version en ligne et compare les numéros indice par indice (1.3 < 1.3.1 < 1.3.2 < 1.4).
- Les erreurs de démarrage sont écrites dans `demarrage-AAAAMMJJ.log` (même dossier) même quand le journal normal n'a pas pu s'ouvrir, et le journal est actif dès les premières lignes du démarrage. Les erreurs des autres fils, celles des destructeurs et les messages de Qt sont désormais journalisés (boîte d'erreur seulement pour le fil de l'interface).
- Link Checker : nouvel onglet "Contrôles du projet", avec filtre par catégorie : fichier inclus absent, illisible ou invalide, fichier sans retour à la ligne final, `Id` ou nom de type en double, propriété liée qui garde une `ModellingRule`, format de StringFormatter non pris en charge, constante décimale dans une expression, division par un tag automate, tag `Duration` affiché avec un format numérique, table de traduction incohérente, textes traduits absents de la table, NetLogic sans classe C#, module déclaré mais inutilisé.
- Link Checker : la valeur fixe d'un pointeur vers un nœud absent est signalée comme lien cassé bloquant (Studio n'ouvre plus le projet).
- Link Checker : les alias connus (`{Window}`, alias de la fenêtre ou du type) et les pointeurs à valeur fixe sont suivis, ce qui réduit les liens "non vérifiables". Un indice hors plage d'un tableau de structures est signalé.
- Comparaison : vue "Dépendances du .optix" (module ajouté, retiré ou d'une autre version).
- Statistiques : les tags cités dans le code des NetLogic sont comptés comme "utilisés par NetLogic (probable)", et un NetLogic sans classe C# de même nom est signalé.
- Lecteur de logs : action "Première erreur" et bouton "FT Optix Studio" dans les Paramètres, qui ajoute le journal de Studio de ce poste.

### Modifié
- Dossier de l'application installée : seul `OptixPlus.exe` reste à la racine, les bibliothèques sont dans `Ressources\` (et non plus `_internal\`, supprimé à la mise à jour). Le runtime Visual C++ de Qt est livré avec l'application.
- Journal de l'application : un fichier par jour (`optixplus-AAAAMMJJ.log`) conservé 14 jours, dans `%LOCALAPPDATA%\OptixPlus\logs` (et non plus dans `%APPDATA%`). Chaque ligne porte l'heure à la milliseconde, le niveau, le fil, le logger et la fonction, avec l'exception complète. Les phases (démarrage, traitements longs) sont journalisées avec leur durée. La désinstallation propose aussi de supprimer ce dossier.

### Corrigé
- Mise à jour automatique : la release utilise l'étiquette `v1.3.0`, lisible par les versions 1.2.3 et antérieures qui exigent un numéro en trois parties.
- Link Checker : un fichier inclus illisible n'arrête plus toute l'analyse, il est signalé dans les contrôles du projet.
- Lecteur de logs : une ligne sans horodatage (pile d'appels, suite d'un message) complète le message précédent au lieu de former une ligne à part.

## [1.2.3] - 2026-11-04

### Corrigé
- Mise à jour automatique : le raccourci du bureau n'est plus recréé s'il avait été supprimé.

## [1.2.2] - 2026-11-04

### Ajouté
- OptixPlus est distribué sous licence MIT. Les licences des composants tiers (Qt et QtAds en LGPL, openpyxl, PyYAML et truststore en MIT) sont livrées avec l'application, et la fenêtre « À propos » propose de les ouvrir.

## [1.2.1] - 2026-10-07

### Corrigé
- Statistiques : les projets FT Optix 1.3 donnent maintenant leurs pages. Leurs pages principales sont des panneaux rangés sous `UI/Screens` (et non des écrans) et leurs onglets sont des `PanelLoader` pilotés par des boutons de navigation : OptixPlus les reconnaît, avec les onglets imbriqués (« Page/Onglet/Onglet ») et sans compter la page d'attente du démarrage.
- Statistiques : les liens relatifs vers des tags étaient résolus depuis le mauvais nœud, ce qui sous-estimait un peu le nombre de tags utilisés.

## [1.2.0] - 2026-10-07

### Ajouté
- Nouvel outil **Statistiques** (Ctrl+5) : analyse d'un dossier de projet **ou de runtime** FT Optix et affichage des chiffres clés, avec export CSV.
  - Version de FT Optix Studio, nombre de nœuds (celui de Studio et celui compté par OptixPlus).
  - Automates : pilotes et stations (adresse, port), tags synchronisés dont structures, **tags utilisés** et inutilisés (projet entier ; les accès depuis du code NetLogic ne sont pas détectés, un avertissement le signale).
  - Pages : une ligne par page principale et par onglet (« Page/Onglet/Onglet »), avec liaisons et tags distincts ; seul l'onglet final compte, puisque c'est lui qui charge et rafraîchit ses tags ; page ou onglet le plus chargé et moyenne.
  - Pages à mettre en évidence : Paramètres › Statistiques, liste vide au départ, à laquelle on ajoute les mots-clés (par exemple « Travail, Work ») des pages dont on veut connaître le nombre de tags.
  - Autres objets : alarmes, NetLogic, enregistreurs, images et polices ; pour un runtime, taille des bases de données.

### Modifié
- Le chargement de l'arbre d'un projet (`OptixProject`) est partagé par les outils (`common/optix/model`) ; le Contrôle des liens s'en sert sans changement de comportement.

## [1.1.1] - 2026-09-24

### Ajouté
- Paramètres › Général, rubrique « Messages » : deux cases, cochées par défaut, pour afficher ou non la bulle qui signale qu'OptixPlus reste actif après la fermeture de sa fenêtre, et le message qui explique pourquoi Impr. écran ne fait rien quand OptixPlus est lancé en administrateur.

### Modifié
- Notifications Windows : l'en-tête affiche « OptixPlus » (avec son icône). Le nom de l'auteur n'apparaît plus que dans la fenêtre À propos : l'éditeur (Applications installées) et les propriétés de l'exécutable indiquent « OptixPlus ».
- Titre de la fenêtre et de la barre des tâches : « OptixPlus - Outil » (le nom de l'application en tête, séparé par un simple tiret).
- Lecteur de logs, Contrôle des liens et Comparaison : plus de trait sur les séparations entre les zones (elles restent déplaçables) ; un peu plus d'espace entre le tableau et le détail dans le Lecteur de logs et le Contrôle des liens.
- Ascenseurs : poignées arrondies comme le reste de l'application, plus de carré visible dans le coin entre les deux ascenseurs, et la ligne des titres de colonnes se prolonge jusqu'au bord, au-dessus de l'ascenseur vertical.
- Lecteur de logs : le fichier journal lu est propre à chaque automate (champ « Fichier journal » de sa fiche, `FTOptixRuntime.0.log` par défaut) ; on peut ainsi lire le journal d'un FT Optix de développement sans toucher aux autres automates. Le nom commun réglé jusqu'ici est repris dans chaque fiche.

### Corrigé
- Lecteur de logs : les infobulles des boutons des onglets (fermer l'onglet, liste des onglets, détacher le groupe…) s'affichent en français, et non plus en anglais.

## [1.1.0] - 2026-09-24

### Ajouté
- Version portable : `OptixPlus-Portable-X.Y.Z.exe`, un seul fichier à lancer sans installation. Elle fonctionne en mode découverte : pas d'icône dans la zone de notification, rien d'écrit dans le registre, et la surveillance de FT Optix Studio s'arrête à la fermeture de la fenêtre. Les réglages sont les mêmes que ceux de la version installée.
- L'À propos et la page Validation auto indiquent le mode découverte.
- OptixPlus lancé en administrateur : un appui sur Impr. écran seule (sans Alt, Ctrl, Maj ni Windows, qui fonctionnent) dans une de ses fenêtres affiche un message qui explique pourquoi la capture n'a pas lieu (Windows bloque les logiciels de capture lancés normalement) et comment faire ; « Ne plus afficher ce message » est mémorisé.

### Modifié
- Nouvelle icône, sur le modèle de celle de FT Optix Studio : même disque en violet, trou rond centré, « + » détouré de blanc à la place du « x ».
- Lecteur de logs : chaque automate a désormais sa propre fiche, avec un nom, une adresse IP, un identifiant, un mot de passe et un dossier des journaux. Seul le dossier est obligatoire : l'adresse IP ne sert qu'à un dossier relatif, qui se trouve sur l'automate. Le dossier est soit relatif à l'automate (`Optix\Log`), soit un dossier local ou un chemin réseau complet. « Dupliquer » crée un automate à partir d'un autre. Ces réglages sont maintenant dans la fenêtre Paramètres (catégorie « Lecteur de logs »), et le bouton « Paramètres du lecteur » de la barre d'outils est retiré ; les anciennes adresses et identifiants y sont repris automatiquement.
- Lecteur de logs : le chemin du nœud s'affiche dans l'en-tête du détail, à droite du numéro de ligne (clic droit : le copier) ; la zone de détail, plus basse d'une ligne, laisse une ligne de plus au tableau.
- Menu de l'icône de la zone de notification allégé : Ouvrir OptixPlus, Surveillance active, Rechercher les mises à jour, À propos, Quitter. Les outils et les paramètres s'ouvrent depuis la fenêtre.
- Page Validation auto : les boutons en doublon de la barre d'outils sont retirés (Suspendre la surveillance, Effacer, Ouvrir le fichier journal) ; « Ouvrir le dossier du journal » passe dans la barre d'outils.
- Réglages de la Validation auto déplacés dans la fenêtre Paramètres (catégorie « Validation auto »), appliqués par OK ou Appliquer ; la page de l'outil garde l'état et le journal, et sa barre d'outils ouvre ces réglages (« Paramètres de la surveillance… »).
- Barre d'état : le numéro de version ne touche plus le bord droit de la fenêtre agrandie.
- Contrôle des liens : la progression de l'analyse et le bouton Annuler s'affichent sur la ligne « Afficher », à la place de la synthèse ; le tableau des résultats ne change plus de taille à chaque analyse.
- Fermer la fenêtre de la version installée : si la surveillance de FT Optix Studio est active, OptixPlus reste dans la zone de notification et le signale par une bulle ; si elle est suspendue, OptixPlus se ferme complètement.
- Installation dans `C:\Program Files\OptixPlus`, comme un logiciel classique, pour tous les utilisateurs du poste (une confirmation administrateur est demandée, y compris pour les mises à jour). Une version 1.0.0 installée dans le profil est remplacée, réglages conservés.

### Corrigé
- Tableaux et arborescences de tous les outils : l'ascenseur vertical commence sous la ligne des titres de colonnes au lieu d'empiéter dessus.
- Lecteur de logs : la pastille de l'onglet suit l'état de la connexion (elle restait verte après une perte de connexion). Le voyant de la barre du bas, devenu inutile, est retiré ; cette barre prend le fond de la page, sans filet de séparation.
- Changement de thème : une erreur interrompait la recoloration des icônes (barres d'outils des outils comprises).
- Raccourcis des outils (F5 : Analyser…) actifs dès l'affichage de l'outil : il fallait auparavant cliquer d'abord dans sa page. À l'ouverture d'un outil, le focus clavier passe dans sa page.
- OptixPlus n'est plus lancé avec les droits administrateur par l'installateur (case « Lancer OptixPlus », relance après mise à jour) : une fenêtre élevée empêchait les logiciels de capture d'écran (Greenshot…) de recevoir leurs raccourcis. Lancé volontairement en administrateur, il le reste.
- Recherche de mise à jour : la connexion sécurisée à GitHub est vérifiée par Windows, ce qui corrige l'erreur « CERTIFICATE_VERIFY_FAILED » sur les postes où le certificat racine n'était pas encore installé ou derrière un antivirus ou un proxy qui inspecte le HTTPS.
- La page Validation auto ne reste plus abonnée au service de surveillance après sa fermeture (changement de langue, fenêtre refermée).

## [1.0.0] - 2026-09-23

### Ajouté
- Socle de l'application : fenêtre principale avec barre latérale, page d'accueil, journal intégré, paramètres, « À propos ».
- Icône OptixPlus (anneau violet et « + »).
- Instance unique : un second lancement ramène la fenêtre existante.
- Icône dans la zone de notification en mode installé.
- Interface bilingue français / anglais, qui suit la langue de Windows ; chaque texte affiché est vérifié dans les deux langues. La ligne de commande suit la même langue que la fenêtre.
- Thèmes Système, Clair et Sombre.
- Mises à jour par les Releases GitHub : recherche automatique (au démarrage, tous les jours ou toutes les semaines) ou à la demande depuis le menu Aide, le tray et les Paramètres ; préversions en option.
  - Notes de version affichées avant de choisir : Installer maintenant, Plus tard ou Ignorer cette version.
  - Installateur téléchargé puis vérifié par son empreinte SHA-256 avant tout lancement.
- Fenêtre Nouveautés au premier lancement d'une nouvelle version, et à tout moment depuis le menu Aide.
- Installateur Windows : installation sans droits administrateur, français ou anglais selon Windows, démarrage avec Windows au choix, désinstallation qui demande avant d'effacer les réglages.
- Reprise des anciens outils proposée à l'installation (décochée) : réglages de Log Reader, Link Checker, Compare et Auto Validate, retrait du démarrage automatique de l'ancien OptixAutoValidate. Rien n'est supprimé des anciens outils, et aucun réglage d'OptixPlus n'est écrasé.
- Outil **Validation auto** (ex-OptixAutoValidate) : validation automatique de la boîte « Le projet existe déjà » de FT Optix Studio.
  - Détection par événements Windows au lieu d'un balayage des fenêtres toutes les 150 ms : consommation quasi nulle au repos.
  - Réglages et journal de la surveillance réunis sur une seule page ; carte sur l'accueil ; état dans la barre d'état et l'infobulle du tray.
  - Icône du tray grisée quand la surveillance est suspendue.
- Outil **Contrôle des liens** (ex-Optix LinkCheck) : détection et réparation des DynamicLink cassés d'un projet FT Optix.
  - Analyse et corrections en arrière-plan, analyse annulable, progression sur les fichiers réellement inclus.
  - Projets récents partagés, affichés sur l'accueil (un clic ouvre le projet).
  - Statistiques complètes, y compris les liens vers les objets internes ; avertissement si FT Optix Studio est ouvert avant d'écrire.
  - Mode ligne de commande conservé : `optixplus linkcheck <dossier> [--fix-prefix]`.
- Outil **Comparaison** (ex-FTOCompare) : comparaison runtime ⇄ projet, plan de décision, application sécurisée.
  - Interface et rapports Markdown / HTML bilingues ; menus de FTOCompare réunis dans la barre d'actions de l'outil.
  - Historique des couples, arbitrages mémorisés et dernier export rangés dans les réglages d'OptixPlus.
  - Le projet comparé rejoint les projets récents ; un projet récent s'ouvre aussi dans Comparaison.
- Outil **Lecteur de logs** (ex-pyFTOLogReader) : suivi en direct du journal runtime des automates FT Optix.
  - Plusieurs journaux ouverts en onglets, à la façon de Visual Studio : onglets côte à côte (gauche/droite, haut/bas) par glisser-déposer, ou sortis dans des fenêtres flottantes.
  - Chaque onglet porte un voyant de connexion et le nombre d'erreurs arrivées pendant qu'il était caché.
  - Les onglets ouverts et leur disposition sont rouverts à la prochaine ouverture (réglable).
  - Automates récents sur l'accueil (un clic ouvre leur journal) ; « Ouvrir un journal… » dans le menu du tray.
  - Réglages rangés dans les paramètres d'OptixPlus, mots de passe toujours chiffrés par la DPAPI Windows.

### Corrigé (par rapport à l'ancien pyFTOLogReader)
- Un partage réseau qui ne répond plus n'oblige plus à tuer le fil de lecture : la lecture bloquée est annulée proprement, et la fermeture ne provoque plus de plantage.
- Le suivi dort vraiment entre deux relectures au lieu de se réveiller en boucle.
- Environ un tiers de mémoire en moins par ligne : la ligne brute est reconstruite à la demande.
- Compteurs d'erreurs et d'avertissements tenus à jour au fil de l'eau, sans recompter tout le journal.
- Réglages validés au chargement : une valeur invalide revient au défaut au lieu de bloquer le démarrage.
- Les barres de filtres et de période passent à la ligne et la barre d'état s'abrège quand la place manque : deux journaux tiennent côte à côte.

### Corrigé (par rapport à l'ancien FTOCompare)
- La prévisualisation du plan est calculée en arrière-plan : l'interface ne se fige plus sur un gros projet.
- La vue diff construit ses lignes à la demande : quelques centaines d'entrées au lieu d'un objet par ligne.
- Recherche d'un fichier de l'inventaire par index, au lieu d'un parcours complet à chaque appel.
- Le jargon « hunk » est remplacé par « différence » dans l'interface et les messages.
- Couleurs issues du thème (lisibles en sombre) ; libellés définis une seule fois pour l'interface et les rapports.
- La fermeture de la boîte d'application attend la fin d'une restauration en cours, sans délai arbitraire.

### Corrigé (par rapport à l'ancien Optix LinkCheck)
- Analyse environ quatre fois plus rapide sur un gros projet (17,7 s → 4,2 s sur un projet de 1,1 million de lignes) : les YAML générés par FT Optix sont lus directement, PyYAML ne servant plus qu'aux fichiers au format inhabituel. Résultats identiques, vérifiés nœud par nœud.
- Les corrections sont appliquées en tout ou rien : en cas d'échec, les fichiers déjà écrits sont restaurés.
- Le remplacement d'une cible porte sur la valeur exacte de la ligne, et non sur la première occurrence du texte.
- Les projets très profonds ne font plus planter la lecture (construction de l'arbre sans récursion).
- Un projet dont le nom est contenu dans un autre (« IHM » et « IHM_Ligne2 ») n'est plus confondu.

### Corrigé (par rapport à l'ancien OptixAutoValidate)
- La mise au premier plan de secours n'active plus la barre de menus de l'application en cours d'utilisation.
- Le focus n'est rendu à la fenêtre précédente que si l'utilisateur n'est pas passé à autre chose entre-temps.
