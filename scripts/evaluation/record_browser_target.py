import argparse
import json
from pathlib import Path
import shutil
import time

from scripts.release.browser_video import BrowserVideo


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--browser-output',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--target-id',required=True)
    args=parser.parse_args();root=Path.cwd().resolve();out=args.output.resolve()
    if not out.is_relative_to(root):raise ValueError('recording_outside_workspace')
    out.mkdir(parents=True,exist_ok=False);profile=out/'browser-profile';profile.mkdir()
    shutil.copyfile(args.browser_output/'browser-profile/DevToolsActivePort',profile/'DevToolsActivePort')
    recorder=BrowserVideo(out,fps=5,target_id=args.target_id)
    try:
        while not any((args.browser_output/name).exists() for name in ('result.json','failure.json')):
            if recorder.error:raise RuntimeError('explicit_target_recording_failed')
            time.sleep(.25)
    finally:recorder.close()
    print(json.dumps(dict(actual_target_id=args.target_id,recording_complete=True)))


if __name__=='__main__':main()
