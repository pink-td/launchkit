"""The web and CLI worker share the same event-driven production runtime."""

from premiere import worker
import asyncio, sys

if __name__ == "__main__":
    asyncio.run(worker(sys.argv[1]))
