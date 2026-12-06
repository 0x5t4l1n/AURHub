"""Runtime configuration shared by the API and package services."""

import os

CONTAINER_MODE = os.environ.get("ARCHSTORE_MODE") == "container"
