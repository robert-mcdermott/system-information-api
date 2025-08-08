## InfoAPI

A simple FastAPI service that reports host system information.

### Setup and run (uv)

Install dependencies and run using `uv`:

```bash
# Install dependencies (creates/updates .venv automatically)
uv add fastapi 'uvicorn[standard]' psutil

# Run the app
uv run uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

### Endpoints

- `GET /healthz` – health check
- `GET /system-info` – detailed system report as JSON

Open the interactive docs at `http://localhost:8000/docs`.
