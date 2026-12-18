#!/usr/bin/env python3
"""Style-embedding extra for the gate (opt-in, default OFF, lazy, fail-open).

The owner ruling on this extra: deps are fine, install must be frictionless.
Enabling the extra is ONE step - set the env key VOICE_STYLE_EMBED to a true
value. The first enabled gate call then installs everything it needs inside
a plugin-managed venv in a user-writable cache dir (interpreter venv, the
three pinned wheels, the int8 model bundle downloaded once from the pinned
GitHub release asset, hash-checked, extracted) and starts answering. Every
install step is idempotent: a completed step is skipped on re-runs. Any
failure (no network, no wheel, denied write) skips the extra with the
reason on the log channel; the base gate never breaks and the scan budget
never carries the install (cold load and first call are one-time setup
cost, reported as such, never against the about-100 ms draft line).

Base-plugin law: nothing here imports at module load; the onnxruntime /
tokenizers / numpy stack is imported only when an enabled call runs, and
only from the plugin-managed venv's site-packages (created from
sys.executable, so the ABI matches). With the key unset the gate row is
byte-identical to the pre-extra gate and this module is never executed.

Model: StyleDistance ONNX int8 (HF StyleDistance/styledistance, MIT license;
attribution rides in data/style-reference-meta.json). Exported int8 ONNX is
not on the HF hub and torch never ships, so the model ships as one GitHub
release asset bundle (model + tokenizer files, one download) with the
SHA256 pinned in this installer. A local bundle path overrides the download
(the contract suites use the override; no network in tests).

Signal caveat (recorded, not settled): latency PASS is not signal PASS on
this corpus (quant cosine 0.9174, n=3; the content-independence mini-check
is weak). Adoption gate = a STEL-class benchmark; the owner decides.
CISR Style-Embedding (AnnaWegmann/Style-Embedding) has NO license field on
the HF hub (no grant found - recorded UNKNOWN), so it is documentation only
and is not wired into this installer.

Usage:
  python3 style_embed.py --install [--local-bundle ZIP]   one-time setup
  python3 style_embed.py --draft FILE [--draft-file F]     one query line
  python3 style_embed.py --status                          cache + state line
"""
import argparse
import hashlib
import importlib.util
import json
import os
import subprocess
from pathlib import Path
import sys
import zipfile
from time import perf_counter

HERE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(HERE, os.pardir, "data")

ENV_KEY = "VOICE_STYLE_EMBED"
CACHE_ENV = "VOICE_STYLE_CACHE"
TRUE_VALUES = ("1", "on", "true", "yes")

PIP_PINS = ["onnxruntime==1.32.0", "tokenizers==0.23.3", "numpy==2.5.5"]
PIP_PINS_311 = ["onnxruntime==1.32.0", "tokenizers==0.23.3", "numpy==2.4.6"]


def pip_pins():
    """The bench-verified wheel pins, per interpreter: numpy 2.5.x publishes
    no cp311 wheel, so a 3.11 venv takes the 2.4.6 pin (the same measured
    operations; onnxruntime and tokenizers pins stay constant)."""
    if sys.version_info >= (3, 12):
        return PIP_PINS
    return PIP_PINS_311


MODEL_FILE = "model_int8.onnx"
BUNDLE_MEMBERS = ["model_int8.onnx", "tokenizer.json", "sentence_bert_config.json",
                  "tokenizer_config.json", "config.json", "special_tokens_map.json"]
# The release-asset bundle (zip) and the int8 model inside it, both pinned.
# The URL resolves when the owner publishes the draft release
# (style-model-int8-v1); until then the local-bundle override covers
# installs (the installer takes --local-bundle, the tests use it).
ASSET_URL = ("https://github.com/moliver28/oliver-tree-ai-marketplace/releases/"
             "download/style-model-int8-v1/style-model-int8-bundle.zip")
ASSET_SHA256 = "a37130d0778b4baec4d7f95b4231808541d5f2ca5b6550903ebd704fb3504809"
MODEL_SHA256 = "ce7b1f7e9eef3ae2ecf85d231c0372c595d1d0a10e657271b9f8b59ad9aeb1ed"

TRUTH = os.path.join(DATA_DIR, "style-reference-meta.json")


def enabled(env=None):
    """The extra runs only when the env key reads a true value."""
    return (env if env is not None else os.environ.get(ENV_KEY, "")).strip().lower() in TRUE_VALUES


def cache_root(env=None):
    """User-writable cache dir: the env key first, then the per-OS default."""
    override = (env if env is not None else os.environ.get(CACHE_ENV, "")).strip()
    if override:
        return override
    home = os.path.expanduser("~")
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or os.path.join(home, "AppData", "Local")
        return os.path.join(base, "voice-style")
    if sys.platform == "darwin":
        return os.path.join(home, "Library", "Caches", "voice-style")
    return os.path.join(home, ".cache", "voice-style")


def _venv_dir(root=None):
    return os.path.join(root or cache_root(), "venv")


def _model_dir(root=None):
    return os.path.join(root or cache_root(), "model")


def _venv_python(venv):
    return os.path.join(venv, "Scripts", "python.exe") if sys.platform == "win32" \
        else os.path.join(venv, "bin", "python")


def _site_packages(venv):
    """The venv's site-packages (same interpreter family as sys.executable)."""
    cand = os.path.join(venv, "Lib", "site-packages") if sys.platform == "win32" else None
    if cand and os.path.isdir(cand):
        return cand
    import glob
    for pat in ("lib/python*/site-packages", "lib/python*/dist-packages"):
        hits = glob.glob(os.path.join(venv, pat))
        if hits:
            return hits[0]
    return cand


def _sha256(path, chunk=1 << 20):
    h = hashlib.sha256()
    with Path(path).open("rb") as fh:
        while True:
            block = fh.read(chunk)
            if not block:
                break
            h.update(block)
    return h.hexdigest()


def _run(cmd, log):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0 and log:
        log("install: step failed (%s): %s" % (cmd[0], (r.stderr or r.stdout or "").strip()[-300:]))
    return r.returncode == 0


def _download(url, dest, sha256, log=None):
    """One download with progress and a pinned hash; never a partial install
    (the file is renamed into place only after the hash reads right)."""
    import urllib.request

    def hook(blocks, bs, total):
        if log and total > 0:
            done = min(blocks * bs, total)
            log("install: download %d/%d MB (%d%%)"
                % (done >> 20, total >> 20, 100 * done // total))
    tmp = dest + ".part"
    urllib.request.urlretrieve(url, tmp, reporthook=hook)
    got = _sha256(tmp)
    if sha256 and got != sha256:
        os.remove(tmp)
        raise ValueError("bundle hash mismatch: got %s, pinned %s" % (got, sha256))
    os.replace(tmp, dest)
    return dest


def install(root=None, local_bundle=None, asset_url=None, asset_sha256=None,
            log=None):
    """Idempotent install: venv -> pinned wheels -> model bundle -> verify.
    Returns (True, "installed") or (False, reason). Completed steps skip."""
    root = root or cache_root()
    url = asset_url if asset_url is not None else ASSET_URL
    bundle_hash = asset_sha256 if asset_sha256 is not None else ASSET_SHA256
    try:
        os.makedirs(root, exist_ok=True)
    except OSError as e:
        return False, "cache dir not writable: %r" % e
    steps = []
    venv = _venv_dir(root)
    py = _venv_python(venv)
    if not os.path.isfile(py):
        if log:
            log("install: creating venv (%s)" % venv)
        if not _run([sys.executable, "-m", "venv", venv], log):
            return False, "venv creation failed"
        steps.append("venv")
    else:
        steps.append("venv (kept)")
    if not _deps_present(py):
        pins = pip_pins()
        if log:
            log("install: pip install %s" % " ".join(pins))
        if not _run([py, "-m", "pip", "install", "--disable-pip-version-check"] + pins, log):
            return False, "pip install failed (no network or no wheel for these pins on this interpreter)"
        steps.append("deps")
    else:
        steps.append("deps (kept)")
    mdir = _model_dir(root)
    model_path = os.path.join(mdir, MODEL_FILE)
    if not os.path.isfile(model_path):
        if local_bundle:
            src = local_bundle
            if os.path.isdir(src):
                os.makedirs(mdir, exist_ok=True)
                for name in BUNDLE_MEMBERS:
                    p = os.path.join(src, name)
                    if not os.path.isfile(p):
                        return False, "local bundle dir misses %s" % name
                import shutil
                for name in BUNDLE_MEMBERS:
                    shutil.copyfile(os.path.join(src, name), os.path.join(mdir, name))
            elif zipfile.is_zipfile(src):
                with zipfile.ZipFile(src) as z:
                    names = set(z.namelist())
                    missing = [n for n in BUNDLE_MEMBERS
                               if n not in names and n not in {x.split("/")[-1] for x in names}]
                    if missing:
                        return False, "local bundle zip misses %s" % ", ".join(missing)
                    os.makedirs(mdir, exist_ok=True)
                    for name in BUNDLE_MEMBERS:
                        member = name if name in names else \
                            next(x for x in names if x.split("/")[-1] == name)
                        with z.open(member) as fsrc, (Path(mdir) / name).open("wb") as fdst:
                            fdst.write(fsrc.read())
            else:
                return False, "local bundle is neither a dir nor a zip: %s" % src
            steps.append("model (local bundle)")
        else:
            if not url:
                return False, "no model bundle: set --local-bundle or publish the release asset"
            tmp = os.path.join(root, "bundle.zip")
            try:
                _download(url, tmp, bundle_hash, log)
            except Exception as e:
                return False, "download failed: %r" % e
            try:
                with zipfile.ZipFile(tmp) as z:
                    names = set(z.namelist())
                    os.makedirs(mdir, exist_ok=True)
                    for name in BUNDLE_MEMBERS:
                        member = name if name in names else \
                            next(x for x in names if x.split("/")[-1] == name)
                        with z.open(member) as fsrc, (Path(mdir) / name).open("wb") as fdst:
                            fdst.write(fsrc.read())
            except Exception as e:
                return False, "bundle extract failed: %r" % e
            os.remove(tmp)
            steps.append("model (downloaded)")
    else:
        steps.append("model (kept)")
    got = _sha256(model_path)
    if got != MODEL_SHA256:
        return False, "model hash mismatch: got %s, pinned %s" % (got, MODEL_SHA256)
    steps.append("verify")
    if log:
        log("install: ok (%s)" % "; ".join(steps))
    return True, "installed (%s)" % "; ".join(steps)


def _deps_present(venv_py):
    r = subprocess.run([venv_py, "-c", "import onnxruntime, tokenizers, numpy"],
                       capture_output=True, text=True)
    return r.returncode == 0


def _deps(site_packages):
    """Lazy import of the opt-in stack from the plugin venv's site-packages;
    returns (ort, Tokenizer, np) or (None, reason)."""
    try:
        sys.path.insert(0, site_packages)
        import numpy as np
        import onnxruntime as ort
        from tokenizers import Tokenizer
        return ort, Tokenizer, np
    except ImportError as e:
        return None, "onnxruntime/tokenizers/numpy missing from the plugin venv: %r" % e


class StyleEmbedder:
    """Holds the ONNX session, tokenizer, and the shipped reference
    centroids. query() embeds one draft and takes cosines against the
    centroid matrix (the verified 15-27 ms shape; session options and
    tokenizer truncation measured in the phase-5 optimization pass)."""

    def __init__(self, ort, Tokenizer, np, model_dir, ref_dir=None, threads=None):
        self.np = np
        with (Path(model_dir) / "sentence_bert_config.json").open(
                  encoding="utf-8") as fh:
            meta = json.load(fh)
        self.max_seq = int(meta["max_seq_length"])
        self.tok = Tokenizer.from_file(os.path.join(model_dir, "tokenizer.json"))
        self.tok.no_padding()
        self.tok.no_truncation()
        so = ort.SessionOptions()
        so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        if threads:
            so.intra_op_num_threads = threads
        self.sess = ort.InferenceSession(os.path.join(model_dir, MODEL_FILE), so,
                                         providers=["CPUExecutionProvider"])
        self.in_names = [i.name for i in self.sess.get_inputs()]
        ref_dir = ref_dir or DATA_DIR
        ref = np.load(os.path.join(ref_dir, "style-centroids.npz"))
        self.cent = ref["mat"]
        self.labels = [str(x) for x in ref["labels"]]

    def query(self, text):
        """Embed one draft + cosine vs the cached centroids. Returns sims,
        top label, and the query wall-clock in ms."""
        t0 = perf_counter()
        enc = self.tok.encode(text)
        ids = self.np.array([enc.ids[:self.max_seq]], dtype=self.np.int64)
        mask = self.np.array([enc.attention_mask[:self.max_seq]],
                             dtype=self.np.int64)
        feeds = {"input_ids": ids}
        if "attention_mask" in self.in_names:
            feeds["attention_mask"] = mask
        out = self.sess.run(None, feeds)[0]
        maskf = mask[:, :, None].astype(self.np.float32)
        v = (out * maskf).sum(1) / self.np.maximum(maskf.sum(1), 1e-9)
        v = v / self.np.maximum(self.np.linalg.norm(v, axis=1, keepdims=True), 1e-9)
        sims = self.cent @ v[0]
        best = int(sims.argmax())
        return {"sims": [float(x) for x in sims], "top": self.labels[best],
                "ms": (perf_counter() - t0) * 1000.0}


_EMBEDDER = None


def load(root=None, local_bundle=None, asset_url=None, asset_sha256=None,
         log=None, do_install=True, threads=None):
    """Build an embedder, or return (None, reason) with a graceful skip.
    Frictionless law: with do_install the missing pieces install first
    (idempotent); with do_install=False a missing piece just skips."""
    root = root or cache_root()
    if do_install:
        ok, why = install(root=root, local_bundle=local_bundle, asset_url=asset_url,
                          asset_sha256=asset_sha256, log=log)
        if not ok:
            return None, why
    venv = _venv_dir(root)
    py = _venv_python(venv)
    if not os.path.isfile(py):
        return None, "plugin venv missing: %s" % venv
    sp = _site_packages(venv)
    deps = _deps(sp)
    if deps[0] is None:
        return None, deps[1]
    mpath = os.path.join(_model_dir(root), MODEL_FILE)
    if not os.path.isfile(mpath):
        return None, "model file missing: %s" % mpath
    rpath = os.path.join(DATA_DIR, "style-centroids.npz")
    if not os.path.isfile(rpath):
        return None, "reference centroids missing: %s" % rpath
    t0 = perf_counter()
    emb = StyleEmbedder(deps[0], deps[1], deps[2], _model_dir(root),
                        threads=threads)
    emb.cold_load_ms = (perf_counter() - t0) * 1000.0
    return emb, None


def gate_embedder(log=None):
    """The gate's cached embedder (enabled calls only). First call may pay
    the one-time install + cold load (setup cost, off the draft budget);
    later calls reuse the open session. Every failure returns None once and
    logs the reason; the scan answers without the style field."""
    global _EMBEDDER
    if _EMBEDDER is False:
        return None
    if _EMBEDDER is None:
        emb, why = load(log=log)
        if emb is None:
            _EMBEDDER = False
            if log:
                log("style_embed: skip (%s)" % why)
            return None
        _EMBEDDER = emb
    return _EMBEDDER


def style_signal(text, log=None):
    """The gate advisory field's value for one draft, or None (any failure
    reads None; the field is additive and never changes pass/fail)."""
    emb = gate_embedder(log=log)
    if emb is None:
        return None
    q = emb.query(text)
    return {"top": q["top"], "cosine": round(max(q["sims"]), 3),
            "ms": round(q["ms"], 1)}


def status(root=None):
    """One plain status line over the cache dir's install state."""
    root = root or cache_root()
    venv = _venv_dir(root)
    py = _venv_python(venv)
    parts = ["cache %s" % root,
             "venv %s" % ("present" if os.path.isfile(py) else "absent"),
             "deps %s" % ("present" if os.path.isfile(py) and _deps_present(py) else "absent"),
             "model %s" % ("present" if os.path.isfile(os.path.join(_model_dir(root), MODEL_FILE)) else "absent"),
             "reference %s" % ("shipped" if os.path.isfile(os.path.join(DATA_DIR, "style-centroids.npz")) else "missing"),
             "pinned model sha256 %s" % MODEL_SHA256[:16]]
    return "; ".join(parts)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--install", action="store_true")
    ap.add_argument("--local-bundle", help="path to a local model bundle (dir or zip); no download")
    ap.add_argument("--draft", help="path to one draft; reads stdin when omitted")
    ap.add_argument("--status", action="store_true")
    args = ap.parse_args(argv)
    if args.status:
        print(status())
        return 0
    if args.install:
        ok, why = install(local_bundle=args.local_bundle, log=print)
        print(("install: %s" % why) if ok else ("install skipped: %s" % why))
        return 0 if ok else 3
    if args.local_bundle:
        os.environ[CACHE_ENV] = os.environ.get(CACHE_ENV) or os.path.join(cache_root(), "local")
    if args.draft:
        with Path(args.draft).open(encoding="utf-8") as fh:
            text = fh.read()
    else:
        text = sys.stdin.read()
    emb, why = load(local_bundle=args.local_bundle)
    if emb is None:
        print("graceful skip: %s" % why)
        return 3
    q = emb.query(text)
    print("style match: top %s cosine %.3f (query %.1f ms; cold load %.1f ms; "
          "centroids %d)" % (q["top"], max(q["sims"]), q["ms"],
                             emb.cold_load_ms, len(emb.labels)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
