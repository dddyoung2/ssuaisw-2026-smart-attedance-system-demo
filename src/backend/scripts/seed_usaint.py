"""데모용 usaint DB(usaint.db)를 처음 상태로 만든다.

화면의 [시드 초기화] 버튼(POST /demo/seed)이 이 함수를 부른다. 터미널에서도 실행할 수 있다.

    (저장소의 src 폴더에서, venv 활성화 후:  cd src)
    python -m backend.scripts.seed_usaint

실행할 때마다 새로 만드는 것 (DATA_DIR 아래, git 제외)
- usaint.db                  : 강의실 1 · 과목 1 · 학생 8(모두 수강) · 오늘 회차 1 · 전원 결석
- photos/students/<학번>.png : 노이즈 증명사진 8장. 실제 얼굴이 아닌 합성 패턴.
                               올려 둔 앵커 사진도 노이즈로 되돌린다(원본 레포와 다른 점).
- photos/lectures/           : 이전에 찍은 수업 사진은 모두 지운다.

임베딩은 여기서 계산하지 않는다. 촬영할 때 자동으로 계산한다(POST /demo/embeddings).
"""
from __future__ import annotations

import datetime as dt
import shutil
import sys

import numpy as np
from PIL import Image

from ..config import Settings, get_settings
from ..database import Base, make_engine, make_session_factory
from ..models import Attendance, Course, Enrollment, Lecture, Room, Student
from ..services.storage import LECTURE_PHOTO_ROOT

SEMESTER_START = dt.date(2026, 9, 1)  # 이 날짜가 있는 주가 1주차

ROOM = ("21305", "cam-21305")
COURSE = ("2150061301", "오픈소스기반기초설계")

# (학번, 이름, 패턴 시드)
STUDENTS = [
    ("20181818", "김도영", 1),
    ("20191919", "이예찬", 2),
    ("20202020", "이승호", 3),
    ("20231004", "최지우", 4),
    ("20231005", "정하준", 5),
    ("20231006", "강수아", 6),
    ("20231007", "조은우", 7),
    ("20231008", "윤지아", 8),
]

PHOTO_SIZE = 200


def face_pattern(seed: int, size: int = PHOTO_SIZE) -> np.ndarray:
    """시드별로 다른 '얼굴' 대용 패턴(부드러운 랜덤 무늬, RGB uint8)."""
    rng = np.random.default_rng(seed)
    small = rng.integers(0, 256, size=(32, 32, 3), dtype=np.uint8)
    return np.asarray(Image.fromarray(small).resize((size, size), Image.BICUBIC))


def week_of(day: dt.date) -> int:
    """날짜가 몇 주차인지. 학기 시작 전 날짜는 1주차로 본다."""
    monday = SEMESTER_START - dt.timedelta(days=SEMESTER_START.weekday())
    return max(1, (day - monday).days // 7 + 1)


def seed(settings: Settings, today: dt.date | None = None) -> dict:
    """DB 와 증명사진을 처음 상태로 되돌린다. 만든 개수와 회차 번호를 돌려준다."""
    today = today or dt.date.today()
    settings.ensure_dirs()

    db_engine = make_engine(settings.db_url)
    try:
        Base.metadata.drop_all(db_engine)
        Base.metadata.create_all(db_engine)
        with make_session_factory(db_engine)() as db:
            db.add(Room(room_no=ROOM[0], camera=ROOM[1]))
            db.add(Course(course_code=COURSE[0], course_name=COURSE[1]))
            db.add_all(
                Student(student_id=sid, name=name, photo_path=f"photos/students/{sid}.png")
                for sid, name, _ in STUDENTS
            )
            db.flush()
            db.add_all(Enrollment(course_code=COURSE[0], student_id=sid) for sid, _, _ in STUDENTS)
            lecture = Lecture(
                course_code=COURSE[0], room_no=ROOM[0], week=week_of(today), session_no=1, date=today
            )
            db.add(lecture)
            db.flush()
            # 촬영 전에도 출석부 8명이 보이도록 전원 결석으로 준비
            db.add_all(
                Attendance(lecture_id=lecture.lecture_id, student_id=sid) for sid, _, _ in STUDENTS
            )
            db.commit()
            lecture_id = lecture.lecture_id
    finally:
        db_engine.dispose()

    # 사진은 DB 를 확정한 뒤에 바꾼다 (DB 가 실패했는데 사진만 사라지는 일이 없게)
    photo_dir = settings.student_photo_dir
    photo_dir.mkdir(parents=True, exist_ok=True)
    for f in photo_dir.glob("*.png"):
        f.unlink()
    for sid, _, s in STUDENTS:
        Image.fromarray(face_pattern(s)).save(photo_dir / f"{sid}.png")
    shutil.rmtree(settings.data_dir / LECTURE_PHOTO_ROOT, ignore_errors=True)

    return {"rooms": 1, "courses": 1, "students": len(STUDENTS), "lectures": 1, "lecture_id": lecture_id}


def main() -> int:
    settings = get_settings()
    r = seed(settings)
    print(f"usaint DB: {settings.db_url}")
    print(f"강의실 {r['rooms']} · 과목 {r['courses']} · 학생 {r['students']} · 회차 {r['lectures']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
