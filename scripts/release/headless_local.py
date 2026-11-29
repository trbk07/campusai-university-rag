"""Small headless browser driver for repository-local application checks."""
import base64
import json
from pathlib import Path
import subprocess
import time
from urllib.request import urlopen


class HeadlessLocal:
    def __init__(self,executable,output,*,existing_profile=None):
        self.output=Path(output);self.events=[];self.sequence=0;self.ws=None;self.process=None
        self.log=(self.output/'chrome.log').open('w')
        try:
            profile=(self.output/'browser-profile').resolve()
            if existing_profile is None:
                self.process=subprocess.Popen([str(executable),'--headless=new','--no-first-run',
                    '--no-default-browser-check','--disable-background-networking','--disable-gpu',
                    '--remote-debugging-port=0','--remote-debugging-address=127.0.0.1',
                    '--user-data-dir='+str(profile),'about:blank'],stdout=self.log,stderr=self.log,
                    creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
                deadline=time.monotonic()+30
                while not (profile/'DevToolsActivePort').exists():
                    if self.process.poll() is not None:raise RuntimeError('test_browser_exited')
                    if time.monotonic()>deadline:raise TimeoutError('browser_startup')
                    time.sleep(.2)
                port_text=(profile/'DevToolsActivePort').read_text()
            else:
                # A dedicated owner-launched Chrome may require Windows rights
                # the collector does not need. Attach over loopback only; never
                # adopt or terminate that process. Copy its port marker so the
                # existing independent video recorder sees the same target.
                external=Path(existing_profile)
                if not external.is_absolute():raise ValueError('absolute_browser_profile_required')
                port_text=(external/'DevToolsActivePort').read_text()
            port=int(port_text.splitlines()[0])
            if not 1<=port<=65535:raise ValueError('invalid_browser_debug_port')
            if existing_profile is not None:
                profile.mkdir()
                (profile/'DevToolsActivePort').write_text(port_text)
                self.log.write('Attached to dedicated loopback Chrome; external process ownership retained.\n')
            with urlopen(f'http://127.0.0.1:{port}/json') as response:
                target=next(t for t in json.load(response) if t['type']=='page')
            from websockets.sync.client import connect
            self.ws=connect(target['webSocketDebuggerUrl'],proxy=None,max_size=20*1024*1024)
            self.call('Page.enable');self.call('Runtime.enable')
            self.call('Emulation.setDeviceMetricsOverride',dict(width=1440,height=1000,deviceScaleFactor=1,mobile=False))
        except BaseException:
            self.close();raise

    def call(self,method,params=None):
        self.sequence+=1;ident=self.sequence
        self.ws.send(json.dumps(dict(id=ident,method=method,params=params or {})))
        while True:
            message=json.loads(self.ws.recv(timeout=30))
            if message.get('id')==ident:
                if 'error' in message:raise RuntimeError(str(message['error']))
                return message.get('result',{})
            if message.get('method')=='Runtime.exceptionThrown':self.events.append(message)

    def evaluate(self,expression):
        result=self.call('Runtime.evaluate',dict(expression=expression,returnByValue=True,awaitPromise=True))
        if result.get('exceptionDetails'):raise RuntimeError(str(result['exceptionDetails']))
        return result.get('result',{}).get('value')

    def wait_for(self,expression,seconds,label):
        deadline=time.monotonic()+seconds;progress=0
        while not self.evaluate('Boolean('+expression+')'):
            if time.monotonic()>deadline:raise TimeoutError(label)
            if time.monotonic()>progress:print('Waiting:',label,flush=True);progress=time.monotonic()+15
            time.sleep(.25)

    def screenshot(self,name):
        encoded=self.call('Page.captureScreenshot',dict(format='png'))['data']
        (self.output/name).write_bytes(base64.b64decode(encoded))

    def close(self):
        if self.ws:self.ws.close();self.ws=None
        if self.process and self.process.poll() is None:
            self.process.terminate()
            try:self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:self.process.kill();self.process.wait()
        self.log.close()
