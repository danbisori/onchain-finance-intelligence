# WFI 경보를 휴대폰 문자로 받기

문자 연결은 기본적으로 꺼져 있습니다. 다음을 저장하기 전에는 발송하지 않습니다.

1. [솔라피](https://solapi.com/)에서 가입·본인 확인을 하고 [발신번호 등록](https://solapi.com/senderid)을 마칩니다. 국내 단문 SMS [표준 단가](https://solapi.com/pricing)는 18원/건(VAT 별도)입니다.
2. [GitHub Actions Secrets](https://github.com/danbisori/onchain-finance-intelligence/settings/secrets/actions)에 `SOLAPI_API_KEY`, `SOLAPI_API_SECRET`, `OCI_SMS_FROM`(등록한 발신번호), `OCI_SMS_TO`(수신할 010 번호)를 추가합니다. 번호에 하이픈을 넣지 마세요. 키와 번호는 채팅, 저장소 파일, 일반 Actions 변수에 붙여넣지 않습니다.
3. [WFI OCI SMS](https://github.com/danbisori/onchain-finance-intelligence/actions/workflows/oci-sms.yml)에서 **Run workflow → test**를 선택해 연결 문자 1건만 발송합니다. Actions의 접수 성공과 별도로 휴대폰에서 수신을 확인합니다.
4. 수신을 확인한 뒤 [Actions Variables](https://github.com/danbisori/onchain-finance-intelligence/settings/variables/actions)에 `OCI_SMS_ENABLED`을 `true`로 저장합니다. 중단하려면 이 값을 `false`로 바꿉니다. 첫 자동 실행은 기준점만 저장하며 과거 경보를 소급 발송하지 않습니다.

15분마다 새 게시 데이터를 확인하도록 예약되어 있으나 실제 도착 지연은 수집, GitHub Actions 대기열과 통신사에 따라 달라집니다. 여러 동시 경보는 문자 1건으로 합치고, 자동 발송 시도는 최근 24시간 최대 8건으로 제한합니다. 발송 결과가 불확실하면 자동 재발송하지 않습니다. 솔라피 콘솔에서 발송 결과를 확인하세요. 경보 내용과 거래 근거는 [WFI 온체인 모니터](https://danbisori.github.io/onchain-finance-intelligence/onchain.html)에서 확인할 수 있습니다.

자동 발송이 켜지면 `oci-sms-state` 브랜치에 중복 방지용 해시, 시각, 접수 상태만 저장합니다. 전화번호·메시지 본문·API 키·발송사 응답은 여기에 저장하지 않습니다.
