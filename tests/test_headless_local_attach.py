"""A collector may attach to a dedicated browser without process ownership."""
from io import BytesIO
import json
import sys
from types import ModuleType

import pytest

from scripts.release import headless_local


class FakeWebSocket:
    def __init__(self):
        self.message = None
        self.closed = False

    def send(self, message):
        self.message = json.loads(message)

    def recv(self, **kwargs):
        return json.dumps({'id': self.message['id'], 'result': {}})

    def close(self):
        self.closed = True


def test_attachment_reuses_port_for_video_and_never_spawns_or_stops_browser(tmp_path, monkeypatch):
    external = tmp_path / 'dedicated'
    external.mkdir()
    marker = '32123\n/devtools/browser/synthetic\n'
    (external / 'DevToolsActivePort').write_text(marker)
    output = tmp_path / 'recording'
    output.mkdir()
    monkeypatch.setattr(headless_local.subprocess, 'Popen',
                        lambda *a, **kw: pytest.fail('attached browser must not be spawned'))
    targets = [{'type': 'page', 'webSocketDebuggerUrl': 'ws://127.0.0.1:32123/devtools/page/synthetic'}]
    requests = []

    def urlopen(url):
        requests.append(url)
        return BytesIO(json.dumps(targets).encode())

    monkeypatch.setattr(headless_local, 'urlopen', urlopen)
    ws = FakeWebSocket()
    # CDP transport is a local browser-tool dependency, absent from clean CI.
    # This unit test supplies the transport instead of adding a package/skip.
    package = ModuleType('websockets')
    sync = ModuleType('websockets.sync')
    client = ModuleType('websockets.sync.client')
    client.connect = lambda *a, **kw: ws
    package.sync = sync
    sync.client = client
    for name, module in [('websockets', package), ('websockets.sync', sync),
                         ('websockets.sync.client', client)]:
        monkeypatch.setitem(sys.modules, name, module)
    browser = headless_local.HeadlessLocal('unused', output, existing_profile=external)
    assert browser.process is None
    assert requests == ['http://127.0.0.1:32123/json']
    assert (output / 'browser-profile/DevToolsActivePort').read_text() == marker
    browser.close()
    assert ws.closed
    assert (external / 'DevToolsActivePort').read_text() == marker


@pytest.mark.parametrize('port', ['0', '65536', 'not-a-port'])
def test_attachment_rejects_invalid_loopback_port_before_network(tmp_path, monkeypatch, port):
    external = tmp_path / 'dedicated'
    external.mkdir()
    (external / 'DevToolsActivePort').write_text(port + '\n')
    output = tmp_path / 'recording'
    output.mkdir()
    monkeypatch.setattr(headless_local, 'urlopen', lambda *a: pytest.fail('no network for invalid port'))
    with pytest.raises(ValueError):
        headless_local.HeadlessLocal('unused', output, existing_profile=external)


def test_attachment_requires_absolute_profile(tmp_path):
    with pytest.raises(ValueError, match='absolute_browser_profile_required'):
        headless_local.HeadlessLocal('unused', tmp_path, existing_profile='relative-profile')
