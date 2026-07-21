# PythonAnywhere deployment (fixed)

Use the Persian step-by-step guide:

```text
PYTHONANYWHERE_DEPLOY_FA.md
```

The fixed workflow is:

```bash
workon boardgame-venv
cd /home/Alirezaazr/boardgame_bot/boardgame_bot/boardgame_engine_5level_bot_v3_pythonanywhere_webhook
pip install -r requirements.txt
python tools/configure_pythonanywhere.py Alirezaazr.pythonanywhere.com
```

Then use this WSGI file:

```python
import sys

project_home = "/home/Alirezaazr/boardgame_bot/boardgame_bot/boardgame_engine_5level_bot_v3_pythonanywhere_webhook"
if project_home not in sys.path:
    sys.path.insert(0, project_home)

from webapp import application
```

Save, reload the Web App, then run:

```bash
python tools/set_webhook.py --getme
python tools/set_webhook.py
python tools/set_webhook.py --info
```

The webhook tools and `webapp.py` both use the PythonAnywhere proxy saved in `.env`.
