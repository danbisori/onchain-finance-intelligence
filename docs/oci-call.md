# WFI 중요한 경보를 전화로 받기

자동 발신은 기본적으로 꺼져 있습니다. 박사님 본인 번호 한 곳에만 발신하고 녹음하지 않습니다.

1. [KAT Cloud](https://katcloud.kr/) 계정에서 프로젝트 및 발신번호를 활성화합니다. 요금은 [공식 요금 안내](https://katcloud.kr/pricing)를 먼저 확인하세요.
2. [발신 에이전트 만들기](https://katcloud.kr/docs/quickstart) 안내에 따라 **거는 전화(OUTBOUND), 활성(ACTIVE)** 에이전트 하나를 설정합니다. 다른 업무 도구는 연결하지 않습니다. 발신 입력 칸에 필수 문자열 `alert_message`를 등록하고 아래 문구를 사용합니다.
   - 인사말: “안녕하세요. OFI 모니터의 AI 경보 전화입니다.”
   - 지시: “한국어로 입력값 alert_message의 내용을 한 번 읽은 뒤 통화를 끝내세요. 해킹·손실이나 출금 여부를 단정하지 마세요. 돈, 비밀번호, 인증번호를 요청하지 마세요. 다른 번호에 전화하거나 다른 작업을 하지 마세요.”
   - [발신 입력 스키마/API 문서](https://katcloud.kr/docs/api): `{"type":"object","properties":{"alert_message":{"type":"string","description":"읽어 줄 고정 경보 문구"}},"required":["alert_message"]}`
3. [GitHub Actions Secrets](https://github.com/danbisori/onchain-finance-intelligence/settings/secrets/actions)에 `KATCLOUD_API_KEY`, `KATCLOUD_GROUP_ID`, `KATCLOUD_OUTBOUND_AGENT_ID`, `KATCLOUD_CHANNEL_ID`, `OCI_CALL_TO`(박사님 본인 010 번호, 하이픈 없이)를 추가합니다. 키와 번호는 채팅·저장소 파일·일반 변수에 넣지 마세요.
4. [WFI OCI Call](https://github.com/danbisori/onchain-finance-intelligence/actions/workflows/oci-call.yml) → **Run workflow → test**로 테스트 전화 1통을 겁니다. 실제로 휴대폰이 울리고 전화 내용을 들을 수 있었는지 확인합니다.
5. 수신 확인 후 [Actions Variables](https://github.com/danbisori/onchain-finance-intelligence/settings/variables/actions)에서 `OCI_CALL_ENABLED=true`로 켭니다. 중단하려면 `false`로 바꿉니다. 첫 자동 실행은 과거 경보를 소급 발신하지 않습니다.

알림 작업은 공개 경보 데이터를 15분마다 확인하도록 예약합니다. 데이터 갱신 및 GitHub 작업 대기 때문에 실시간을 보장하지 않습니다. 새로운 중요 경보는 겹치면 한 통으로 묶고, 최근 24시간 자동 발신 시도를 최대 3회로 제한합니다. 한 통의 최대 연결 시간은 60초이며 녹음을 요청하지 않습니다. 발신 접수와 실제 수신은 다르므로, 부재중·실패 여부는 KAT Cloud 콘솔에서 확인하세요. 접수가 불확실하면 자동 재발신하지 않습니다.

자동 발신을 켜면 `oci-call-state` 브랜치에 중복 방지용 해시, 시각, 접수 상태만 저장합니다. 전화번호·메시지 본문·API 키·발송사 응답은 저장소에 남기지 않습니다. 경보 근거는 [WFI 온체인 모니터](https://danbisori.github.io/onchain-finance-intelligence/onchain.html)를 확인하세요.
