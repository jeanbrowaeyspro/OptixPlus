# OptixPlus

Boîte à outils FactoryTalk Optix réunie en une seule application Windows :

- **Log Reader** : suivi en direct du journal runtime des automates, filtres, export ;
- **Link Checker** : détection et réparation des DynamicLink cassés d'un projet ;
- **Compare** : comparaison runtime ↔ projet et application sécurisée des correctifs ;
- **Auto Validate** : validation automatique de la boîte « Le projet existe déjà » de FT Optix Studio ;
- **Statistiques** : chiffres clés d'un projet ou d'un runtime (version, automates, tags synchronisés et utilisés, pages et onglets).

Une fois installé, OptixPlus reste dans la zone de notification : son icône ouvre la fenêtre principale, et la surveillance de FT Optix Studio tourne en arrière-plan.

## Présentation en vidéo

https://github.com/user-attachments/assets/0b58164c-3580-470d-9846-f2a2080c5edc

## Installation

Télécharger `OptixPlus-Setup-X.Y.Z.exe` depuis les [Releases](https://github.com/jeanbrowaeyspro/OptixPlus/releases) et le lancer. L'installation se fait dans `C:\Program Files\OptixPlus`, pour tous les utilisateurs du poste (confirmation administrateur demandée). Elle propose :

- de démarrer OptixPlus avec Windows (coché) ;
- si les anciens outils sont détectés, d'importer leurs réglages et de retirer le démarrage automatique de l'ancien OptixAutoValidate (décochés). Rien n'est supprimé des anciens outils.

**Version portable** : `OptixPlus-Portable-X.Y.Z.exe`, publiée avec chaque release, se lance sans installation (mode découverte). Pas d'icône dans la zone de notification ni de démarrage avec Windows, rien n'est écrit dans le registre, et la surveillance de FT Optix Studio ne tourne que tant que la fenêtre est ouverte. Les mises à jour ouvrent la page de téléchargement.

L'exécutable n'est pas signé : Windows SmartScreen peut afficher « Windows a protégé votre ordinateur ». Cliquer sur « Informations complémentaires », puis « Exécuter quand même ». L'empreinte SHA-256 publiée avec chaque release permet de vérifier le fichier.

Les mises à jour se font ensuite depuis OptixPlus (menu Aide, tray ou Paramètres) : l'installateur est téléchargé, vérifié par son empreinte, puis installé en silencieux.

## Ressources

Mesures sur l'exécutable construit (Windows 11) :

| Mesure | Valeur |
|---|---|
| Installateur | 23,6 Mo |
| Application installée | 70,6 Mo |
| Démarrage jusqu'à la fenêtre prête | 0,6 s |
| Mémoire, fenêtre ouverte sur l'accueil | 74 à 80 Mo |
| Mémoire, un outil ouvert | 77 à 87 Mo |
| Processeur au repos | environ 0,2 % d'un cœur |

## Développement

```bash
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt -e .
.venv\Scripts\python -m pytest
```

Tests sur des données réelles, facultatifs : `OPTIXPLUS_COMPARE_DATA` (dossier d'un couple réel pour Compare, avec son `optixplus_expected.json`) et `OPTIXPLUS_OPTIX_SAMPLES` (dossiers de projets Optix séparés par `;`, lus par la lecture directe et par PyYAML, qui doivent donner le même résultat). Les données ne sont jamais modifiées : les tests travaillent sur des copies.

Lancer depuis les sources : `.venv\Scripts\python -m optixplus` (mode découverte, sans tray) ou `--installe` (mode installé, avec tray). `--outil <id>` ouvre directement un outil (`logreader`, `linkcheck`, `compare`, `autovalidate`).

Réglages : `%APPDATA%\OptixPlus`, journaux : `%LOCALAPPDATA%\OptixPlus\logs`.

## Construction et publication

```bash
.venv\Scripts\python tools\build.py                 # dist\OptixPlus\ + dist\OptixPlus-Setup-<version>.exe (+ .sha256)
.venv\Scripts\python tools\build.py --no-installer  # exécutable seul
```

Pré-requis : Inno Setup 6 (`winget install JRSoftware.InnoSetup`) et GitHub CLI (`gh`) connecté.

Versions : essai `X.Y.n` (préversion GitHub, branche `essai`), livraison `X.Y` ou `X.Y.0` (branche `main`, qui ne porte que les livraisons). Le numéro est dans `src/optixplus/version.py`, les notes dans la rubrique `## [X.Y.n]`, `## [X.Y]` ou `## [X.Y.0]` du CHANGELOG.

Publication depuis la branche `essai` par `publier.cmd` (`-Verifier` : contrôles, tests et construction sans rien publier). Il appelle le script de publication commun aux applications de l'auteur, réglé par `publication.json` : contrôle de confidentialité, tests, traductions, `tools\build.py`, installateur et portable joints avec leurs `.sha256`.

## Langues

L'interface suit la langue de Windows (français ou anglais) ; un réglage permet de la forcer, avec effet immédiat. Les textes sources sont en anglais, le catalogue français est `src/optixplus/i18n/fr.json`. `tools/i18n_check.py` signale les traductions manquantes.

## Licence

OptixPlus est distribué sous licence MIT ([LICENSE](LICENSE)). Les composants tiers (Qt et QtAds en LGPL, openpyxl, PyYAML et truststore en MIT) sont listés dans [THIRD-PARTY-NOTICES.txt](THIRD-PARTY-NOTICES.txt), textes LGPL dans [licenses](licenses).

## Auteur

Jean Browaeys — Automaticien Indépendant

Propulsé par Claude Opus 5.5.
