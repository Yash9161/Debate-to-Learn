"""Multimodal AI: intro-video / transcript / picture evidence, score-history trends and their use in
recommendations. Speech and image models are replaced by small deterministic fakes; a real (tiny,
generated) video is read with PyAV when it is installed."""
import io
import json
import warnings

import numpy as np
import pytest

from backend.ai import multimodal as mm
from backend.ai.media_models import ModelUnavailable
from backend.ai.ranking import weighted_score
from backend.database.db import connect
from backend.services import media_service
from backend.tests.conftest import Api, FakeEmbedder, make_app, sign_in

SPW = "fixture-pass-123"


# ---------------------------------------------------------------- fakes
def _bow(texts, dim=64):
    return FakeEmbedder().encode(texts)[:, :dim]


class FakeSpeech:
    name = "fake-speech"

    def __init__(self, text="Welcome. In this course we study graphs and traversals, BFS and DFS, and shortest paths."):
        self.text = text

    def status(self):
        return {"state": "ready", "model_name": self.name, "model_dir": "-", "files_present": True,
                "download_allowed": False, "reason": None, "how_to_fix": None}

    def transcribe(self, audio):
        assert audio.dtype == np.float32
        return {"segments": [{"start": 0.0, "end": 4.0, "text": self.text}], "language": "en"}


class MissingSpeech(FakeSpeech):
    def status(self):
        return {**super().status(), "state": "unavailable", "files_present": False, "reason": "test: not installed"}

    def transcribe(self, audio):
        raise ModelUnavailable("test: not installed")


class FakeVision:
    """Every picture 'shows' the same caption; texts are bag-of-words vectors, so a topic sharing words with
    the caption gets a high picture match."""
    name = "fake-clip"

    def __init__(self, caption="graphs and traversals diagram"):
        self.caption = caption

    def status(self):
        return {"state": "ready", "model_name": self.name, "model_dir": "-", "files_present": True,
                "download_allowed": False, "reason": None, "how_to_fix": None}

    def encode_images(self, images):
        return np.repeat(_bow([self.caption]), len(images), axis=0)

    def encode_texts(self, texts):
        return _bow(texts)

    def text_embedder(self):
        outer = self

        class _T:
            name = "fake-clip/text"

            def encode(self, texts):
                return outer.encode_texts(texts)
        return _T()


class MissingVision(FakeVision):
    def status(self):
        return {**super().status(), "state": "unavailable", "files_present": False, "reason": "test: not installed"}

    def encode_images(self, images):
        raise ModelUnavailable("test: not installed")


def png_bytes():
    PIL = pytest.importorskip("PIL.Image")
    b = io.BytesIO()
    PIL.new("RGB", (32, 24), (40, 90, 200)).save(b, format="PNG")
    return b.getvalue()


def tiny_video(path, seconds=3):
    av = pytest.importorskip("av")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        c = av.open(str(path), "w")
        v = c.add_stream("mpeg4", rate=10)
        v.width, v.height, v.pix_fmt = 64, 48, "yuv420p"
        a = c.add_stream("aac", rate=16000)
        a.layout = "mono"
        for i in range(seconds * 10):
            fr = av.VideoFrame.from_ndarray(np.full((48, 64, 3), (i * 8) % 255, dtype=np.uint8), format="rgb24")
            for p in v.encode(fr):
                c.mux(p)
        for p in v.encode():
            c.mux(p)
        t = np.arange(seconds * 16000) / 16000
        samples = (0.3 * np.sin(2 * np.pi * 440 * t)).astype(np.float32)
        for k in range(0, len(samples) - 1023, 1024):
            af = av.AudioFrame.from_ndarray(samples[k:k + 1024].reshape(1, -1), format="flt", layout="mono")
            af.sample_rate = 16000
            for p in a.encode(af):
                c.mux(p)
        for p in a.encode():
            c.mux(p)
        c.close()
    return path.read_bytes()


# ---------------------------------------------------------------- pure functions
def test_score_trend_needs_enough_dated_points():
    pts = [{"assessed_on": "2026-01-10", "score": 8, "max_score": 10},
           {"assessed_on": None, "score": 1, "max_score": 10},              # undated: ignored
           {"assessed_on": "2026-03-10", "score": 4, "max_score": 10}]
    assert mm.score_trend(pts, min_points=3) is None
    pts.append({"assessed_on": "2026-02-10", "score": 6, "max_score": 10})
    t = mm.score_trend(pts, min_points=3)
    assert t["n"] == 3 and t["direction"] == "falling" and t["change"] == pytest.approx(-0.4)
    assert t["from"] == "2026-01-10" and t["to"] == "2026-03-10" and t["slope_per_assessment"] < 0
    rising = [{"assessed_on": f"2026-0{i}-01", "score": s, "max_score": 10} for i, s in [(1, 3), (2, 5), (3, 7)]]
    assert mm.score_trend(rising, min_points=3)["direction"] == "rising"
    assert mm.score_trend([], min_points=3) is None


def test_trend_boost_only_for_falling_and_capped():
    assert mm.trend_boost(None, max_boost=0.25) == 0.0
    assert mm.trend_boost({"direction": "rising", "change": 0.4}, max_boost=0.25) == 0.0
    assert mm.trend_boost({"direction": "falling", "change": -0.1}, max_boost=0.25) == 0.1
    assert mm.trend_boost({"direction": "falling", "change": -0.6}, max_boost=0.25) == 0.25


def test_fuse_and_video_factor_never_guess():
    assert mm.fuse(None, None, speech_share=0.6) is None
    assert mm.fuse(0.5, None, speech_share=0.6) == 0.5 and mm.fuse(None, 0.2, speech_share=0.6) == 0.2
    assert mm.fuse(1.0, 0.0, speech_share=0.6) == pytest.approx(0.6)
    gaps = [{"topic_id": 1, "need": 0.6, "boost": 0.0}, {"topic_id": 2, "need": 0.2, "boost": 0.5}]
    assert mm.video_factor(gaps, {1: None, 2: None}) is None
    assert mm.video_factor(gaps, {1: 0.5}) == pytest.approx(0.5)            # topic 2 has no value: left out
    # weights 0.6 and 0.2 * 1.5 = 0.3
    assert mm.video_factor(gaps, {1: 1.0, 2: 0.0}) == pytest.approx(0.6 / 0.9, abs=1e-6)


def test_clip_scale_and_labels_and_text_helpers():
    assert mm.clip_scale(None, 0.18, 0.32) is None
    assert mm.clip_scale(0.10, 0.18, 0.32) == 0.0 and mm.clip_scale(0.40, 0.18, 0.32) == 1.0
    assert mm.clip_scale(0.25, 0.18, 0.32) == pytest.approx(0.5)
    with pytest.raises(ValueError):
        mm.clip_scale(0.2, 0.3, 0.3)
    keys = list(mm.VISUAL_LABELS)
    lv = np.eye(len(keys), dtype=np.float32)
    shares = mm.visual_label_shares(lv[[1, 1, 2]], lv, keys)
    assert shares[0] == {"key": keys[1], "label": mm.VISUAL_LABELS[keys[1]], "share": pytest.approx(0.6667, abs=1e-4)}
    assert mm.visual_label_shares(np.zeros((0, 3)), lv, keys) == []
    chunks = mm.chunk_text("One two three. Four five six.\nSeven.", target_words=3)
    assert [c["text"] for c in chunks] == ["One two three.", "Four five six.", "Seven."]
    assert mm.key_terms([]) == [] and mm.key_terms(["the and of"]) == []
    assert "graph" in " ".join(mm.key_terms(["graph traversal with BFS", "graph traversal with DFS"]))
    terms = mm.key_terms(["Welcome to this course. Today we cover heaps and hashing.", "This lecture covers heaps."])
    assert "heaps" in terms and not {"course", "cover", "welcome", "lecture", "today"} & set(terms)


def test_weighted_score_without_video_is_unchanged():
    w = {"coverage": 0.4, "prereq_fit": 0.2, "redundancy_penalty": 0.15, "availability": 0.15, "freshness": 0.1,
         "faculty_priority": 0.0, "multimodal": 0.15}
    f = {"coverage": 0.5, "prereq_fit": 1.0, "availability": 1.0, "freshness": 0.3, "faculty_priority": 0.0, "redundancy": 0.2}
    base = weighted_score(f, {k: v for k, v in w.items() if k != "multimodal"})
    assert weighted_score(f, w) == base and "multimodal" not in base["contributions"]
    with_video = weighted_score({**f, "multimodal": 1.0}, w)
    assert with_video["raw"] == pytest.approx((0.55 + 0.15) / 1.0)
    assert weighted_score({**f, "multimodal": 1.0}, {**w, "multimodal": 0}) == base   # weight 0 = off


# ---------------------------------------------------------------- API fixture
@pytest.fixture
def env(db_path, world):
    c = connect(db_path)
    world.build(c, SPW)
    q = lambda sql, *a: c.execute(sql, a).fetchone()[0]  # noqa: E731
    ids = {"v201": q("SELECT id FROM syllabus_versions WHERE status = 'approved'"),
           "s1": q("SELECT id FROM students WHERE roll_no = 'FX-0001'"),
           "n1": q("SELECT id FROM nptel_courses WHERE external_id = 'FIXTURE-NPTEL-001'"),
           "n2": q("SELECT id FROM nptel_courses WHERE external_id = 'FIXTURE-NPTEL-002'")}
    ids["topics"] = [r[0] for r in c.execute("SELECT id FROM topics WHERE version_id = ? ORDER BY order_no", (ids["v201"],))]
    c.close()
    holder = {"speech": FakeSpeech(), "vision": FakeVision(), "opener": None, "fetcher": None}
    app = make_app(db_path, EMBEDDER=FakeEmbedder(), SPEECH_MODEL=_Proxy(holder, "speech"),
                   VISION_MODEL=_Proxy(holder, "vision"), YOUTUBE_API_KEY="test-key",
                   YOUTUBE_OPENER=lambda url: holder["opener"](url), MEDIA_FETCHER_FACTORY=lambda: holder["fetcher"])
    return {**ids, "db": db_path, "app": app, "models": holder, "up": db_path.parent / "uploads",
            "admin": Api(sign_in(app, "fx_admin", SPW)), "f1": Api(sign_in(app, "fx_faculty1", SPW)),
            "stu1": Api(sign_in(app, "fx_student1", SPW)), "anon": Api(app.test_client())}


class _Proxy:
    """Lets a test swap a model after the app is built."""

    def __init__(self, holder, key):
        self._h, self._k = holder, key

    def __getattr__(self, name):
        return getattr(self._h[self._k], name)


def upload(api, cid, data, filename, kind):
    return api.upload(f"/api/media/courses/{cid}/upload", data, filename=filename, form={"kind": kind})


# ---------------------------------------------------------------- roles
def test_roles(env):
    n1 = env["n1"]
    assert env["anon"].get("/api/media/status").status_code == 401
    assert env["stu1"].get("/api/media/status").status_code == 403
    assert env["stu1"].get(f"/api/media/courses/{n1}").status_code == 403
    assert env["f1"].get("/api/media/status").status_code == 200
    assert env["f1"].get(f"/api/media/courses/{n1}").get_json() == {"items": []}
    assert upload(env["f1"], n1, b"hello", "t.txt", "transcript").status_code == 403
    assert upload(env["stu1"], n1, b"hello", "t.txt", "transcript").status_code == 403
    assert env["f1"].post(f"/api/media/courses/{n1}/youtube", {"url": "abcdefghijk"}).status_code == 403
    assert env["f1"].post(f"/api/media/courses/{n1}/find-on-nptel").status_code == 403
    mid = upload(env["admin"], n1, b"Graphs and traversals.", "t.txt", "transcript").get_json()["id"]
    assert env["f1"].post(f"/api/media/{mid}/analyse").status_code == 403
    assert env["stu1"].delete(f"/api/media/{mid}").status_code == 403
    assert env["anon"].post(f"/api/media/{mid}/analyse").status_code in (401, 403)


def test_status_empty_and_models(env):
    d = env["admin"].get("/api/media/status").get_json()
    assert d["media_by_status"] == {"pending": 0, "processing": 0, "analysed": 0, "failed": 0}
    assert d["courses_with_video_evidence"] == 0 and d["courses_total"] == 3 and d["recent"] == []
    assert d["models"]["speech"]["state"] == "ready" and d["models"]["vision"]["model_name"] == "fake-clip"
    assert d["youtube_api_configured"] is True and d["settings"]["weight"] == 0.15
    assert set(d["modalities"]) == {"text", "speech", "visual", "history", "records", "faculty"}


# ---------------------------------------------------------------- uploads and validation
def test_upload_validation(env, db_path):
    a, n1 = env["admin"], env["n1"]
    assert upload(a, n1, b"x", "t.txt", "hologram").status_code == 400                       # bad kind
    assert upload(a, n1, b"not a video", "intro.mp4", "video").status_code == 400            # bad magic bytes
    assert upload(a, n1, b"text", "intro.exe", "transcript").status_code == 400              # bad extension
    assert upload(a, n1, b"", "t.txt", "transcript").status_code == 400                      # empty
    assert upload(a, n1, b"\x89PNG fake", "x.jpg", "image").status_code == 400               # png bytes, jpg name
    assert upload(a, 99999, b"hello", "t.txt", "transcript").status_code == 404              # unknown course
    r = a.c.post(f"/api/media/courses/{n1}/upload", data={"kind": "transcript"}, content_type="multipart/form-data",
                 headers={"X-CSRF-Token": a.c.get("/api/auth/me").get_json()["csrf_token"]})
    assert r.status_code == 400                                                               # no file
    c = connect(db_path)
    assert c.execute("SELECT COUNT(*) FROM course_media").fetchone()[0] == 0
    c.close()
    assert not any((env["up"] / "media").glob("*")) if (env["up"] / "media").exists() else True


def test_upload_size_limit_is_per_route(env, db_path):
    c = connect(db_path)
    c.execute("UPDATE config_settings SET value_json = '1' WHERE key = 'multimodal.max_upload_mb'")
    c.commit()
    c.close()
    big = b"Graphs. " * (300 * 1024)          # ~2.4 MB transcript
    r = upload(env["admin"], env["n1"], big, "t.txt", "transcript")
    assert r.status_code in (400, 413)


def test_transcript_upload_analyse_and_delete(env, db_path):
    a, n1 = env["admin"], env["n1"]
    srt = b"1\n00:00:00,000 --> 00:00:04,000\nWelcome to graphs and traversals.\n\n2\n00:00:04,000 --> 00:00:09,000\nWe cover BFS and DFS.\n"
    r = upload(a, n1, srt, "intro.srt", "transcript")
    assert r.status_code == 201, r.get_json()
    it = r.get_json()["item"]
    assert it["status"] == "pending" and it["source"] == "upload" and it["kind_label"] == "Transcript"
    out = a.post(f"/api/media/{it['id']}/analyse").get_json()["item"]
    assert out["status"] == "analysed" and out["transcript_source"] == "upload"
    assert "-->" not in out["transcript_preview"] and "BFS" in out["transcript_preview"]
    assert out["segments"] >= 1 and out["key_terms"] and out["frames"] == []
    listed = env["f1"].get(f"/api/media/courses/{n1}").get_json()["items"]
    assert [x["id"] for x in listed] == [it["id"]]
    st = a.get("/api/media/status").get_json()
    assert st["media_by_status"]["analysed"] == 1 and st["courses_with_video_evidence"] == 1
    c = connect(db_path)
    acts = {r[0] for r in c.execute("SELECT action FROM activity_log")}
    assert {"media_uploaded", "media_analysed"} <= acts
    stored = c.execute("SELECT stored_path FROM course_media").fetchone()[0]
    c.close()
    assert (env["up"] / stored).exists()
    assert a.delete(f"/api/media/{it['id']}").status_code == 200
    assert not (env["up"] / stored).exists()
    assert a.delete(f"/api/media/{it['id']}").status_code == 404
    assert a.post(f"/api/media/{it['id']}/analyse").status_code == 404
    assert a.post("/api/media/99999/analyse").status_code == 404
    assert env["f1"].get("/api/media/frames/99999").status_code == 404
    c = connect(db_path)
    assert "media_deleted" in {r[0] for r in c.execute("SELECT action FROM activity_log")}
    c.close()


def test_empty_transcript_fails_visibly(env):
    a = env["admin"]
    mid = upload(a, env["n1"], b"   \n  ", "t.txt", "transcript")
    if mid.status_code == 400:      # rejected at upload: also acceptable, nothing stored
        return
    out = a.post(f"/api/media/{mid.get_json()['id']}/analyse").get_json()["item"]
    assert out["status"] == "failed" and out["notes"]


def test_image_upload_uses_vision_and_frame_preview(env):
    a = env["admin"]
    mid = upload(a, env["n2"], png_bytes(), "slide.png", "image").get_json()["id"]
    out = a.post(f"/api/media/{mid}/analyse").get_json()["item"]
    assert out["status"] == "analysed" and out["vision_model"] == "fake-clip" and len(out["frames"]) == 1
    assert out["visual_labels"] and abs(sum(x["share"] for x in out["visual_labels"]) - 1) < 1e-3
    fid = out["frames"][0]["id"]
    r = env["f1"].c.get(f"/api/media/frames/{fid}")
    assert r.status_code == 200 and r.mimetype == "image/jpeg" and r.data[:2] == b"\xff\xd8"
    assert env["stu1"].c.get(f"/api/media/frames/{fid}").status_code == 403


def test_image_with_vision_missing_fails_with_reason(env):
    env["models"]["vision"] = MissingVision()
    a = env["admin"]
    mid = upload(a, env["n2"], png_bytes(), "slide.png", "image").get_json()["id"]
    out = a.post(f"/api/media/{mid}/analyse").get_json()["item"]
    assert out["status"] == "failed" and "Image model not available" in out["notes"]


def test_real_video_is_read_with_pyav(env, tmp_path):
    a = env["admin"]
    data = tiny_video(tmp_path / "intro.mp4")
    mid = upload(a, env["n2"], data, "intro.mp4", "video").get_json()["id"]
    out = a.post(f"/api/media/{mid}/analyse").get_json()["item"]
    assert out["status"] == "analysed", out
    assert out["transcript_source"] == "speech_model" and out["speech_model"] == "fake-speech"
    assert out["transcript_language"] == "en" and out["analysed_seconds"] > 0 and out["duration_seconds"] > 2
    assert len(out["frames"]) >= 1 and out["vision_model"] == "fake-clip"


def test_video_with_speech_model_missing_keeps_frames_and_says_why(env, tmp_path):
    env["models"]["speech"] = MissingSpeech()
    a = env["admin"]
    mid = upload(a, env["n2"], tiny_video(tmp_path / "intro.mp4"), "intro.mp4", "video").get_json()["id"]
    out = a.post(f"/api/media/{mid}/analyse").get_json()["item"]
    assert out["status"] == "analysed" and out["transcript_source"] is None
    assert "Speech model not available" in out["notes"] and out["frames"]


def test_damaged_video_fails_visibly(env, monkeypatch):
    a = env["admin"]
    fake_mp4 = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 200      # right signature, no real content
    mid = upload(a, env["n2"], fake_mp4, "intro.mp4", "video").get_json()["id"]
    out = a.post(f"/api/media/{mid}/analyse").get_json()["item"]
    assert out["status"] == "failed" and out["notes"]


# ---------------------------------------------------------------- YouTube details
def _yt_opener(calls, status=200, items=True):
    thumb = b"\xff\xd8\xff\xe0" + b"\x00" * 50

    def opener(url):
        calls.append(url)
        if url.startswith("https://www.googleapis.com/youtube/v3/videos"):
            body = {"items": [{"snippet": {"title": "Graphs and traversals: introduction",
                                           "description": "This course covers BFS, DFS and shortest paths.",
                                           "thumbnails": {"high": {"url": "https://i.ytimg.com/vi/x/hq.jpg"}}}}]} \
                if items else {"items": []}
            return status, json.dumps(body).encode()
        if url.startswith("https://i.ytimg.com/"):
            return 200, thumb
        raise AssertionError(url)
    return opener


def test_youtube_details(env, db_path):
    calls = []
    env["models"]["opener"] = _yt_opener(calls)
    a, n1 = env["admin"], env["n1"]
    assert a.post(f"/api/media/courses/{n1}/youtube", {"url": "https://example.com/watch?v=abc"}).status_code == 400
    assert a.post(f"/api/media/courses/{n1}/youtube", {}).status_code == 400
    r = a.post(f"/api/media/courses/{n1}/youtube", {"url": "https://youtu.be/ohmyMEwfp5g"})
    assert r.status_code == 201, r.get_json()
    it = r.get_json()["item"]
    assert it["kind"] == "youtube" and it["youtube_video_id"] == "ohmyMEwfp5g" and it["title"].startswith("Graphs")
    assert len(calls) == 2 and "key=test-key" in calls[0]
    assert a.post(f"/api/media/courses/{n1}/youtube", {"url": "https://www.youtube.com/watch?v=ohmyMEwfp5g"}).status_code == 409
    env["models"]["vision"] = MissingVision()  # the thumbnail is not a valid image anyway; text still counts
    out = a.post(f"/api/media/{it['id']}/analyse").get_json()["item"]
    assert out["transcript_source"] == "youtube_description" and out["segments"] >= 1


def test_youtube_errors(env):
    a, n1 = env["admin"], env["n1"]
    env["models"]["opener"] = _yt_opener([], items=False)
    assert a.post(f"/api/media/courses/{n1}/youtube", {"url": "ohmyMEwfp5g"}).status_code == 404
    env["models"]["opener"] = _yt_opener([], status=403)
    r = a.post(f"/api/media/courses/{n1}/youtube", {"url": "ohmyMEwfp5g"})
    assert r.status_code == 502 and "test-key" not in r.get_data(as_text=True)
    assert a.post("/api/media/courses/99999/youtube", {"url": "ohmyMEwfp5g"}).status_code == 404


def test_youtube_without_key(db_path, world):
    c = connect(db_path)
    world.build(c, SPW)
    n1 = c.execute("SELECT id FROM nptel_courses LIMIT 1").fetchone()[0]
    c.close()
    app = make_app(db_path, EMBEDDER=FakeEmbedder(), YOUTUBE_API_KEY="")
    a = Api(sign_in(app, "fx_admin", SPW))
    r = a.post(f"/api/media/courses/{n1}/youtube", {"url": "ohmyMEwfp5g"})
    assert r.status_code == 409 and "YOUTUBE_API_KEY" in r.get_json()["error"]
    assert a.get("/api/media/status").get_json()["youtube_api_configured"] is False


# ---------------------------------------------------------------- NPTEL site
COURSE_HTML = ('<html><button class="cvid" data-yt="ohmyMEwfp5g" aria-label="Play lecture: L1-Introduction"></button>'
               '<a class="lec" href="/courses/101101001/lesson/1"><span>Lecture 1</span></a></html>')
LESSON_HTML = ('<html><a href="https://media.example.org/content/mp4/mod01lec01.mp4">Download</a>'
               '<astro-island props="{&quot;notes&quot;:[0,{&quot;srt&quot;:[0,false]}]}"></astro-island></html>')


class FakeFetcher:
    def __init__(self, pages, allowed=True):
        self.pages, self._allowed, self.got = pages, allowed, []

    def allowed(self, url):
        return self._allowed

    def get(self, url):
        from backend.utils.http_fetch import FetchError
        self.got.append(url)
        if url not in self.pages:
            raise FetchError(url, "HTTP 404")
        return self.pages[url]


def _set_url(db_path, cid, url):
    c = connect(db_path)
    c.execute("UPDATE nptel_courses SET url = ? WHERE id = ?", (url, cid))
    c.commit()
    c.close()


def test_find_on_nptel(env, db_path):
    a, n1 = env["admin"], env["n1"]
    assert a.post(f"/api/media/courses/{n1}/find-on-nptel").status_code == 400        # no nptel.ac.in link
    url = "https://nptel.ac.in/courses/101101001"
    _set_url(db_path, n1, url)
    env["models"]["fetcher"] = FakeFetcher({url: COURSE_HTML,
                                            "https://nptel.ac.in/courses/101101001/lesson/1": LESSON_HTML})
    r = a.post(f"/api/media/courses/{n1}/find-on-nptel")
    assert r.status_code == 201, r.get_json()
    it = r.get_json()["item"]
    assert it["source"] == "nptel_site" and it["kind"] == "video" and it["source_url"].endswith("mod01lec01.mp4")
    assert it["title"] == "L1-Introduction" and it["youtube_video_id"] == "ohmyMEwfp5g"
    assert a.post(f"/api/media/courses/{n1}/find-on-nptel").status_code == 409


def test_find_on_nptel_refusals(env, db_path):
    a, n1 = env["admin"], env["n1"]
    url = "https://nptel.ac.in/courses/101101001"
    _set_url(db_path, n1, url)
    env["models"]["fetcher"] = FakeFetcher({})
    assert a.post(f"/api/media/courses/{n1}/find-on-nptel").status_code == 502          # page unreachable
    env["models"]["fetcher"] = FakeFetcher({url: "<html>new layout</html>"})
    r = a.post(f"/api/media/courses/{n1}/find-on-nptel")
    assert r.status_code in (404, 502)                                                   # nothing invented
    env["models"]["fetcher"] = FakeFetcher({url: COURSE_HTML, "https://nptel.ac.in/courses/101101001/lesson/1": LESSON_HTML},
                                           allowed=False)
    assert a.post(f"/api/media/courses/{n1}/find-on-nptel").status_code == 409          # robots.txt says no
    c = connect(db_path)
    assert c.execute("SELECT COUNT(*) FROM course_media").fetchone()[0] == 0
    c.close()


# ---------------------------------------------------------------- recommendations
def _match_and_run(env, who="f1"):
    assert env["f1"].post("/api/alignment/run", {"version_id": env["v201"]}).status_code == 201
    r = env[who].post(f"/api/students/{env['s1']}/recommendations/run") if who != "stu1" else \
        env["stu1"].post("/api/student/me/recommendations/run")
    assert r.status_code == 201, r.get_json()
    return r.get_json()


def test_recommendations_without_media_are_unchanged(env):
    d = _match_and_run(env)
    items = d["recommended"] + d["other_candidates"]
    assert d["run"]["multimodal"]["courses_with_media"] == 0 and d["run"]["multimodal"]["weight"] == 0.15
    for it in items:
        assert "multimodal" not in it["factors"] and "multimodal" not in it["contributions"]
        assert weighted_score(it["factors"], d["run"]["weights"])["score"] == pytest.approx(it["score"], abs=1e-6)
        keys = [m["key"] for m in it["modalities"]]
        assert keys == ["text", "speech", "visual", "history", "records", "faculty"]
        by = {m["key"]: m for m in it["modalities"]}
        assert by["speech"]["status"] == "no_data" and by["visual"]["status"] == "no_data"
        assert by["history"]["status"] == "no_data"          # fixture: one dated assessment per topic


def test_video_evidence_changes_ranking_and_is_explained(env):
    a = env["admin"]
    env["models"]["vision"] = FakeVision("heaps and priority queues diagram")
    before = _match_and_run(env)
    old = {i["nptel_course_id"]: i["score"] for i in before["recommended"] + before["other_candidates"]}
    # n1 (data structures) gets an analysed transcript and picture about the student's weak topics
    mid = upload(a, env["n1"], b"Welcome. We study stacks and queues, then heaps and priority queues.", "t.txt", "transcript").get_json()["id"]
    assert a.post(f"/api/media/{mid}/analyse").get_json()["item"]["status"] == "analysed"
    pid = upload(a, env["n1"], png_bytes(), "slide.png", "image").get_json()["id"]
    assert a.post(f"/api/media/{pid}/analyse").get_json()["item"]["status"] == "analysed"
    d = env["f1"].post(f"/api/students/{env['s1']}/recommendations/run").get_json()
    items = {i["nptel_course_id"]: i for i in d["recommended"] + d["other_candidates"]}
    assert d["run"]["multimodal"]["courses_with_media"] == 1
    it = items[env["n1"]]
    assert "multimodal" in it["factors"] and 0 <= it["factors"]["multimodal"] <= 1
    assert it["multimodal"]["used"] and it["multimodal"]["speech_used"] and it["multimodal"]["visual_used"]
    w = {**d["run"]["weights"], "multimodal": d["run"]["multimodal"]["weight"]}
    assert weighted_score(it["factors"], w)["score"] == pytest.approx(it["score"], abs=1e-6)
    by = {m["key"]: m for m in it["modalities"]}
    assert by["speech"]["status"] == "used" and by["speech"]["moment"]["text"]
    assert by["visual"]["status"] == "used" and "rough" in by["visual"]["summary"]
    # courses without media keep exactly their old score
    for cid, s in old.items():
        if cid != env["n1"] and cid in items:
            assert items[cid]["score"] == pytest.approx(s, abs=1e-6)
    # the explanation names the video factor in the breakdown
    x = env["f1"].get(f"/api/recommendations/{it['id']}/explanation").get_json()
    assert any(b["factor"] == "multimodal" for b in x["explanation"]["breakdown"])
    assert any("introduction video was analysed" in s for s in x["explanation"]["sentences"])
    assert [m["key"] for m in x["modalities"]][:3] == ["text", "speech", "visual"]


def test_student_sees_modalities_and_falling_trend(env, db_path):
    # three dated assessments in the first gap topic, falling over time
    c = connect(db_path)
    gap_topic = env["topics"][3]           # fixture score 3/10 on 2026-02-15
    for d_, s in [("2026-01-10", 8), ("2026-01-30", 6)]:
        c.execute("INSERT INTO topic_evidence (student_id, topic_id, assessment_name, score, max_score, assessed_on, source) "
                  "VALUES (?, ?, ?, ?, 10, ?, 'manual')", (env["s1"], gap_topic, f"Quiz {d_}", s, d_))
    c.commit()
    c.close()
    d = _match_and_run(env, who="stu1")
    trends = d["run"]["multimodal"]["trends"]
    assert str(gap_topic) in trends and trends[str(gap_topic)]["direction"] == "falling"
    any_hist = [m for it in d["recommended"] for m in it["modalities"] if m["key"] == "history" and m["status"] == "used"]
    assert any_hist and "falling" in any_hist[0]["summary"]
    gap = next(g for g in d["run"]["gaps"] if g["topic_id"] == gap_topic)
    assert gap["boost"] > 0


def test_recommendations_survive_missing_models(env):
    a = env["admin"]
    mid = upload(a, env["n1"], b"Stacks and queues, heaps and priority queues.", "t.txt", "transcript").get_json()["id"]
    a.post(f"/api/media/{mid}/analyse")
    env["models"]["vision"] = MissingVision()
    from backend.tests.conftest import UnavailableEmbedder
    # matching needs the text model, so it runs first; then the text model "goes missing"
    assert env["f1"].post("/api/alignment/run", {"version_id": env["v201"]}).status_code == 201
    env["app"].config["EMBEDDER"] = UnavailableEmbedder()
    r = env["f1"].post(f"/api/students/{env['s1']}/recommendations/run")
    assert r.status_code == 201
    d = r.get_json()
    assert any("text model is not available" in n for n in d["run"]["multimodal"]["notes"])
    it = next(i for i in d["recommended"] + d["other_candidates"] if i["nptel_course_id"] == env["n1"])
    assert "multimodal" not in it["factors"] and "video_not_used" in {f["code"] for f in it["flags"]}


def test_media_rows_removed_with_course(env, db_path):
    a = env["admin"]
    mid = upload(a, env["n2"], b"Graphs.", "t.txt", "transcript").get_json()["id"]
    a.post(f"/api/media/{mid}/analyse")
    c = connect(db_path)
    c.execute("DELETE FROM nptel_courses WHERE id = ?", (env["n2"],))
    c.commit()
    assert c.execute("SELECT COUNT(*) FROM course_media").fetchone()[0] == 0
    assert c.execute("SELECT COUNT(*) FROM media_segments").fetchone()[0] == 0
    c.close()


def test_service_validation_helpers():
    assert media_service.parse_youtube_id("https://www.youtube.com/watch?v=ohmyMEwfp5g&t=4") == "ohmyMEwfp5g"
    assert media_service.parse_youtube_id("https://youtu.be/ohmyMEwfp5g") == "ohmyMEwfp5g"
    assert media_service.parse_youtube_id("https://www.youtube.com/embed/ohmyMEwfp5g") == "ohmyMEwfp5g"
    with pytest.raises(Exception):
        media_service.parse_youtube_id("javascript:alert(1)")
    with pytest.raises(Exception):
        media_service.resolve_stored(media_service.Path("/tmp/x"), "../../etc/passwd")



# NPTEL course whose introduction is published only on YouTube (no MP4), as on nptel.ac.in/courses/106105218.
YT_ONLY_COURSE_HTML = ('<html><button class="cvid" type="button" data-yt="w9BSk8MGOGM" '
                       'aria-label="Play course introduction video"></button>'
                       '<a class="lec" href="/courses/101101001/lesson/1"><span>Lecture 1</span></a></html>')
YT_ONLY_LESSON_HTML = '<html><astro-island props="{&quot;youtubeId&quot;:[0,&quot;ilHPCbkZLV4&quot;]}"></astro-island></html>'


def test_find_on_nptel_youtube_only_links_details(env, db_path):
    a, n1 = env["admin"], env["n1"]
    url = "https://nptel.ac.in/courses/101101001"
    _set_url(db_path, n1, url)
    env["models"]["fetcher"] = FakeFetcher({url: YT_ONLY_COURSE_HTML,
                                            "https://nptel.ac.in/courses/101101001/lesson/1": YT_ONLY_LESSON_HTML})
    calls = []
    env["models"]["opener"] = _yt_opener(calls)
    r = a.post(f"/api/media/courses/{n1}/find-on-nptel")
    assert r.status_code == 201, r.get_json()
    it = r.get_json()["item"]
    # the course page's own intro video, not lecture 1
    assert it["kind"] == "youtube" and it["source"] == "youtube_api" and it["youtube_video_id"] == "w9BSk8MGOGM"
    assert it["title"] == "Graphs and traversals: introduction"
    assert "id=w9BSk8MGOGM" in calls[0]
    assert a.post(f"/api/media/courses/{n1}/find-on-nptel").status_code == 409          # already linked
    c = connect(db_path)
    log = c.execute("SELECT details_json FROM activity_log WHERE action = 'media_youtube_linked'").fetchone()
    assert log and url in log[0]
    c.close()
    # the linked details can be analysed like any YouTube item
    r = a.post(f"/api/media/{it['id']}/analyse")
    assert r.status_code in (200, 201), r.get_json()


def test_find_on_nptel_youtube_only_without_key(db_path, world):
    c = connect(db_path)
    world.build(c, SPW)
    n1 = c.execute("SELECT id FROM nptel_courses LIMIT 1").fetchone()[0]
    c.execute("UPDATE nptel_courses SET url = 'https://nptel.ac.in/courses/101101001' WHERE id = ?", (n1,))
    c.commit()
    c.close()
    fetcher = FakeFetcher({"https://nptel.ac.in/courses/101101001": YT_ONLY_COURSE_HTML,
                           "https://nptel.ac.in/courses/101101001/lesson/1": YT_ONLY_LESSON_HTML})
    app = make_app(db_path, EMBEDDER=FakeEmbedder(), YOUTUBE_API_KEY="", MEDIA_FETCHER_FACTORY=lambda: fetcher)
    a = Api(sign_in(app, "fx_admin", SPW))
    r = a.post(f"/api/media/courses/{n1}/find-on-nptel")
    assert r.status_code == 409 and "YOUTUBE_API_KEY" in r.get_json()["error"]
    c = connect(db_path)
    assert c.execute("SELECT COUNT(*) FROM course_media").fetchone()[0] == 0
    c.close()


def test_find_on_nptel_no_video_at_all(env, db_path):
    a, n1 = env["admin"], env["n1"]
    url = "https://nptel.ac.in/courses/101101001"
    _set_url(db_path, n1, url)
    env["models"]["fetcher"] = FakeFetcher({url: '<a class="lec" href="/courses/101101001/lesson/1"><span>L1</span></a>',
                                            "https://nptel.ac.in/courses/101101001/lesson/1": "<html>nothing</html>"})
    r = a.post(f"/api/media/courses/{n1}/find-on-nptel")
    assert r.status_code in (404, 502)                                                   # nothing invented
