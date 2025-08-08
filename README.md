## InfoAPI

A simple FastAPI service that reports host system information.

### Run locally

Create a virtual environment and install dependencies:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e .
```

Start the server:

```bash
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

### Endpoints

- `GET /healthz` – health check
- `GET /system-info` – detailed system report as JSON

Open the interactive docs at `http://localhost:8000/docs`.
