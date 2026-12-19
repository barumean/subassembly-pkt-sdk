# Subassembly PKT 통합 SDK 개발 명세서

| 항목 | 내용 |
|---|---|
| 문서 버전 | 1.0 (개발 기준안) |
| 작성일 | 2026-12-19 |
| 프로젝트 | Autodesk Civil 3D Subassembly PKT SDK |
| 개발 목표 | 기존 PKT 읽기·수정·검증 및 신규 PKT 생성 |
| 적용 환경 | Python SDK + Windows Civil 3D C# 어댑터 |
| 상태 | 개발 설계 완료 전 검토용 기준안. Autodesk 실행 검증 미완료 |

> 본 문서는 공식 Autodesk 파일 포맷 표준이 아니다. 제공 규격서와 저장소에서 관찰된 구조를 통합하고, 개발자가 구현해야 할 계약과 합격 기준을 정의한다. 아래 제안된 모듈, API, 오류 코드, 우선순위 및 허용오차는 기존 구현 사실이 아닌 신규 개발 결정이다. Autodesk 실행 호환성은 반드시 별도의 시험을 통해 확정한다.

## 1. 목적 및 성공 조건

Civil 3D의 Subassembly Composer(이하 SAC)에서 작성하는 PKT를 외부 프로그램으로 읽고 수정하며, 설계 조건으로부터 새로운 횡단구성요소를 생성하는 독립 SDK를 구축한다. SAC UI 자동 클릭이나 Autodesk 설치 환경에서의 비공개 DLL 직접 호출을 핵심 생성 방식으로 삼지 않는다.

### 1.1 주요 사용 사례

| ID | 사용 사례 | 입력 | 출력 |
|---|---|---|---|
| UC-01 | 기존 PKT 구조 분석 | PKT | 구성 파일, 매개변수, 활동, 실행 순서, 참조 및 경고 |
| UC-02 | 기본값 변경 | PKT + 변경 목록 | 수정 PKT 및 변경 이력 |
| UC-03 | 형상·로직 변경 | PKT + 활동/분기 수정 명령 | 검증된 수정 PKT |
| UC-04 | 신규 횡단면 생성 | 설계 매개변수 + 형상·실행 그래프 | XAML 참조 PKT |
| UC-05 | 독립 미리보기 | 설계 모델 + 매개변수 + 시험용 지표면 | 좌표, 링크, 형상, 분기 이력 |
| UC-06 | Civil 3D 검증 | PKT + 시험 DWG + 대상 매핑 | 코리더·코드·좌표·면적·수량 검사 보고서 |
| UC-07 | AI 기반 제어 | 자연어에서 변환한 구조화 명령 | 변경 계획, 검증 결과, 사용자 승인 후 PKT |

### 1.2 범위 구분

- **MVP(필수)**: XAML 직접 참조 PKT 읽기, 무변경 왕복, 입력 기본값 편집, 기본 Point·Link·Shape 및 Sequence·FlowStep 생성, 패키지 검증, SAC/Civil 3D 실증.
- **확장(후속)**: Decision·Switch, 변수, Target, 원호/교차/오프셋/지표면 링크, 형상 미리보기, CLI/MCP, Civil 3D 자동 검사.
- **비범위**: SAC 완전 복제, 구형 DLL 역컴파일 및 재컴파일, 임의 XAML 실행, 전체 VB.NET 런타임, Autodesk의 비공개 Activity 구현 재현, 모든 Civil 3D 버전 지원 보장.
- GUI 및 제품 배포는 SDK 핵심 기능 검증 이후 추진한다.

### 1.3 핵심 품질 원칙

1. 정상 PKT를 열었다고 해서 해석을 완료한 것은 아니다.
2. XML이 정상이라고 해서 SAC/Civil 3D에서 정상 실행되는 것은 아니다.
3. 모르는 노드와 메타데이터는 삭제하지 않고 보존한다.
4. 실행 불가능한 기능이나 미검증 구문은 명시적인 실패/미지원 상태로 반환한다.
5. 기존 파일을 기본적으로 덮어쓰지 않는다. 편집 작업과 신규 생성을 구분한다.
6. AI는 설계 모델 및 허용된 API를 제어한다. 임의 XML·코드 실행을 승인 없이 수행하지 않는다.

## 2. 근거 자료 및 검증 수준

### 2.1 입력 자료

| ID | 자료 | 식별자 | 활용 범위 |
|---|---|---|---|
| REF-01 | Subassembly_PKT_기능별_상세규격서(1).md | v0.1, 2026-12-19 | 43개 PKT 관찰 규격, Activity 21종/463개, Point Positioning 9종 |
| REF-02 | civil3dfactory.zip | commit 71e142c | PktForge C# 패키징 및 형상 생성, Civil 3D 제어 |
| REF-03 | pktFragments.zip | commit 4983077 | 실무 PKT 샘플 20개, SHA256 기준 중복 제외 15개 |
| REF-04 | CoreWF.zip | commit bc3fc2f | WF Flowchart, FlowStep, Decision, Switch, Sequence 구조 |
| REF-05 | Autodesk 공식 문서(후속 확인 대상) | [Civil 3D Developer Guide](https://help.autodesk.com/view/CIV3D/2026/ENU/) | 대상 버전 API 및 패키지 동작 확인 |

REF-01의 43개 원본 PKT는 현재 작업공간에 제공되지 않았으므로 문서에 기록된 결과로 이용한다. REF-02 및 REF-03의 PKT 총 28개는 이전 분석에서 ZIP 무결성과 XML 파싱을 확인하였다. REF-01과 REF-02/03의 중복 여부는 원본 해시 비교 전 확정하지 않는다. PktForge 빌드와 실제 Autodesk 실행은 아직 확인되지 않았다.

### 2.2 근거 수준

| 등급 | 뜻 | 적용 |
|---|---|---|
| O | 관찰됨(샘플·코드) | Reader 및 문법 후보 |
| P | 제안된 구현 계약 | 신규 코드 구현 |
| T | 오프라인 시험 통과 | 구조 및 회귀 검증 |
| S | SAC 시험 통과 | 해당 버전 열기, 미리보기, 재저장 |
| C | Civil 3D 시험 통과 | 해당 버전 코리더 및 결과 검증 |

현재 Autodesk 동작에 관한 근거는 O이며, 새 SDK는 P 단계이다. T/S/C는 실제 테스트 결과와 환경을 기록한 뒤에만 부여한다.

### 2.3 참조 저장소 활용 정책

| 실제 경로 | 클래스/함수 | 활용 |
|---|---|---|
| civil3dfactory/tools/pkt-forge/Program.cs | PktWriter.WritePackage, BuildAtcXml, AddEntry, N, SanitizeIdentifier | 패키징 및 ATC 생성 참고. Python으로 재구성 |
| civil3dfactory/tools/pkt-forge/Channel.cs | ChannelWriter.Write, ChannelXaml.Build, PointXY, PointSlopeToSurface, AuxOnSurface, Link, Shape, Step, Decision, Member, Codes | 기본 Activity 생성 및 워크플로 패턴 |
| civil3dfactory/tools/pkt-forge/SlopeTop.cs | SlopeTopXaml.Build, PointAtOffsetTarget | Offset·Surface Target |
| civil3dfactory/examples/pkt/ | 8개 PKT, 2개 작업 JSON | 최신 XAML 참조 형식, 회귀 시험 |
| civil3dfactory/skills/civil3dfactory-pkt/SKILL.md | 생성→Assembly→Corridor 절차 | 통합 시험 절차 |
| civil3dfactory/nodes/create_assembly/CreateAssemblyNode.cs | ImportSac, AddSubassembly, UseEmbeddedProject | Civil 3D 어댑터 참고 |
| civil3dfactory/nodes/set_subassembly_params/ | 매개변수 변경 | 도면 내 매개변수 제어 |
| civil3dfactory/nodes/check_sac_paths/ | ImportSac, ReplaceSubassembly | 경로 복구/교체 |
| civil3dfactory/nodes/set_corridor_targets/; create_corridor/ | Target 매핑, Rebuild | 실행 검증 |
| pktFragments/pkt/Layer_2020_1.pkt | Layer, MarkPoint, Output, Target | 기능 패턴 관찰 |
| pktFragments/pkt/pipeOrCable_2020_1.pkt | Curve/보간/Shape | 곡선 패턴 관찰 |
| pktFragments/pkt/algoFillGrading_2020_1.pkt | 변수 및 조건 | 성토 분기 |
| pktFragments/subassemblies/_proCIVIL/ | KrajnicePolni 등 | 복합 그래프 및 Switch |
| CoreWF/src/UiPath.Workflow.Runtime/Statements/ | Flowchart.cs, FlowStep.cs, FlowDecision.cs, FlowSwitch.cs, Sequence.cs | 그래프 의미 및 제어 흐름 참고 |
| CoreWF/src/UiPath.Workflow/XamlIntegration/ActivityXamlServices.cs | ActivityXamlServices | XAML 로딩 모델 참고(런타임 의존성 제외) |

PktForge는 .NET 8 프로젝트이며 외부 Autodesk DLL을 직접 참조하지 않는다. 단, 생성된 XAML을 실행하는 Autodesk Activity 라이브러리는 별도 필요하다. CoreWF 자체는 Autodesk 형상 생성 Activity를 제공하지 않는다. 두 프로젝트 전체를 SDK 의존성으로 가져오지 않는다.

## 3. 시스템 아키텍처

```mermaid
flowchart TD
  U[Python API / CLI / AI] --> A[적용 계획 및 정책]
  A --> R[Reader]
  A --> G[Generator]
  R --> D[PKT Document + 원본 XML]
  G --> I[IR / Activity Registry]
  D <--> I
  A --> E[Editor]
  E --> D
  I --> V[Validator]
  D --> V
  V --> W[Writer]
  W --> P[PKT]
  I --> Q[Preview Engine: 후속]
  P --> C[Civil 3D Adapter: Windows C#]
  Q --> T[비교 보고서]
  C --> T
```

- **Document(원본 계층)**: ZIP 원본, 파일 목록, 각 멤버의 바이트, XML 트리, 해시, 버전 프로필을 유지한다.
- **IR(의미 계층)**: 매개변수·Target·Activity·실행/데이터 참조·표현식·원본 위치를 정규화한다.
- **Registry(작성 규칙)**: Activity 이름과 유형별 XML 인코딩 규칙, 참조/출력 모델 및 근거 수준을 제공한다.
- Reader/Editor/Writer는 오프라인에서 작동; Preview는 지원되는 부분집합만 계산한다.
- Civil 3D 어댑터는 Windows에서 별도 프로세스/플러그인으로 실행하며 파일화된 검사 요청 및 결과(JSON)로 통신한다.
- 신규 생성은 검증된 XAML 템플릿을 시작점으로 하되, 활동 수준에서 조립한다. 기존 파일은 원본을 수정하는 방식으로 처리한다.

### 3.1 권장 기술 구성(제안)

| 영역 | 기술 | 비고 |
|---|---|---|
| Core SDK | Python 3.11 이상 | 지원 버전은 CI에서 확정 |
| ZIP | zipfile, hashlib | 표준 라이브러리 |
| XML | lxml | 외부 엔티티·DTD·네트워크 금지 설정 필수 |
| Schema | JSON Schema Draft 2020-12 + jsonschema | JSON 계약 검증 |
| Test | pytest | 단위/회귀/통합 |
| CLI | argparse | 초기 의존성 최소화 |
| 수치/미리보기 | NumPy 및 필요 시 Shapely | 후속 단계, 구현 검토 후 추가 |
| Civil 3D Adapter | C#/.NET, 대상 Civil 3D API | 2025 우선 실증, 설치 버전에 맞춰 빌드 |
| AI 연동 | MCP(후속) | SDK 함수에 제한된 인터페이스 |

### 3.2 신규 저장소 디렉터리

```text
pkt-sdk/
  pyproject.toml
  README.md
  AGENTS.md
  LICENSE
  NOTICE
  src/pkt_sdk/
    api.py
    errors.py
    package/        # ZIP, manifests, profile, writer
    xml/            # namespace-aware parsing, patching
    model/          # IR, references, source maps
    registry/       # activity and profile loaders
    reader/
    editor/
    generator/
    validation/
    expression/
    preview/
    cli/
  schemas/          # IR, request, report JSON schemas
  profiles/         # version-specific packaging + type rules
  catalog/          # activity YAML/JSON, observed evidence
  templates/        # internally created and licensed fixtures only
  tests/
    unit/
    fixtures/       # redistributable synthetic PKT
    regression/
    security/
    integration/
  tools/civil3d-adapter/
  examples/
  docs/
    architecture.md
    compatibility.md
    decisions/
    evidence/
```

제3자 저장소 전체 및 라이선스 미확인 PKT는 프로젝트에 커밋하지 않고 별도 로컬 분석 폴더에서 사용한다.

## 4. PKT 패키지 및 호환성 규격

### 4.1 패키지 분류

| 모드 | 판정 조건 | 읽기 | 편집/생성 |
|---|---|---|---|
| xaml | ATC DotNetClass Assembly가 실제 XAML 멤버를 참조 | 지원 대상 | 초기 지원 대상(검증된 프로필만) |
| dll | ATC가 DLL 멤버를 실행 대상으로 참조 | 정적 읽기 | 실행 로직 편집 차단 |
| mixed | 복수 Tool/실행 참조가 서로 다름 | 구조 조회 | 초기 차단 |
| unknown | 참조 누락/해석 불가/버전 미지원 | 가능한 범위 조회 | 기본 차단 |

확장자 유무만으로 분류하지 않는다. DLL과 XAML이 함께 있더라도 실제 ATC 참조가 기준이다. DLL 모드에서 단순 카탈로그 편집까지 허용할지는 별도 검증하기 전 차단한다. DLL 제거 또는 ATC 참조 변경만으로 XAML 실행이 된다고 가정하지 않는다.

### 4.2 파일 구성

| 멤버 | 역할 | 기존 파일 | 신규 생성 |
|---|---|---|---|
| GUID.xaml | 실행 워크플로, 기본값, 속성, 디자이너 정보 | 보존 + 부분 변경 | 프로필의 템플릿과 규칙 |
| GUID.atc | 도구 정보, 실행 참조, 매개변수 기본값 | 보존 + 동기 변경 | XAML 참조 및 ID 구성 |
| GUID.cfg | 작성 버전 메타데이터 | 원본 보존 | 검증 프로필 기준 |
| GUID.cdmd | 코드 메타데이터 | 원본 보존 | 템플릿 유지 |
| GUID.emd | 열거형·정의 변수 메타데이터 | 원본 보존 | 템플릿 유지, 지원 유형만 생성 |
| GUID.pvd | 미리보기 설정 | 원본 보존 | 템플릿 유지 |
| [Content_Types].xml | 콘텐츠 정의 | 보존 및 멤버와 일치 확인 | 검증 프로필 기준 |
| DLL/PNG/CHM 등 | 실행·도움말·리소스 | 실행 금지, 바이트 보존 | MVP에서 생성하지 않음 |

관찰된 PktForge 생성 프로필: CFG 13.7.145.0 / ForVail, 공유 GUID 파일명, XAML과 Content_Types에 UTF-8 BOM, 나머지 텍스트 멤버에는 BOM 없음. 이것은 해당 코드의 출력 규칙이며 모든 PKT의 필수 규칙은 아니다.

### 4.3 프로필 설정

```json
{
  "profile_id": "sac-13.7-xaml-candidate",
  "cfg_version": "13.7.145.0",
  "package_mode": "xaml",
  "generation_enabled": false,
  "provenance": "civil3dfactory@71e142c",
  "members": ["xaml", "atc", "cfg", "cdmd", "emd", "pvd"],
  "bom_members": ["xaml", "[Content_Types].xml"],
  "evidence": "O",
  "verified_hosts": []
}
```

초기 프로필은 시험 전 생성 비활성화가 기본이다. 개발용 `experimental` 옵션과 격리 테스트 디렉터리에서만 시험 PKT를 만들 수 있다. S/C 단계 통과 보고서에 대상 제품·빌드·단위·파일 해시를 기록한 후 일반 생성에 활성화한다. 생성 프로필과 읽기 프로필은 별도로 관리한다.

### 4.4 생성·편집 시 ID 및 파일 정책

- 신규 생성: GUID 및 도구 ID를 할당하고 ATC Assembly와 XAML 참조의 일관성 검증.
- 기존 편집: 파일명 및 식별자 기본 유지. 별도 새 이름 복제는 명시적 옵션으로만 수행하고 관련 참조 갱신.
- `ActivityId`, `PointNumber`, `LinkNumber`, `ShapeNumber`, `x:Name`은 서로 다른 식별자 공간이다.
- 실제 XAML 이름 범위와 실행 흐름에 따른 정의 범위를 보존한다. 동일 Point 코드가 분기마다 정의되는 일을 전역 중복으로 오판하지 않는다.
- 패키지 경로·GUID·ATC 참조를 변경할 경우 변경 계획에 모든 영향 멤버 표시.

## 5. Reader / Editor / Writer 상세 계약

### 5.1 Reader (REQ-101~105)

| ID | 요구 사항 |
|---|---|
| REQ-101 | ZIP 개방 전에 파일 크기와 시그니처, 중앙 디렉터리의 유효성 확인 |
| REQ-102 | 모든 멤버의 원래 경로·순서·바이트·압축 정보와 SHA256 유지 |
| REQ-103 | ATC 실행 참조, XAML 루트/네임스페이스, CFG 정보를 추출해 프로필 판정 |
| REQ-104 | 매개변수, Target, Workflow를 의미 모델로 변환; 모르는 객체는 opaque 노드로 유지 |
| REQ-105 | 분석 실패 파일도 오류 위치와 해석 가능한 범위를 리포트; 정상으로 처리하지 않음 |

XAML 파싱 시 namespace prefix 문자열(예: asa1, asa2)이 아니라 URI와 로컬 이름을 기준으로 분류한다. 속성값의 QName 및 마크업 확장(예: x:TypeArguments, x:Null, x:Reference) 해석에는 원본 namespace scope를 사용한다. XML 속성/텍스트의 공백, 표현식, 불명 필드, BOM/인코딩 및 Designer 메타데이터를 함부로 정규화하지 않는다.

### 5.2 Editor (REQ-201~206)

- REQ-201: 입력 기본값 변경은 ATC와 XAML 기본 선언을 함께 확인하고 동일한 의미로 동기 수정한다. XAML 계산식인 기본값은 단순 수치 치환하지 않고 충돌 상태를 반환한다.
- REQ-202: 내부 이름을 기준으로 매개변수를 찾고 표시 이름은 별도 검색 힌트로 이용한다. 중복 표시 이름은 명시적 선택 필요.
- REQ-203: 변경 전/후 값, 영향 받는 참조, 멤버, 원본 해시를 포함한 patch plan을 먼저 생성한다.
- REQ-204: Activity 속성 변경은 Registry가 지원하는 속성 및 자료형으로 제한한다. 모르는 노드 편집은 기본 거부.
- REQ-205: 참조 이름 변경/삭제 시 데이터·그래프·표현식을 함께 분석한다. 모든 참조를 안전하게 갱신하지 못하면 거부한다.
- REQ-206: 한 세션 내 변경은 트랜잭션 단위로 검증 후 반영하고 실패 시 원본 상태 유지. 입력 해시가 달라졌다면 충돌 반환.

### 5.3 Writer (REQ-301~305)

| ID | 요구 사항 |
|---|---|
| REQ-301 | 무변경 출력은 원본 아카이브 바이트 그대로 복사 |
| REQ-302 | 수정 출력은 영향받지 않은 멤버의 압축 해제 바이트와 경로·순서 보존 |
| REQ-303 | XML 수정 최소화; 변경된 멤버의 의미 차이를 비교하고 허용하지 않은 변경 차단 |
| REQ-304 | 임시 파일에 먼저 기록, ZIP 및 XML 재읽기 검사, 검사 통과 시 원자적 이름 변경 |
| REQ-305 | 기본적으로 목적지 존재 시 실패; 원본 덮어쓰기 기본 금지. 명시적 승인+백업+해시 검증 필요 |

수정 후 ZIP 전체 바이너리 동일성을 보장하지 않는다. 무변경 파일에서만 전체 해시 동일을 요구한다. 수정 시 전체 ZIP의 시간/압축 바이트가 달라도 멤버 원본 보존과 의미 변경 범위가 합격 기준이다.

## 6. IR(중간 데이터 모델) 및 직렬화

IR은 SDK의 공개 데이터 계약이다. 전체 XML 대체 형식이 아니다. 읽기에서는 IR이 해석할 수 없는 부분도 원본 Document에 남아 있어야 한다. 신규 생성에서는 Registry가 지원하는 의미 모델만 허용한다.

### 6.1 상위 구조

| 필드 | 자료형 | 규칙 |
|---|---|---|
| schema_version | string | IR 호환성 버전, 초기 0.1 |
| profile_id | string/null | 패키지 프로필 |
| package_mode | enum | xaml/dll/mixed/unknown; 신규 모델은 xaml |
| name | string | 내부 이름(프로필 검증 대상) |
| units | enum | m/ft; 초기 생성 m만 허용 |
| parameters | array | 입력/출력/내부 구분 |
| targets | array | Surface/Offset/Elevation |
| nodes | array | 활동 및 제어 노드 |
| edges | array | control 또는 data |
| entry_node | string/null | 최상위 실행 시작 ID |
| source_map | object | IR ID → 원본 멤버와 XML 위치 |
| unsupported | array | 미지원 유형, 위치 및 사유 |
| metadata | object | 표시 이름·설명·코드·원본 보존 참조 |

### 6.2 매개변수와 Target

```json
{
  "id": "param.Width",
  "name": "Width",
  "display_name": "차도 폭",
  "direction": "input",
  "type": "double",
  "unit_kind": "length",
  "default": {"kind": "literal", "value": 3.5},
  "constraints": {"exclusive_min": 0},
  "description": "폭"
}
```

```json
{
  "id": "target.EG",
  "name": "EG_Surface",
  "kind": "surface",
  "required_for": ["node.daylight"],
  "preview": {"kind": "fixture", "fixture_id": "flat-ground-01"}
}
```

- type 후보: double, integer, boolean, string, slope, grade, enum. 지원 범위는 프로필에 따름.
- 방향: input/output/internal. 내부 고유 타입과 시스템 인수(Geometry·SubassemblyErrorCenter·SubassemblyRunMode)는 공개 사용자 파라미터와 분리.
- XAML 타입 예: InArgument(x:Double), OutArgument(asw:Slope), InArgument(asw:SurfaceTarget). ATC DataType 및 TypeInfo와 매핑.
- Side enum 및 slope/grade의 인코딩은 관찰 프로필로 관리한다. `TypeInfo=10`을 전역적 의미로 고정하지 않는다.
- 값: literal, expression, null, reference를 태그로 구분. 숫자처럼 보이는 문자열과 표현식을 혼동하지 않는다.
- Target 매핑은 PKT 내부 선언과 Civil 3D 실제 객체 연결을 구분한다. 미지정 Target에 임의 지표면을 적용하지 않는다.

### 6.3 노드, 실행 그래프, 데이터 참조

| 요소 | 구조 |
|---|---|
| Node | id, kind, activity, attrs, arguments, produces, source_ref |
| Control edge | from, to, kind=control, port(next/true/false/case/default/sequence) |
| Data edge | from(정의), to(사용), kind=data, symbol |
| Source map | member, locator, original_id, node_digest, namespace scope |
| Opaque node | 원본 위치, 확장 이름, 필요한 보존 정보, 미지원 사유 |

IR ID는 외부 XML의 ActivityId와 독립적이다. 이름 정정/재번호 부여 시에도 의미 모델의 고유 ID를 유지한다.

Flowchart는 시작 노드와 FlowStep.Next, FlowDecision.True/False, FlowSwitch의 Cases/Default 및 x:Reference를 사용해 실제 실행 연결을 재구성한다. XML 등장 순서를 전역 실행 순서로 취급하지 않는다. Sequence의 자식 실행 순서는 보존한다. 중첩 그래프에는 부모 scope를 기록한다. 분기마다 정의되는 Point는 합류 시 가용성 분석을 수행한다.

### 6.4 소형 모델 예시 — 폭 3.5 m, 경사 -2%

아래 샘플은 신규 계약을 설명하는 IR이며 실제 생성에 성공한 PKT가 아니다. Side는 검증된 프로필의 기본값을 사용한다.

```json
{
  "schema_version": "0.1",
  "profile_id": "sac-13.7-xaml-candidate",
  "package_mode": "xaml",
  "name": "RoadBasic",
  "units": "m",
  "parameters": [
    {"id":"param.Width","name":"Width","direction":"input","type":"double","unit_kind":"length","default":{"kind":"literal","value":3.5}},
    {"id":"param.Slope","name":"Slope","direction":"input","type":"double","unit_kind":"ratio","default":{"kind":"literal","value":-0.02}}
  ],
  "targets": [],
  "entry_node": "n1",
  "nodes": [
    {"id":"n1","kind":"activity","activity":"CreatePoint","attrs":{"point":"P1","positioning":"DeltaXAndDeltaY","from_point":null,"auto_link":false},"arguments":{"dx":{"kind":"literal","value":0},"dy":{"kind":"literal","value":0}},"produces":["P1"]},
    {"id":"n2","kind":"activity","activity":"CreatePoint","attrs":{"point":"P2","positioning":"DeltaXAndDeltaY","from_point":"P1","auto_link":false},"arguments":{"dx":{"kind":"expression","language":"vb","value":"Width"},"dy":{"kind":"expression","language":"vb","value":"Width * Slope"}},"produces":["P2"]},
    {"id":"n3","kind":"activity","activity":"CreateLink","attrs":{"link":"L1","start_point":"P1","end_point":"P2","codes":["Top","Pave"]},"arguments":{},"produces":["L1"]}
  ],
  "edges": [
    {"from":"n1","to":"n2","kind":"control","port":"next"},
    {"from":"n2","to":"n3","kind":"control","port":"next"},
    {"from":"n1","to":"n2","kind":"data","symbol":"P1"},
    {"from":"n1","to":"n3","kind":"data","symbol":"P1"},
    {"from":"n2","to":"n3","kind":"data","symbol":"P2"}
  ],
  "source_map": {},
  "unsupported": [],
  "metadata":{"description":"기본 차도 링크"}
}
```

기대 미리보기(우측·원점 기준 후보 모델): P1=(0,0), P2=(3.5,-0.07), L1 길이 약 3.500700 m. Autodesk 비교 전에는 독립 계산 후보값으로 취급한다. 좌측 방향의 부호는 실증 후 확정한다.

### 6.5 JSON Schema 구현 대상

- schema/IR: 상위 필수 항목, 각 Node subtype, 값 union, Edge port 조합을 검증한다.
- schema/patch: 변경 명령, 예상 원본 해시, 대상 ID, 새 값, 옵션 검증.
- schema/report: 오류 단계, 코드, 심각도, 위치, 기대/실제, 해시, 호스트 버전 필수화.
- 새로운 스키마 버전은 마이그레이션 규칙을 제공하며 이전 버전의 원본 XML을 손실 없이 유지한다.
- IR에 없는 XML 속성을 arbitrary passthrough로 생성하지 않는다. 기존 파일 원본 보존과 신규 생성 허용 사항을 분리한다.

## 7. Activity Registry 및 기능별 구현 명세

### 7.1 기계 판독 가능한 카탈로그

카탈로그는 문서상의 21종을 구조화한다. 관찰된 필드와 필수 필드를 구분하며 프로필/기능 유형별로 정의한다.

```yaml
activity: CreatePoint
namespace_uri: "clr-namespace:Autodesk.SubassemblyComposer.ActivityLibrary;assembly=Subassembly.ActivityLibrary"
variant: DeltaXAndDeltaY
profile: sac-13.7-xaml-candidate
evidence: O
status:
  read: planned
  generate: experimental
  runtime_certified: false
fields:
  point:
    xml_attribute: PointNumber
    type: string
    required_by_sdk: true
  from_point:
    xml_attribute: FromPoint
    type: nullable_point_ref
  dx:
    xml_argument_key: DeltaX1
    xaml_type: x:Double
    required_by_sdk: true
  dy:
    xml_argument_key: DeltaY1
    xaml_type: x:Double
    required_by_sdk: true
outputs:
  - kind: point
    name_from: point
  - kind: link
    condition: auto_link
    name_from: auto_link_name
evidence_sources:
  - "REF-01 §3.8, §4"
  - "REF-02 tools/pkt-forge/Channel.cs:PointXY"
```

`required_by_sdk`는 SDK 생성 계약의 필수 여부이지 Autodesk 스키마의 필수 여부를 뜻하지 않는다. 정식 필수 속성은 SAC 최소화 시험으로 확정하고 evidence 기록을 추가한다.

### 7.2 21개 명령 구현 매트릭스

우선순위 P1=기본 생성, P2=조건/Target 확장, P3=고급 형상. 모든 유형은 초기에 원본 보존 읽기 대상이며, 완전한 의미 해석은 각 우선순위에서 확장한다.

| Activity | 관찰 수 | 대표 입력/속성 후보 | 생성·변경 효과 | 단계 | 근거 |
|---|---:|---|---|---|---|
| CreatePoint | 278 | FromPoint, PointNumber, Positioning, Arguments, AutoLink | Point 및 선택적 Link | P1/P2 | REF-01 §3.8, REF-02 PointXY |
| CreateLink | 74 | StartPoint, EndPoint, LinkNumber, LinkCodes | Link | P1 | §3.6, ChannelXaml.Link |
| CreateShape | 27 | ShapeNumber, Links, ComponentNames, ShapeCodes | Shape | P1 | §3.9, ChannelXaml.Shape |
| CreateAuxPoint | 16 | FromPoint, PointNumber, Positioning | AP | P2 | §3.4, AuxOnSurface |
| CreateAuxLink | 2 | StartPoint, EndPoint, LinkNumber | AL | P2 | §3.3 |
| InternalVariableDefine | 9 | VariableName/Type 및 값 선언 | 내부 변수 정의 | P2 | §3.14 |
| SetVariableValue | 20 | VariableName, VariableValue | 변수 갱신 | P2 | §3.19 |
| SetOutputParameterValue | 2 | OutputParammeter, Value | 출력 매개변수 갱신 | P2 | §3.18 |
| CustomErrorReportActivity | 1 | 보고 메시지 및 조건 관련 속성 | 오류·메시지 보고 | P2 | §3.10 |
| SetMarkPointActivity | 1 | MarkName, PointNumber | MarkPoint 기록 | P2 | §3.17 |
| GetMarkPointActivity | 1 | MarkPoint 이름 및 Point | 외부 MarkPoint 읽기 | P2 | §3.13 |
| GetAuxMarkPointActivity | 1 | MarkPoint 이름 및 AuxPoint | 보조 MarkPoint 읽기 | P2 | §3.12 |
| LinkIntersection | 11 | CreationType, 교차 대상 인수 | 교차점 | P3 | §3.15 |
| AuxIntersection | 1 | CreationType, 교차 대상 인수 | 보조 교차점 | P3 | §3.1 |
| CreateCurve | 7 | CreationType, StartPoint, EndPoint 및 원호 인수 | Curve/Link | P3 | §3.5 |
| CreateAuxCurve | 1 | CreationType, StartPoint, EndPoint | 보조 Curve | P3 | §3.2 |
| CreateOffset | 1 | Links, OffsetDistance, OffsetNumber, Activities | 다중 Point/Link | P3 | §3.7 |
| FilletArcActivity | 2 | 링크 및 반경 관련 속성 | 접속 원호와 관련 형상 | P3 | §3.11 |
| RoundDayLightActivity | 1 | DayLightLink, Surface, RoundBy, RoundParameter | 라운딩 형상 및 점 | P3 | §3.16 |
| StripSurfaceActivity | 6 | Surface, Start/EndOffset, Target, Depth | 지표면 따라가는 Point/Link | P3 | §3.20 |
| StripSurfaceAuxActivity | 1 | Surface, Start/EndOffset, Target, Depth | 보조 지표면 형상 | P3 | §3.21 |

합계: 21종, 관찰 요소 463개. 각 Activity의 필수/선택 인수 및 실제 반환 객체는 상세 규격서 원문과 Autodesk 시험에 따라 세분화한다. `OutputParammeter`는 관찰된 XML 표기이며 임의 교정하지 않는다.

### 7.3 Point Positioning별 생성 규칙

| Positioning | 대표 XML Argument Key | 추가 의존성 | 단계 |
|---|---|---|---|
| DeltaXAndDeltaY | DeltaX1, DeltaY1 | 기준점 | P1 |
| SlopeAndDeltaX | Slope2, DeltaX2 | Grade/Target/편경사 정책 | P2 |
| SlopeToSurface | Slope3, SurfaceTarget3, ReverseSlopeDirection3, DeltaXForLayout3 | Surface 교차, layout/run 구분 | P2 |
| DeltaXOnSurface | DeltaX4, SurfaceTarget4, DeltaYForLayout4, OffsetTarget4 | Surface, 선택 Offset | P2 |
| SlopeAndDeltaY | Slope5, DeltaY5 | 0 경사, Target/편경사 | P2 |
| AngleAndDeltaX | Angle6, DeltaX6, AngleReferencePoint6, OffsetTarget6 | 각도 기준/Offset | P2 |
| AngleAndDeltaY | Angle7, DeltaY7, AngleReferencePoint7, ElevationTarget7 | 각도 기준/Elevation | P2 |
| AngleAndDistance | Angle8, Distance8, AngleReferencePoint8 | 각도 기준 | P2 |
| InterpolatePoint | DestPoint, InterpolateParam | 보간 대상/범위 | P2 |

CreateAuxPoint는 관찰된 별도 유형(DeltaXAndDeltaY, DeltaXOnSurface, SlopeAndDeltaY, SlopeToSurface)을 우선 지원한다. 각 유형의 전체 관찰 인수·자료형 목록은 REF-01 §4를 유지하며 실제 활성 인수와 잔류 인수를 구분하는 시험을 수행한다.

### 7.4 Workflow 생성 규칙

| 유형 | 생성 규칙 |
|---|---|
| Flowchart | 루트, Variables, StartNode, 노드 참조 목록 |
| FlowStep | Action 및 Next |
| Sequence | 순서가 있는 자식 활동 |
| FlowDecision | Boolean 조건, True/False, 각각 존재 여부 검증 |
| FlowSwitch | 타입 지정 Expression, Case key/Default, 중복 Case 금지 |
| x:Reference | 지정 scope 내 대상 x:Name 확인, 타입 정합성 유지 |

P1은 직선 실행 흐름만 생성한다. P2에서 DAG 분기 및 합류를 지원한다. Reader는 순환 그래프를 보존하되 MVP에서 실행/재구성하지 않는다. Preview에서 반복 실행이 추가되는 경우 실행 최대 단계 수와 중단 규칙을 반드시 설정한다.

### 7.5 복합 명령 주의사항

CreateOffset에는 Activities, ComponentNames, _offsetLinks, _offsetPoints와 같은 내부 구조가 관찰된다. 단일 OffsetDistance 속성만 변경해 내부 캐시가 재계산된다고 가정하지 않는다. 이 명령은 SAC 비교 시험 전까지 읽기·보존만 지원한다. 곡선, 교차점, SurfaceLink도 해당 프로필에서 생성·실행이 실증되기 전에는 인증되지 않은 상태로 둔다.

## 8. 공개 API / CLI 및 오류 계약

### 8.1 Python API(목표 계약, 구현 전)

```python
from pkt_sdk import open_pkt, inspect, plan_patch, apply_patch, validate, export, generate

doc = open_pkt("input.pkt", mode="readonly")
report = inspect(doc)
plan = plan_patch(doc, [
    {"op": "set_parameter", "name": "Width",
     "value": {"kind": "literal", "value": 4.0}}
], expected_sha256=doc.sha256)

edited = apply_patch(doc, plan)
result = validate(edited, level="structural")
if result.can_export:
    export(edited, "output.pkt", overwrite=False)
```

```python
# 신규 생성. 아직 인증되지 않은 프로필은 시험 전용 옵션 필요.
artifact = generate(ir, profile="sac-13.7-xaml-candidate",
                    experimental=True)
result = validate(artifact, level="structural")
if result.can_export:
    export(artifact, "test-output/road.pkt", overwrite=False)
```

| API | 반환 | 부작용/실패 규칙 |
|---|---|---|
| open_pkt(path, mode) | Document | 읽기만 수행; ZIP 제한 위반 시 거부 |
| inspect(doc) | InspectReport | 미지원 포함한 분석 |
| plan_patch(doc, ops, expected_sha256) | PatchPlan | 원본 변경 없음 |
| apply_patch(doc, plan) | 새 Document | 트랜잭션; 해시 충돌 또는 참조 오류 시 실패 |
| generate(ir, profile, experimental=False) | Document | 인증되지 않은 프로필 기본 차단 |
| validate(doc, level) | ValidationReport | 레벨별 검사, 원본 불변 |
| preview(doc_or_ir, scenario) | PreviewReport | 부분 결과 명시, CAD 미실행 |
| export(doc, path, overwrite=False) | ExportReceipt | 검사 후 출력, 원본 기본 보존 |
| verify_civil3d(pkt, dwg, scenario) | HostReport | 별도 어댑터 호출, 시험용 사본 |

`can_export`는 구조적 내보내기 허용 여부이다. Autodesk 사용 승인 여부는 `host_verified`와 별도이며, experimental 출력은 명시된 시험 디렉터리 및 보고서에 한하여 허용한다.

### 8.2 CLI 명령 예시

```bash
pkt inspect input.pkt --json
pkt validate input.pkt --level structural --json
pkt roundtrip input.pkt --out temp/copy.pkt
pkt plan input.pkt --patch change.json --out change-plan.json
pkt apply input.pkt --plan change-plan.json --out output.pkt
pkt generate model.json --profile sac-13.7-xaml-candidate --experimental --out test-output/road.pkt
pkt preview model.json --scenario fixture.json --out preview.json
```

stdout의 JSON과 stderr 진단을 분리한다. 종료 코드 0 성공, 2 입력 오류, 3 형식/지원 오류, 4 검증 실패, 5 저장/충돌, 6 호스트 실패로 제안한다.

### 8.3 Patch Plan 예시

```json
{
  "schema_version":"0.1",
  "source_sha256":"<64자리 원본 SHA256>",
  "profile_id":"sac-13.7-xaml-candidate",
  "operations":[{"op":"set_parameter","name":"Width","value":{"kind":"literal","value":4.0}}],
  "changes":[
    {"member":"<GUID>.atc","field":"Width","before":3.5,"after":4.0},
    {"member":"<GUID>.xaml","field":"Width.default","before":3.5,"after":4.0}
  ],
  "approval_required":false
}
```

위 값과 멤버명은 자리표시자 예시이며 실제 생성된 계획은 원본에 근거한 해시/경로/값을 포함해야 한다. CLI에서는 `apply`를 명시적으로 호출한 경우 실행 승인으로 보고, AI 경유 작업은 별도 사용자 승인 절차를 둔다.

### 8.4 오류 및 진단 체계

| 코드 | 조건 | 처리 |
|---|---|---|
| PKG-001 | 잘못된 ZIP/손상 멤버 | 즉시 실패 |
| PKG-002 | 위험 경로/압축 제한 위반 | 즉시 실패 |
| PKG-003 | 실행 참조 불일치 | 편집·생성 차단 |
| XML-001 | 파싱 오류/DTD 등 금지 구조 | 실패 |
| XML-002 | namespace/마크업 미해석 | 읽기 경고, 해당 수정 차단 |
| PROF-001 | 미지원/미검증 프로필 | 생성 차단 또는 시험 전용 |
| PAR-001 | 기본값·타입 불일치 | 수정 차단 |
| REF-001 | 실행 경로상 미정의 참조 | 검증 실패 |
| FLOW-001 | 시작 노드/분기 참조 오류 | 검증 실패 |
| FLOW-002 | 미지원 반복/Activity | 생성·미리보기 실패 |
| GEO-001 | 비유한 좌표/퇴화/교차 없음 | 형상 실패 |
| GEO-002 | 폐합·자기 교차 오류 | 검증 실패 |
| TGT-001 | 필요한 Target 누락 | 해당 분기 실행 실패 |
| EXP-001 | 미지원 구문/API | 표현식 평가 실패, 원문 보존 |
| EDIT-001 | 변경 해시 충돌 | 원본 다시 읽기 필요 |
| IO-001 | 저장/재읽기 실패 | 결과 폐기, 원본 유지 |
| HOST-001 | SAC/Civil 3D 실패 | 호스트 인증 차단 |

진단 필드: code, severity(error/warning/info), stage, node_id, member, locator, message, expected, actual, evidence. 오류를 문자열로만 반환하지 않는다.

## 9. Generator 및 독립 미리보기

### 9.1 신규 생성 파이프라인

1. IR 스키마 검사 및 지원 프로필/Activity 확인.
2. 노드의 식별자 및 이름 범위를 할당하고 매개변수·Target 선언을 구성.
3. Registry에 따라 XML 객체 생성(문자열 보간 대신 namespace-aware builder 사용).
4. 실행 그래프, Sequence, Scope, x:Reference를 직렬화.
5. 해당 프로필 ATC·CFG·EMD·PVD·CDMD·Content_Types 구성.
6. Cross-file validation 및 패키징.
7. 결과 다시 읽기 → IR 주요 의미를 입력과 비교.
8. 인증된 환경에서 SAC/Civil 3D 결과 확인. 실증 전에는 시험용 산출물로 표시.

### 9.2 Preview Engine 명세(후속)

Preview는 도면 전체 코리더 시뮬레이터가 아니라 단일 횡단면 실행기이다.

- 입력: IR, 매개변수 override, Side, 실행 모드, 지표면 polyline(시험 시 정의된 단면), Offset/Elevation target 값, 허용오차.
- 출력: 각 실행 노드 순서, 변수 상태, Point/AP 좌표, Link/Curve/Shape, 코드, 오류 및 미지원 항목.
- 지원되지 않는 Activity에 도달하면 이후 의존 형상은 계산하지 않는다. 이미 계산된 결과를 부분 결과로 표시한다.
- 초기 구현에서 `dx, dy`는 지역 좌표, slope는 비율을 후보 기준으로 처리한다. m/ft 변환, 반전, 각도, Grade, AOR 및 편경사는 검증 전 지원으로 표시하지 않는다.
- SlopeAndDeltaX 후보식 ΔY = slope × ΔX; SlopeAndDeltaY는 slope=0에 대한 처리 필요. 교차 없음/다중 교차 시에는 규칙 실증 전 결과를 임의 선택하지 않는다.
- Shape는 경계 링크의 방향을 복원하고 폐합·면적·자기 교차를 검사한다. 곡선은 합의된 분할/면적 패턴 확인 후 지원한다.
- MarkPoint·다른 Subassembly 간 Output Parameter 전달의 경우 명시적인 컨텍스트를 제공하지 않으면 미지원으로 처리한다.

### 9.3 표현식 안전 규칙

- XAML의 VB 계열 표현식을 원문 그대로 저장한다. 단일 표현식 내부의 괄호와 XML escape는 구분한다.
- Preview에서 초기에 허용할 구문: 숫자·문자열·Boolean 리터럴, 명시된 파라미터, 기본 산술/비교/논리, 검증된 Point.X/Y 참조.
- 구문 트리로 파싱·평가하고 Python eval/exec, 임의 메서드 호출, 파일·네트워크 접근을 금지한다.
- VB의 And/Or, AndAlso/OrElse, 문자열 비교, 대소문자, 숫자 변환 및 예외 의미를 Python과 동일하다고 가정하지 않는다.
- SDK에서 해석하지 못하더라도 기존 XAML 표현식 원문은 보존할 수 있다. 신규 생성용 임의 표현식은 allowlist 및 사용자 승인 정책을 따른다.

## 10. 검증기와 인수 시험

### 10.1 검증 레이어

| 레벨 | 검증 내용 | 통과 조건 |
|---|---|---|
| L0 Package | ZIP·CRC·안전 경로·멤버 참조·콘텐츠 타입 | 치명 오류 0 |
| L1 XML | Well-formed XML, namespace, XAML/ATC/CFG 파싱 | 오류 0; 미해석 요소 보존 |
| L2 Contract | IR 스키마, 활동 유형, 인수 타입, ATC/XAML 기본값 정합 | 지원 범위 오류 0 |
| L3 Graph | 시작 노드, 참조·scope, 분기별 객체 정의, 순환 | 미정의/불안전 참조 0 |
| L4 Geometry | 좌표/면적/폐합/타깃/코드 | 지원 시나리오 기대값 만족 |
| L5 SAC | 열기, 순서도 표시, 미리보기, 수정, 재저장 | 전체 시험 성공 |
| L6 Civil 3D | ImportSac, Assembly, Target, Corridor, 결과 비교 | 전체 시험 성공 |

기존 파일 조회에는 경고를 허용하되, 생성 및 변경에 영향을 주는 ERROR는 내보내기를 차단한다. L5/L6 미수행 파일은 구조 통과 상태로만 기록한다.

### 10.2 그래프 검증 상세

- 동일 scope 내 x:Name 중복 및 참조 미결함 검출.
- 분기 합류 지점에서 모든 가능한 선행 경로에 대해 필요한 값이 정의되는지 확인(전 경로 must-define 분석). 일부 경로에서만 생성된 값은 IsValid 등 검증된 가드 조건이 없는 경우 오류 또는 보수적 판정.
- 코드 문자열(예: Top, Datum)의 중복은 객체 ID 중복과 별도로 처리한다. 의도적으로 여러 Link가 동일 코드를 사용할 수 있다.
- AutoLink 및 SurfaceLink·Offset 등의 복합 출력 참조를 반영한다.
- 실행 연결과 데이터 의존성은 그래프 에지로 분리한다. Branch 내부에 동일 이름이 있을 때 실제 가용성을 검증한다.
- 원본 노드 추가/삭제 후 x:Reference/Flowchart 노드 목록 및 순서도 ViewState의 고아 참조 검사.
- 미지원 노드가 생성하는 값에 의존하는 경우 완전 검증 상태로 표시하지 않는다.

### 10.3 회귀 테스트 시나리오

| 시험 ID | 대상 | 검사 | 합격 기준 |
|---|---|---|---|
| T-001 | 저장소 28개 + 향후 REF-01 원본 43개 | 인벤토리, ZIP, XML | 입력 세트별 전체 검사, 중복 기록 |
| T-002 | 원본 전체 | 무변경 왕복 | 전체 ZIP SHA256 동일 |
| T-003 | ChannelBench_LEFT/RIGHT | 값 추출 | ATC/XAML 선언과 기대 기본값 일치 |
| T-004 | 연습2.pkt(원본 확보 후) | R: 2→3 등 기본값 수정 | 해당 값과 필수 연동 정보만 변경 |
| T-005 | DLL 참조 Layer | 편집 요청 | 지원되지 않는 실행 파일 수정 차단 |
| T-006 | RoadBasic IR | Point/Link 생성 | 생성→읽기 구조 동치, 코드 Top/Pave |
| T-007 | 사각 포장층 | Shape | 4개 경계 연결, 폐합 및 기대 면적 |
| T-008 | channel/bench | 분기별 지형 | 소단 적용/미적용 경로, 오류 없는 참조 |
| T-009 | SlopeTop | Target | 정상/누락/좌우 목표 조건 비교 |
| T-010 | Decision/Switch 샘플 | 분기 | True/False, Case/Default 전체 실행 경로 |
| T-011 | Layer/MarkPoint | 이전 조각 데이터 참조 | 컨텍스트 존재/누락 구분 |
| T-012 | PipeOrCable/Curve | 곡선 및 Shape | 형상·면적·분할 오차 검증 |
| T-013 | 연습2/보조 지표면 | 복합 호안 층 | 지표면 링크, 교차, 폐합, Shape 코드 |
| T-014 | 손상 ZIP/XML/외부 엔티티/압축폭탄 | 안전성 | 읽기 전 또는 제한 내 차단 |
| T-015 | 변경 중 파일 교체 및 기존 출력 | 동시 수정·덮어쓰기 | 해시 충돌 감지, 원본 불변 |
| T-016 | 알려지지 않은 Activity/ViewState | 보존 | 수정 시 비대상 멤버 및 노드 의미 동일 |
| T-017 | 한글 및 특수문자 이름 | XML escaping/인코딩 | 안전한 XML, 지원하는 이름의 왕복 |
| T-018 | 0, NaN, Inf, 극단 수치 | 기하/파싱 | 유효성 오류 또는 명시 지원 |
| T-019 | 좌측/우측 및 단위 차이 | 좌표 및 변환 | 확정된 호스트 기준과 일치 |
| T-020 | 실증 호스트 시험 | SAC/Civil 3D | 제품 빌드별 단계별 결과와 로그 |

43개 상세규격서 원본은 재확보해야 T-001/T-002 전체 수행이 가능하다. 현 시점에서 서로 다른 세트가 71개 고유 파일이라고 주장하지 않는다.

### 10.4 수치 비교 기준(제안)

| 항목 | 초기 후보 허용오차 |
|---|---|
| 직선 Point 좌표 | 절대 1e-6 m + 상대 1e-9 × 값 절댓값 |
| Link 길이 | 절대 1e-6 m + 상대 1e-9 |
| 단순 Shape 면적 | 절대 1e-6 m² + 상대 1e-8 |
| Shape 경계 폐합 | 끝점 거리 1e-6 m |
| 곡선/지표면 교차/코리더 물량 | 별도 실증 후 확정 |

이는 SDK 시험용 후보이며 토목설계 허용기준 또는 Autodesk 보장 정확도가 아니다. 작업 좌표 규모, 호스트 정밀도, Curve tessellation, 지표면 보간, 코리더 샘플 간격 및 수량 산출법에 따라 조정한다. 코드 및 객체 이름은 정확 일치(순서 비의존 항목만 집합 비교)를 원칙으로 한다.

### 10.5 시험 결과 보고서 최소 형식

```json
{
  "run_id":"<uuid>",
  "input_sha256":"<sha256>",
  "output_sha256":"<sha256>",
  "profile_id":"sac-13.7-xaml-candidate",
  "host":null,
  "checks":[{"id":"L0","status":"not_run","diagnostics":[]}],
  "can_export":false,
  "host_verified":false,
  "limitations":[]
}
```

각 검사 상태는 pass/fail/not_run/unsupported를 구분한다. 실행하지 않은 시험을 pass로 채우지 않는다. 원본·출력 해시, 도구 버전, 프로필, 환경, 시나리오 정의를 함께 보관한다.

## 11. Civil 3D 연동 및 Phase 0 실증

### 11.1 실증 환경

- 사용자 보유 Autodesk 설치 버전 및 정확한 빌드 번호 확인. 초기 제안은 Civil 3D 2025와 동일 세대 SAC.
- Windows 작업 환경, 적법한 Autodesk 설치 및 라이선스, .NET SDK.
- 소스의 호스트 프로젝트 설정과 참조 DLL은 해당 버전에서 사용 가능한지 공식 문서 및 설치 환경으로 재확인.
- 테스트 전용 DWG 및 PKT 사본. 운영 도면과 기존 도구 팔레트 자동 변경 금지.
- 별도 로그 폴더에 스크린샷, 원본·재저장 파일, 도면/코리더 결과, 오류 및 빌드 정보를 기록.

### 11.2 PktForge 기반 기준 검증 우선 실시

1. 첨부 civil3dfactory의 PktForge 프로젝트를 .NET 8에서 빌드한다.
2. 기존 `examples/pkt/ChannelBench_LEFT.pkt` 및 RIGHT를 SAC에서 직접 열고 미리보기/재저장한다.
3. 개발 도구로 시험용 `flatdig`, `channel`, `slopetop` 및 `daylight` PKT를 생성한다.

```powershell
dotnet build .\tools\pkt-forge\PktForge.csproj
dotnet run --project .\tools\pkt-forge -- flatdig --name BasicTest --left-width 3.5 --right-width 3.5 --out .\test-output
dotnet run --project .\tools\pkt-forge -- channel --name BenchTest --bottom-half-width 10 --slope1-h 3 --bench-height 1.5 --bench-width 2 --slope2-h 3 --out .\test-output
```

4. SAC에서 각 생성 파일의 열기, 표시, 매개변수 변경, 미리보기, 재저장을 확인한다.
5. Civil 3D에 가져와 Assembly를 만들고 대상 Surface/Offset을 매핑하여 Corridor를 생성한다.
6. 모델 좌표·코드·객체 개수·단면 영역 및 필요 수량을 캡처한다. 기존 소스에서 관찰된 조건 분기와 결과가 맞는지 검증한다.
7. SAC 재저장본과 생성본의 파일 구성 및 XML 차이를 분류한다.
8. 결과를 프로필 인증 보고서로 기록한다. 실패하면 생성 방식과 호스트 버전 문제를 구분한다. Reader 개발은 병행 가능하지만 호환성 미검증 상태에서 일반 생성 기능을 공개하지 않는다.

### 11.3 C# Adapter 계약

참고 구현은 CreateAssemblyNode 및 SetCorridorTargetsNode이다. 실제 API 호출 및 지원 여부는 선택 버전에서 재컴파일·확인한다.

요청 예시(제안):

```json
{
  "schema_version":"0.1",
  "operation":"verify_pkt",
  "host_version":"2025",
  "pkt_path":"C:/pkt-test/road.pkt",
  "dwg_fixture":"C:/pkt-test/fixture.dwg",
  "assembly_name":"SDK-Test",
  "target_map":{"EG_Surface":"Ground"},
  "sample_stations":[0,10,20],
  "allow_replace":false,
  "save_output":"C:/pkt-test/result.dwg"
}
```

절차: DWG 사본 열기 → ImportSac → Assembly 추가 → 매개변수 설정 및 EmbeddedProject 지원 여부 확인 → Region/Target 매핑 → Rebuild → 코드·좌표·면적·오류 취합 → 새 경로에 저장. 기존 Assembly 교체는 별도의 명시 승인 없이는 금지한다. PktForge 프로젝트의 API 사용 사례가 있다고 해서 모든 호스트에서 지원되는 것으로 가정하지 않는다.

호스트 결과는 실제 버전, 작업 단계, 매개변수 적용 여부, Target 누락, 코리더 rebuild 상태, 측점별 코드/좌표/면적, 예외 및 생성 파일을 반환해야 한다. 성공 메시지만으로 결과를 인증하지 않는다.

## 12. 보안·무결성·라이선스

### 12.1 안전한 파일 처리 기준(제안)

| 제한 | 기본 후보값 |
|---|---|
| 입력 ZIP 크기 | 100 MiB |
| ZIP 멤버 수 | 1,000 |
| 전체 압축 해제 크기 | 256 MiB |
| 단일 XML 크기 | 32 MiB |
| XML 깊이 | 256 |
| 압축 비율 | 100:1 초과 시 차단 또는 검토 |
| Preview 실행 단계 | 10,000(반복 지원 시) |

제한은 설정 가능하나 임의 파일에 대해 자동 완화하지 않는다. 유효 샘플 중 과도한 압축 비율이 발생하면 경고와 제한 조정 절차를 거친다. ZIP 경로 탈출(절대 경로/..), 역슬래시·드라이브·널 문자, 중복 정규화 경로, 심볼릭 링크, 암호화/지원되지 않는 압축 방식은 거부한다. 디스크 전체 추출 없이 필요한 멤버만 제한적으로 읽고, 실제 해제 바이트에도 제한을 적용한다.

XML은 resolve_entities=False, load_dtd=False, no_network=True 등 안전 설정을 사용한다. DTD 존재 자체를 거부하며 XAML을 단순 XML 데이터로만 다룬다. DLL, XAML markup extension, VB 표현식, 도움말 파일, 이미지 등을 임의 실행하지 않는다. 신뢰할 수 없는 패키지를 호스트에서 열기 위해서는 사용자 확인과 격리된 시험 절차가 필요하다.

### 12.2 AI/MCP 정책

후속 도구는 pkt.inspect, pkt.plan_patch, pkt.validate, pkt.generate_draft, pkt.export_approved, pkt.preview 정도로 제한한다.

- 모델 입력은 검증된 JSON 계약으로 제한.
- 허용 파일 경로, 작업별 읽기/쓰기 권한, Output 폴더를 명시.
- 내보내기 전 계획 및 영향 파일 표시, 승인 범위 해시에 연결.
- 승인 이후 입력이 달라지면 재승인.
- 실제 AutoCAD/Civil 3D 실행, 운영 파일 쓰기, 스크립트 실행은 별도의 권한으로 분리.
- AI가 생성한 PKT를 자동으로 설계 확정물로 취급하지 않으며 검토자가 승인한다.

### 12.3 라이선스 및 출처

| 자료 | 현 상태 | 처리 |
|---|---|---|
| civil3dfactory | Apache-2.0 LICENSE 확인 | 코드 재사용·변경 시 출처, 라이선스, 적용 NOTICE 확인 |
| CoreWF | MIT LICENSE 확인 | 재사용 코드의 저작권 및 라이선스 고지 유지 |
| pktFragments | 첨부본에서 명시적 LICENSE 미확인 | 분석용으로만 이용, 재배포 전 권한 확인 |
| 공식/사용자 PKT 샘플 | 개별 권리 확인 필요 | 원본 XML/바이너리는 공개 배포하지 않음 |
| Autodesk 제품/Activity | 별도 제품·SDK 라이선스 | 설치 환경 이용, 무단 DLL 재배포 금지 |

독립 작성한 예제와 권한이 확인된 fixture만 배포 저장소에 포함한다. 상품화 전에 Autodesk 라이선스·SDK 재배포 조건과 각 참조 자료 권리를 검토한다. 위 표는 권리 검토 절차 제안이며 법률적 허용 판단이 아니다.

## 13. 단계별 개발 WBS 및 완료 게이트

개발 일정은 실제 호스트 시험 및 인력 확정 후 산정한다. 아래는 의존 관계 중심의 수행 순서이다.

| 단계 | 작업 ID | 개발 항목 | 산출물 | 의존·완료 기준 |
|---|---|---|---|---|
| Phase 0 | W00 | 대상 버전 확정, PktForge 빌드/SAC/Civil 3D 실증 | compatibility baseline | 실제 L5/L6 보고서 확보 |
| Phase 1 | W10 | ZIP 안전 처리 및 manifest/hash | package reader | T-001, T-014 |
| Phase 1 | W11 | ATC/XAML/CFG parser, profile classifier | Document/IR Reader | T-003, DLL 분류 |
| Phase 1 | W12 | 원본 보존 Writer | roundtrip API | T-002, T-016 |
| Phase 1 | W13 | IR·Patch·Report schema, 오류 계약 | schemas, unit tests | schema positive/negative test |
| Phase 2 | W20 | Parameter/Target 읽기 및 기본값 편집 | Editor, plan/apply | T-004, T-005, T-015 |
| Phase 2 | W21 | Activity reference 추적 및 변경 계획 | reference index | 미정의·분기 참조 검출 |
| Phase 3 | W30 | 프로필 및 기본 Registry 구축 | version profile/catalog | REF-01+REF-02 추적성 |
| Phase 3 | W31 | Point/Link/Shape/Sequence 생성 | Generator | T-006/T-007, L5/L6 |
| Phase 3 | W32 | 파일 간 정합 및 재읽기 검사 | Validator | 생성 재파싱 의미 동치 |
| Phase 4 | W40 | Target, 변수, Decision, Switch, 출력 | graph builder | T-008~T-011 |
| Phase 4 | W41 | 제한된 표현식 구문 및 평가 | expression module | 구문 및 안전 테스트 |
| Phase 5 | W50 | Curve/Intersection/Offset/Surface | 확장 Registry | T-012/T-013 |
| Phase 6 | W60 | Preview 및 형상 비교 | PreviewReport | T-019, 좌표·면적 비교 |
| Phase 7 | W70 | Civil 3D Adapter 자동화 | C# bridge | T-020, 호스트 비교 보고서 |
| Phase 7 | W71 | CLI 및 MCP 승인 작업흐름 | CLI/MCP 계약 | 변경 승인·권한 테스트 |

W00과 Phase 1은 병행 가능하다. Phase 2/3 일반 생성·편집 공개 전에는 대상 프로필의 실제 호스트 적합성 검증이 선행되어야 한다. C# 어댑터 자동화는 Phase 7 목표이나 수동 또는 최소 호스트 연동 시험은 Phase 0부터 실시한다.

### 13.1 릴리스 게이트

| 릴리스 | 필수 기능 | Go/No-Go |
|---|---|---|
| v0.1 Reader | 읽기, 검사, 원본 보존 | 제공 가능한 전체 fixture에서 L0/L1 및 T-002 통과 |
| v0.2 Editor | XAML 모드 기본값 편집 | 변경 대상·비대상 검증, 대표 L5/L6 |
| v0.3 Generator (MVP) | Point/Link/Shape, 직선 흐름 | 기본 생성·재읽기·SAC 및 코리더 실증 |
| v0.4 Control | Target·분기·변수 | 모든 지원 분기/타입의 회귀 시험 |
| v0.5 Extended | 복합 형상 | 기능별 지원 표에 시험 근거 등록 |
| v0.6 Preview/Adapter | 독립 계산 및 자동 검증 | 합의한 결과 비교 허용오차 충족 |
| v1.0 | AI/CLI 연동 및 문서 | 모든 공개 지원 기능의 CI/호스트 확인, 설치 가이드 |

MVP는 v0.3까지를 의미한다. 특정 단계를 통과하지 못하면 기존 승인 범위에 해당하지 않는 기능을 비활성화하고 원인을 수정한다. 지원되지 않는 기능을 침묵 속에 생략하거나 기본값으로 대체하지 않는다.

### 13.2 개발 작업별 Definition of Done

모든 작업은 다음 다섯 항목을 반드시 기록한다.

1. 문제 원인/개발 목표
2. 수정 또는 구현 내용과 영향 범위
3. 재발 방지(테스트, 검증 규칙, 계약 변경)
4. 검증 결과(명령, 입력, 기대·실제, 성공·실패·미실행)
5. 남은 리스크 및 미지원 사항

빈 항목을 허용하지 않는다. 실제 오류가 없는 신규 작업은 1번에 개발 목적을 기록한다. CI에서는 해당 보고서와 테스트 결과가 없거나 필수 시험이 실패한 변경을 병합하지 않는다.

## 14. 실무형 적용 모델 — 호안 횡단구성요소

초기 검증은 간단한 차도/수로로 수행한 뒤, 사용자 업무와 직접 관련된 호안 구조로 확대한다.

### 14.1 요구 요소

| 설계 요소 | 필요한 SDK 기능 |
|---|---|
| 상치 콘크리트 폭·높이 | Point, Link, Shape |
| 피복석 및 필터층 두께 | 경사, Offset, 교차점, Shape |
| 제체사석 사면 | 경사와 Surface 교차 |
| 기초 및 지반고 | Surface Target, Surface Link |
| 배후 뒷채움 | 복합 경계, 폐합 Shape |
| 코드 및 수량 산출 | 재료별 ShapeCode, Corridor 통합 검사 |

### 14.2 검증 사례

규격서의 연습2.pkt에서 관찰한 R, L, Slope_R, Slope_L, Slope_L2, Top_y, Top_x, Amor, I1~I4 및 지반 Surface Target을 검토한다. 원본에는 한글 설명과 제체사석·피복석·콘크리트·뒷채움 재료명이 포함되어 있다.

- HBR-01: 원본 분석 및 무변경 출력.
- HBR-02: R과 Amor의 개별 기본값 변경 → SAC에서 폭/두께 변경과 타 요소 유지 여부 비교.
- HBR-03: 기초지반 Target의 높이·경사 변화 → 사면 끝점과 Shape 폐합 확인.
- HBR-04: 재료별 Shape 코드 및 각 단면 면적 비교.
- HBR-05: 측점별 코리더 재생성 후 동일 수량 산출 조건에서 물량 비교.

위 사례는 실제 설계기준이나 안전성 검토를 대체하지 않는다. 연습2.pkt 원본 확보와 기준 좌표·재료별 Shape의 Autodesk 결과 확인이 필요하다.

## 15. 미확정 사항 및 의사결정 목록

| ID | 사항 | 잠정 결정 | 해결 기준 |
|---|---|---|---|
| ADR-01 | 개발 언어 | Python SDK, C# Adapter | Python 프로토타입 및 호스트 API 시험 |
| ADR-02 | 초기 형식 | SAC 13.7 XAML 참조 후보 | Phase 0 열기·재저장·실행 |
| ADR-03 | 구형 DLL 모드 | 읽기 전용 | 컴파일/실행 규칙 및 권한 별도 연구 |
| ADR-04 | namespace 및 ViewState | 원본 보존, 최소 생성 | 디자이너 레이아웃 실증 |
| ADR-05 | VB 표현식 | 안전한 제한 파서 | 타입·부호·API 비교 |
| ADR-06 | CDMD/EMD 생성 | 기존 프로필 보존 | 직접 생성 의미·검증 사례 확보 |
| ADR-07 | 미리보기 | 독립 단면 계산 부분집합 | Autodesk 계산 차이 분석 |
| ADR-08 | 라이선스 | 분석용과 배포용 분리 | 권리 및 NOTICE 검토 |
| ADR-09 | API 버전 | IR 0.1 / 문서 1.0 | 스키마와 migration 시험 |
| ADR-10 | 호스트/단위 | 2025/미터 우선 제안 | 실제 설치 제품 및 사용 단위 확정 |
| ADR-11 | 자료 43개 원본 | 별도 확보 필요 | SHA256 및 인벤토리 교차 확인 |

그 밖에 필수 속성·Default 전체, enum 허용값, 좌표·각도 부호, Target 미지정 동작, 다중 교차 선택, 편경사, Curve/Offset 내부 캐시, SAC 버전별 호환성 및 MarkPoint 생명주기는 실제 시험 결과로 보완한다.

## 16. 착수 지시 및 최종 산출물

최초 작업은 W00/W10~W13으로 제한한다. 개발자는 아래 순서대로 진행한다.

- [ ] 대상 환경과 Autodesk 버전 결정 및 기록.
- [ ] git 프로젝트와 PKT 원본을 읽기 전용 분석 폴더에 분리.
- [ ] PktForge 빌드/실행/SAC 재저장 및 Civil 3D 시험.
- [ ] Python 프로젝트 구조 및 최소 의존성 구성.
- [ ] 원본 ZIP의 manifest, SHA256, XML namespace, ATC Assembly 분류 구현.
- [ ] 무변경 왕복 및 안전 처리 회귀 시험.
- [ ] IR·Patch·Report JSON Schema 및 Activity Registry 최소 버전 작성.
- [ ] 기본값 편집과 범용 형상 생성으로 단계적 진행.

최종 개발 산출물: 소스코드, 실행 가능한 Python 패키지/CLI, 스키마 및 Registry, 권한 확인된 테스트 fixture, C# Adapter, 사용자/API 문서, 호환성 매트릭스, 재현 가능한 테스트 결과와 남은 위험 목록. 각 산출물의 버전과 커밋을 기록한다.

**핵심 개발 기준**: 신규 PKT 생성만 가능한 도구가 아니라 기존 PKT의 원본 보존, 수정, 검증 및 Autodesk 결과 확인까지 가능한 SDK를 구축한다. PktForge는 작성 방법의 기준, 상세 규격서는 문법의 기준, 실측 호스트 시험은 최종 동작의 기준으로 사용한다.
