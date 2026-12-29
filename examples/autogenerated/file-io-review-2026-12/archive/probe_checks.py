"""Isolate the actual process test with archived inputs, varying only the judgment."""
import os,sys,subprocess,tempfile,shutil
from pathlib import Path
from unittest.mock import patch
root=Path(__file__).resolve().parent
backend=root/sys.argv[1]
sys.path.insert(0,str(backend))
test=backend/'scripts/check_process_arguments.py'
code=test.read_text()
if sys.argv[2]=='wrong':
    if code.count('b"!Y"')!=1:raise RuntimeError('unexpected test version')
    code=code.replace('b"!Y"','b"!N"')
env={'__name__':'check_argv','__file__':str(test)}
exec(compile(code,str(test),'exec'),env)
original=subprocess.run
with tempfile.TemporaryDirectory() as directory:
    d=Path(directory)
    def replay(cmd,*args,**kwargs):
        # Only replay emission. All backend calls and Linux executions are live.
        if cmd[0]==d/'_/edric' and cmd[1]=='--emit-one-step':
            shutil.copyfile(root/'evidence/process-arguments/process-1.one-step',cmd[-1])
            return subprocess.CompletedProcess(cmd,0)
        return original(cmd,*args,**kwargs)
    with patch.object(subprocess,'run',replay):
        env['main'](d,d/'results')
