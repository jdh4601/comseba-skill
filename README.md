# comseba-skill

컴세바의 탐구보고서 작성과 학부모 안내 문자 작성을 위한 Codex·Claude Code 스킬 모음입니다.

| 스킬 | 하는 일 |
|---|---|
| `comseba-report` | 학생 맥락·교과·평가 안내에 맞는 보고서 작성, HWPX 제작, 독립 리뷰 에이전트 검수·보완·재검수 |
| `write-research-report-parent-message` | 보고서와 실제 활동 기록을 바탕으로 학부모 안내 문자 초안 작성 |

## 구성

```text
codex/skills/
  comseba-report/
  write-research-report-parent-message/
claude-code/skills/
  comseba-report/
  write-research-report-parent-message/
scripts/
  install.py
  sync_platforms.py
tests/
```

각 플랫폼의 스킬 폴더는 참조 문서·템플릿·변환 코드를 포함한 독립 배포본입니다. 보고서 스킬에 DOCX→HWPX 변환·누락 검증 코드가 포함되어 있으며 별도 로컬 스킬 설치 경로에 의존하지 않습니다. 학생의 실제 보고서·상담 기록은 저장소에 포함하지 않습니다.

## 설치

Python 3.10 이상이 필요합니다. GitHub 인증이 필요한 저장소라면 먼저 자신의 계정으로 인증합니다.

```bash
git clone https://github.com/jdh4601/comseba-skill.git
cd comseba-skill
```

Codex 사용자 스킬 경로에 두 스킬을 설치합니다.

```bash
python3 scripts/install.py --platform codex
```

Claude Code 사용자 스킬 경로에 두 스킬을 설치합니다.

```bash
python3 scripts/install.py --platform claude-code
```

기본 설치 경로는 Codex `~/.codex/skills/`, Claude Code `~/.claude/skills/`입니다. `--dest`로 다른 스킬 경로를 지정할 수 있습니다. 설치 후 새 채팅에서 스킬 인식을 확인합니다.

같은 이름의 스킬이 이미 있으면 설치를 중단합니다. 교체하려면 `--replace`를 붙입니다. 기존 폴더는 스킬 경로의 상위 폴더에 있는 `skill-backups/<시각>/`으로 먼저 옮겨 보관합니다.

```bash
python3 scripts/install.py --platform codex --replace
```

## 한글 파일 제작 환경

본문 작성과 문자 초안 작성에는 다음 의존성이 필요하지 않습니다. 새 HWPX 파일을 제작하려면 [Pandoc](https://pandoc.org/installing.html)과 Python 패키지를 설치합니다. 한글 프로그램은 빌드에는 필요 없지만 최종 시각 검수에는 한글 또는 호환 뷰어·렌더러가 필요합니다.

Codex 설치 예:

```bash
cd ~/.codex/skills/comseba-report
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

Claude Code는 위 경로를 `~/.claude/skills/comseba-report`로 바꿉니다. Windows는 `python3` 대신 해당 Python 실행 명령을, `.venv/bin/python` 대신 `.venv/Scripts/python.exe`를 사용합니다.

변환기에서 사용하는 패키지는 `python-hwpx==6.11.0`, `python-docx==1.2.0`입니다. 설치 시 스킬이 임의로 프로그램을 전역 설치하거나 에이전트의 권한 설정을 변경하지 않습니다.

## 사용 예

Codex:

```text
$comseba-report 첨부한 수행평가 안내문과 학생 기록에 맞춰 보고서를 작성하고 한글 파일로 만들어 줘.

$write-research-report-parent-message 완성한 보고서와 검수 결과를 바탕으로 학부모 문자 초안을 작성해 줘.
```

Claude Code:

```text
/comseba-report 첨부한 수행평가 안내문과 학생 기록에 맞춰 보고서를 작성하고 한글 파일로 만들어 줘.

/write-research-report-parent-message 완성한 보고서를 읽고 학부모 문자 초안을 작성해 줘.
```

학생의 이름·학년·과목·관심 분야·평가 안내·실제 활동 기록을 함께 주면 해당 정보를 반영합니다. 문자는 초안으로 제공하며 실제 발송은 별도 요청이 있을 때만 다룹니다.

## 보고서 최종 검수

보고서 완성본은 작성자와 별개의 리뷰 에이전트가 최초 안내문·양식과 실제 최종 파일을 대조합니다. 작성자가 문제를 고친 뒤 재검수합니다. Codex는 사용 가능한 하위 에이전트 기능을, Claude Code는 `Agent` 도구를 사용합니다. 사용할 수 없는 도구나 권한을 있다고 가정하지 않습니다.

- 원본 대문항·소문항·분량·제출 형식 충족
- 사실·출처·교과 분석·진로 연계·미실시 활동 여부
- 맞춤법·띄어쓰기·문장·용어 일관성
- HWPX 구조·본문 누락·실제 열림 확인
- 이미지·표의 위치·비율·판독성·캡션·출처
- 글자색·여백·문단 간격·쪽 나눔·외톨이 줄

기본 글자색은 검정입니다. 양식이나 사용자가 지정한 색은 우선합니다. 이미지는 이해에 도움이 될 때만 넣으며, 분석 결과가 없는데 결과 그래프를 만들지 않습니다. 여백·간격은 원본 기준을 우선하고 불필요한 공백을 줄입니다.

`검수보고.md`에는 실제 확인한 사항과 미확인 범위를 구분합니다. 독립 에이전트나 렌더러가 없으면 자체 검수를 수행하고 그 한계를 알립니다. 구조 검사만으로 시각 검수까지 완료했다고 하지 않습니다.

## 변환 범위

기본 변환기는 문단·글자 서식, 표, 인라인 이미지, 머리말·꼬리말과 쪽 번호를 다룹니다. 수식 개체, 각주·미주, 도형·텍스트 상자, 다단, 섹션별 서로 다른 용지는 자동 변환에서 지원하지 않습니다. 경고·누락은 해결하거나 한계로 알립니다. 기본 빌더는 보고서의 새 문서 제작용이며, 지정 HWPX 양식이 있으면 원본 양식 보존 방식을 우선합니다.

## 개발과 검증

공통 원본은 `codex/skills/`입니다. 변경 후 Claude Code 배포본을 생성합니다.

```bash
python3 scripts/sync_platforms.py
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m pytest -q
.venv/bin/python -m pytest -q claude-code/skills/comseba-report/tests
```

테스트에는 Pandoc이 필요합니다. 설치 충돌·백업 보존, 두 배포본의 독립 실행, 스킬 구조와 참조, 본문·표·그림·출처 변환 및 글자색을 확인합니다. 자동 테스트는 실제 학생 보고서의 독립 리뷰나 한글 시각 검수를 대신하지 않습니다.

출처: 기존 로컬 `comseba-report`, `write-research-report-parent-message` 스킬을 배포용으로 정리했으며, 기존 로컬 `docx-to-hwpx`의 변환·검증 코드 두 파일을 보고서 스킬에 함께 묶었습니다.
