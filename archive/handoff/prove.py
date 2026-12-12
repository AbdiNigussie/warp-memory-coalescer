"""Run the two-step SAT checks and a negative control with a known stall bug."""
from pathlib import Path
import os
import subprocess
import tempfile
import shutil

source = Path('coalescer.sv').read_text()
logs=[]
for refill, inject in ((0,False),(1,False),(1,True)):
    with tempfile.TemporaryDirectory(dir='.') as tmp:
        rtl = source
        if inject:
            rtl=rtl.replace('else if (out_valid && out_ready)', 'else if (out_valid)')
            assert rtl!=source
        (Path(tmp)/'coalescer.sv').write_text(rtl)
        shutil.copy('formal.svh',tmp)
        cmd=(f'read_verilog -formal -sv coalescer.sv; chparam -set REFILL {refill} coalescer; '
             'prep -top coalescer; chformal -lower; '
             'sat -seq 2 -prove-skip 1 -prove-asserts -timeout 30')
        p=subprocess.run([os.getenv('YOSYS','yosys'),'-p',cmd],text=True,
                         capture_output=True,cwd=tmp,timeout=120)
        verdict=[line for line in p.stdout.splitlines() if 'SAT proof finished' in line]
        key='FAIL!' if inject else 'SUCCESS!'
        if p.returncode or len(verdict)!=1 or key not in verdict[0]:
            raise RuntimeError(p.stdout[-1800:]+p.stderr[-800:])
        line=f'refill={refill} stall_fault={inject} {verdict[0]}'
        logs.append(line)
        print(line,flush=True)
Path('results/proofs.txt').write_text('\n'.join(logs)+'\n')
