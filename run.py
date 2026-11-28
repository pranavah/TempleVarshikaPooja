"""Entry point to start the Temple Varshika Pooja Management web server."""

import uvicorn

from app.config import get_config


if __name__ == "__main__":
<<<<<<< HEAD
    cfg = get_config()
    uvicorn.run("app.main:app", host=cfg.host, port=cfg.port, reload=cfg.reload)
=======
    uvicorn.run("app.main:app", host="127.0.0.1", port=8080, reload=True)
>>>>>>> 7be400aa5386d2f2a2399a8b340a36f5a763366e
