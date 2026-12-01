"""The stored YouTube token must be re-consented when PodClick adds a permission."""
import json

from pipeline import youtube as yt


def test_edit_scope_is_requested():
    assert "https://www.googleapis.com/auth/youtube.force-ssl" in yt.SCOPES


def test_token_issued_before_edit_scope_reports_it_missing(tmp_path, monkeypatch):
    token = tmp_path / "token.json"
    old = [s for s in yt.SCOPES if not s.endswith("youtube.force-ssl")]
    token.write_text(json.dumps({"scopes": old}))
    monkeypatch.setattr(yt, "TOKEN_FILE", token)
    assert yt.missing_scopes() == ["https://www.googleapis.com/auth/youtube.force-ssl"]


def test_fully_scoped_token_reports_nothing_missing(tmp_path, monkeypatch):
    token = tmp_path / "token.json"
    token.write_text(json.dumps({"scopes": list(yt.SCOPES) + ["https://www.googleapis.com/auth/drive"]}))
    monkeypatch.setattr(yt, "TOKEN_FILE", token)
    assert yt.missing_scopes() == []


def test_unreadable_token_reports_every_scope_missing(tmp_path, monkeypatch):
    monkeypatch.setattr(yt, "TOKEN_FILE", tmp_path / "absent.json")
    assert yt.missing_scopes() == list(yt.SCOPES)
