"""seed_usaint / compute_embeddings 스크립트 테스트 (임시 폴더)."""
from __future__ import annotations

import datetime as dt

import numpy as np
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from backend.database import make_engine, make_session_factory
from backend.face_engine import DummyDetector, DummyEmbedder, FaceEmbedder, FaceEngine, create_face_engine, register_engine
from backend.factory import create_app
from backend.models import Attendance, Course, Enrollment, Lecture, Room, Student
from backend.scripts.compute_embeddings import compute_all
from backend.scripts.seed_usaint import face_pattern, seed

from .conftest import make_settings, to_png

TODAY = dt.date(2026, 11, 18)  # 수요일, 12주차


def _counts(settings):
    eng = make_engine(settings.db_url)
    try:
        with make_session_factory(eng)() as db:
            count = lambda m: db.scalar(select(func.count()).select_from(m))
            return tuple(count(m) for m in (Room, Course, Student, Enrollment, Lecture, Attendance))
    finally:
        eng.dispose()


def test_seed_creates_demo_usaint_db(tmp_path):
    settings = make_settings(tmp_path)
    result = seed(settings, today=TODAY)
    # 강의실 1 · 과목 1 · 학생 8 · 수강 8 · 회차 1 · 출석부 8
    assert _counts(settings) == (1, 1, 8, 8, 1, 8)
    eng = make_engine(settings.db_url)
    with make_session_factory(eng)() as db:
        lec = db.get(Lecture, result["lecture_id"])
        assert (lec.week, lec.session_no, lec.date) == (12, 1, TODAY)
        assert all(s.embedding is None for s in db.scalars(select(Student)))  # 임베딩은 촬영할 때
    eng.dispose()
    seed(settings, today=TODAY)
    assert _counts(settings) == (1, 1, 8, 8, 1, 8)  # 중복으로 쌓이지 않음


def test_compute_embeddings_uses_anchor_embedding(tmp_path):
    """학생 증명사진은 등록용 임베딩(embed_anchor)으로 계산한다. 출석 사진 쪽(embed)과 구분."""

    class AnchorMarked(FaceEmbedder):
        dim = 128

        def embed(self, face_image):
            return DummyEmbedder().embed(face_image)

        def embed_anchor(self, face_image):
            vec = np.zeros(128, np.float32)
            vec[5] = 1.0
            return vec

    register_engine("anchor_marked", lambda: FaceEngine("anchor_marked", DummyDetector(), AnchorMarked()))
    settings = make_settings(tmp_path, face_engine="anchor_marked")
    seed(settings, today=TODAY)
    eng = make_engine(settings.db_url)
    with make_session_factory(eng)() as db:
        report = compute_all(db, settings, create_face_engine("anchor_marked"))
        db.commit()
        assert (report.ok, report.failed) == (8, [])
        for s in db.scalars(select(Student)):
            got = np.frombuffer(s.embedding, np.float32)
            assert got[5] == 1.0 and np.count_nonzero(got) == 1
    eng.dispose()


def test_compute_embeddings_after_model_change(tmp_path):
    """FR 모델(임베딩 차원)이 바뀌면 compute_embeddings 로 다시 계산해야 매칭된다."""

    class Embedder64(FaceEmbedder):
        dim = 64

        def embed(self, face_image):
            return DummyEmbedder().embed(face_image)[:64]

    register_engine("dummy64", lambda: FaceEngine("dummy64", DummyDetector(), Embedder64()))
    settings = make_settings(tmp_path, face_engine="dummy64", max_upload_mb=5)
    lid_a = seed(settings, today=TODAY)["lecture_id"]

    # 128차원(이전 모델) 임베딩을 넣어 둔 상태 → 새 모델(64차원)에서는 비교 대상에서 빠짐
    eng = make_engine(settings.db_url)
    Session = make_session_factory(eng)
    with Session() as db:
        assert compute_all(db, settings, create_face_engine("dummy")).ok == 8
        db.commit()

    photo = to_png(np.hstack([face_pattern(s) for s in (3, 4, 5)]))
    with TestClient(create_app(settings)) as c:
        up = lambda: c.post(f"/lectures/{lid_a}/photos", files={"photo": ("a.png", photo, "image/png")}).json()
        assert up()["matched_count"] == 0

        with Session() as db:
            report = compute_all(db, settings, create_face_engine("dummy64"))
            db.commit()
        assert (report.ok, report.failed) == (8, [])
        assert up()["matched_count"] == 3

    # 증명사진이 없거나 얼굴이 1개가 아니면 NULL 로 바꾸고 실패 목록에 남김
    (settings.student_photo_dir / "20181818.png").unlink()
    from PIL import Image

    Image.fromarray(np.full((50, 50, 3), 9, np.uint8)).save(settings.student_photo_dir / "20191919.png")
    with Session() as db:
        report = compute_all(db, settings, create_face_engine("dummy64"))
        db.commit()
        assert sorted(sid for sid, _ in report.failed) == ["20181818", "20191919"]
        assert db.get(Student, "20181818").embedding is None
    eng.dispose()
