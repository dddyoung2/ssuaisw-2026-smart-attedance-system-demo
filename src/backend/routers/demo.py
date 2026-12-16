"""데모 화면 전용 API: 화면 정보, 시드 초기화, 앵커 사진 바꾸기, 임베딩 계산.

촬영 사진 처리·출석부·출결 초기화는 원본과 같은 routers/lectures.py 를 쓴다.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from ..config import Settings
from ..database import get_db
from ..deps import get_engine, get_settings_dep
from ..face_engine import FaceEngine
from ..models import Student
from ..schemas import AnchorOut, DemoOut, DemoStudentOut, EmbeddingFailureOut, EmbeddingsOut, SeedOut
from ..scripts.seed_usaint import seed
from ..services import demo, storage, usaint

router = APIRouter(prefix="/demo", tags=["demo"])


@router.get("", response_model=DemoOut, summary="데모 회차 번호와 학생 8명 (시드 초기화 전이면 lecture_id = null)")
def get_demo(db: Session = Depends(get_db), settings: Settings = Depends(get_settings_dep)):
    lecture_id = demo.demo_lecture_id(db)
    if lecture_id is None:
        return DemoOut(lecture_id=None, students=[])
    return DemoOut(
        lecture_id=lecture_id,
        students=[
            DemoStudentOut(
                student_id=s.student_id, name=s.name, anchor=not demo.is_noise_photo(settings, s)
            )
            for s in usaint.students_with_photo(db)
        ],
    )


@router.post("/seed", response_model=SeedOut, summary="시드 초기화: 학생 8명 노이즈 사진 + 출결·수업 사진 삭제")
def reset_seed(settings: Settings = Depends(get_settings_dep)):
    return SeedOut(**seed(settings))


@router.post("/anchors", response_model=AnchorOut, summary="학생의 노이즈 사진을 올린 앵커 사진으로 교체")
def upload_anchor(
    student_id: str = Form(..., description="사진을 바꿀 학생의 학번"),
    photo: UploadFile = File(..., description="얼굴이 한 명만 나온 사진 (jpg/jpeg/png)"),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings_dep),
):
    student = db.get(Student, student_id)
    if student is None:
        raise HTTPException(404, f"학생 {student_id}를 찾을 수 없습니다.")
    image = storage.decode_image(storage.read_upload(photo, settings))
    demo.replace_anchor(db, settings, student, image)
    db.commit()
    return AnchorOut(student_id=student.student_id, name=student.name)


@router.post("/embeddings", response_model=EmbeddingsOut, summary="학생 8명의 증명사진 임베딩 계산 (촬영할 때 자동 호출)")
def compute_embeddings(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings_dep),
    engine: FaceEngine = Depends(get_engine),
):
    try:
        ok, failures = demo.compute_embeddings(db, settings, engine)
    except demo.WeightsMissing as e:
        raise HTTPException(503, f"가중치 파일이 없어요: {e}. README의 '가중치 다운로드'를 확인해 주세요.") from None
    db.commit()
    return EmbeddingsOut(
        engine=engine.name,
        dim=engine.dim,
        ok=ok,
        failed=[
            EmbeddingFailureOut(student_id=f.student_id, name=f.name, reason=f.reason, noise=f.noise)
            for f in failures
        ],
    )
