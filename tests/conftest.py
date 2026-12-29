import socket

import pytest

from bhaava.services.validation import load_cases


@pytest.fixture(autouse=True)
def offline(monkeypatch, tmp_path_factory):
    monkeypatch.setattr("bhaava.services.ledger.ROOT", tmp_path_factory.mktemp("ledger"))
    def deny(*args, **kwargs):
        pytest.fail("Unexpected network access")

    monkeypatch.setattr(socket, "getaddrinfo", deny)
    monkeypatch.setattr(socket.socket, "connect", deny)
    for name in ("SARVAM_API_KEY", "BHAAVA_CALL_BUDGET", "BHAAVA_TIMEOUT_SECONDS", "BHAAVA_ARCHIVE",
                 "BHAAVA_RECORDING_SOURCE", "BHAAVA_PRIVATE_PLAYBACK", "BHAAVA_PRIVATE_DEMO",
                 "BHAAVA_PRIVATE_LISTENING", "BHAAVA_OPEN_DEMO"):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def case():
    return load_cases()["EN01"]
