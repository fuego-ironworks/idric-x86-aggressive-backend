"""Cross-bind a header and body for a refusal test. Do not run the recombination."""
from pathlib import Path
import hashlib, sys, tempfile
root=Path(__file__).resolve().parent
before=Path(sys.argv[1]).resolve()
sys.path.insert(0,str(before))
from backend import idric_x86 as x
orig=root/'evidence/OrderedDirect.one-step'
alternate=root/'evidence/ReversedClosure.one-step'
source=before/'fixtures/closures/ReversedClosure.idric'
with tempfile.TemporaryDirectory() as d:
    d=Path(d)
    try: x.compile_artifact(orig,d/'misbound',source_path=source)
    except x.ArtifactError as e: print('mismatched source and header:',e.code)
    else: raise RuntimeError('unexpected acceptance')
    direct=x.compile_artifact(orig,d/'direct',source_path=before/'fixtures/closures/OrderedDirect.idric')
    reverse=x.compile_artifact(alternate,d/'reverse',source_path=source)
    rows=orig.read_bytes().splitlines(keepends=True)
    rows[1]=alternate.read_bytes().splitlines(keepends=True)[1]
    swapped=d/'swapped.one-step'
    swapped.write_bytes(b''.join(rows))
    generated=x.compile_artifact(swapped,d/'unexpected',source_path=source)
    print('original source vs recombined source:',direct.plan.artifact.source_sha256,generated.plan.artifact.source_sha256)
    print('unchanged body:',direct.plan.artifact.body_sha256==generated.plan.artifact.body_sha256)
    print('swapped handoff digest:',hashlib.sha256(swapped.read_bytes()).hexdigest())
    print('same ELF as original:',direct.elf==generated.elf,'same ELF as claimed source:',reverse.elf==generated.elf)
