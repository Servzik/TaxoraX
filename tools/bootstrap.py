from pathlib import Path
import os, subprocess, sys
root=Path(__file__).resolve().parents[1]
os.chdir(root)
python=root/'.venv'/('Scripts/python.exe' if os.name=='nt' else 'bin/python')
if not python.exists():
    subprocess.run([sys.executable,'-m','venv',str(root/'.venv')],check=True)
    subprocess.run([str(python),'-m','pip','install','-r','requirements.txt'],check=True)
print('TaxoraX: http://127.0.0.1:8765',flush=True)
raise SystemExit(subprocess.run([str(python),'cli.py','run']).returncode)

