import ipaddress
import math
import socket
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import NamedTuple
from urllib.parse import urlsplit

import requests
from flask import current_app

from app.services.errors import ValidationError

MAX_LOG_CHARS = 1000
MAX_DELAY_SECONDS = 30
HTTP_TIMEOUT_SECONDS = 10
HTTP_MAX_BODY_BYTES = 64 * 1024
HTTP_METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE"}


class HandlerError(Exception):

    def __init__(self, message: str, output: dict | None = None):
        super().__init__(message)
        self.output = output


@dataclass
class RunContext:
    log: Callable[[str, str], None]


class Handler(NamedTuple):
    validate: Callable[[dict], dict]
    run: Callable[[dict, RunContext], dict]


def _validate_log(config: dict) -> dict:
    message = config.get("message")
    if not isinstance(message, str) or not 1 <= len(message) <= MAX_LOG_CHARS:
        raise ValidationError(f"message must be 1-{MAX_LOG_CHARS} characters")
    return {"message": message}


def _run_log(config: dict, ctx: RunContext) -> dict:
    ctx.log("info", config["message"])
    return {"logged": config["message"]}


def _validate_delay(config: dict) -> dict:
    seconds = config.get("seconds")
    if (
        isinstance(seconds, bool)
        or not isinstance(seconds, (int, float))
        or not math.isfinite(seconds)
        or not 0 <= seconds <= MAX_DELAY_SECONDS
    ):
        raise ValidationError(
            f"seconds must be a number between 0 and {MAX_DELAY_SECONDS}"
        )
    return {"seconds": seconds}


def _run_delay(config: dict, ctx: RunContext) -> dict:
    time.sleep(config["seconds"])
    return {"slept": config["seconds"]}


def _validate_http(config: dict) -> dict:
    method = str(config.get("method", "GET")).upper()
    if method not in HTTP_METHODS:
        raise ValidationError(f"method must be one of {sorted(HTTP_METHODS)}")

    url = config.get("url")
    if not isinstance(url, str) or not url or len(url) > 2048:
        raise ValidationError("url must be a string up to 2048 characters")
    try:
        parts = urlsplit(url)
        parts.port
    except ValueError:
        raise ValidationError("url is not valid")
    if parts.scheme not in {"http", "https"} or not parts.hostname:
        raise ValidationError("url must be a valid http(s) URL")
    return {"method": method, "url": url}


def _assert_public_host(url: str) -> None:
    if current_app.config.get("HTTP_ALLOW_PRIVATE_HOSTS", False):
        return
    parts = urlsplit(url)
    port = parts.port or (443 if parts.scheme == "https" else 80)
    try:
        infos = socket.getaddrinfo(parts.hostname, port, proto=socket.IPPROTO_TCP)
    except socket.gaierror:
        raise HandlerError("could not resolve host")
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.version == 6 and ip.ipv4_mapped:
            ip = ip.ipv4_mapped
        if not ip.is_global:
            raise HandlerError("url points to a non-public address")


def _run_http(config: dict, ctx: RunContext) -> dict:
    _assert_public_host(config["url"])
    deadline = time.monotonic() + HTTP_TIMEOUT_SECONDS
    try:
        resp = requests.request(
            config["method"],
            config["url"],
            timeout=HTTP_TIMEOUT_SECONDS,
            allow_redirects=False,
            stream=True,
        )
    except requests.Timeout:
        raise HandlerError("request timed out")
    except requests.RequestException as e:
        raise HandlerError(f"request failed: {type(e).__name__}")

    with resp:
        raw, truncated = b"", False
        for chunk in resp.iter_content(8192):
            raw += chunk
            if len(raw) > HTTP_MAX_BODY_BYTES:
                raw, truncated = raw[:HTTP_MAX_BODY_BYTES], True
                break
            if time.monotonic() > deadline:
                raise HandlerError("request timed out")
        status = resp.status_code

    body = raw.decode("utf-8", errors="replace").replace("\x00", "")
    output = {"status": status, "body": body}
    if truncated:
        output["truncated"] = True

    if not 200 <= status < 300:
        raise HandlerError(f"HTTP {status}", output=output)
    return output


HANDLERS: dict[str, Handler] = {
    "log": Handler(_validate_log, _run_log),
    "delay": Handler(_validate_delay, _run_delay),
    "http": Handler(_validate_http, _run_http),
}


def validate_config(node_type: str, config) -> dict:
    if not isinstance(config, dict):
        raise ValidationError("config must be an object")
    handler = HANDLERS.get(node_type)
    if handler is None:
        raise ValidationError("unknown node type")
    return handler.validate(config)


def run_handler(node_type: str, config: dict, ctx: RunContext) -> dict:
    handler = HANDLERS.get(node_type)
    if handler is None:
        raise HandlerError(f"unknown node type '{node_type}'")
    try:
        cleaned = handler.validate(config)
    except ValidationError as e:
        raise HandlerError(f"invalid config: {e}")
    return handler.run(cleaned, ctx)