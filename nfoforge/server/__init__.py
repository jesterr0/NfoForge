"""The web UI's server: FastAPI over the same core the command line drives.

Needs the `server` extra (FastAPI, uvicorn). Imports the core only, never the
desktop app (`nfoforge.frontend`), so it runs where Qt is not installed.
"""
