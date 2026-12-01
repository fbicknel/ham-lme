from unittest.mock import Mock
from ham_lme.desktop_viewer import DesktopViewer


def test_owned_windows(monkeypatch):
    process = Mock()
    process.poll.return_value = None
    launch = Mock(return_value=process)
    monkeypatch.setattr("ham_lme.desktop_viewer.subprocess.Popen", launch)
    with DesktopViewer() as viewer:
        viewer.show("abc", "T1", b"\x89PNG\r\n\x1a\nexample")
        viewer.show("abc", "T1", b"\x89PNG\r\n\x1a\nexample")
        assert launch.call_count == 1
        viewer.close_all()
        process.terminate.assert_called_once()
        viewer.show("abc", "T1", b"\x89PNG\r\n\x1a\nexample")
        assert launch.call_count == 2
    assert process.terminate.call_count == 2
