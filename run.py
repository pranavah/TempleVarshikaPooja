"""Entry point to start the Temple Varshika Pooja Management web server."""

import uvicorn

from app.config import get_config


if __name__ == "__main__":
    cfg = get_config()
    uvicorn.run("app.main:app", host=cfg.host, port=cfg.port, reload=cfg.reload)
