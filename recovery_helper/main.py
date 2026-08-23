"""
Dimitri — Minimal Isolated Recovery Helper
Listens on port 8080 and handles strictly whitelisted service restarts.
"""

from agent.recovery_helper.main import app

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8080)
