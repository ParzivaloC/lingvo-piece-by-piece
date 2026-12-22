import os
import time
import uuid
from urllib.parse import quote

import requests
from flask import Blueprint, redirect, render_template, request, session

OFFICIAL_HOST = "xn--c1abjyms2d.xn--p1ai"
REGISTER_URL = f"https://{OFFICIAL_HOST}/Account/Register"

bp = Blueprint("portal", __name__)


def api_url():
    if os.environ.get("PORTAL_API_URL"):
        return os.environ["PORTAL_API_URL"]
    host = request.host.split(":")[0]
    if host in ("127.0.0.1", "localhost", OFFICIAL_HOST):
        return f"{request.scheme}://{host}:9001/api"
    return f"https://{OFFICIAL_HOST}:9001/api"


def call_api(method, path, **kwargs):
    try:
        response = requests.request(method, api_url() + path, timeout=5, **kwargs)
        response.raise_for_status()
        return response.json()
    except (requests.RequestException, ValueError):
        return None


def get_player():
    session_id = session.get("session_id")
    if not session_id:
        return None
    return call_api("GET", f"/sessions/{quote(session_id, safe='')}") or None


def format_time(seconds):
    return f"{seconds // 3600:02}:{seconds % 3600 // 60:02}:{seconds % 60:02}"


def send_result():
    result = session.get("result")
    if not result or result["saved"] or not get_player():
        return
    data = {key: result[key] for key in ("missionId", "points", "deltaTime")}
    path = f"/sessions/{quote(session['session_id'], safe='')}/points"
    if call_api("POST", path, json=data) is not None:
        session["result"] = {**result, "saved": True}


def finish_mission():
    started = session.pop("started_at", None)
    if started is None:
        return
    hints = session.get("current_hint", 0)
    session["result"] = {
        "missionId": session["random_id"],
        "points": 3 if hints == 0 else 2 if hints <= 2 else 1,
        "deltaTime": format_time(int(time.time() - started)),
        "saved": False,
    }
    send_result()


@bp.route("/start")
def start():
    session["session_id"] = request.args.get("sessionId", "")
    session.pop("result", None)
    return redirect("/")


@bp.route("/result", methods=["GET", "POST"])
def result():
    if "result" not in session:
        return redirect("/select_level")
    if request.method == "POST":
        send_result()
    return render_template("result.html", result=session["result"],
                           player=get_player(), register_url=REGISTER_URL)


@bp.route("/login", methods=["POST"])
def login():
    session_id = session.get("session_id") or uuid.uuid4().hex
    data = call_api("POST", "/account/login", json={
        "sessionId": session_id,
        "login": request.form.get("login", ""),
        "password": request.form.get("password", ""),
    })
    if data:
        session["session_id"] = data.get("sessionId", session_id)
        send_result()
        return redirect("/result")
    error = ("Портал не отвечает, попробуйте позже" if data is None
             else "Неверный логин или пароль")
    return render_template("result.html", result=session.get("result"),
                           player=None, register_url=REGISTER_URL, error=error)
