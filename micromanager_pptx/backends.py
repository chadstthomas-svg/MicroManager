"""Calibrate optional local inference paths. Report acceleration only for executed graph nodes."""

import importlib.util
import itertools
import json
import os
import platform
import sysconfig
from functools import lru_cache
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from .hub import artifact, catalog
from .policy import review

# Provider presence is never counted as assignment. Do not activate network providers.
CANDIDATES = (
    "DmlExecutionProvider",
    "CUDAExecutionProvider",
    "ROCMExecutionProvider",
    "CoreMLExecutionProvider",
    "OpenVINOExecutionProvider",
    "QNNExecutionProvider",
)
MODES = ("auto", "json", "onnx", "litert", "gguf")


def providers():
    if not importlib.util.find_spec("onnxruntime"):
        return []
    try:
        import onnxruntime as ort

        return [
            v
            for v in ort.get_available_providers()
            if v in CANDIDATES or v == "CPUExecutionProvider"
        ]
    except (ImportError, OSError, RuntimeError):
        return []


def capabilities():
    return {
        "machine": platform.machine(),
        "python_platform": sysconfig.get_platform(),
        "providers": providers(),
        "optional_modules": {
            n: importlib.util.find_spec(n) is not None
            for n in ("ai_edge_litert", "gguf", "onnxruntime")
        },
        "default": "auto",
        "models": catalog(),
        "policy": "Auto checks local provider execution, parity and latency. Only verified faster paths qualify. No cloud providers. LiteRT uses the CPU interpreter. GGUF uses the custom matrix reader. TPU acceleration requires a compatible compiled model and delegate and is currently unavailable.",
    }


def tokens(text):
    words = text.split()
    return set(
        words + [" ".join(pair) for pair in itertools.pairwise(words)] + ["=" + text]
    )


def session(data, provider):
    import numpy as np
    import onnxruntime as ort

    opts = ort.SessionOptions()
    opts.inter_op_num_threads = opts.intra_op_num_threads = 1
    opts.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    opts.enable_mem_pattern = False
    with TemporaryDirectory() as tmp:
        opts.enable_profiling = True
        opts.profile_file_prefix = str(Path(tmp) / "probe")
        if provider != "CPUExecutionProvider":
            opts.add_session_config_entry("session.disable_cpu_ep_fallback", "1")
        options = {
            "OpenVINOExecutionProvider": {"device_type": "GPU"},
            "QNNExecutionProvider": {
                "backend_path": "QnnHtp.dll" if os.name == "nt" else "libQnnHtp.so"
            },
        }
        runner = ort.InferenceSession(
            data, sess_options=opts, providers=[(provider, options.get(provider, {}))]
        )
        runner.disable_fallback()
        inp = runner.get_inputs()[0]
        dtype = np.float64 if inp.type == "tensor(double)" else np.float32
        runner.run(None, {inp.name: np.zeros((1, inp.shape[-1]), dtype=dtype)})
        events = json.loads(Path(runner.end_profiling()).read_text(encoding="utf8"))
        assignments = {
            e.get("args", {}).get("provider") for e in events if e.get("cat") == "Node"
        } - {None, ""}
        if assignments != {provider}:
            raise ValueError("Provider assignment not verified")
    return runner


def matrix(key, mode, provider):
    import numpy as np

    if mode == "onnx":
        runner = session(artifact(key, "classifier.onnx"), provider)
        return lambda x: runner.run(None, {"features": x})[0][0]
    if mode == "litert":
        from threading import Lock

        from ai_edge_litert.interpreter import Interpreter

        lock = Lock()
        engine = Interpreter(
            model_content=artifact(key, "classifier.tflite"), num_threads=1
        )
        engine.allocate_tensors()

        def compute(x):
            with lock:
                engine.set_tensor(0, x)
                engine.invoke()
                return engine.get_tensor(2)[0]

        return compute
    from gguf import GGUFReader

    with TemporaryDirectory() as tmp:
        file = Path(tmp) / "model.gguf"
        file.write_bytes(artifact(key, "classifier.gguf"))
        reader = GGUFReader(file)
        if len(reader.tensors) != 1 or reader.tensors[0].name != "classifier.weight":
            raise ValueError("Unexpected GGUF architecture")
        w = np.array(reader.tensors[0].data, copy=True)
        del reader
    return lambda x: (x @ w.T)[0]


def evaluator(config, key, mode, provider):
    import numpy as np

    run = matrix(key, mode, provider)
    labels = config["profile"]["labels"]

    def evaluate(text):
        if text not in labels:
            return None
        features = tokens(text)
        x = np.asarray(
            [[term in features for term in config["vocab"]]], dtype=np.float32
        )
        y = run(x)
        if len(y) != 4 or not np.isfinite(y).all():
            return None
        i, j = y.argsort()[-2:]
        outcome = config["classes"][j]
        return (
            outcome
            if y[j] >= 0.69 and y[j] - y[i] >= 0.49 and labels[text] == outcome
            else None
        )

    if not all(evaluate(text) == value for text, value in labels.items()):
        raise ValueError("Model failed phrase parity")
    return evaluate


def bench(fn, phrases):
    times = []
    for _ in range(5):
        then = perf_counter_ns()
        for t in phrases:
            fn(t)
        times.append((perf_counter_ns() - then) / len(phrases))
    return round(median(times), 2)


@lru_cache(maxsize=24)
def select(key, mode, home):
    if mode not in MODES or key not in ("Office", "XLSX", "DOCX", "Outlook"):
        raise ValueError("Choose a policy pack and supported runtime")
    config = json.loads(artifact(key, "Router.json"))
    labels = config["profile"]["labels"]
    phrases = list(labels)[:16]
    current = labels.get
    best = bench(current, phrases)
    evidence = [{"runtime": "json", "provider": "CPU", "ns_per_phrase": best}]
    winner = ("json", "CPU")
    choices = []
    if mode in ("auto", "onnx"):
        choices = [
            ("onnx", v)
            for v in providers()
            if mode == "onnx" or v != "CPUExecutionProvider"
        ]
    elif mode != "json":
        choices = [(mode, "CPU")]
    for backend, provider in choices:
        try:
            fn = evaluator(config, key, backend, provider)
            duration = bench(fn, phrases)
            evidence.append(
                {
                    "runtime": backend,
                    "provider": provider,
                    "ns_per_phrase": duration,
                    "matched": len(labels),
                }
            )
            if duration < best or (mode != "auto" and winner[0] == "json"):
                winner = (backend, provider)
                current = fn
                best = duration
        except Exception as exc:  # noqa: BLE001 -- provider plugins raise backend-specific exceptions
            evidence.append(
                {
                    "runtime": backend,
                    "provider": provider,
                    "unavailable": type(exc).__name__,
                }
            )
    if mode not in ("auto", "json") and winner[0] == "json":
        raise ValueError(
            "Requested runtime unavailable or failed parity. Check extras and model files."
        )
    model = {
        "apps": config["apps"],
        "evaluate": current,
        "language": config["language"],
        "supported": config["supported"],
        "feedback": config["profile"]["feedback"],
    }
    return model, {"runtime": winner[0], "provider": winner[1], "probes": evidence}


def policy_review(
    orders,
    rules,
    boundaries,
    pack="Office",
    runtime="auto",
    apply_feedback=False,
    dated=True,
):
    if type(dated) is not bool or (not dated and boundaries):
        raise ValueError("Approved phrase extensions require dated rules")
    model, info = select(pack, runtime, os.getenv("MICROMANAGER_HOME", ""))
    output = review(orders, rules, apply_feedback, dated, boundaries, model)
    return {**output, "pack": pack, "execution": info}
