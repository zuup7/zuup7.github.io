# 줍줍스토어

zuup7이 만든 APK와 웹 게임을, 링크를 받은 사람만 받을 수 있게 올려 두는 GitHub Pages 사이트.

## 구조

- `index.html`: 스토어 화면 전부(목록, 상세, 다운로드, 웹 게임 실행, 공유 QR, 도움말). 빌드 과정 없음.
- `sw.js`: 서비스 워커. 다운로드를 누르면 APK 조각을 받아 풀면서 바로 크롬 다운로드로 넘긴다(저장하기를 한 번 더 누를 필요 없음). 다른 요청은 건드리지 않고 캐시도 안 한다. 서비스 워커가 없으면 예전처럼 화면에서 다 받은 뒤 저장한다.
- `d/`: 암호화된 데이터. `c.bin`이 목록(카탈로그)이고, 나머지는 APK·HTML·스크린샷 조각이다.
- 설치 방법 화면(도움말 맨 위, 설치 안내 시트, 앱 화면 아래에서 열림)은 `index.html`의 `viewGuide()`가 폰 화면을 HTML로 그린 그림이다. 크롬·갤럭시·Play 프로텍트 화면 문구가 바뀌면 거기서 고친다.
- 웹 게임(HTML)은 gzip으로 줄인 다음 암호화한다(카탈로그 `file.z = "gzip"`). 암호문은 서버가 못 줄이기 때문이다. 브라우저는 DecompressionStream으로 푼다.
- 스토어는 웹 게임을 blob: 주소의 iframe으로 띄운다. 그래서 여러 파일로 된 게임(아티팩트 등)은 HTML 한 파일로 묶어서 올린다: ES 모듈은 esbuild로 묶고, 게임이 fetch로 받는 글꼴·그림 같은 파일은 페이지 안 `<script type="text/plain">`에 넣고 fetch를 가로채 돌려준다. 게임 코드는 고치지 않는다.
- HTML로 올린 앱(`--kind app`)도 웹에서 바로 열린다. 게임은 바로 플레이·플레이 횟수, 앱은 바로 열기·실행 횟수로 보인다.
- 플레이어 위 막대(나가기 버튼과 이름)는 폰을 가로로 들면 왼쪽 세로 막대가 되어 게임이 화면 높이를 다 쓴다. CSS 클래스 이름이 겹치지 않게 한다(통계 막대 `.bar`가 플레이어 막대에 섞여서 나가기 버튼이 화면 위로 잘린 적이 있다).
- `tools/jupjup.py`: 올리기, 소개 고치기, 링크 바꾸기 도구.
- 키는 스토어 링크의 `#` 뒤 22글자다. 사용자가 링크를 주면 `--link`로 넘긴다. 한 번 넘기면 `.jupjup-key`에 저장되고 깃에는 안 올라간다.
- 브라우저는 링크 속 키로 `d/` 파일을 풀어서 보여 준다(AES-GCM, 키는 HKDF로 만든다). 키 없이 들어오면 잠금 화면만 보인다.
- `app/`: 줍줍스토어 안드로이드 앱(카탈로그 id `jupjup`, 패키지 `io.github.zuup7.jupjup`). 아래 줍줍스토어 앱 참고.
- `.well-known/assetlinks.json`: 스토어 링크를 누르면 앱으로 바로 열리게 하는 확인 파일. `app-build`가 만든다. `.nojekyll`이 있어야 GitHub Pages가 이 폴더를 내보낸다.

## 꼭 지킬 것

- 이 저장소는 공개다. 앱 이름, 소개, APK 원본, 키, 스토어 링크를 평문으로 커밋하지 않는다. 커밋 메시지에도 앱 이름을 쓰지 않는다(예: `스토어 업데이트`).
- APK·HTML 원본은 `incoming/`에 두고 작업한다(깃에서 무시됨).
- 올린 뒤에는 `check`로 확인하고 커밋·푸시한다. 1~2분 뒤 사이트에 반영된다.

## 자주 하는 일

필요한 패키지: `pip install cryptography androguard qrcode pillow`

```sh
# 새 버전 올리기 (바뀐 점은 | 로 구분)
python3 tools/jupjup.py upload <id> incoming/app.apk --changes "바뀐 점|또 바뀐 점" --link "<스토어 링크>"

# 새 앱 추가: 항목을 만들고 파일 올리기
python3 tools/jupjup.py set <id> --name "이름" --kind game --summary "한 줄 소개" --desc "자세한 소개" --tags "태그1,태그2"
python3 tools/jupjup.py upload <id> incoming/app.apk

# 웹 게임은 HTML 한 파일로 올린다 (바로 플레이 버튼이 생김)
python3 tools/jupjup.py upload <id> incoming/game.html

python3 tools/jupjup.py set <id> --summary "새 소개"        # 소개 고치기
python3 tools/jupjup.py set <id> --shot a.png --shot b.png  # 스크린샷 바꾸기
python3 tools/jupjup.py set <id> --icon icon.png            # 아이콘 직접 지정
python3 tools/jupjup.py set <id> --before <다른 id>         # 순서 옮기기
python3 tools/jupjup.py list                                # 목록과 링크 보기
python3 tools/jupjup.py remove <id>                         # 지우기
python3 tools/jupjup.py check --clean                       # 파일 확인, 안 쓰는 조각 지우기
python3 tools/jupjup.py repack                              # 예전에 그대로 올린 웹 게임을 압축해서 다시 싸기
```

## 줍줍스토어 앱

- 웹 스토어(index.html)를 웹뷰로 그대로 띄우는 껍데기 앱이다. 화면을 고치려면 index.html만 고치면 되고, 앱을 다시 빌드할 필요는 없다.
- 웹이 못 하는 일만 `window.JJApp` 브리지로 한다: `installed(패키지)` 깔린 버전 코드(-1은 없음), `install(json)` 받기·풀기·해시 확인 후 PackageInstaller로 설치, `open(패키지)`, `share(글)`, `setKey(키)`, `notifyOn()`, `notifySettings()`, `version()`.
- 앱은 설치 진행을 `window.jjNative('install', id, 상태, 0~1, 글)`로 알려 준다. 상태는 progress, installing, confirm, wait, done, fail, cancel. 앱으로 돌아오면 `jjNative('resume')`, 알림을 누르면 `jjOpen(id)`(여러 개면 `updates`)를 부른다.
- index.html은 `NATIVE`(JJApp이 있을 때)로 앱 안인지 안다. 앱 안에서는 다운로드 대신 설치·업데이트·열기 버튼, 목록 위 업데이트 카드, 앱용 도움말과 설치 방법 그림이 나온다. 스토어 앱 자신은 목록에서 숨기고 업데이트가 있을 때만 카드에 나온다.
- 웹에서는 안드로이드 사람에게 앱 받기 카드가 뜨고, 스토어 앱 화면에 `intent://open?k=키…` 앱에서 열기 링크가 있다(앱의 `jupjup://` 스킴으로 키를 넘긴다).
- 앱은 6시간쯤마다 카탈로그를 받아서, 깔린 앱보다 새 버전(`code`)이 있으면 알림을 띄운다. 같은 앱의 같은 버전은 한 번만 알린다.
- 앱 링크는 `https://zuup7.github.io/`와 `/index.html` 경로만 받는다. 같은 주소 아래 다른 저장소 사이트는 브라우저로 열린다.
- 앱을 고친 뒤 올리기: `app/store/build.gradle.kts`의 `versionCode`를 올리고 `python3 tools/jupjup.py app-build` → 출력된 `upload jupjup …` 명령을 그대로 실행한다.
- `app-build`에는 Gradle 8.13 이상, JDK 17 이상, 안드로이드 SDK(platforms;android-36, build-tools;35.0.0)가 필요하고 `ANDROID_HOME`을 잡아 둔다. 서명 키는 `app/signing.bin`(스토어 키로 암호화)에 있고, 없으면 새로 만든다. 서명 키가 바뀌면 친구들이 스토어 앱을 지우고 다시 깔아야 하니 `signing.bin`은 지우지 않는다. `rotate`하면 새 키로 다시 암호화된다.
- 테스트: `JJ_KEY=<키> JJ_ROOT=<저장소> gradle -p app :store:testDebugUnitTest`(진짜 카탈로그를 푸는 테스트, 매니페스트 권한 테스트 포함).
- 앱은 켤 때 업데이트 확인 작업(JobScheduler)을 등록한다. targetSdk 34 이상에서 네트워크 조건이 있는 작업은 `ACCESS_NETWORK_STATE` 권한이 없으면 등록할 때 SecurityException이 나서 앱이 켜지자마자 꺼진다(1.0에서 실제로 났던 문제). 작업 조건을 바꾸면 `ManifestTest`를 같이 맞춘다.

## 댓글

- 앱 화면에 댓글 칸이 있다(최근 3개와 모두 보기, 댓글 전체 화면). 링크를 받은 사람 모두가 보고 쓸 수 있고, 새 댓글은 ntfy로 만든 사람에게 알림이 간다(만든 사람 폰에서 쓴 건 빼고). 같은 폰에서 15초 안에 다시 못 쓴다.
- 저장은 사용자의 파이어베이스 Realtime Database(무료 Spark 요금제, 싱가포르). 주소와 방 이름(ns)은 카탈로그 안에만 있다(평문으로 커밋하지 않는다).
- 경로는 `<ns>/<앱 id>/<push id>` = `{n 이름 20자, m 글 500자, t 서버 시간, d 기기}`. 브라우저는 REST로 `GET …/<ns>/<id>.json?orderBy="$key"&limitToLast=200`로 읽는다.
- 쓰기는 `PATCH …/<ns>.json`에 댓글과 지우기 키(`_k/<앱>/<id>`, 32글자)를 한 번에 넣는다. 지우기 키는 아무도 못 읽고, 쓴 폰의 localStorage `jj.ck`에만 남는다. 규칙이 예전 것이라 거절되면 예전처럼 `POST`로 올린다(그 댓글은 만든 사람만 지울 수 있다).
- 지우기는 `PATCH`로 댓글 자리에 null을 쓰면서 `_p/<앱>/<id>`에 그 댓글의 지우기 키나 관리 키를 같이 써야 규칙이 허락한다. 고치기는 막혀 있다.
- 관리 키는 만든 사람용이다. 규칙 안과 `.jupjup-owner`(깃에서 무시됨)에만 있고 카탈로그에는 없다(카탈로그는 링크 받은 사람 누구나 풀 수 있다). 만든 사람 폰에서는 도움말 → 만든 사람용 → 댓글 관리 키에 넣으면 모든 댓글에 삭제가 보인다. 맞는지는 `_p/__check/__probe`에 써 보고 안다.
- 규칙은 `python3 tools/jupjup.py comments rules`로 뽑아서 콘솔 규칙 탭에 붙여 넣는다. 관리 키는 `comments owner`로 본다. `.jupjup-owner`를 잃어버리면 새 키가 생기니 규칙을 다시 넣고 만든 사람 폰에도 다시 넣는다.
- `comments url <주소>`로 켜고 `comments off`로 끈다. `rotate`해도 댓글 방은 그대로라서, 예전 링크로 방 이름을 알아낸 사람은 계속 읽고 쓸 수 있다. 완전히 끊으려면 카탈로그의 ns를 새로 만들고 규칙도 바꿔야 하는데, 그러면 예전 댓글은 안 보인다.
- 실제 데이터베이스 점검은 스토어에 안 보이는 `<ns>/__check` 자리에서 하고, 쓴 점검용 댓글은 관리 키로 바로 지운다.

## 다운로드 알림과 받은 횟수

- `python3 tools/jupjup.py store --ntfy auto --stats auto`로 켜고, `off`로 끈다. 알림 주제와 횟수 이름공간은 카탈로그 안에만 있다(평문으로 커밋하지 않는다).
- 브라우저는 APK를 받거나 웹 게임을 처음 열 때(같은 폰·같은 버전은 한 번만) abacus.jasoncameron.dev에 횟수를 올리고 ntfy.sh 주제로 알림을 보낸다. 실패해도 스토어 동작에는 영향이 없다.
- 도움말 탭의 만든 사람 폰 스위치를 켜면 그 폰은 횟수와 알림에서 빠지고, 방문자 수(오늘·전체·받은 사람, 최근 7일 막대)와 앱별 받은 횟수·하트 수가 보인다.
- 사용자는 ntfy 앱에서 그 주제를 구독해서 알림을 받는다.
- abacus 키: `<앱 id>` 받은·플레이 횟수, `h-<앱 id>` 하트(폰마다 앱 하나에 한 번, 누르면 ntfy 알림), `v-all` 들어온 폰(한 번), `v-YYYYMMDD` 그날 들어온 폰(한국 날짜, 하루 한 번), `u-dl` 받거나 플레이해 본 폰(한 번).
- 앱 화면의 한마디 쓰기로 보낸 글은 ntfy 알림으로만 가고 어디에도 저장하지 않는다. 같은 폰에서 15초 안에 다시 못 보낸다.
- abacus는 IP 하나에 10초 30번까지라, 브라우저가 읽은 값을 1분 기억하고 10.5초에 28번 넘게는 보내지 않는다. 읽기는 24번까지만 쓰고 나머지는 받기·플레이 hit 몫이라, 순위 탭처럼 앱마다 읽는 화면 바로 뒤에도 횟수가 늦지 않는다. 키를 늘릴 때 이 한도를 생각한다.

## 링크 바꾸기 (예전 링크 막기)

`python3 tools/jupjup.py rotate`를 하면 새 링크가 나오고 예전 링크는 잠금 화면만 보인다. 예전 데이터가 깃 히스토리에 남아 있으면 예전 키로 옛 버전을 풀 수 있으니, 사용자에게 확인받은 뒤 히스토리를 한 커밋으로 정리해서 강제 푸시한다. 새 링크는 사용자에게만 알려 준다.

## 올릴 때 나오는 경고

- 서명이 이전 버전과 다름: 친구들이 기존 앱을 지우고 다시 깔아야 한다. 가능하면 예전과 같은 키스토어로 다시 빌드한다.
- 버전 코드가 낮아짐: 덮어쓰기 설치가 안 된다. versionCode를 올려서 다시 빌드한다.
- 패키지 이름이 겹침: 두 앱이 서로를 지운다. applicationId를 바꿔서 다시 빌드한다.
- 디버그 키 서명: 다음 업데이트도 같은 키로 서명해야 덮어쓰기 설치가 된다. 앱 저장소에 키스토어를 고정해 두는 걸 권한다.
- 줍줍스토어 앱은 업데이트 알림을 버전 코드(`code`)로 판단한다. 버전 이름만 바꾸고 코드를 그대로 두면 앱에서 업데이트가 안 뜬다.
