import json
import threading
from unittest.mock import Mock
import pytest
from scripts.release.browser_video import BrowserVideo


@pytest.mark.parametrize('missing_frames',[False,True])
def test_recording_checks_real_decodable_frames_before_claiming_completeness(tmp_path,missing_frames):
    cv2=pytest.importorskip('cv2')
    np=pytest.importorskip('numpy')
    path=tmp_path/'web-session.mp4'
    writer=cv2.VideoWriter(str(path),cv2.VideoWriter_fourcc(*'mp4v'),15,(64,48))
    assert writer.isOpened()
    for i in range(10):writer.write(np.full((48,64,3),i*20,dtype=np.uint8))
    writer.release()
    recorder=BrowserVideo.__new__(BrowserVideo)
    recorder.path=path;recorder.folder=tmp_path;recorder.fps=15
    recorder.started_utc='synthetic-codec-regression'
    recorder.stop_event=threading.Event();recorder.thread=Mock()
    recorder.thread.is_alive.return_value=False
    recorder.error=None;recorder.frames=[{'capture_seconds':i/15} for i in range(10)]
    recorder.written=11 if missing_frames else 10;recorder.duration=10/15
    if missing_frames:
        with pytest.raises(RuntimeError,match='video_recording_incomplete'):recorder.close()
    else:recorder.close()
    metadata=json.loads((tmp_path/'recording.json').read_text('utf8'))
    assert metadata['decoded_frames']==10
    assert (metadata['error'] is not None)==missing_frames
