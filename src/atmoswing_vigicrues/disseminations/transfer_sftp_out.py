import logging
import os
import socket
import time

import paramiko

import atmoswing_vigicrues as asv

from .dissemination import Dissemination

logger = logging.getLogger(__name__)


class TransferSftpOut(Dissemination):
    """
    Transfer des résultats par SFTP.

    Parameters
    ----------
    name: str
        Le nom de l'action
    options: dict
        Un dictionnaire contenant les options de l'action. Les champs possibles sont:

        * local_dir : str
            Répertoire local contenant les fichiers à exporter.
        * extension : str
            Extension des fichiers à exporter.
        * hostname : str
            Adresse du serveur pour la diffusion des résultats.
        * port : int
            Port du serveur distant.
        * username : str
            Utilisateur ayant un accès au serveur.
        * password : str
            Mot de passe de l'utilisateur sur le serveur.
        * proxy_type : str
            Type de proxy : 'http' (méthode CONNECT), 'socks4' ou 'socks5'
            (par défaut: 'http').
        * proxy_host : str
            Adresse du proxy, si nécessaire.
        * proxy_port : int
            Port du proxy si nécessaire (par défaut: 8080).
        * proxy_username : str
            Utilisateur du proxy, si nécessaire (authentification Basic pour
            HTTP, utilisateur/mot de passe pour SOCKS5, identifiant seul pour
            SOCKS4).
        * proxy_password : str
            Mot de passe de l'utilisateur du proxy, si nécessaire.
        * remote_dir : str
            Chemin sur le serveur distant où enregistrer les fichiers.
        * known_hosts : str
            Fichier known_hosts (format OpenSSH, ex. produit par 'ssh-keyscan')
            contenant la clé du serveur. Si défini, l'identité du serveur est
            vérifiée avant l'envoi du mot de passe (recommandé).
        * timeout : float
            Délai maximal (en secondes) pour l'établissement de la connexion,
            directe ou via le proxy (par défaut: 30). Un proxy peut avoir son
            propre délai, plus court, qui prévaut alors.
        * attempts : int
            Nombre maximal de tentatives de transfert (par défaut: 3). Une
            nouvelle tentative n'est faite qu'en cas d'échec de connexion ou de
            transfert, jamais en cas d'échec d'authentification (un mot de passe
            erroné répété pourrait faire bannir l'adresse IP par le serveur).
        * retry_delay : float
            Délai (en secondes) entre deux tentatives (par défaut: 60).

    Attributes
    ----------
    type_name : str
        Le nom du type de l'action.
    name : str
        Le nom de l'action.
    local_dir : str
        Répertoire local contenant les fichiers à exporter.
    extension : str
        Extension des fichiers à exporter.
    hostname : str
        Adresse du serveur pour la diffusion des résultats.
    port : int
        Port du serveur distant.
    username : str
        Utilisateur ayant un accès au serveur.
    password : str
        Mot de passe de l'utilisateur sur le serveur.
    proxy_type : str
        Type de proxy ('http', 'socks4' ou 'socks5').
    proxy_host : str
        Adresse du proxy, si nécessaire.
    proxy_port : int
        Port du proxy si nécessaire (par défaut: 8080).
    proxy_username : str
        Utilisateur du proxy (None si non défini).
    proxy_password : str
        Mot de passe de l'utilisateur du proxy (None si non défini).
    remote_dir : str
        Chemin sur le serveur distant où enregistrer les fichiers.
    host_key : paramiko.PKey
        Clé attendue du serveur (None si l'identité du serveur n'est pas vérifiée).
    timeout : float
        Délai maximal (en secondes) pour l'établissement de la connexion.
    attempts : int
        Nombre maximal de tentatives de transfert.
    retry_delay : float
        Délai (en secondes) entre deux tentatives.
    """

    def __init__(self, name, options):
        """
        Initialisation de l'instance TransferSftp
        """
        self.type_name = "Transfert SFTP"
        self.name = name
        self.local_dir = options['local_dir']
        self.extension = options['extension']
        self.hostname = options['hostname']
        self.port = int(options['port'])
        self.username = options['username']
        self.password = options['password']
        self.remote_dir = options['remote_dir']

        self.proxy_type = asv.utils.parse_proxy_type(options.get('proxy_type'))
        self.proxy_username, self.proxy_password = \
            asv.utils.parse_proxy_credentials(options, self.proxy_type)

        if 'proxy_host' in options and len(options['proxy_host']) > 0:
            self.proxy_host = options['proxy_host']
            if 'proxy_port' in options:
                if isinstance(options['proxy_port'], str) and len(
                        options['proxy_port']) > 0:
                    self.proxy_port = int(options['proxy_port'])
                elif isinstance(options['proxy_port'], int):
                    self.proxy_port = options['proxy_port']
                else:
                    raise asv.Error("Le port du proxy doit être une chaîne de "
                                    "caractères ou un entier.")
            else:
                self.proxy_port = 8080
        else:
            self.proxy_host = None

        self.host_key = None
        if options.get('known_hosts'):
            self.host_key = asv.utils.load_host_key(
                options['known_hosts'], self.hostname, self.port)

        self.timeout = self._number_option(options, 'timeout', 30, float)
        self.attempts = self._number_option(options, 'attempts', 3, int)
        self.retry_delay = self._number_option(options, 'retry_delay', 60, float,
                                               allow_zero=True)

        super().__init__()

    def run(self, date) -> bool:
        """
        Exécution de la diffusion par SFTP.

        En cas d'échec de connexion ou de transfert, le transfert est retenté
        (voir les options 'attempts' et 'retry_delay'). Les fichiers déjà
        présents sur le serveur ne sont pas renvoyés lors d'une nouvelle tentative.

        Parameters
        ----------
        date : datetime.datetime
            Date de la prévision.

        Returns
        -------
        bool
            Vrai (True) en cas de succès, faux (False) autrement.
        """
        if not self._file_paths:
            logger.info("  -> Aucun fichier à traiter")
            return True

        for attempt in range(1, self.attempts + 1):
            if attempt > 1:
                logger.warning(f"Nouvelle tentative de diffusion SFTP "
                               f"({attempt}/{self.attempts}) dans "
                               f"{self.retry_delay:g} s.")
                time.sleep(self.retry_delay)

            try:
                self._transfer(date)
                return True

            # Échecs définitifs : une nouvelle tentative n'y changerait rien.
            except paramiko.ssh_exception.PasswordRequiredException as e:
                logger.error(f"SFTP PasswordRequiredException {e}")
                return False
            except paramiko.ssh_exception.BadAuthenticationType as e:
                logger.error(f"SFTP BadAuthenticationType {e}")
                return False
            except paramiko.ssh_exception.AuthenticationException as e:
                logger.error(f"SFTP AuthenticationException {e}")
                return False
            except FileNotFoundError as e:
                logger.error(f"SFTP FileNotFoundError {e}")
                return False

            # Échecs possiblement passagers (réseau, proxy) : nouvelle tentative.
            except paramiko.ssh_exception.ChannelException as e:
                logger.error(f"SFTP ChannelException {e}")
            except paramiko.ssh_exception.ProxyCommandFailure as e:
                logger.error(f"SFTP ProxyCommandFailure {e}")
            except paramiko.ssh_exception.SSHException as e:
                logger.error(f"SFTP SSHException {e}")
            except Exception as e:
                logger.error(f"La diffusion SFTP a échoué ({e}).")

        return False

    def _transfer(self, date):
        """
        Connexion au serveur et envoi des fichiers (une tentative).

        Parameters
        ----------
        date : datetime.datetime
            Date de la prévision.
        """
        sock = None
        transport = None
        sftp = None
        try:
            if self.proxy_host:
                sock = asv.utils.connect_via_proxy(
                    self.proxy_type, self.proxy_host, self.proxy_port,
                    self.hostname, self.port, timeout=self.timeout,
                    username=self.proxy_username, password=self.proxy_password)
            else:
                sock = socket.create_connection((self.hostname, self.port),
                                                timeout=self.timeout)
                sock.settimeout(None)

            transport = paramiko.Transport(sock)

            # Verify the server key (if defined) and authenticate
            transport.connect(hostkey=self.host_key, username=self.username,
                              password=self.password)

            # Create SFTP client
            sftp = paramiko.SFTPClient.from_transport(transport)

            self._chdir_or_mkdir(self.remote_dir, sftp)
            self._chdir_or_mkdir(date.strftime('%Y'), sftp)
            self._chdir_or_mkdir(date.strftime('%m'), sftp)
            self._chdir_or_mkdir(date.strftime('%d'), sftp)

            for file in self._file_paths:
                filename = os.path.basename(file)
                asv.check_file_exists(file)

                # If file exists remotely, upload only if it must be replaced
                try:
                    remote_size = sftp.stat(filename).st_size
                except FileNotFoundError:
                    remote_size = None
                else:
                    if not self._must_replace(file, remote_size):
                        logger.info(f"Le fichier {filename} existe déjà sur le serveur "
                                    f"distant.")
                        continue
                    logger.info(f"Remplacement du fichier {filename} sur le serveur "
                                f"distant.")

                sftp.put(file, filename)

        finally:
            if sftp is not None:
                sftp.close()
            if transport is not None:
                transport.close()
            elif sock is not None:
                sock.close()

    @staticmethod
    def _number_option(options, key, default, cast, allow_zero=False):
        """
        Lecture d'une option numérique positive et facultative (vide ou absente :
        valeur par défaut).
        """
        value = options.get(key)
        if value is None or (isinstance(value, str) and not value.strip()):
            return default
        try:
            value = cast(value)
        except (TypeError, ValueError):
            raise asv.Error(f"L'option '{key}' doit être un nombre ({value}).")
        if value < 0 or (value == 0 and not allow_zero):
            qualifier = "positive ou nulle" if allow_zero else "strictement positive"
            raise asv.Error(f"L'option '{key}' doit être {qualifier} ({value}).")
        return value

    @staticmethod
    def _chdir_or_mkdir(dir_path, sftp):
        try:
            sftp.chdir(dir_path)
        except OSError:
            sftp.mkdir(dir_path)
            sftp.chdir(dir_path)
