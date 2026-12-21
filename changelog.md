# Changelog AtmoSwing-vigicrues


## v1.3.3 - 21 Décembre 2026

### Ajouts

*   `TransferSftpOut` : le transfert est retenté en cas d'échec de connexion ou de transfert (ex. proxy qui ne parvient pas à joindre le serveur). Nouvelles options `attempts` (nombre de tentatives, 3 par défaut) et `retry_delay` (délai entre les tentatives, 60 s par défaut). Les fichiers déjà envoyés ne sont pas renvoyés. Les échecs d'authentification ne sont pas retentés, afin de ne pas faire bannir l'adresse IP par le serveur.
*   `TransferSftpOut` : nouvelle option `timeout`, délai maximal d'établissement de la connexion (30 s par défaut), désormais aussi appliqué aux connexions directes (sans proxy).

### Corrections

*   En cas d'échec d'AtmoSwing Forecaster, ses sorties standard et d'erreur sont journalisées : elles contiennent les erreurs survenues avant l'écriture de son journal (fichier batch introuvable ou invalide, par exemple).
*   Le journal d'AtmoSwing Forecaster n'est plus affiché s'il n'a pas été mis à jour par l'exécution qui a échoué : il provenait d'une exécution antérieure et induisait en erreur.


## v1.3.2 - 6 Novembre 2026

### Changements

*   Python 3.9 (en fin de vie) n'est plus pris en charge : Python 3.10 ou plus récent est requis.
*   Image Docker basée sur AtmoSwing Forecaster v3.1.1, qui corrige la lecture des fichiers GRIB dont les niveaux ne sont pas ordonnés.
*   Message d'erreur plus explicite lorsque le paquet Python eccodes est absent.
*   `DownloadEcmwfData` : le téléchargement et le découpage de chaque variable sont journalisés séparément, avec le chemin du fichier téléchargé (grille complète, dans le répertoire temporaire).
*   `DownloadEcmwfData` : un échec du découpage n'est plus présenté comme un échec du téléchargement. Il interrompt l'exécution (code de retour -1) sans reculer la date de la prévision, ce qui évite de télécharger inutilement les runs précédents.

### Corrections

*   `DownloadEcmwfData` : les champs sont enregistrés par échéance puis par niveau croissant, comme dans les fichiers du CEP diffusés auparavant.
*   `DownloadEcmwfData` : sous Windows (ex. avec conda), le processus pouvait s'arrêter sans message d'erreur lors du découpage des fichiers GRIB, laissant un fichier `.part` vide. Les messages GRIB sont désormais lus en Python et transmis à eccodes en mémoire.


## v1.3.1 - 30 Octobre 2026

### Ajouts

*   `DownloadEcmwfData` : complète le run précédent s'il manque (ex. après une panne), car AtmoSwing y lit les premières échéances d'une prévision. Option `previous_runs` (par défaut 1, 0 pour désactiver). Un échec sur ce run est seulement signalé.


## v1.3.0 - 27 Octobre 2026

### Changements incompatibles

*   Codes de retour modifiés (voir « Changements ») : les scripts de supervision testant le code de retour doivent être adaptés.
*   Python 3.9 ou supérieur requis.
*   Configuration chargée avec `yaml.safe_load` : les balises YAML propres à Python (ex. `!!python/...`) ne sont plus acceptées.

### Ajouts

*   Pré-action `DownloadEcmwfData` : téléchargement des prédicteurs du CEP depuis les données ouvertes ECMWF (`ecmwf-opendata`), en remplacement du dépôt SFTP. Les champs GRIB2 sont découpés sur le domaine, sans conversion, avec reprise des téléchargements interrompus. Seules les prévisions de 00h et 12h sont téléchargées par défaut (celles utilisées par le jeu de données `Custom_Vigicrues_IFS`).
*   `DownloadEcmwfData` nécessite une version récente d'AtmoSwing Forecaster, définissant les codes GRIB2 des variables IFS (déjà incluse dans l'image Docker).
*   Options `proxy_type` (`http`, `socks4`, `socks5`), `proxy_username` et `proxy_password` pour les transferts SFTP et FTP.
*   Option `known_hosts` pour vérifier la clé du serveur SFTP (recommandé).
*   Option `timeout` pour le téléchargement des données GFS.
*   Dépendances optionnelles via `pip install atmoswing-vigicrues[grib]`.

### Changements

*   Codes de retour : -1 si les pré-actions échouent pour toutes les dates tentées (AtmoSwing n'est plus lancé), 1 si une post-action ou une dissémination échoue.
*   Messages émis via `logging`, avec horodatage et niveau.
*   Récupération SFTP : décompression des fichiers compressés seuls (`.gz`, `.bz2`, `.xz`) et extraction sécurisée des archives tar.
*   Paquet décrit uniquement par `pyproject.toml` (`setup.py` et `setup.cfg` supprimés).
*   Image Docker basée sur AtmoSwing Forecaster v3.1.0 (Ubuntu 26.04, Python 3.14), épinglée par digest et vérifiée avant publication. Le module y est installé dans un environnement virtuel (`/opt/venv`).
*   CI : flake8 bloquant, tests de Python 3.9 à 3.15, publication PyPI par « trusted publishing ».

### Corrections

*   Les dépendances du paquet n'étaient pas installées depuis PyPI.
*   Image Docker : le module n'était pas installé et les transformations GRIB ne pouvaient décoder aucun fichier.
*   Les erreurs de configuration et les dates mal formatées sont signalées par un message explicite.
*   `python -m atmoswing_vigicrues` transmet le code de retour au système.
*   Proxys : le transfert FTP ne détourne plus toutes les connexions du processus, la récupération SFTP passe réellement par le proxy HTTP, et les proxys vides de `DownloadGfsData` sont ignorés.
*   Transferts SFTP/FTP : connexions fermées, échecs signalés sans exception, répertoire FTP vide accepté.
*   Diffusion : les exports JSON en erreur sont remplacés sur le serveur distant, et une diffusion sans fichier n'est plus un échec.
*   Export BdApBp : les fichiers en erreur sont régénérés et les codes d'erreur 100 et 110 sont conservés.
*   Export PRV : les fichiers netCDF sont toujours fermés.
*   Dates MJD infra-journalières erronées.
*   Erreurs d'AtmoSwing Forecaster signalées deux fois.
*   `TransformEcmwfData` s'affichait comme « Transformation données GFS ».
*   Les transformations GRIB signalent l'absence d'`atmoswing-toolbox` dès leur création.


## v1.2.0 - 11 Avril 2025

### Corrections

*   Correction du support des proxys HTTP dans le téléversement SFTP.


## v1.1.9 - 11 Avril 2025

### Changements

*   Amélioration du support des proxys HTTP dans le téléversement SFTP.


## v1.1.8 - 28 Mars 2025

### Changements

*   Dissémination FTP: si le fichier est déjà présent, il n'est pas écrasé.


## v1.1.7 - 27 Mars 2025

### Ajouts

*   Ajout d'une dissémination des résultats par FTP.


## v1.1.6 - 04 Août 2023

### Ajouts

*   Ajout d'une option en ligne de commande pour spécifier l'intervalle de temps.
*   Ajout de 'time_increment' et 'time_step_back' comme options de DownloadGfsData.


## v1.1.5 - 02 Juillet 2023

### Corrections

*   Conversion du format des dates dans les exports pour assurer la compatibilité.
*   Correction d'un problème avec la transformation des fichiers grib du CEP.


## v1.1.4 - 08 Juin 2023

### Changements

*   Ajout de messages sur les téléchargements GFS.

### Corrections

*   Correction de problèmes avec le rapatriement SFTP.


## v1.1.3 - 20 Mai 2023

### Changements

*   Mise à jour de l'image d'AtmoSwing Forecaster.


## v1.1.2 - 16 Mai 2023

### Corrections

*   Retour négatif si des fichiers ne sont pas disponibles pour l'heure donnée sur le serveur SFTP.


## v1.1.1 - 15 Mai 2023

### Ajouts

*   Ajout du nombre de fichiers récupérés par SFTP.
*   Ajout de l'affichage du contenu du journal du Forecaster en cas d'erreur.

### Changements

*   Exécute toujours les post-actions et contrôle si les fichiers cibles existent avant
    de les écraser


## v1.1.0 - 12 Mai 2023

### Ajouts

*   Ajout de la version courte des arguments.
*   Ajout de l'option only_relevant_stations dans le fichier json généré.
*   Ajout de l'option de formatage de la date pour l'export PRV.
*   Option pour spécifier les variables du rapatriement SFTP.
*   Option pour sauter l'action AtmoSwing Forecaster.
*   Ajout de tests

### Changements

*   Le flux de prévision continue même si les pré-actions ont échoué.
*   La prévision s'arrête si le AtmoSwing Forecaster échoue.
*   Si des fichiers sont déjà présents, la connexion SFTP n'est pas créée.
*   Les post-actions ne sont effectuées que si de nouveaux fichiers sont disponibles.
*   Mise à jour des actions transformant les fichiers grib.

### Corrections

*   Mise à jour de l'utilisation de Paramiko.
*   Correction de variables GFS manquantes.
*   Correction de problèmes de style de code.


## v1.0.4 - 10 Mai 2023

### Ajouts

*   Ajouts de messages pour renseigner sur le succès (ou non) après l'exécution d'une action.
*   Ajouts du nom de l'action (selon le fichier de configuration) dans les messages.
*   La plage temporelle dans laquelle les fichiers des modèles météo sont cherchés peut être spécifié par pré-action.

### Changements

*   Les post-actions échouent lorsqu'il n'y a pas de fichier disponible
*   Le flux de la prévision est arrêté lorsqu'une pré-action échoue.


## v1.0.3 - 08 Mai 2023

### Changements

*   Mise à jour de l'image d'AtmoSwing Forecaster.


## v1.0.2 - 05 Mai 2023

### Corrections

*   Support de caractères spéciaux dans les fichiers de config (p.ex. mots de passe).


## v1.0.1 - 18 Avril 2023

### Ajouts

*   Ajout de tags aux conteneurs Dockers.

### Corrections

*   Correction du nom des fichiers GFS téléchargés.
*   Ajout d'un retour positif après téléchargement des données par SFTP.


## v1.0.0 - 17 Avril 2023

Release initiale.
