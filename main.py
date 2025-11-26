from dify_plugin import Plugin, DifyPluginEnv
import sys
from pathlib import Path

# プロジェクトルートを import path に追加
ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = ROOT.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

manifest_path = ROOT / "manifest.yaml"
plugin = Plugin(DifyPluginEnv(MAX_REQUEST_TIMEOUT=120, MANIFEST_PATH=str(manifest_path)))

if __name__ == '__main__':
    plugin.run()
