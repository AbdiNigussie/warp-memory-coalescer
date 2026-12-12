"""Build single-fault RTL variants in isolation. A compiler error is not a detection."""
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

source = Path('coalescer.sv').read_text()
faults = {
    'skip lane 31': ("if (remaining[i] &&", "if ((i!=31) && remaining[i] &&"),
    'reverse word index': ("out_words[word_addr[i*30 +: 3]]", "out_words[~word_addr[i*30 +: 3]]"),
    'advance while stalled': ("else if (out_valid && out_ready)", "else if (out_valid)"),
    'allow early refill': ("REFILL && out_ready && out_last", "REFILL && out_ready"),
    'reverse sector priority': ("int i=31; i>=0; i--", "int i=0; i<32; i++"),
    'premature last': ("(out_lanes == remaining)", "((out_lanes == remaining) || (&out_words))"),
}
log = []
for name, (old, new) in faults.items():
    assert source.count(old) == 1
    with TemporaryDirectory() as tmp:
        p = Path(tmp)
        (p/'coalescer.sv').write_text(source.replace(old, new))
        shutil.copy('sim.cpp', p)
        subprocess.run([os.environ.get('VERILATOR','verilator'), '--cc','--exe','--build',
                        '-j','3','--trace','--top-module','coalescer','coalescer.sv','sim.cpp'],
                       cwd=p, check=True, stdout=subprocess.DEVNULL)
        r = subprocess.run(['./obj_dir/Vcoalescer','1','2027','256'], cwd=p, text=True,
                           capture_output=True, timeout=30)
        if r.returncode != 1 or not r.stderr.startswith('FAIL cycle='):
            raise RuntimeError(f'{name} survived or failed outside scoreboard: {r.stdout} {r.stderr}')
        log.append(name + ' -> ' + r.stderr.splitlines()[0])
        print(log[-1], flush=True)
Path('results/mutations.txt').write_text('\n'.join(log)+'\n')
