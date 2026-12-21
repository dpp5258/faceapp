import hashlib
import io

import pytest


def test_fetch_model_checks_contents_and_reuses_verified_local_file(tmp_path):
    from scripts.install_skin_models import fetch_model

    original = tmp_path / 'published.onnx'
    original.write_bytes(b'weights')
    target = tmp_path / 'local.onnx'
    digest = hashlib.sha256(b'weights').hexdigest()
    fetch_model(target, original.as_uri(), digest, 7)
    assert target.read_bytes() == b'weights'
    original.unlink()
    fetch_model(target, original.as_uri(), digest, 7)
    target.write_bytes(b'custom weights')
    with pytest.raises(ValueError):
        fetch_model(target, original.as_uri(), digest, 7)
    assert target.read_bytes() == b'custom weights'


@pytest.mark.parametrize('contents', [b'bad', b'corrupt', b'weights-extra'])
def test_fetch_model_never_installs_a_partial_or_wrong_file(tmp_path, contents):
    from scripts.install_skin_models import fetch_model

    original = tmp_path / 'published.onnx'
    original.write_bytes(contents)
    target = tmp_path / 'local.onnx'
    with pytest.raises(ValueError):
        fetch_model(target, original.as_uri(), hashlib.sha256(b'weights').hexdigest(), 7)
    assert list(tmp_path.iterdir()) == [original]


def test_fetch_model_recovers_a_truncated_http_download(tmp_path, monkeypatch):
    from scripts import install_skin_models

    def serve(request, timeout):
        if isinstance(request, str) or not request.has_header('Range'):
            response = io.BytesIO(b'wei')
            response.status = 200
            response.headers = {'Content-Length': '7'}
        else:
            start = int(request.get_header('Range').split('=')[1].split('-')[0])
            response = io.BytesIO(b'weights'[start:])
            response.status = 206
            response.headers = {'Content-Range': f'bytes {start}-6/7'}
        return response

    monkeypatch.setattr(install_skin_models, 'urlopen', serve)
    target = tmp_path / 'model.onnx'
    install_skin_models.fetch_model(target, 'https://example.org/model.onnx',
                                     hashlib.sha256(b'weights').hexdigest(), 7)
    assert target.read_bytes() == b'weights'
