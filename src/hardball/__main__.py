"""Run the server: ``python -m hardball``."""

import uvicorn
from dotenv import load_dotenv

from .config import load_settings

if __name__ == "__main__":
    load_dotenv()
    uvicorn.run("hardball.server:create_default_app", factory=True, host="0.0.0.0", port=load_settings().port)
