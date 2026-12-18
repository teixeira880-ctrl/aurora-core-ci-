import os
import uvicorn
import process_guard
process_guard.check()
import app
uvicorn.run(app.app, host="127.0.0.1", port=int(os.environ.get("AUA_GATEWAY_PORT", "8001")), access_log=False, log_level="warning")
