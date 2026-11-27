import base64
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import threading
import time
from urllib.request import urlopen


def page_target(targets,target_id=None):
    pages=[target for target in targets if target['type']=='page']
    if target_id is not None:
        return next(target for target in pages if target['id']==target_id)
    local=[target for target in pages if target.get('url','').startswith('http://127.0.0.1:')]
    if len(local)==1:return local[0]
    if len(pages)!=1:raise ValueError('ambiguous_video_browser_target')
    return pages[0]


class BrowserVideo:
    def __init__(self, output, fps=15,target_id=None):
        if type(fps) is not int or not 1<=fps<=30:raise ValueError('invalid_video_fps')
        self.output = Path(output)
        self.folder = self.output / 'videos'
        self.folder.mkdir(exist_ok=False)
        self.path = self.folder / 'web-session.mp4'
        self.fps = fps
        self.target_id=target_id
        self.stop_event = threading.Event()
        self.error = None
        self.frames = []
        self.started_utc = datetime.now(timezone.utc).isoformat()
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _run(self):
        writer = None
        try:
            import cv2
            import numpy as np
            from websockets.sync.client import connect
            port = (self.output / 'browser-profile/DevToolsActivePort').read_text().splitlines()[0]
            with urlopen(f'http://127.0.0.1:{port}/json') as response:
                target = page_target(json.load(response),self.target_id)
                self.recorded_target=dict(id=target['id'],url=target.get('url'))
            with connect(target['webSocketDebuggerUrl'], proxy=None, max_size=20*1024*1024) as ws:
                start = time.perf_counter()
                written = 0
                sequence = 0
                previous = None
                while not self.stop_event.is_set():
                    sequence += 1
                    ws.send(json.dumps(dict(id=sequence, method='Page.captureScreenshot', params=dict(format='jpeg', quality=80))))
                    while True:
                        message = json.loads(ws.recv(timeout=15))
                        if message.get('id') == sequence:
                            break
                    if 'error' in message:
                        raise RuntimeError('video_capture_failed')
                    raw = base64.b64decode(message['result']['data'])
                    frame = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
                    if frame is None:
                        raise RuntimeError('video_frame_decode_failed')
                    if writer is None:
                        height, width = frame.shape[:2]
                        writer = cv2.VideoWriter(str(self.path), cv2.VideoWriter_fourcc(*'mp4v'), self.fps, (width, height))
                        if not writer.isOpened():
                            raise RuntimeError('video_encoder_unavailable')
                    if frame.shape[1]!=width or frame.shape[0]!=height:
                        ratio=min(width/frame.shape[1],height/frame.shape[0])
                        scaled=cv2.resize(frame,(max(1,round(frame.shape[1]*ratio)),max(1,round(frame.shape[0]*ratio))))
                        canvas=np.zeros((height,width,3),dtype=np.uint8)
                        top=(height-scaled.shape[0])//2;left=(width-scaled.shape[1])//2
                        canvas[top:top+scaled.shape[0],left:left+scaled.shape[1]]=scaled;frame=canvas
                    elapsed = time.perf_counter()-start
                    due = int(elapsed*self.fps)+1
                    while written < due:
                        writer.write(frame if written == due-1 or previous is None else previous)
                        written += 1
                    self.frames.append(dict(capture_seconds=elapsed, jpeg_sha256=hashlib.sha256(raw).hexdigest(), encoded_frames=written))
                    previous = frame
                    self.stop_event.wait(max(0, start+written/self.fps-time.perf_counter()))
                self.duration = time.perf_counter()-start
                self.written = written
        except BaseException as error:
            self.error = dict(type=type(error).__name__, message=str(error))
        finally:
            if writer is not None:
                writer.release()

    def close(self):
        self.stop_event.set()
        self.thread.join(timeout=20)
        if self.thread.is_alive():
            raise RuntimeError('video_recorder_not_stopped')
        result = dict(started_utc=self.started_utc, ended_utc=datetime.now(timezone.utc).isoformat(),
                      browser_target=getattr(self,'recorded_target',None),
                      actual_browser_viewport=True, capture='Chrome CDP Page.captureScreenshot JPEG, actual frame timestamps, constant-rate MP4',
                      path=self.path.name, fps=self.fps, frames=self.frames, error=self.error,
                      encoded_frames=getattr(self,'written',0), elapsed_seconds=getattr(self,'duration',None),
                      retention='Owner review pending. Do not delete without confirmation. Local video excluded from Git.')
        if self.path.exists():
            result.update(bytes=self.path.stat().st_size, sha256=hashlib.sha256(self.path.read_bytes()).hexdigest())
            import cv2
            capture=cv2.VideoCapture(str(self.path));decoded=0
            while True:
                ok,frame=capture.read()
                if not ok:break
                decoded+=1
            capture.release()
            result['decoded_frames']=decoded
            result['sampled_fps']=len(self.frames)/self.duration if getattr(self,'duration',0)>0 else None
            if decoded!=result['encoded_frames']:self.error=result['error']={'type':'FrameCountMismatch','message':'Encoded and decoded frame counts differ'}
        (self.folder/'recording.json').write_text(json.dumps(result, indent=2)+'\n', encoding='utf8')
        if self.error or not self.frames:
            raise RuntimeError('video_recording_incomplete: '+str(self.error))
