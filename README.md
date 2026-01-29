BLE to Loki
===========

BLE로 broadcast되는 온습도 정보를 수집해 Loki로 적재하는 python application입니다.

지금은 Xiaomi의 `LYWSDCGQ` 모델만 지원합니다.

이 프로젝트는 GitHub Copilot으로 GPT-5.2-Codex 모델과 협업하여 만들었습니다.


----
설정
----

[config.example.json](config.example.json)을 복사해 `config.json`을 만들고 값을 채워주세요.

- 필수 항목:
    - `loki.url`
    - `sensors[].mac`
    - `sensors[].place`

- 로그 레벨:
    - `log_level`: `DEBUG`, `INFO`, `WARNING`, `ERROR`

- `bindkey`가 필요하다면 아래 참고 프로젝트를 사용하세요:
    - https://github.com/Bluetooth-Devices/xiaomi-ble

