# Aurora — cliente de chat (Windows `.exe` e Android `.apk`)

Uma só interface (`web/index.html`), ligada a `POST /v1/aurora/run`. Usa a memória validada, os motores de cálculo exato e a validação de referências. A app mostra as notas usadas, os cálculos determinísticos e as referências a confirmar.

## Windows (`electron/`)

- A app em si fica em `web/`, copiada para `electron/web` no empacotamento.
- Os pedidos saem do processo principal, pelo que não há CORS.
- A chave fica cifrada com `safeStorage` (DPAPI).
- Empacotar: `npx @electron/packager <pasta> Aurora --platform=win32 --arch=x64 --asar`

## Android (`android/`)

- Capacitor 7 com `CapacitorHttp`: HTTP nativo, sem CORS.
- `appId`: `pt.construpilot.aurora`. minSdk 23, targetSdk 35.
- Compilar: `npm i && npm run apk`. É preciso JDK 21 e Android SDK 35. Em Windows, usar `ops`: `compilar_apk.ps1`.

## Ligação

- Endereço da API, terminado em `/v1`, e a chave do aparelho.
- O PC da Aurora tem de estar ligado.
- Para usar fora de casa, é preciso um endereço HTTPS fixo, por exemplo um túnel Cloudflare com nome próprio.
- Nunca colocar a chave de administrador na app.
- A memória pertence à chave usada.

## Teste executado

- [SIMULADO] Interface completa em Chromium contra Core, Gateway e worker reais, com o Ollama simulado: ligação, cálculo determinístico, memória e referência por confirmar. Sem erros de JavaScript.
- [INFERÊNCIA REAL] No PC «cmrenov», `Aurora.exe` ligado a `127.0.0.1:8790`:
  - 4 sapatas → 2,304 m³ (motor determinístico);
  - pergunta sobre estaleiros → DL 273/2003 (memória AC-KU-0026, 22 s).
