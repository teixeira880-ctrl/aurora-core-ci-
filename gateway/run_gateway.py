"""Launcher. Host and port are fixed on purpose: loopback only."""
import uvicorn
from gateway_app import app

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8001, log_level="warning", access_log=False,
                server_header=False, date_header=False)
