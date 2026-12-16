"""데모 편의 기능: 앵커(증명) 사진 바꾸기, 임베딩 계산.

원본 레포에서는 파일을 직접 옮기고 터미널에서 compute_embeddings 를 실행하던 일이다.
검출·인식·매칭·출결 기록은 원본 코드(engines/, services/attendance.py 등)를 그대로 쓴다.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from PIL import Image
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import Settings
from ..face_engine import FaceEngine
from ..models import Lecture, Student
from ..scripts.compute_embeddings import compute_all
from ..scripts.seed_usaint import STUDENTS, face_pattern
from . import storage, usaint

_NOISE_SEED = {sid: s for sid, _, s in STUDENTS}


class WeightsMissing(Exception):
    """모델 가중치 파일이 없을 때. 메시지 = 없는 파일 이름들."""


@dataclass(frozen=True)
class EmbeddingFailure:
    student_id: str
    name: str
    reason: str
    noise: bool  # 노이즈 사진이라 얼굴이 없는, 정상적인 실패


def demo_lecture_id(db: Session) -> int | None:
    """데모 회차 번호. 시드 초기화를 하지 않았거나 원본 레포의 DB(회차 여러 개)면 None."""
    ids = list(db.scalars(select(Lecture.lecture_id).limit(2)))
    return ids[0] if len(ids) == 1 else None


def is_noise_photo(settings: Settings, student: Student) -> bool:
    """증명사진이 시드 초기화가 만든 노이즈 그대로인지."""
    seed = _NOISE_SEED.get(student.student_id)
    if seed is None or not student.photo_path:
        return False
    try:
        return np.array_equal(storage.load_image(settings, student.photo_path), face_pattern(seed))
    except OSError:
        return False


def replace_anchor(db: Session, settings: Settings, student: Student, image: np.ndarray) -> None:
    """학생의 증명사진을 image 로 바꾼다. 이전 사진은 남기지 않는다. commit 은 호출자가 한다.

    이전 사진으로 만든 임베딩은 비운다. 새 임베딩은 다음 촬영 때 계산된다.
    """
    path = storage.abs_path(settings, student.photo_path or f"photos/students/{student.student_id}.png")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    Image.fromarray(image).save(tmp, format="PNG")
    tmp.replace(path)  # 저장이 끝난 뒤에 한 번에 교체
    usaint.set_student_embedding(db, student.student_id, None)


def _check_weights(engine: FaceEngine) -> None:
    if engine.name != "retinaface":
        return
    from ..engines.adaface.model import WEIGHT_PATH as ADAFACE
    from ..engines.detector import WEIGHT_PATH as RETINAFACE

    missing = [p.name for p in (RETINAFACE, ADAFACE) if not p.is_file()]
    if missing:
        raise WeightsMissing(", ".join(missing))


def compute_embeddings(
    db: Session, settings: Settings, engine: FaceEngine
) -> tuple[int, list[EmbeddingFailure]]:
    """원본의 compute_embeddings 명령과 같은 계산. (성공 수, 실패 목록). commit 은 호출자가 한다."""
    _check_weights(engine)
    students = {s.student_id: s for s in usaint.students_with_photo(db)}
    report = compute_all(db, settings, engine)
    failures = [
        EmbeddingFailure(
            student_id=sid,
            name=students[sid].name,
            reason=why,
            noise=why == "얼굴 0개 검출" and is_noise_photo(settings, students[sid]),
        )
        for sid, why in report.failed
    ]
    return report.ok, failures
