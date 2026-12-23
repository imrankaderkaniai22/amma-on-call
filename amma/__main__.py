import logging
import os
import sys

from dotenv import load_dotenv

from .app import create_app
from .config import ConfigError, load

logging.basicConfig(level=logging.INFO, format="%(message)s")
load_dotenv()
try:
    config = load()
except ConfigError as err:
    sys.exit(str(err))
create_app(config).run(host="127.0.0.1", port=int(os.environ.get("PORT", "5001")))
