"""Start on loopback and open the page only after the server has bound its port."""

import asyncio
import webbrowser

import uvicorn


class LocalServer(uvicorn.Server):
    async def startup(self, sockets=None):
        await super().startup(sockets=sockets)
        if self.started:
            asyncio.get_running_loop().run_in_executor(
                None, webbrowser.open, "http://127.0.0.1:8130/"
            )


if __name__ == "__main__":
    LocalServer(uvicorn.Config("local_app:app", host="127.0.0.1", port=8130)).run()
