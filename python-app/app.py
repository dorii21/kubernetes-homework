import logging
import os
import socket
import time
from concurrent.futures import ThreadPoolExecutor

import requests
from flask import Flask, jsonify, request

VERSION = "2.0"
MESSAGE = "Hello from Python! v2"
MAX_SECONDS = 15

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("app")

app = Flask(__name__)


@app.route("/api/message")
def message():
    return jsonify({"message": MESSAGE, "application": "Kubernetes homework"})


@app.route("/api/info")
def info():
    return jsonify({"hostname": socket.gethostname(), "version": VERSION})


def is_prime(n):
    if n < 2:
        return False
    i = 2
    while i * i <= n:
        if n % i == 0:
            return False
        i += 1
    return True


@app.route("/api/compute")
def compute():
    seconds = request.args.get("seconds", default=5, type=float)
    seconds = max(0.0, min(seconds, MAX_SECONDS))
    start = time.time()
    n, count = 2, 0
    while time.time() - start < seconds:
        if is_prime(n):
            count += 1
        n += 1
    return jsonify({
        "hostname": socket.gethostname(),
        "execution_time": round(time.time() - start, 2),
        "calculation": "prime numbers",
        "result": count,
    })


@app.route("/health")
def health():
    return "OK", 200


def run_load_generator():
    backend_url = os.environ["BACKEND_URL"]
    interval = float(os.environ.get("REQUEST_INTERVAL", "1"))
    duration = float(os.environ.get("COMPUTE_DURATION", "5"))
    concurrent = int(os.environ.get("CONCURRENT_REQUESTS", "3"))
    log.info("Load generator started: url=%s interval=%s duration=%s concurrent=%s",
             backend_url, interval, duration, concurrent)

    def one_request(i):
        try:
            r = requests.get(backend_url + "/api/compute",
                             params={"seconds": duration}, timeout=duration + 30)
            log.info("request %d -> %s %s", i, r.status_code, r.text.strip())
        except Exception as e:
            log.error("request %d failed: %s", i, e)

    while True:
        with ThreadPoolExecutor(max_workers=concurrent) as pool:
            list(pool.map(one_request, range(concurrent)))
        time.sleep(interval)


if __name__ == "__main__":
    mode = os.environ.get("APP_MODE", "server")
    if mode == "load-generator":
        run_load_generator()
    else:
        app.run(host="0.0.0.0", port=5000)