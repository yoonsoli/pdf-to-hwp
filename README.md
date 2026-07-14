<h1 align="center">pdf-to-hwp</h1>

<p align="center">
  <strong>PDF를 한컴오피스에서 편집 가능한 HWPX로 바꿔주는 Claude Code 스킬</strong><br/>
  AI로 만든 문서든, 스캔한 시험지든 — 한 마디면 한글 파일이 됩니다.
</p>

<p align="center">
  <a href="https://opensource.org/licenses/MIT"><img src="https://img.shields.io/badge/License-MIT-yellow.svg" alt="License: MIT"/></a>
  <a href="https://github.com/edwardkim/rhwp"><img src="https://img.shields.io/badge/Engine-rhwp-orange" alt="rhwp"/></a>
  <a href="https://claude.com/claude-code"><img src="https://img.shields.io/badge/Claude%20Code-Skill-5B3DF5" alt="Claude Code Skill"/></a>
  <img src="https://img.shields.io/badge/HWPX-%ED%8E%B8%EC%A7%91%20%EA%B0%80%EB%8A%A5-067A5E" alt="HWPX"/>
  <img src="https://img.shields.io/badge/macOS%20%C2%B7%20Linux%20%C2%B7%20Windows-%EC%A7%80%EC%9B%90-4A90D9" alt="macOS / Linux / Windows"/>
</p>

<p align="center">
  <img src="assets/flow.svg" alt="AI로 문서 생성 → pdf-to-hwp 스킬 → 편집 가능한 HWP" width="880"/>
</p>

**이런 워크플로가 됩니다** — Claude(아티팩트)에게 "과제 소개자료 만들어줘"라고 해서 PDF를 뽑고, 그 PDF를 이 스킬에 넘기면 **표는 실제 표로, 제목·색상·여백은 원본 그대로** 살아있는 `.hwpx`가 나옵니다. 한컴오피스가 필요한 제출용 문서를 AI로 처음부터 끝까지 만들 수 있습니다.

## ✨ 특징

|  | 기능 |
|---|---|
| 🔍 | **OCR 엔진 불필요** — Claude Vision이 페이지를 직접 읽고 구조·타이포그래피를 인식 |
| 📝 | **시험지 모드** — 문제 번호·지문·선택지 ①~⑤·공유 지문·〈보기〉 박스 (수능/모의고사/LEET 검증) |
| 📄 | **일반 문서 모드** — 보고서·공문·소개자료를 원본과 최대한 똑같게 재현 |
| 🎨 | **원본 측정 재현** — 글자 크기·색·굵기·들여쓰기·여백을 원본에서 측정해 그대로 적용 |
| 📊 | **편집 가능한 실제 표** — 셀 배경/글자색/병합(colspan)까지 원본 색감으로 |
| 🖼️ | **그래픽 임베드** — 배너·다이어그램은 원본 그대로 이미지로 |
| 📑 | **페이지 경계 유지** — 다페이지 문서도 원본과 같은 페이지 구성으로 |

<details>
<summary><b>내부 파이프라인 (자세히)</b></summary>

```mermaid
flowchart LR
    A["📄 PDF / 이미지<br/>MD / DOCX"] --> B["pdftoppm<br/>페이지 PNG + 텍스트 레이어"]
    B --> C["🧠 Claude Vision<br/>구조·스타일·여백 측정"]
    C --> D["ingest.json<br/>tables.json"]
    D --> E["rhwp<br/>build-from-ingest"]
    E --> F["후처리 4종<br/>이미지 임베드 · 표 삽입<br/>스타일 적용 · lineseg/여백 정정"]
    F --> G["📝 out.hwpx"]
    G --> H["rhwp export-pdf<br/>원본과 시각 비교 검증"]
```

후처리가 필요한 이유: rhwp v0.7.18 빌더는 이미지를 플레이스홀더로만 출력하고(#182), 문단 lineseg 캐시·기본 테두리·꼬리말 참조에 문제가 있어 `helpers/`의 파이썬 스크립트 4종이 HWPX를 직접 정정합니다. 상세는 [`skills/pdf-to-hwp/SKILL.md`](skills/pdf-to-hwp/SKILL.md) 참조.

</details>

## 📦 요구사항

- [Claude Code](https://claude.com/claude-code) — macOS · Linux · Windows (Windows는 [Git for Windows](https://git-scm.com/download/win) 권장 — Claude Code가 Bash 명령을 Git Bash로 실행)
- Python 3 — 모든 헬퍼가 Python이라 OS 무관하게 동작
- Rust 툴체인 · poppler(또는 PyMuPDF) · ImageMagick(또는 Pillow) → **셋업 스크립트가 전부 설치**
- [rhwp](https://github.com/edwardkim/rhwp) 소스 빌드 (`~/workspace/rhwp`, 최초 1회 약 3분)

## 🚀 설치

### 방법 1 — 전역 스킬

**macOS / Linux:**

```bash
git clone https://github.com/yoonsoli/pdf-to-hwp.git ~/.claude/skills/pdf-to-hwp-repo
ln -s ~/.claude/skills/pdf-to-hwp-repo/skills/pdf-to-hwp ~/.claude/skills/pdf-to-hwp
bash ~/.claude/skills/pdf-to-hwp-repo/install.sh   # 실행 환경 셋업 (1회)
```

**Windows (PowerShell):**

```powershell
git clone https://github.com/yoonsoli/pdf-to-hwp.git "$HOME\.claude\skills\pdf-to-hwp-repo"
New-Item -ItemType Junction -Path "$HOME\.claude\skills\pdf-to-hwp" -Target "$HOME\.claude\skills\pdf-to-hwp-repo\skills\pdf-to-hwp"
powershell -ExecutionPolicy Bypass -File "$HOME\.claude\skills\pdf-to-hwp-repo\install.ps1"   # 실행 환경 셋업 (1회)
```

### 방법 2 — Claude Code 플러그인

Claude Code 안에서:

```
/plugin marketplace add yoonsoli/pdf-to-hwp
/plugin install pdf-to-hwp@pdf-to-hwp
```

설치 후 실행 환경 셋업(1회): 플러그인 디렉토리의 `install.sh`(macOS/Linux) 또는 `install.ps1`(Windows)을 실행하거나, Claude에게 "pdf-to-hwp 환경 셋업해줘"라고 요청하세요.

## 💬 사용법

Claude Code에서 자연어로:

```
이 PDF를 HWP로 변환해줘: ./보고서.pdf
이 시험지 PDF를 한글 시험지로 만들어줘
방금 만든 소개자료 PDF 전체를 HWPX로 바꿔줘
```

의존성 점검: `python3 skills/pdf-to-hwp/helpers/check_deps.py` (Windows: `python`)

## 🗂 구성

```
skills/pdf-to-hwp/
├── SKILL.md                  # 변환 지침 — 모드 판별, #s:/#pb:/#tbl: 마커, 원본 재현 규칙 12조
└── helpers/                  # 전부 Python — macOS/Linux/Windows 공통
    ├── pdf_to_pngs.py        # PDF → 페이지 PNG (pdftoppm → PyMuPDF → magick 자동 선택)
    ├── crop_image.py         # bbox 이미지 자르기 (Pillow → magick 자동 선택)
    ├── check_deps.py         # 의존성 점검 (OS별 설치 힌트 출력)
    ├── extract_docx.py       # DOCX 입력 지원
    ├── embed_images.py       # <hp:pic> + BinData 직접 임베드 (rhwp #182 우회)
    ├── embed_tables.py       # 편집 가능한 <hp:tbl> 삽입 — 셀 색·병합·굵기 재현
    ├── apply_styles.py       # 스타일 마커 → HWPX charPr/paraPr (크기·색·정렬·들여쓰기)
    ├── postprocess_hwpx.py   # lineseg 제거·테두리 정정·페이지 여백(--margins)
    └── *.sh                  # 구버전 호환용 래퍼 (동명 .py로 위임)
```

## 🙏 크레딧 & 라이선스

- HWP 읽기/쓰기 엔진: [rhwp](https://github.com/edwardkim/rhwp) — "알(R), 모두의 한글" (MIT, [@edwardkim](https://github.com/edwardkim))
- 이 스킬은 rhwp 내장 `rhwp-exam-ingest` 스킬(시험지 전용)을 일반 문서·스타일·표 재현으로 확장한 것입니다.
- License: [MIT](LICENSE)
