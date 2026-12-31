# LangGraph 실행 흐름과 상태 제어
## AI Agent의 실행 구조와 제어 방식

---

## 1. 전체 실행 아키텍처

### 목표 시스템

사용자가 요청하면 시스템이 업무를 선택하고, 필요한 도구를 호출하고, 결과를 검증한 뒤 응답한다. 실패한 경우에는 정해진 조건에 따라 재시도하거나 종료한다.

```text
사용자
  │ 요청
  ▼
Browser / API Client
  │ HTTP 요청
  ▼
FastAPI
  │ 입력 형식 확인 및 업무 요청 전달
  ▼
AgentService
  │ graph.invoke(initial_state)
  ▼
┌────────────────────── LangGraph ──────────────────────┐
│                                                       │
│  START → prepare → route → 업무 Node → verify         │
│                         │                 │           │
│             ┌───────────┼───────────┐     ▼           │
│             ▼           ▼           ▼  after_verify   │
│           report      power        help       │       │
│             │           │           │         │       │
│             └───────────┴───────────┘         │       │
│                                               │       │
│                         retry ────────────────┘       │
│                           │                           │
│                           └──────→ power              │
│                                    │                  │
│                                  finalize             │
│                                    │                  │
│                                   END                 │
└───────────────────────────────────────────────────────┘
  │ 최종 State
  ▼
AgentService → FastAPI 응답 → 사용자
```

`unsupported` 경로도 업무 분기의 한 갈래다. 입력이 잘못되었거나 지원하지 않는 요청이면 실제 업무 도구를 실행하지 않고 안내·실패 결과로 이어진다.

### 주요 구성요소

| 구성요소 | 역할 |
|---|---|
| Browser / API Client | 사용자가 요청을 보내고 응답을 받는 곳 |
| FastAPI | HTTP 요청과 입력 형식을 확인하는 웹 계층 |
| AgentService | LangGraph를 호출하고 결과를 응답 형식으로 정리 |
| LangGraph | 업무 순서, 분기, 반복, 종료를 제어 |
| State | 요청별 업무 데이터와 진행 상태를 보관 |
| Node | 실제 업무를 수행하고 State 변경분을 반환 |
| Tool / Adapter | 기존 모델·API·Agent 등 외부 기능을 호출하는 연결 계층 |
| Runtime | 모의 함수(Mock) 또는 실제 HTTP 함수(Live)를 연결 |

---

## 2. State와 Node
### State와 Node: 입력을 받아 작업하고 결과를 남긴다

**핵심:** `prepare`와 `State`를 중심으로, Graph가 데이터를 전달하고 Node가 일부 값을 갱신하는 원리를 이해한다.

```text
사용자 요청
    │
    ▼
  State ────────────────┐
    │                   │
    ▼                   │ 읽기
 prepare (Node)         │
    │                   │
    └──── 변경분 반환 ──┘
          │
          ▼
     갱신된 State
```

### 이 단계에서 이해할 것

- **State:** 한 번의 Graph 실행에서 Node들이 함께 읽고 갱신하는 업무 데이터다.
- **Node:** State를 입력으로 받아 한 가지 작업을 수행하는 함수 등의 실행 단위다.
- **부분 갱신:** Node는 전체 State가 아니라 변경할 항목만 반환할 수 있다. 반환하지 않은 다른 항목은 유지된다.
- **TypedDict:** State에 어떤 키와 자료형이 있는지 표현하는 타입 힌트다. 실행 시 입력값을 완전히 검증하는 기능은 아니므로 외부 입력 검증은 별도로 해야 한다.

첫 실행 예제는 `echo` Node다.

```python
class State(TypedDict):
    query: str
    answer: str

def echo(state: State) -> dict:
    return {"answer": state["query"]}
```

초기 State가 `{"query": "안녕하세요", "answer": ""}`이면 Node가 반환하는 변경분은 `{"answer": "안녕하세요"}`이고, Graph가 반영한 최종 State에는 원래 `query`와 새 `answer`가 함께 남는다.

### 시스템 구조에서의 의미

이 단계에서는 여러 업무 중 무엇을 선택할지보다, **Graph 안에서 데이터가 어떻게 전달되고 작업 결과가 State에 반영되는지**가 핵심이다. 최종 통합 시스템에서는 `prepare`가 입력을 검사하고 State의 초기값을 설정하는 역할로 확장된다.

---

## 3. Edge와 Reducer
### Edge와 Reducer: 실행 순서를 연결하고 기록을 누적한다

**핵심:** Node만 만들었던 구조에 Edge를 연결해 실행 순서를 정하고, `trace`에 방문한 Node를 남긴다.

```text
START
  │
  ▼
normalize ── clean 갱신
  │
  ▼
respond ──── answer 갱신
  │
  ▼
END

trace: ["normalize", "respond"]
```

### 이 단계에서 이해할 것

- **StateGraph:** State 스키마, Node, Edge를 등록하는 Graph 설계 객체다.
- **add_node(name, function):** Graph 안에서 사용할 Node 이름과 실행 함수를 연결한다.
- **add_edge(from, to):** 고정된 실행 연결을 등록한다.
- **START / END:** 가상의 시작점과 종료점이며 실제 업무 함수가 아니다.
- **compile():** 설계한 Graph를 실행 가능한 객체로 구성한다.
- **invoke(input):** 입력 State로 Graph를 실제 실행하고 최종 State를 반환한다.

### Reducer와 trace

State 항목은 기본적으로 새 값으로 교체된다. 실행 기록처럼 이전 값을 보존해야 하는 항목에는 Reducer를 지정한다.

```python
from typing import Annotated
from operator import add

class State(TypedDict):
    trace: Annotated[list[str], add]
```

`operator.add`는 리스트를 이어 붙인다. 따라서 각 Node는 과거 기록 전체가 아니라 새로 추가할 기록만 반환한다.

- A Node 반환: `{"trace": ["A"]}`
- B Node 반환: `{"trace": ["B"]}`
- 누적 결과: `["A", "B"]`

`trace`는 LangGraph가 자동으로 제공하는 필드가 아니라 직접 State에 정의한 실행 기록이다.

### 시스템 구조에서의 의미

State와 Node의 관계를 이해한 다음에는 **어떤 Node가 다음에 실행되는지 연결하고, 실행된 Node의 이력을 State에 누적하는 방법**을 추가한다.

---

## 4. Conditional Routing
### Conditional Routing: 요청에 맞는 업무 경로를 선택한다

**핵심:** `route`를 추가하고, 사용자 요청을 업무별 경로로 분기한다.

```text
                 classify
                    │
                    ▼
                  choose
                    │
          ┌─────────┼──────────┐
          ▼         ▼          ▼          ▼
        report     power      help    unsupported
          │         │          │          │
          └─────────┴──────────┴──────────┘
                         다음 단계
```

### 네 가지 업무 경로

| 경로 | 의미 |
|---|---|
| `report` | 보고서 조회 |
| `power` | 전력 예측 |
| `help` | 기능 안내 |
| `unsupported` | 미지원·모호한 요청 처리 |

### 분류와 Routing은 역할이 다르다

- `classify` Node는 요청을 분석해 `task`를 State에 기록한다.
- `choose` Routing Function은 State의 `task`를 읽고 다음 경로 키를 반환한다.
- `add_conditional_edges()`는 반환된 경로 키를 실제 Node 이름에 연결한다.

`choose`는 조건부 Edge가 사용하는 함수이지 업무 Node가 아니다. 따라서 `trace`에도 자동으로 기록되지 않는다.

### 왜 한 경로만 선택하는가?

보고서 조회 요청에 전력 예측까지 실행하거나, 미지원 요청에 실제 도구를 호출하면 안 된다. 따라서 하나의 요청에 필요한 업무만 선택해야 한다.

키워드 분류는 학습용 규칙 기반 예제다. 실제 통합 Graph에서는 자연어의 우연한 단어 일치로 잘못 분류하지 않도록 `task`를 명시적으로 받고 `prepare`에서 입력을 검증한다.

**주의:** 같은 분기 출발점에 고정 Edge와 조건부 Edge를 중복으로 연결하면 의도하지 않은 여러 경로가 실행될 수 있다. 하나의 경로만 고르는 지점은 조건부 Edge로 설계한다.

### 시스템 구조에서의 의미

정해진 순서로 실행하고 기록을 관리한 다음에는 **요청의 종류에 따라 report·power·help·unsupported 중 하나를 선택하는 구조**를 추가한다.

---

## 5. Loop와 종료 조건
### Loop와 종료 조건: 실패 후 다시 실행할지 결정한다

**핵심:** 업무 실행 결과를 확인하고, 조건을 만족하는 경우에만 `power`로 돌아가는 반복 경로를 추가한다.

```text
업무 Node
   │
   ▼
verify
   │
   ▼
after_verify
   │
   ├── 재시도 조건 충족 ──→ power
   │
   └── 그 외 모든 경우 ──→ finalize → END
```

### 재시도 정책

적용 정책은 다음 세 조건을 모두 만족할 때만 전력 예측을 다시 호출하는 것이다.

1. 업무가 `power`다.
2. 결과 상태가 `temporary`다.
3. `attempts < MAX_ATTEMPTS`다.

`MAX_ATTEMPTS = 2`이며 최초 호출도 1회로 계산한다.

| 상황 | 업무 호출 횟수 | 결과 |
|---|---:|---|
| 전력 예측 정상 | 1회 | 성공 종료 |
| 전력 예측 일시 오류 후 성공 | 2회 | 성공 종료 |
| 전력 예측 일시 오류가 두 번 발생 | 2회 | 실패 종료 |
| 전력 예측 영구 오류 | 1회 | 즉시 종료 |
| 보고서 조회 실패 | 1회 | 자동 재시도하지 않고 종료 |
| 전력 입력이 27일로 부족 | 0회 | `prepare`에서 차단 |

### attempts와 recursion_limit의 차이

- **attempts:** 특정 업무 Tool을 실제로 몇 번 호출했는지 세는 업무 정책이다.
- **recursion_limit:** Graph 런타임의 super-step 수를 제한하는 안전장치다.

`recursion_limit`은 업무별 재시도 횟수를 대신하지 않는다. 실제 서비스에서는 HTTP timeout, 전체 실행 시간 제한, 재시도 간격, 중복 실행 방지도 별도로 고려해야 한다.

### 시스템 구조에서의 의미

요청에 맞는 업무를 선택하고 실행할 수 있게 되면, **실행 결과가 일시 오류일 때 언제 다시 실행하고 언제 반드시 멈출지**를 Graph에 추가한다.

---

## 6. Tool과 통합 Graph
### Tool과 통합 Graph: 기존 업무 기능을 연결하고 결과를 검증한다

**핵심:** `report`와 `power` Node가 실제 업무 기능을 호출하도록 연결하고, 전체 흐름의 입력·결과·호출 횟수를 검증한다.

### Node와 Tool의 역할

- **Node:** Graph 안에서 State를 읽고 업무를 실행한 뒤 변경분을 반환한다.
- **Tool / Adapter:** 전력 예측 API나 기존 보고서 Agent처럼 실제 기능을 제공한다.
- **Runtime:** 기본 모의 실행에서는 Mock 함수를, 실제 연동에서는 HTTP 함수를 선택해 Graph에 연결한다.

Node가 Tool에 필요한 입력만 전달하고, 결과를 받아 State에 기록한다.

### 두 업무의 실제 연결

**보고서 조회**

```text
report Node
   ↓
report_tool.py
   ↓
기존 보고서 Agent
   ↓
LLM이 내부 조회 Tool 선택
   ↓
DB / RAG 등 근거 조회
   ↓
답변·출처·내부 Tool 기록 반환
```

바깥 LangGraph의 `report` 호출은 한 번이다. 기존 보고서 Agent 내부에서 여러 Tool을 사용하는 것과 바깥 Graph가 report 업무를 재시도하는 것은 별개의 실행이다. 적용 정책은 보고서 업무를 자동 재시도하지 않는 것이다.

**전력 예측**

```text
power Node
   ↓
power_tool.py
   ↓
POST /ai-core/predict
   ↓
전력 예측 서비스
   ↓
LSTM 등 시계열 모델
   ↓
다음 날 날짜 · 예측값 · 단위 반환
```

전력 예측 모델은 앞서 구현한 기능을 재사용한다. LangGraph가 모델을 새로 학습하는 것이 아니다.

### 결과 검증

전력 예측은 날짜·수치·GWh 단위를 확인하고, 보고서 조회는 완료 상태·답변·출처 등의 응답 계약을 확인한다.

통합 예제에서 `report`와 `power` Node가 각 업무 응답 형식을 확인한다. `verify` Node는 네 업무 경로가 합류했음을 기록하는 역할이며, 이 예제에서 응답 계약 검증을 다시 수행하는 Node는 아니다.

### 네 가지 통합 테스트

| 테스트 | 입력·상황 | 업무 호출 | attempts | 최종 상태 |
|---|---|---:|---:|---|
| 정상 전력 예측 | 28일 입력, 정상 응답 | power 1회 | 1 | `ok` |
| 입력 오류 | 27일 입력 | power 0회 | 0 | `failed` |
| 재시도 성공 | 일시 오류 → 성공 | power 2회 | 2 | `ok` |
| 재시도 한도 | 일시 오류 → 일시 오류 | power 2회 | 2 | `failed` |

`failed`가 나왔다고 테스트까지 실패한 것은 아니다. 잘못된 입력을 거부하거나 재시도 한도에 도달해 종료하는 것이 기대 동작이라면 테스트는 PASS일 수 있다.

### Mock과 Live 구분

- **Mock:** 고정된 모의 응답으로 흐름을 재현한다. 기본 실행은 외부 서버를 호출하지 않는다.
- **Live:** 설정된 HTTP 서버와 실제 업무 기능을 호출한다. 실제 연동은 주소·권한·환경 설정을 확인한 뒤 선택적으로 수행한다.

### 시스템 구조에서의 의미

통합 구조에서는 앞서 만든 실행 흐름에 **기존 보고서 Agent와 전력 예측 API를 연결**한다. 그 결과 단순한 Graph 예제를 넘어, 업무 선택·외부 기능 호출·응답 검증·제한된 재시도·최종 응답까지 이어지는 통합 시스템이 완성된다.

---

## 7. 실행 구조의 구성 단계

| 구성 단계 | 핵심 구성요소 | 추가되는 기능 | 완성되는 능력 |
|---|---|---|---|
| 전체 구조 | Browser · FastAPI · LangGraph | 요청부터 응답까지의 실행 흐름 | 시스템 전체 구조 이해 |
| 데이터 처리 | State · Node · prepare | 데이터 전달과 부분 갱신 | 업무 데이터 관리 |
| 실행 연결 | Edge · Reducer · trace | 실행 순서와 기록 누적 | 실행 흐름 구성 |
| 업무 선택 | Conditional Routing | 요청별 업무 경로 선택 | 조건부 분기 |
| 실행 제어 | verify · after_verify · retry · finalize | 제한된 재시도와 종료 | 오류 및 반복 제어 |
| 기능 통합 | Tool · Adapter · Runtime | 기존 모델·API·Agent 연결 | 외부 기능 통합 및 검증 |

## 8. 핵심 용어 빠른 참조

| 용어 | 한 줄 설명 |
|---|---|
| Graph | 업무 Node와 실행 경로를 연결한 전체 구조 |
| State | 한 Graph 실행에서 공유하는 업무 데이터 |
| Node | 실제 작업을 수행하는 실행 단위 |
| Edge | 다음 실행 지점을 연결하는 규칙 |
| Reducer | State의 기존 값과 새 변경분을 합치는 규칙 |
| trace | 직접 정의해 Node 방문 순서를 기록하는 State 항목 |
| Routing Function | State를 읽고 다음 경로를 선택하는 함수 |
| Conditional Edge | 조건에 따라 다음 Node를 선택하는 연결 |
| Loop | 이전 Node로 돌아가 작업을 반복하는 경로 |
| attempts | 업무 호출 시도 횟수 |
| recursion_limit | Graph super-step 제한 |
| Tool | 외부 업무 기능을 호출하는 인터페이스 |
| Adapter | 기존 서비스와 Graph 사이의 입력·출력 연결 계층 |
| Checkpointer | Graph 상태를 저장하고 복원하는 기능 |
| Thread | 체크포인트가 속하는 실행 흐름을 식별하는 단위 |

---

## 9. 최종 결론

LangGraph 기반 업무 시스템은 다음 순서로 구성된다.

```text
전체 실행 구조
   ↓
State와 Node로 데이터를 처리한다.
   ↓
Edge와 Reducer로 실행 순서와 기록을 관리한다.
   ↓
Routing으로 요청에 맞는 업무를 선택한다.
   ↓
Loop와 종료 조건으로 실패 상황을 제어한다.
   ↓
Tool과 기존 서비스를 연결하고 전체 결과를 검증한다.
```

즉, **하나의 업무 시스템에 데이터 관리 → 실행 연결 → 경로 선택 → 반복 제어 → 외부 기능 연결을 차례대로 구성하는 것**이 LangGraph 기반 Agent 설계의 핵심이다.
