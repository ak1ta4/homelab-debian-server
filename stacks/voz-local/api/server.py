import hmac
import os
import subprocess
import tempfile
import urllib.request
from pathlib import Path

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.responses import Response
from faster_whisper import WhisperModel
from pydantic import BaseModel


def _leer_token() -> str:
    ruta = os.getenv("VOZ_API_TOKEN_FILE", "").strip()
    if ruta:
        try:
            contenido = Path(ruta).read_text(encoding="utf-8").strip()
            if contenido:
                return contenido
        except OSError as exc:
            raise RuntimeError(f"No se puede leer VOZ_API_TOKEN_FILE ({ruta}): {exc}") from exc
    return os.getenv("VOZ_API_TOKEN", "").strip()


VOZ_API_TOKEN = _leer_token()
if not VOZ_API_TOKEN:
    raise RuntimeError(
        "Falta VOZ_API_TOKEN_FILE o VOZ_API_TOKEN: voz-api no arranca sin autenticacion Bearer"
    )

MODEL_DIR = Path(os.getenv("VOZ_MODEL_DIR", "/modelos"))
WHISPER_SIZE = os.getenv("WHISPER_MODEL", "small")
WHISPER_DEVICE = os.getenv("WHISPER_DEVICE", "auto")
WHISPER_COMPUTE = os.getenv("WHISPER_COMPUTE_TYPE", "int8")
WHISPER_LANG = os.getenv("WHISPER_LANGUAGE", "es")

PIPER_VOICE = os.getenv("PIPER_VOICE", "es_ES-davefx-medium")
PIPER_BASE_URL = (
    "https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/"
    "es/es_ES/davefx/medium"
)

app = FastAPI(title="Homelab Voz Local (STT + TTS)", version="0.1.0")

_whisper: WhisperModel | None = None
_active_device: str = "unloaded"


def ensure_piper_voice() -> Path:
    piper_dir = MODEL_DIR / "piper"
    piper_dir.mkdir(parents=True, exist_ok=True)
    onnx_path = piper_dir / f"{PIPER_VOICE}.onnx"
    json_path = piper_dir / f"{PIPER_VOICE}.onnx.json"

    if not onnx_path.exists():
        urllib.request.urlretrieve(
            f"{PIPER_BASE_URL}/{PIPER_VOICE}.onnx", onnx_path
        )
    if not json_path.exists():
        urllib.request.urlretrieve(
            f"{PIPER_BASE_URL}/{PIPER_VOICE}.onnx.json", json_path
        )
    return onnx_path


def get_whisper() -> WhisperModel:
    global _whisper, _active_device
    if _whisper is not None:
        return _whisper

    whisper_dir = MODEL_DIR / "whisper"
    whisper_dir.mkdir(parents=True, exist_ok=True)

    devices = ["cuda", "cpu"] if WHISPER_DEVICE == "auto" else [WHISPER_DEVICE]
    last_err: Exception | None = None
    for dev in devices:
        try:
            _whisper = WhisperModel(
                WHISPER_SIZE,
                device=dev,
                compute_type=WHISPER_COMPUTE,
                download_root=str(whisper_dir),
            )
            _active_device = dev
            return _whisper
        except Exception as err:
            last_err = err
    raise RuntimeError(f"No se pudo cargar Whisper: {last_err}")


@app.on_event("startup")
def startup() -> None:
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    ensure_piper_voice()
    get_whisper()


def verificar_token(authorization: str | None = Header(default=None)) -> None:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=401,
            detail="Falta token Bearer",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token = authorization[len("Bearer ") :].strip()
    if not hmac.compare_digest(token.encode("utf-8"), VOZ_API_TOKEN.encode("utf-8")):
        raise HTTPException(
            status_code=401,
            detail="Token invalido",
            headers={"WWW-Authenticate": "Bearer"},
        )


@app.get("/health")
def health() -> dict:
    return {
        "ok": True,
        "stt_model": WHISPER_SIZE,
        "stt_device": _active_device,
        "tts_voice": PIPER_VOICE,
    }


@app.post("/v1/audio/transcriptions", dependencies=[Depends(verificar_token)])
async def transcribe(
    file: UploadFile = File(...),
    language: str = Form(default=WHISPER_LANG),
) -> dict:
    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="Audio vacio")

    suffix = Path(file.filename or "audio.wav").suffix or ".wav"
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=True) as tmp:
        tmp.write(data)
        tmp.flush()
        model = get_whisper()
        segments, _info = model.transcribe(
            tmp.name,
            language=language or None,
            vad_filter=True,
            beam_size=1,
        )
        text = " ".join(seg.text.strip() for seg in segments).strip()
    return {"text": text}


class SpeechRequest(BaseModel):
    input: str
    voice: str | None = None
    model: str | None = None


@app.post("/v1/audio/speech", dependencies=[Depends(verificar_token)])
def synthesize(req: SpeechRequest) -> Response:
    text = req.input.strip()
    if not text:
        raise HTTPException(status_code=400, detail="Texto vacio")

    onnx_path = ensure_piper_voice()
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=True) as out_wav:
        proc = subprocess.run(
            ["piper", "--model", str(onnx_path), "--output_file", out_wav.name],
            input=text.encode("utf-8"),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=30,
            check=False,
        )
        if proc.returncode != 0:
            err = proc.stderr.decode("utf-8", errors="ignore")[:300]
            raise HTTPException(status_code=500, detail=f"Error Piper: {err}")
        wav_bytes = Path(out_wav.name).read_bytes()

    return Response(content=wav_bytes, media_type="audio/wav")
