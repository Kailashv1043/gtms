from pathlib import Path

from fastapi.templating import Jinja2Templates

from gtms.auth.deps import csrf_token

WEB_DIR = Path(__file__).parent

templates = Jinja2Templates(directory=WEB_DIR / "templates")
templates.env.globals["csrf_token"] = csrf_token
