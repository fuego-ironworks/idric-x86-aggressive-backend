from pathlib import Path
from hashlib import sha256
import subprocess
import sys
before=Path(sys.argv[1])
artifact=(Path(__file__).resolve().parent/'evidence/BinaryFilePrefix.one-step').read_bytes()
predicate=(before/'_/scripts/test-one-step-emitter.sh').read_text().split("awk -F ' = ' '",1)[1].split("' \"$file_artifact\"",1)[0]
assert sha256(artifact).hexdigest()=='09780efc1a45ebb599df1b7cc11c35a088e8735da56fd20629c5ca2eac84f38d'
changes={
 'baseline':('',''),
 'wrong_text_target':('__idric_one_step_2(v0, v4)','__idric_one_step_4(v0, v4)'),
 'wrong_int_target':('__idric_one_step_4(v14, v16)','__idric_one_step_2(v14, v16)'),
 'wrong_int_plus_unused_correct':('__idric_one_step_4(v14, v16)','%let v29 = (__idric_one_step_4(v14, v16)) in (__idric_one_step_2(v14, v16))'),
 'wrong_size_always_zero':('System.File.Buffer.writeBufferData(v19, v20, v7, v21, v14)','System.File.Buffer.writeBufferData(v19, v20, v7, v21, v21)'),
 'read_failure_as_success':('Prelude.Types.Left(v26) => 0 Nothing','Prelude.Types.Left(v26) => 1 Nothing'),
 'no_close':('System.File.Handle.closeFile(v18, v14)','___'),
 'no_file_action':''
}
for label,rule in changes.items():
 data=artifact.decode()
 if rule=='':
  lines=data.splitlines()
  lines[37]='BinaryFilePrefix.main = [0]: ___'
  data='\n'.join(lines)+'\n'
 elif rule[0]:
  assert data.count(rule[0])==1
  data=data.replace(*rule)
 body='EDRIC_ONE_STEP_BODY\t1\n'+data.split('definitions_begin\n')[1].split('definitions_end\n')[0]
 digest=sha256(body.encode()).hexdigest()
 data=data.replace('ae80286ec089d246798b6ee938d41c4b3a47bfe3db20a23259230e06464447fd',digest)
 if label=='baseline':assert data.encode()==artifact
 r=subprocess.run(['/usr/bin/awk','-F',' = ',predicate],input=data.encode())
 print(label,r.returncode,digest)
