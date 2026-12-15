# 배포 안내 (공개 데모)

**외부 공개·배포는 소유자 승인 후에만 한다.** 유료 결제는 켜지 않는다.

## 이미지

`Dockerfile`은 공개 설정 이미지를 만든다. 고정 설정:
- `CSA_PUBLIC=1`
- 기본 모드 Recorded Demo
- 번들된 가상 예제만 받고 업로드는 꺼져 있다
- Ollama 없음

```powershell
docker build -t csa-demo .
docker run -p 8000:8000 -v csa-data:/data -e CSA_SESSION_SECRET=<임의의 긴 문자열> csa-demo
```

- `/data`에 SQLite DB와 생성 문서가 저장된다. 영속 볼륨을 붙여야 재시작 후에도 남는다.
- PDF 한글 글꼴은 이미지에 설치되는 Nanum Gothic(OFL)을 쓴다 (`CSA_FONT_PATH`).
- 이 이미지는 아직 빌드·실행해 보지 않았다. 개발 PC에 Docker가 없다.

## Cloud 모드 켜기 (소유자 작업)

1. AI Studio의 rate-limit 페이지에서 무료 등급 한도(RPM, TPM, RPD)를 확인한다.
2. `config/llm_quota.json`의 해당 모델에 한도를 입력하고 `verified_by_owner: true`로 바꾼다.
3. 플랫폼 secret으로 `GEMINI_API_KEY`를 넣고, 환경변수 `CSA_ALLOW_CLOUD=1`을 설정한다.
4. 가상 예제 최대 2건(S01, S04)으로 Cloud 실행 → 승인 → 등록 → 문서 생성을 확인한다.

한도를 확인하기 전에는 Cloud 호출이 차단된다(fail closed). 한도가 소진되면 사용자는 Recorded Demo(S01)를 쓴다.

## 호스팅 권장 (무료, 현재 구조 유지)

현재 구조에서 필요한 것:
- 단일 프로세스 FastAPI
- SQLite 파일 DB
- 로컬 디스크에 생성 문서 저장
- 백그라운드 스레드

| 후보 | 영속 데이터 | 코드 변경 | 비고 |
|---|---|---|---|
| **Oracle Cloud Always Free VM** (권장) | 블록 볼륨: 있음 | 없음 (Docker 그대로) | 가입에 카드 확인이 필요할 수 있다. VM 관리(방화벽, HTTPS)는 소유자가 한다 |
| Hugging Face Spaces (Docker, 무료 CPU) | 없음 (재시작 시 초기화) | 없음 | 가장 간단하다. 데모 DB는 시작 시 가상 시드로 다시 만들어지므로 시연에는 지장 없다. 등록 기록이 남지 않는다 |
| Render / Fly.io / Railway 무료 등급 | 영속 디스크는 유료 등급 | 없음 | 무료 등급에는 영속 디스크가 없다 |

- 무료 등급 조건은 자주 바뀐다. 가입 전에 각 서비스의 현재 조건을 소유자가 확인해야 한다. 이 표는 이번 작업에서 다시 확인하지 않았다.
- 영속 데이터가 필요한데 VM을 쓰지 않으려면 다음 변경이 필요하다. **아직 구현하지 않았다. 구현 전 승인이 필요하다.**
  - SQLite → 무료 호스팅 PostgreSQL(SQLAlchemy URL 변경, 드라이버 1개 추가)
  - 생성 문서 → DB BLOB 또는 객체 저장소
