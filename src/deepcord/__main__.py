from __future__ import annotations

from aiohttp import web

from deepcord.app import create_app
from deepcord.config import DeepCordConfig


def main() -> None:
    config = DeepCordConfig.from_env()
    app, _ = create_app(config=config)
    web.run_app(app, host=config.host, port=config.port)


if __name__ == "__main__":
    main()
