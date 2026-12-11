"""python -m tizapp  → levanta el servidor en local."""
import logging

import uvicorn

from tizapp.config import config

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    uvicorn.run("tizapp.app:app", host="0.0.0.0", port=config().puerto, log_level="info")
