# backend

FastAPI server that wraps the existing `pipeline/` and `perception/`
modules. The Streamlit demo is gone; this is the surface a Vite/React
frontend talks to.

## Run

From the repo root:

```bash
python3 -m uvicorn backend.api.main:app --reload --port 8000
```

OpenAPI lives at `http://localhost:8000/openapi.json`; Swagger UI at
`http://localhost:8000/docs`.

## Routes

| Method | Path                                          | What                                  |
| ------ | --------------------------------------------- | ------------------------------------- |
| GET    | `/api/health`                                 | liveness ping                         |
| POST   | `/api/folders/bind`                           | register a folder + kick off ingest   |
| GET    | `/api/folders`                                | list registered folders               |
| GET    | `/api/folders/{slug}/ingest-status/{job_id}`  | latest ingest progress                |
| POST   | `/api/chat/respond`                           | run the full RAG pipeline             |
| POST   | `/api/chat/accept`                            | bump bucket prior; record BON-02 pair |
| POST   | `/api/chat/reset/{slug}`                      | reset priors + session pairs          |
| GET    | `/api/priors/{slug}`                          | bucket-prior snapshot                 |
| WS     | `/ws/cues/{slug}`                             | push JPEG frames, receive cue events  |

## WebSocket smoke

Two ways to poke the cue stream by hand. Both should print cue
heartbeats (`{"label":"neutral","age_s":0.0}`) every 250 ms.

### wscat (Node)

```bash
npm install -g wscat
wscat -c ws://localhost:8000/ws/cues/smokeslug
# at the prompt, paste any binary message (wscat sends as text by default;
# the imdecode failure is logged and the heartbeat keeps streaming)
```

### Python websockets (no extra install)

```bash
python3 - <<'PY'
import asyncio, websockets

async def smoke():
    async with websockets.connect("ws://localhost:8000/ws/cues/smokeslug") as ws:
        await ws.send(b"\x00not-a-jpeg")
        for _ in range(3):
            print(await asyncio.wait_for(ws.recv(), timeout=2.0))

asyncio.run(smoke())
PY
```

Sample output:

```
{"label":"neutral","age_s":0.0}
{"label":"neutral","age_s":0.0}
{"label":"neutral","age_s":0.0}
```

In real use the browser captures webcam frames, JPEG-encodes them, and
sends them as binary WS messages; the server decodes, pushes into a
BRIDGE-mode `perception.CueStream`, and the same WS streams cue events
back at 4 Hz.

## Tests

```bash
python3 -m pytest -q backend/api/tests/
```

The cue-stream tests mock `CueStream` so they do not touch MediaPipe.
