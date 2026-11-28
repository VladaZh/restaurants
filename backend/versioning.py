import os
import socket

from fastapi import APIRouter, FastAPI, Request
from prometheus_client import Gauge

from logger import logger

APP_VERSION = os.getenv("APP_VERSION", "dev")
POD_NAME = os.getenv("POD_NAME", socket.gethostname())

app_info = Gauge(
    "app_info",
    "Версия запущенного приложения (значение всегда 1)",
    ["version"],
)
app_info.labels(version=APP_VERSION).set(1)

versioning_router = APIRouter()


@versioning_router.get("/version", summary="Версия приложения и имя пода")
def version() -> dict:
    return {"version": APP_VERSION, "pod": POD_NAME}


@versioning_router.get("/livez", summary="Liveness: процесс жив")
def livez() -> dict:
    return {"status": "alive"}


@versioning_router.get("/readyz", summary="Readiness: приложение готово принимать трафик")
def readyz() -> dict:
    return {"status": "ready"}


def setup_versioning(app: FastAPI) -> None:
    @app.middleware("http")
    async def add_version_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-App-Version"] = APP_VERSION
        response.headers["X-Served-By"] = POD_NAME
        return response

    logger.info("app_started", version=APP_VERSION, pod=POD_NAME)
