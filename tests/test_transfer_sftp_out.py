import glob
import json
import os
import socket
import types
from datetime import datetime

import paramiko
import pytest

import atmoswing_vigicrues as asv

DIR_PATH = os.path.dirname(os.path.abspath(__file__))


@pytest.fixture
def options():
    options = asv.Options(
        types.SimpleNamespace(
            config_file=DIR_PATH + '/files/config_dissemination_sftp_adn.yaml'
        ))

    action_options = options.config['disseminations'][0]['with']
    action_options['local_dir'] = DIR_PATH + '/atmoswing-forecasts-v2.1'

    return action_options


class FakeSocket:
    def settimeout(self, value):
        pass

    def close(self):
        pass


@pytest.fixture(autouse=True)
def no_network_no_wait(request, monkeypatch):
    """
    Sans serveur SFTP (tests non marqués 'sftp') : pas de connexion réelle, et
    pas d'attente entre les tentatives. Les délais demandés sont enregistrés.
    """
    connections = []
    sleeps = []
    if request.node.get_closest_marker('sftp') is None:
        def fake_create_connection(address, timeout=None):
            connections.append((address, timeout))
            return FakeSocket()

        monkeypatch.setattr(socket, 'create_connection', fake_create_connection)
    monkeypatch.setattr(asv.disseminations.transfer_sftp_out.time, 'sleep',
                        sleeps.append)
    return types.SimpleNamespace(connections=connections, sleeps=sleeps)


@pytest.fixture
def forecast_files():
    return glob.glob(DIR_PATH + "/files/atmoswing-forecasts-v2.1/2022/12/16/*.nc")


@pytest.mark.sftp
def test_upload_nc_succeeds(options, forecast_files):
    action = asv.TransferSftpOut('Upload nc files over SFTP', options)
    action.feed(forecast_files)
    date = datetime(2022, 12, 16, 00)
    assert action.run(date)


def test_proxy_type_is_used_for_sftp_connection(options, forecast_files,
                                                monkeypatch):
    options['proxy_host'] = 'proxy.local'
    options['proxy_port'] = 1080
    options['proxy_type'] = 'SOCKS5'
    options['proxy_username'] = 'utilisateur'
    options['proxy_password'] = 1234
    options['attempts'] = 1
    tunnels = []

    def fake_connect_via_proxy(*args, **kwargs):
        tunnels.append((args, kwargs))
        raise asv.Error("arrêt du test")

    monkeypatch.setattr(asv.utils, 'connect_via_proxy', fake_connect_via_proxy)
    monkeypatch.setattr(paramiko, 'Transport',
                        lambda sock: pytest.fail("Connexion directe inattendue."))

    action = asv.TransferSftpOut('Upload nc files over SFTP', options)
    action.feed(forecast_files)
    assert not action.run(datetime(2022, 12, 16, 00))
    assert tunnels == [(('socks5', 'proxy.local', 1080, options['hostname'],
                         int(options['port'])),
                        {'timeout': 30.0, 'username': 'utilisateur',
                         'password': '1234'})]


def test_unknown_proxy_type_is_rejected(options):
    options['proxy_type'] = 'socks6'
    with pytest.raises(asv.Error):
        asv.TransferSftpOut('Upload nc files over SFTP', options)


class FakeSftp:
    def __init__(self, remote_files):
        self.remote_files = remote_files
        self.uploaded = []

    def chdir(self, path):
        pass

    def mkdir(self, path):
        pass

    def stat(self, filename):
        if filename not in self.remote_files:
            raise FileNotFoundError(filename)
        return types.SimpleNamespace(st_size=self.remote_files[filename])

    def put(self, local_path, filename):
        self.uploaded.append(filename)

    def close(self):
        pass


@pytest.fixture
def local_exports(tmp_path):
    ok_file = tmp_path / 'ok.json'
    ok_file.write_text(json.dumps({'status': 0, 'data': 'résultats'}))
    error_file = tmp_path / 'error.json'
    error_file.write_text(json.dumps({'status': 200, 'data': None}))
    nc_file = tmp_path / 'forecast.nc'
    nc_file.write_text('données netcdf')
    return [str(ok_file), str(error_file), str(nc_file)]


@pytest.mark.parametrize('remote_sizes, expected', [
    ({}, ['ok.json', 'error.json', 'forecast.nc']),
    ('same', ['error.json']),
    ({'ok.json': 5, 'error.json': 5, 'forecast.nc': 5}, ['ok.json', 'error.json']),
])
def test_upload_replaces_remote_exports_in_error(options, local_exports, monkeypatch,
                                                 remote_sizes, expected):
    if remote_sizes == 'same':
        remote_sizes = {os.path.basename(f): os.path.getsize(f)
                        for f in local_exports}
    sftp = FakeSftp(remote_sizes)
    monkeypatch.setattr(paramiko, 'Transport', lambda address: types.SimpleNamespace(
        connect=lambda hostkey, username, password: None, close=lambda: None))
    monkeypatch.setattr(paramiko.SFTPClient, 'from_transport',
                        lambda transport: sftp)

    action = asv.TransferSftpOut('Upload over SFTP', options)
    action.feed(local_exports)
    assert action.run(datetime(2022, 12, 16, 00))
    assert sftp.uploaded == expected


# (erreur, message, nombre de tentatives avec la valeur par défaut 'attempts: 3').
# Les échecs d'authentification ne sont jamais retentés.
SSH_ERRORS = [
    (paramiko.ssh_exception.PasswordRequiredException("clé"),
     "PasswordRequiredException", 1),
    (paramiko.ssh_exception.BadAuthenticationType("refusé", ['publickey']),
     "BadAuthenticationType", 1),
    (paramiko.ssh_exception.AuthenticationException("refusé"),
     "AuthenticationException", 1),
    (paramiko.ssh_exception.ChannelException(1, "canal"), "ChannelException", 3),
    (paramiko.ssh_exception.ProxyCommandFailure("proxy", "échec"),
     "ProxyCommandFailure", 3),
    (paramiko.ssh_exception.SSHException("ssh"), "SSHException", 3),
    (FileNotFoundError("absent"), "FileNotFoundError", 1),
]


@pytest.mark.parametrize('error, message, attempts', SSH_ERRORS)
def test_sftp_errors_are_reported(options, local_exports, monkeypatch, caplog, error,
                                  message, attempts, no_network_no_wait):
    closed = []

    def connect(hostkey, username, password):
        raise error

    monkeypatch.setattr(paramiko, 'Transport', lambda address: types.SimpleNamespace(
        connect=connect, close=lambda: closed.append(True)))

    action = asv.TransferSftpOut('Upload over SFTP', options)
    action.feed(local_exports)
    assert not action.run(datetime(2022, 12, 16, 00))
    assert f"SFTP {message}" in caplog.text
    assert closed == [True] * attempts
    assert no_network_no_wait.sleeps == [60.0] * (attempts - 1)


def test_known_hosts_key_is_used_for_sftp_connection(options, local_exports,
                                                     monkeypatch, tmp_path):
    key = paramiko.RSAKey.generate(1024)
    host_keys = paramiko.HostKeys()
    host_keys.add(options['hostname'], key.get_name(), key)
    host_keys.save(str(tmp_path / 'known_hosts'))
    options['known_hosts'] = str(tmp_path / 'known_hosts')
    host_keys_used = []

    def connect(hostkey, username, password):
        host_keys_used.append(hostkey)

    monkeypatch.setattr(paramiko, 'Transport', lambda address: types.SimpleNamespace(
        connect=connect, close=lambda: None))
    monkeypatch.setattr(paramiko.SFTPClient, 'from_transport',
                        lambda transport: FakeSftp({}))

    action = asv.TransferSftpOut('Upload over SFTP', options)
    action.feed(local_exports)
    assert action.run(datetime(2022, 12, 16, 00))
    assert host_keys_used == [key]


def fake_transport(connect):
    """Transport factice dont la méthode connect est fournie."""
    def factory(sock):
        return types.SimpleNamespace(connect=connect, close=lambda: None)
    return factory


def test_upload_is_retried_after_a_proxy_failure(options, local_exports, monkeypatch,
                                                 caplog, no_network_no_wait):
    options['proxy_host'] = 'proxy.local'
    options['proxy_port'] = 8080
    options['timeout'] = '45'
    options['retry_delay'] = 10
    tunnels = []

    def flaky_connect_via_proxy(*args, **kwargs):
        tunnels.append(kwargs['timeout'])
        if len(tunnels) == 1:
            raise asv.Error("Échec de la connexion via le proxy "
                            "(HTTP/1.1 502 cannotconnect).")
        return FakeSocket()

    sftp = FakeSftp({})
    monkeypatch.setattr(asv.utils, 'connect_via_proxy', flaky_connect_via_proxy)
    monkeypatch.setattr(paramiko, 'Transport', fake_transport(
        lambda hostkey, username, password: None))
    monkeypatch.setattr(paramiko.SFTPClient, 'from_transport',
                        lambda transport: sftp)

    action = asv.TransferSftpOut('Upload over SFTP', options)
    action.feed(local_exports)
    assert action.run(datetime(2022, 12, 16, 00))
    assert tunnels == [45.0, 45.0]
    assert no_network_no_wait.sleeps == [10.0]
    assert "502 cannotconnect" in caplog.text
    assert "Nouvelle tentative de diffusion SFTP (2/3) dans 10 s." in caplog.text
    assert sftp.uploaded == ['ok.json', 'error.json', 'forecast.nc']


def test_upload_fails_after_all_attempts(options, local_exports, monkeypatch,
                                         no_network_no_wait):
    options['attempts'] = 5
    options['retry_delay'] = 0
    attempts = []

    def connect(hostkey, username, password):
        attempts.append(True)
        raise paramiko.ssh_exception.SSHException("Error reading SSH protocol banner")

    monkeypatch.setattr(paramiko, 'Transport', fake_transport(connect))

    action = asv.TransferSftpOut('Upload over SFTP', options)
    action.feed(local_exports)
    assert not action.run(datetime(2022, 12, 16, 00))
    assert len(attempts) == 5
    assert no_network_no_wait.sleeps == [0.0] * 4


def test_direct_connection_uses_timeout(options, local_exports, monkeypatch,
                                        no_network_no_wait):
    options['timeout'] = 12.5
    sockets = []

    def transport(sock):
        sockets.append(sock)
        return types.SimpleNamespace(
            connect=lambda hostkey, username, password: None, close=lambda: None)

    monkeypatch.setattr(paramiko, 'Transport', transport)
    monkeypatch.setattr(paramiko.SFTPClient, 'from_transport',
                        lambda transport: FakeSftp({}))

    action = asv.TransferSftpOut('Upload over SFTP', options)
    action.feed(local_exports)
    assert action.run(datetime(2022, 12, 16, 00))
    assert no_network_no_wait.connections == [
        ((options['hostname'], int(options['port'])), 12.5)]
    assert isinstance(sockets[0], FakeSocket)


def test_retry_options_default_values(options):
    for key in ('timeout', 'attempts', 'retry_delay'):
        options.pop(key, None)
    options['retry_delay'] = ''
    action = asv.TransferSftpOut('Upload over SFTP', options)
    assert action.timeout == 30
    assert action.attempts == 3
    assert action.retry_delay == 60


@pytest.mark.parametrize('key, value', [
    ('timeout', 0), ('timeout', 'abc'), ('attempts', 0), ('attempts', -2),
    ('retry_delay', -1), ('attempts', 'trois'),
])
def test_invalid_retry_options_are_rejected(options, key, value):
    options[key] = value
    with pytest.raises(asv.Error):
        asv.TransferSftpOut('Upload over SFTP', options)


def test_single_attempt_is_allowed(options):
    options['attempts'] = 1
    options['retry_delay'] = 0
    action = asv.TransferSftpOut('Upload over SFTP', options)
    assert action.attempts == 1
    assert action.retry_delay == 0
