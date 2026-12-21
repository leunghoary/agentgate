import os, sys
from pathlib import Path
os.umask(0o077)
sys.path.insert(0, str(Path(__file__).resolve().parent/'src'))
from agentgate.cli import main
raise SystemExit(main())
