from pathlib import Path
import os
import sys
root = Path(__file__).resolve().parent
os.environ['PROCESSOR_ARCHITECTURE'] = 'AMD64'
os.environ['STREAMLIT_BROWSER_GATHER_USAGE_STATS'] = 'false'
os.environ['STREAMLIT_GLOBAL_DEVELOPMENT_MODE'] = 'false'
from streamlit.web import cli
port = int(os.environ.get('V5_DEMO_PORT', '8501'))
sys.argv = ['streamlit', 'run', str(root / 'app.py'), '--server.address=127.0.0.1', f'--server.port={port}', '--server.headless=true', '--browser.gatherUsageStats=false', '--server.maxUploadSize=200', '--server.fileWatcherType=none']
cli.main()
