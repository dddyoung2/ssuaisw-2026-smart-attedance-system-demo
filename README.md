# 얼굴 인식 기반 출결 시스템 - 시연용 데모

> 2026-2 오픈소스기반기초설계 8팀 (김도영, 이승호, 이예찬)

내 얼굴 사진을 등록하고 웹캠으로 촬영해, **촬영 → 검출 → 인식 → 출결 반영**을 내 PC에서 바로 써 보는 데모입니다.
검출·인식 모델, 임계값, 출결 기록 코드는 [원본 저장소](https://github.com/dddyoung2/ssuaisw-2026-smart-attedance-system)와 같습니다.

## 원본과 다른 점

| | 원본 | 데모 |
|---|---|---|
| 화면 | 과목 목록 → 과목 홈 → 출결 방식 → 카메라 → 출결 현황 | 한 화면 |
| 시드 초기화 | 터미널 명령 | **[시드 초기화]** 버튼 |
| 앵커(증명) 사진 등록 | 파일 이름을 바꿔 폴더에 덮어쓰기 | 사진과 학생을 고르고 **[적용]** 버튼 |
| 임베딩 계산 | 터미널 명령 | **[촬영]** 을 누르면 자동 |
| 촬영 | 5분마다 자동 촬영, 출석·지각·결석 | 한 번 누르면 한 장, 출석·결석 |

## 준비물

Windows 11, Python 3.11 권장(3.10~3.12), Git, Chrome, 웹캠, 저장공간 2GB 이상

## 설치

### 1. 저장소 클론

```powershell
git clone https://github.com/dddyoung2/ssuaisw-2026-smart-attedance-system-demo.git
cd ssuaisw-2026-smart-attedance-system-demo
```

### 2. 가중치 다운로드

이 저장소의 [Releases](https://github.com/dddyoung2/ssuaisw-2026-smart-attedance-system-demo/releases/tag/weights-v1.0.0)에서 파일 2개를 받아 아래 폴더에 넣습니다. 로그인은 필요 없습니다.

| 역할 | 파일 (누르면 다운로드) | 크기 | 넣을 폴더 |
|---|---|---|---|
| 얼굴 검출 (RetinaFace) | [Resnet50_Final.pth](https://github.com/dddyoung2/ssuaisw-2026-smart-attedance-system-demo/releases/download/weights-v1.0.0/Resnet50_Final.pth) | 약 104MB | `src/backend/engines/retinaface/weight/` |
| 얼굴 인식 (AdaFace) | [adaface_weight.pt](https://github.com/dddyoung2/ssuaisw-2026-smart-attedance-system-demo/releases/download/weights-v1.0.0/adaface_weight.pt) | 약 249MB | `src/backend/engines/adaface/weight/` |

파일 이름은 바꾸지 않고 그대로 둡니다. 이름이 다르면 서버가 가중치를 찾지 못합니다.

### 3. 가상환경과 의존성 설치

```powershell
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
```

`activate`에서 스크립트를 실행할 수 없다는 오류가 나면 `Set-ExecutionPolicy -Scope Process RemoteSigned`를 입력한 뒤 다시 실행합니다.

### 4. 서버 실행

```powershell
python main.py
```

`얼굴 엔진 미리 불러오기 완료: retinaface`가 나오면 Chrome에서 http://127.0.0.1:8000/app/ 을 엽니다. 카메라 권한은 허용해 주세요.
서버를 끄려면 터미널에서 Ctrl + C를 누릅니다.

## 사용법

화면 왼쪽이 편의성 기능, 가운데가 메인 화면입니다.

1. **[시드 초기화]** 를 누릅니다. 학생 8명이 노이즈 사진으로 채워지고 모두 결석이 됩니다.
2. **앵커 사진 업로드**에서 내 얼굴 사진과 바꿀 학생을 고르고 **[적용]** 을 누릅니다.
   "정상적으로 사진이 업로드 및 적용되었습니다."가 나오면 그 학생의 노이즈 사진이 내 사진으로 바뀐 것입니다.
   - 얼굴이 한 명만 정면으로 나온 jpg·png 사진(10MB 이하)을 씁니다.
   - 휴대폰 원본처럼 큰 사진은 촬영할 때마다 10초 넘게 더 걸립니다. 얼굴 주변만 잘라서 올리면 빨라집니다.
3. 카메라에 얼굴이 보이는지 확인하고 **[촬영]** 을 누릅니다. 임베딩 계산, 얼굴 검출, 인식, 출결 반영이 차례로 진행됩니다.
4. 아래 **출결 현황**에서 내가 고른 학생이 출석으로 바뀌었는지 확인합니다.
   명단과 맞지 않은 얼굴은 맨 아래 **인식되지 않은 얼굴**에 모입니다. [촬영] 버튼 아래에는 처리가 끝난 시각이 나옵니다.

- 임베딩 결과는 `성공 1 / 실패 7`이 정상입니다. 노이즈 사진에는 얼굴이 없어 실패로 나옵니다.
- 다시 촬영해도 이미 출석인 학생은 출석으로 유지됩니다.
- 출석만 되돌리려면 촬영 후 오른쪽 위에 나타나는 **[출결 초기화]** 를 누릅니다. 앵커 사진은 남습니다.
- 앵커 사진까지 지우려면 **[시드 초기화]** 를 누릅니다.
- 카메라 위의 초록 박스는 검출 미리보기이며, 출결은 [촬영]으로 찍은 사진으로 따로 판정합니다.

## 문제 해결

| 증상 | 해결 방법 |
|---|---|
| "카메라를 연결할 수 없어요" | 브라우저의 카메라 권한을 허용하고, 카메라를 쓰는 다른 프로그램을 끈 뒤 새로고침합니다. |
| "백엔드 서버에 연결할 수 없어요" | 터미널에서 `python main.py`가 실행 중인지 확인합니다. |
| "얼굴 탐지 실패" 또는 "가중치 파일이 없어요" | 가중치 파일의 폴더와 이름을 확인합니다. (설치 2번) |
| "얼굴 0개 검출 → 앵커 사진 확인 필요" | 얼굴이 더 크고 선명한 사진으로 바꿉니다. |
| "얼굴 2개 검출 → 앵커 사진 확인 필요" | 얼굴이 한 명만 나온 사진으로 바꿉니다. |

## 개인정보

올린 앵커 사진과 얼굴에 박스를 친 촬영 사진은 내 PC의 `src/backend/data/`에만 저장되고 git에는 올라가지 않습니다.
다 쓴 뒤에는 [시드 초기화]를 누르면 모두 지워집니다.

## 테스트

```powershell
python -m pytest
```

## 출처

- RetinaFace 모델 코드·가중치: [biubug6/Pytorch_Retinaface](https://github.com/biubug6/Pytorch_Retinaface) (MIT), WIDER FACE로 학습
- AdaFace 모델 코드: [mk-minchul/AdaFace](https://github.com/mk-minchul/AdaFace) (MIT)
- AdaFace 가중치: [minchul/cvlface_adaface_ir101_webface12m](https://huggingface.co/minchul/cvlface_adaface_ir101_webface12m)을 CelebAMask-HQ로 파인튜닝. CelebAMask-HQ는 비상업적 연구용이며, 사용 시 AdaFace 논문(Kim et al., CVPR 2022) 인용과 학습 데이터 라이선스를 따라야 합니다.
