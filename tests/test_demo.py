"""데모 전용 기능: 시드 초기화, 앵커 사진 교체, 촬영할 때 임베딩 계산, 한 화면 구성 (더미 엔진, 임시 폴더).

더미 엔진은 노이즈 패턴도 얼굴로 본다. 노이즈에서 얼굴이 검출되지 않는 실제 동작은 NoFaceInNoise 로 흉내 낸다.
"""
from __future__ import annotations

import datetime as dt

import numpy as np
import pytest
from fastapi.testclient import TestClient

from backend.face_engine import DummyDetector, DummyEmbedder, FaceEngine, register_engine
from backend.factory import create_app
from backend.scripts.seed_usaint import PHOTO_SIZE, STUDENTS, seed

from .conftest import blank_png, classroom, face_array, make_settings, status_map, to_jpeg, to_png, upload

ME = "20231004"
MY_FACE = 50  # 시드 초기화의 노이즈(1~8)와 다른 '얼굴'


class NoFaceInNoise(DummyDetector):
    """노이즈 증명사진(200×200)에서는 얼굴을 찾지 못하는 검출기 (RetinaFace 와 같은 결과)."""

    def detect(self, photo):
        if photo.shape[:2] == (PHOTO_SIZE, PHOTO_SIZE):
            return np.zeros((0, 5), np.float32), np.zeros((0, 5, 2), np.float32)
        return super().detect(photo)


register_engine("demo_test", lambda: FaceEngine("demo_test", NoFaceInNoise(), DummyEmbedder()))


@pytest.fixture
def settings(tmp_path):
    return make_settings(tmp_path, face_engine="demo_test")


@pytest.fixture
def lecture_id(client) -> int:
    r = client.post("/demo/seed")
    assert r.status_code == 200
    return r.json()["lecture_id"]


def put_anchor(client, data: bytes, student_id=ME, filename="me.jpg"):
    return client.post("/demo/anchors", data={"student_id": student_id}, files={"photo": (filename, data, "image/jpeg")})


def test_before_seed(client):
    assert client.get("/demo").json() == {"lecture_id": None, "students": []}


def test_original_repo_db_needs_seed(client, data):
    """원본 레포의 DB(회차 여러 개)가 남아 있으면 시드 초기화를 먼저 하게 한다."""
    assert client.get("/demo").json()["lecture_id"] is None


def test_seed_makes_eight_noise_students_all_absent(client, lecture_id, settings):
    body = client.get("/demo").json()
    assert [s["student_id"] for s in body["students"]] == [sid for sid, _, _ in STUDENTS]
    assert not any(s["anchor"] for s in body["students"])
    assert status_map(client, lecture_id) == {sid: "absent" for sid, _, _ in STUDENTS}
    assert len(list(settings.student_photo_dir.glob("*.png"))) == 8
    assert client.get(f"/lectures/{lecture_id}").json()["date"] == dt.date.today().isoformat()


def test_full_demo_flow(client, lecture_id, settings):
    """앵커 교체 → 촬영(임베딩 → 검출·인식) → 그 학생만 출석 → 출결 초기화해도 앵커는 남음."""
    r = put_anchor(client, to_jpeg(face_array(MY_FACE)))
    assert r.json() == {"student_id": ME, "name": "최지우"}
    assert [s["student_id"] for s in client.get("/demo").json()["students"] if s["anchor"]] == [ME]
    assert len(list(settings.student_photo_dir.iterdir())) == 8  # 노이즈 사진·임시 파일이 남지 않음

    e = client.post("/demo/embeddings").json()
    assert (e["ok"], len(e["failed"])) == (1, 7)
    assert all(f["noise"] and f["reason"] == "얼굴 0개 검출" for f in e["failed"])

    photo = classroom(MY_FACE)
    p = upload(client, lecture_id, photo).json()
    assert (p["face_count"], p["matched_count"], p["status"]) == (1, 1, "present")
    assert p["summary"] == {"total": 8, "present": 1, "late": 0, "absent": 7}

    # 얼굴이 없는 사진을 다시 찍어도 출석 유지
    upload(client, lecture_id, blank_png())
    assert status_map(client, lecture_id)[ME] == "present"

    client.post(f"/lectures/{lecture_id}/reset")
    assert set(status_map(client, lecture_id).values()) == {"absent"}
    assert [s["student_id"] for s in client.get("/demo").json()["students"] if s["anchor"]] == [ME]
    assert upload(client, lecture_id, photo).json()["matched_count"] == 1  # 다시 올리지 않아도 인식


def test_unmatched_face_is_kept_for_the_shown_shot(client, lecture_id):
    """명단에 없는 얼굴은 크롭으로 남고, 박스 사진과 같은 촬영 시각으로 묶인다. 출석 판정은 그대로."""
    put_anchor(client, to_jpeg(face_array(MY_FACE)))
    client.post("/demo/embeddings")
    p = client.post(
        f"/lectures/{lecture_id}/photos",
        data={"start_shot": "true"},
        files={"photo": ("class.png", classroom(MY_FACE, MY_FACE + 1), "image/png")},
    ).json()
    assert (p["face_count"], p["matched_count"], p["unmatched_count"], p["status"]) == (2, 1, 1, "present")

    shot = client.get(f"/lectures/{lecture_id}/shots").json()["shots"][-1]
    unmatched = client.get(f"/lectures/{lecture_id}/unmatched").json()["shots"]
    assert [(s["taken_at"], len(s["faces"])) for s in unmatched] == [(shot["taken_at"], 1)]
    assert client.get(unmatched[0]["faces"][0]["url"]).status_code == 200


def test_new_anchor_clears_old_embedding(client, lecture_id):
    put_anchor(client, to_jpeg(face_array(MY_FACE)))
    client.post("/demo/embeddings")
    put_anchor(client, to_jpeg(face_array(MY_FACE + 1)))
    assert upload(client, lecture_id, classroom(MY_FACE)).json()["matched_count"] == 0


def test_seed_again_restores_noise_and_removes_shots(client, lecture_id, settings):
    put_anchor(client, to_jpeg(face_array(MY_FACE)))
    client.post("/demo/embeddings")
    upload(client, lecture_id, classroom(MY_FACE))
    assert client.get(f"/lectures/{lecture_id}/shots").json()["count"] == 1

    again = client.post("/demo/seed").json()["lecture_id"]
    assert not any(s["anchor"] for s in client.get("/demo").json()["students"])
    assert client.get(f"/lectures/{again}/shots").json()["count"] == 0
    assert set(status_map(client, again).values()) == {"absent"}


def test_anchor_without_face_is_reported_as_real_failure(client, lecture_id):
    """앵커 사진에서 얼굴을 못 찾으면 노이즈의 정상 실패와 구분해 알린다."""
    assert put_anchor(client, blank_png(), filename="blank.png").status_code == 200
    e = client.post("/demo/embeddings").json()
    assert e["ok"] == 0
    assert [(f["student_id"], f["reason"]) for f in e["failed"] if not f["noise"]] == [(ME, "얼굴 0개 검출")]


def test_anchor_rejects_bad_input(client, lecture_id, settings):
    path = settings.student_photo_dir / f"{ME}.png"
    before = path.read_bytes()
    assert put_anchor(client, to_png(face_array(1)), student_id="99999999").status_code == 404
    assert put_anchor(client, b"not an image").status_code == 400
    assert put_anchor(client, to_png(face_array(1)), filename="me.gif").status_code == 415
    assert path.read_bytes() == before  # 실패하면 기존 사진 유지


def test_missing_weights_message(tmp_path, monkeypatch):
    from backend.engines import detector

    monkeypatch.setattr(detector, "WEIGHT_PATH", tmp_path / "Resnet50_Final.pth")
    settings = make_settings(tmp_path, face_engine="retinaface")
    seed(settings)
    r = TestClient(create_app(settings)).post("/demo/embeddings")  # with 없이: 모델 미리 불러오기 안 함
    assert r.status_code == 503 and "Resnet50_Final.pth" in r.json()["detail"]


# ---------- 화면 ----------
def test_single_page(client):
    page = client.get("/app/")
    assert page.status_code == 200
    for script in ("api", "attendance", "tools", "camera"):
        assert f'src="js/{script}.js"' in page.text
        r = client.get(f"/app/js/{script}.js")
        assert r.status_code == 200 and r.headers["cache-control"] == "no-cache"
    # 편의성 칸이 메인 화면보다 앞(왼쪽)
    assert page.text.index('id="seedBtn"') < page.text.index('id="anchorBtn"') < page.text.index('id="embedMsg"') < page.text.index('id="shootBtn"')
    for old in ("course.html", "method.html", "camera.html", "attendance.html"):
        assert client.get(f"/app/{old}").status_code == 404


def test_anchor_success_message(client):
    assert "정상적으로 사진이 업로드 및 적용되었습니다." in client.get("/app/js/tools.js").text
